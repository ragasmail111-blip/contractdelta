"""CLI, baseline artifacts, concise console output and CI reports."""
from __future__ import annotations
import argparse
from collections import Counter
from contextlib import ExitStack
from html import escape
import difflib
import json
import os
from pathlib import Path
import sys
import tempfile
import xml.etree.ElementTree as ET

from . import __version__
from .core import ContractError, baseline_for, compare_cases, compare_roots, load_manifest, read_baseline
from .gitops import resolve_commit, snapshot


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


def _delta_values(result, field):
    if field.startswith("artifact:"):
        path = field.split(":", 1)[1]
        a, b = (result[key]["artifacts"][path] for key in ("expected", "actual"))
        if ("content" in a and "content" in b):
            return a["content"], b["content"]
        return json_text(a), json_text(b)
    return result["expected"][field], result["actual"][field]


def short_diff(result, limit=30, summary_only=False):
    if result["status"] == "error":
        stage = result.get("stage", "execution")
        return f"{stage} error (details withheld)" if summary_only else safe(f"{stage}: {result['error']}")
    if summary_only:
        return "Changed: " + ", ".join(result["changed"])
    lines = []
    for field in result["changed"]:
        a, b = _delta_values(result, field)
        if field == "exit_code":
            lines.append(f"exit_code: {a} -> {b}")
        else:
            # Keep the user-visible diff bounded even for very large repetitive text.
            if len(a.splitlines()) + len(b.splitlines()) > 4000:
                lines.append(f"{field}: large difference; see JSON report")
                continue
            a_lines = a.splitlines(keepends=True)
            b_lines = b.splitlines(keepends=True)
            diff = difflib.unified_diff(a_lines, b_lines, f"baseline/{field}", f"candidate/{field}", n=2)
            for line in diff:
                lines.append(line)
                if line[:1] in ("+", "-", " ") and not line.endswith("\n"):
                    lines.append("\\ No newline at end of file")
                if len(lines) > limit:
                    break
        if len(lines) > limit:
            break
    if len(lines) > limit:
        lines = lines[:limit] + ["... (full observations in JSON report)"]
    rendered = "\n".join(line.rstrip("\n") for line in lines)
    return safe(rendered[:12000] + ("\n... (truncated)" if len(rendered) > 12000 else ""))


def junit(results, summary_only=False):
    counts = Counter(r["status"] for r in results)
    root = ET.Element("testsuite", name="contractdelta", tests=str(len(results)),
                      failures=str(counts["regression"]), errors=str(counts["error"]))
    for result in results:
        node = ET.SubElement(root, "testcase", classname="contractdelta", name=result["id"])
        if result["status"] != "pass":
            sub = ET.SubElement(node, "failure" if result["status"] == "regression" else "error",
                                message=result["status"])
            sub.text = short_diff(result, summary_only=summary_only)
    return ET.tostring(root, encoding="unicode") + "\n"


def markdown(results, provenance=None):
    counts = Counter(r["status"] for r in results)
    lines = ["# ContractDelta results", "",
             f"{counts['pass']} passed · {counts['regression']} regressions · {counts['error']} errors", ""]
    if provenance:
        lines += [f"Base: `{provenance['baseline_commit']}`", f"Candidate: `{provenance['candidate_commit']}`", ""]
    lines += ["| Case | Status | Changed fields |", "|---|---|---|"]
    for r in results:
        lines.append(f"| `{r['id']}` | {r['status']} | {', '.join(r.get('changed', [])) or '—'} |")
    return "\n".join(lines) + "\n"


def html_report(results, summary_only=False, provenance=None):
    counts = Counter(r["status"] for r in results)
    headings = {"pass": "Passed", "regression": "Regressions", "error": "Errors"}
    metrics = "".join(f'<article><strong>{counts[k]}</strong><span>{v}</span></article>'
                      for k, v in headings.items())
    ref = ""
    if provenance:
        ref = ("<p>Base <code>" + escape(provenance["baseline_commit"]) +
               "</code><br>Candidate <code>" + escape(provenance["candidate_commit"]) + "</code></p>")
    rows = []
    for result in results:
        status = result["status"]
        details = ""
        if status != "pass":
            details = "<pre>" + escape(short_diff(result, limit=100, summary_only=summary_only)) + "</pre>"
        rows.append(f'<details class="{status}"' + (" open" if status != "pass" else "") + '>'
                    f'<summary><code>{escape(result["id"])}</code><span>{escape(status.upper())}</span></summary>'
                    + details + "</details>")
    privacy = "Observation values omitted." if summary_only else "Contains command output; review before sharing."
    return """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>ContractDelta regression report</title>
<style>
:root{color-scheme:light dark;--surface:#f7f8fa;--panel:#fff;--ink:#1c2630;--muted:#526373;--border:#dce2e8;--pass:#127143;--reg:#ad3539;--err:#9b5b00}
@media(prefers-color-scheme:dark){:root{--surface:#111820;--panel:#1c2732;--ink:#e8edf3;--muted:#a9bbcb;--border:#354555;--pass:#75d6a1;--reg:#ff9ba0;--err:#f9bc66}}
*{box-sizing:border-box}body{margin:0;font:16px/1.5 system-ui,sans-serif;background:var(--surface);color:var(--ink)}
main{width:min(900px,100% - 40px);margin:48px auto}h1{font-size:2rem;line-height:1.2;margin:0 0 8px}p{color:var(--muted);overflow-wrap:anywhere}
.metrics{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:12px;margin:28px 0}
article,details{border:1px solid var(--border);border-radius:12px;background:var(--panel)}
article{padding:18px}article strong{display:block;font-size:2rem}article span{color:var(--muted)}
details{margin:10px 0;overflow:hidden}summary{padding:14px;cursor:pointer;overflow-wrap:anywhere}
summary span{float:right;font-weight:700;font-size:.8rem;letter-spacing:.03em;margin:4px 0 0 8px}
.pass summary span{color:var(--pass)}.regression summary span{color:var(--reg)}.error summary span{color:var(--err)}
pre{margin:0;padding:16px;border-top:1px solid var(--border);white-space:pre-wrap;overflow-wrap:anywhere;font-size:13px;background:var(--surface)}
:focus-visible{outline:3px solid var(--ink);outline-offset:-4px}
@media(max-width:430px){main{width:calc(100% - 24px);margin:22px auto}article{padding:10px}article strong{font-size:1.5rem}article span{font-size:.8rem}}
</style></head><body><main><h1>ContractDelta regression report</h1><p>""" + escape(privacy) + "</p>" + ref + '<section class="metrics" aria-label="Results">' + metrics + '</section><h2>Cases</h2>' + "".join(rows) + "</main></body></html>\n"


def bounded_int(value, low, high, name):
    try:
        n = int(value)
    except ValueError:
        raise argparse.ArgumentTypeError(f"{name} must be an integer") from None
    if not low <= n <= high:
        raise argparse.ArgumentTypeError(f"{name} must be {low}–{high}")
    return n


def repeat_count(value):
    return bounded_int(value, 1, 10, "repeat")


def jobs_count(value):
    return bounded_int(value, 1, 32, "jobs")


def parser():
    p = argparse.ArgumentParser(prog="contractdelta", description="Detect behavioral changes across software revisions.")
    p.add_argument("--version", action="version", version=__version__)
    sub = p.add_subparsers(dest="action", required=True)
    for action in ("validate", "capture", "check", "compare", "compare-git"):
        q = sub.add_parser(action)
        q.add_argument("--manifest", type=Path, default=Path("contracts.toml"))
        if action == "validate":
            continue
        q.add_argument("--repeat", type=repeat_count, default=1, help="Require identical observations across N runs")
        q.add_argument("--jobs", type=jobs_count, default=1, help="Opt in to parallel independent cases")
        if action in ("capture", "check"):
            q.add_argument("--root", type=Path, default=Path("."))
            q.add_argument("--baseline", type=Path, default=Path("baseline.json"))
        elif action == "compare":
            q.add_argument("--baseline-root", type=Path, required=True)
            q.add_argument("--candidate-root", type=Path, required=True)
        else:
            q.add_argument("--repo", type=Path, default=Path("."))
            q.add_argument("--base-ref", required=True)
            q.add_argument("--candidate-ref", default="HEAD")
        if action == "capture":
            q.add_argument("--force", action="store_true", help="Replace an existing baseline")
        else:
            q.add_argument("--case", action="append", default=[], help="Run only the named case (repeatable)")
            q.add_argument("--report", type=Path, help="Write JSON evidence")
            q.add_argument("--junit", type=Path, help="Write JUnit XML")
            q.add_argument("--markdown", type=Path, help="Write Markdown summary")
            q.add_argument("--html", type=Path, help="Write a self-contained HTML report")
            q.add_argument("--summary-only", action="store_true", help="Omit observations and error values from reports and console")
    return p


def _summary_result(result):
    return {k: result[k] for k in ("id", "status", "changed", "stage") if k in result}


def _emit_results(args, results, provenance=None):
    counts = Counter(r["status"] for r in results)
    for result in results:
        print(f"{result['status'].upper():10} {result['id']}")
        if result["status"] != "pass":
            print(short_diff(result, summary_only=args.summary_only))
    print(f"{counts['pass']} passed, {counts['regression']} regressions, {counts['error']} errors")
    if args.report:
        report = {"version": 1, "counts": {s: counts[s] for s in ("pass", "regression", "error")},
                  "summary_only": args.summary_only,
                  "results": [_summary_result(r) for r in results] if args.summary_only else results}
        if provenance:
            report["provenance"] = provenance
        atomic_text(args.report, json_text(report))
    if args.junit:
        atomic_text(args.junit, junit(results, args.summary_only))
    if args.markdown:
        atomic_text(args.markdown, markdown(results, provenance))
    if args.html:
        atomic_text(args.html, html_report(results, args.summary_only, provenance))
    return 2 if counts["error"] else (1 if counts["regression"] else 0)


def main(argv=None):
    args = parser().parse_args(argv)
    try:
        all_cases = load_manifest(args.manifest)
        if args.action == "validate":
            print(f"Valid manifest: {len(all_cases)} contracts")
            for case in all_cases:
                print(f"  {case.id} ({len(case.artifact)} artifact contracts)")
            return 0
        outputs = [getattr(args, n, None) for n in ("report", "junit", "markdown", "html")]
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
            data = baseline_for(all_cases, args.root, args.repeat, args.jobs)
            atomic_text(args.baseline, json_text(data))
            print(f"Captured {len(all_cases)} contracts into {args.baseline}")
            return 0
        selected = set(args.case)
        unknown = selected - {c.id for c in all_cases}
        if unknown:
            raise ContractError(f"Unknown cases: {', '.join(sorted(unknown))}")
        cases = [c for c in all_cases if not selected or c.id in selected]
        provenance = None
        if args.action == "check":
            baseline = read_baseline(args.baseline, all_cases)
            results = compare_cases(cases, baseline, args.root, args.repeat, args.jobs)
        elif args.action == "compare":
            results = compare_roots(cases, args.baseline_root, args.candidate_root, args.repeat, args.jobs)
        else:
            base = resolve_commit(args.repo, args.base_ref)
            candidate = resolve_commit(args.repo, args.candidate_ref)
            provenance = {"baseline_commit": base, "candidate_commit": candidate}
            with ExitStack() as stack:
                reference = stack.enter_context(snapshot(args.repo, base))
                candidate_root = stack.enter_context(snapshot(args.repo, candidate))
                results = compare_roots(cases, reference, candidate_root, args.repeat, args.jobs)
        return _emit_results(args, results, provenance)
    except (ContractError, OSError) as e:
        message = "operation failed (details withheld)" if getattr(args, "summary_only", False) else safe(str(e))
        print(f"contractdelta: {message}", file=sys.stderr)
        return 2
