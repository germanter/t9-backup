# Changelog

Each release takes its notes from here. To release: raise `VERSION` in `central/config.py`,
add a section below named after the new version, push. An optional subtitle after ` - `
becomes part of the release title (`## 0.2.0 - Scheduled backups` -> "T9 Backup v0.2.0 - Scheduled backups").

## 0.1.7

- The ⋮ button on a sidebar row now shows its hover on every row, not only on the open one.

## 0.1.6

- Sidebar rows give their width to the item name: time, pin and status sit close together, and the ⋮ menu appears in their place on hover instead of keeping an empty space.
- Tighter right edge in the sidebar, and the page title sits closer to the sidebar line.

## 0.1.5

- Ctrl+C in the terminal now ends T9 at once and cleanly (a running backup is cancelled), instead of printing errors and staying open.
- Closing T9, however it ends, also ends the programs it started, such as a running pg_dump.

## 0.1.4

- Pin items from their ⋮ menu. A pinned item stays at the top of the sidebar, or at the top of its group when the sidebar is grouped by engine. Pin and Unpin live in the same menu.

## 0.1.3

- The line between the sidebar and the page now runs the full height of the window, through the title bar.

## 0.1.2

- Only one T9 runs at a time. Starting it again brings the open window to the front.

## 0.1.1

- The home page now says "1 backup" instead of "1 backups".
- New versions are built and published automatically for Windows and Linux, x64 and ARM64.

## 0.1.0 - First release

T9 Backup keeps local, encrypted copies of your databases and buckets. One file, no installer, no account, no cloud of its own.

- **PostgreSQL**: full logical backups with `pg_dump` from Supabase, Neon or any PostgreSQL server. Presets fill in the right host, port and SSL settings, and show a ready-made read-only role you can paste into your SQL editor.
- **S3-compatible storage**: every object in a bucket, or under a prefix, archived into one file. Works with Cloudflare R2, Sevalla, Supabase Storage, Amazon S3, Backblaze B2 and MinIO.
- **Encrypted by default**: one master password protects every private backup (AES-256-GCM, Argon2id). The password is never stored, and a backup file plus the password open on any machine, even if this PC is gone.
- **Private or public per item**: private backups are encrypted and always ask for the password to open; public ones are stored as plain files. Chosen once, when the item is created.
- **Credentials stay on this computer**: sealed with Windows DPAPI, or a per-user key on Linux. Moving the data folder to another PC or user does not expose them.
- **Drafts**: a half-filled form is saved as you type, one per engine, and waits in the sidebar.
- **Offline aware**: T9 notices when the internet is gone, shows it in the title bar and stops running jobs cleanly.
- **pg_dump on demand**: on Windows, the Tools page downloads only the PostgreSQL client tools (about 5 MB instead of the 330 MB installer) and keeps them updated. On Linux it uses the system's `postgresql-client`.
- Light and dark themes, dates in your system's format, one data folder that T9 never steps outside of.
