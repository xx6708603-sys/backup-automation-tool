"""Restore and restore-drill reporting."""
from __future__ import annotations

import json
import shutil
import tempfile
from dataclasses import dataclass
from pathlib import Path

from .engine import get_backup, resolve_physical_file
from .logutil import append_log
from .manifest import Manifest
from .scanner import hash_file


@dataclass(frozen=True)
class RestoreReport:
    backup_id: str
    total: int
    restored: list[str]
    failed: list[str]
    missing: list[str]
    corrupted: list[str]

    @property
    def success(self) -> bool:
        return not self.failed and not self.missing and not self.corrupted

    def to_dict(self) -> dict:
        return {
            "backup_id": self.backup_id,
            "total": self.total,
            "restored_count": len(self.restored),
            "restored": self.restored,
            "failed": self.failed,
            "missing": self.missing,
            "corrupted": self.corrupted,
            "success": self.success,
        }


@dataclass(frozen=True)
class DrillReport:
    backup_id: str
    total: int
    restored_count: int
    verified_count: int
    missing: list[str]
    corrupted: list[str]
    success: bool

    def to_dict(self) -> dict:
        return {
            "backup_id": self.backup_id,
            "total": self.total,
            "restored_count": self.restored_count,
            "verified_count": self.verified_count,
            "missing": self.missing,
            "corrupted": self.corrupted,
            "success": self.success,
        }


def _safe_target(target_root: Path, rel_path: str) -> Path:
    candidate = (target_root / rel_path).resolve()
    root = target_root.resolve()
    if root != candidate and root not in candidate.parents:
        raise ValueError(f"restore path escapes target directory: {rel_path!r}")
    return candidate


def restore_backup(dest_root: Path, target_dir: Path, backup_id: str | None = None) -> RestoreReport:
    """Restore a backup snapshot into *target_dir* and verify each file."""
    dest_root = Path(dest_root)
    target_dir = Path(target_dir)
    info = get_backup(dest_root, backup_id)
    manifest = Manifest.load(info.path)
    target_dir.mkdir(parents=True, exist_ok=True)
    restored: list[str] = []
    failed: list[str] = []
    missing: list[str] = []
    corrupted: list[str] = []
    for rel in sorted(manifest.files):
        entry = manifest.files[rel]
        physical = resolve_physical_file(dest_root, rel, info.backup_id)
        if physical is None:
            missing.append(rel)
            continue
        if hash_file(physical) != entry.sha256:
            corrupted.append(rel)
            continue
        try:
            destination = _safe_target(target_dir, rel)
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(physical, destination)
        except (OSError, ValueError):
            failed.append(rel)
            continue
        if hash_file(destination) != entry.sha256:
            failed.append(rel)
        else:
            restored.append(rel)
    return RestoreReport(
        backup_id=info.backup_id,
        total=len(manifest.files),
        restored=restored,
        failed=failed,
        missing=missing,
        corrupted=corrupted,
    )


def run_restore_drill(dest_root: Path, backup_id: str | None = None, drill_dir: Path | None = None) -> DrillReport:
    """Restore into a scratch directory, verify, and log a drill report.

    When *drill_dir* is omitted a temporary directory is created and
    removed afterwards. The drill never touches the original source.
    """
    dest_root = Path(dest_root)
    info = get_backup(dest_root, backup_id)
    manifest = Manifest.load(info.path)

    def _drill_into(directory: Path) -> DrillReport:
        report = restore_backup(dest_root, directory, info.backup_id)
        verified = 0
        for rel in report.restored:
            restored_file = directory / rel
            if restored_file.is_file() and hash_file(restored_file) == manifest.files[rel].sha256:
                verified += 1
        success = report.success and verified == len(manifest.files)
        return DrillReport(
            backup_id=info.backup_id,
            total=len(manifest.files),
            restored_count=len(report.restored),
            verified_count=verified,
            missing=report.missing,
            corrupted=report.corrupted,
            success=success,
        )

    if drill_dir is not None:
        drill = _drill_into(Path(drill_dir))
    else:
        with tempfile.TemporaryDirectory(prefix="backup-drill-") as tmp:
            drill = _drill_into(Path(tmp))

    append_log(dest_root, {"event": "restore_drill", **drill.to_dict(), "status": "ok" if drill.success else "failed"})
    return drill


def write_drill_report(report: DrillReport, output_path: Path) -> Path:
    target = Path(output_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(report.to_dict(), ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return target
