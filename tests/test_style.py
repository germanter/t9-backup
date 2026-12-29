"""
House rules, enforced:
  • pages and shell never style widgets (no setStyleSheet, no raw colours)
  • features never import Qt
  • nothing outside central/ hardcodes the app version
"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HEX = re.compile(r"""["']#[0-9a-fA-F]{3,8}["']""")


def _py(*dirs):
    for d in dirs:
        yield from (ROOT / d).rglob("*.py")


def test_pages_and_shell_do_not_style():
    bad = []
    for f in _py("ui/pages", "ui/shell"):
        src = f.read_text(encoding="utf-8")
        if "setStyleSheet" in src:
            bad.append(f"{f.relative_to(ROOT)}: setStyleSheet")
        for m in HEX.finditer(src):
            bad.append(f"{f.relative_to(ROOT)}: raw colour {m.group()}")
    assert not bad, "\n".join(bad)


def test_features_are_qt_free():
    bad = [str(f.relative_to(ROOT)) for f in _py("features", "core")
           if re.search(r"^\s*(from|import)\s+PySide6", f.read_text(encoding="utf-8"), re.M)]
    assert not bad, bad


# Our own source only - never .venv, dist/ or build output (third-party code is not ours to restyle).
SOURCE_DIRS = ("central", "core", "features", "ui", "shared", "scripts", "tests", "build")
SOURCE_EXT = {".py", ".json", ".md", ".bat", ".spec", ".txt"}
SKIP_PARTS = {"work", "__pycache__"}


def _own_files():
    yield from (f for f in ROOT.iterdir() if f.is_file() and f.suffix in SOURCE_EXT)
    for d in SOURCE_DIRS:
        for f in (ROOT / d).rglob("*"):
            if f.is_file() and f.suffix in SOURCE_EXT and not SKIP_PARTS & set(f.parts):
                yield f
    yield ROOT / "assets" / "lucide_icons.py"


def test_no_em_dash_anywhere():
    """House style: a plain "-" is used, never an em dash."""
    bad = [str(f.relative_to(ROOT)) for f in _own_files()
           if "\u2014" in f.read_text(encoding="utf-8", errors="ignore")]
    assert not bad, bad


def test_version_only_in_central():
    bad = [str(f.relative_to(ROOT)) for f in _py("core", "features", "ui", "shared")
           if re.search(r"""["']0\.1\.0["']""", f.read_text(encoding="utf-8"))]
    assert not bad, bad


def test_build_script_is_windows_safe():
    raw = (ROOT / "build.bat").read_bytes()
    assert b"\r\n" in raw and raw.count(b"\n") == raw.count(b"\r\n"), "build.bat must use CRLF line endings"
    text = raw.decode()
    assert "taskkill /IM T9.exe" in text and "del /f /q dist\\T9.exe" in text, "build.bat must replace the old exe"
