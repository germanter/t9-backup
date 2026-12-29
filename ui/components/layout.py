"""
Layout primitives: text with a role, stacks, cards, dividers, notices.
Pages compose these instead of styling widgets themselves.
"""
from __future__ import annotations

from PySide6.QtCore import QEvent, Qt
from PySide6.QtWidgets import QBoxLayout, QFrame, QHBoxLayout, QLabel, QSizePolicy, QVBoxLayout, QWidget

from ui.components.icon import Icon
from ui.theme.tokens import SCROLLBAR, SPACE


def mark(widget: QWidget, t9: str, **props) -> QWidget:
    widget.setProperty("t9", t9)
    for k, v in props.items():
        widget.setProperty(k, v)
    return widget


def repolish(widget: QWidget) -> None:
    widget.style().unpolish(widget)
    widget.style().polish(widget)
    widget.update()


def set_prop(widget: QWidget, key: str, value) -> None:
    if widget.property(key) != value:
        widget.setProperty(key, value)
        repolish(widget)
        for child in widget.findChildren(QWidget):
            repolish(child)


class ElidedLabel(QLabel):
    """Single-line label that ends in … instead of being clipped."""

    def __init__(self, value: str = "", role: str = "body", parent=None):
        super().__init__(value, parent)
        self._full = value
        self.setProperty("role", role)
        self.setTextFormat(Qt.TextFormat.PlainText)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.setMinimumWidth(10)

    def setText(self, value: str) -> None:
        self._full = value
        self.setToolTip(value)
        self._elide()

    def full_text(self) -> str:
        return self._full

    def _elide(self) -> None:
        shown = self.fontMetrics().elidedText(self._full, Qt.TextElideMode.ElideRight, max(10, self.width()))
        super().setText(shown)
        self.setToolTip(self._full if shown != self._full else "")

    def resizeEvent(self, e) -> None:
        self._elide()
        super().resizeEvent(e)

    def changeEvent(self, e) -> None:
        super().changeEvent(e)
        if e.type() in (QEvent.Type.FontChange, QEvent.Type.StyleChange):
            self._elide()


def text(value: str = "", role: str = "body", wrap: bool = False, select: bool = False,
         align: Qt.AlignmentFlag | None = None) -> QLabel:
    lbl = QLabel(value)
    lbl.setProperty("role", role)
    lbl.setWordWrap(wrap)
    if select:
        lbl.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
    if align is not None:
        lbl.setAlignment(align)
    return lbl


def _fill(layout: QBoxLayout, items) -> None:
    for it in items:
        if it is None:
            continue
        if it == "stretch":
            layout.addStretch(1)
        elif isinstance(it, int):
            layout.addSpacing(it)
        elif isinstance(it, QWidget):
            layout.addWidget(it)
        else:
            layout.addLayout(it)


def hbox(*items, spacing: str = "sm", margins: tuple = (0, 0, 0, 0), align=None) -> QHBoxLayout:
    lay = QHBoxLayout()
    lay.setSpacing(SPACE[spacing])
    lay.setContentsMargins(*margins)
    if align is not None:
        lay.setAlignment(align)
    _fill(lay, items)
    return lay


def vbox(*items, spacing: str = "sm", margins: tuple = (0, 0, 0, 0), align=None) -> QVBoxLayout:
    lay = QVBoxLayout()
    lay.setSpacing(SPACE[spacing])
    lay.setContentsMargins(*margins)
    if align is not None:
        lay.setAlignment(align)
    _fill(lay, items)
    return lay


def widget(layout, t9: str | None = None) -> QWidget:
    w = QWidget()
    if t9:
        w.setProperty("t9", t9)
    w.setLayout(layout)
    return w


class Card(QFrame):
    def __init__(self, *items, pad: str = "lg", spacing: str = "md", flat: bool = False):
        super().__init__()
        mark(self, "card", flat=flat)
        p = SPACE[pad]
        self.body = vbox(*items, spacing=spacing, margins=(p, p, p, p))
        self.setLayout(self.body)

    def add(self, *items) -> None:
        _fill(self.body, items)


class Divider(QFrame):
    def __init__(self, vertical: bool = False):
        super().__init__()
        mark(self, "divider")
        if vertical:
            self.setFixedWidth(1)
            self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Expanding)
        else:
            self.setFixedHeight(1)
            self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)


class Notice(QFrame):
    """Inline callout: hint / warning / error / success."""

    ICONS = {"info": "info", "warn": "triangle-alert", "err": "circle-x", "ok": "circle-check"}
    TONES = {"info": "text_2", "warn": "warn", "err": "err", "ok": "ok"}

    def __init__(self, message: str, tone: str = "info", icon: str | None = None):
        super().__init__()
        mark(self, "notice", tone=tone)
        self._icon = Icon(icon or self.ICONS[tone], 16, self.TONES[tone])
        self._text = text(message, "muted" if tone == "info" else "body", wrap=True, select=True)
        lay = hbox(spacing="gap", margins=(SPACE["md"], SPACE["sm"] + 2, SPACE["md"], SPACE["sm"] + 2))
        lay.addWidget(self._icon, 0, Qt.AlignmentFlag.AlignTop)
        lay.addWidget(self._text, 1)
        self.setLayout(lay)

    def set(self, message: str, tone: str | None = None) -> None:
        self._text.setText(message)
        if tone:
            set_prop(self, "tone", tone)
            self._icon.set_name(self.ICONS[tone])
            self._icon.set_tone(self.TONES[tone])


class Column(QWidget):
    """
    A non-scrolling, centred, width-capped column that lines up exactly with a
    Scroll below it (it pads for the scrollbar gutter the Scroll reserves).
    """

    def __init__(self, max_width: int | None = 880, pad: tuple = (40, 32, 40, 0), spacing: str = "xl"):
        super().__init__()
        self.column = vbox(spacing=spacing)
        col = QWidget()
        col.setLayout(self.column)
        if max_width:
            col.setMaximumWidth(max_width)
        left, top, right, bottom = pad
        outer = hbox(margins=(left, top, right + SCROLLBAR, bottom))
        outer.addStretch(1)
        outer.addWidget(col, 100)
        outer.addStretch(1)
        self.setLayout(outer)

    def add(self, *items) -> None:
        _fill(self.column, items)


def scroll_area():
    """
    A vertical scroll area whose scrollbar gutter is always reserved, so
    content never jumps sideways when the bar appears or disappears. With
    nothing to scroll the bar is invisible (see qss: :disabled).
    """
    from PySide6.QtWidgets import QScrollArea
    area = QScrollArea()
    area.setWidgetResizable(True)
    area.setFrameShape(QFrame.Shape.NoFrame)
    area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    area.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOn)
    return area


class Scroll(QWidget):
    """Vertical scroll container with a padded, width-capped column."""

    def __init__(self, max_width: int | None = 880, pad: tuple = (40, 32, 40, 40), spacing: str = "xl"):
        super().__init__()
        self.area = scroll_area()
        inner = QWidget()
        self.column = vbox(spacing=spacing)
        col = QWidget()
        col.setLayout(self.column)
        if max_width:
            col.setMaximumWidth(max_width)
        outer = hbox(margins=pad)
        outer.addStretch(1)
        outer.addWidget(col, 100)
        outer.addStretch(1)
        wrap = vbox(outer, "stretch")
        inner.setLayout(wrap)
        self.area.setWidget(inner)
        self.setLayout(vbox(self.area))

    def add(self, *items) -> None:
        _fill(self.column, items)

    def clear(self) -> None:
        _drop_layout(self.column)


def _drop_layout(lay) -> None:
    while lay.count():
        it = lay.takeAt(0)
        if it.widget():
            w = it.widget()
            w.hide()
            w.setParent(None)
            w.deleteLater()
        elif it.layout():
            _drop_layout(it.layout())


def clear_layout(lay) -> None:
    _drop_layout(lay)
