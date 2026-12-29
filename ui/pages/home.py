"""
Home: the empty state and the entry point for new items - one tile per
enabled engine (straight from the registry, nothing hardcoded).
"""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QGridLayout, QWidget

from core import backups
from shared import fmt
from ui.components.layout import Notice, Scroll, hbox, text, vbox
from ui.components.tile import Tile
from ui.theme.tokens import SPACE


class HomePage(QWidget):
    def __init__(self, win, parent=None):
        super().__init__(parent)
        self.win = win
        self.ctx = win.ctx
        self.setProperty("t9", "page")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.scroll = Scroll(max_width=820, pad=(40, 0, 40, 40))
        self.setLayout(vbox(self.scroll))
        self.refresh()

    def refresh(self) -> None:
        self.scroll.clear()
        items = self.ctx.items.list()
        self.scroll.add(110)
        self.scroll.add(text("What should we back up?", "display", align=Qt.AlignmentFlag.AlignCenter))
        n = len(items)
        sub = (f"{fmt.count(n, 'item')} configured · pick one on the left, or add another"
               if n else "Pick an engine to add your first item")
        self.scroll.add(text(sub, "muted", align=Qt.AlignmentFlag.AlignCenter))
        self.scroll.add(SPACE["xl"])

        grid = QGridLayout()
        grid.setSpacing(SPACE["md"])
        for i, feat in enumerate(self.ctx.registry.enabled()):
            tile = Tile(feat.name, feat.description, feat.icon, [p.name for p in feat.presets],
                        on_click=lambda f=feat.id: self.win.add_item(f))
            grid.addWidget(tile, i // 2, i % 2)
        self.scroll.add(grid)

        if self.ctx.registry.failed:
            for fid, err in self.ctx.registry.failed.items():
                self.scroll.add(Notice(f"Engine '{fid}' failed to load: {err}", "err"))

        if items:
            total, count = 0, 0
            for it in items:
                bs = backups.list_for(self.ctx.items.backups_dir(it.id), it.id)
                count += len(bs)
                total += sum(b.size for b in bs)
            self.scroll.add(SPACE["md"])
            self.scroll.add(hbox("stretch", text(f"{fmt.count(count, 'backup')} · {fmt.size(total)} on disk", "faint"), "stretch"))
