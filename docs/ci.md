# Continuous integration

The built-in repository CI tests ContractDelta on a Python 3.11–3.13 and Linux/Windows/macOS matrix, and includes a separate smoke job for the reusable action. For your own software, commit a reviewed baseline or prepare two clean revisions with their dependencies installed.

Example job steps for a trusted workflow:

```yaml
- run: python -m pip install .
- run: contractdelta check --manifest contracts.toml --root . --baseline baseline.json --report reports/result.json --junit reports/junit.xml --markdown reports/summary.md
- if: always()
  uses: actions/upload-artifact@v4
  with:
    name: contractdelta-evidence
    path: reports/
    if-no-files-found: ignore
```

For two-checkout comparison, prepare both roots, using a trusted manifest from a reviewed location. Dependencies and environment must be equivalent unless their effect is deliberately under test. Avoid running candidate code on privileged runners or supplying write tokens or secrets to untrusted pull requests. Review artifacts for sensitive information before sharing them, including in automated AI workflows.

A passing check confirms only that the declared, normalized command observations match. It does not establish that the program is secure or all behavior is correct.

## Reusable composite action

The repository includes a reusable GitHub Action. The caller checks out enough Git history to resolve both refs and supplies a reviewed manifest. Use a reviewed full commit SHA in place of `main` when locking an integration.

```yaml
name: Behavior contracts
on: [pull_request]
permissions:
  contents: read
jobs:
  contractdelta:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
        with:
          fetch-depth: 0
          persist-credentials: false
      - uses: ragasmail111-blip/contractdelta@main
        with:
          manifest: contracts.toml
          base-ref: ${{ github.event.pull_request.base.sha }}
          candidate-ref: ${{ github.event.pull_request.head.sha }}
          repeat: '2'
          summary-only: 'true'
      - if: always()
        uses: actions/upload-artifact@v4
        with:
          name: contractdelta
          path: reports/contractdelta/
          if-no-files-found: ignore
```

Use this workflow **only for trusted manifests and code**, or independently isolate untrusted code in a disposable, low-privilege runner. In the example, the checked-out manifest may be changed by a pull request; do not use this pattern with secrets or elevated permissions. For a stricter policy, retrieve the trusted manifest from the reference revision after review. Do not use `pull_request_target` to run contributor code.

Inputs include `repo`, `report-dir`, `jobs`, `repeat`, `base-ref`, `candidate-ref`, `manifest`, and `summary-only` (true by default). The action installs ContractDelta with Python 3.12 and reports status-code 0, 1 or 2. It does not install dependencies for the tested projects, and it fails the step on regression or execution error. The Git snapshot exporter does not include untracked dependencies, repository metadata, links or submodule contents; use directory comparison when you need custom build environments.

The action's smoke job creates actual reference and candidate commits, runs the action expecting a regression, and verifies the generated report and action exit status.
