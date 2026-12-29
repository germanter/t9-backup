"""
T9 - central configuration.

The single source of truth for app-level decisions. Nothing else in the
codebase hardcodes names, versions, paths, feature switches or theme rules:
everything reads from here.
"""

# ── Identity ─────────────────────────────────────────────────────────────────
APP = {
    "id": "t9",
    "name": "T9",
    "full_name": "T9 Backup",
}

VERSION = {"major": 0, "minor": 1, "patch": 1}

# ── Data root ────────────────────────────────────────────────────────────────
# T9 owns exactly one folder. It is found by its signature file (an empty file
# whose NAME is the mark). Occupied folders without the signature are never
# touched: T9 moves on to T9_1, T9_2 … T9_<max_slots>.
ROOT = {
    "base_env": {"win32": "LOCALAPPDATA", "linux": "XDG_DATA_HOME"},   # per OS (sys.platform)
    "fallback_base": "~/.local/share",                                # XDG default when unset
    "dir_name": "T9",
    "signature": "LziOWEDN8283BDmxk0T9",
    "max_slots": 999,
}

# Sub-folders inside the root (relative). Changing a name here moves it everywhere.
LAYOUT = {
    "tools": "sys/tools",
    "tmp": "sys/tmp",
    "secrets": "secr",
    "data": "data",
    "items": "data/items",
    "drafts": "data/drafts",
    "logs": "logs",
}

# ── Document schema versions ─────────────────────────────────────────────────
# Every JSON T9 writes carries "schema_version". core/migrations.py upgrades
# older documents step by step up to these numbers.
SCHEMA = {
    "settings": 1,
    "item": 2,          # v2: "encrypted" (private/public, fixed at creation)
    "creds": 1,
    "vault": 1,
    "manifest": 1,
    "tool": 1,
    "draft": 1,
}

# ── Features (backup engines) ────────────────────────────────────────────────
# Flip "enabled" to remove an engine from the app. Its items stay on disk,
# appear greyed out, and their backups can still be listed and decrypted.
FEATURES = {
    "postgres": {"enabled": True, "module": "features.postgres.feature"},
    "s3":       {"enabled": True, "module": "features.s3.feature"},
}

# ── Appearance ───────────────────────────────────────────────────────────────
THEME = {
    "default": "dark",            # "dark" | "light" | "system"
    "user_can_switch": True,      # False → locked to "default", toggle disappears
}

UI = {
    "window_size": (1320, 820),
    "window_min": (1040, 640),
    "sidebar_width": 300,
    "dev_gallery": False,         # hidden component gallery page
}

# ── Crypto ───────────────────────────────────────────────────────────────────
CRYPTO = {
    # Argon2id cost for the master password. Raising these only affects new
    # vaults / password changes; old files carry their own parameters.
    "kdf": {"time_cost": 3, "memory_kib": 128 * 1024, "parallelism": 4},
    "chunk_size": 1024 * 1024,
}

# ── External tool sources ────────────────────────────────────────────────────
# Kept here (not in code) so a moved download URL is a one-line fix.
TOOL_SOURCES = {
    "pg": {
        "versions_feed": "https://www.postgresql.org/versions.json",
        "windows_zip": "https://get.enterprisedb.com/postgresql/postgresql-{version}-1-windows-x64-binaries.zip",
        "min_major": 13,
    },
}

# ── Internet awareness ───────────────────────────────────────────────────────
# Online = any probe answers HTTP 204 (captive portals answer 200, so they count as offline).
NETWORK = {
    "probe_urls": [
        "https://clients3.google.com/generate_204",
        "https://www.gstatic.com/generate_204",
        "https://cp.cloudflare.com/generate_204",
    ],
    "timeout_s": 2.0,
    "interval_s": 3,
}

# ── Retention presets offered in the "Clear" menu ───────────────────────────
RETENTION = {
    "keep_last": [3, 5, 10, 30],
    "older_than_days": [7, 30, 90, 365],
}


def version_str() -> str:
    """Display form of VERSION. VERSION itself stays the source."""
    return "{major}.{minor}.{patch}".format(**VERSION)
