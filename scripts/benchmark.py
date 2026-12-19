"""Reproducible microbenchmark of independent local command cases.

This simulates slow subprocesses; it does not measure production throughput.
"""
from pathlib import Path
from statistics import median
import argparse
import json
import platform
import tempfile
from time import perf_counter

from contractdelta.core import Case, compare_roots


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cases", type=int, default=16, choices=range(4, 65))
    parser.add_argument("--rounds", type=int, default=3, choices=range(1, 6))
    args = parser.parse_args()
    cases = [Case(f"case-{i:03}", ("{python}", "-c", "import time; time.sleep(0.025); print('ok')"))
             for i in range(args.cases)]
    samples = {"1": [], "4": []}
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        for _ in range(args.rounds):
            for jobs in (1, 4):
                start = perf_counter()
                result = compare_roots(cases, root, root, 1, jobs)
                samples[str(jobs)].append(perf_counter() - start)
                if any(r["status"] != "pass" for r in result):
                    raise RuntimeError("Benchmark correctness check failed")
    medians = {key: median(value) for key, value in samples.items()}
    print(json.dumps({"benchmark": "simulated independent subprocess cases",
                      "python": platform.python_version(), "platform": platform.system(),
                      "cases": args.cases, "rounds": args.rounds, "seconds": samples,
                      "median_seconds": medians, "speedup": medians["1"] / medians["4"]},
                     indent=2))


if __name__ == "__main__":
    main()
