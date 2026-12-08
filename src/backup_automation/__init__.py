"""backup-automation-tool: incremental backup with verification and restore drills."""
from .engine import BackupInfo, BackupResult, list_backups, run_backup
from .manifest import Manifest, ManifestDiff, diff_manifests
from .restore import DrillReport, RestoreReport, restore_backup, run_restore_drill
from .retention import RetentionPlan, RetentionPolicy, apply_retention, plan_retention
from .scanner import FileInfo, hash_file, scan_directory
from .verify import VerifyReport, verify_backup

__version__ = "0.1.0"

__all__ = [
    "BackupInfo",
    "BackupResult",
    "DrillReport",
    "FileInfo",
    "Manifest",
    "ManifestDiff",
    "RestoreReport",
    "RetentionPlan",
    "RetentionPolicy",
    "VerifyReport",
    "__version__",
    "apply_retention",
    "diff_manifests",
    "hash_file",
    "list_backups",
    "plan_retention",
    "restore_backup",
    "run_backup",
    "run_restore_drill",
    "scan_directory",
    "verify_backup",
]
