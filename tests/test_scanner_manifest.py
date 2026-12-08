import hashlib
import tempfile
import unittest
from pathlib import Path

from backup_automation.manifest import Manifest, diff_manifests
from backup_automation.scanner import hash_file, scan_directory


def write(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


class ScannerManifestTests(unittest.TestCase):
    def test_scan_hashes_and_sorts(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            write(root / "b.txt", b"bravo")
            write(root / "a" / "c.txt", b"charlie")
            write(root / "a.txt", b"alpha")
            scanned = scan_directory(root)
            self.assertEqual([item.rel_path for item in scanned], ["a.txt", "a/c.txt", "b.txt"])
            expected = hashlib.sha256(b"alpha").hexdigest()
            self.assertEqual(scanned[0].sha256, expected)
            self.assertEqual(scanned[0].size, 5)

    def test_hash_file_matches_hashlib(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "data.bin"
            payload = bytes(range(256)) * 40
            path.write_bytes(payload)
            self.assertEqual(hash_file(path), hashlib.sha256(payload).hexdigest())

    def test_scan_missing_source_raises(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(FileNotFoundError):
                scan_directory(Path(tmp) / "nope")

    def test_scan_empty_directory(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(scan_directory(Path(tmp)), [])

    def test_diff_first_backup_all_added(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            write(root / "x.txt", b"x")
            write(root / "y.txt", b"y")
            diff = diff_manifests(None, scan_directory(root))
            self.assertEqual(diff.added, ["x.txt", "y.txt"])
            self.assertEqual(diff.to_copy, ["x.txt", "y.txt"])

    def test_diff_detects_change_add_remove(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            write(root / "keep.txt", b"same")
            write(root / "change.txt", b"before")
            write(root / "gone.txt", b"gone")
            first = Manifest.from_scan("b1", "2026-01-01T00:00:00+00:00", scan_directory(root), [], None)
            write(root / "change.txt", b"after!")
            write(root / "new.txt", b"new")
            (root / "gone.txt").unlink()
            diff = diff_manifests(first, scan_directory(root))
            self.assertEqual(diff.added, ["new.txt"])
            self.assertEqual(diff.changed, ["change.txt"])
            self.assertEqual(diff.removed, ["gone.txt"])
            self.assertEqual(diff.unchanged, ["keep.txt"])

    def test_manifest_round_trip(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            write(root / "doc.txt", b"hello")
            manifest = Manifest.from_scan("b1", "2026-01-01T00:00:00+00:00", scan_directory(root), ["doc.txt"], None)
            backup_dir = root / "backup"
            manifest.save(backup_dir)
            loaded = Manifest.load(backup_dir)
            self.assertEqual(loaded.backup_id, "b1")
            self.assertEqual(loaded.files["doc.txt"].sha256, hashlib.sha256(b"hello").hexdigest())
            self.assertEqual(loaded.copied, ["doc.txt"])


if __name__ == "__main__":
    unittest.main()
