# Release and distribution

ContractDelta is distributed as an installable wheel and source distribution. The release workflow uses the version declared in pyproject.toml, builds both packages, checks packaging metadata, runs tests against the installed wheel, and publishes a prerelease with SHA-256 checksums.

## GitHub release

Review and merge the intended release changes into main. Run **Build and release** from the Actions tab. The workflow will not overwrite an existing release for the same version. The publication job has repository-scoped contents-write permission; the build job is read-only.

## PyPI: one-time setup

PyPI Trusted Publishing is intentionally manual and separate from GitHub publication. Do not paste an API key into this project.

1. Sign in to PyPI and enable the required account security.
2. Register a pending Trusted Publisher for an unused project name, or configure an existing project you administer:
   - Project name: `contractdelta`
   - GitHub owner: `ragasmail111-blip`
   - Repository: `contractdelta`
   - Workflow name: `publish.yml`
   - Environment: `pypi`
3. In GitHub's repository Settings → Environments, configure the `pypi` environment with the desired branch/protection policy (main only recommended).
4. In Actions, run **Publish release to PyPI** on main, choosing the published version tag.
5. Verify the resulting project page and installation from a fresh environment.

The PyPI job retrieves the exact release files instead of rebuilding them, verifies checksums, and requests short-lived OIDC credentials only in the dedicated publishing job. See [PyPI's official guide](https://docs.pypi.org/trusted-publishers/creating-a-project-through-oidc/).

A GitHub release does not imply PyPI publication. Only list a PyPI package in installation instructions once publication succeeds and the package is verified.
