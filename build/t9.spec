# PyInstaller recipe for the single-file T9 executable.
#   pyinstaller build/t9.spec --distpath dist --workpath build/work
# Engines are loaded by name from central/config.py, so they are listed as
# hidden imports here (read from the same config - no second list to maintain).
import sys
from pathlib import Path

ROOT = Path(SPECPATH).parent
sys.path.insert(0, str(ROOT))
from central.config import APP, FEATURES, version_str  # noqa: E402

engines = [cfg["module"] for cfg in FEATURES.values()]
datas = [
    (str(ROOT / "assets" / "fonts"), "assets/fonts"),
    (str(ROOT / "assets" / "logo"), "assets/logo"),
]
for presets in ROOT.glob("features/*/presets.json"):
    datas.append((str(presets), str(presets.parent.relative_to(ROOT))))

# The MSVC runtime pg_dump & co. need, taken from the building Python and shipped inside T9.exe.
# features/postgres/tool.py copies it from here into each installed tool folder.
binaries = []
if sys.platform == "win32":
    for name in ("vcruntime140.dll", "vcruntime140_1.dll"):
        src = Path(sys.base_prefix) / name
        if not src.is_file():
            raise SystemExit(f"{name} not found next to {sys.base_prefix}\\python.exe - cannot build T9.")
        binaries.append((str(src), "runtime"))

a = Analysis(
    [str(ROOT / "main.py")],
    pathex=[str(ROOT)],
    binaries=binaries,
    datas=datas,
    hiddenimports=engines + ["psycopg_binary", "pefile", "argon2", "botocore", "boto3"],
    excludes=["tkinter", "PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets", "PySide6.Qt3DCore",
              "PySide6.QtQuick", "PySide6.QtQml", "PySide6.QtMultimedia", "PySide6.QtCharts",
              "PySide6.QtDataVisualization", "PySide6.QtPdf", "moto", "pytest"],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name=f"{APP['name']}",
    icon=str(ROOT / "assets" / "logo" / "t9.ico"),
    console=False,
    upx=False,
    version=None,
)
print(f"T9 {version_str()} spec ready")
