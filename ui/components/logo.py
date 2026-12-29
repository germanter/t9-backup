"""
The T9 logo: the original image (black square, white T9), used as-is
everywhere and in every theme. Only scaled and given rounded corners whose
radius follows the size (tokens.LOGO_RADIUS), never redrawn or recoloured.
"""
from __future__ import annotations

from functools import lru_cache

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QBrush, QPainter, QPainterPath, QPixmap
from PySide6.QtWidgets import QWidget

from shared.bundle import asset
from ui.theme.tokens import LOGO_RADIUS


@lru_cache(maxsize=16)
def _rounded(px: int, radius_ratio: float) -> QPixmap:
    """The logo at px×px device pixels with antialiased rounded corners."""
    src = QPixmap(str(asset("logo", "t9.png"))).scaled(
        px, px, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)
    out = QPixmap(px, px)
    out.fill(Qt.GlobalColor.transparent)
    p = QPainter(out)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QBrush(src))
    r = px * radius_ratio
    path = QPainterPath()
    path.addRoundedRect(QRectF(0, 0, px, px), r, r)
    p.drawPath(path)
    p.end()
    return out


class Logo(QWidget):
    def __init__(self, size: int = 24, radius: float = LOGO_RADIUS, parent=None):
        """radius: fraction of the size (0 = square corners)."""
        super().__init__(parent)
        self._size, self._radius = size, radius
        self.setFixedSize(size, size)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)

    def paintEvent(self, _e) -> None:
        dpr = self.devicePixelRatioF()
        pm = QPixmap(_rounded(round(self._size * dpr), self._radius))
        pm.setDevicePixelRatio(dpr)
        p = QPainter(self)
        p.drawPixmap(0, 0, pm)
        p.end()
