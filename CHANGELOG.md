# Changelog

## 0.2.1 — Release packaging and JSON precision

- Fix a confirmed comparator defect: high-precision JSON number differences could previously be rounded away.
- Preserve exact decimal digits, including underflow values, while retaining ordinary canonical output.
- Add tests for adjacent high-precision numbers, equivalent representations, ordinary JSON and numeric overflow.
- Add validated wheel/source distribution releases, SHA-256 checksums, and a manual keyless PyPI publishing workflow.
- Add release instructions and a community support and downstream pilot process.

Existing baselines involving previously rounded high-precision JSON may need review and intentional recapture. This is a correctness fix, not an ordinary comparison-mode change.

## 0.2.0 — Git and generated-file contracts

- Git-native comparisons export exact commit snapshots without altering the working tree.
- Generated text/JSON and binary SHA-256 artifact contracts use new scratch storage for each run.
- Optional parallel independent execution and targeted case selection.
- Manifest validation without execution; continue reporting after individual reference errors.
- Standalone HTML report and opt-in summary-only mode across report types.
- Reusable GitHub composite action with a known-regression smoke workflow.
- Preserve compatible v0.1 fingerprints; expand unit/integration testing and publish a measured illustrative microbenchmark.

## 0.1.0 — Initial alpha

- Compare candidate command observations with reference checkout or persisted baseline.
- Normalize text and JSON, optionally mask explicit JSON fields and root paths.
- Detect repeated-run variability, timeouts, execution failures and stale contract definitions.
- Export JSON, JUnit XML, and Markdown reports.
- Include example project, tests, CI workflow and documentation.

Known limits are documented in SECURITY.md. No independent downstream usage is claimed.
