"""
Icon + text, side by side. The ONLY way T9 puts an icon next to a word:
buttons, dropdown triggers, menu options, breadcrumbs, headings and toasts
all use this, so the gap (CONTROL["gap"]) and alignment are identical
everywhere.

`tone` colours the icon and the text together (a palette key); `role` sets
the text style (body, h1, caption …).
"""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHBoxLayout, QLabel, QSizePolicy, QWidget

from ui.components.icon import Icon
from ui.components.layout import ElidedLabel, repolish
from ui.theme.tokens import CONTROL


class IconLabel(QWidget):
    def __init__(self, text: str = "", icon: str | None = None, size: int = 16, tone: str | None = None,
                 role: str = "body", icon_tone: str | None = None, elide: bool = False,
                 icon_right: bool = False, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(CONTROL["gap"])
        self._icon_tone = icon_tone
        self.icon = Icon(icon or "circle", size, icon_tone or tone or "text_2", parent=self)
        self.icon.setVisible(bool(icon))
        self.label: QLabel = ElidedLabel(text, role, parent=self) if elide else QLabel(text, self)
        self.label.setProperty("role", role)
        self.label.setTextFormat(Qt.TextFormat.PlainText)
        if tone:
            self.label.setProperty("fg", tone)
        self.label.setVisible(bool(text))
        self.label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        if elide:
            self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        items = (self.label, self.icon) if icon_right else (self.icon, self.label)
        for w in items:
            lay.addWidget(w, 0 if w is self.icon else 1 if elide else 0, Qt.AlignmentFlag.AlignVCenter)

    def text(self) -> str:
        return self.label.full_text() if isinstance(self.label, ElidedLabel) else self.label.text()

    def set_text(self, text: str) -> None:
        self.label.setText(text)
        self.label.setVisible(bool(text))
        self.updateGeometry()

    def set_icon(self, name: str | None) -> None:
        self.icon.setVisible(bool(name))
        if name:
            self.icon.set_name(name)
        self.updateGeometry()

    def set_tone(self, tone: str, icon_tone: str | None = None) -> None:
        """Colour of text (and icon, unless icon_tone is given)."""
        self.icon.set_tone(icon_tone or self._icon_tone or tone)
        if self.label.property("fg") != tone:
            self.label.setProperty("fg", tone)
            repolish(self.label)

    def set_role(self, role: str) -> None:
        if self.label.property("role") != role:
            self.label.setProperty("role", role)
            repolish(self.label)
