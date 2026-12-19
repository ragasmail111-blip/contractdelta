# Roadmap

This is a proposed plan, not a claim of existing users, funding or completed capabilities.

## v0.1 — Local alpha
- Command behavior comparison, baselines, output normalization, repeat checks and CI evidence.
- Example with a known regression; unit and integration tests.
- Public documentation and feedback intake.

## v0.2 — Expanded alpha (implemented)
- Direct Git commit snapshots and provenance.
- Generated-file contracts and fresh scratch directories.
- Opt-in parallel execution, targeted case selection, validation and HTML evidence.
- Summary-only reports and a reusable composite GitHub Action.

## v0.3 — Validate adoption
- Seek feedback from maintainers of command-line tools and build systems.
- Pilot with consenting downstream projects and document reproducible integration examples.
- Prioritize failures observed by users, cross-platform compatibility, useful diff presentation and clearer environment handling.
- Establish realistic performance benchmarks.

## v0.4 — Scale maintenance responsibly
- Opt-in build adapters, richer contracts for directory trees, and cross-language examples based on real downstream feedback.
- Add schema-versioned evidence and more structured regression summaries.
- Prototype an optional maintainer-controlled review workflow using Codex or another model: review sanitized diffs, propose missing regression cases, and help triage failures. Outputs are proposals, not auto-merged patches. Treat test output as untrusted data; no secret-bearing input or unrestricted tool access.
- Budget and throttle any paid API workflow, track quality and usage, and require human approval.

## Evidence of progress
Measure independently reproduced bugs, downstream integrations, release quality, test coverage and time saved by maintainers. Avoid synthetic engagement or unsupported usage claims.
