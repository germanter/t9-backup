"""
Startup: claim the signed root, arm the filesystem guard, open every store.
The UI receives one AppContext and never builds paths itself.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from logging.handlers import RotatingFileHandler
from pathlib import Path

from central.config import APP, version_str
from core import backups, fs, root
from core.creds import CredStore
from core.drafts import DraftStore
from core.items import ItemStore
from core.registry import Registry
from core.root import RootInfo
from core.settings import Settings
from core.tools import ToolManager
from core.vault import Vault


@dataclass
class AppContext:
    root: RootInfo
    settings: Settings
    vault: Vault
    creds: CredStore
    items: ItemStore
    drafts: DraftStore
    tools: ToolManager
    registry: Registry


def _logging(logs_dir: Path) -> None:
    h = RotatingFileHandler(logs_dir / "app.log", maxBytes=2_000_000, backupCount=3, encoding="utf-8")
    h.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    lg = logging.getLogger("t9")
    lg.setLevel(logging.INFO)
    if not any(isinstance(x, RotatingFileHandler) for x in lg.handlers):
        lg.addHandler(h)


def boot(base: Path | None = None) -> AppContext:
    info = root.resolve(base)
    fs.init(info.path)
    _logging(info.sub("logs"))
    log = logging.getLogger("t9.boot")
    log.info("%s %s · root %s (slot %d, created=%s)", APP["full_name"], version_str(),
             info.path, info.slot, info.created)
    if info.other_signed:
        log.warning("other signed roots ignored: %s", [str(p) for p in info.other_signed])

    registry = Registry()
    creds = CredStore(info.sub("secrets"))
    items = ItemStore(info.sub("items"), creds)
    tools = ToolManager(info.sub("tools"), info.sub("tmp"), registry.tool_specs())

    swept = backups.sweep_unfinished(info.sub("items"))
    if swept:
        log.info("removed %d unfinished backup folder(s)", swept)
    tools.sweep_tmp()

    return AppContext(
        root=info,
        settings=Settings(info.sub("data")),
        vault=Vault(info.sub("secrets")),
        creds=creds,
        items=items,
        drafts=DraftStore(info.sub("drafts"), creds),
        tools=tools,
        registry=registry,
    )
