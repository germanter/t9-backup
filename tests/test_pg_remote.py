"""
Remote PostgreSQL client install, for EVERY supported major version
(downloads ≈5 MB per version from the official EDB archives).

Checks that the extracted folder is complete: every DLL imported by every
extracted .exe/.dll is either present next to it or a Windows system DLL.
Skipped without network access.
"""
import socket
from pathlib import Path

import pytest

from features.postgres import tool as pgtool


def _online() -> bool:
    try:
        socket.create_connection(("get.enterprisedb.com", 443), timeout=3).close()
        return True
    except OSError:
        return False


pytestmark = pytest.mark.skipif(not _online(), reason="no network")
noop = lambda *a: None  # noqa: E731


def _versions():
    if not _online():
        return []
    return [v.version for v in pgtool.SPEC.remote_versions() if v.supported]


@pytest.mark.parametrize("version", _versions())
def test_every_supported_version_installs_complete(tmp_path, version):
    fake_runtime = tmp_path / "t9-runtime"            # stands in for runtime/ inside T9.exe
    fake_runtime.mkdir()
    for name in pgtool.MSVC_RUNTIME:
        (fake_runtime / name).write_bytes(b"MZ")      # never parsed: system-provided in reality
    dest = tmp_path / "pg"
    dest.mkdir()
    info = pgtool.SPEC.fetch_remote(version, dest, noop, runtime=lambda name: fake_runtime / name)
    for exe in pgtool.EXES:
        assert (dest / f"{exe}.exe").is_file(), f"{exe}.exe missing for {version}"
    # runtime placeholders are not PE files; check closure on the real binaries only
    for name in pgtool.MSVC_RUNTIME:
        (dest / name).unlink(missing_ok=True)
    present_before = {p.name.lower() for p in dest.iterdir()}
    for f in list(dest.iterdir()):
        for dep in pgtool._imports(f.read_bytes()):
            d = dep.lower()
            assert (d in present_before or pgtool._is_system_dll(d) or d in pgtool.MSVC_RUNTIME), \
                f"{version}: {f.name} needs {dep}, which is missing"
    assert info["downloaded_bytes"] < 40_000_000, "should fetch only the needed members, not the whole zip"


def test_runtime_always_comes_from_the_exe(tmp_path):
    """Even when the archive carries a vcruntime140.dll (18.x does), T9's copy is used."""
    marker = b"MZ-from-T9-exe"
    fake = tmp_path / "rt"
    fake.mkdir()
    for name in pgtool.MSVC_RUNTIME:
        (fake / name).write_bytes(marker)
    version = next(v for v in _versions() if v.startswith("18."))
    dest = tmp_path / "pg"
    dest.mkdir()
    pgtool.SPEC.fetch_remote(version, dest, noop, runtime=lambda name: fake / name)
    assert (dest / "vcruntime140.dll").read_bytes() == marker


def test_missing_runtime_in_build_is_reported(tmp_path):
    dest = tmp_path / "pg"
    dest.mkdir()
    with pytest.raises(RuntimeError, match="missing from this T9 build"):
        pgtool.SPEC.fetch_remote(_versions()[0], dest, noop, runtime=lambda name: tmp_path / "nope" / name)
