"""Backup retention policy: daily/weekly keep counts with dry-run planning."""
from __future__ import annotations

import shutil
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path

from .engine import FILES_DIRNAME, BackupInfo, list_backups, resolve_physical_file
from .logutil import append_log
from .manifest import Manifest


@dataclass(frozen=True)
class RetentionPolicy:
    keep_daily: int = 7
    keep_weekly: int = 4

    def __post_init__(self) -> None:
        if self.keep_daily < 0 or self.keep_weekly < 0:
            raise ValueError("keep counts must be >= 0")


@dataclass(frozen=True)
class RetentionPlan:
    keep: list[str]
    delete: list[str]
    policy: RetentionPolicy


@dataclass(frozen=True)
class RetentionResult:
    plan: RetentionPlan
    dry_run: bool
    deleted: list[str]


def _parse_day(created_at: str) -> date:
    parsed = datetime.fromisoformat(created_at.replace("Z", "+00:00"))
    return parsed.date()


def plan_retention(backups: list[BackupInfo], policy: RetentionPolicy) -> RetentionPlan:
    """Plan which backups to keep under a daily/weekly policy.

    Rules:
    - The newest backup overall is always kept.
    - Daily: keep the newest backup of each of the most recent
      ``keep_daily`` distinct calendar days that have backups.
    - Weekly: keep the newest backup of each of the most recent
      ``keep_weekly`` distinct ISO weeks that have backups.
    - Everything else is scheduled for deletion.
    """
    if not backups:
        return RetentionPlan(keep=[], delete=[], policy=policy)
    ordered = sorted(backups, key=lambda item: (item.created_at, item.backup_id))
    keep: set[str] = {ordered[-1].backup_id}

    by_day: dict[date, BackupInfo] = {}
    for info in ordered:
        by_day[_parse_day(info.created_at)] = info
    recent_days = sorted(by_day, reverse=True)[: policy.keep_daily]
    for day in recent_days:
        keep.add(by_day[day].backup_id)

    by_week: dict[tuple[int, int], BackupInfo] = {}
    for info in ordered:
        iso = _parse_day(info.created_at).isocalendar()
        by_week[(iso[0], iso[1])] = info
    recent_weeks = sorted(by_week, reverse=True)[: policy.keep_weekly]
    for week in recent_weeks:
        keep.add(by_week[week].backup_id)

    keep_list = [info.backup_id for info in ordered if info.backup_id in keep]
    delete_list = [info.backup_id for info in ordered if info.backup_id not in keep]
    return RetentionPlan(keep=keep_list, delete=delete_list, policy=policy)


def _materialize_kept(dest_root: Path, keep_ids: list[str], by_id: dict[str, BackupInfo]) -> None:
    """Copy chain-resolved files into kept backups so they stay restorable.

    Incremental backups store only changed files, so deleting an older
    backup could otherwise remove the only physical copy of an
    unchanged file that a kept snapshot still references. Materializing
    first makes every kept backup self-contained before any deletion.
    """
    for backup_id in keep_ids:
        info = by_id[backup_id]
        manifest = Manifest.load(info.path)
        for rel in sorted(manifest.files):
            own_copy = info.path / FILES_DIRNAME / rel
            if own_copy.is_file() and not own_copy.is_symlink():
                continue
            resolved = resolve_physical_file(dest_root, rel, backup_id)
            if resolved is None:
                continue
            own_copy.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(resolved, own_copy)


def apply_retention(dest_root: Path, policy: RetentionPolicy, dry_run: bool = True) -> RetentionResult:
    """Apply a retention plan. Defaults to dry-run (plan only).

    Before deleting anything, kept backups are materialized: files
    they reference through the incremental chain are copied into their
    own storage, so kept snapshots remain fully restorable afterwards.
    """
    dest_root = Path(dest_root)
    backups = list_backups(dest_root)
    plan = plan_retention(backups, policy)
    if dry_run:
        return RetentionResult(plan=plan, dry_run=True, deleted=[])
    by_id = {info.backup_id: info for info in backups}
    if plan.delete:
        _materialize_kept(dest_root, plan.keep, by_id)
    deleted: list[str] = []
    for backup_id in plan.delete:
        info = by_id[backup_id]
        shutil.rmtree(info.path)
        deleted.append(backup_id)
    append_log(
        dest_root,
        {
            "event": "retention",
            "keep_daily": policy.keep_daily,
            "keep_weekly": policy.keep_weekly,
            "kept": plan.keep,
            "deleted": deleted,
            "dry_run": False,
            "status": "ok",
        },
    )
    return RetentionResult(plan=plan, dry_run=False, deleted=deleted)
