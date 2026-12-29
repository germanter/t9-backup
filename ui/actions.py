"""Desktop actions shared by pages: open in Explorer, copy to clipboard, open URL."""
from pathlib import Path

from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices, QGuiApplication


def open_path(p: Path | str) -> None:
    QDesktopServices.openUrl(QUrl.fromLocalFile(str(p)))


def open_url(url: str) -> None:
    QDesktopServices.openUrl(QUrl(url))


def copy(text: str) -> None:
    QGuiApplication.clipboard().setText(text)
