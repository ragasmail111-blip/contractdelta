# Roadmap

This is a proposed plan, not a claim of existing users, funding or completed capabilities.

## v0.1 — Local alpha
- Command behavior comparison, baselines, output normalization, repeat checks and CI evidence.
- Example with a known regression; unit and integration tests.
- Public documentation and feedback intake.

## v0.2 — Validate adoption
- Seek feedback from maintainers of command-line tools and build systems.
- Pilot with consenting downstream projects and document reproducible integration examples.
- Prioritize failures observed by users, cross-platform compatibility, useful diff presentation and clearer environment handling.
- Establish realistic performance benchmarks.

## v0.3 — Scale maintenance responsibly
- Matrix execution with controlled parallelism, stronger file-output contracts, and opt-in build adapters.
- Add schema-versioned evidence and more structured regression summaries.
- Prototype an optional maintainer-controlled review workflow using Codex or another model: review sanitized diffs, propose missing regression cases, and help triage failures. Outputs are proposals, not auto-merged patches. Treat test output as untrusted data; no secret-bearing input or unrestricted tool access.
- Budget and throttle any paid API workflow, track quality and usage, and require human approval.

## Evidence of progress
Measure independently reproduced bugs, downstream integrations, release quality, test coverage and time saved by maintainers. Avoid synthetic engagement or unsupported usage claims.
