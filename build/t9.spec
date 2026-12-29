# PyInstaller recipe for the single-file T9 executable, used by .github/workflows/build.yml.
#   pyinstaller build/t9.spec --distpath dist --workpath build/work
# Builds for the machine it runs on (PyInstaller cannot cross-compile):
#   dist/T9-windows-x64.exe · dist/T9-windows-arm64.exe · dist/T9-linux-x64 · dist/T9-linux-arm64
# Engines are loaded by name from central/config.py, so they are listed as
# hidden imports here (read from the same config - no second list to maintain).
import platform
import sys
from pathlib import Path

ROOT = Path(SPECPATH).parent
sys.path.insert(0, str(ROOT))
from central.config import APP, FEATURES, version_str  # noqa: E402

OS = {"win32": "windows", "linux": "linux"}[sys.platform]
ARCH = {"amd64": "x64", "x86_64": "x64", "arm64": "arm64", "aarch64": "arm64"}[platform.machine().lower()]
TARGET = f"{APP['name']}-{OS}-{ARCH}"

engines = [cfg["module"] for cfg in FEATURES.values()]
datas = [
    (str(ROOT / "assets" / "fonts"), "assets/fonts"),
    (str(ROOT / "assets" / "logo"), "assets/logo"),
]
for presets in ROOT.glob("features/*/presets.json"):
    datas.append((str(presets), str(presets.parent.relative_to(ROOT))))

# The MSVC runtime the PostgreSQL tools need, shipped inside the exe ("runtime/").
# EDB publishes those tools for x64 only (Windows on ARM runs them emulated), so the runtime is
# always the x64 one - also in the ARM64 build. It comes from Microsoft's redistributable DLLs as
# packaged in the msvc-runtime wheel, which the workflow downloads into build/msvc/.
# features/postgres/tool.py copies it from here into each installed tool folder.
binaries = []
if OS == "windows":
    import zipfile
    wheels = sorted((ROOT / "build" / "msvc").glob("msvc_runtime-*-win_amd64.whl"))
    if not wheels:
        raise SystemExit("build/msvc/msvc_runtime-*-win_amd64.whl missing - the workflow downloads it first.")
    rt = ROOT / "build" / "runtime-x64"
    rt.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(wheels[-1]) as z:
        for name in ("vcruntime140.dll", "vcruntime140_1.dll"):
            member = next(m for m in z.namelist() if m.lower().endswith("/" + name))
            (rt / name).write_bytes(z.read(member))
            binaries.append((str(rt / name), "runtime"))

a = Analysis(
    [str(ROOT / "main.py")],
    pathex=[str(ROOT)],
    binaries=binaries,
    datas=datas,
    hiddenimports=engines + ["pg8000", "scramp", "asn1crypto", "certifi", "pefile", "argon2", "botocore", "boto3"],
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
    name=TARGET,
    icon=str(ROOT / "assets" / "logo" / "t9.ico") if OS == "windows" else None,
    console=False,
    upx=False,
    version=None,
)
print(f"T9 {version_str()} -> {TARGET}")
