"""
Theme manager: one instance (`theme`) holds the active palette, applies the
generated stylesheet and tells theme-aware widgets to repaint.
"""
from __future__ import annotations

from typing import Callable

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtGui import QColor, QGuiApplication, QPalette
from PySide6.QtWidgets import QApplication

from central.config import THEME
from ui.theme import qss
from ui.theme.style import T9Style
from ui.theme.tokens import PALETTES

MODES = ("dark", "light", "system")


class Theme(QObject):
    changed = Signal()

    def __init__(self):
        super().__init__()
        self.setting = THEME["default"]
        self.mode = "dark"
        self._app: QApplication | None = None

    @property
    def p(self) -> dict:
        return PALETTES[self.mode]

    def c(self, key: str) -> QColor:
        return QColor(self.p[key])

    @property
    def can_switch(self) -> bool:
        return THEME["user_can_switch"]

    def attach(self, app: QApplication, setting: str) -> None:
        self._app = app
        self._style = T9Style()
        app.setStyle(self._style)
        hints = QGuiApplication.styleHints()
        hints.colorSchemeChanged.connect(lambda *_: self.setting == "system" and self._apply())
        self.set_mode(setting if self.can_switch else THEME["default"], force=True)

    def set_mode(self, setting: str, force: bool = False) -> None:
        if not force and not self.can_switch:
            return
        self.setting = setting if setting in MODES else "dark"
        self._apply()

    def _resolve(self) -> str:
        if self.setting != "system":
            return self.setting
        scheme = QGuiApplication.styleHints().colorScheme()
        return "light" if scheme == Qt.ColorScheme.Light else "dark"

    def _apply(self) -> None:
        self.mode = self._resolve()
        if self._app is None:
            return
        pal = QPalette()
        for role, key in (
            (QPalette.ColorRole.Window, "bg"), (QPalette.ColorRole.Base, "surface"),
            (QPalette.ColorRole.Text, "text"), (QPalette.ColorRole.WindowText, "text"),
            (QPalette.ColorRole.Button, "raised"), (QPalette.ColorRole.ButtonText, "text"),
            (QPalette.ColorRole.Highlight, "selection"), (QPalette.ColorRole.HighlightedText, "text"),
            (QPalette.ColorRole.PlaceholderText, "text_3"), (QPalette.ColorRole.ToolTipBase, "raised"),
            (QPalette.ColorRole.ToolTipText, "text"),
        ):
            pal.setColor(role, QColor(self.p[key]))
        self._app.setPalette(pal)
        self._app.setStyleSheet(qss.build(self.p))
        self.changed.emit()

    def bind(self, fn: Callable[[], None]) -> None:
        """Call fn now and on every theme change."""
        self.changed.connect(fn)
        fn()


theme = Theme()
