"""
Drafts: an unfinished "new item" form, saved as you type so nothing is lost
when you navigate away. At most one draft per engine.

data/drafts/<feature>.json   preset, name, visibility, non-secret field values
secr/creds.json              secret fields, sealed like any credential (key "draft:<feature>")
Starting a new item for an engine replaces its draft; creating the item removes it.
"""
from __future__ import annotations

from pathlib import Path

from core import fs, migrations
from core.creds import CredStore
from core.items import now_iso


def _cred_key(feature: str) -> str:
    return f"draft:{feature}"


class DraftStore:
    def __init__(self, drafts_dir: Path, creds: CredStore):
        self.dir = drafts_dir
        self.creds = creds

    def _file(self, feature: str) -> Path:
        return self.dir / f"{feature}.json"

    def get(self, feature: str) -> dict | None:
        doc = fs.read_json(self._file(feature))
        if doc is None:
            return None
        doc, changed = migrations.upgrade("draft", doc)
        if changed:
            fs.write_json(self._file(feature), doc)
        return doc

    def secrets(self, feature: str) -> dict[str, str]:
        return self.creds.get_all(_cred_key(feature))

    def list(self) -> list[dict]:
        if not self.dir.is_dir():
            return []
        out = [self.get(p.stem) for p in sorted(self.dir.glob("*.json"))]
        return [d for d in out if d]

    def new(self, feature: str, preset: str | None) -> dict:
        """Start a fresh draft for this engine (replaces any existing one)."""
        self.discard(feature)
        return self.save(feature, preset, "", True, {}, {})

    def save(self, feature: str, preset: str | None, name: str, encrypted: bool,
             config: dict, secrets: dict[str, str]) -> dict:
        doc = migrations.stamp("draft", {
            "feature": feature, "preset": preset, "name": name, "encrypted": bool(encrypted),
            "config": config, "updated": now_iso(),
        })
        fs.write_json(self._file(feature), doc)
        self.creds.delete_item(_cred_key(feature))
        if secrets:
            self.creds.set_many(_cred_key(feature), secrets)
        return doc

    def discard(self, feature: str) -> None:
        if self._file(feature).exists():
            fs.delete(self._file(feature))
        self.creds.delete_item(_cred_key(feature))
