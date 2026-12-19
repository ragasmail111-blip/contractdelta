"""Composite action adapter: use environment variables as single CLI arguments."""
from __future__ import annotations

import os
from pathlib import Path
import sys

from contractdelta.cli import main


def argv_from_env(env):
    summary = env["CD_SUMMARY_ONLY"].lower()
    if summary not in ("true", "false"):
        raise ValueError("summary-only must be true or false")
    report = Path(env["CD_REPORT_DIR"])
    args = ["compare-git", "--manifest", env["CD_MANIFEST"], "--repo", env["CD_REPO"],
            "--base-ref=" + env["CD_BASE"], "--candidate-ref=" + env["CD_CANDIDATE"],
            "--jobs=" + env["CD_JOBS"], "--repeat=" + env["CD_REPEAT"],
            "--report", str(report / "result.json"), "--junit", str(report / "junit.xml"),
            "--markdown", str(report / "summary.md"), "--html", str(report / "report.html")]
    if summary == "true":
        args.append("--summary-only")
    return args


def run(*, record_only=False):
    try:
        args = argv_from_env(os.environ)
    except (KeyError, ValueError) as e:
        print(f"Invalid ContractDelta action configuration: {e}", file=sys.stderr)
        code = 2
    else:
        # argparse errors can raise SystemExit before main returns.
        try:
            code = main(args)
        except SystemExit as e:
            code = int(e.code or 0)
    if os.environ.get("GITHUB_OUTPUT"):
        with Path(os.environ["GITHUB_OUTPUT"]).open("a", encoding="utf-8") as f:
            f.write(f"status-code={code}\n")
    return 0 if record_only else code


if __name__ == "__main__":
    if sys.argv[1:] not in ([], ["--record-only"]):
        raise SystemExit(2)
    raise SystemExit(run(record_only="--record-only" in sys.argv[1:]))
