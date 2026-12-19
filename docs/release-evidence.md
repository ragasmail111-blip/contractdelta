# Validation evidence

## v0.1 initial validation

- Local Linux/Python 3.12 development: 27 tests passed; local package installation succeeded.
- Reference vs reference: 3 passes, exit 0. Known illustrative pricing defect: 2 passes, 1 regression, exit 1.
- First GitHub Actions run: all 9 jobs passed across Ubuntu, macOS, Windows and Python 3.11, 3.12, 3.13. [Run 1](https://github.com/ragasmail111-blip/contractdelta/actions/runs/50443060392).

## v0.2 development validation

Local Linux/Python 3.12.16:

- 58 unit/integration tests passed at feature completion, including true concurrent execution, real Git commits, dirty-tree preservation, archive path safety, artifact baselines, required vs optional artifacts, report output suppression, and HTML escaping.
- The generated-artifact demonstration detected a JSON total regression and binary hash regression with unchanged stdout.
- Git-native comparison captured exact base and candidate commit identities.
- All 10 hosted CI jobs passed, including the composite-action integration. [Run 2](https://github.com/ragasmail111-blip/contractdelta/actions/runs/50444166761).

### Independent-case microbenchmark

Command: `python scripts/benchmark.py`. Sixteen independent Python subprocess cases, each simulating 25 ms of waiting per observation: both reference and candidate run for every case. Three rounds on Linux, Python 3.12.16.

| Workers | Observed elapsed seconds | Median |
| --- | --- | ---: |
| 1 | 2.0692, 2.0691, 2.0707 | 2.0692 |
| 4 | 0.5244, 0.5230, 0.5221 | 0.5230 |

The observed median speedup was approximately **3.96×**. This benchmark only validates that independent subprocess work can overlap on this environment. Actual projects, processor load, operating systems, process startup, I/O, and command dependencies will change results. It is not a production throughput claim or independent adoption evidence.

No third-party users, downloads, integrations, stars, or real-world impact metrics are claimed.

## v0.2.1 precision regression

Reproduced a first-party bug in v0.2.0: decimal values 1.12345678901234567891 and 1.12345678901234567892 both canonicalized to 1.1234567890123457. The new precision tests distinguish them. All 63 local tests passed after the fix. This is maintainer audit evidence, not a report from an independent downstream user.
