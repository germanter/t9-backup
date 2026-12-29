"""
Backup records on disk.

data/items/<id>/backups/<YYYYmmdd-HHMMSS>_<short>/
    manifest.json        what, when, how big, which tool, sha256 per payload
    <payload>.t9enc      encrypted payload(s)
A folder ending in ".part" is an unfinished run and is cleaned at startup.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path

from core import crypto, fs, migrations

PART = ".part"


@dataclass
class Backup:
    id: str
    item_id: str
    path: Path
    manifest: dict

    @property
    def created(self) -> datetime:
        return datetime.fromisoformat(self.manifest["created_utc"])

    @property
    def size(self) -> int:
        return sum(p.get("encrypted_bytes", 0) for p in self.manifest.get("payload", []))

    @property
    def plain_size(self) -> int:
        return sum(p.get("plaintext_bytes", 0) for p in self.manifest.get("payload", []))

    @property
    def encrypted(self) -> bool:
        return bool(self.manifest.get("encrypted", True))

    def payload_files(self) -> list[Path]:
        return [self.path / p["file"] for p in self.manifest.get("payload", [])]


def list_for(backups_dir: Path, item_id: str) -> list[Backup]:
    out = []
    if backups_dir.is_dir():
        for d in backups_dir.iterdir():
            if not d.is_dir() or d.name.endswith(PART):
                continue
            doc = fs.read_json(d / "manifest.json")
            if not doc:
                continue
            try:
                doc, _ = migrations.upgrade("manifest", doc)
            except migrations.SchemaError:
                continue
            out.append(Backup(d.name, item_id, d, doc))
    return sorted(out, key=lambda b: b.manifest.get("created_utc", ""), reverse=True)


def all_encrypted_files(items_dir: Path) -> list[Path]:
    """Only sealed payloads (public items' plain files are never re-wrapped)."""
    return sorted(items_dir.glob(f"*/backups/*/*{crypto.EXT}"))


def delete(backup: Backup) -> None:
    fs.delete(backup.path)


def select_keep_last(items: list[Backup], n: int) -> list[Backup]:
    """Backups that fall outside the newest n (list is newest-first)."""
    return items[n:]


def select_older_than(items: list[Backup], days: int) -> list[Backup]:
    cutoff = datetime.now(timezone.utc) - timedelta(days=days)
    return [b for b in items if b.created < cutoff]


def select(items: list[Backup], rule: str) -> list[Backup]:
    """rule: "keep:<n>" · "age:<days>" · "all"."""
    kind, _, n = rule.partition(":")
    if kind == "keep":
        return select_keep_last(items, int(n))
    if kind == "age":
        return select_older_than(items, int(n))
    if kind == "all":
        return list(items)
    raise ValueError(f"Unknown retention rule {rule!r}")


def sweep_unfinished(items_dir: Path) -> int:
    n = 0
    for d in items_dir.glob(f"*/backups/*{PART}"):
        fs.delete(d)
        n += 1
    for f in items_dir.glob(f"*/backups/*/*{crypto.JOURNAL}"):
        crypto.recover_journal(f.with_name(f.name[: -len(crypto.JOURNAL)]))
    return n
