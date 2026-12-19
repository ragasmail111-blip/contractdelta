"""Illustrative generator: stdout stays the same across revisions."""
from pathlib import Path
import json
import sys

out = Path(sys.argv[1])
out.mkdir(parents=True, exist_ok=True)
(out / "invoice.json").write_text(json.dumps({"currency": "CAD", "subtotal": 1000, "tax": 50, "total": 1050}), encoding="utf-8")
(out / "index.bin").write_bytes(bytes([1, 2, 3, 4]))
print("Build complete.")
