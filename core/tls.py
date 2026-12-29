"""
One TLS context for everything T9 opens itself (version feed, connectivity
probe, PostgreSQL verify-full). It trusts the operating system's store and,
on top, the certifi bundle shipped inside T9 - so a frozen Linux build works
on any distro, wherever that distro keeps its CA files.
"""
from __future__ import annotations

import ssl


def context(verify: bool = True) -> ssl.SSLContext:
    ctx = ssl.create_default_context()
    if not verify:
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        return ctx
    try:
        import certifi
        ctx.load_verify_locations(cafile=certifi.where())
    except Exception:          # certifi missing: system store only
        pass
    return ctx
