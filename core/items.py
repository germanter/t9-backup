"""
Items: the user's configured backup targets (one folder each).

data/items/<uuid>/
    item.json       feature, preset, name, non-secret config
    logs.jsonl      one JSON event per line
    backups/        see core/backups.py
Secrets never land in item.json; they go to core.creds.
"""
from __future__ import annotations

import json
import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from core import fs, migrations
from core.creds import CredStore


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@dataclass
class Item:
    id: str
    feature: str
    preset: str | None
    name: str
    config: dict = field(default_factory=dict)
    created: str = ""
    updated: str = ""
    encrypted: bool = True          # private (True) / public (False) - fixed at creation
    pinned: str = ""                # when it was pinned (ISO time); "" = not pinned
    schema_version: int = 1

    def to_doc(self) -> dict:
        return asdict(self)


class ItemStore:
    def __init__(self, items_dir: Path, creds: CredStore):
        self.dir = items_dir
        self.creds = creds

    # ── paths ────────────────────────────────────────────────────────────────
    def item_dir(self, item_id: str) -> Path:
        return self.dir / item_id

    def backups_dir(self, item_id: str) -> Path:
        return self.item_dir(item_id) / "backups"

    def _file(self, item_id: str) -> Path:
        return self.item_dir(item_id) / "item.json"

    # ── read ─────────────────────────────────────────────────────────────────
    def list(self) -> list[Item]:
        out = []
        if self.dir.is_dir():
            for d in self.dir.iterdir():
                if (d / "item.json").is_file():
                    try:
                        out.append(self.get(d.name))
                    except Exception:
                        continue
        return sorted(out, key=lambda i: i.name.lower())

    def get(self, item_id: str) -> Item:
        doc = fs.read_json(self._file(item_id))
        if doc is None:
            raise KeyError(item_id)
        doc, changed = migrations.upgrade("item", doc)
        item = Item(**{k: doc[k] for k in Item.__dataclass_fields__ if k in doc})
        if changed:
            self._write(item)
        return item

    def secrets(self, item_id: str) -> dict[str, str]:
        return self.creds.get_all(item_id)

    # ── write ────────────────────────────────────────────────────────────────
    def _write(self, item: Item) -> None:
        fs.write_json(self._file(item.id), migrations.stamp("item", item.to_doc()))

    def create(self, feature: str, preset: str | None, name: str,
               config: dict, secrets: dict[str, str], encrypted: bool = True) -> Item:
        ts = now_iso()
        item = Item(str(uuid.uuid4()), feature, preset, name.strip(), config, ts, ts, bool(encrypted))
        fs.ensure_dir(self.backups_dir(item.id))
        self._write(item)
        if secrets:
            self.creds.set_many(item.id, secrets)
        self.log(item.id, "created", feature=feature, preset=preset,
                 visibility="private" if encrypted else "public")
        return item

    def update(self, item: Item, secrets: dict[str, str] | None = None) -> Item:
        stored = self.get(item.id)
        if stored.encrypted != item.encrypted:
            raise ValueError("Private / public is fixed when an item is created.")
        item.pinned = stored.pinned                 # pinning is its own action (set_pinned), never an edit
        item.updated = now_iso()
        self._write(item)
        if secrets:
            self.creds.set_many(item.id, secrets)
        self.log(item.id, "updated", secrets_changed=sorted(secrets or {}))
        return item

    def set_pinned(self, item_id: str, on: bool) -> Item:
        """Pin / unpin. Not an edit: `updated` and the activity log stay as they are."""
        item = self.get(item_id)
        if bool(item.pinned) != on:
            item.pinned = now_iso() if on else ""
            self._write(item)
        return item

    @staticmethod
    def pinned_first(items: list[Item]) -> list[Item]:
        """Pinned items on top (last pinned first), the rest in their given order."""
        pins = sorted((i for i in items if i.pinned), key=lambda i: i.pinned, reverse=True)
        return pins + [i for i in items if not i.pinned]

    def delete(self, item_id: str) -> None:
        fs.delete(self.item_dir(item_id))
        self.creds.delete_item(item_id)

    # ── logs ─────────────────────────────────────────────────────────────────
    def log(self, item_id: str, event: str, **data) -> None:
        rec = {"ts": now_iso(), "event": event, **data}
        fs.append_line(self.item_dir(item_id) / "logs.jsonl", json.dumps(rec, ensure_ascii=False))

    def clear_logs(self, item_id: str) -> None:
        p = self.item_dir(item_id) / "logs.jsonl"
        if p.exists():
            fs.delete(p)

    def logs(self, item_id: str, limit: int = 200) -> list[dict]:
        p = self.item_dir(item_id) / "logs.jsonl"
        if not p.is_file():
            return []
        lines = p.read_text(encoding="utf-8").splitlines()[-limit:]
        out = []
        for ln in reversed(lines):
            try:
                out.append(json.loads(ln))
            except json.JSONDecodeError:
                pass
        return out
