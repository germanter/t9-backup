"""Human formatting shared by every page."""
from __future__ import annotations

from datetime import datetime, timezone


def count(n: int, word: str) -> str:
    """'1 backup', '3 backups'."""
    return f"{n} {word}{'' if n == 1 else 's'}"


def size(n: int | float | None) -> str:
    if n is None:
        return "-"
    n = float(n)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024 or unit == "TB":
            return f"{n:,.0f} {unit}" if unit == "B" else f"{n:,.1f} {unit}"
        n /= 1024
    return f"{n:.1f} TB"


def ago(when: datetime | str | None) -> str:
    if not when:
        return ""
    if isinstance(when, str):
        when = datetime.fromisoformat(when)
    s = (datetime.now(timezone.utc) - when).total_seconds()
    if s < 60:
        return "now"
    for unit, sec in (("y", 31536000), ("mo", 2592000), ("d", 86400), ("h", 3600), ("m", 60)):
        if s >= sec:
            return f"{int(s // sec)}{unit}"
    return "now"


def ago_text(when: datetime | str | None) -> str:
    a = ago(when)
    return "" if not a else ("just now" if a == "now" else f"{a} ago")


_stamp_formatter = None


def use_stamp_formatter(fn) -> None:
    """The UI installs the device's own date/time format here (see ui/regional.py)."""
    global _stamp_formatter
    _stamp_formatter = fn


def stamp(when: datetime | str) -> str:
    """Date + time in the user's own regional format (falls back to ISO-like)."""
    if isinstance(when, str):
        when = datetime.fromisoformat(when)
    local = when.astimezone()
    if _stamp_formatter is not None:
        return _stamp_formatter(local)
    return local.strftime("%Y-%m-%d %H:%M")


def duration(seconds: float | None) -> str:
    if seconds is None:
        return "-"
    if seconds < 60:
        return f"{seconds:.1f}s"
    m, s = divmod(int(seconds), 60)
    return f"{m}m {s:02d}s"
