"""On/off switch, painted from the palette."""
from __future__ import annotations

from typing import Callable

from PySide6.QtCore import QRectF, QSize, Qt
from PySide6.QtGui import QPainter
from PySide6.QtWidgets import QAbstractButton

from ui.theme.manager import theme


class Toggle(QAbstractButton):
    W, H = 34, 20

    def __init__(self, checked: bool = False, on_change: Callable[[bool], None] | None = None, parent=None):
        super().__init__(parent)
        self.setCheckable(True)
        self.setChecked(checked)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedSize(self.W, self.H)
        if on_change:
            self.toggled.connect(on_change)
        theme.bind(self.update)

    def sizeHint(self) -> QSize:
        return QSize(self.W, self.H)

    def paintEvent(self, _e) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        on = self.isChecked()
        track = theme.c("invert_bg" if on else "active")
        if not self.isEnabled():
            track = theme.c("border")
        p.setBrush(track)
        p.drawRoundedRect(QRectF(0, 0, self.W, self.H), self.H / 2, self.H / 2)
        d = self.H - 6
        x = self.W - d - 3 if on else 3
        p.setBrush(theme.c("invert_text" if on else "text_3"))
        p.drawEllipse(QRectF(x, 3, d, d))
        p.end()
