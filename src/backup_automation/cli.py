"""Command line interface for backup-automation-tool."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .engine import list_backups, run_backup
from .logutil import read_log
from .restore import restore_backup, run_restore_drill, write_drill_report
from .retention import RetentionPolicy, apply_retention
from .verify import verify_backup


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="backup-automation", description="Incremental backup with hash verification and restore drills.")
    sub = parser.add_subparsers(dest="command", required=True)

    backup = sub.add_parser("backup", help="Run an incremental backup")
    backup.add_argument("--source", required=True)
    backup.add_argument("--dest", required=True)
    backup.add_argument("--backup-id", default=None)
    backup.add_argument("--dry-run", action="store_true", help="Show the plan without writing anything")

    listing = sub.add_parser("list", help="List backups")
    listing.add_argument("--dest", required=True)

    verify = sub.add_parser("verify", help="Verify backup integrity")
    verify.add_argument("--dest", required=True)
    verify.add_argument("--backup-id", default=None)

    restore = sub.add_parser("restore", help="Restore a backup to a directory")
    restore.add_argument("--dest", required=True)
    restore.add_argument("--target", required=True)
    restore.add_argument("--backup-id", default=None)

    drill = sub.add_parser("drill", help="Run a restore drill into a scratch directory")
    drill.add_argument("--dest", required=True)
    drill.add_argument("--backup-id", default=None)
    drill.add_argument("--report", default=None, help="Optional path to write the JSON drill report")

    retention = sub.add_parser("retention", help="Plan or apply retention cleanup (dry-run by default)")
    retention.add_argument("--dest", required=True)
    retention.add_argument("--keep-daily", type=int, default=7)
    retention.add_argument("--keep-weekly", type=int, default=4)
    retention.add_argument("--apply", action="store_true", help="Actually delete expired backups")

    log = sub.add_parser("log", help="Show the structured backup log")
    log.add_argument("--dest", required=True)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        if args.command == "backup":
            result = run_backup(Path(args.source), Path(args.dest), backup_id=args.backup_id, dry_run=args.dry_run)
            payload = {
                "backup_id": result.backup_id,
                "dry_run": result.dry_run,
                "files_total": result.files_total,
                "added": result.diff.added,
                "changed": result.diff.changed,
                "removed": result.diff.removed,
                "unchanged": result.diff.unchanged,
                "bytes_copied": result.bytes_copied,
            }
            print(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True))
            return 0
        if args.command == "list":
            for info in list_backups(Path(args.dest)):
                print(f"{info.backup_id} {info.created_at} files={info.file_count} copied={info.copied_count}")
            return 0
        if args.command == "verify":
            report = verify_backup(Path(args.dest), args.backup_id)
            print(json.dumps(report.to_dict(), ensure_ascii=False, indent=2, sort_keys=True))
            return 0 if report.is_healthy else 1
        if args.command == "restore":
            report = restore_backup(Path(args.dest), Path(args.target), args.backup_id)
            print(json.dumps(report.to_dict(), ensure_ascii=False, indent=2, sort_keys=True))
            return 0 if report.success else 1
        if args.command == "drill":
            report = run_restore_drill(Path(args.dest), args.backup_id)
            if args.report:
                write_drill_report(report, Path(args.report))
            print(json.dumps(report.to_dict(), ensure_ascii=False, indent=2, sort_keys=True))
            return 0 if report.success else 1
        if args.command == "retention":
            policy = RetentionPolicy(keep_daily=args.keep_daily, keep_weekly=args.keep_weekly)
            result = apply_retention(Path(args.dest), policy, dry_run=not args.apply)
            payload = {"dry_run": result.dry_run, "keep": result.plan.keep, "delete": result.plan.delete, "deleted": result.deleted}
            print(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True))
            return 0
        if args.command == "log":
            for record in read_log(Path(args.dest)):
                print(json.dumps(record, ensure_ascii=False, sort_keys=True))
            return 0
    except (FileNotFoundError, FileExistsError, NotADirectoryError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
