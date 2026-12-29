"""Transient message in the bottom-right corner of the window."""
from __future__ import annotations

from PySide6.QtCore import QTimer, Qt
from PySide6.QtWidgets import QFrame, QHBoxLayout, QWidget

from ui.components.icon import Icon
from ui.components.layout import text
from ui.theme.tokens import MOTION, SPACE

_ICONS = {"info": "info", "ok": "check", "err": "circle-x", "warn": "triangle-alert"}


class _Toast(QFrame):
    def __init__(self, host: QWidget, message: str, tone: str):
        super().__init__(host)
        self.setProperty("t9", "toast")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(SPACE["md"], SPACE["sm"] + 2, SPACE["lg"], SPACE["sm"] + 2)
        lay.setSpacing(SPACE["gap"])
        lay.addWidget(Icon(_ICONS.get(tone, "info"), 16, "invert_text"))
        lbl = text(message, "body")
        lbl.setMaximumWidth(420)
        lbl.setWordWrap(True)
        lay.addWidget(lbl)
        self.adjustSize()


def toast(anywhere: QWidget, message: str, tone: str = "info") -> None:
    host = anywhere.window()
    for old in host.findChildren(_Toast):
        old.deleteLater()
    t = _Toast(host, message, tone)
    m = SPACE["xl"]
    t.move(host.width() - t.width() - m, host.height() - t.height() - m)
    t.show()
    t.raise_()
    QTimer.singleShot(MOTION["toast_ms"], t.deleteLater)
