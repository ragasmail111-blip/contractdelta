# ContractDelta

**Catch behavioral changes before they reach users.**

ContractDelta is an early-stage, open-source, language-agnostic regression testing CLI. Declare a set of commands once, compare their behavior across two checkouts, and produce machine-readable evidence when exit codes, standard output or standard error change. It runs offline with Python 3.11+ and has no runtime dependencies.

## Why it exists

Refactors, dependency updates, and generated patches can alter command-line behavior without breaking conventional unit tests. ContractDelta adds a black-box compatibility check to existing test suites. It is designed for maintainers of CLIs, build tools, scripts, compilers and other command-driven software.

Related approaches include golden-file tests, Bats, approval testing, and tools such as reg-rs. ContractDelta's initial focus is the combination of two-checkout comparison, explicit structured-output normalization, repeatability checks, manifest fingerprints, and CI evidence in a small portable package. It is not a replacement for unit, integration, security, or performance testing.

## Quick start

From a checkout of this repository:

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

## Features in v0.1

- Compare two source trees with a shared test manifest, or compare a candidate with a stored baseline.
- Observe exit code, stdout and stderr independently.
- Preserve text whitespace except CRLF, and normalize JSON object key ordering.
- Mask explicit JSON pointers while retaining array structure; fail if the requested pointer is absent.
- Detect unstable observations through repeat runs.
- Run without a shell by default, with configurable timeouts, restricted inherited environment, and bounded output reads.
- Produce JSON evidence, JUnit XML and Markdown summaries for maintainers and CI.
- Reject changed case specifications when checking a persisted baseline.

## Documentation

- [Manifest reference](docs/manifest.md)
- [CI integration](docs/ci.md)
- [Limitations and threat model](SECURITY.md)
- [Roadmap](ROADMAP.md)
- [Contributing](CONTRIBUTING.md)

## Status

Initial alpha release. The included sample and unit/integration tests have been tested locally using Python 3.12 on Linux. The repository defines a proposed Windows, Linux and macOS CI matrix; passing local tests is not evidence that every platform has passed CI. Independent adoption and compatibility with real downstream projects remain to be evaluated. API credits are not required to use ContractDelta.

Run the test suite:

```bash
python -m pip install .
python -m unittest discover -s tests -v
```

## Safety

Run only trusted manifests and code in environments you are authorized to use. ContractDelta executes the specified programs; it is not a sandbox, network blocker, or comprehensive secret redactor. Reports and baselines contain command output and may reveal sensitive data. Review before publishing.

MIT licensed; contributions and reproducible bug reports are welcome.
