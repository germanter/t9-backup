"""
Data root discovery: finds (or claims) the one folder T9 owns.

Rules
  • A folder is T9's only if it contains the signature file (name-only check).
  • Candidates: T9, T9_1 … T9_<max_slots>. The whole range is scanned so a
    deleted lower slot never makes T9 "forget" its real home.
  • Nothing is created inside an occupied folder that lacks the signature.
  • New roots are claimed atomically: mkdir(exist_ok=False), then signature.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from central.config import LAYOUT, ROOT


class RootError(RuntimeError):
    pass


@dataclass
class RootInfo:
    path: Path
    slot: int                     # 0 → "T9", n → "T9_n"
    created: bool                 # claimed during this launch
    other_signed: list[Path] = field(default_factory=list)

    @property
    def name(self) -> str:
        return self.path.name

    def sub(self, key: str) -> Path:
        return self.path / LAYOUT[key]


def base_dir() -> Path:
    import sys
    var = ROOT["base_env"].get(sys.platform, "XDG_DATA_HOME")
    env = os.environ.get(var)
    return Path(env) if env else Path(ROOT["fallback_base"]).expanduser()


def slot_name(slot: int) -> str:
    return ROOT["dir_name"] if slot == 0 else f"{ROOT['dir_name']}_{slot}"


def is_signed(folder: Path) -> bool:
    return (folder / ROOT["signature"]).is_file()


def resolve(base: Path | None = None) -> RootInfo:
    base = base or base_dir()
    base.mkdir(parents=True, exist_ok=True)

    signed: list[tuple[int, Path]] = []
    first_free: int | None = None
    for slot in range(ROOT["max_slots"] + 1):
        p = base / slot_name(slot)
        if p.exists():
            if p.is_dir() and is_signed(p):
                signed.append((slot, p))
        elif first_free is None:
            first_free = slot

    if signed:
        slot, path = signed[0]
        info = RootInfo(path, slot, False, [p for _, p in signed[1:]])
    else:
        info = _claim(base, first_free)

    for rel in LAYOUT.values():
        (info.path / rel).mkdir(parents=True, exist_ok=True)
    return info


def _claim(base: Path, start: int | None) -> RootInfo:
    if start is None:
        raise RootError(f"No free slot under {base} (checked {ROOT['max_slots']} names).")
    for slot in range(start, ROOT["max_slots"] + 1):
        p = base / slot_name(slot)
        try:
            p.mkdir(exist_ok=False)
        except FileExistsError:
            continue                      # someone took it meanwhile; never reuse
        (p / ROOT["signature"]).touch(exist_ok=False)
        return RootInfo(p, slot, True)
    raise RootError(f"No free slot under {base}.")
