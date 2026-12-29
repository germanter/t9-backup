"""
Small HTTP helpers on the standard library (honours HTTPS_PROXY etc.).

`RemoteFile` is a seekable read-only file over HTTP Range requests. Handing it
to `zipfile.ZipFile` lets T9 read a remote archive's table of contents and
pull out single members without downloading the whole archive.
"""
from __future__ import annotations

import io
import json
import ssl
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from concurrent.futures import TimeoutError as FutureTimeout
from typing import Callable

from central.config import NETWORK

UA = "T9-Backup"
TIMEOUT = 30


def _ctx() -> ssl.SSLContext:
    from core.tls import context
    return context()


def _open(url: str, headers: dict | None = None, method: str = "GET", timeout: float = TIMEOUT):
    req = urllib.request.Request(url, headers={"User-Agent": UA, **(headers or {})}, method=method)
    return urllib.request.urlopen(req, timeout=timeout, context=_ctx())


def _probe(url: str, timeout: float) -> bool:
    try:
        with _open(url, timeout=timeout) as r:
            return r.status == 204
    except Exception:
        return False


def online(timeout: float | None = None) -> bool:
    """True if any connectivity probe answers 204 within `timeout` seconds (probes run in parallel)."""
    timeout = NETWORK["timeout_s"] if timeout is None else timeout
    urls = NETWORK["probe_urls"]
    pool = ThreadPoolExecutor(max_workers=len(urls))
    try:
        futures = [pool.submit(_probe, u, timeout) for u in urls]
        for f in as_completed(futures, timeout=timeout + 0.5):
            if f.result():
                return True
        return False
    except FutureTimeout:
        return False
    finally:
        pool.shutdown(wait=False, cancel_futures=True)


def get_json(url: str):
    with _open(url) as r:
        return json.loads(r.read().decode("utf-8"))


def exists(url: str) -> bool:
    try:
        with _open(url, method="HEAD") as r:
            return 200 <= r.status < 300
    except Exception:
        return False


class RemoteFile(io.RawIOBase):
    """Seekable HTTP file using Range requests with a small block cache."""

    BLOCK = 512 * 1024

    def __init__(self, url: str, on_bytes: Callable[[int], None] | None = None):
        super().__init__()
        self.url = url
        self._pos = 0
        self._cache: dict[int, bytes] = {}
        self._on_bytes = on_bytes
        self.fetched = 0
        with _open(url, method="HEAD") as r:
            if r.headers.get("Accept-Ranges", "").lower() != "bytes":
                raise IOError("Server does not support range requests.")
            self.size = int(r.headers["Content-Length"])

    def seekable(self) -> bool:
        return True

    def readable(self) -> bool:
        return True

    def tell(self) -> int:
        return self._pos

    def seek(self, offset: int, whence: int = 0) -> int:
        base = {0: 0, 1: self._pos, 2: self.size}[whence]
        self._pos = max(0, min(self.size, base + offset))
        return self._pos

    def _range(self, start: int, end: int) -> bytes:
        with _open(self.url, {"Range": f"bytes={start}-{end}"}) as r:
            if r.status != 206:
                raise IOError(f"Expected 206, got {r.status}.")
            data = r.read()
        self.fetched += len(data)
        if self._on_bytes:
            self._on_bytes(self.fetched)
        return data

    def read(self, n: int = -1) -> bytes:
        if n < 0:
            n = self.size - self._pos
        n = min(n, self.size - self._pos)
        if n <= 0:
            return b""
        # large reads go straight through; small ones use the block cache
        if n >= self.BLOCK:
            data = self._range(self._pos, self._pos + n - 1)
            self._pos += len(data)
            return data
        out = bytearray()
        while len(out) < n:
            idx = self._pos // self.BLOCK
            if idx not in self._cache:
                start = idx * self.BLOCK
                self._cache[idx] = self._range(start, min(self.size, start + self.BLOCK) - 1)
                if len(self._cache) > 16:
                    self._cache.pop(next(iter(self._cache)))
            block = self._cache[idx]
            off = self._pos - idx * self.BLOCK
            take = block[off: off + (n - len(out))]
            out += take
            self._pos += len(take)
        return bytes(out)

    def readinto(self, b) -> int:
        data = self.read(len(b))
        b[: len(data)] = data
        return len(data)
