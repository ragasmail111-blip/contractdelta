"""Validate the two expected distributions and prepare release notes and hashes."""
import hashlib
import os
from pathlib import Path
import re
import tomllib


def main():
    with Path("pyproject.toml").open("rb") as f:
        version = tomllib.load(f)["project"]["version"]
    if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", version):
        raise ValueError("Release version must be X.Y.Z")
    tag = f"v{version}"
    expected = {f"contractdelta-{version}-py3-none-any.whl", f"contractdelta-{version}.tar.gz"}
    files = list(Path("dist").glob("*"))
    if {f.name for f in files} != expected or not all(f.is_file() for f in files):
        raise ValueError(f"Expected exactly these release distributions: {sorted(expected)}")
    info = Path("release-info")
    info.mkdir(exist_ok=True)
    checksums = "".join(f"{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.name}\n" for p in sorted(files))
    (info / "SHA256SUMS").write_text(checksums, encoding="utf-8", newline="\n")
    log = Path("CHANGELOG.md").read_text(encoding="utf-8")
    section = re.search(rf"(?m)^## {re.escape(version)}[^\n]*\n", log)
    if not section:
        raise ValueError("Missing changelog section")
    end = re.search(r"(?m)^## ", log[section.end():])
    body = log[section.end():section.end() + end.start()] if end else log[section.end():]
    (info / "RELEASE_NOTES.md").write_text(
        f"# ContractDelta {tag}\n\nAlpha software; see SECURITY.md for limitations.\n"
        + body + "\n## Installation\n\nDownload the wheel and run `python -m pip install contractdelta-"
        + version + "-py3-none-any.whl`. Verify the published SHA256SUMS before installation.\n",
        encoding="utf-8")
    if os.environ.get("GITHUB_OUTPUT"):
        with Path(os.environ["GITHUB_OUTPUT"]).open("a", encoding="utf-8") as f:
            f.write(f"tag={tag}\n")
    print("Prepared", tag, sorted(expected))


if __name__ == "__main__":
    main()
