"""CLI, baseline artifacts, concise console output and CI reports."""
from __future__ import annotations
import argparse
from collections import Counter
import difflib
import json
import os
from pathlib import Path
import sys
import tempfile
import xml.etree.ElementTree as ET

from . import __version__
from .core import ContractError, baseline_for, compare_cases, load_manifest, read_baseline


def atomic_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".contractdelta-", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def json_text(obj):
    return json.dumps(obj, ensure_ascii=True, sort_keys=True, indent=2) + "\n"


def safe(s):
    # Escape all control/format characters, including terminal escape codes.
    return "".join(ch if ch.isprintable() or ch in "\n\t" else ascii(ch)[1:-1] for ch in s)


def short_diff(result, limit=30):
    if result["status"] == "error":
        return safe(result["error"])
    lines = []
    for field in result["changed"]:
        a, b = result["expected"][field], result["actual"][field]
        if field == "exit_code":
            lines.append(f"exit_code: {a} -> {b}")
        else:
            lines.extend(difflib.unified_diff(a.splitlines(keepends=True), b.splitlines(keepends=True),
                                               f"baseline/{field}", f"candidate/{field}", n=2))
    if len(lines) > limit:
        lines = lines[:limit] + ["... (full observations in JSON report)"]
    rendered = "\n".join(line.rstrip("\n") for line in lines)
    return safe(rendered[:12000] + ("\n... (truncated)" if len(rendered) > 12000 else ""))


def junit(results):
    counts = Counter(r["status"] for r in results)
    root = ET.Element("testsuite", name="contractdelta", tests=str(len(results)),
                      failures=str(counts["regression"]), errors=str(counts["error"]))
    for result in results:
        node = ET.SubElement(root, "testcase", classname="contractdelta", name=result["id"])
        if result["status"] != "pass":
            sub = ET.SubElement(node, "failure" if result["status"] == "regression" else "error",
                                message=result["status"])
            sub.text = short_diff(result)
    return ET.tostring(root, encoding="unicode") + "\n"


def markdown(results):
    counts = Counter(r["status"] for r in results)
    lines = ["# ContractDelta results", "",
             f"{counts['pass']} passed · {counts['regression']} regressions · {counts['error']} errors",
             "", "| Case | Status | Changed fields |", "|---|---|---|"]
    for r in results:
        lines.append(f"| `{r['id']}` | {r['status']} | {', '.join(r.get('changed', [])) or '—'} |")
    return "\n".join(lines) + "\n"


def repeat_count(value):
    try:
        n = int(value)
    except ValueError:
        raise argparse.ArgumentTypeError("repeat must be an integer") from None
    if not 1 <= n <= 10:
        raise argparse.ArgumentTypeError("repeat must be 1–10")
    return n


def parser():
    p = argparse.ArgumentParser(prog="contractdelta", description="Detect behavioral changes across software revisions.")
    p.add_argument("--version", action="version", version=__version__)
    sub = p.add_subparsers(dest="action", required=True)
    for action in ("capture", "check", "compare"):
        q = sub.add_parser(action)
        q.add_argument("--manifest", type=Path, default=Path("contracts.toml"))
        q.add_argument("--repeat", type=repeat_count, default=1, help="Require identical observations across N runs")
        if action != "compare":
            q.add_argument("--root", type=Path, default=Path("."))
            q.add_argument("--baseline", type=Path, default=Path("baseline.json"))
        else:
            q.add_argument("--baseline-root", type=Path, required=True)
            q.add_argument("--candidate-root", type=Path, required=True)
        if action == "capture":
            q.add_argument("--force", action="store_true", help="Replace an existing baseline")
        else:
            q.add_argument("--report", type=Path, help="Write full JSON evidence")
            q.add_argument("--junit", type=Path, help="Write JUnit XML")
            q.add_argument("--markdown", type=Path, help="Write Markdown summary")
    return p


def main(argv=None):
    args = parser().parse_args(argv)
    try:
        cases = load_manifest(args.manifest)
        outputs = [getattr(args, n, None) for n in ("report", "junit", "markdown")]
        paths = [p.resolve() for p in outputs if p is not None]
        protected = {args.manifest.resolve()}
        if hasattr(args, "baseline"):
            protected.add(args.baseline.resolve())
        if len(paths) != len(set(paths)) or set(paths) & protected:
            raise ContractError("Report paths must be distinct from each other, manifest and baseline")
        if args.action == "capture":
            if args.baseline.resolve() == args.manifest.resolve():
                raise ContractError("Baseline must not overwrite manifest")
            if args.baseline.exists() and not args.force:
                raise ContractError("Baseline exists; use --force only for an approved update")
            data = baseline_for(cases, args.root, args.repeat)
            atomic_text(args.baseline, json_text(data))
            print(f"Captured {len(cases)} contracts into {args.baseline}")
            return 0
        if args.action == "check":
            baseline = read_baseline(args.baseline, cases)
            root = args.root
        else:
            baseline = baseline_for(cases, args.baseline_root, args.repeat)
            root = args.candidate_root
        results = compare_cases(cases, baseline, root, args.repeat)
        counts = Counter(r["status"] for r in results)
        for result in results:
            print(f"{result['status'].upper():10} {result['id']}")
            if result["status"] != "pass":
                print(short_diff(result))
        print(f"{counts['pass']} passed, {counts['regression']} regressions, {counts['error']} errors")
        if args.report:
            atomic_text(args.report, json_text({"version": 1, "counts": dict(counts), "results": results}))
        if args.junit:
            atomic_text(args.junit, junit(results))
        if args.markdown:
            atomic_text(args.markdown, markdown(results))
        return 2 if counts["error"] else (1 if counts["regression"] else 0)
    except (ContractError, OSError) as e:
        print(f"contractdelta: {safe(str(e))}", file=sys.stderr)
        return 2
