"""Clickable card: icon, title, description, optional footer tags."""
from __future__ import annotations

from typing import Callable

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QFrame, QVBoxLayout

from ui.components.badge import Badge
from ui.components.icon import Icon
from ui.components.icon_label import IconLabel
from ui.components.layout import hbox, set_prop, text
from ui.theme.tokens import SPACE


class Tile(QFrame):
    clicked = Signal()

    def __init__(self, title: str, description: str = "", icon: str | None = None,
                 tags: list[str] | None = None, on_click: Callable | None = None, parent=None):
        super().__init__(parent)
        self.setProperty("t9", "tile")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        if on_click:
            self.clicked.connect(on_click)
        lay = QVBoxLayout(self)
        p = SPACE["lg"]
        lay.setContentsMargins(p, p, p, p)
        lay.setSpacing(SPACE["sm"])
        top = hbox(spacing="gap")
        top.addWidget(IconLabel(title, icon, 20, role="h3", icon_tone="text"), 1)
        top.addWidget(Icon("arrow-up-right", 16, "text_3"))
        lay.addLayout(top)
        if description:
            lay.addWidget(text(description, "muted", wrap=True))
        if tags:
            row = hbox(spacing="xs", margins=(0, SPACE["xs"], 0, 0))
            for t in tags:
                row.addWidget(Badge(t))
            row.addStretch(1)
            lay.addLayout(row)
        lay.addStretch(1)

    def enterEvent(self, e) -> None:
        set_prop(self, "hover", True)
        super().enterEvent(e)

    def leaveEvent(self, e) -> None:
        set_prop(self, "hover", False)
        super().leaveEvent(e)

    def mouseReleaseEvent(self, e) -> None:
        if e.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
        super().mouseReleaseEvent(e)
