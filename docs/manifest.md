# Manifest reference (format 1)

The TOML document contains exactly `version = 1` and one or more `[[case]]` tables. IDs must be unique and match `[A-Za-z0-9][A-Za-z0-9_.-]{0,79}`.

| Field | Default | Meaning |
|---|---|---|
| id | Required | Stable case identifier |
| argv | Required | Nonempty argument array, no shell interpolation |
| cwd | "." | Directory relative to checkout root; must resolve inside root |
| stdin | "" | UTF-8 input |
| stdout | "text" | Output comparator, text or json |
| stderr | "text" | Output comparator, text or json |
| ignore_json | [] | JSON pointers in stdout, only for stdout=json |
| normalize_root | false | Replace exact checkout-root string occurrences with <ROOT> in text and JSON string values |
| normalize_scratch | false | Replace per-run scratch path with <SCRATCH> in normalized output |
| artifact | [] | Generated-file contracts, each defined with a nested [[case.artifact]] table |
| timeout | 15.0 | Seconds per command, >0 and <=600 |
| inherit_env | [] | Additional environment variable names to pass through |
| env | {} | Explicit environment overrides; supports placeholders |

Arguments and explicit environment values can contain `{python}`, `{root}` and `{scratch}`. Scratch is a fresh temporary directory for each execution; create required parent directories in your command. The case fingerprint includes all case settings, including order of arrays; it changes if the declared behavior contract changes.

JSON uses standard parsing, rejects duplicate object keys and non-finite or overflow values, sorts object keys and preserves array order. From v0.2.1 high-precision decimal differences are preserved; earlier baselines containing numbers that were rounded require review and intentional recapture. Explicit pointer values are replaced with null, including list indices, so list lengths and key presence remain meaningful. Missing pointers are errors; parent/child overlapping ignore paths should be avoided. Text retains whitespace except CRLF to LF normalization. Outputs must decode as UTF-8. There is no binary comparator in v0.1.

The default child environment includes available PATH, SystemRoot, WINDIR, PATHEXT, COMSPEC, TMP, TEMP and TMPDIR and sets Python UTF-8 and a fixed Python hash seed. Other inherited variables must be explicitly requested. This is a reproducibility convenience, **not** a security boundary.

## Generated-file contracts

```toml
[[case.artifact]]
path = "output/report.json"
mode = "json"
ignore_json = ["/created_at"]
required = true
```

Paths are relative to the per-execution scratch directory (not cwd). Use portable filenames made of letters, digits, dots, hyphens and underscores, separated by forward slashes; absolute paths, traversal, reserved Windows names, symlinks, and case-colliding names are rejected. At most 32 artifact contracts per case are allowed. Text/JSON artifacts are limited to 1 MiB of input, SHA-256 artifacts to 64 MiB. Text and JSON use the same normalization as command output; each JSON artifact has its own mask list. Hash mode compares digest and byte count, not file content.

A required artifact must exist in the reference. If it disappears in a candidate, the case reports a regression. Optional missing artifacts are recorded as missing; absent on both sides is a pass. No artifact may be a directory or a symbolic link. Scratch data is removed after the observation.

## Commands and case selection

- `validate --manifest contracts.toml` checks configuration without running commands.
- `capture`, `check`, `compare` and `compare-git` support `--repeat N` and opt-in `--jobs N` (1–32). Parallel cases must not mutate shared checkout state or depend on execution order.
- `check`, `compare` and `compare-git` accept repeated `--case ID` to select cases. A stored baseline must still match the complete manifest.
- `compare-git` requires a local Git installation and exports tracked snapshots only; it records exact commit IDs in JSON/Markdown/HTML.

Existing v0.1 baselines without the new settings retain their case fingerprints. Adding new fields to a case requires intentional recapture as before.

## Exit codes

- 0: capture succeeded, or every comparison passed.
- 1: at least one observed behavioral regression, no execution errors.
- 2: invalid configuration, unusable baseline, unstable output or execution error.

A nonzero exit from the command being compared may be valid expected behavior. Execution errors, timeouts, terminated processes and unsupported output are distinct.

## Report format

The JSON report stores format version, status counts, and per-case results. Successful comparisons provide expected and actual observables and changed fields, while errors provide a reason. Full output is included, so treat the report as potentially sensitive. JUnit, Markdown and standalone HTML offer smaller summaries; terminal display is truncated and control characters are escaped. With `--summary-only`, JSON, JUnit, HTML and console output omit observation values and raw error details; IDs, changed fields, stage and commit hashes remain. This reduces accidental disclosure but is not a general redactor.
