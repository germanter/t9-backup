"""Thin progress line with status text and an optional cancel action."""
from __future__ import annotations

from typing import Callable

from PySide6.QtWidgets import QProgressBar, QWidget

from ui.components.button import Button
from ui.components.layout import hbox, text, vbox


class ProgressLine(QWidget):
    def __init__(self, on_cancel: Callable | None = None, parent=None):
        super().__init__(parent)
        self.bar = QProgressBar()
        self.bar.setProperty("t9", "progress")
        self.bar.setTextVisible(False)
        self.label = text("", "muted")
        self.cancel = Button("Cancel", "x", "ghost", "sm", on_cancel) if on_cancel else None
        self.setLayout(vbox(hbox(self.label, "stretch", self.cancel), self.bar, spacing="sm"))
        self.hide()

    def start(self, message: str = "") -> None:
        self.bar.setRange(0, 0)
        self.label.setText(message)
        if self.cancel:
            self.cancel.setEnabled(True)
        self.show()

    def update_progress(self, fraction: float | None, message: str = "") -> None:
        if fraction is None:
            self.bar.setRange(0, 0)
        else:
            self.bar.setRange(0, 1000)
            self.bar.setValue(int(max(0.0, min(1.0, fraction)) * 1000))
        if message:
            self.label.setText(message)

    def stop(self) -> None:
        self.hide()
