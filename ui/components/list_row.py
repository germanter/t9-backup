"""
Selectable row used by the sidebar, the backup history and the tools list:
[leading] title / subtitle ……… meta [trailing widgets]

With hover_trailing (the sidebar's ⋮ menu), the hover widgets take the place of meta + trailing
while the mouse is on the row, so the title never gives up width to a hidden button.
"""
from __future__ import annotations

from typing import Callable

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QStackedLayout, QVBoxLayout, QWidget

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
        lay.setSpacing(SPACE["sm"])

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

        # meta + trailing: one compact cluster (small gaps), apart from the title by a normal gap
        self.info = QWidget()
        info = QHBoxLayout(self.info)
        info.setContentsMargins(0, 0, 0, 0)
        info.setSpacing(SPACE["xs"] + 2)
        self.meta = text(meta, "faint")
        if meta:
            info.addWidget(self.meta, 0, Qt.AlignmentFlag.AlignVCenter)
        self._actions = trailing or []
        self._hover_actions = hover_actions
        for w in self._actions:
            info.addWidget(w, 0, Qt.AlignmentFlag.AlignVCenter)
            if hover_actions:
                w.setVisible(False)

        self._hover_only = hover_trailing or []
        self._selected = False
        if self._hover_only:
            # info and the hover widgets share one slot (as wide as the wider of the two)
            slot = QWidget()
            self._slot = QStackedLayout(slot)
            hov = QWidget()
            hl = QHBoxLayout(hov)
            hl.setContentsMargins(0, 0, 0, 0)
            hl.setSpacing(SPACE["xs"])
            hl.addStretch(1)
            for w in self._hover_only:
                hl.addWidget(w, 0, Qt.AlignmentFlag.AlignVCenter)
                if hasattr(w, "closed"):          # a menu closed with the mouse already elsewhere
                    w.closed.connect(lambda: self._show_hover(self.underMouse()))
            self._slot.addWidget(self.info)
            self._slot.addWidget(hov)
            lay.addWidget(slot, 0, Qt.AlignmentFlag.AlignVCenter)
        else:
            self._slot = None
            lay.addWidget(self.info, 0, Qt.AlignmentFlag.AlignVCenter)

    def _show_hover(self, on: bool) -> None:
        if self._slot is not None:
            self._slot.setCurrentIndex(1 if on else 0)

    def set_selected(self, on: bool) -> None:
        self._selected = on
        set_prop(self, "selected", on)

    def set_dim(self, on: bool) -> None:
        set_prop(self, "dim", on)

    def enterEvent(self, e) -> None:
        if self.clickable:
            set_prop(self, "hover", True)
        if self._hover_actions:
            for w in self._actions:
                w.setVisible(True)
        self._show_hover(True)
        super().enterEvent(e)

    def leaveEvent(self, e) -> None:
        set_prop(self, "hover", False)
        if self._hover_actions:
            for w in self._actions:
                w.setVisible(False)
        if not any(getattr(w, "_popup", None) is not None for w in self._hover_only):   # keep while its menu is open
            self._show_hover(False)
        super().leaveEvent(e)

    def mouseReleaseEvent(self, e) -> None:
        if (self.clickable and e.button() == Qt.MouseButton.LeftButton
                and self.rect().contains(e.position().toPoint())):
            self.clicked.emit()
        super().mouseReleaseEvent(e)
