"""Manifest validation, bounded result capture, and behavioral comparison."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal, InvalidOperation
import hashlib
import json
import math
import os
from pathlib import Path, PurePosixPath, PureWindowsPath
import re
import subprocess
import sys
import stat
import tempfile
import tomllib

FORMAT = 1
MAX_BYTES = 1024 * 1024
MAX_HASH_BYTES = 64 * 1024 * 1024
ID_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,79}$")
BASE_ENV = ("PATH", "SystemRoot", "WINDIR", "PATHEXT", "COMSPEC", "TMP", "TEMP", "TMPDIR")
class ContractError(Exception):
    """Invalid configuration, unusable evidence, or execution failure."""


@dataclass(frozen=True)
class Artifact:
    path: str
    mode: str = "text"
    ignore_json: tuple[str, ...] = ()
    required: bool = True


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
    artifact: tuple[Artifact, ...] = ()
    normalize_scratch: bool = False

    @property
    def fingerprint(self) -> str:
        data = asdict(self)
        # Preserve fingerprints for existing v0.1 contracts without new options.
        if not self.artifact:
            data.pop("artifact")
        if not self.normalize_scratch:
            data.pop("normalize_scratch")
        return hashlib.sha256(json.dumps(data, sort_keys=True, ensure_ascii=True).encode()).hexdigest()


@dataclass(frozen=True)
class Observation:
    exit_code: int
    stdout: str
    stderr: str
    artifacts: dict[str, dict] = field(default_factory=dict)


def observation_dict(observation: Observation) -> dict:
    record = asdict(observation)
    if not record["artifacts"]:
        del record["artifacts"]
    return record


def _strings(v, field):
    if not isinstance(v, list) or not all(isinstance(x, str) and "\0" not in x for x in v):
        raise ContractError(f"{field} must be an array of strings without NUL")
    return tuple(v)


def _string(v, field):
    if not isinstance(v, str) or "\0" in v:
        raise ContractError(f"{field} must be a string without NUL")
    return v


def _artifact_path(value) -> str:
    path = _string(value, "artifact.path")
    posix = PurePosixPath(path)
    windows = PureWindowsPath(path)
    # Canonical, portable relative paths only. Avoid ambiguous paths and report keys.
    if (not path or path == "." or posix.is_absolute() or windows.drive or
            windows.root or "\\" in path or path != posix.as_posix() or
            ".." in posix.parts or any(not re.fullmatch(r"[A-Za-z0-9_.-]+", p) for p in posix.parts) or
            any(p.endswith(".") or PureWindowsPath(p).is_reserved() for p in posix.parts)):
        raise ContractError(f"artifact.path must be a portable relative file path: {path!r}")
    return path


def _artifacts(rows, cid):
    if not isinstance(rows, list) or len(rows) > 32:
        raise ContractError(f"{cid}: artifact must be an array of up to 32 tables")
    found, seen = [], set()
    for row in rows:
        if not isinstance(row, dict) or set(row) - {"path", "mode", "ignore_json", "required"} or "path" not in row:
            raise ContractError(f"{cid}: invalid artifact definition")
        path = _artifact_path(row["path"])
        key = path.casefold()
        if key in seen:
            raise ContractError(f"{cid}: duplicate artifact path {path}")
        seen.add(key)
        mode = row.get("mode", "text")
        if mode not in ("text", "json", "sha256"):
            raise ContractError(f"{cid}: artifact mode must be text, json, or sha256")
        ignores = _strings(row.get("ignore_json", []), "artifact.ignore_json")
        if ignores and mode != "json":
            raise ContractError(f"{cid}: artifact.ignore_json requires json mode")
        for pointer in ignores:
            _pointer_parts(pointer)
        required = row.get("required", True)
        if type(required) is not bool:
            raise ContractError(f"{cid}: artifact.required must be boolean")
        found.append(Artifact(path, mode, ignores, required))
    return tuple(found)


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
        scratch_norm = row.get("normalize_scratch", False)
        if type(scratch_norm) is not bool:
            raise ContractError(f"{cid}: normalize_scratch must be a boolean")
        artifacts = _artifacts(row.get("artifact", []), cid)
        out.append(Case(cid, argv, cwd, _string(row.get("stdin", ""), "stdin"),
                        *modes, ignores, norm, float(timeout), inherit, env_pairs,
                        artifacts, scratch_norm))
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


def _parse_decimal(token: str) -> Decimal:
    # Validate the existing finite-float range but preserve exact decimal digits
    # within it, including numbers that would underflow to zero as binary floats.
    if not math.isfinite(float(token)):
        raise ValueError("JSON floating number is outside the supported finite range")
    number = Decimal(token)
    return number


def _decimal_json(value: Decimal) -> str:
    floating = float(value)
    # Preserve historical canonical output for ordinary numbers when doing so
    # is lossless. This keeps existing baseline strings stable in common cases.
    if Decimal(repr(floating)) == value:
        return json.dumps(floating, allow_nan=False)
    # Serialize precise decimals without relying on Decimal.normalize(), which
    # rounds using the ambient context. Strip trailing zeroes exactly.
    sign, digits, exponent = value.as_tuple()
    digits = list(digits)
    while len(digits) > 1 and digits[-1] == 0:
        digits.pop()
        exponent += 1
    coefficient = str(digits[0])
    if len(digits) > 1:
        coefficient += "." + "".join(map(str, digits[1:]))
    adjusted = exponent + len(digits) - 1
    return ("-" if sign else "") + coefficient + "e" + str(adjusted)


def _canonical_json(value, level=0) -> str:
    """Deterministic JSON renderer; Decimal values retain all significant digits."""
    if isinstance(value, Decimal):
        return _decimal_json(value)
    if isinstance(value, dict) and value:
        indent = "  " * (level + 1)
        children = [indent + json.dumps(k, ensure_ascii=True) + ": " + _canonical_json(value[k], level + 1)
                    for k in sorted(value)]
        return "{\n" + ",\n".join(children) + "\n" + "  " * level + "}"
    if isinstance(value, list) and value:
        indent = "  " * (level + 1)
        return "[\n" + ",\n".join(indent + _canonical_json(v, level + 1) for v in value) + "\n" + "  " * level + "]"
    return json.dumps(value, ensure_ascii=True, sort_keys=True, allow_nan=False)


def canonical(data: bytes, mode: str, root: Path, case: Case, *, stdout: bool, scratch: Path | None = None, ignore_json: tuple[str, ...] | None = None) -> str:
    try:
        text = data.decode("utf-8").replace("\r\n", "\n")
    except UnicodeDecodeError as e:
        raise ContractError(f"{case.id}: output must be UTF-8") from e
    replacements = []
    if case.normalize_root:
        replacements.append((root, "<ROOT>"))
    if case.normalize_scratch and scratch is not None:
        replacements.append((scratch, "<SCRATCH>"))
    # Replace longer paths first if one root happens to contain the other.
    replacements.sort(key=lambda item: len(str(item[0])), reverse=True)
    if mode == "json":
        try:
            value = json.loads(text, parse_constant=_reject_constant, object_pairs_hook=_unique_object, parse_float=_parse_decimal)
            for ptr in (ignore_json if ignore_json is not None else (case.ignore_json if stdout else ())):
                _remove_pointer(value, ptr)
            if replacements:
                value = _normalize_json_strings(value, replacements)
            return _canonical_json(value) + "\n"
        except (ValueError, RecursionError, InvalidOperation, OverflowError) as e:
            raise ContractError(f"{case.id}: output is not supported JSON: {e}") from e
    return _replace_paths(text, replacements)


def _replace_paths(value, replacements):
    for root, marker in replacements:
        value = value.replace(str(root), marker).replace(root.as_posix(), marker)
    return value


def _normalize_json_strings(value, replacements):
    if isinstance(value, str):
        return _replace_paths(value, replacements)
    if isinstance(value, list):
        return [_normalize_json_strings(v, replacements) for v in value]
    if isinstance(value, dict):
        return {k: _normalize_json_strings(v, replacements) for k, v in value.items()}
    return value


def _collect_artifact(spec: Artifact, scratch: Path, root: Path, case: Case) -> dict:
    path = scratch / spec.path
    try:
        # Reject symlinks in any component, including dangling links. Contracts are
        # only intended for regular files explicitly written into a fresh scratch.
        current = scratch
        for part in PurePosixPath(spec.path).parts:
            current = current / part
            if current.is_symlink():
                raise ContractError(f"{case.id}: artifact contains a symlink: {spec.path}")
        if not path.resolve().is_relative_to(scratch):
            raise ContractError(f"{case.id}: artifact escapes scratch: {spec.path}")
        if not path.exists():
            return {"present": False, "mode": spec.mode}
        if not stat.S_ISREG(path.stat().st_mode):
            raise ContractError(f"{case.id}: artifact is not a regular file: {spec.path}")
        with path.open("rb") as f:
            if spec.mode == "sha256":
                digest = hashlib.sha256()
                size = 0
                while chunk := f.read(64 * 1024):
                    size += len(chunk)
                    if size > MAX_HASH_BYTES:
                        raise ContractError(f"{case.id}: artifact exceeds hash limit: {spec.path}")
                    digest.update(chunk)
                return {"present": True, "mode": spec.mode, "sha256": digest.hexdigest(), "size": size}
            data = f.read(MAX_BYTES + 1)
            if len(data) > MAX_BYTES:
                raise ContractError(f"{case.id}: artifact exceeds text limit: {spec.path}")
            value = canonical(data, spec.mode, root, case, stdout=False, scratch=scratch,
                              ignore_json=spec.ignore_json)
            return {"present": True, "mode": spec.mode, "content": value}
    except (OSError, RuntimeError) as e:
        raise ContractError(f"{case.id}: cannot read artifact {spec.path}: {e}") from e


def observe(case: Case, root: Path) -> Observation:
    root = root.resolve()
    cwd = (root / case.cwd).resolve()
    if not cwd.is_relative_to(root) or not cwd.is_dir():
        raise ContractError(f"{case.id}: cwd is missing or escapes root")
    # A unique per-run output directory prevents stale generated artifacts from
    # previous cases or repetitions. The checkout itself is not isolated.
    with tempfile.TemporaryDirectory(prefix="contractdelta-case-") as scratch_dir:
        scratch = Path(scratch_dir).resolve()
        def expand(s):
            return re.sub(r"\{(python|root|scratch)\}",
                          lambda m: {"python": sys.executable, "root": str(root),
                                     "scratch": str(scratch)}[m.group(1)], s)
        argv = [expand(s) for s in case.argv]
        env = {k: os.environ[k] for k in (*BASE_ENV, *case.inherit_env) if k in os.environ}
        env.update({"PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8", "PYTHONHASHSEED": "0"})
        env.update({k: expand(v) for k, v in case.env})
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
                outputs.append(canonical(data, mode, root, case, stdout=is_stdout, scratch=scratch))
        artifacts = {spec.path: _collect_artifact(spec, scratch, root, case) for spec in case.artifact}
        return Observation(result.returncode, *outputs, artifacts)


def stable_observation(case: Case, root: Path, repeat: int) -> Observation:
    first = observe(case, root)
    for n in range(1, repeat):
        if first != observe(case, root):
            raise ContractError(f"{case.id}: unstable result on repetition {n+1}; refine the contract")
    return first


def _ordered_map(fn, cases, jobs):
    if jobs == 1:
        return list(map(fn, cases))
    with ThreadPoolExecutor(max_workers=jobs, thread_name_prefix="contractdelta") as pool:
        return list(pool.map(fn, cases))


def _reference_observation(case, root, repeat):
    observation = stable_observation(case, root, repeat)
    for spec in case.artifact:
        if spec.required and not observation.artifacts[spec.path]["present"]:
            raise ContractError(f"{case.id}: required reference artifact missing: {spec.path}")
    return observation_dict(observation)


def baseline_for(cases, root, repeat, jobs=1):
    observations = _ordered_map(lambda c: _reference_observation(c, root, repeat), cases, jobs)
    return {"version": FORMAT, "cases": {
        c.id: {"fingerprint": c.fingerprint, "observation": obs}
        for c, obs in zip(cases, observations, strict=True)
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
            expected_keys = {"exit_code", "stdout", "stderr"} | ({"artifacts"} if c.artifact else set())
            if (not isinstance(obs, dict) or set(obs) != expected_keys or
                type(obs["exit_code"]) is not int or obs["exit_code"] < 0 or
                not all(isinstance(obs[k], str) for k in ("stdout", "stderr"))):
                raise ValueError(f"{c.id}: malformed observation")
            if c.artifact:
                _validate_artifact_records(c, obs["artifacts"])
        return data
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as e:
        raise ContractError(f"Invalid baseline: {e}") from e


def _validate_artifact_records(case, records):
    if not isinstance(records, dict) or set(records) != {a.path for a in case.artifact}:
        raise ValueError(f"{case.id}: invalid artifact records")
    for spec in case.artifact:
        record = records[spec.path]
        if not isinstance(record, dict) or type(record.get("present")) is not bool or record.get("mode") != spec.mode:
            raise ValueError(f"{case.id}: malformed artifact {spec.path}")
        if not record["present"]:
            if spec.required:
                raise ValueError(f"{case.id}: required baseline artifact missing: {spec.path}")
            if set(record) != {"present", "mode"}:
                raise ValueError("malformed missing artifact")
        elif spec.mode == "sha256":
            if (set(record) != {"present", "mode", "sha256", "size"} or
                    not isinstance(record["sha256"], str) or not re.fullmatch(r"[0-9a-f]{64}", record["sha256"]) or
                    type(record["size"]) is not int or not 0 <= record["size"] <= MAX_HASH_BYTES):
                raise ValueError("malformed hash artifact")
        elif set(record) != {"present", "mode", "content"} or not isinstance(record["content"], str):
            raise ValueError("malformed text artifact")


def _compare_observations(case, expected, actual):
    changed = [field for field in ("exit_code", "stdout", "stderr") if expected[field] != actual[field]]
    changed.extend("artifact:" + spec.path for spec in case.artifact
                   if expected["artifacts"][spec.path] != actual["artifacts"][spec.path])
    return {"id": case.id, "status": "regression" if changed else "pass",
            "changed": changed, "expected": expected, "actual": actual}


def _against_candidate(case, expected, candidate_root, repeat):
    try:
        actual = observation_dict(stable_observation(case, candidate_root, repeat))
        return _compare_observations(case, expected, actual)
    except (ContractError, OSError) as e:
        return {"id": case.id, "status": "error", "stage": "candidate", "error": str(e)}


def compare_cases(cases, baseline, candidate_root, repeat, jobs=1):
    def run(case):
        expected = baseline["cases"][case.id]["observation"]
        return _against_candidate(case, expected, candidate_root, repeat)
    return _ordered_map(run, cases, jobs)


def compare_roots(cases, reference_root, candidate_root, repeat, jobs=1):
    """Collect failures individually; one broken reference does not hide other cases."""
    def run(case):
        try:
            expected = _reference_observation(case, reference_root, repeat)
        except (ContractError, OSError) as e:
            return {"id": case.id, "status": "error", "stage": "baseline", "error": str(e)}
        return _against_candidate(case, expected, candidate_root, repeat)
    return _ordered_map(run, cases, jobs)
