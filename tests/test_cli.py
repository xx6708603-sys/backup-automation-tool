import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

from backup_automation.cli import main


def run_cli(argv):
    stdout = io.StringIO()
    with contextlib.redirect_stdout(stdout):
        code = main(argv)
    return code, stdout.getvalue()


class CliTests(unittest.TestCase):
    def test_backup_verify_drill_flow(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "src"
            dest = Path(tmp) / "dest"
            source.mkdir()
            (source / "a.txt").write_bytes(b"alpha")
            code, out = run_cli(["backup", "--source", str(source), "--dest", str(dest), "--backup-id", "b1"])
            self.assertEqual(code, 0)
            self.assertEqual(json.loads(out)["added"], ["a.txt"])

            code, out = run_cli(["verify", "--dest", str(dest)])
            self.assertEqual(code, 0)
            self.assertTrue(json.loads(out)["healthy"])

            code, out = run_cli(["drill", "--dest", str(dest)])
            self.assertEqual(code, 0)
            self.assertTrue(json.loads(out)["success"])

            code, out = run_cli(["list", "--dest", str(dest)])
            self.assertEqual(code, 0)
            self.assertIn("b1", out)

    def test_backup_dry_run_cli(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "src"
            dest = Path(tmp) / "dest"
            source.mkdir()
            (source / "a.txt").write_bytes(b"alpha")
            code, out = run_cli(["backup", "--source", str(source), "--dest", str(dest), "--dry-run"])
            self.assertEqual(code, 0)
            self.assertTrue(json.loads(out)["dry_run"])
            code, out = run_cli(["list", "--dest", str(dest)])
            self.assertEqual(out.strip(), "")

    def test_verify_failure_exit_code(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "src"
            dest = Path(tmp) / "dest"
            source.mkdir()
            (source / "a.txt").write_bytes(b"alpha")
            run_cli(["backup", "--source", str(source), "--dest", str(dest), "--backup-id", "b1"])
            (dest / "backups" / "b1" / "files" / "a.txt").write_bytes(b"omega")
            code, out = run_cli(["verify", "--dest", str(dest)])
            self.assertEqual(code, 1)
            self.assertEqual(json.loads(out)["corrupted"], ["a.txt"])

    def test_retention_and_log_cli(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "src"
            dest = Path(tmp) / "dest"
            source.mkdir()
            (source / "a.txt").write_bytes(b"alpha")
            run_cli(["backup", "--source", str(source), "--dest", str(dest), "--backup-id", "b1"])
            code, out = run_cli(["retention", "--dest", str(dest), "--keep-daily", "7", "--keep-weekly", "4"])
            self.assertEqual(code, 0)
            payload = json.loads(out)
            self.assertTrue(payload["dry_run"])
            self.assertEqual(payload["keep"], ["b1"])
            code, out = run_cli(["log", "--dest", str(dest)])
            self.assertEqual(code, 0)
            self.assertIn('"event": "backup"', out)


if __name__ == "__main__":
    unittest.main()
