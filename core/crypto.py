"""
T9 encrypted file format (".t9enc") and key derivation.

Layout
  [0:4]      MAGIC  b"T9BK"
  [4:6]      format version (u16, big-endian)
  [6:10]     header JSON length (u32)
  [10:1024]  header JSON, zero-padded  ← fixed region, rewritten in place on rekey
  [1024: ]   records:  ct_len (u32) | AES-256-GCM ciphertext+tag  (repeated)

Keys
  • Every file has its own random 256-bit data key (DEK).
  • The DEK is wrapped with the master key (KEK = Argon2id(password, salt)).
  • The header stores the wrapped DEK *and* the KDF salt/params, so each file
    is self-contained: password + file = plaintext, on any machine.
  • Changing the password re-wraps DEKs only (header rewrite, no re-encryption).

Integrity
  • Chunk nonce = 4-byte random prefix | 8-byte counter.
  • AAD binds every chunk to the file id, prefix, chunk size and a final flag,
    so reordering, truncation or splicing between files fails authentication.
"""
from __future__ import annotations

import io
import json
import os
import secrets
import struct
from pathlib import Path
from typing import BinaryIO, Callable

from argon2.low_level import Type, hash_secret_raw
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from central.config import CRYPTO

MAGIC = b"T9BK"
FORMAT = 1
HEADER_REGION = 1024
EXT = ".t9enc"
TAG = 16

KekResolver = Callable[[dict], "bytes | None"]


class CryptoError(RuntimeError):
    pass


class WrongKey(CryptoError):
    pass


# ── KDF ──────────────────────────────────────────────────────────────────────
def new_kdf() -> dict:
    p = CRYPTO["kdf"]
    return {
        "alg": "argon2id",
        "salt": secrets.token_hex(16),
        "t": p["time_cost"],
        "m": p["memory_kib"],
        "p": p["parallelism"],
    }


def derive(password: str, kdf: dict) -> bytes:
    if kdf.get("alg") != "argon2id":
        raise CryptoError(f"Unknown KDF {kdf.get('alg')!r}")
    return hash_secret_raw(
        password.encode("utf-8"),
        bytes.fromhex(kdf["salt"]),
        time_cost=int(kdf["t"]),
        memory_cost=int(kdf["m"]),
        parallelism=int(kdf["p"]),
        hash_len=32,
        type=Type.ID,
    )


# ── header ───────────────────────────────────────────────────────────────────
def _wrap_aad(file_id: str) -> bytes:
    return b"T9BK-DEK|" + file_id.encode()


def _wrap(kek: bytes, dek: bytes, file_id: str) -> dict:
    n = os.urandom(12)
    return {"nonce": n.hex(), "ct": AESGCM(kek).encrypt(n, dek, _wrap_aad(file_id)).hex()}


def _unwrap(kek: bytes, wrap: dict, file_id: str) -> bytes:
    try:
        return AESGCM(kek).decrypt(bytes.fromhex(wrap["nonce"]), bytes.fromhex(wrap["ct"]), _wrap_aad(file_id))
    except InvalidTag as e:
        raise WrongKey("Wrong password for this file.") from e


def _pack_header(h: dict) -> bytes:
    body = json.dumps(h, separators=(",", ":")).encode()
    room = HEADER_REGION - 10
    if len(body) > room:
        raise CryptoError("Header too large.")
    return MAGIC + struct.pack(">HI", FORMAT, len(body)) + body + b"\0" * (room - len(body))


def read_header(f: BinaryIO) -> dict:
    raw = f.read(HEADER_REGION)
    if len(raw) != HEADER_REGION or raw[:4] != MAGIC:
        raise CryptoError("Not a T9 encrypted file.")
    fmt, n = struct.unpack(">HI", raw[4:10])
    if fmt > FORMAT:
        raise CryptoError(f"File format v{fmt} is newer than this T9 (v{FORMAT}).")
    return json.loads(raw[10:10 + n])


def header_of(path: Path) -> dict:
    with open(path, "rb") as f:
        return read_header(f)


def _aad(h: dict, final: bool) -> bytes:
    return (
        MAGIC
        + h["file_id"].encode()
        + bytes.fromhex(h["nonce_prefix"])
        + struct.pack(">I", h["chunk"])
        + (b"\x01" if final else b"\x00")
    )


# ── writing ──────────────────────────────────────────────────────────────────
class EncryptWriter(io.RawIOBase):
    """File-like sink: everything written is encrypted into `dst` in chunks."""

    def __init__(self, dst: BinaryIO, kek: bytes, kdf: dict, meta: dict | None = None):
        super().__init__()
        self._dst = dst
        self._dek = secrets.token_bytes(32)
        self._file_id = secrets.token_hex(8)
        self.header = {
            "fmt": FORMAT,
            "file_id": self._file_id,
            "alg": "AES-256-GCM",
            "chunk": CRYPTO["chunk_size"],
            "nonce_prefix": secrets.token_hex(4),
            "kdf": kdf,
            "wrap": _wrap(kek, self._dek, self._file_id),
            "meta": meta or {},
        }
        self._aes = AESGCM(self._dek)
        self._prefix = bytes.fromhex(self.header["nonce_prefix"])
        self._buf = bytearray()
        self._counter = 0
        self.plain_bytes = 0
        self.cipher_bytes = 0
        self._write_raw(_pack_header(self.header))

    def _write_raw(self, b: bytes) -> None:
        self._dst.write(b)
        self.cipher_bytes += len(b)

    def _emit(self, chunk: bytes, final: bool) -> None:
        nonce = self._prefix + self._counter.to_bytes(8, "big")
        ct = self._aes.encrypt(nonce, bytes(chunk), _aad(self.header, final))
        self._write_raw(struct.pack(">I", len(ct)))
        self._write_raw(ct)
        self._counter += 1

    def writable(self) -> bool:
        return True

    def write(self, b) -> int:
        if self.closed:
            raise ValueError("write to closed EncryptWriter")
        mv = memoryview(b)
        self._buf += mv
        self.plain_bytes += len(mv)
        size = self.header["chunk"]
        while len(self._buf) > size:          # strictly greater: last chunk stays for close()
            self._emit(self._buf[:size], False)
            del self._buf[:size]
        return len(mv)

    def close(self) -> None:
        if not self.closed:
            self._emit(self._buf, True)
            self._buf.clear()
            self._dst.flush()
        super().close()


# ── reading ──────────────────────────────────────────────────────────────────
class DecryptReader(io.RawIOBase):
    """File-like source yielding plaintext. Raises WrongKey / CryptoError."""

    def __init__(self, src: BinaryIO, resolve_kek: KekResolver):
        super().__init__()
        self._src = src
        self.header = read_header(src)
        kek = resolve_kek(self.header["kdf"])
        if kek is None:
            raise WrongKey("No key available for this file.")
        dek = _unwrap(kek, self.header["wrap"], self.header["file_id"])
        self._aes = AESGCM(dek)
        self._prefix = bytes.fromhex(self.header["nonce_prefix"])
        self._max = self.header["chunk"] + TAG
        self._counter = 0
        self._pending = b""
        self._done = False
        self._next_len = self._read_len()
        if self._next_len is None:
            raise CryptoError("File contains no data.")

    def _read_len(self) -> int | None:
        b = self._src.read(4)
        if not b:
            return None
        if len(b) < 4:
            raise CryptoError("File truncated.")
        n = struct.unpack(">I", b)[0]
        if n < TAG or n > self._max:
            raise CryptoError("Corrupted chunk length.")
        return n

    def _next_chunk(self) -> bytes:
        n = self._next_len
        ct = self._src.read(n)
        if len(ct) != n:
            raise CryptoError("File truncated.")
        self._next_len = self._read_len()
        final = self._next_len is None
        nonce = self._prefix + self._counter.to_bytes(8, "big")
        try:
            pt = self._aes.decrypt(nonce, ct, _aad(self.header, final))
        except InvalidTag as e:
            raise CryptoError("Authentication failed: file is corrupted or was modified.") from e
        self._counter += 1
        if final:
            self._done = True
        return pt

    def readable(self) -> bool:
        return True

    def read(self, n: int = -1) -> bytes:
        out = bytearray(self._pending)
        self._pending = b""
        while (n < 0 or len(out) < n) and not self._done:
            out += self._next_chunk()
        if n >= 0 and len(out) > n:
            self._pending = bytes(out[n:])
            del out[n:]
        return bytes(out)

    def readinto(self, b) -> int:
        data = self.read(len(b))
        b[: len(data)] = data
        return len(data)


def decrypt_file(src: Path, dst: BinaryIO, resolve_kek: KekResolver,
                 progress: Callable[[int], None] | None = None) -> int:
    total = 0
    with open(src, "rb") as f:
        r = DecryptReader(f, resolve_kek)
        while True:
            block = r.read(CRYPTO["chunk_size"])
            if not block:
                break
            dst.write(block)
            total += len(block)
            if progress:
                progress(total)
    return total


# ── rekey ────────────────────────────────────────────────────────────────────
JOURNAL = ".hdr-journal"


def rewrap(path: Path, resolve_old: KekResolver, new_kek: bytes, new_kdf: dict) -> bool:
    """
    Re-wrap the file's DEK under a new master key. Returns False if already current.
    The old header region is journaled first, so a crash mid-write is recoverable
    with `recover_journal`.
    """
    journal = path.with_name(path.name + JOURNAL)
    with open(path, "r+b") as f:
        raw = f.read(HEADER_REGION)
        f.seek(0)
        h = read_header(f)
        if h["kdf"].get("salt") == new_kdf["salt"]:
            return False
        old = resolve_old(h["kdf"])
        if old is None:
            raise WrongKey(f"No key for {path.name}.")
        dek = _unwrap(old, h["wrap"], h["file_id"])
        h["kdf"] = new_kdf
        h["wrap"] = _wrap(new_kek, dek, h["file_id"])
        new_region = _pack_header(h)

        with open(journal, "wb") as j:
            j.write(raw)
            j.flush()
            os.fsync(j.fileno())
        f.seek(0)
        f.write(new_region)
        f.flush()
        os.fsync(f.fileno())
    journal.unlink()
    return True


def recover_journal(path: Path) -> bool:
    """If a rekey was interrupted and left the header unreadable, restore the old one."""
    journal = path.with_name(path.name + JOURNAL)
    if not journal.exists():
        return False
    try:
        header_of(path)
        journal.unlink()               # new header landed fine
        return False
    except Exception:
        with open(journal, "rb") as j, open(path, "r+b") as f:
            f.write(j.read())
            f.flush()
            os.fsync(f.fileno())
        journal.unlink()
        return True


class HashingWriter(io.RawIOBase):
    """Pass-through writer that hashes what goes to disk (sha256 of the .t9enc)."""

    def __init__(self, dst: BinaryIO):
        import hashlib
        super().__init__()
        self._dst = dst
        self._h = hashlib.sha256()

    def writable(self) -> bool:
        return True

    def write(self, b) -> int:
        self._dst.write(b)
        self._h.update(b)
        return len(b)

    def flush(self) -> None:
        if not self._dst.closed:
            self._dst.flush()

    def hexdigest(self) -> str:
        return self._h.hexdigest()
