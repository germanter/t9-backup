<p align="center">
  <img src="assets/logo/t9-logo-original.png" alt="T9" width="96">
</p>

<h1 align="center">T9 Backup</h1>

<p align="center">Local, encrypted backups of your PostgreSQL databases and S3 buckets.<br>One file. No installer, no account, no cloud of its own.</p>

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://github.com/germanter/t9-backup/releases/latest/download/preview-dark.png">
    <img src="https://github.com/germanter/t9-backup/releases/latest/download/preview-light.png" alt="T9 Backup" width="880">
  </picture>
</p>

## What it backs up

- **PostgreSQL**: Supabase, Neon or any PostgreSQL server, through `pg_dump`.
- **S3-compatible storage**: Cloudflare R2, Sevalla, Supabase Storage, Amazon S3, Backblaze B2, MinIO and the rest.

Private backups are encrypted with one master password (AES-256-GCM, Argon2id). A backup file plus the password is enough to open it on any machine.

## Download

The latest release has one file per system: Windows x64, Windows on ARM, Linux x64 and Linux ARM64. Nothing to install; updating means replacing the file. Your data stays in `%LOCALAPPDATA%\T9` (Windows) or `~/.local/share/T9` (Linux).

Run from source instead: `pip install -r requirements.txt`, then `python main.py`.

## Releasing

Everything is done by one file, `.github/workflows/build.yml`. There are no other build scripts.

1. Raise `VERSION` in `central/config.py`.
2. Add a `## <version>` section to `CHANGELOG.md` (an optional ` - Subtitle` goes into the release title).
3. Push to the default branch.

If tag `v<version>` does not exist yet, the workflow builds and tests the four files, each on its own real machine, and publishes a GitHub Release:

- **Title**: `T9 Backup v<version>`, plus the subtitle if there is one.
- **Body**: a screenshot rendered from that exact commit, the CHANGELOG section, a download table, first-start notes and requirements.
- **Files**: `T9-windows-x64.exe` · `T9-windows-arm64.exe` · `T9-linux-x64` · `T9-linux-arm64` · `SHA256SUMS.txt` · `preview-dark.png` · `preview-light.png`

A missing CHANGELOG section stops the release before anything is built, and `tests/test_release.py` catches it locally first. Pushing a version that is already released does nothing.

**Actions → build → Run workflow** releases the current version if it has no release yet (for example to retry one that failed). For an already released version it only builds; the four files appear under the run's *Artifacts*.

ARM64 runners (`windows-11-arm`, `ubuntu-24.04-arm`) are free for public repositories; private repositories pay for them from the plan's minutes.

### Supported systems

- **Windows**: 10 and 11, x64 and ARM64.
- **Linux**: built inside AlmaLinux 9 (glibc 2.34), so the binaries run on Ubuntu 22.04+, Debian 12+ (incl. Raspberry Pi OS), RHEL 9+ and Fedora 35+. They need the graphics libraries every desktop already has: `libgl1 libegl1 libfontconfig1` (Debian / Ubuntu) or `mesa-libGL mesa-libEGL fontconfig` (Fedora / RHEL).
  - x64 gets the newest Qt. ARM64 gets Qt 6.8 LTS, because newer ARM64 Qt packages need glibc 2.39.

### Windows on ARM

EDB publishes the PostgreSQL tools for Windows as x64 only, and Windows on ARM runs them under emulation. So every Windows build, whatever its own architecture, carries the **x64** MSVC runtime for those tools. The workflow takes it from Microsoft's redistributable DLLs (the `msvc-runtime` package). On install, the DLL's CPU type is compared with pg_dump's and a mismatch is refused.

### Linux notes

- The data folder is `$XDG_DATA_HOME/T9`, or `~/.local/share/T9` when that is unset. The signature rule is the same as on Windows.
- **Credentials**: AES-256-GCM with a key derived from a key file in `secr/` that only its owner can read (0600), the machine id and the user id. Moved to another PC or user, they do not open.
- **pg_dump**: the Tools page finds the system's PostgreSQL client and **links** it instead of copying it (`/usr/lib/postgresql/*/bin`, `/usr/pgsql-*/bin`, `PATH`). `apt` / `dnf` updates keep it current, and removing the link leaves the system untouched. Example: `sudo apt install postgresql-client-17`. Newer versions come from the PGDG repository: https://wiki.postgresql.org/wiki/Apt

## Project layout

| Folder | Contents |
|---|---|
| `central/config.py` | **The one center.** Version `{major, minor, patch}`, feature switches, theme lock, root signature, folder names, schema versions, tool source URLs |
| `core/` | Engine-independent logic: signed root, path guard, encryption, vault, credentials (Windows DPAPI / Linux key file), items, drafts, backup records, tool manager, network and TLS, runner, migrations. Never imports Qt |
| `features/<engine>/` | One folder per engine: `feature.py`, `presets.json`, and `tool.py` / `exports.py` when needed. Never imports Qt; declares its form instead of building it |
| `ui/theme/` | `tokens.py` (the only source of colors, sizes and radii), QSS **generated** from the tokens, the theme manager |
| `ui/components/` | One file per component: `dropdown.py`, `button.py`, `input.py`, `dialog.py`, `list_row.py`… Every icon next to text uses `icon_label.py`, so the gap comes from one token (`SPACE["gap"]`) |
| `ui/pages/` | One file per page: `settings.py`, `item.py`, `tools.py`, `add_item.py`, `home.py`, `vault.py` |
| `ui/shell/` | Window and routing with history (back / forward, Alt+← / →, mouse side buttons), title bar, sidebar, job tracking, connectivity |
| `assets/` | `lucide_icons.py` (Lucide 1.96, 2537 icons), fonts, logo |
| `scripts/` | `release.py` (release title and notes), `snap.py` (screenshots), `gen_lucide.py` |
| `tests/` | Core, end-to-end engine tests, UI tests, the release pipeline and the house rules (`test_style.py`) |

## House rules (enforced by `tests/test_style.py`)

- No `setStyleSheet` or raw color codes in `ui/pages` or `ui/shell`. Looks come only from components.
- `core/` and `features/` never import Qt.
- The version number is written nowhere outside `central/`.
- No em dashes.

## Adding an engine

1. `features/mysql/feature.py`: extend `Feature`, define `fields`, `presets`, `test_connection` and `backup`, export it as `FEATURE = …`.
2. `central/config.py` → `FEATURES["mysql"] = {"enabled": True, "module": "features.mysql.feature"}`.
3. The UI needs no changes: the form, the home card, the sidebar group and the export menu appear on their own.

To turn an engine off, `"enabled": False` is enough. Its items are not deleted: they show greyed out, and their backups can still be decrypted raw.

## Data root (`%LOCALAPPDATA%`)

```
T9_n/
├── LziOWEDN8283BDmxk0T9     empty signature file: "this folder is T9's"
├── sys/tools/pg/<ver>/       the pg_dump & co. you installed
├── sys/tmp/
├── secr/vault.json           Argon2id salt + parameters + verifier (no password)
├── secr/creds.json           sealed with DPAPI, a random salt per field
├── data/settings.json
├── data/items/<uuid>/item.json · logs.jsonl · backups/<date>_<id>/{manifest.json, *.t9enc}
└── logs/app.log
```

`T9`, `T9_1` … `T9_999` are scanned and the first one with the signature is used. A folder without the signature that already has content is never touched.
Every delete goes through `core/fs.py`: a target outside the signed root is refused.

## Encryption

- Every backup file is encrypted with its own random AES-256-GCM key (DEK). The DEK is wrapped with the master key (KEK = Argon2id).
- The file header carries the salt and the KDF parameters, so the password plus the file is enough on any machine: the backup opens even if this PC dies.
- Changing the password only rewraps the headers (safely, with a journal). Gigabytes of data are not re-encrypted.
- Decrypting asks for the master password every time, even while the app is open.

## Private and public items

- Chosen when the item is created and fixed after that (`core/items.py` refuses a change).
- **Private** (default): the backup is encrypted with the master password (`*.t9enc`) and opening it asks for the password.
- **Public**: the backup is stored unencrypted and opens without a password.

## Drafts

A new item form becomes a draft the moment it opens and is saved as you type (`data/drafts/<engine>.json`, secret fields sealed in `secr/creds.json`). There is at most one draft per engine, shown in the sidebar.
"New" starts a fresh draft that replaces the old one; clicking a draft row brings it back. Creating the item deletes the draft.

## Ask password on login

On by default. When turned off, the master key is kept in `secr/session.json`, sealed to this user and this PC, and T9 opens without asking. Turning it back on deletes that file.
Opening (decrypting) a private backup always asks for the password.

## pg_dump

Not inside the exe. The Tools page installs, updates, verifies and removes it. A remote install reads **only** pg_dump, pg_restore, psql and pg_dumpall, plus the DLLs their PE import tables need, out of EDB's official Windows zip with HTTP range requests (about 5 MB instead of 330 MB).
The current minor version comes from postgresql.org's `versions.json`. When a new one is out, an "Update to x.y" button appears.

## Tests

```
pytest -q            # the end-to-end PostgreSQL test also runs when a local PostgreSQL is up
```
