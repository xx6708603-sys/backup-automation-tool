"""Randomized oracle tests with fixed seeds.

Each test compares production behavior against an independent
brute-force reference computed inside the test, using real files
in temporary directories.
"""
import hashlib
import random
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from backup_automation.engine import BackupInfo, run_backup
from backup_automation.retention import RetentionPolicy, plan_retention
from backup_automation.verify import verify_backup


def snapshot_hashes(root: Path) -> dict[str, str]:
    """Independent brute-force snapshot: rel path -> sha256 of bytes."""
    result = {}
    for path in sorted(root.rglob("*")):
        if path.is_file() and not path.is_symlink():
            result[path.relative_to(root).as_posix()] = hashlib.sha256(path.read_bytes()).hexdigest()
    return result


def brute_force_diff(before: dict[str, str], after: dict[str, str]):
    added = sorted(rel for rel in after if rel not in before)
    changed = sorted(rel for rel in after if rel in before and before[rel] != after[rel])
    removed = sorted(rel for rel in before if rel not in after)
    unchanged = sorted(rel for rel in after if rel in before and before[rel] == after[rel])
    return added, changed, removed, unchanged


class RandomIncrementalOracleTests(unittest.TestCase):
    def test_incremental_matches_brute_force(self):
        rng = random.Random(20260101)
        names = [f"dir{i % 3}/file{i}.bin" for i in range(12)] + ["top.txt", "notes/readme.md"]
        for round_index in range(6):
            with tempfile.TemporaryDirectory() as tmp:
                source = Path(tmp) / "src"
                dest = Path(tmp) / "dest"
                source.mkdir(parents=True)
                initial = rng.sample(names, k=rng.randint(4, len(names)))
                for rel in initial:
                    path = source / rel
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_bytes(rng.randbytes(rng.randint(0, 200)))
                before = snapshot_hashes(source)
                first = run_backup(source, dest, backup_id="b1", created_at=datetime(2026, 1, 1, tzinfo=timezone.utc))
                self.assertEqual(first.diff.to_copy, sorted(before), f"round {round_index} first backup")

                for rel in names:
                    action = rng.choice(["keep", "modify", "delete", "add", "keep"])
                    path = source / rel
                    if action == "modify" and path.exists():
                        path.write_bytes(rng.randbytes(rng.randint(0, 200)))
                    elif action == "delete" and path.exists():
                        path.unlink()
                    elif action == "add" and not path.exists():
                        path.parent.mkdir(parents=True, exist_ok=True)
                        path.write_bytes(rng.randbytes(rng.randint(1, 200)))
                after = snapshot_hashes(source)
                added, changed, removed, unchanged = brute_force_diff(before, after)
                second = run_backup(source, dest, backup_id="b2", created_at=datetime(2026, 1, 2, tzinfo=timezone.utc))
                self.assertEqual(second.diff.added, added, f"round {round_index} added")
                self.assertEqual(second.diff.changed, changed, f"round {round_index} changed")
                self.assertEqual(second.diff.removed, removed, f"round {round_index} removed")
                self.assertEqual(second.diff.unchanged, unchanged, f"round {round_index} unchanged")
                self.assertEqual(second.diff.to_copy, sorted(added + changed))
                self.assertTrue(verify_backup(dest, "b2").is_healthy)

    def test_random_corruption_detected(self):
        rng = random.Random(777)
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "src"
            dest = Path(tmp) / "dest"
            source.mkdir(parents=True)
            rels = []
            for index in range(8):
                rel = f"f{index}.txt"
                (source / rel).write_bytes(rng.randbytes(50))
                rels.append(rel)
            run_backup(source, dest, backup_id="b1", created_at=datetime(2026, 1, 1, tzinfo=timezone.utc))
            victim = rng.choice(rels)
            stored = dest / "backups" / "b1" / "files" / victim
            data = bytearray(stored.read_bytes())
            data[0] ^= 0xFF
            stored.write_bytes(bytes(data))
            report = verify_backup(dest, "b1")
            self.assertEqual(report.corrupted, [victim])
            self.assertEqual(sorted(report.ok), sorted(rel for rel in rels if rel != victim))


def brute_force_retention(backups: list[BackupInfo], keep_daily: int, keep_weekly: int):
    """Independent retention reference built with plain grouping loops."""
    if not backups:
        return [], []
    ordered = sorted(backups, key=lambda item: (item.created_at, item.backup_id))
    keep = {ordered[-1].backup_id}
    days = []
    for info in ordered:
        day = info.created_at[:10]
        if day not in days:
            days.append(day)
    for day in sorted(days, reverse=True)[:keep_daily]:
        newest = [item for item in ordered if item.created_at[:10] == day][-1]
        keep.add(newest.backup_id)
    weeks = {}
    for info in ordered:
        parsed = datetime.fromisoformat(info.created_at)
        iso = parsed.date().isocalendar()
        weeks[(iso[0], iso[1])] = info
    for week in sorted(weeks, reverse=True)[:keep_weekly]:
        keep.add(weeks[week].backup_id)
    keep_list = [item.backup_id for item in ordered if item.backup_id in keep]
    delete_list = [item.backup_id for item in ordered if item.backup_id not in keep]
    return keep_list, delete_list


class RandomRetentionOracleTests(unittest.TestCase):
    def test_retention_matches_brute_force(self):
        rng = random.Random(4242)
        for trial in range(30):
            count = rng.randint(0, 20)
            backups = []
            for index in range(count):
                day = rng.randint(1, 28)
                month = rng.randint(1, 3)
                hour = rng.randint(0, 23)
                backups.append(
                    BackupInfo(
                        backup_id=f"b{trial}-{index}",
                        created_at=f"2026-{month:02d}-{day:02d}T{hour:02d}:00:00+00:00",
                        path=Path("/unused"),
                        file_count=1,
                        copied_count=1,
                    )
                )
            policy = RetentionPolicy(keep_daily=rng.randint(0, 7), keep_weekly=rng.randint(0, 4))
            expected_keep, expected_delete = brute_force_retention(backups, policy.keep_daily, policy.keep_weekly)
            plan = plan_retention(backups, policy)
            self.assertEqual(plan.keep, expected_keep, f"trial {trial} keep")
            self.assertEqual(plan.delete, expected_delete, f"trial {trial} delete")


if __name__ == "__main__":
    unittest.main()
