"""Backup integrity verification by per-file SHA-256 re-check."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from .engine import get_backup, resolve_physical_file
from .manifest import Manifest
from .scanner import hash_file


@dataclass(frozen=True)
class VerifyReport:
    backup_id: str
    total: int
    ok: list[str]
    corrupted: list[str]
    missing: list[str]

    @property
    def is_healthy(self) -> bool:
        return not self.corrupted and not self.missing

    def to_dict(self) -> dict:
        return {
            "backup_id": self.backup_id,
            "total": self.total,
            "ok_count": len(self.ok),
            "corrupted": self.corrupted,
            "missing": self.missing,
            "healthy": self.is_healthy,
        }


def verify_backup(dest_root: Path, backup_id: str | None = None) -> VerifyReport:
    """Re-hash every file in the target manifest and report damage."""
    dest_root = Path(dest_root)
    info = get_backup(dest_root, backup_id)
    manifest = Manifest.load(info.path)
    ok: list[str] = []
    corrupted: list[str] = []
    missing: list[str] = []
    for rel in sorted(manifest.files):
        entry = manifest.files[rel]
        physical = resolve_physical_file(dest_root, rel, info.backup_id)
        if physical is None:
            missing.append(rel)
            continue
        if physical.stat().st_size != entry.size or hash_file(physical) != entry.sha256:
            corrupted.append(rel)
        else:
            ok.append(rel)
    return VerifyReport(backup_id=info.backup_id, total=len(manifest.files), ok=ok, corrupted=corrupted, missing=missing)
