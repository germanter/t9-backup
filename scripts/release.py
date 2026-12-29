"""
Release helper used by .github/workflows/build.yml. Standard library only.

    python scripts/release.py version     -> 0.1.1
    python scripts/release.py check       -> fails if CHANGELOG.md has no entry for the version
    python scripts/release.py title       -> T9 Backup v0.1.1 - Drafts and offline mode
    python scripts/release.py notes       -> the release page body (markdown)

The version comes from central/config.py, the words from CHANGELOG.md. Nothing else is
written by hand per release.
"""
import os
import re
import runpy
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CHANGELOG = ROOT / "CHANGELOG.md"

# (file, who it is for). The order is the order of the download table.
TARGETS = [
    ("T9-windows-x64.exe", "Windows 10 / 11 (Intel or AMD)"),
    ("T9-windows-arm64.exe", "Windows 11 on ARM (Snapdragon)"),
    ("T9-linux-x64", "Linux x86-64"),
    ("T9-linux-arm64", "Linux ARM64 (incl. Raspberry Pi 4 / 5, 64-bit OS)"),
]
# Screenshots made by `scripts/snap.py <dir> release` in the Linux x64 job.
PREVIEW = "preview-dark.png"
PREVIEW_LIGHT = "preview-light.png"


def _config() -> dict:
    return runpy.run_path(str(ROOT / "central" / "config.py"))


def version() -> str:
    return _config()["version_str"]()


def entry(ver: str) -> tuple[str, str]:
    """(subtitle, body) of the `## <ver>` section of CHANGELOG.md."""
    text = CHANGELOG.read_text(encoding="utf-8") if CHANGELOG.exists() else ""
    m = re.search(rf"^## {re.escape(ver)}(?:[ \t]+-[ \t]+(?P<sub>.+?))?[ \t]*$(?P<body>.*?)(?=^## |\Z)",
                  text, re.M | re.S)
    if not m or not m.group("body").strip():
        raise SystemExit(f"CHANGELOG.md has no entry for {ver}. Add a '## {ver}' section, then push again.")
    return (m.group("sub") or "").strip(), m.group("body").strip()


def title(ver: str) -> str:
    sub, _ = entry(ver)
    name = _config()["APP"]["full_name"]
    return f"{name} v{ver}" + (f" - {sub}" if sub else "")


def notes(ver: str, repo: str) -> str:
    _, body = entry(ver)
    dl = f"https://github.com/{repo}/releases/download/v{ver}"
    rows = "\n".join(f"| {who} | [`{f}`]({dl}/{f}) |" for f, who in TARGETS)
    return f"""<p align="center"><img src="{dl}/{PREVIEW}" alt="T9 Backup" width="880"></p>

{body}

## Download

| System | File |
|---|---|
{rows}

One file, nothing to install. Your data lives in `%LOCALAPPDATA%\\T9` (Windows) or `~/.local/share/T9` (Linux), so updating is just replacing the file.

<details>
<summary>First start, requirements and checksums</summary>

- **Windows:** the exe is not code-signed yet, so SmartScreen may say "Windows protected your PC". Click **More info**, then **Run anyway**.
- **Linux:** `chmod +x T9-linux-*` and run it. Works on Ubuntu 22.04+, Debian 12+, Raspberry Pi OS (64-bit), RHEL / Alma / Rocky 9+, Fedora 35+. Needs the usual desktop graphics libraries: `libgl1 libegl1 libfontconfig1` (Debian / Ubuntu) or `mesa-libGL mesa-libEGL fontconfig` (Fedora / RHEL).
- **PostgreSQL backups** need `pg_dump`: on Windows install it from the Tools page inside T9; on Linux install `postgresql-client` from your package manager and T9 finds it.
- **Verify a download:** compare it with `SHA256SUMS.txt` (`sha256sum -c SHA256SUMS.txt`, or `Get-FileHash` on Windows).

</details>
"""


def main() -> None:
    cmd = sys.argv[1] if len(sys.argv) > 1 else "version"
    ver = version()
    if cmd == "version":
        print(ver)
    elif cmd == "check":
        entry(ver)
        print(f"CHANGELOG.md has an entry for {ver}")
    elif cmd == "title":
        print(title(ver))
    elif cmd == "notes":
        sys.stdout.write(notes(ver, os.environ.get("GITHUB_REPOSITORY", "OWNER/REPO")))
    else:
        raise SystemExit(f"unknown command: {cmd}")


if __name__ == "__main__":
    main()
