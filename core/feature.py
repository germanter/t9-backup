"""
The contract every backup engine (feature) implements.

Features are pure logic: they declare their form fields, presets and tools,
and implement test/backup/exports. They never import Qt - the UI renders
their forms generically from `fields`.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any, Callable

if TYPE_CHECKING:
    from core.runner import BackupContext


# ── declarations ─────────────────────────────────────────────────────────────
@dataclass(frozen=True)
class Field:
    key: str
    label: str
    kind: str = "text"            # text | int | secret | bool | choice | multiline
    default: Any = None
    required: bool = False
    placeholder: str = ""
    help: str = ""
    choices: tuple[tuple[str, str], ...] = ()     # (value, label) for "choice"
    mono: bool = False

    @property
    def secret(self) -> bool:
        return self.kind == "secret"


@dataclass(frozen=True)
class Preset:
    id: str
    name: str
    icon: str = ""
    defaults: dict = field(default_factory=dict)
    placeholders: dict = field(default_factory=dict)
    hints: tuple[str, ...] = ()
    snippet_title: str = ""
    snippet: str = ""
    snippet_note: str = ""
    docs_url: str = ""


@dataclass(frozen=True)
class Export:
    id: str
    label: str
    icon: str
    run: Callable[["ExportContext"], Path]
    tools: tuple[str, ...] = ()


@dataclass
class TestResult:
    ok: bool
    message: str
    details: dict = field(default_factory=dict)


@dataclass
class ExportContext:
    plain_files: dict[str, Path]          # payload name -> decrypted file
    out_dir: Path
    manifest: dict
    tools: Any                            # core.tools.ToolManager
    progress: Callable[[float | None, str], None]


# ── errors ───────────────────────────────────────────────────────────────────
class ToolMissing(RuntimeError):
    def __init__(self, tool_id: str, min_major: int | None = None, message: str = ""):
        self.tool_id = tool_id
        self.min_major = min_major
        super().__init__(message or f"Tool '{tool_id}' (≥ {min_major}) is not installed.")


class Cancelled(RuntimeError):
    pass


# ── base class ───────────────────────────────────────────────────────────────
class Feature:
    id: str = ""
    name: str = ""
    category: str = ""            # "database" | "storage" | …
    icon: str = "box"
    description: str = ""
    fields: tuple[Field, ...] = ()
    presets: tuple[Preset, ...] = ()
    tools: tuple[str, ...] = ()
    exports: tuple[Export, ...] = ()

    def tool_specs(self) -> list:
        """ToolSpec objects this feature needs (see core.tools)."""
        return []

    def preset(self, preset_id: str | None) -> Preset | None:
        return next((p for p in self.presets if p.id == preset_id), None)

    def secret_keys(self) -> list[str]:
        return [f.key for f in self.fields if f.secret]

    def summary(self, config: dict) -> str:
        """One-line description of an item's target for lists."""
        return ""

    def test_connection(self, config: dict, secrets: dict) -> TestResult:
        raise NotImplementedError

    def backup(self, ctx: "BackupContext") -> dict:
        """Write payload(s) via ctx.payload(name). Return details for the manifest."""
        raise NotImplementedError


def load_presets(path: Path) -> tuple[Preset, ...]:
    data = json.loads(path.read_text(encoding="utf-8"))
    out = []
    for p in data["presets"]:
        p = dict(p)
        p["hints"] = tuple(p.get("hints", ()))
        out.append(Preset(**p))
    return tuple(out)
