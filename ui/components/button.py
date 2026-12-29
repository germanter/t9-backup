"""
The one button. Variants: primary · secondary · ghost · danger · danger-solid.
Content is an IconLabel (same gap as every other icon+text in the app); the
button only owns background, padding and state → tone.
"""
from __future__ import annotations

from typing import Callable

from PySide6.QtCore import QEvent, QSize, Qt
from PySide6.QtWidgets import QHBoxLayout, QPushButton

from ui.components.icon_label import IconLabel
from ui.theme.tokens import CONTROL, SPACE

# variant -> (normal, hover, disabled) tones for (text, icon)
_TEXT = {
    "primary": ("invert_text", "invert_text", "text_3"),
    "secondary": ("text", "text", "text_3"),
    "ghost": ("text_2", "text", "text_4"),
    "danger": ("err", "err", "text_3"),
    "danger-solid": ("on_err", "on_err", "text_3"),
    "alert": ("err", "err", "text_3"),
}
_ICON = {
    "primary": ("invert_text", "invert_text", "text_3"),
    "secondary": ("text_2", "text", "text_3"),
    "ghost": ("text_2", "text", "text_4"),
    "danger": ("err", "err", "text_3"),
    "danger-solid": ("on_err", "on_err", "text_3"),
    "alert": ("err", "err", "text_3"),
}
PAD = {"md": SPACE["md"] + 2, "sm": SPACE["sm"] + 2}


class Button(QPushButton):
    def __init__(self, text: str = "", icon: str | None = None, variant: str = "secondary",
                 size: str = "md", on_click: Callable | None = None, tooltip: str = "",
                 icon_right: bool = False, hover_tone: str | None = None, parent=None):
        super().__init__(parent)
        self._variant, self._size, self._hover = variant, size, False
        self._hover_tone = hover_tone
        self._square = bool(icon and not text)
        self.setProperty("t9", "button")
        self.setProperty("variant", variant)
        self.setProperty("size", size)
        self.setProperty("square", self._square)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        if tooltip:
            self.setToolTip(tooltip)
        if on_click:
            self.clicked.connect(lambda _=False: on_click())

        isz = CONTROL["icon_sm"] if size == "sm" else CONTROL["icon"]
        self.content = IconLabel(text, icon, isz, role="button-sm" if size == "sm" else "button",
                                 icon_right=icon_right)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addStretch(1)
        lay.addWidget(self.content)
        lay.addStretch(1)
        self._paint()

    # ── state → tone ─────────────────────────────────────────────────────────
    def _paint(self) -> None:
        if not hasattr(self, "content"):                 # property events fire during __init__
            return
        lit = self._hover or bool(self.property("checked_look"))      # hovered, or marks the current page
        i = 2 if not self.isEnabled() else (1 if lit else 0)
        text_t = _TEXT.get(self._variant, _TEXT["secondary"])[i]
        icon_t = _ICON.get(self._variant, _ICON["secondary"])[i]
        if self._hover and self.isEnabled() and self._hover_tone:
            text_t = icon_t = self._hover_tone
        self.content.set_tone(text_t, icon_t)

    def event(self, e) -> bool:
        t = e.type()
        if t in (QEvent.Type.Enter, QEvent.Type.Leave):
            self._hover = t == QEvent.Type.Enter
            self._paint()
        elif t in (QEvent.Type.EnabledChange, QEvent.Type.DynamicPropertyChange):
            self._paint()
        return super().event(e)

    # ── text / icon API (QPushButton's own text is never used) ──────────────
    def text(self) -> str:
        return self.content.text()

    def setText(self, text: str) -> None:
        self.content.set_text(text)
        self.updateGeometry()

    def set_icon(self, name: str | None) -> None:
        self.content.set_icon(name)
        self.updateGeometry()

    def sizeHint(self) -> QSize:
        h = CONTROL["h_sm"] if self._size == "sm" else CONTROL["h"]
        if self._square:
            return QSize(h, h)
        return QSize(self.content.sizeHint().width() + 2 * PAD[self._size], h)

    def minimumSizeHint(self) -> QSize:
        return self.sizeHint()


class IconButton(Button):
    def __init__(self, icon: str, tooltip: str = "", on_click: Callable | None = None,
                 variant: str = "ghost", size: str = "md", hover_tone: str | None = None, parent=None):
        super().__init__("", icon, variant, size, on_click, tooltip, hover_tone=hover_tone, parent=parent)
