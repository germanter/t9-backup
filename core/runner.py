"""
Runs a backup, a decrypt or an export for one item. Engine-agnostic: the
feature only writes plaintext into ctx.payload(); sealing, hashing, manifest,
atomic finish and cleanup all happen here.
"""
from __future__ import annotations

import io
import secrets
import shutil
import time
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

from central.config import version_str
from core import backups, crypto, fs, migrations
from core.backups import Backup
from core.feature import Cancelled, ExportContext, Feature
from core.items import Item, ItemStore
from core.tools import ToolManager
from core.vault import Vault

Progress = Callable[[float | None, str], None]


@dataclass
class BackupContext:
    item: Item
    config: dict
    secrets: dict
    tools: ToolManager
    progress: Progress
    is_cancelled: Callable[[], bool]
    log: Callable[[str], None]
    _dir: Path = None
    _kek: bytes = None
    _kdf: dict = None
    _payloads: list = field(default_factory=list)

    def check_cancel(self) -> None:
        if self.is_cancelled():
            raise Cancelled("Backup cancelled.")

    @contextmanager
    def payload(self, name: str, meta: dict | None = None):
        """
        Context manager yielding a writable stream. Private items are sealed
        into <name>.t9enc; public items are written as-is to <name>.
        """
        encrypted = self._kek is not None
        file_name = name + crypto.EXT if encrypted else name
        path = self._dir / file_name
        with open(path, "wb") as raw:
            hw = crypto.HashingWriter(raw)
            w = (crypto.EncryptWriter(hw, self._kek, self._kdf, {"name": name, **(meta or {})})
                 if encrypted else _CountingWriter(hw))
            try:
                yield w
            finally:
                if not w.closed:
                    w.close()
            raw.flush()
        self._payloads.append({
            "name": name,
            "file": file_name,
            "encrypted": encrypted,
            "plaintext_bytes": w.plain_bytes,
            "encrypted_bytes": path.stat().st_size,
            "sha256": hw.hexdigest(),
        })


class _CountingWriter(io.RawIOBase):
    """Plain pass-through for public items (counts bytes like EncryptWriter)."""

    def __init__(self, dst):
        super().__init__()
        self._dst = dst
        self.plain_bytes = 0

    def writable(self) -> bool:
        return True

    def write(self, b) -> int:
        self._dst.write(b)
        self.plain_bytes += len(b)
        return len(b)


def run_backup(store: ItemStore, feature: Feature, item: Item, vault: Vault,
               tools: ToolManager, progress: Progress,
               is_cancelled: Callable[[], bool] = lambda: False) -> Backup:
    started = datetime.now(timezone.utc)
    t0 = time.monotonic()
    bid = f"{started.strftime('%Y%m%d-%H%M%S')}_{secrets.token_hex(3)}"
    part = store.backups_dir(item.id) / (bid + backups.PART)
    final = store.backups_dir(item.id) / bid
    fs.ensure_dir(part)
    lines: list[str] = []

    ctx = BackupContext(
        item=item, config=dict(item.config), secrets=store.secrets(item.id), tools=tools,
        progress=progress, is_cancelled=is_cancelled, log=lines.append,
        _dir=part,
        _kek=vault.kek if item.encrypted else None,
        _kdf=vault.kdf if item.encrypted else None,
    )
    store.log(item.id, "backup_started", backup=bid)
    try:
        details = feature.backup(ctx) or {}
        ctx.check_cancel()
        if not ctx._payloads:
            raise RuntimeError("Engine produced no payload.")
        manifest = migrations.stamp("manifest", {
            "id": bid,
            "item_id": item.id,
            "item_name": item.name,
            "feature": feature.id,
            "preset": item.preset,
            "created_utc": started.isoformat(timespec="seconds"),
            "duration_s": round(time.monotonic() - t0, 2),
            "app_version": version_str(),
            "encrypted": item.encrypted,
            "encryption": ({"alg": "AES-256-GCM", "kdf": "argon2id", "format": crypto.FORMAT}
                           if item.encrypted else None),
            "payload": ctx._payloads,
            "details": details,
            "log": lines[-50:],
        })
        fs.write_json(part / "manifest.json", manifest)
        fs.rename(part, final)
        b = Backup(bid, item.id, final, manifest)
        store.log(item.id, "backup_ok", backup=bid, bytes=b.size, seconds=manifest["duration_s"])
        return b
    except BaseException as e:
        if part.exists():
            fs.delete(part)
        kind = "backup_cancelled" if isinstance(e, Cancelled) else "backup_failed"
        store.log(item.id, kind, backup=bid, error=str(e)[:2000])
        raise


def decrypt_backup(backup: Backup, out_dir: Path, resolve: crypto.KekResolver,
                   progress: Progress) -> dict[str, Path]:
    """Decrypt every payload of a backup into out_dir. Returns name -> path."""
    out_dir.mkdir(parents=True, exist_ok=True)
    result = {}
    total = max(1, backup.plain_size)
    done_before = 0
    for p in backup.manifest["payload"]:
        src = backup.path / p["file"]
        dst = out_dir / p["name"]
        tmp = dst.with_name(dst.name + ".part")
        try:
            if p.get("encrypted", True):
                with open(tmp, "wb") as f:
                    n = crypto.decrypt_file(
                        src, f, resolve,
                        lambda k, b=done_before, name=p["name"]: progress((b + k) / total, f"Decrypting {name}"),
                    )
            else:                                       # public item: plain copy
                progress(None, f"Copying {p['name']}")
                shutil.copyfile(src, tmp)
                n = tmp.stat().st_size
            tmp.replace(dst)
        except BaseException:
            tmp.unlink(missing_ok=True)
            raise
        done_before += n
        result[p["name"]] = dst
    return result


def unique_dir(parent: Path, stem: str) -> Path:
    p = parent / stem
    i = 1
    while p.exists():
        p = parent / f"{stem}_{i:02d}"
        i += 1
    return p


def run_export(feature: Feature | None, export_id: str, backup: Backup, dest_parent: Path,
               resolve: crypto.KekResolver, tools: ToolManager, progress: Progress) -> Path:
    """
    "raw" works for every backup, even when its feature is disabled.
    Other exports belong to the feature and run on the decrypted payloads.
    """
    out = unique_dir(dest_parent, f"T9-{backup.manifest.get('item_name', 'backup')}-{backup.id}".replace(" ", "_"))
    plain_dir = out if export_id == "raw" else out / "_decrypted"
    files = decrypt_backup(backup, plain_dir, resolve, progress)
    if export_id == "raw":
        return out
    if feature is None:
        raise RuntimeError("This export needs its engine, which is disabled in this build.")
    exp = next(e for e in feature.exports if e.id == export_id)
    result = exp.run(ExportContext(files, out, backup.manifest, tools, progress))
    return result
