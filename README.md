# ContractDelta

**Catch behavioral changes before they reach users.**

ContractDelta is an early-stage, open-source, language-agnostic regression testing CLI and GitHub Action. Declare a set of commands once, compare their behavior across two checkouts, and produce machine-readable evidence when exit codes, standard output, standard error or generated files change. It runs offline with Python 3.11+ and has no runtime dependencies.

## Why it exists

Refactors, dependency updates, and generated patches can alter command-line behavior without breaking conventional unit tests. ContractDelta adds a black-box compatibility check to existing test suites. It is designed for maintainers of CLIs, build tools, scripts, compilers and other command-driven software.

Related approaches include golden-file tests, Bats, approval testing, and tools such as reg-rs. ContractDelta's initial focus is the combination of two-checkout comparison, explicit structured-output normalization, repeatability checks, manifest fingerprints, and CI evidence in a small portable package. It is not a replacement for unit, integration, security, or performance testing.

## Quick start

Download the wheel from [GitHub Releases](https://github.com/ragasmail111-blip/contractdelta/releases), or install from a checkout of this repository. PyPI publication is separately controlled and may not yet be available.

From a checkout:

```bash
python -m pip install .
contractdelta --version
contractdelta compare --manifest examples/contracts.toml --baseline-root examples/baseline --candidate-root examples/candidate --repeat 2 --report reports/result.json --junit reports/junit.xml --markdown reports/summary.md
```

The example contains a deliberately introduced defect. It should report:
 
```text
PASS       single-item
REGRESSION multi-item
...
-  "subtotal": 1000
+  "subtotal": 250
PASS       invalid-quantity
2 passed, 1 regressions, 0 errors
```

Exit status **1 is expected** for this demo. The baseline reports the proper total and the candidate silently charges only for one item. Both return normally, so looking only at exit codes would miss the regression.

## Declare a contract

Create `contracts.toml` in a trusted location:

```toml
version = 1

[[case]]
id = "version"
argv = ["{python}", "my_tool.py", "--version"]

[[case]]
id = "json-response"
argv = ["{python}", "my_tool.py", "list", "--json"]
stdout = "json"
ignore_json = ["/generated_at"]
timeout = 10
```

Use actual commands in your own project (the snippet is illustrative). Commands are argument arrays, not shell strings. The same manifest is evaluated against both roots. Use `{python}` for the current Python interpreter and `{root}` for the absolute checkout directory.

### Compare two revisions

```bash
contractdelta compare --manifest contracts.toml --baseline-root ./before --candidate-root ./after --repeat 2 --report reports/result.json
```

Prepare dependencies and separate checkouts yourself before running. ContractDelta does not invoke Git or install project dependencies.

### Capture and enforce an approved baseline

```bash
contractdelta capture --manifest contracts.toml --root . --baseline baseline.json --repeat 2
contractdelta check --manifest contracts.toml --root . --baseline baseline.json --junit reports/junit.xml
```

Review the baseline before committing it. A changed contract fingerprint means the baseline must be intentionally recaptured; use `capture --force` only after reviewing changes.

### Compare actual Git commits

```bash
contractdelta compare-git --repo . --manifest contracts.toml --base-ref HEAD~1 --candidate-ref HEAD --repeat 2 --jobs 4 --report reports/result.json --html reports/report.html
```

This resolves both refs to full commit IDs, exports committed snapshots into disposable directories, and records the IDs in the reports. It does not modify your Git working tree. Git must be available; snapshots do not contain `.git`, untracked files, or installed dependencies, and links and special files are rejected.

### Test generated artifacts

```toml
[[case]]
id = "build"
argv = ["{python}", "build.py", "{scratch}/output"]

[[case.artifact]]
path = "output/invoice.json"
mode = "json"

[[case.artifact]]
path = "output/bundle.bin"
mode = "sha256"
```

Each repetition gets fresh scratch storage for explicit outputs. Compare text, JSON, or binary hashes; disappearance of a required reference output is a regression. Try the supplied fixture:

```bash
contractdelta compare --manifest examples/artifacts/contracts.toml --baseline-root examples/artifacts/baseline --candidate-root examples/artifacts/candidate --html reports/artifacts.html
```

The fixture should detect two changed artifacts in one failing contract, despite identical command output.

### Integrate as a GitHub Action

See [the CI guide](docs/ci.md) for a reusable action, trusted manifest guidance and evidence upload. Start with `--summary-only` for CI: it omits observation values and raw execution errors from all report formats and comparison output (IDs and paths may still disclose information).

## Features in v0.2

- Compare two source trees with a shared test manifest, or compare a candidate with a stored baseline.
- Observe exit code, stdout and stderr independently.
- Preserve text whitespace except CRLF, and normalize JSON object key ordering.
- Mask explicit JSON pointers while retaining array structure; fail if the requested pointer is absent.
- Detect unstable observations through repeat runs.
- Run without a shell by default, with configurable timeouts, restricted inherited environment, and bounded output reads.
- Produce JSON evidence, JUnit XML, Markdown summaries and standalone HTML reports.
- Compare committed Git snapshots with exact commit provenance.
- Check generated text, JSON and SHA-256 binary outputs from fresh per-run scratch directories.
- Run independent cases in parallel with stable report order, or select specific cases.
- Validate manifests without executing commands; independent reference failures do not hide other cases.
- Integrate through the bundled composite GitHub Action; no paid API is needed.
- Reject changed case specifications when checking a persisted baseline.

## Documentation

- [Manifest reference](docs/manifest.md)
- [Release and distribution workflow](docs/releasing.md)
- [Downstream integration process](docs/pilots.md)
- [Community and support](SUPPORT.md)
- [CI integration](docs/ci.md)
- [Limitations and threat model](SECURITY.md)
- [Validation evidence and benchmark](docs/release-evidence.md)
- [Roadmap](ROADMAP.md)
- [Contributing](CONTRIBUTING.md)

## Status

Alpha software. The original v0.1 CI matrix passed all nine jobs across Windows, Linux and macOS with Python 3.11–3.13. v0.2 passed all ten hosted CI jobs, including the composite-action integration; see [run 2](https://github.com/ragasmail111-blip/contractdelta/actions/runs/50444166761). v0.2.1 fixes exact JSON decimal comparisons and adds packaging; check Actions for its latest cross-platform results. Independent adoption and compatibility with real downstream projects remain to be evaluated. API credits are not required to use ContractDelta.

Run the test suite:

```bash
python -m pip install .
python -m unittest discover -s tests -v
```

## Benchmark (development fixture)

A reproducible microbenchmark of 16 independent Python subprocess cases over three rounds measured a median **2.07 seconds** with one worker and **0.52 seconds** with four workers in the Linux/Python 3.12 development environment. This is an illustrative sleep-based workload (approximately 3.96× speedup), not a production performance claim.

```bash
python scripts/benchmark.py
```

## Safety

Run only trusted manifests and code in environments you are authorized to use. ContractDelta executes the specified programs; it is not a sandbox, network blocker, or comprehensive secret redactor. Reports and baselines contain command output and may reveal sensitive data. Review before publishing.

MIT licensed; contributions and reproducible bug reports are welcome.
