"""
Item page: run backups, browse history, export/decrypt, clean up, read the log.
The header (title, stats, tabs) stays put; only the list below it scrolls.
Decrypting a private backup always asks for the master password, even while unlocked.
"""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QStandardPaths, Qt
from PySide6.QtWidgets import QFileDialog, QWidget

from central.config import RETENTION
from core import backups, crypto, runner
from core.backups import Backup
from core.feature import ToolMissing
from shared import fmt
from ui import tasks
from ui.actions import open_path
from ui.components.badge import Badge
from ui.components.button import Button, IconButton
from ui.components.dialog import ask_password, confirm, message
from ui.components.dropdown import DropdownItem, Dropdown
from ui.components.icon import Icon
from ui.components.icon_label import IconLabel
from ui.components.layout import Card, Column, Notice, Scroll, clear_layout, hbox, text, vbox
from ui.components.list_row import ListRow
from ui.components.progress import ProgressLine
from ui.components.segmented import Segmented
from ui.components.toast import toast
from ui.theme.tokens import SPACE

EVENT_LOOK = {
    "created": ("plus", "text_3", "Item created"),
    "updated": ("pencil", "text_3", "Settings changed"),
    "backup_started": ("play", "text_3", "Backup started"),
    "backup_ok": ("circle-check", "ok", "Backup finished"),
    "backup_failed": ("circle-x", "err", "Backup failed"),
    "backup_cancelled": ("circle-slash", "warn", "Backup cancelled"),
    "backup_deleted": ("trash-2", "text_3", "Backup deleted"),
    "exported": ("download", "text_3", "Exported"),
}
WIDTH = 980


def _stat(label: str, value: str) -> QWidget:
    w = QWidget()
    w.setLayout(vbox(text(label.upper(), "caption"), text(value, "h3"), spacing="xs"))
    return w


class ItemPage(QWidget):
    def __init__(self, win, item_id: str, parent=None):
        super().__init__(parent)
        self.win, self.ctx = win, win.ctx
        self.item = self.ctx.items.get(item_id)
        self.feature = self.ctx.registry.get(self.item.feature)
        self.setProperty("t9", "page")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)

        self.top = Column(max_width=WIDTH, pad=(40, 32, 40, SPACE["md"]))
        self.scroll = Scroll(max_width=WIDTH, pad=(40, 0, 40, 40), spacing="xxs")
        self.setLayout(vbox(self.top, self.scroll, spacing="xxs"))
        self.tab = "backups"
        self._build()

        win.jobs.started.connect(self._job_started)
        win.jobs.progress.connect(self._job_progress)
        win.jobs.finished.connect(self._job_finished)
        if win.jobs.running(self.item.id):
            self._show_running()

    # ── layout ───────────────────────────────────────────────────────────────
    def _build(self) -> None:
        it, feat = self.item, self.feature
        icon = feat.icon if feat else "circle-off"
        preset = feat.preset(it.preset) if feat else None

        self.backup_btn = Button("Back up now", "play", "primary", on_click=lambda: self.win.start_backup(it.id))
        self.backup_btn.setEnabled(feat is not None)
        visibility = (Badge("Private", "neutral") if it.encrypted else Badge("Public", "warn"))
        visibility.setToolTip("Backups are encrypted with your master password" if it.encrypted
                              else "Backups are stored unencrypted")
        head = hbox(IconLabel(it.name, icon, 22, role="h1", icon_tone="text"),
                    Badge(feat.name if feat else f"{it.feature} · disabled", "neutral" if feat else "warn"),
                    Badge(preset.name) if preset else None, visibility, "stretch",
                    IconButton("folder-open", "Open backup folder",
                               lambda: open_path(self.ctx.items.backups_dir(it.id))),
                    IconButton("pencil", "Edit", lambda: self.win.edit_item(it.id)) if feat else None,
                    IconButton("trash-2", "Delete item", lambda: self.win.delete_item(it.id)),
                    self.backup_btn, spacing="sm")
        self.top.add(head)
        if feat:
            self.top.add(text(feat.summary(it.config), "mono", select=True))
        else:
            self.top.add(Notice("This engine is disabled in this build. Existing backups stay on disk "
                                "and can still be decrypted (raw export).", "warn"))

        self.progress = ProgressLine(on_cancel=lambda: self.win.jobs.cancel(it.id))
        self.top.add(self.progress)

        self.stats = hbox(spacing="xxl")
        self.top.add(self.stats)

        self.clear = Dropdown(self._clear_items(), mode="menu", label="Clean up", icon="eraser",
                              variant="ghost", size="sm", on_change=self._clear, align="right", popup_width=220)
        self.clear_log = Button("Clear activity", "trash-2", "ghost", "sm", on_click=self._clear_log)
        for w in (self.clear, self.clear_log):
            policy = w.sizePolicy()
            policy.setRetainSizeWhenHidden(True)
            w.setSizePolicy(policy)
        self.tabs = Segmented([("backups", "Backups"), ("activity", "Activity")], self.tab, self._switch)
        self.top.add(hbox(self.tabs, "stretch", self.clear, self.clear_log))

        self.listing = vbox(spacing="xxs")
        self.scroll.add(self.listing)
        self.refresh()

    def refresh(self) -> None:
        self.backups = backups.list_for(self.ctx.items.backups_dir(self.item.id), self.item.id)
        clear_layout(self.stats)
        last = self.backups[0] if self.backups else None
        last_evt = next((e for e in self.ctx.items.logs(self.item.id, 50)
                         if e["event"] in ("backup_ok", "backup_failed", "backup_cancelled")), None)
        result = {"backup_ok": "Success", "backup_failed": "Failed",
                  "backup_cancelled": "Cancelled"}.get(last_evt["event"], "-") if last_evt else "-"
        for w in (_stat("Backups", str(len(self.backups))),
                  _stat("On disk", fmt.size(sum(b.size for b in self.backups))),
                  _stat("Last backup", fmt.ago_text(last.created) if last else "never"),
                  _stat("Last result", result)):
            self.stats.addWidget(w)
        self.stats.addStretch(1)
        self.clear.setVisible(self.tab == "backups" and bool(self.backups))
        self.clear_log.setVisible(self.tab == "activity" and bool(self.ctx.items.logs(self.item.id, 1)))
        self._render_list()

    def _render_list(self) -> None:
        clear_layout(self.listing)
        if self.tab == "activity":
            logs = self.ctx.items.logs(self.item.id, 100)
            for e in logs:
                icon, tone, label = EVENT_LOOK.get(e["event"], ("dot", "text_3", e["event"]))
                detail = e.get("error") or e.get("backup") or ""
                row = ListRow(label, detail.splitlines()[0] if detail else "", fmt.stamp(e["ts"]),
                              leading=Icon(icon, 16, tone), dense=True)
                if e.get("error"):
                    row.setToolTip(e["error"])
                self.listing.addWidget(row)
            if not logs:
                self.listing.addWidget(text("No activity yet.", "faint"))
            return

        if not self.backups:
            card = Card(Icon("archive", 22, "text_3"), text("No backups yet", "h3"),
                        text("Run the first one with “Back up now”.", "muted"), pad="xl", flat=True)
            card.body.setAlignment(Qt.AlignmentFlag.AlignHCenter)
            self.listing.addWidget(card)
            return
        for b in self.backups:
            self.listing.addWidget(self._backup_row(b))

    def _backup_row(self, b: Backup) -> QWidget:
        d = b.manifest.get("details", {})
        bits = []
        if "pg_dump_version" in d:
            server = str(d.get("server_version", "?")).split(" ")[0]
            bits.append(f"PostgreSQL {server} · pg_dump {d['pg_dump_version']}")
        if "object_count" in d:
            bits.append(f"{d['object_count']:,} objects")
        bits.append(f"{fmt.size(b.plain_size)} → {fmt.size(b.size)}")
        bits.append(fmt.duration(b.manifest.get("duration_s")))

        exports = ([DropdownItem("raw", "Decrypt raw files", "file-lock-2", "The original payload, decrypted")]
                   if b.encrypted else [DropdownItem("raw", "Copy raw files", "files", "The original payload")])
        if self.feature:
            exports += [DropdownItem(e.id, e.label, e.icon) for e in self.feature.exports]
        exp = Dropdown(exports, mode="menu", label="Export", icon="download", variant="ghost", size="sm",
                       on_change=lambda eid, bb=b: self._export(bb, eid), align="right", popup_width=240)
        row = ListRow(fmt.stamp(b.created), " · ".join(bits), fmt.ago_text(b.created),
                      leading=Icon("archive" if b.encrypted else "package-open", 16, "text_2"),
                      trailing=[exp,
                                IconButton("folder-open", "Show in folder", lambda bb=b: open_path(bb.path), size="sm"),
                                IconButton("trash-2", "Delete backup", lambda bb=b: self._delete_backup(bb), size="sm")])
        return row

    def _switch(self, tab: str) -> None:
        self.tab = tab
        if self.tabs.value() != tab:
            self.tabs.set_value(tab)
        self.refresh()

    # ── backup job (started and reported by the window; the page mirrors it) ─
    def _job_started(self, item_id: str) -> None:
        if item_id == self.item.id:
            self._show_running()

    def _show_running(self) -> None:
        f, m = self.win.jobs.last.get(self.item.id, (None, "Starting…"))
        self.progress.start(m)
        self.progress.update_progress(f, m)
        self.backup_btn.setEnabled(False)
        self.backup_btn.setText("Backing up…")

    def _job_progress(self, item_id: str, f, m: str) -> None:
        if item_id == self.item.id:
            self.progress.update_progress(f, m)

    def _job_finished(self, item_id: str, ok: bool, result) -> None:
        if item_id != self.item.id:
            return
        self.progress.stop()
        self.backup_btn.setEnabled(self.feature is not None)
        self.backup_btn.setText("Back up now")
        self.refresh()

    # ── export ───────────────────────────────────────────────────────────────
    def _export(self, b: Backup, export_id: str) -> None:
        if b.encrypted:
            pw = ask_password(self, "Decrypt backup",
                              f"{fmt.stamp(b.created)} - enter your master password to decrypt.")
            if not pw:
                return
            resolve = lambda kdf: crypto.derive(pw, kdf)  # noqa: E731 - always the typed password
        else:
            resolve = lambda kdf: None                    # noqa: E731 - public: nothing to decrypt
        start = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DownloadLocation)
        dest = QFileDialog.getExistingDirectory(self, "Export to…", start)
        if not dest:
            return
        self.progress.start("Decrypting…" if b.encrypted else "Copying…")
        self.progress.cancel.setEnabled(False)

        def done(path: Path):
            self.ctx.items.log(self.item.id, "exported", backup=b.id, export=export_id)
            toast(self, "Export ready", "ok")
            open_path(path)

        def fail(e):
            if isinstance(e, ToolMissing):
                self.win.offer_tools(e)
            elif isinstance(e, crypto.WrongKey):
                message(self, "Wrong password", "The master password does not open this backup.", "err")
            else:
                message(self, "Export failed", str(e), "err")

        tasks.run(lambda prog, _c: runner.run_export(self.feature, export_id, b, Path(dest), resolve,
                                                     self.ctx.tools, prog),
                  done, fail, self.progress.update_progress, on_finally=self._after_side_task)

    def _after_side_task(self) -> None:
        self.progress.stop()
        if self.win.jobs.running(self.item.id):
            self._show_running()

    # ── deletes ──────────────────────────────────────────────────────────────
    def _delete_backup(self, b: Backup) -> None:
        if confirm(self, "Delete this backup?", f"{fmt.stamp(b.created)} · {fmt.size(b.size)}. "
                   "This cannot be undone.", "Delete", danger=True):
            backups.delete(b)
            self.ctx.items.log(self.item.id, "backup_deleted", backup=b.id)
            self.refresh()
            self.win.refresh_sidebar()

    def _clear_items(self) -> list:
        out = [DropdownItem(kind="header", label="Keep newest")]
        out += [DropdownItem(f"keep:{n}", f"Keep last {n}", "list-filter") for n in RETENTION["keep_last"]]
        out += [DropdownItem(kind="header", label="Remove older than")]
        out += [DropdownItem(f"age:{d}", f"Older than {d} days", "calendar-x-2") for d in RETENTION["older_than_days"]]
        out += [DropdownItem(kind="separator"), DropdownItem("all", "Delete all backups", "trash-2", tone="err")]
        return out

    def _clear(self, choice: str) -> None:
        victims = backups.select(self.backups, choice)
        if not victims:
            toast(self, "Nothing to remove", "info")
            return
        size = fmt.size(sum(b.size for b in victims))
        if not confirm(self, f"Delete {len(victims)} backup{'s' if len(victims) > 1 else ''}?",
                       f"{size} will be removed from disk. This cannot be undone.", "Delete", danger=True):
            return
        for b in victims:
            backups.delete(b)
            self.ctx.items.log(self.item.id, "backup_deleted", backup=b.id)
        toast(self, f"Removed {len(victims)} backup(s) · {size}", "ok")
        self.refresh()
        self.win.refresh_sidebar()

    def _clear_log(self) -> None:
        if confirm(self, "Clear the activity log?", f"All log entries of {self.item.name} are removed. "
                   "Backups are not affected.", "Clear", danger=True):
            self.ctx.items.clear_logs(self.item.id)
            self.refresh()
            self.win.refresh_sidebar()
