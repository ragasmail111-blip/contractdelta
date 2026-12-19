"""Manifest validation, bounded result capture, and behavioral comparison."""
from __future__ import annotations

from dataclasses import asdict, dataclass
import hashlib
import json
import math
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import tomllib

FORMAT = 1
MAX_BYTES = 1024 * 1024
ID_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,79}$")
BASE_ENV = ("PATH", "SystemRoot", "WINDIR", "PATHEXT", "COMSPEC", "TMP", "TEMP", "TMPDIR")
class ContractError(Exception):
    """Invalid configuration, unusable evidence, or execution failure."""


@dataclass(frozen=True)
class Case:
    id: str
    argv: tuple[str, ...]
    cwd: str = "."
    stdin: str = ""
    stdout: str = "text"
    stderr: str = "text"
    ignore_json: tuple[str, ...] = ()
    normalize_root: bool = False
    timeout: float = 15.0
    inherit_env: tuple[str, ...] = ()
    env: tuple[tuple[str, str], ...] = ()

    @property
    def fingerprint(self) -> str:
        return hashlib.sha256(json.dumps(asdict(self), sort_keys=True, ensure_ascii=True).encode()).hexdigest()


@dataclass(frozen=True)
class Observation:
    exit_code: int
    stdout: str
    stderr: str


def _strings(v, field):
    if not isinstance(v, list) or not all(isinstance(x, str) and "\0" not in x for x in v):
        raise ContractError(f"{field} must be an array of strings without NUL")
    return tuple(v)


def _string(v, field):
    if not isinstance(v, str) or "\0" in v:
        raise ContractError(f"{field} must be a string without NUL")
    return v


def load_manifest(path: Path) -> list[Case]:
    try:
        with path.open("rb") as f:
            raw = tomllib.load(f)
    except (OSError, ValueError) as e:
        raise ContractError(f"Cannot read manifest: {e}") from e
    if set(raw) != {"version", "case"} or type(raw["version"]) is not int or raw["version"] != FORMAT:
        raise ContractError("Manifest must contain version = 1 and one or more [[case]] tables")
    rows = raw["case"]
    if not isinstance(rows, list) or not rows:
        raise ContractError("Manifest must have at least one case")
    out, seen = [], set()
    allowed = set(Case.__dataclass_fields__)
    for row in rows:
        if not isinstance(row, dict) or set(row) - allowed or not {"id", "argv"} <= set(row):
            raise ContractError(f"Invalid case keys: {sorted(row) if isinstance(row, dict) else row}")
        cid = _string(row["id"], "id")
        if not ID_PATTERN.fullmatch(cid) or cid in seen:
            raise ContractError(f"Invalid or duplicate case ID: {cid!r}")
        seen.add(cid)
        argv = _strings(row["argv"], f"{cid}.argv")
        if not argv or not argv[0]:
            raise ContractError(f"{cid}: argv must contain a nonempty executable")
        cwd = _string(row.get("cwd", "."), "cwd")
        if Path(cwd).is_absolute() or ".." in Path(cwd).parts:
            raise ContractError(f"{cid}: cwd must remain inside root")
        modes = [row.get("stdout", "text"), row.get("stderr", "text")]
        if any(m not in ("text", "json") for m in modes):
            raise ContractError(f"{cid}: output modes must be text or json")
        ignores = _strings(row.get("ignore_json", []), "ignore_json")
        if ignores and modes[0] != "json":
            raise ContractError(f"{cid}: ignore_json requires stdout = 'json'")
        for pointer in ignores:
            _pointer_parts(pointer)
        timeout = row.get("timeout", 15.0)
        if type(timeout) not in (int, float) or not math.isfinite(timeout) or not 0 < timeout <= 600:
            raise ContractError(f"{cid}: timeout must be in (0, 600]")
        norm = row.get("normalize_root", False)
        if type(norm) is not bool:
            raise ContractError(f"{cid}: normalize_root must be a boolean")
        env = row.get("env", {})
        inherit = _strings(row.get("inherit_env", []), "inherit_env")
        if not isinstance(env, dict):
            raise ContractError(f"{cid}: env must be a table of strings")
        for key in (*env.keys(), *inherit):
            if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", key):
                raise ContractError(f"{cid}: invalid environment variable {key!r}")
        env_pairs = tuple(sorted((k, _string(v, f"env.{k}")) for k, v in env.items()))
        out.append(Case(cid, argv, cwd, _string(row.get("stdin", ""), "stdin"),
                        *modes, ignores, norm, float(timeout), inherit, env_pairs))
    return out


def _pointer_parts(pointer: str) -> list[str]:
    if not pointer.startswith("/") or re.search(r"~(?![01])", pointer):
        raise ContractError(f"Invalid JSON pointer (expected /field): {pointer!r}")
    return [p.replace("~1", "/").replace("~0", "~") for p in pointer[1:].split("/")]


def _remove_pointer(value, pointer):
    parts = _pointer_parts(pointer)
    node = value
    try:
        for key in parts[:-1]:
            if isinstance(node, dict):
                node = node[key]
            elif isinstance(node, list) and re.fullmatch(r"0|[1-9][0-9]*", key):
                node = node[int(key)]
            else:
                raise KeyError(key)
        # Mask, rather than remove, array positions: preserving length matters.
        key = parts[-1]
        if isinstance(node, dict):
            if key not in node:
                raise KeyError(key)
            node[key] = None
        elif isinstance(node, list) and re.fullmatch(r"0|[1-9][0-9]*", key):
            node[int(key)] = None
        else:
            raise KeyError(key)
    except (KeyError, IndexError, TypeError, ValueError) as e:
        raise ContractError(f"Required ignore_json pointer missing: {pointer}") from e


def _reject_constant(s):
    raise ValueError(f"Invalid JSON constant {s}")


def _unique_object(pairs):
    out = {}
    for k, v in pairs:
        if k in out:
            raise ValueError(f"Duplicate JSON key {k!r}")
        out[k] = v
    return out


def canonical(data: bytes, mode: str, root: Path, case: Case, *, stdout: bool) -> str:
    try:
        text = data.decode("utf-8").replace("\r\n", "\n")
    except UnicodeDecodeError as e:
        raise ContractError(f"{case.id}: output must be UTF-8") from e
    if mode == "json":
        try:
            value = json.loads(text, parse_constant=_reject_constant, object_pairs_hook=_unique_object)
            for ptr in case.ignore_json if stdout else ():
                _remove_pointer(value, ptr)
            if case.normalize_root:
                value = _normalize_json_strings(value, root)
            return json.dumps(value, ensure_ascii=True, sort_keys=True, indent=2, allow_nan=False) + "\n"
        except (ValueError, RecursionError) as e:
            raise ContractError(f"{case.id}: output is not supported JSON: {e}") from e
    if case.normalize_root:
        text = text.replace(str(root), "<ROOT>").replace(root.as_posix(), "<ROOT>")
    return text


def _normalize_json_strings(value, root):
    if isinstance(value, str):
        return value.replace(str(root), "<ROOT>").replace(root.as_posix(), "<ROOT>")
    if isinstance(value, list):
        return [_normalize_json_strings(v, root) for v in value]
    if isinstance(value, dict):
        return {k: _normalize_json_strings(v, root) for k, v in value.items()}
    return value


def observe(case: Case, root: Path) -> Observation:
    root = root.resolve()
    cwd = (root / case.cwd).resolve()
    if not cwd.is_relative_to(root) or not cwd.is_dir():
        raise ContractError(f"{case.id}: cwd is missing or escapes root")
    def expand(s):
        return s.replace("{python}", sys.executable).replace("{root}", str(root))
    argv = [expand(s) for s in case.argv]
    env = {k: os.environ[k] for k in (*BASE_ENV, *case.inherit_env) if k in os.environ}
    env.update({"PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8", "PYTHONHASHSEED": "0"})
    env.update({k: expand(v) for k, v in case.env})
    # File-backed streams avoid unlimited memory buffering. This is NOT a sandbox.
    with tempfile.TemporaryFile() as stdout, tempfile.TemporaryFile() as stderr:
        try:
            result = subprocess.run(argv, input=case.stdin.encode(), stdout=stdout, stderr=stderr,
                                    cwd=cwd, env=env, timeout=case.timeout, shell=False, check=False)
        except subprocess.TimeoutExpired as e:
            raise ContractError(f"{case.id}: timed out after {case.timeout:g}s") from e
        except (OSError, ValueError) as e:
            raise ContractError(f"{case.id}: execution failed: {e}") from e
        if result.returncode < 0:
            raise ContractError(f"{case.id}: terminated by signal {-result.returncode}")
        outputs = []
        for stream, mode, is_stdout in ((stdout, case.stdout, True), (stderr, case.stderr, False)):
            stream.seek(0)
            data = stream.read(MAX_BYTES + 1)
            if len(data) > MAX_BYTES:
                raise ContractError(f"{case.id}: output exceeded {MAX_BYTES} bytes per stream")
            outputs.append(canonical(data, mode, root, case, stdout=is_stdout))
    return Observation(result.returncode, *outputs)


def stable_observation(case: Case, root: Path, repeat: int) -> Observation:
    first = observe(case, root)
    for n in range(1, repeat):
        if first != observe(case, root):
            raise ContractError(f"{case.id}: unstable result on repetition {n+1}; refine the contract")
    return first


def baseline_for(cases, root, repeat):
    return {"version": FORMAT, "cases": {
        c.id: {"fingerprint": c.fingerprint, "observation": asdict(stable_observation(c, root, repeat))}
        for c in cases
    }}


def read_baseline(path, cases):
    try:
        data = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=_unique_object)
        if not isinstance(data, dict) or type(data.get("version")) is not int or data["version"] != FORMAT:
            raise ValueError("unsupported baseline version")
        records = data["cases"]
        if not isinstance(records, dict) or set(records) != {c.id for c in cases}:
            raise ValueError("baseline case IDs mismatch; capture an intentional update")
        for c in cases:
            record = records[c.id]
            if record["fingerprint"] != c.fingerprint:
                raise ValueError(f"{c.id}: changed case specification; recapture intentionally")
            obs = record["observation"]
            if (not isinstance(obs, dict) or set(obs) != {"exit_code", "stdout", "stderr"} or
                type(obs["exit_code"]) is not int or obs["exit_code"] < 0 or
                not all(isinstance(obs[k], str) for k in ("stdout", "stderr"))):
                raise ValueError(f"{c.id}: malformed observation")
        return data
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as e:
        raise ContractError(f"Invalid baseline: {e}") from e


def compare_cases(cases, baseline, candidate_root, repeat):
    results = []
    for case in cases:
        expected = baseline["cases"][case.id]["observation"]
        try:
            actual = asdict(stable_observation(case, candidate_root, repeat))
            changed = [field for field in ("exit_code", "stdout", "stderr") if expected[field] != actual[field]]
            results.append({"id": case.id, "status": "regression" if changed else "pass",
                            "changed": changed, "expected": expected, "actual": actual})
        except ContractError as e:
            results.append({"id": case.id, "status": "error", "error": str(e)})
    return results
