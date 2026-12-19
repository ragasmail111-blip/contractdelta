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
| timeout | 15.0 | Seconds per command, >0 and <=600 |
| inherit_env | [] | Additional environment variable names to pass through |
| env | {} | Explicit environment overrides; supports placeholders |

Arguments and explicit environment values can contain `{python}` and `{root}`. The case fingerprint includes all case settings, including order of arrays; it changes if the declared behavior contract changes.

JSON uses standard parsing, rejects duplicate object keys and non-finite values, sorts object keys and preserves array order. Explicit pointer values are replaced with null, including list indices, so list lengths and key presence remain meaningful. Missing pointers are errors; parent/child overlapping ignore paths should be avoided. Text retains whitespace except CRLF to LF normalization. Outputs must decode as UTF-8. There is no binary comparator in v0.1.

The default child environment includes available PATH, SystemRoot, WINDIR, PATHEXT, COMSPEC, TMP, TEMP and TMPDIR and sets Python UTF-8 and a fixed Python hash seed. Other inherited variables must be explicitly requested. This is a reproducibility convenience, **not** a security boundary.

## Exit codes

- 0: capture succeeded, or every comparison passed.
- 1: at least one observed behavioral regression, no execution errors.
- 2: invalid configuration, unusable baseline, unstable output or execution error.

A nonzero exit from the command being compared may be valid expected behavior. Execution errors, timeouts, terminated processes and unsupported output are distinct.

## Report format

The JSON report stores format version, status counts, and per-case results. Successful comparisons provide expected and actual observables and changed fields, while errors provide a reason. Full output is included, so treat the report as potentially sensitive. JUnit and Markdown offer smaller summaries; terminal display is truncated and control characters are escaped.
