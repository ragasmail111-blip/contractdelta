# Security and limitations

ContractDelta executes local commands supplied by the manifest. Use only repositories and manifests you are authorized to test and run untrusted code in an independently configured isolated environment. The tool is not a sandbox. Commands can read and write files accessible to the process, start child processes and access the network.

- Argument arrays are passed to subprocess without an explicit shell. Executables such as shells, scripts, and Windows batch files can have their own interpretation rules. Do not insert untrusted strings into trusted command manifests.
- The per-stream limit bounds the amount read into memory after execution, not the amount a child process can write to temporary storage. Timeout applies to the direct child, not reliably to all descendants.
- Output and baseline files may include source code, paths, tokens or private data printed by the tested program. Environment filtering and optional root masking do not amount to comprehensive secret redaction.
- No API, telemetry, hosted service, or external network access is necessary for the tool itself.
- Parallel execution is opt-in and assumes independent cases. Commands can mutate the checkout, interfere with other cases, or leave descendants; scratch storage is not a sandbox.
- Artifact checks only read declared regular files under per-run scratch storage. Text/JSON reads and binary hashing are bounded; these limits do not bound child disk writes. Missing required reference artifacts are errors.
- Git comparisons export committed files using local Git, reject links/special paths, and apply extraction limits. The exporter does not populate submodules or dependencies and honors Git archive attributes. Archive size is checked after Git writes it. Snapshot contents are executable code, not a sandbox.
- Summary-only mode omits observation values and raw per-case errors from comparison reports and console. Case IDs, artifact names, commit identifiers, and counts still appear, and external commands may have their own side effects. It is not a general secret-redaction system.
- The GitHub Action executes the project's commands. Supply only trusted manifests and code, or isolate untrusted code with separate runner controls; no secrets or write tokens in untrusted workflows.
- The caller must arrange comparable environments. Repeat runs detect observed variation; they cannot prove determinism.
- JSON normalization intentionally ignores object order and selected values. Incorrectly chosen normalization can hide meaningful changes.

Report suspected security issues privately through the repository owner's available contact channel; avoid including sensitive data in public issues. If no private channel is configured yet, request one without disclosing details.
