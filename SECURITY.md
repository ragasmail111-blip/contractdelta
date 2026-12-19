# Security and limitations

ContractDelta executes local commands supplied by the manifest. Use only repositories and manifests you are authorized to test and run untrusted code in an independently configured isolated environment. The tool is not a sandbox. Commands can read and write files accessible to the process, start child processes and access the network.

- Argument arrays are passed to subprocess without an explicit shell. Executables such as shells, scripts, and Windows batch files can have their own interpretation rules. Do not insert untrusted strings into trusted command manifests.
- The per-stream limit bounds the amount read into memory after execution, not the amount a child process can write to temporary storage. Timeout applies to the direct child, not reliably to all descendants.
- Output and baseline files may include source code, paths, tokens or private data printed by the tested program. Environment filtering and optional root masking do not amount to comprehensive secret redaction.
- No API, telemetry, hosted service, or external network access is necessary for the tool itself.
- The initial release is sequential, text/JSON only, and requires the caller to arrange comparable environments. Repeat runs detect observed variation; they cannot prove determinism.
- JSON normalization intentionally ignores object order and selected values. Incorrectly chosen normalization can hide meaningful changes.

Report suspected security issues privately through the repository owner's available contact channel; avoid including sensitive data in public issues. If no private channel is configured yet, request one without disclosing details.
