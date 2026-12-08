import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from backup_automation.engine import BackupInfo, list_backups, run_backup
from backup_automation.restore import restore_backup
from backup_automation.retention import RetentionPolicy, apply_retention, plan_retention
from backup_automation.verify import verify_backup


def info(backup_id: str, day: int) -> BackupInfo:
    return BackupInfo(
        backup_id=backup_id,
        created_at=f"2026-01-{day:02d}T09:00:00+00:00",
        path=Path("/unused") / backup_id,
        file_count=1,
        copied_count=1,
    )


class RetentionTests(unittest.TestCase):
    def test_keep_daily_keeps_newest_per_day(self):
        backups = [info("d1a", 1), info("d1b", 1), info("d2", 2), info("d3", 3), info("d4", 4)]
        plan = plan_retention(backups, RetentionPolicy(keep_daily=2, keep_weekly=0))
        self.assertEqual(plan.keep, ["d3", "d4"])
        self.assertEqual(plan.delete, ["d1a", "d1b", "d2"])

    def test_newest_always_kept_even_with_zero_policy(self):
        backups = [info("a", 1), info("b", 2)]
        plan = plan_retention(backups, RetentionPolicy(keep_daily=0, keep_weekly=0))
        self.assertEqual(plan.keep, ["b"])
        self.assertEqual(plan.delete, ["a"])

    def test_empty_backup_list(self):
        plan = plan_retention([], RetentionPolicy())
        self.assertEqual(plan.keep, [])
        self.assertEqual(plan.delete, [])

    def test_negative_policy_rejected(self):
        with self.assertRaises(ValueError):
            RetentionPolicy(keep_daily=-1)

    def test_apply_dry_run_deletes_nothing(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "src"
            dest = Path(tmp) / "dest"
            source.mkdir()
            (source / "a.txt").write_bytes(b"alpha")
            for index in range(1, 5):
                run_backup(
                    source,
                    dest,
                    backup_id=f"b{index}",
                    created_at=datetime(2026, 1, index, 9, 0, tzinfo=timezone.utc),
                )
            result = apply_retention(dest, RetentionPolicy(keep_daily=2, keep_weekly=0), dry_run=True)
            self.assertEqual(result.plan.delete, ["b1", "b2"])
            self.assertEqual(result.deleted, [])
            self.assertEqual(len(list_backups(dest)), 4)

    def test_apply_deletes_expired(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "src"
            dest = Path(tmp) / "dest"
            source.mkdir()
            (source / "a.txt").write_bytes(b"alpha")
            for index in range(1, 5):
                run_backup(
                    source,
                    dest,
                    backup_id=f"b{index}",
                    created_at=datetime(2026, 1, index, 9, 0, tzinfo=timezone.utc),
                )
            result = apply_retention(dest, RetentionPolicy(keep_daily=2, keep_weekly=0), dry_run=False)
            self.assertEqual(result.deleted, ["b1", "b2"])
            remaining = [item.backup_id for item in list_backups(dest)]
            self.assertEqual(remaining, ["b3", "b4"])

    def test_apply_keeps_kept_backups_restorable(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "src"
            dest = Path(tmp) / "dest"
            source.mkdir()
            (source / "stable.txt").write_bytes(b"stable-content")
            (source / "changing.txt").write_bytes(b"v1")
            run_backup(source, dest, backup_id="b1", created_at=datetime(2026, 1, 1, 9, 0, tzinfo=timezone.utc))
            (source / "changing.txt").write_bytes(b"v2")
            run_backup(source, dest, backup_id="b2", created_at=datetime(2026, 1, 2, 9, 0, tzinfo=timezone.utc))
            (source / "changing.txt").write_bytes(b"v3")
            run_backup(source, dest, backup_id="b3", created_at=datetime(2026, 1, 3, 9, 0, tzinfo=timezone.utc))
            result = apply_retention(dest, RetentionPolicy(keep_daily=1, keep_weekly=0), dry_run=False)
            self.assertEqual(result.deleted, ["b1", "b2"])
            self.assertTrue(verify_backup(dest, "b3").is_healthy)
            target = Path(tmp) / "restored"
            report = restore_backup(dest, target, "b3")
            self.assertTrue(report.success)
            self.assertEqual((target / "stable.txt").read_bytes(), b"stable-content")
            self.assertEqual((target / "changing.txt").read_bytes(), b"v3")


if __name__ == "__main__":
    unittest.main()
