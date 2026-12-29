"""
User settings (data/settings.json). Only what the user may change lives here;
locked decisions stay in central.config.
"""
from __future__ import annotations

from pathlib import Path

from central.config import THEME
from core import fs, migrations

DEFAULTS = {
    "theme_mode": THEME["default"],
    "sidebar_group_by_feature": True,
    "ask_password_on_login": True,
}


class Settings:
    def __init__(self, data_dir: Path):
        self.path = data_dir / "settings.json"
        doc = fs.read_json(self.path) or migrations.stamp("settings", dict(DEFAULTS))
        doc, changed = migrations.upgrade("settings", doc)
        self._doc = {**DEFAULTS, **doc}
        if changed or not self.path.exists():
            self._save()

    def _save(self) -> None:
        fs.write_json(self.path, migrations.stamp("settings", self._doc))

    def get(self, key: str):
        if key == "theme_mode" and not THEME["user_can_switch"]:
            return THEME["default"]
        return self._doc.get(key, DEFAULTS.get(key))

    def set(self, key: str, value) -> None:
        if key == "theme_mode" and not THEME["user_can_switch"]:
            return
        self._doc[key] = value
        self._save()
