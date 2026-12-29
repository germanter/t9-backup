"""
Master password vault.

The password itself is never stored, nor a hash of it that could be used as
the key. vault.json keeps only the Argon2id salt + parameters and a small
verifier (a known string encrypted with the derived key). While unlocked the
derived key lives in memory only.
"""
from __future__ import annotations

import os
from pathlib import Path
from typing import Callable, Iterable

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from core import creds, crypto, fs, migrations

_VERIFY = b"T9-VAULT-OK"
MIN_LEN = 12


def strength(pw: str) -> tuple[str, str]:
    """Password policy: returns (tone, message); tone "err" means not allowed."""
    kinds = sum(bool(any(f(c) for c in pw)) for f in (str.islower, str.isupper, str.isdigit,
                                                      lambda c: not c.isalnum()))
    if len(pw) < MIN_LEN:
        return "err", f"At least {MIN_LEN} characters ({len(pw)}/{MIN_LEN})"
    if len(pw) >= 20 and kinds >= 3:
        return "ok", "Strong"
    if kinds >= 3 or len(pw) >= 16:
        return "ok", "Good"
    return "warn", "Acceptable - longer or more varied is better"

_VERIFY_AAD = b"t9-vault-verifier"


class Vault:
    def __init__(self, secrets_dir: Path):
        self.path = secrets_dir / "vault.json"
        self.remembered_path = secrets_dir / "session.json"   # device-sealed key, only when not asking
        self._kek: bytes | None = None
        self._doc: dict | None = None
        self._extra: dict[str, bytes] = {}       # salt -> key, for foreign/old files
        self._load()

    # ── state ────────────────────────────────────────────────────────────────
    def _load(self) -> None:
        doc = fs.read_json(self.path)
        if doc is not None:
            doc, changed = migrations.upgrade("vault", doc)
            if changed:
                fs.write_json(self.path, doc)
        self._doc = doc

    @property
    def exists(self) -> bool:
        return self._doc is not None

    @property
    def unlocked(self) -> bool:
        return self._kek is not None

    @property
    def kdf(self) -> dict:
        assert self._doc is not None
        return self._doc["kdf"]

    @property
    def kek(self) -> bytes:
        if self._kek is None:
            raise crypto.WrongKey("Vault is locked.")
        return self._kek

    # ── lifecycle ────────────────────────────────────────────────────────────
    @staticmethod
    def _verifier(kek: bytes) -> dict:
        n = os.urandom(12)
        return {"nonce": n.hex(), "ct": AESGCM(kek).encrypt(n, _VERIFY, _VERIFY_AAD).hex()}

    @staticmethod
    def _check(kek: bytes, v: dict) -> bool:
        try:
            return AESGCM(kek).decrypt(bytes.fromhex(v["nonce"]), bytes.fromhex(v["ct"]), _VERIFY_AAD) == _VERIFY
        except InvalidTag:
            return False

    def create(self, password: str) -> None:
        if self.exists:
            raise RuntimeError("Vault already exists.")
        kdf = crypto.new_kdf()
        kek = crypto.derive(password, kdf)
        self._doc = migrations.stamp("vault", {"kdf": kdf, "verifier": self._verifier(kek)})
        fs.write_json(self.path, self._doc)
        self._kek = kek

    def unlock(self, password: str) -> bool:
        assert self._doc is not None
        kek = crypto.derive(password, self._doc["kdf"])
        if not self._check(kek, self._doc["verifier"]):
            return False
        self._kek = kek
        return True

    # ── "ask password on login" = off ────────────────────────────────────────
    @property
    def remembered(self) -> bool:
        return self.remembered_path.is_file()

    def remember(self) -> None:
        """Seal the unlocked key to this Windows user + machine (DPAPI)."""
        rec = creds.seal(self.kek, self.path.parent)
        rec["salt"] = self.kdf["salt"]
        fs.write_json(self.remembered_path, migrations.stamp("vault", rec))

    def forget(self) -> None:
        if self.remembered_path.exists():
            fs.delete(self.remembered_path)

    def unlock_remembered(self) -> bool:
        rec = fs.read_json(self.remembered_path)
        if not rec or not self._doc or rec.get("salt") != self._doc["kdf"]["salt"]:
            return False
        try:
            kek = creds.unseal(rec, self.path.parent)
        except Exception:                       # other user / machine, or tampered
            return False
        if not self._check(kek, self._doc["verifier"]):
            return False
        self._kek = kek
        return True

    def lock(self) -> None:
        self._kek = None
        self._extra.clear()

    # ── key resolution for files ─────────────────────────────────────────────
    def resolver(self, ask: Callable[[dict], "str | None"] | None = None) -> crypto.KekResolver:
        """
        Returns a function kdf -> key. Files sealed under the current vault use
        the unlocked key; others (older password, another install) trigger
        `ask(kdf)` for that file's password, cached per salt for this session.
        """
        def resolve(kdf: dict) -> bytes | None:
            salt = kdf.get("salt")
            if self._kek is not None and self._doc and salt == self._doc["kdf"]["salt"]:
                return self._kek
            if salt in self._extra:
                return self._extra[salt]
            if ask is None:
                return None
            pw = ask(kdf)
            if not pw:
                return None
            key = crypto.derive(pw, kdf)
            self._extra[salt] = key
            return key
        return resolve

    def change_password(
        self,
        old_password: str,
        new_password: str,
        files: Iterable[Path],
        progress: Callable[[int, int, str], None] | None = None,
    ) -> int:
        """Re-wraps every file, then replaces the vault. Returns files re-wrapped."""
        if not self.unlock(old_password):
            raise crypto.WrongKey("Current password is wrong.")
        new_kdf = crypto.new_kdf()
        new_kek = crypto.derive(new_password, new_kdf)
        old_resolve = self.resolver()
        files = list(files)
        done = 0
        for i, f in enumerate(files, 1):
            crypto.recover_journal(f)
            if crypto.rewrap(f, old_resolve, new_kek, new_kdf):
                done += 1
            if progress:
                progress(i, len(files), f.name)
        self._doc = migrations.stamp("vault", {"kdf": new_kdf, "verifier": self._verifier(new_kek)})
        fs.write_json(self.path, self._doc)
        self._kek = new_kek
        self._extra.clear()
        if self.remembered:
            self.remember()                     # keep "don't ask" working with the new key
        return done
