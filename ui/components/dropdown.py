"""
The one dropdown.

    Dropdown(items, value=None, on_change=fn)                    → select mode
    Dropdown(items, mode="menu", label="Export", icon="download") → action menu

items: DropdownItem objects or tuples (value, label[, icon[, description]]).
DropdownItem(kind="header") makes a section label; DropdownItem(kind="separator") a rule.
Search appears automatically above `search_threshold` options (or force with searchable=True).
Keyboard: ↑ ↓ Enter Esc; typing filters when searchable.
"""
from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Any, Callable, Iterable

from PySide6.QtCore import QEvent, QPoint, QSize, Qt, Signal
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (QApplication, QFrame, QHBoxLayout, QPushButton, QScrollArea, QSizePolicy,
                               QVBoxLayout, QWidget)

from ui.components.icon import Icon
from ui.components.icon_label import IconLabel
from ui.components.input import TextInput
from ui.components.layout import Divider, set_prop, text
from ui.theme.manager import theme
from ui.theme.tokens import CONTROL, SPACE


@dataclass
class DropdownItem:
    value: Any = None
    label: str = ""
    icon: str | None = None
    description: str = ""
    kind: str = "option"          # option | header | separator
    disabled: bool = False
    tone: str | None = None       # e.g. "err" for destructive menu entries

    @classmethod
    def of(cls, x) -> "DropdownItem":
        if isinstance(x, DropdownItem):
            return x
        x = tuple(x)
        return cls(*x[:4]) if len(x) >= 2 else cls(x[0], str(x[0]))


class _Option(QFrame):
    picked = Signal(object)
    hovered = Signal(object)

    def __init__(self, item: DropdownItem, checked: bool, show_check: bool):
        super().__init__()
        self.item = item
        self.setProperty("t9", "option")
        self.setProperty("kind", item.kind)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        lay = QHBoxLayout(self)
        if item.kind == "header":
            lay.setContentsMargins(SPACE["sm"], SPACE["sm"], SPACE["sm"], SPACE["xxs"])
            lay.addWidget(text(item.label.upper(), "caption"))
            return
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        lay.setContentsMargins(SPACE["sm"], SPACE["sm"] - 1, SPACE["sm"], SPACE["sm"] - 1)
        lay.setSpacing(CONTROL["gap"])
        text_tone = item.tone or ("text_3" if item.disabled else "text")
        icon_tone = item.tone or ("text_3" if item.disabled else "text_2")
        col = QVBoxLayout()
        col.setSpacing(1)
        col.addWidget(IconLabel(item.label, item.icon, 16, text_tone, icon_tone=icon_tone))
        if item.description:
            desc = text(item.description, "faint", wrap=True)
            if item.icon:                      # align with the label, not the icon
                desc.setContentsMargins(16 + CONTROL["gap"], 0, 0, 0)
            col.addWidget(desc)
        lay.addLayout(col, 1)
        if show_check:
            chk = Icon("check", 15, "text", parent=self)
            chk.setVisible(checked)
            lay.addWidget(chk, 0, Qt.AlignmentFlag.AlignTop)

    def set_hover(self, on: bool) -> None:
        set_prop(self, "hover", on)

    def enterEvent(self, e) -> None:
        if self.item.kind == "option" and not self.item.disabled:
            self.hovered.emit(self)
        super().enterEvent(e)

    def mousePressEvent(self, e) -> None:
        e.accept()                             # keep the press inside the popup

    def mouseReleaseEvent(self, e) -> None:
        if (e.button() == Qt.MouseButton.LeftButton and self.item.kind == "option"
                and not self.item.disabled and self.rect().contains(e.position().toPoint())):
            self.picked.emit(self.item)
        e.accept()


class _Popup(QFrame):
    picked = Signal(object)
    closed = Signal()

    def __init__(self, owner: QWidget, items: list[DropdownItem], value, show_check: bool, searchable: bool,
                 width: int):
        super().__init__(owner.window(), Qt.WindowType.Popup | Qt.WindowType.FramelessWindowHint
                         | Qt.WindowType.NoDropShadowWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        # the click that closes the popup (e.g. on its own trigger) must not be replayed and reopen it
        self.setAttribute(Qt.WidgetAttribute.WA_NoMouseReplay)
        # leaving the app closes the popup instead of leaving it waiting (Windows flashes the taskbar)
        QGuiApplication.instance().applicationStateChanged.connect(self._app_state)
        self._items, self._value, self._check = items, value, show_check
        self._options: list[_Option] = []
        self._hover: int = -1

        self.card = QFrame()
        self.card.setProperty("t9", "popup")
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(self.card)
        lay = QVBoxLayout(self.card)
        lay.setContentsMargins(SPACE["xs"], SPACE["xs"], SPACE["xs"], SPACE["xs"])
        lay.setSpacing(SPACE["xs"])

        self.search = None
        if searchable:
            self.search = TextInput(placeholder="Search…", icon="search", bare=True,
                                    on_change=self._filter)
            self.search.installEventFilter(self)
            box = QHBoxLayout()
            box.setContentsMargins(SPACE["xs"], 0, SPACE["xs"], 0)
            box.addWidget(self.search)
            lay.addLayout(box)
            lay.addWidget(Divider())

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        inner = QWidget()
        self.list = QVBoxLayout(inner)
        self.list.setContentsMargins(0, 0, 0, 0)
        self.list.setSpacing(1)
        self.scroll.setWidget(inner)
        lay.addWidget(self.scroll)
        self.empty = text("No matches", "faint", align=Qt.AlignmentFlag.AlignCenter)
        self.empty.setMinimumHeight(36)
        lay.addWidget(self.empty)
        self._build(items)
        self.setFixedWidth(width)

    def _build(self, items: list[DropdownItem]) -> None:
        while self.list.count():
            w = self.list.takeAt(0).widget()
            if w:
                w.deleteLater()
        self._options = []
        self._hover = -1
        for it in items:
            if it.kind == "separator":
                self.list.addWidget(Divider())
                continue
            row = _Option(it, it.value == self._value, self._check)
            row.picked.connect(self.picked.emit)
            row.hovered.connect(self._hover_to)
            self.list.addWidget(row)
            if it.kind == "option":
                self._options.append(row)
        self.list.addStretch(1)
        has = bool(self._options)
        self.empty.setVisible(not has)
        self.scroll.setVisible(has)
        cur = next((i for i, o in enumerate(self._options) if o.item.value == self._value), 0 if has else -1)
        self._set_hover(cur)
        self._fit()

    MAX_H = 380

    def _fit(self) -> None:
        inner = self.scroll.widget()
        inner.adjustSize()
        h = inner.layout().sizeHint().height()
        self.scroll.setFixedHeight(min(max(h, 1), self.MAX_H))
        self.adjustSize()

    def _filter(self, q: str) -> None:
        q = q.strip().lower()
        if not q:
            self._build(self._items)
            return
        hits = [it for it in self._items if it.kind == "option"
                and (q in it.label.lower() or q in it.description.lower() or q in str(it.value).lower())]
        self._build(hits)

    def _hover_to(self, opt: _Option) -> None:
        if opt in self._options:
            self._set_hover(self._options.index(opt))

    def _set_hover(self, idx: int) -> None:
        if 0 <= self._hover < len(self._options):
            self._options[self._hover].set_hover(False)
        self._hover = idx
        if 0 <= idx < len(self._options):
            self._options[idx].set_hover(True)
            self.scroll.ensureWidgetVisible(self._options[idx], 0, 4)

    def _step(self, d: int) -> None:
        n = len(self._options)
        if not n:
            return
        i = self._hover
        for _ in range(n):
            i = (i + d) % n
            if not self._options[i].item.disabled:
                break
        self._set_hover(i)

    def keyPressEvent(self, e) -> None:
        k = e.key()
        if k in (Qt.Key.Key_Down, Qt.Key.Key_Tab):
            self._step(1)
        elif k in (Qt.Key.Key_Up, Qt.Key.Key_Backtab):
            self._step(-1)
        elif k in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            if 0 <= self._hover < len(self._options):
                self.picked.emit(self._options[self._hover].item)
        elif k == Qt.Key.Key_Escape:
            self.close()
        elif self.search and e.text().strip():
            self.search.setFocus()
            self.search.setText(self.search.text() + e.text())
        else:
            super().keyPressEvent(e)

    def eventFilter(self, obj, e) -> bool:
        if obj is self.search and e.type() == QEvent.Type.KeyPress and e.key() in (
                Qt.Key.Key_Down, Qt.Key.Key_Up, Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Escape):
            self.keyPressEvent(e)
            return True
        return super().eventFilter(obj, e)

    def _app_state(self, state) -> None:
        if state != Qt.ApplicationState.ApplicationActive and self.isVisible():
            self.close()

    def closeEvent(self, e) -> None:
        try:
            QGuiApplication.instance().applicationStateChanged.disconnect(self._app_state)
        except (RuntimeError, TypeError):
            pass
        self.closed.emit()
        super().closeEvent(e)


class Dropdown(QWidget):
    changed = Signal(object)
    closed = Signal()                 # its list closed (picked or dismissed)

    def __init__(self, items: Iterable = (), value: Any = None, on_change: Callable[[Any], None] | None = None,
                 placeholder: str = "Select…", icon: str | None = None, mode: str = "select",
                 label: str = "", searchable: bool | None = None, search_threshold: int = 8,
                 variant: str = "secondary", size: str = "md", width: int | None = None,
                 popup_width: int | None = None, align: str = "left", tooltip: str = "",
                 chevron: bool = True, parent=None):
        super().__init__(parent)
        self._items = [DropdownItem.of(x) for x in items]
        self._value = value
        self._mode, self._label, self._placeholder, self._icon = mode, label, placeholder, icon
        self._searchable, self._threshold = searchable, search_threshold
        self._popup_width, self._align = popup_width, align
        self._popup: _Popup | None = None
        self._closed_at = 0.0

        self.button = QPushButton()
        self.button.setProperty("t9", "dropdown")
        self.button.setProperty("variant", variant)
        self.button.setProperty("size", size)
        self.button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.button.clicked.connect(self.open)
        if tooltip:
            self.button.setToolTip(tooltip)
        inner = QHBoxLayout(self.button)
        inner.setContentsMargins(SPACE["md"] if size == "md" else SPACE["sm"] + 2, 0, SPACE["sm"], 0)
        inner.setSpacing(CONTROL["gap"])
        isz = CONTROL["icon_sm"] if size == "sm" else CONTROL["icon"]
        self.content = IconLabel("", icon, isz, "text", role="button-sm" if size == "sm" else "body",
                                 icon_tone="text_2", elide=mode == "select")
        self._chev = Icon("chevron-down", 14, "text_3", parent=self.button)   # parented before setVisible
        self._chev.setVisible(chevron)
        inner.addWidget(self.content, 1)
        inner.addWidget(self._chev)
        if not chevron and not label:                 # icon-only trigger (e.g. ⋯): centre the icon
            inner.setContentsMargins(0, 0, 0, 0)
            inner.setStretch(0, 0)
            inner.insertStretch(0, 1)
            inner.addStretch(1)

        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(self.button)
        if width:
            self.setFixedWidth(width)
        elif mode == "menu":
            self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        if on_change:
            self.changed.connect(on_change)
        self._sync()

    # ── public API ───────────────────────────────────────────────────────────
    def value(self):
        return self._value

    def set_value(self, value, emit: bool = False) -> None:
        self._value = value
        self._sync()
        if emit:
            self.changed.emit(value)

    def set_items(self, items: Iterable, value: Any = ...) -> None:
        self._items = [DropdownItem.of(x) for x in items]
        if value is not ...:
            self._value = value
        self._sync()

    def set_label(self, label: str) -> None:
        self._label = label
        self._sync()

    def setEnabled(self, on: bool) -> None:
        self.button.setEnabled(on)
        self._sync()

    # ── internals ────────────────────────────────────────────────────────────
    def _current(self) -> DropdownItem | None:
        return next((i for i in self._items if i.kind == "option" and i.value == self._value), None)

    def _sync(self) -> None:
        on = self.button.isEnabled()
        if self._mode == "menu":
            self.content.set_text(self._label)
            self.content.set_icon(self._icon)
            self.content.set_tone("text" if on else "text_3", "text_2" if on else "text_3")
            self.updateGeometry()
            return
        cur = self._current()
        self.content.set_text(cur.label if cur else self._placeholder)
        self.content.set_icon((cur.icon if cur and cur.icon else None) or self._icon)
        self.content.set_tone("text" if (cur and on) else "text_3", "text_2" if on else "text_3")

    REOPEN_GUARD_S = 0.3

    def open(self) -> None:
        """Opens the list; a click on the trigger while it is open just closes it."""
        if self._popup is not None:
            self._popup.close()
            return
        if time.monotonic() - self._closed_at < self.REOPEN_GUARD_S and self.button.underMouse():
            return                                  # this click is the one that just closed it
        options = [i for i in self._items if i.kind == "option"]
        if not options and not self._items:
            return
        auto = self._mode == "select" and len(options) > self._threshold     # menus are short lists of actions
        searchable = self._searchable if self._searchable is not None else auto
        width = max(self._popup_width or 0, self.width(), 200)
        self._popup = _Popup(self, self._items, self._value, self._mode == "select", searchable, width)
        self._popup.picked.connect(self._picked)
        self._popup.closed.connect(self._closed)
        set_prop(self.button, "open", True)
        self._popup.adjustSize()
        self._place(self._popup)
        self._popup.show()
        if self._popup.search:
            self._popup.search.setFocus()
        else:
            self._popup.setFocus()

    def _place(self, popup: QWidget) -> None:
        g = self.mapToGlobal(QPoint(0, self.height() + 4))
        if self._align == "right":
            g.setX(self.mapToGlobal(QPoint(self.width(), 0)).x() - popup.width())
        screen = QApplication.screenAt(g) or QApplication.primaryScreen()
        avail = screen.availableGeometry()
        if g.y() + popup.height() > avail.bottom():
            g.setY(self.mapToGlobal(QPoint(0, 0)).y() - popup.height() - 4)
        g.setX(max(avail.left() + 4, min(g.x(), avail.right() - popup.width() - 4)))
        popup.move(g)

    def _picked(self, item: DropdownItem) -> None:
        if self._popup:
            self._popup.close()
        if self._mode == "select":
            if item.value == self._value:
                return
            self._value = item.value
            self._sync()
        self.changed.emit(item.value)

    def _closed(self) -> None:
        self._popup = None
        self._closed_at = time.monotonic()
        set_prop(self.button, "open", False)
        self.closed.emit()

    def sizeHint(self) -> QSize:
        m = self.button.layout().contentsMargins()
        h = CONTROL["h_sm"] if self.button.property("size") == "sm" else CONTROL["h"]
        txt = self.content.text()
        label = self.content.label
        label.ensurePolished()                         # measure with the stylesheet font, not the default
        parts = []
        if not self.content.icon.isHidden():           # isVisible() is False before the window is shown
            parts.append(self.content.icon.width())
        if txt:
            parts.append(label.fontMetrics().horizontalAdvance(txt) + 1)
        if not self._chev.isHidden():
            parts.append(self._chev.width())
        w = m.left() + sum(parts) + CONTROL["gap"] * max(0, len(parts) - 1) + m.right() + 2
        if self._mode == "menu" and not txt and self._chev.isHidden():
            return QSize(h, h)                        # square icon button
        return QSize(w if self._mode == "menu" else max(160, w), h)
