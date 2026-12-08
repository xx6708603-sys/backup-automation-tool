"""Incremental backup engine and backup listing."""
from __future__ import annotations

import re
import shutil
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from .logutil import append_log
from .manifest import Manifest, ManifestDiff, diff_manifests
from .scanner import scan_directory

BACKUPS_DIRNAME = "backups"
FILES_DIRNAME = "files"
_BACKUP_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")


@dataclass(frozen=True)
class BackupInfo:
    backup_id: str
    created_at: str
    path: Path
    file_count: int
    copied_count: int


@dataclass(frozen=True)
class BackupResult:
    backup_id: str
    created_at: str
    dry_run: bool
    diff: ManifestDiff
    files_total: int
    bytes_copied: int
    backup_dir: Path | None
    parent_id: str | None


def backups_root(dest_root: Path) -> Path:
    return Path(dest_root) / BACKUPS_DIRNAME


def validate_backup_id(backup_id: str) -> str:
    if not _BACKUP_ID_RE.match(backup_id) or backup_id in {".", ".."}:
        raise ValueError(f"invalid backup_id: {backup_id!r}")
    return backup_id


def list_backups(dest_root: Path) -> list[BackupInfo]:
    root = backups_root(dest_root)
    if not root.is_dir():
        return []
    infos: list[BackupInfo] = []
    for child in sorted(root.iterdir()):
        if not child.is_dir():
            continue
        try:
            manifest = Manifest.load(child)
        except (FileNotFoundError, KeyError, ValueError):
            continue
        infos.append(
            BackupInfo(
                backup_id=manifest.backup_id,
                created_at=manifest.created_at,
                path=child,
                file_count=len(manifest.files),
                copied_count=len(manifest.copied),
            )
        )
    infos.sort(key=lambda item: (item.created_at, item.backup_id))
    return infos


def latest_backup(dest_root: Path) -> BackupInfo | None:
    backups = list_backups(dest_root)
    return backups[-1] if backups else None


def get_backup(dest_root: Path, backup_id: str | None = None) -> BackupInfo:
    if backup_id is None:
        latest = latest_backup(dest_root)
        if latest is None:
            raise FileNotFoundError("no backups found")
        return latest
    validate_backup_id(backup_id)
    for info in list_backups(dest_root):
        if info.backup_id == backup_id:
            return info
    raise FileNotFoundError(f"backup not found: {backup_id}")


def backups_up_to(dest_root: Path, backup_id: str | None = None) -> list[BackupInfo]:
    """Return backups in chronological order up to and including the target."""
    backups = list_backups(dest_root)
    if backup_id is None:
        return backups
    target = get_backup(dest_root, backup_id)
    return [item for item in backups if (item.created_at, item.backup_id) <= (target.created_at, target.backup_id)]


def resolve_physical_file(dest_root: Path, rel_path: str, backup_id: str | None = None) -> Path | None:
    """Find the physical copy matching the target manifest version of a file.

    Walks the chain newest-first and returns the first stored copy
    whose own manifest records the same SHA-256 as the target backup.
    """
    chain = backups_up_to(dest_root, backup_id)
    if not chain:
        return None
    target_manifest = Manifest.load(chain[-1].path)
    wanted = target_manifest.files.get(rel_path)
    if wanted is None:
        return None
    for info in reversed(chain):
        manifest = Manifest.load(info.path)
        entry = manifest.files.get(rel_path)
        if entry is None or entry.sha256 != wanted.sha256:
            continue
        candidate = info.path / FILES_DIRNAME / rel_path
        if candidate.is_file() and not candidate.is_symlink():
            return candidate
    return None


def _default_backup_id(created: datetime) -> str:
    return created.strftime("%Y%m%d-%H%M%S")


def run_backup(
    source: Path,
    dest_root: Path,
    backup_id: str | None = None,
    created_at: datetime | None = None,
    dry_run: bool = False,
) -> BackupResult:
    """Run one incremental backup.

    Only added or changed files are copied. The new manifest always
    describes the full source snapshot, so restores can resolve each
    file through the chain of earlier backups. With ``dry_run`` no
    files, manifests, or log lines are written.
    """
    source = Path(source)
    dest_root = Path(dest_root)
    created = created_at or datetime.now(timezone.utc)
    if created.tzinfo is None:
        created = created.replace(tzinfo=timezone.utc)
    created_iso = created.astimezone(timezone.utc).isoformat()
    resolved_id = validate_backup_id(backup_id) if backup_id else _default_backup_id(created)

    scanned = scan_directory(source)
    previous = latest_backup(dest_root)
    previous_manifest = Manifest.load(previous.path) if previous else None
    diff = diff_manifests(previous_manifest, scanned)
    parent_id = previous.backup_id if previous else None

    scan_map = {item.rel_path: item for item in scanned}
    bytes_copied = sum(scan_map[rel].size for rel in diff.to_copy)

    if dry_run:
        return BackupResult(
            backup_id=resolved_id,
            created_at=created_iso,
            dry_run=True,
            diff=diff,
            files_total=len(scanned),
            bytes_copied=bytes_copied,
            backup_dir=None,
            parent_id=parent_id,
        )

    backup_dir = backups_root(dest_root) / resolved_id
    if backup_dir.exists():
        raise FileExistsError(f"backup already exists: {resolved_id}")
    files_dir = backup_dir / FILES_DIRNAME
    files_dir.mkdir(parents=True, exist_ok=True)
    try:
        for rel in diff.to_copy:
            destination = files_dir / rel
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source / rel, destination)
        manifest = Manifest.from_scan(
            backup_id=resolved_id,
            created_at=created_iso,
            scanned=scanned,
            copied=diff.to_copy,
            parent_id=parent_id,
        )
        manifest.save(backup_dir)
    except Exception:
        shutil.rmtree(backup_dir, ignore_errors=True)
        raise

    append_log(
        dest_root,
        {
            "event": "backup",
            "backup_id": resolved_id,
            "created_at": created_iso,
            "parent_id": parent_id,
            "files_total": len(scanned),
            "added": len(diff.added),
            "changed": len(diff.changed),
            "removed": len(diff.removed),
            "unchanged": len(diff.unchanged),
            "bytes_copied": bytes_copied,
            "dry_run": False,
            "status": "ok",
        },
    )
    return BackupResult(
        backup_id=resolved_id,
        created_at=created_iso,
        dry_run=False,
        diff=diff,
        files_total=len(scanned),
        bytes_copied=bytes_copied,
        backup_dir=backup_dir,
        parent_id=parent_id,
    )
