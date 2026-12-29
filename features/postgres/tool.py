"""
PostgreSQL client tools (pg_dump, pg_restore, psql, pg_dumpall).

Remote install (Windows): reads the official EDB binaries zip over HTTP Range
requests, follows the PE import tables of the executables, and pulls only the
exact DLL closure (≈5 MB instead of ≈330 MB). A DLL not found next to the
executables (e.g. vcruntime140.dll) is taken from anywhere else in the
archive, so the tools run without any system-wide install.
"""
from __future__ import annotations

import shutil
import sys
import zipfile
from pathlib import Path
from typing import Callable

from central.config import TOOL_SOURCES
from core import net
from shared import bundle
from core.tools import Progress, RemoteVersion, ToolSpec, vkey

SRC = TOOL_SOURCES["pg"]
EXES = ("pg_dump", "pg_restore", "psql", "pg_dumpall")


def _is_system_dll(name: str) -> bool:
    n = name.lower()
    return n.startswith(("api-ms-win-", "ext-ms-")) or n in {
        "kernel32.dll", "advapi32.dll", "user32.dll", "shell32.dll", "ws2_32.dll", "secur32.dll",
        "crypt32.dll", "wldap32.dll", "ole32.dll", "oleaut32.dll", "shlwapi.dll", "gdi32.dll",
        "bcrypt.dll", "ntdll.dll", "msvcrt.dll", "rpcrt4.dll", "userenv.dll", "iphlpapi.dll",
        "dnsapi.dll", "normaliz.dll", "version.dll", "winmm.dll", "comdlg32.dll", "comctl32.dll",
    }


# Microsoft C/C++ runtime. One source only: the copy built into T9.exe (build/t9.spec bundles it
# into "runtime/"). It is copied into each tool folder, never taken from the archive or the system.
# It is x64 in every build, because the PostgreSQL tools are x64 (emulated on Windows on ARM).
MSVC_RUNTIME = {"vcruntime140.dll", "vcruntime140_1.dll", "msvcp140.dll", "msvcp140_1.dll",
                "msvcp140_2.dll", "concrt140.dll"}


def bundled_runtime(name: str) -> Path:
    path = bundle.base() / "runtime" / name
    if getattr(sys, "frozen", False):
        return path
    built = bundle.base() / "build" / "runtime-x64" / name             # from source, after a build
    return built if built.is_file() else Path(sys.base_prefix) / name


def pe_machine(data: bytes) -> int | None:
    """CPU type of a Windows binary (0x8664 x64, 0xAA64 arm64), None if not a PE file."""
    import pefile
    try:
        return pefile.PE(data=data, fast_load=True).FILE_HEADER.Machine
    except pefile.PEFormatError:
        return None


def _imports(data: bytes) -> list[str]:
    import pefile
    pe = pefile.PE(data=data, fast_load=True)
    pe.parse_data_directories(directories=[pefile.DIRECTORY_ENTRY["IMAGE_DIRECTORY_ENTRY_IMPORT"]])
    return [e.dll.decode("ascii", "replace") for e in getattr(pe, "DIRECTORY_ENTRY_IMPORT", [])]


def _extract_closure(z: zipfile.ZipFile, dest: Path, progress: Progress,
                     runtime: Callable[[str], Path] = bundled_runtime) -> list[str]:
    infos = [i for i in z.infolist() if not i.is_dir()]
    by_name_bin: dict[str, zipfile.ZipInfo] = {}
    by_name_any: dict[str, zipfile.ZipInfo] = {}
    for i in infos:
        base = i.filename.rsplit("/", 1)[-1].lower()
        by_name_any.setdefault(base, i)
        if "/bin/" in i.filename.lower():
            by_name_bin.setdefault(base, i)

    todo = [f"{e}.exe" for e in EXES]
    done: list[str] = []
    seen: set[str] = set()
    tools_machine: int | None = None
    while todo:
        name = todo.pop(0).lower()
        if name in seen:
            continue
        seen.add(name)
        if name in MSVC_RUNTIME:                       # always from T9.exe, even if the archive has one
            src = runtime(name)
            if not src.is_file():
                raise RuntimeError(f"{name} is missing from this T9 build. This T9 build is incomplete; use an official build.")
            m = pe_machine(src.read_bytes())
            if m is not None and tools_machine is not None and m != tools_machine:
                raise RuntimeError(f"{name} in this T9 build is for CPU {m:#x}, the PostgreSQL tools "
                                   f"need {tools_machine:#x}. This T9 build is incomplete; use an official build.")
            shutil.copy2(src, dest / name)
            done.append(name)
            continue
        info = by_name_bin.get(name) or by_name_any.get(name)
        if info is None:
            if name.endswith(".exe"):
                raise RuntimeError(f"{name} not found in archive.")
            if not _is_system_dll(name):
                raise RuntimeError(f"Dependency {name} not found in archive.")
            continue
        progress(None, f"Fetching {name}")
        data = z.read(info)
        if name.endswith(".exe") and tools_machine is None:
            tools_machine = pe_machine(data)
        (dest / info.filename.rsplit("/", 1)[-1]).write_bytes(data)
        done.append(name)
        for dep in _imports(data):
            if not _is_system_dll(dep):
                todo.append(dep)
    return done


class PgToolSpec(ToolSpec):
    id = "pg"
    name = "PostgreSQL client"
    executables = EXES
    version_probe = "pg_dump"

    # ── catalogue ────────────────────────────────────────────────────────────
    def remote_versions(self) -> list[RemoteVersion]:
        feed = net.get_json(SRC["versions_feed"])
        out = []
        for v in feed:
            try:
                major = int(str(v["major"]).split(".")[0])
            except ValueError:
                continue
            if major < SRC["min_major"] or "." in str(v["major"]):
                continue
            out.append(RemoteVersion(
                version=f"{major}.{v['latestMinor']}",
                major=major,
                supported=bool(v.get("supported")),
                current=bool(v.get("current")),
                note="" if v.get("supported") else "end of life",
            ))
        return sorted(out, key=lambda r: vkey(r.version), reverse=True)

    def _resolve_url(self, version: str, progress: Progress) -> tuple[str, str]:
        """Exact version, or step back through minors if EDB has not published it yet."""
        major, minor = vkey(version)[:2]
        for m in range(minor, -1, -1):
            v = f"{major}.{m}"
            url = SRC["windows_zip"].format(version=v)
            progress(None, f"Looking for {v}…")
            if net.exists(url):
                return v, url
        raise RuntimeError(f"No Windows binaries published for PostgreSQL {major}.")

    def system_candidates(self) -> list[Path]:
        import glob
        import shutil as _sh
        found: list[Path] = []
        on_path = _sh.which("pg_dump")
        if on_path:
            found.append(Path(on_path).resolve().parent)
        if sys.platform == "win32":
            patterns = [r"C:\Program Files\PostgreSQL\*\bin"]
        else:
            patterns = ["/usr/lib/postgresql/*/bin",        # Debian / Ubuntu (apt)
                        "/usr/pgsql-*/bin",                 # RHEL / Fedora (PGDG dnf)
                        "/opt/homebrew/opt/postgresql@*/bin", "/usr/local/opt/postgresql@*/bin"]
        for pat in patterns:
            found += [Path(p) for p in glob.glob(pat)]
        suffix = ".exe" if sys.platform == "win32" else ""
        return [p for p in found if (p / f"pg_dump{suffix}").is_file()]

    # ── installers ───────────────────────────────────────────────────────────
    def install_remote(self, version: str, dest: Path, progress: Progress) -> dict:
        if sys.platform != "win32":
            raise RuntimeError("Remote install provides Windows binaries. Use 'From folder' on this OS.")
        return self.fetch_remote(version, dest, progress)

    def fetch_remote(self, version: str, dest: Path, progress: Progress, **closure_kw) -> dict:
        """Platform-independent part of the remote install (tested on every supported version)."""
        v, url = self._resolve_url(version, progress)
        rf = net.RemoteFile(url, on_bytes=lambda n: progress(None, f"Downloaded {n / 1e6:.1f} MB"))
        with zipfile.ZipFile(rf) as z:
            files = _extract_closure(z, dest, progress, **closure_kw)
        return {"source": url, "version": v, "files": files, "downloaded_bytes": rf.fetched}

    def install_archive(self, archive: Path, dest: Path, progress: Progress) -> dict:
        with zipfile.ZipFile(archive) as z:
            files = _extract_closure(z, dest, progress)
        return {"source": str(archive), "files": files}

    def install_folder(self, folder: Path, dest: Path, progress: Progress) -> dict:
        """Copy from an existing PostgreSQL bin folder."""
        folder = Path(folder)
        suffix = ".exe" if sys.platform == "win32" else ""
        found = [e for e in EXES if (folder / f"{e}{suffix}").is_file()]
        if "pg_dump" not in found:
            raise RuntimeError(f"pg_dump{suffix} not found in {folder}.")
        for e in found:
            progress(None, f"Copying {e}")
            shutil.copy2(folder / f"{e}{suffix}", dest / f"{e}{suffix}")
        if sys.platform == "win32":
            for dll in folder.glob("*.dll"):
                shutil.copy2(dll, dest / dll.name)
        return {"source": str(folder)}


SPEC = PgToolSpec()
