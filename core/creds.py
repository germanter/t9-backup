"""
Device-bound credential store (secr/creds.json).

Windows: DPAPI (CryptProtectData, current-user scope). The blob can only be
opened by this Windows account on this machine. Every field gets its own
random 16-byte entropy - a real per-secret salt, stored beside the blob.

Linux: AES-256-GCM with a key derived (HKDF) from a random key file in secr/
(mode 0600, readable by this user only) + this machine's id + the user id.
Copying the T9 folder to another PC, or opening it as another user, does not
decrypt it. Weaker than DPAPI against a process already running as this user;
`BACKEND` reports which one is active so the UI can say so.
"""
from __future__ import annotations

import base64
import os
import sys
from pathlib import Path

from core import fs, migrations

BACKEND = "dpapi" if sys.platform == "win32" else "linux-keyfile"


# ── platform primitive ───────────────────────────────────────────────────────
if BACKEND == "dpapi":
    import ctypes
    from ctypes import wintypes

    class _Blob(ctypes.Structure):
        _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]

    _crypt32 = ctypes.WinDLL("crypt32", use_last_error=True)
    _kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    _UI_FORBIDDEN = 0x1
    _PBLOB = ctypes.POINTER(_Blob)
    _crypt32.CryptProtectData.argtypes = [_PBLOB, wintypes.LPCWSTR, _PBLOB, ctypes.c_void_p,
                                          ctypes.c_void_p, wintypes.DWORD, _PBLOB]
    _crypt32.CryptProtectData.restype = wintypes.BOOL
    _crypt32.CryptUnprotectData.argtypes = [_PBLOB, ctypes.c_void_p, _PBLOB, ctypes.c_void_p,
                                            ctypes.c_void_p, wintypes.DWORD, _PBLOB]
    _crypt32.CryptUnprotectData.restype = wintypes.BOOL
    _kernel32.LocalFree.argtypes = [ctypes.c_void_p]
    _kernel32.LocalFree.restype = ctypes.c_void_p

    class _In:
        """Input blob that owns its buffer for as long as the blob is alive."""

        def __init__(self, b: bytes):
            self.buf = ctypes.create_string_buffer(b, len(b))
            self.blob = _Blob(len(b), ctypes.cast(self.buf, ctypes.POINTER(ctypes.c_char)))

    def _take(out: _Blob) -> bytes:
        try:
            return ctypes.string_at(out.pbData, out.cbData)
        finally:
            _kernel32.LocalFree(out.pbData)

    def _protect(data: bytes, entropy: bytes, _secrets_dir: Path) -> bytes:
        src, ent, out = _In(data), _In(entropy), _Blob()        # src/ent stay referenced through the call
        if not _crypt32.CryptProtectData(ctypes.byref(src.blob), "T9", ctypes.byref(ent.blob),
                                         None, None, _UI_FORBIDDEN, ctypes.byref(out)):
            raise OSError(ctypes.get_last_error(), "CryptProtectData failed")
        return _take(out)

    def _unprotect(blob: bytes, entropy: bytes, _secrets_dir: Path) -> bytes:
        src, ent, out = _In(blob), _In(entropy), _Blob()
        if not _crypt32.CryptUnprotectData(ctypes.byref(src.blob), None, ctypes.byref(ent.blob),
                                           None, None, _UI_FORBIDDEN, ctypes.byref(out)):
            raise OSError(ctypes.get_last_error(), "CryptUnprotectData failed (different user or machine?)")
        return _take(out)

else:
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    from cryptography.hazmat.primitives.kdf.hkdf import HKDF

    KEY_FILE = ".localkey"
    _key_cache: dict[str, bytes] = {}

    def _machine_id() -> bytes:
        for p in ("/etc/machine-id", "/var/lib/dbus/machine-id"):
            try:
                v = Path(p).read_text().strip()
                if v:
                    return v.encode()
            except OSError:
                pass
        import socket
        return socket.gethostname().encode()

    def _local_key(secrets_dir: Path) -> bytes:
        cache_key = str(secrets_dir)
        if cache_key in _key_cache:
            return _key_cache[cache_key]
        p = secrets_dir / KEY_FILE
        if not p.exists():
            fs.write_bytes(p, os.urandom(32))
        os.chmod(p, 0o600)
        os.chmod(secrets_dir, 0o700)
        key = HKDF(algorithm=hashes.SHA256(), length=32, salt=_machine_id(),
                   info=f"T9 credentials|uid={os.getuid()}".encode()).derive(p.read_bytes())
        _key_cache[cache_key] = key
        return key

    def _protect(data: bytes, entropy: bytes, secrets_dir: Path) -> bytes:
        n = os.urandom(12)
        return n + AESGCM(_local_key(secrets_dir)).encrypt(n, data, entropy)

    def _unprotect(blob: bytes, entropy: bytes, secrets_dir: Path) -> bytes:
        return AESGCM(_local_key(secrets_dir)).decrypt(blob[:12], blob[12:], entropy)


def seal(data: bytes, secrets_dir: Path) -> dict:
    """Device-bound sealing of raw bytes (used for the remembered master key)."""
    entropy = os.urandom(16)
    return {"v": _b64(_protect(data, entropy, secrets_dir)), "e": _b64(entropy)}


def unseal(rec: dict, secrets_dir: Path) -> bytes:
    return _unprotect(_unb64(rec["v"]), _unb64(rec["e"]), secrets_dir)


# ── store ────────────────────────────────────────────────────────────────────
def _b64(b: bytes) -> str:
    return base64.b64encode(b).decode()


def _unb64(s: str) -> bytes:
    return base64.b64decode(s)


class CredStore:
    def __init__(self, secrets_dir: Path):
        self.dir = secrets_dir
        self.path = secrets_dir / "creds.json"
        doc = fs.read_json(self.path) or migrations.stamp("creds", {"items": {}})
        doc, changed = migrations.upgrade("creds", doc)
        self._doc = doc
        if changed:
            self._save()

    def _save(self) -> None:
        fs.write_json(self.path, self._doc)

    def set_many(self, item_id: str, values: dict[str, str]) -> None:
        slot = self._doc["items"].setdefault(item_id, {})
        for field, value in values.items():
            entropy = os.urandom(16)
            slot[field] = {
                "v": _b64(_protect(value.encode("utf-8"), entropy, self.dir)),
                "e": _b64(entropy),
            }
        self._save()

    def get(self, item_id: str, field: str) -> str | None:
        rec = self._doc["items"].get(item_id, {}).get(field)
        if not rec:
            return None
        return _unprotect(_unb64(rec["v"]), _unb64(rec["e"]), self.dir).decode("utf-8")

    def get_all(self, item_id: str) -> dict[str, str]:
        return {f: self.get(item_id, f) or "" for f in self._doc["items"].get(item_id, {})}

    def has(self, item_id: str, field: str) -> bool:
        return field in self._doc["items"].get(item_id, {})

    def delete_item(self, item_id: str) -> None:
        if self._doc["items"].pop(item_id, None) is not None:
            self._save()

    def reseal_all(self) -> int:
        """Re-encrypt every secret with fresh entropy (credential rotation)."""
        n = 0
        for item_id in list(self._doc["items"]):
            vals = self.get_all(item_id)
            self.set_many(item_id, vals)
            n += len(vals)
        return n
