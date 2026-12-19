# Continuous integration

The built-in repository CI tests ContractDelta on a proposed Python 3.11–3.13 and Linux/Windows/macOS matrix. For your own software, commit a reviewed baseline or prepare two clean revisions with their dependencies installed.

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
