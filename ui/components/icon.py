"""
Lucide icons rendered from assets/lucide_icons.py, coloured from the palette.
`tone` is a palette key ("text", "text_2", "err", …), never a raw colour.
"""
from __future__ import annotations

from functools import lru_cache

from PySide6.QtCore import QByteArray, QRectF, QSize, Qt
from PySide6.QtGui import QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QApplication, QLabel

from assets.lucide_icons import ICONS
from ui.theme.manager import theme

STROKE = 1.75


def svg(name: str, color: str, stroke: float = STROKE) -> bytes:
    inner = ICONS.get(name) or ICONS["circle-help"]
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24" '
        f'fill="none" stroke="{color}" stroke-width="{stroke}" stroke-linecap="round" '
        f'stroke-linejoin="round">{inner}</svg>'
    ).encode()


@lru_cache(maxsize=2048)
def _pixmap(name: str, color: str, size: int, dpr: float, stroke: float) -> QPixmap:
    px = QPixmap(QSize(round(size * dpr), round(size * dpr)))
    px.fill(Qt.GlobalColor.transparent)
    r = QSvgRenderer(QByteArray(svg(name, color, stroke)))
    p = QPainter(px)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    r.render(p, QRectF(0, 0, px.width(), px.height()))
    p.end()
    px.setDevicePixelRatio(dpr)
    return px


def pixmap(name: str, tone: str = "text_2", size: int = 16, stroke: float = STROKE) -> QPixmap:
    app = QApplication.instance()
    dpr = app.devicePixelRatio() if app else 1.0
    return _pixmap(name, theme.p.get(tone, tone), size, dpr, stroke)


def qicon(name: str, tone: str = "text_2", size: int = 16) -> QIcon:
    return QIcon(pixmap(name, tone, size))


class Icon(QLabel):
    def __init__(self, name: str, size: int = 16, tone: str = "text_2", stroke: float = STROKE, parent=None):
        super().__init__(parent)
        self._name, self._size, self._tone, self._stroke = name, size, tone, stroke
        self.setFixedSize(size, size)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        theme.bind(self._paint)

    def _paint(self) -> None:
        self.setPixmap(pixmap(self._name, self._tone, self._size, self._stroke))

    def set_name(self, name: str) -> None:
        self._name = name
        self._paint()

    def set_tone(self, tone: str) -> None:
        self._tone = tone
        self._paint()
