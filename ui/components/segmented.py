"""Segmented control (tabs / mutually exclusive options)."""
from __future__ import annotations

from typing import Callable

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QButtonGroup, QHBoxLayout, QPushButton, QWidget


class Segmented(QWidget):
    changed = Signal(str)

    def __init__(self, items: list[tuple[str, str]], value: str | None = None,
                 on_change: Callable[[str], None] | None = None, parent=None):
        super().__init__(parent)
        self.setProperty("t9", "segmented")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(3, 3, 3, 3)
        lay.setSpacing(2)
        self._group = QButtonGroup(self)
        self._buttons: dict[str, QPushButton] = {}
        for key, label in items:
            b = QPushButton(label)
            b.setProperty("t9", "segment")
            b.setCheckable(True)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(lambda _=False, k=key: self._pick(k))
            self._group.addButton(b)
            self._buttons[key] = b
            lay.addWidget(b)
        self._value = value or items[0][0]
        self._buttons[self._value].setChecked(True)
        if on_change:
            self.changed.connect(on_change)

    def _pick(self, key: str) -> None:
        if key != self._value:
            self._value = key
            self.changed.emit(key)

    def value(self) -> str:
        return self._value

    def set_value(self, key: str) -> None:
        self._value = key
        self._buttons[key].setChecked(True)
