import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from backup_automation.engine import list_backups, run_backup
from backup_automation.logutil import read_log

T1 = datetime(2026, 1, 1, 9, 0, tzinfo=timezone.utc)
T2 = datetime(2026, 1, 2, 9, 0, tzinfo=timezone.utc)


def write(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


class EngineTests(unittest.TestCase):
    def test_first_backup_copies_everything(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "src"
            dest = Path(tmp) / "dest"
            write(source / "a.txt", b"alpha")
            write(source / "sub" / "b.txt", b"bravo")
            result = run_backup(source, dest, backup_id="b1", created_at=T1)
            self.assertEqual(result.files_total, 2)
            self.assertEqual(result.diff.to_copy, ["a.txt", "sub/b.txt"])
            stored = dest / "backups" / "b1" / "files" / "sub" / "b.txt"
            self.assertEqual(stored.read_bytes(), b"bravo")

    def test_incremental_copies_only_changed(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "src"
            dest = Path(tmp) / "dest"
            write(source / "a.txt", b"alpha")
            write(source / "b.txt", b"bravo")
            run_backup(source, dest, backup_id="b1", created_at=T1)
            write(source / "b.txt", b"bravo-v2")
            write(source / "c.txt", b"charlie")
            result = run_backup(source, dest, backup_id="b2", created_at=T2)
            self.assertEqual(result.diff.added, ["c.txt"])
            self.assertEqual(result.diff.changed, ["b.txt"])
            self.assertEqual(result.diff.unchanged, ["a.txt"])
            second_files = dest / "backups" / "b2" / "files"
            self.assertFalse((second_files / "a.txt").exists())
            self.assertTrue((second_files / "b.txt").exists())

    def test_no_change_backup_copies_nothing(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "src"
            dest = Path(tmp) / "dest"
            write(source / "a.txt", b"alpha")
            run_backup(source, dest, backup_id="b1", created_at=T1)
            result = run_backup(source, dest, backup_id="b2", created_at=T2)
            self.assertEqual(result.diff.to_copy, [])
            self.assertEqual(result.bytes_copied, 0)

    def test_dry_run_writes_nothing(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "src"
            dest = Path(tmp) / "dest"
            write(source / "a.txt", b"alpha")
            result = run_backup(source, dest, backup_id="b1", created_at=T1, dry_run=True)
            self.assertTrue(result.dry_run)
            self.assertEqual(result.diff.added, ["a.txt"])
            self.assertEqual(list_backups(dest), [])
            self.assertEqual(read_log(dest), [])

    def test_duplicate_backup_id_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "src"
            dest = Path(tmp) / "dest"
            write(source / "a.txt", b"alpha")
            run_backup(source, dest, backup_id="b1", created_at=T1)
            with self.assertRaises(FileExistsError):
                run_backup(source, dest, backup_id="b1", created_at=T2)

    def test_invalid_backup_id_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "src"
            dest = Path(tmp) / "dest"
            write(source / "a.txt", b"alpha")
            with self.assertRaises(ValueError):
                run_backup(source, dest, backup_id="../evil", created_at=T1)

    def test_empty_source_backup(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "src"
            source.mkdir()
            dest = Path(tmp) / "dest"
            result = run_backup(source, dest, backup_id="b1", created_at=T1)
            self.assertEqual(result.files_total, 0)
            self.assertEqual(len(list_backups(dest)), 1)

    def test_structured_log_written(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "src"
            dest = Path(tmp) / "dest"
            write(source / "a.txt", b"alpha")
            run_backup(source, dest, backup_id="b1", created_at=T1)
            records = read_log(dest)
            self.assertEqual(len(records), 1)
            self.assertEqual(records[0]["event"], "backup")
            self.assertEqual(records[0]["backup_id"], "b1")
            self.assertEqual(records[0]["added"], 1)
            self.assertEqual(records[0]["status"], "ok")


if __name__ == "__main__":
    unittest.main()
