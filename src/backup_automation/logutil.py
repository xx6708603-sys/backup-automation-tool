"""Structured JSON-lines backup logging."""
from __future__ import annotations

import json
from pathlib import Path

LOG_NAME = "backup_log.jsonl"


def log_path(dest_root: Path) -> Path:
    return Path(dest_root) / LOG_NAME


def append_log(dest_root: Path, record: dict) -> Path:
    target = log_path(dest_root)
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(record, ensure_ascii=False, sort_keys=True) + "\n")
    return target


def read_log(dest_root: Path) -> list[dict]:
    target = log_path(dest_root)
    if not target.is_file():
        return []
    records: list[dict] = []
    for line in target.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line:
            records.append(json.loads(line))
    return records
