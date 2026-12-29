"""
Guarded filesystem access.

Every write and every delete T9 performs goes through this module. A path is
accepted only if it lies strictly inside the signed data root AND the root
still carries its signature at that moment. Anything else is refused.
"""
from __future__ import annotations

import json
import logging
import os
import shutil
import tempfile
from pathlib import Path

from core.root import is_signed

log = logging.getLogger("t9.fs")

_ROOT: Path | None = None


class PathGuardError(PermissionError):
    pass


def init(root: Path) -> None:
    global _ROOT
    _ROOT = root.resolve()


def root() -> Path:
    if _ROOT is None:
        raise PathGuardError("Filesystem guard is not initialised.")
    return _ROOT


def check(path: Path | str) -> Path:
    r = root()
    p = Path(path).resolve()
    if p == r or r not in p.parents:
        raise PathGuardError(f"Refused: {p} is outside the T9 root {r}.")
    if not is_signed(r):
        raise PathGuardError(f"Refused: root {r} lost its signature.")
    return p


def inside(path: Path | str) -> bool:
    try:
        check(path)
        return True
    except PathGuardError:
        return False


# ── deletes ──────────────────────────────────────────────────────────────────
def delete(path: Path | str) -> None:
    p = check(path)
    if p.is_dir() and not p.is_symlink():
        shutil.rmtree(p)
    elif p.exists() or p.is_symlink():
        p.unlink()
    log.info("deleted %s", p)


def clear_dir(path: Path | str) -> int:
    p = check(path)
    n = 0
    if p.is_dir():
        for child in p.iterdir():
            delete(child)
            n += 1
    return n


# ── writes ───────────────────────────────────────────────────────────────────
def ensure_dir(path: Path | str) -> Path:
    p = check(path)
    p.mkdir(parents=True, exist_ok=True)
    return p


def write_bytes(path: Path | str, data: bytes) -> None:
    p = check(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=p.parent, prefix=".tmp-")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, p)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def write_json(path: Path | str, data) -> None:
    write_bytes(path, json.dumps(data, indent=2, ensure_ascii=False).encode("utf-8"))


def read_json(path: Path | str, default=None):
    p = Path(path)
    if not p.is_file():
        return default
    with open(p, "r", encoding="utf-8") as f:
        return json.load(f)


def append_line(path: Path | str, line: str) -> None:
    p = check(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "a", encoding="utf-8") as f:
        f.write(line.rstrip("\n") + "\n")


def rename(src: Path | str, dst: Path | str) -> None:
    os.replace(check(src), check(dst))


def dir_size(path: Path | str) -> int:
    total = 0
    for dp, _, files in os.walk(path):
        for name in files:
            try:
                total += os.path.getsize(os.path.join(dp, name))
            except OSError:
                pass
    return total
