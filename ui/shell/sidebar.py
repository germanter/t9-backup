"""
Left sidebar: search, item list (grouped by engine), bottom actions.
Mirrors the T3 thread list: name, target, relative time, status.
"""
from __future__ import annotations

from typing import Callable

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QVBoxLayout, QWidget

from central.config import UI, version_str
from core.items import Item, ItemStore
from shared import fmt
from ui.components.badge import Badge, StatusDot
from ui.components.button import IconButton
from ui.components.icon import Icon
from ui.components.icon_label import IconLabel
from ui.actions import open_path
from ui.components.dropdown import Dropdown, DropdownItem
from ui.components.input import TextInput
from ui.components.layout import clear_layout, hbox, scroll_area, set_prop, text
from ui.components.list_row import ListRow
from ui.theme.manager import theme
from ui.theme.tokens import SCROLLBAR, SPACE

LAST_EVENT_TONE = {"backup_ok": "ok", "backup_failed": "err", "backup_cancelled": "warn"}


class Sidebar(QWidget):
    def __init__(self, win, parent=None):
        super().__init__(parent)
        self.win = win
        self.ctx = win.ctx
        self.setProperty("t9", "sidebar")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.setFixedWidth(UI["sidebar_width"])
        self._rows: dict[str, ListRow] = {}
        self._dots: dict[str, StatusDot] = {}
        self._selected: str | None = None

        lay = QVBoxLayout(self)
        # right: the list's scrollbar gutter is the margin there, so nothing more is added
        lay.setContentsMargins(SPACE["md"], SPACE["xs"], SPACE["xs"], SPACE["md"])
        lay.setSpacing(SPACE["sm"])

        self.search = TextInput(placeholder="Search", icon="search", bare=True, on_change=lambda _: self.refresh())
        lay.addLayout(hbox(self.search,
                           IconButton("square-pen", "New item", win.go_home, size="sm"),
                           spacing="xs", margins=(0, 0, SCROLLBAR, 0)))       # right edge = the rows' right edge

        self.scroll = scroll_area()
        inner = QWidget()
        self.list = QVBoxLayout(inner)
        self.list.setContentsMargins(0, SPACE["xs"], 0, 0)
        self.list.setSpacing(2)
        self.scroll.setWidget(inner)
        lay.addWidget(self.scroll, 1)

        self.nav = {
            "home": IconButton("house", "Home", win.go_home, size="sm"),
            "settings": IconButton("settings", "Settings", win.go_settings, size="sm"),
            "tools": IconButton("wrench", "Tools", win.go_tools, size="sm"),
        }
        self.theme_btn = IconButton("moon", "Theme", self._cycle_theme, size="sm")
        lay.addLayout(hbox(
            *self.nav.values(),
            self.theme_btn,
            "stretch",
            text(f"v{version_str()}", "faint"),
            spacing="xs", margins=(SPACE["xs"], 0, SPACE["xs"] + SCROLLBAR, 0),
        ))
        self.theme_btn.setVisible(theme.can_switch)          # now parented: safe to show/hide
        theme.bind(self._sync_theme_icon)
        win.jobs.started.connect(self._job_changed)

    # ── list ─────────────────────────────────────────────────────────────────
    def refresh(self) -> None:
        clear_layout(self.list)
        self._rows.clear()
        self._dots.clear()
        q = self.search.text().strip().lower()
        items = [i for i in self.ctx.items.list() if not q or q in i.name.lower()]
        first = ItemStore.pinned_first          # pinned on top: of the whole list, or of their group
        drafts = [d for d in self.ctx.drafts.list() if self.ctx.registry.get(d["feature"])
                  and (not q or q in (d.get("name") or "draft").lower())]
        group = self.ctx.settings.get("sidebar_group_by_feature")

        if not items and not drafts:
            msg = "No matches" if q else "No items yet"
            self.list.addWidget(text(msg, "faint", align=Qt.AlignmentFlag.AlignCenter))
        elif group:
            order = {f.id: n for n, f in enumerate(self.ctx.registry.enabled())}
            by: dict[str, list[Item]] = {}
            for it in items:
                by.setdefault(it.feature, []).append(it)
            draft_of = {d["feature"]: d for d in drafts}
            for fid in sorted(set(by) | set(draft_of), key=lambda k: order.get(k, 999)):
                group_items = first(by.get(fid, []))
                feat = self.ctx.registry.get(fid)
                head = hbox(IconLabel((feat.name if feat else fid).upper(), feat.icon if feat else "circle-off",
                                      13, "text_3", role="caption"), "stretch",
                            text(str(len(by.get(fid, []))), "faint"),
                            spacing="sm", margins=(SPACE["sm"] + 2, SPACE["md"], SPACE["sm"] + 2, SPACE["xs"]))
                self.list.addLayout(head)
                for it in (i for i in group_items if i.pinned):
                    self._add_row(it)
                if fid in draft_of:
                    self._add_draft_row(draft_of[fid])
                for it in (i for i in group_items if not i.pinned):
                    self._add_row(it)
        else:
            items = first(items)
            for it in (i for i in items if i.pinned):
                self._add_row(it)
            for d in drafts:
                self._add_draft_row(d)
            for it in (i for i in items if not i.pinned):
                self._add_row(it)
        self.list.addStretch(1)
        if self._selected in self._rows:
            self._rows[self._selected].set_selected(True)

    def _add_row(self, it: Item) -> None:
        feat = self.ctx.registry.get(it.feature)
        last = next((e for e in self.ctx.items.logs(it.id, 30) if e["event"] in LAST_EVENT_TONE), None)
        dot = StatusDot("busy" if self.win.jobs.running(it.id) else (LAST_EVENT_TONE[last["event"]] if last else "none"))
        meta = fmt.ago(last["ts"]) if last else ""
        trailing = [dot]
        if it.pinned:
            trailing.insert(0, Icon("pin", 13, "text_3"))
        if feat is None:
            trailing.insert(0, Badge("off"))
        running = self.win.jobs.running(it.id)
        menu = Dropdown([
            DropdownItem("backup", "Back up now", "play", disabled=feat is None or running),
            DropdownItem("folder", "Open backup folder", "folder-open"),
            DropdownItem("edit", "Edit", "pencil", disabled=feat is None),
            DropdownItem("unpin", "Unpin", "pin-off") if it.pinned else DropdownItem("pin", "Pin", "pin"),
            DropdownItem(kind="separator"),
            DropdownItem("delete", "Delete item", "trash-2", tone="err"),
        ], mode="menu", icon="ellipsis-vertical", variant="ghost", size="sm", chevron=False, align="right",
            popup_width=200, tooltip="Actions", on_change=lambda action, i=it.id: self._row_action(i, action))
        row = ListRow(it.name, feat.summary(it.config) if feat else "engine disabled", meta,
                      trailing=trailing, hover_trailing=[menu],
                      on_click=lambda i=it.id: self.win.open_item(i), dense=True)
        row.setToolTip(f"{feat.name if feat else it.feature} · {it.preset or 'custom'}")
        if feat is None:
            row.set_dim(True)
        self._rows[it.id] = row
        self._dots[it.id] = dot
        self.list.addWidget(row)

    def _add_draft_row(self, d: dict) -> None:
        fid = d["feature"]
        menu = Dropdown([
            DropdownItem("resume", "Continue", "pencil"),
            DropdownItem(kind="separator"),
            DropdownItem("discard", "Discard draft", "trash-2", tone="err"),
        ], mode="menu", icon="ellipsis-vertical", variant="ghost", size="sm", chevron=False, align="right",
            popup_width=200, tooltip="Actions",
            on_change=lambda a, f=fid: self.win.resume_draft(f) if a == "resume" else self.win.discard_draft(f))
        row = ListRow(d.get("name") or "Untitled", "Draft - not created yet", "",
                      trailing=[Badge("Draft")], hover_trailing=[menu],
                      on_click=lambda f=fid: self.win.resume_draft(f), dense=True)
        key = f"draft:{fid}"
        self._rows[key] = row
        self.list.addWidget(row)

    def update_draft(self, feature_id: str, name: str) -> None:
        """Live title while the draft is being typed (no full rebuild)."""
        row = self._rows.get(f"draft:{feature_id}")
        if row is not None:
            row.title.setText(name or "Untitled")

    def _row_action(self, item_id: str, action: str) -> None:
        if action == "backup":
            self.win.start_backup(item_id)
        elif action == "folder":
            open_path(self.ctx.items.backups_dir(item_id))
        elif action == "edit":
            self.win.edit_item(item_id)
        elif action in ("pin", "unpin"):
            self.ctx.items.set_pinned(item_id, action == "pin")
            self.refresh()
        elif action == "delete":
            self.win.delete_item(item_id)

    def select(self, key: str | None) -> None:
        """key: an item id, "home" / "settings" / "tools", or None."""
        if self._selected in self._rows:
            self._rows[self._selected].set_selected(False)
        self._selected = key
        for name, btn in self.nav.items():
            set_prop(btn, "checked_look", name == key)
        if key in self._rows:
            self._rows[key].set_selected(True)

    def _job_changed(self, item_id: str) -> None:
        if item_id in self._dots:
            self._dots[item_id].set_tone("busy")

    # ── theme ────────────────────────────────────────────────────────────────
    def _cycle_theme(self) -> None:
        nxt = {"dark": "light", "light": "dark", "system": "dark"}[theme.setting]
        theme.set_mode(nxt)
        self.ctx.settings.set("theme_mode", nxt)

    def _sync_theme_icon(self) -> None:
        self.theme_btn.set_icon("sun" if theme.mode == "dark" else "moon")
