"""Text inputs: single line (optionally secret with reveal), multi-line, code block."""
from __future__ import annotations

from typing import Callable

from PySide6.QtCore import Qt
from PySide6.QtGui import QAction, QIntValidator
from PySide6.QtWidgets import QLineEdit, QPlainTextEdit

from ui.components.icon import qicon
from ui.components.layout import set_prop
from ui.theme.manager import theme


class TextInput(QLineEdit):
    def __init__(self, value: str = "", placeholder: str = "", secret: bool = False, mono: bool = False,
                 integer: bool = False, icon: str | None = None, bare: bool = False,
                 on_change: Callable[[str], None] | None = None,
                 on_submit: Callable[[], None] | None = None, parent=None):
        super().__init__(value, parent)
        self.setCursorPosition(0)
        self.setProperty("t9", "input")
        self.setProperty("mono", mono)
        self.setProperty("bare", bare)
        self.setPlaceholderText(placeholder)
        self._secret = secret
        self._lead_icon = icon
        if integer:
            self.setValidator(QIntValidator(0, 65535, self))
        if on_change:
            self.textChanged.connect(on_change)
        if on_submit:
            self.returnPressed.connect(on_submit)
        self._lead = self._reveal = None
        if icon:
            self._lead = QAction(self)
            self.addAction(self._lead, QLineEdit.ActionPosition.LeadingPosition)
        if secret:
            self.setEchoMode(QLineEdit.EchoMode.Password)
            self._reveal = QAction(self)
            self._reveal.setToolTip("Show / hide")
            self._reveal.triggered.connect(self._toggle_reveal)
            self.addAction(self._reveal, QLineEdit.ActionPosition.TrailingPosition)
        theme.bind(self._paint)

    def _paint(self) -> None:
        if self._lead:
            self._lead.setIcon(qicon(self._lead_icon, "text_3", 16))
        if self._reveal:
            shown = self.echoMode() == QLineEdit.EchoMode.Normal
            self._reveal.setIcon(qicon("eye-off" if shown else "eye", "text_3", 16))

    def _toggle_reveal(self) -> None:
        shown = self.echoMode() == QLineEdit.EchoMode.Normal
        self.setEchoMode(QLineEdit.EchoMode.Password if shown else QLineEdit.EchoMode.Normal)
        self._paint()

    def setText(self, value: str) -> None:
        super().setText(value)
        self.setCursorPosition(0)

    def set_invalid(self, invalid: bool) -> None:
        set_prop(self, "invalid", invalid)


class TextArea(QPlainTextEdit):
    def __init__(self, value: str = "", placeholder: str = "", mono: bool = False, height: int = 96, parent=None):
        super().__init__(value, parent)
        self.setProperty("t9", "input")
        self.setProperty("mono", mono)
        self.setPlaceholderText(placeholder)
        self.setFixedHeight(height)
        self.setTabChangesFocus(True)

    def text(self) -> str:
        return self.toPlainText()


class CodeBlock(QPlainTextEdit):
    def __init__(self, code: str, max_lines: int = 10, parent=None):
        super().__init__(code, parent)
        self.setProperty("t9", "code")
        self.setReadOnly(True)
        self.setLineWrapMode(QPlainTextEdit.LineWrapMode.WidgetWidth)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self._max = max_lines

    def resizeEvent(self, e) -> None:
        super().resizeEvent(e)
        lh = self.fontMetrics().lineSpacing()
        block, lines = self.document().begin(), 0
        while block.isValid():                              # count wrapped lines
            lines += max(1, block.layout().lineCount())
            block = block.next()
        self.setFixedHeight(int(min(self._max, lines) * lh + 2 * self.frameWidth() + 18))
