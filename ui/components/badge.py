"""Small status marks: text badge, coloured dot, keyboard key."""
from __future__ import annotations

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QPainter
from PySide6.QtWidgets import QLabel, QSizePolicy, QWidget

from ui.components.layout import set_prop
from ui.theme.manager import theme


class Badge(QLabel):
    def __init__(self, text: str, tone: str = "neutral", parent=None):
        super().__init__(text, parent)
        self.setProperty("t9", "badge")
        self.setProperty("tone", tone)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)

    def set(self, text: str, tone: str | None = None) -> None:
        self.setText(text)
        if tone:
            set_prop(self, "tone", tone)


class StatusDot(QWidget):
    """tone: ok · warn · err · none (hollow) · busy."""

    def __init__(self, tone: str = "none", size: int = 8, parent=None):
        super().__init__(parent)
        self._tone, self._d = tone, size
        self.setFixedSize(size + 2, size + 2)
        theme.bind(self.update)

    def set_tone(self, tone: str) -> None:
        self._tone = tone
        self.update()

    def paintEvent(self, _e) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(1, 1, self._d, self._d)
        if self._tone in ("none", ""):
            pen = p.pen()
            pen.setColor(theme.c("text_4"))
            pen.setWidthF(1.4)
            p.setPen(pen)
            p.drawEllipse(r.adjusted(0.7, 0.7, -0.7, -0.7))
        else:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(theme.c("text" if self._tone == "busy" else self._tone))
            p.drawEllipse(r)
        p.end()


class Kbd(QLabel):
    def __init__(self, text: str, parent=None):
        super().__init__(text, parent)
        self.setProperty("t9", "kbd")
