"""Locates bundled read-only files both from source and inside the PyInstaller exe."""
import sys
from pathlib import Path


def base() -> Path:
    return Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[1]))


def asset(*parts: str) -> Path:
    return base().joinpath("assets", *parts)
