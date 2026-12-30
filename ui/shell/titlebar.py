"""
Custom title bar: sidebar toggle, logo, back/forward, breadcrumb, window
controls. Drag to move, double-click to maximise.
"""
from __future__ import annotations

from typing import Callable

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHBoxLayout, QWidget

from central.config import UI
from ui.components.button import IconButton
from ui.components.icon_label import IconLabel
from ui.components.layout import Divider, clear_layout, text
from ui.components.logo import Logo
from ui.theme.tokens import SPACE

HEIGHT = 48


class TitleBar(QWidget):
    def __init__(self, on_toggle_sidebar: Callable, on_back: Callable, on_forward: Callable,
                 on_offline_click: Callable, parent=None):
        super().__init__(parent)
        self.setProperty("t9", "titlebar")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.setFixedHeight(HEIGHT)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(SPACE["md"], 0, 0, 0)
        lay.setSpacing(SPACE["sm"])

        self.brand = QWidget()
        b = QHBoxLayout(self.brand)
        b.setContentsMargins(0, 0, 0, 0)
        b.setSpacing(SPACE["xs"])
        b.addWidget(IconButton("panel-left", "Toggle sidebar", on_toggle_sidebar, size="sm"))
        b.addSpacing(SPACE["xs"])
        b.addWidget(Logo(30))
        b.addSpacing(SPACE["sm"])
        self.btn_back = IconButton("arrow-left", "Back  (Alt+←)", on_back, size="sm")
        self.btn_fwd = IconButton("arrow-right", "Forward  (Alt+→)", on_forward, size="sm")
        b.addWidget(self.btn_back)
        b.addWidget(self.btn_fwd)
        b.addStretch(1)
        # brand + rule: the rule continues the sidebar's divider up through the title bar
        side = QHBoxLayout()
        side.setSpacing(0)
        side.addWidget(self.brand)
        self.rule = Divider(vertical=True)
        side.addWidget(self.rule)
        lay.addLayout(side)

        self.crumbs = QHBoxLayout()
        self.crumbs.setSpacing(SPACE["sm"])
        lay.addSpacing(SPACE["xs"])               # + the layout gap: the page's breadcrumb sits close to the line
        lay.addLayout(self.crumbs)
        lay.addStretch(1)

        self.offline_btn = IconButton("wifi-off", "No internet connection", on_offline_click, variant="alert")
        lay.addWidget(self.offline_btn)
        lay.addSpacing(SPACE["sm"])
        self.offline_btn.setVisible(False)                 # parented first, then hidden

        self.btn_min = IconButton("minus", "Minimise", lambda: self.window().showMinimized())
        self.btn_max = IconButton("square", "Maximise", self._toggle_max)
        self.btn_close = IconButton("x", "Close", lambda: self.window().close(), hover_tone="on_err")
        for btn in (self.btn_min, self.btn_max, self.btn_close):
            btn.setProperty("chrome", "close" if btn is self.btn_close else "true")
            btn.setFixedSize(46, HEIGHT)
            lay.addWidget(btn)
        self.set_brand_visible(True)
        self.set_nav(False, False)

    def set_brand_visible(self, sidebar_open: bool) -> None:
        """With the sidebar open the brand spans its width; closed, it hugs its content."""
        self.rule.setVisible(sidebar_open)
        if sidebar_open:
            self.brand.setFixedWidth(UI["sidebar_width"] - SPACE["md"])
        else:
            self.brand.setFixedWidth(self.brand.layout().sizeHint().width())

    def set_offline(self, offline: bool) -> None:
        self.offline_btn.setVisible(offline)

    def set_nav(self, can_back: bool, can_forward: bool) -> None:
        self.btn_back.setEnabled(can_back)
        self.btn_fwd.setEnabled(can_forward)

    def set_crumbs(self, parts: list[tuple[str | None, str]]) -> None:
        """parts: [(icon or None, label), …]; the last one is emphasised."""
        clear_layout(self.crumbs)
        for i, (icon, label) in enumerate(parts):
            if i:
                self.crumbs.addWidget(text("/", "faint"))
            last = i == len(parts) - 1
            self.crumbs.addWidget(IconLabel(label, icon, 15, "text" if last else "text_2",
                                            role="strong" if last else "body"))

    def _toggle_max(self) -> None:
        w = self.window()
        w.showNormal() if w.isMaximized() else w.showMaximized()

    def sync_max_icon(self) -> None:
        self.btn_max.set_icon("copy" if self.window().isMaximized() else "square")

    def mousePressEvent(self, e) -> None:
        if e.button() == Qt.MouseButton.LeftButton and self.window().windowHandle():
            self.window().windowHandle().startSystemMove()
        super().mousePressEvent(e)

    def mouseDoubleClickEvent(self, e) -> None:
        if e.button() == Qt.MouseButton.LeftButton:
            self._toggle_max()
        super().mouseDoubleClickEvent(e)
