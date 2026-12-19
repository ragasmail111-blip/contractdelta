# Downstream integration pilot process

ContractDelta welcomes real open-source integrations, but a proposed pilot is not a claim of adoption.

1. Identify a concrete issue where command or generated-file regression coverage is needed.
2. Read existing tests and contributing rules. Ask the maintainer whether a minimal test proposal would be useful.
3. Use synthetic offline fixtures; do not change production logic or require paid services.
4. Demonstrate a passing reference and a known failing candidate, with exact commands and limitations.
5. Where possible, offer the regression test in the project's existing test framework. ContractDelta can remain an optional local evidence tool rather than a new mandatory dependency.
6. Submit a focused contribution only after the maintainer's consent; respond to review.
7. Record verified integrations only after acceptance or explicit acknowledgment.

Useful initial candidates include reproducible file-generation workflows, stable JSON CLI outputs and documented behavior of local build tools. Report observations honestly, including failed or unverified integration attempts.
