# Changelog

## 0.1.0

- Incremental backup engine with SHA-256 hash comparison and a full
  snapshot manifest per backup; only added or changed files are copied.
- Backup listing and chain resolution so any snapshot can be restored
  from the copies stored across earlier backups.
- Integrity verification that re-hashes every manifest entry and
  reports corrupted and missing files separately.
- Restore drills that restore into a scratch directory, verify every
  restored file, and emit a structured drill report.
- Retention planning by daily and weekly keep counts with a dry-run
  mode that deletes nothing; applying a plan first materializes kept
  backups so they remain restorable after older chain links are removed.
- Structured JSON-lines backup log recording backups, retention runs,
  and restore drills.
- Command line interface: backup, list, verify, restore, drill,
  retention, and log subcommands.
- Runnable demo and a unittest suite including fixed-seed randomized
  oracle tests against brute-force references.
