"""Backup manifest model, persistence, and diffing."""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from .scanner import FileInfo

MANIFEST_VERSION = 1
MANIFEST_NAME = "manifest.json"


@dataclass(frozen=True)
class ManifestEntry:
    rel_path: str
    sha256: str
    size: int

    def to_dict(self) -> dict:
        return {"rel_path": self.rel_path, "sha256": self.sha256, "size": self.size}

    @classmethod
    def from_dict(cls, data: dict) -> "ManifestEntry":
        return cls(rel_path=str(data["rel_path"]), sha256=str(data["sha256"]), size=int(data["size"]))


@dataclass
class Manifest:
    backup_id: str
    created_at: str
    files: dict[str, ManifestEntry] = field(default_factory=dict)
    copied: list[str] = field(default_factory=list)
    parent_id: str | None = None
    version: int = MANIFEST_VERSION

    def to_dict(self) -> dict:
        return {
            "version": self.version,
            "backup_id": self.backup_id,
            "created_at": self.created_at,
            "parent_id": self.parent_id,
            "copied": sorted(self.copied),
            "files": [self.files[key].to_dict() for key in sorted(self.files)],
        }

    @classmethod
    def from_dict(cls, data: dict) -> "Manifest":
        files = {}
        for raw in data.get("files", []):
            entry = ManifestEntry.from_dict(raw)
            files[entry.rel_path] = entry
        return cls(
            backup_id=str(data["backup_id"]),
            created_at=str(data["created_at"]),
            files=files,
            copied=[str(item) for item in data.get("copied", [])],
            parent_id=data.get("parent_id"),
            version=int(data.get("version", MANIFEST_VERSION)),
        )

    def save(self, backup_dir: Path) -> Path:
        target = Path(backup_dir) / MANIFEST_NAME
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(self.to_dict(), ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        return target

    @classmethod
    def load(cls, backup_dir: Path) -> "Manifest":
        target = Path(backup_dir) / MANIFEST_NAME
        if not target.is_file():
            raise FileNotFoundError(f"manifest not found: {target}")
        return cls.from_dict(json.loads(target.read_text(encoding="utf-8")))

    @classmethod
    def from_scan(cls, backup_id: str, created_at: str, scanned: list[FileInfo], copied: list[str], parent_id: str | None) -> "Manifest":
        files = {item.rel_path: ManifestEntry(rel_path=item.rel_path, sha256=item.sha256, size=item.size) for item in scanned}
        return cls(backup_id=backup_id, created_at=created_at, files=files, copied=sorted(copied), parent_id=parent_id)


@dataclass(frozen=True)
class ManifestDiff:
    added: list[str]
    changed: list[str]
    removed: list[str]
    unchanged: list[str]

    @property
    def to_copy(self) -> list[str]:
        return sorted(self.added + self.changed)


def diff_manifests(old: Manifest | None, scanned: list[FileInfo]) -> ManifestDiff:
    """Compare a previous manifest against a fresh scan."""
    new_map = {item.rel_path: item for item in scanned}
    if old is None:
        return ManifestDiff(added=sorted(new_map), changed=[], removed=[], unchanged=[])
    added: list[str] = []
    changed: list[str] = []
    unchanged: list[str] = []
    for rel, item in new_map.items():
        previous = old.files.get(rel)
        if previous is None:
            added.append(rel)
        elif previous.sha256 != item.sha256 or previous.size != item.size:
            changed.append(rel)
        else:
            unchanged.append(rel)
    removed = [rel for rel in old.files if rel not in new_map]
    return ManifestDiff(added=sorted(added), changed=sorted(changed), removed=sorted(removed), unchanged=sorted(unchanged))
