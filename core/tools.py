"""
External tool manager (pg_dump & co.).

Nothing is bundled in the exe and nothing is installed on first launch.
Tools are installed, updated, verified and removed by the user from the
Tools page, and persist until removed.

sys/tools/<tool_id>/<version>/
    tool.json        version, source, sha256 of every file
    <files…>
Several versions can live side by side; features pick the one they need.

A tool can also be *linked*: tool.json then points at a folder the system's
package manager owns (Linux: /usr/lib/postgresql/17/bin). Nothing is copied,
so apt/dnf updates keep it current; removing the link never touches it.
"""
from __future__ import annotations

import hashlib
import logging
import re
import subprocess
import sys
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

from core import fs, migrations

log = logging.getLogger("t9.tools")

Progress = Callable[[float | None, str], None]

NO_WINDOW = 0x08000000 if sys.platform == "win32" else 0     # CREATE_NO_WINDOW


def run_quiet(args: list[str], **kw) -> subprocess.CompletedProcess:
    return subprocess.run(args, capture_output=True, text=True, creationflags=NO_WINDOW, **kw)


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def vkey(version: str) -> tuple:
    return tuple(int(x) for x in re.findall(r"\d+", version))


@dataclass
class RemoteVersion:
    version: str
    major: int
    supported: bool = True
    current: bool = False
    note: str = ""


@dataclass
class InstalledTool:
    tool_id: str
    version: str
    path: Path
    doc: dict = field(default_factory=dict)
    status: str = "unknown"          # ok | broken | unknown
    problem: str = ""

    @property
    def major(self) -> int:
        return vkey(self.version)[0]

    @property
    def linked(self) -> bool:
        return bool(self.doc.get("linked"))

    @property
    def bin_dir(self) -> Path:
        return Path(self.doc["linked"]) if self.linked else self.path

    def exe(self, name: str) -> Path:
        suffix = ".exe" if sys.platform == "win32" else ""
        return self.bin_dir / f"{name}{suffix}"


class ToolSpec:
    """Implemented by features (e.g. features/postgres/tool.py)."""

    id: str = ""
    name: str = ""
    executables: tuple[str, ...] = ()
    version_probe: str = ""                       # executable used for --version

    def remote_versions(self) -> list[RemoteVersion]:
        raise NotImplementedError

    def install_remote(self, version: str, dest: Path, progress: Progress) -> dict:
        """Populate dest; return {'source': …}."""
        raise NotImplementedError

    def install_archive(self, archive: Path, dest: Path, progress: Progress) -> dict:
        raise NotImplementedError

    def install_folder(self, folder: Path, dest: Path, progress: Progress) -> dict:
        raise NotImplementedError

    def system_candidates(self) -> list[Path]:
        """Folders where the OS already has this tool (linked, not copied)."""
        return []

    def probe_version(self, dest: Path) -> str:
        suffix = ".exe" if sys.platform == "win32" else ""
        r = run_quiet([str(dest / f"{self.version_probe}{suffix}"), "--version"], timeout=20)
        if r.returncode != 0:
            raise RuntimeError((r.stderr or r.stdout).strip() or f"exit code {r.returncode}")
        m = re.search(r"(\d+(?:\.\d+)+)", r.stdout)
        if not m:
            raise RuntimeError(f"Unrecognised version output: {r.stdout.strip()!r}")
        return m.group(1)


class ToolManager:
    def __init__(self, tools_dir: Path, tmp_dir: Path, specs: list[ToolSpec]):
        self.dir = tools_dir
        self.tmp = tmp_dir
        self.specs = {s.id: s for s in specs}

    # ── query ────────────────────────────────────────────────────────────────
    def installed(self, tool_id: str, verify: bool = False) -> list[InstalledTool]:
        base = self.dir / tool_id
        out = []
        if base.is_dir():
            for d in base.iterdir():
                doc = fs.read_json(d / "tool.json")
                if not d.is_dir() or not doc:
                    continue
                doc, _ = migrations.upgrade("tool", doc)
                t = InstalledTool(tool_id, doc["version"], d, doc)
                if verify:
                    self._verify(t)
                elif t.linked:
                    probe = self.specs[tool_id].version_probe
                    ok = t.exe(probe).is_file()
                    t.status, t.problem = ("ok", "") if ok else ("broken", f"{t.bin_dir} no longer has {probe}")
                else:
                    missing = [f for f in doc.get("files", {}) if not (d / f).is_file()]
                    t.status = "broken" if missing else "ok"
                    t.problem = f"missing {len(missing)} file(s)" if missing else ""
                out.append(t)
        return sorted(out, key=lambda t: vkey(t.version), reverse=True)

    def _verify(self, t: InstalledTool) -> None:
        if t.linked:
            try:
                found = self.specs[t.tool_id].probe_version(t.bin_dir)
                t.status, t.problem = ("ok", "") if found == t.version else (
                    "ok", f"system now has {found}")
            except Exception as e:
                t.status, t.problem = "broken", str(e)
            return
        bad = []
        for rel, digest in t.doc.get("files", {}).items():
            p = t.path / rel
            if not p.is_file() or sha256_file(p) != digest:
                bad.append(rel)
        if bad:
            t.status, t.problem = "broken", f"{len(bad)} file(s) changed or missing"
            return
        try:
            self.specs[t.tool_id].probe_version(t.path)
            t.status, t.problem = "ok", ""
        except Exception as e:
            t.status, t.problem = "broken", str(e)

    def verify(self, tool_id: str, version: str) -> InstalledTool:
        t = next(x for x in self.installed(tool_id) if x.version == version)
        self._verify(t)
        return t

    def pick(self, tool_id: str, min_major: int | None = None) -> InstalledTool | None:
        """Newest healthy install with major ≥ min_major."""
        for t in self.installed(tool_id):
            if t.status == "ok" and (min_major is None or t.major >= min_major):
                return t
        return None

    # ── install / remove ─────────────────────────────────────────────────────
    def _install(self, tool_id: str, label: str, fill: Callable[[Path], dict], progress: Progress) -> InstalledTool:
        spec = self.specs[tool_id]
        stage = self.tmp / f"install-{tool_id}-{datetime.now().strftime('%Y%m%d%H%M%S%f')}"
        fs.ensure_dir(stage)
        try:
            info = fill(stage)
            progress(None, "Checking binaries…")
            version = spec.probe_version(stage)
            files = {
                str(p.relative_to(stage)).replace("\\", "/"): sha256_file(p)
                for p in stage.rglob("*") if p.is_file()
            }
            doc = migrations.stamp("tool", {
                "tool": tool_id,
                "version": version,
                "installed_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "source": info.get("source", label),
                "files": files,
            })
            fs.write_json(stage / "tool.json", doc)
            dest = self.dir / tool_id / version
            if dest.exists():
                fs.delete(dest)
            fs.ensure_dir(dest.parent)
            fs.rename(stage, dest)
            log.info("installed %s %s from %s", tool_id, version, doc["source"])
            return InstalledTool(tool_id, version, dest, doc, "ok")
        except BaseException:
            if stage.exists():
                fs.delete(stage)
            raise

    def install_remote(self, tool_id: str, version: str, progress: Progress) -> InstalledTool:
        spec = self.specs[tool_id]
        return self._install(tool_id, "remote", lambda d: spec.install_remote(version, d, progress), progress)

    def install_archive(self, tool_id: str, archive: Path, progress: Progress) -> InstalledTool:
        spec = self.specs[tool_id]
        return self._install(tool_id, str(archive), lambda d: spec.install_archive(archive, d, progress), progress)

    def install_folder(self, tool_id: str, folder: Path, progress: Progress) -> InstalledTool:
        spec = self.specs[tool_id]
        return self._install(tool_id, str(folder), lambda d: spec.install_folder(folder, d, progress), progress)

    def system_found(self, tool_id: str) -> list[tuple[Path, str]]:
        """(folder, version) for every system installation that answers --version."""
        spec = self.specs[tool_id]
        out, seen = [], set()
        for folder in spec.system_candidates():
            try:
                real = folder.resolve()
                if real in seen:
                    continue
                seen.add(real)
                out.append((folder, spec.probe_version(folder)))
            except Exception:
                continue
        return sorted(out, key=lambda x: vkey(x[1]), reverse=True)

    def link_system(self, tool_id: str, folder: Path) -> InstalledTool:
        """Register a system installation without copying it."""
        spec = self.specs[tool_id]
        version = spec.probe_version(folder)
        doc = migrations.stamp("tool", {
            "tool": tool_id,
            "version": version,
            "installed_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "source": f"system: {folder}",
            "linked": str(folder),
            "files": {},
        })
        dest = self.dir / tool_id / f"{version}-system"
        if dest.exists():
            fs.delete(dest)
        fs.write_json(dest / "tool.json", doc)
        return InstalledTool(tool_id, version, dest, doc, "ok")

    def remove(self, tool_id: str, version: str) -> None:
        """Removes T9's copy, or only the link (a system installation is never touched)."""
        for t in self.installed(tool_id):
            if t.version == version:
                fs.delete(t.path)
                return

    def remove_all(self, tool_id: str) -> None:
        p = self.dir / tool_id
        if p.exists():
            fs.delete(p)

    def sweep_tmp(self) -> None:
        if self.tmp.exists():
            fs.clear_dir(self.tmp)
