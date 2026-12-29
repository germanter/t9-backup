"""
Selectable row used by the sidebar, the backup history and the tools list:
[leading] title / subtitle ……… meta [trailing widgets]
"""
from __future__ import annotations

from typing import Callable

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from ui.components.icon import Icon
from ui.components.layout import ElidedLabel, set_prop, text
from ui.theme.tokens import SPACE


class ListRow(QFrame):
    clicked = Signal()

    def __init__(self, title: str, subtitle: str = "", meta: str = "", icon: str | None = None,
                 leading: QWidget | None = None, trailing: list[QWidget] | None = None,
                 on_click: Callable | None = None, dense: bool = False, mono_subtitle: bool = False,
                 hover_actions: bool = False, hover_trailing: list[QWidget] | None = None, parent=None):
        super().__init__(parent)
        self.setProperty("t9", "row")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.clickable = on_click is not None          # only clickable rows react to the mouse
        if on_click:
            self.setCursor(Qt.CursorShape.PointingHandCursor)
            self.clicked.connect(on_click)
        pad_v = SPACE["sm"] if dense else SPACE["sm"] + 3
        lay = QHBoxLayout(self)
        lay.setContentsMargins(SPACE["sm"] + 2, pad_v, SPACE["sm"] + 2, pad_v)
        lay.setSpacing(SPACE["md"])

        lead = QHBoxLayout()
        lead.setSpacing(SPACE["gap"])
        if leading is None and icon:
            leading = self.icon = Icon(icon, 16, "text_2")
        if leading is not None:
            lead.addWidget(leading, 0, Qt.AlignmentFlag.AlignVCenter)

        col = QVBoxLayout()
        col.setSpacing(2)
        self.title = ElidedLabel(title, "body")
        col.addWidget(self.title)
        self.subtitle: QLabel | None = None
        if subtitle:
            self.subtitle = ElidedLabel(subtitle, "mono" if mono_subtitle else "faint")
            col.addWidget(self.subtitle)
        lead.addLayout(col, 1)
        lay.addLayout(lead, 1)

        self.meta = text(meta, "faint")
        if meta:
            lay.addWidget(self.meta, 0, Qt.AlignmentFlag.AlignVCenter)

        self._actions = trailing or []
        self._hover_actions = hover_actions
        for w in self._actions:
            lay.addWidget(w, 0, Qt.AlignmentFlag.AlignVCenter)
            if hover_actions:
                w.setVisible(False)
        self._hover_only = hover_trailing or []
        self._selected = False
        for w in self._hover_only:
            lay.addWidget(w, 0, Qt.AlignmentFlag.AlignVCenter)
            policy = w.sizePolicy()
            policy.setRetainSizeWhenHidden(True)      # no jump when it appears
            w.setSizePolicy(policy)
            w.setVisible(False)

    def set_selected(self, on: bool) -> None:
        self._selected = on
        set_prop(self, "selected", on)
        for w in self._hover_only:
            w.setVisible(on or self.underMouse())

    def set_dim(self, on: bool) -> None:
        set_prop(self, "dim", on)

    def enterEvent(self, e) -> None:
        if self.clickable:
            set_prop(self, "hover", True)
        if self._hover_actions:
            for w in self._actions:
                w.setVisible(True)
        for w in self._hover_only:
            w.setVisible(True)
        super().enterEvent(e)

    def leaveEvent(self, e) -> None:
        set_prop(self, "hover", False)
        if self._hover_actions:
            for w in self._actions:
                w.setVisible(False)
        for w in self._hover_only:
            if not self._selected and getattr(w, "_popup", None) is None:   # keep while its menu is open
                w.setVisible(False)
        super().leaveEvent(e)

    def mouseReleaseEvent(self, e) -> None:
        if (self.clickable and e.button() == Qt.MouseButton.LeftButton
                and self.rect().contains(e.position().toPoint())):
            self.clicked.emit()
        super().mouseReleaseEvent(e)
