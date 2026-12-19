# Contributing

Thank you for helping improve ContractDelta. The project is in alpha; independent feedback is particularly valuable.

1. Fork and clone the repository.
2. Install with `python -m pip install -e .` using Python 3.11 or newer.
3. Run `python -m unittest discover -s tests -v`.
4. Add a reproducible test for behavioral changes and update documentation.
5. Submit a focused pull request explaining the problem, expected behavior and limitations.

Please include platform, Python version, a minimal sanitized manifest, expected vs actual observations, and command exit status in bug reports. Never attach secrets or third-party private output. Keep the core dependency-free unless the maintainer explicitly approves a change.

Contributions are licensed under the repository's MIT license. Human review and passing tests are required before merging changes; AI-generated contributions should be reviewed and understood by their submitter.
