"""Read committed Git snapshots without modifying the caller's working tree."""
from __future__ import annotations

from contextlib import contextmanager
from pathlib import Path, PurePosixPath, PureWindowsPath
import os
import re
import shutil
import subprocess
import tarfile
import tempfile

from .core import ContractError

MAX_ARCHIVE_BYTES = 512 * 1024 * 1024
MAX_ARCHIVE_ENTRIES = 100_000


def _git(repo: Path, args: list[str], output):
    # Always use argument vectors. --end-of-options in rev-parse protects option-like refs.
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith("GIT_")}
    try:
        result = subprocess.run(["git", "-C", str(repo), *args], stdout=output, env=env,
                                stderr=subprocess.PIPE, timeout=120, check=False)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise ContractError(f"Git invocation failed: {e}") from e
    if result.returncode:
        msg = result.stderr.decode("utf-8", "replace").strip()[:1000]
        raise ContractError(f"Git {args[0]} failed: {msg}")
    return result.stdout


def resolve_commit(repo: Path, ref: str) -> str:
    raw = _git(repo, ["rev-parse", "--verify", "--end-of-options", ref + "^{commit}"], subprocess.PIPE)
    sha = raw.decode("ascii", "replace").strip()
    if not re.fullmatch(r"(?:[0-9a-f]{40}|[0-9a-f]{64})", sha):
        raise ContractError("Git did not resolve a full commit ID")
    return sha


def _extract_archive(f, destination: Path):
    """Extract regular files and directories only; reject links and ambiguous paths."""
    destination = destination.resolve()
    total, count = 0, 0
    seen = set()
    try:
        with tarfile.open(fileobj=f, mode="r:") as archive:
            for member in archive:
                count += 1
                total += member.size
                if count > MAX_ARCHIVE_ENTRIES or total > MAX_ARCHIVE_BYTES:
                    raise ContractError("Git snapshot exceeds extraction limits")
                name = member.name
                posix, windows = PurePosixPath(name), PureWindowsPath(name)
                if (not posix.parts or posix.is_absolute() or windows.drive or windows.root or
                    ".." in posix.parts or "\\" in name or
                    any(":" in part or part.endswith((" ", ".")) or PureWindowsPath(part).is_reserved()
                        for part in posix.parts)):
                    raise ContractError(f"Unsafe or nonportable Git archive path: {name!r}")
                key = posix.as_posix()
                collision_key = key.casefold()
                if collision_key in seen:
                    raise ContractError(f"Duplicate or case-colliding archive path: {name!r}")
                seen.add(collision_key)
                path = destination.joinpath(*posix.parts)
                if not path.resolve().is_relative_to(destination):
                    raise ContractError("Archive path escapes extraction root")
                if member.isdir():
                    path.mkdir(parents=True, exist_ok=True)
                elif member.isfile():
                    path.parent.mkdir(parents=True, exist_ok=True)
                    with archive.extractfile(member) as source, path.open("xb") as target:
                        shutil.copyfileobj(source, target)
                    if os.name != "nt":
                        path.chmod(0o755 if member.mode & 0o111 else 0o644)
                else:
                    raise ContractError(f"Unsupported archive entry (links/special files): {name!r}")
    except (tarfile.TarError, OSError, ValueError) as e:
        raise ContractError(f"Cannot extract Git snapshot: {e}") from e


@contextmanager
def snapshot(repo: Path, sha: str):
    """Extract an immutable-identity commit into a temporary writable directory."""
    if not re.fullmatch(r"(?:[0-9a-f]{40}|[0-9a-f]{64})", sha):
        raise ContractError("snapshot requires a resolved commit hash")
    with tempfile.TemporaryDirectory(prefix="contractdelta-git-") as tmp:
        root = Path(tmp) / "source"
        root.mkdir()
        with tempfile.TemporaryFile() as archive:
            _git(repo, ["archive", "--format=tar", sha], archive)
            archive.seek(0, os.SEEK_END)
            if archive.tell() > MAX_ARCHIVE_BYTES:
                raise ContractError("Git archive exceeds size limit")
            archive.seek(0)
            _extract_archive(archive, root)
        yield root
