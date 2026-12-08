"""Runnable demo: incremental backup, verify, restore drill, retention plan.

Run from the repository root:
    PYTHONPATH=src python3 examples/demo.py

All output is deterministic: fixed backup ids, fixed timestamps,
sorted file lists, and no absolute paths are printed.
"""
from __future__ import annotations

import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from backup_automation import RetentionPolicy, plan_retention, run_backup, run_restore_drill, verify_backup
from backup_automation.engine import list_backups
from backup_automation.logutil import read_log


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def main() -> int:
    with tempfile.TemporaryDirectory() as tmp:
        source = Path(tmp) / "office-files"
        dest = Path(tmp) / "backup-store"

        write(source / "docs" / "report.txt", "quarterly report v1\n")
        write(source / "data" / "numbers.csv", "item,amount\npaper,120\n")
        write(source / "notes.txt", "meeting notes\n")
        write(source / "old-draft.txt", "to be removed\n")

        first = run_backup(source, dest, backup_id="2026-01-01-001", created_at=datetime(2026, 1, 1, 9, 0, tzinfo=timezone.utc))
        print(f"backup {first.backup_id}: total={first.files_total} copied={','.join(first.diff.to_copy)}")

        write(source / "docs" / "report.txt", "quarterly report v2\n")
        write(source / "data" / "budget.csv", "item,amount\ntravel,300\n")
        (source / "old-draft.txt").unlink()

        second = run_backup(source, dest, backup_id="2026-01-02-001", created_at=datetime(2026, 1, 2, 9, 0, tzinfo=timezone.utc))
        print(f"backup {second.backup_id}: added={','.join(second.diff.added)} changed={','.join(second.diff.changed)} removed={','.join(second.diff.removed)} unchanged={','.join(second.diff.unchanged)}")

        plan = run_backup(source, dest, backup_id="2026-01-03-001", created_at=datetime(2026, 1, 3, 9, 0, tzinfo=timezone.utc), dry_run=True)
        print(f"dry-run {plan.backup_id}: would_copy={','.join(plan.diff.to_copy) or 'none'} files_total={plan.files_total}")

        report = verify_backup(dest, "2026-01-02-001")
        print(f"verify {report.backup_id}: total={report.total} ok={len(report.ok)} corrupted={len(report.corrupted)} missing={len(report.missing)} healthy={report.is_healthy}")

        drill = run_restore_drill(dest, "2026-01-02-001")
        print(f"drill {drill.backup_id}: restored={drill.restored_count} verified={drill.verified_count} success={drill.success}")

        retention = plan_retention(list_backups(dest), RetentionPolicy(keep_daily=1, keep_weekly=0))
        print(f"retention keep_daily=1: keep={','.join(retention.keep)} delete={','.join(retention.delete)}")

        events = [record["event"] for record in read_log(dest)]
        print(f"log events: {','.join(events)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
