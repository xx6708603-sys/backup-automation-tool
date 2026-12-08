import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from backup_automation.engine import run_backup
from backup_automation.restore import restore_backup, run_restore_drill
from backup_automation.verify import verify_backup

T1 = datetime(2026, 1, 1, 9, 0, tzinfo=timezone.utc)
T2 = datetime(2026, 1, 2, 9, 0, tzinfo=timezone.utc)


def write(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


def seed_two_backups(tmp: str) -> tuple[Path, Path]:
    source = Path(tmp) / "src"
    dest = Path(tmp) / "dest"
    write(source / "keep.txt", b"stable")
    write(source / "change.txt", b"version one")
    run_backup(source, dest, backup_id="b1", created_at=T1)
    write(source / "change.txt", b"version two")
    run_backup(source, dest, backup_id="b2", created_at=T2)
    return source, dest


class VerifyRestoreTests(unittest.TestCase):
    def test_verify_healthy_backup(self):
        with tempfile.TemporaryDirectory() as tmp:
            _, dest = seed_two_backups(tmp)
            report = verify_backup(dest, "b2")
            self.assertTrue(report.is_healthy)
            self.assertEqual(report.total, 2)
            self.assertEqual(report.ok, ["change.txt", "keep.txt"])

    def test_verify_detects_corruption(self):
        with tempfile.TemporaryDirectory() as tmp:
            _, dest = seed_two_backups(tmp)
            stored = dest / "backups" / "b2" / "files" / "change.txt"
            stored.write_bytes(b"tampered!!")
            report = verify_backup(dest, "b2")
            self.assertFalse(report.is_healthy)
            self.assertEqual(report.corrupted, ["change.txt"])

    def test_verify_detects_missing(self):
        with tempfile.TemporaryDirectory() as tmp:
            _, dest = seed_two_backups(tmp)
            (dest / "backups" / "b1" / "files" / "keep.txt").unlink()
            report = verify_backup(dest, "b2")
            self.assertEqual(report.missing, ["keep.txt"])

    def test_verify_unknown_backup_raises(self):
        with tempfile.TemporaryDirectory() as tmp:
            _, dest = seed_two_backups(tmp)
            with self.assertRaises(FileNotFoundError):
                verify_backup(dest, "nope")

    def test_restore_uses_chain_for_unchanged_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            _, dest = seed_two_backups(tmp)
            target = Path(tmp) / "restored"
            report = restore_backup(dest, target, "b2")
            self.assertTrue(report.success)
            self.assertEqual((target / "keep.txt").read_bytes(), b"stable")
            self.assertEqual((target / "change.txt").read_bytes(), b"version two")

    def test_restore_older_backup_gets_old_version(self):
        with tempfile.TemporaryDirectory() as tmp:
            _, dest = seed_two_backups(tmp)
            target = Path(tmp) / "restored-old"
            report = restore_backup(dest, target, "b1")
            self.assertTrue(report.success)
            self.assertEqual((target / "change.txt").read_bytes(), b"version one")

    def test_restore_skips_corrupted_and_reports(self):
        with tempfile.TemporaryDirectory() as tmp:
            _, dest = seed_two_backups(tmp)
            (dest / "backups" / "b2" / "files" / "change.txt").write_bytes(b"tampered!!")
            target = Path(tmp) / "restored"
            report = restore_backup(dest, target, "b2")
            self.assertFalse(report.success)
            self.assertEqual(report.corrupted, ["change.txt"])
            self.assertEqual(report.restored, ["keep.txt"])

    def test_restore_drill_success(self):
        with tempfile.TemporaryDirectory() as tmp:
            _, dest = seed_two_backups(tmp)
            drill = run_restore_drill(dest, "b2")
            self.assertTrue(drill.success)
            self.assertEqual(drill.verified_count, 2)
            self.assertEqual(drill.restored_count, 2)

    def test_restore_drill_reports_damage(self):
        with tempfile.TemporaryDirectory() as tmp:
            _, dest = seed_two_backups(tmp)
            (dest / "backups" / "b1" / "files" / "keep.txt").unlink()
            drill = run_restore_drill(dest, "b2")
            self.assertFalse(drill.success)
            self.assertEqual(drill.missing, ["keep.txt"])


if __name__ == "__main__":
    unittest.main()
