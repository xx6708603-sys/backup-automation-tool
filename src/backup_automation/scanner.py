"""Filesystem scanning and SHA-256 hashing."""
from __future__ import annotations

import hashlib
from dataclasses import dataclass
from pathlib import Path

_CHUNK = 65536


@dataclass(frozen=True)
class FileInfo:
    rel_path: str
    size: int
    sha256: str


def hash_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while True:
            chunk = handle.read(_CHUNK)
            if not chunk:
                break
            digest.update(chunk)
    return digest.hexdigest()


def scan_directory(root: Path) -> list[FileInfo]:
    """Recursively scan *root* and return sorted file info.

    Symlinked files and directories are skipped so a backup never
    silently follows a link outside the source tree. Empty
    directories are not represented.
    """
    root = Path(root)
    if not root.exists():
        raise FileNotFoundError(f"source directory does not exist: {root}")
    if not root.is_dir():
        raise NotADirectoryError(f"source is not a directory: {root}")
    results: list[FileInfo] = []
    for path in sorted(root.rglob("*")):
        if path.is_symlink():
            continue
        if not path.is_file():
            continue
        rel = path.relative_to(root).as_posix()
        results.append(FileInfo(rel_path=rel, size=path.stat().st_size, sha256=hash_file(path)))
    results.sort(key=lambda item: item.rel_path)
    return results
