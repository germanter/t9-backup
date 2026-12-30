"""
Main window: frameless, title bar + sidebar + content. Also the router -
pages ask the window to navigate; they never build each other.
"""
from __future__ import annotations

from PySide6.QtCore import QEvent, QObject, QPoint, Qt, QTimer
from PySide6.QtGui import QIcon, QKeySequence, QShortcut
from PySide6.QtWidgets import QApplication, QHBoxLayout, QStackedWidget, QVBoxLayout, QWidget

from central.config import APP, UI
from core.bootstrap import AppContext
from shared.bundle import asset
from core import backups
from core.feature import ToolMissing
from shared import fmt
from ui.components.dialog import Dialog, confirm, message
from ui import regional
from ui.components.toast import toast
from ui.components.layout import Divider, clear_layout
from ui.pages.add_item import AddItemPage
from ui.pages.home import HomePage
from ui.pages.item import ItemPage
from ui.pages.settings import SettingsPage
from ui.pages.tools import ToolsPage
from ui.pages.vault import VaultPage
from ui.shell.jobs import Jobs
from ui.shell.network import Network
from ui.shell.sidebar import Sidebar
from ui.shell.titlebar import TitleBar

EDGE = 6


class _EdgeResizer(QObject):
    """Frameless windows still resize from their edges."""

    def __init__(self, win: QWidget):
        super().__init__(win)
        self.win = win

    def _edges(self, gpos: QPoint) -> Qt.Edge:
        if self.win.isMaximized():
            return Qt.Edge(0)
        p = self.win.mapFromGlobal(gpos)
        r = self.win.rect()
        e = Qt.Edge(0)
        if p.x() <= EDGE:
            e |= Qt.Edge.LeftEdge
        if p.x() >= r.width() - EDGE:
            e |= Qt.Edge.RightEdge
        if p.y() <= EDGE:
            e |= Qt.Edge.TopEdge
        if p.y() >= r.height() - EDGE:
            e |= Qt.Edge.BottomEdge
        return e

    def eventFilter(self, obj, ev) -> bool:
        t = ev.type()
        if t == QEvent.Type.MouseButtonPress and isinstance(obj, QWidget) and obj.window() is self.win:
            if ev.button() == Qt.MouseButton.BackButton:
                self.win.back()
                return True
            if ev.button() == Qt.MouseButton.ForwardButton:
                self.win.forward()
                return True
        if t not in (QEvent.Type.MouseMove, QEvent.Type.MouseButtonPress, QEvent.Type.HoverMove):
            return False
        if not isinstance(obj, QWidget) or obj.window() is not self.win:
            return False
        gpos = ev.globalPosition().toPoint() if hasattr(ev, "globalPosition") else None
        if gpos is None:
            return False
        e = self._edges(gpos)
        if t == QEvent.Type.MouseButtonPress and e and ev.button() == Qt.MouseButton.LeftButton:
            self.win.windowHandle().startSystemResize(e)
            return True
        if t in (QEvent.Type.MouseMove, QEvent.Type.HoverMove) and not ev.buttons():
            cursors = {
                Qt.Edge.LeftEdge: Qt.CursorShape.SizeHorCursor, Qt.Edge.RightEdge: Qt.CursorShape.SizeHorCursor,
                Qt.Edge.TopEdge: Qt.CursorShape.SizeVerCursor, Qt.Edge.BottomEdge: Qt.CursorShape.SizeVerCursor,
                Qt.Edge.TopEdge | Qt.Edge.LeftEdge: Qt.CursorShape.SizeFDiagCursor,
                Qt.Edge.BottomEdge | Qt.Edge.RightEdge: Qt.CursorShape.SizeFDiagCursor,
                Qt.Edge.TopEdge | Qt.Edge.RightEdge: Qt.CursorShape.SizeBDiagCursor,
                Qt.Edge.BottomEdge | Qt.Edge.LeftEdge: Qt.CursorShape.SizeBDiagCursor,
            }
            if e in cursors:
                self.win.setCursor(cursors[e])
            else:
                self.win.unsetCursor()
        return False


class MainWindow(QWidget):
    def __init__(self, ctx: AppContext):
        super().__init__()
        self.ctx = ctx
        regional.install()
        self.jobs = Jobs(ctx)
        self.setWindowTitle(APP["full_name"])
        self.setWindowIcon(QIcon(str(asset("logo", "t9.ico"))))
        self.setWindowFlag(Qt.WindowType.FramelessWindowHint)
        self.setProperty("t9", "window")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.setMinimumSize(*UI["window_min"])
        self.resize(*UI["window_size"])

        self.net = Network(self)
        self.titlebar = TitleBar(self.toggle_sidebar, self.back, self.forward, self.show_offline)
        self.stack = QStackedWidget()
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        root.addWidget(self.titlebar)
        root.addWidget(self.stack, 1)

        # app body
        self.body = QWidget()
        bl = QHBoxLayout(self.body)
        bl.setContentsMargins(0, 0, 0, 0)
        bl.setSpacing(0)
        self.sidebar = Sidebar(self)
        self.sidebar_rule = Divider(vertical=True)
        self.content = QStackedWidget()
        bl.addWidget(self.sidebar)
        bl.addWidget(self.sidebar_rule)
        bl.addWidget(self.content, 1)
        self.stack.addWidget(self.body)

        self.vault_page: VaultPage | None = None
        self._page: QWidget | None = None
        self._hist: list[tuple] = []
        self._pos = -1
        QShortcut(QKeySequence(QKeySequence.StandardKey.Back), self, self.back)
        QShortcut(QKeySequence(QKeySequence.StandardKey.Forward), self, self.forward)
        self._resizer = _EdgeResizer(self)
        QApplication.instance().installEventFilter(self._resizer)

        self.jobs.finished.connect(self._job_finished)
        self.net.changed.connect(self._net_changed)
        self.net.start()
        if (ctx.vault.exists and not ctx.vault.unlocked
                and not ctx.settings.get("ask_password_on_login")):
            ctx.vault.unlock_remembered()          # "Ask password on login" is off
        if ctx.vault.exists and ctx.vault.unlocked:
            self.unlocked()
        else:
            self._show_vault()

    # ── vault gate ───────────────────────────────────────────────────────────
    def _show_vault(self) -> None:
        if self.vault_page:
            self.stack.removeWidget(self.vault_page)
            self.vault_page.deleteLater()
        self.vault_page = VaultPage(self)
        self.stack.addWidget(self.vault_page)
        self.stack.setCurrentWidget(self.vault_page)
        clear_layout(self.titlebar.crumbs)
        self.titlebar.brand.setEnabled(False)
        self.titlebar.rule.setVisible(False)              # no sidebar on the vault screen

    def unlocked(self) -> None:
        self.titlebar.brand.setEnabled(True)
        self.titlebar.rule.setVisible(not self.sidebar.isHidden())   # body is not shown yet
        self.stack.setCurrentWidget(self.body)
        if self.vault_page:
            self.stack.removeWidget(self.vault_page)
            self.vault_page.deleteLater()
            self.vault_page = None
        self.refresh_sidebar()
        self._hist, self._pos = [], -1
        self.go_home()

    # ── routing (with history) ───────────────────────────────────────────────
    # A route is a tuple: ("home",) ("item", id) ("add", feature_id) ("edit", id) ("tools",) ("settings",)
    def _build(self, route: tuple):
        """route -> (page, selected sidebar entry, breadcrumb parts). KeyError if gone."""
        kind = route[0]
        if kind == "home":
            return HomePage(self), "home", [("house", "Home")]
        if kind == "item":
            page = ItemPage(self, route[1])
            f = page.feature
            return page, route[1], [(f.icon if f else "circle-off", f.name if f else page.item.feature),
                                    (None, page.item.name)]
        if kind == "add":                                   # a new item = its engine's draft
            feat = self.ctx.registry.get(route[1])
            draft = self.ctx.drafts.get(route[1])
            if feat is None or draft is None:
                raise KeyError(route)
            return (AddItemPage(self, feat, draft=draft), f"draft:{feat.id}",
                    [(feat.icon, feat.name), (None, draft.get("name") or "New item")])
        if kind == "edit":
            item = self.ctx.items.get(route[1])
            feat = self.ctx.registry.get(item.feature)
            if feat is None:
                raise KeyError(route)
            return AddItemPage(self, feat, item), item.id, [(feat.icon, feat.name), (None, item.name)]
        if kind == "tools":
            return ToolsPage(self), "tools", [("wrench", "Tools")]
        if kind == "settings":
            return SettingsPage(self), "settings", [("settings", "Settings")]
        raise KeyError(route)

    def _go(self, route: tuple, push: bool = True, replace: bool = False) -> bool:
        try:
            page, selected, crumbs = self._build(route)
        except KeyError:
            return False
        old = self._page
        self.content.addWidget(page)
        self.content.setCurrentWidget(page)
        self._page = page
        page.setFocus()
        if old is not None:
            self.content.removeWidget(old)
            old.deleteLater()
        self.sidebar.select(selected)
        self.titlebar.set_crumbs(crumbs)
        if replace and self._pos >= 0:
            self._hist[self._pos] = route
        elif push and not (self._pos >= 0 and self._hist[self._pos] == route):
            del self._hist[self._pos + 1:]
            self._hist.append(route)
            self._pos = len(self._hist) - 1
        self._sync_nav()
        return True

    def _step(self, d: int) -> None:
        while 0 <= self._pos + d < len(self._hist):
            self._pos += d
            if self._go(self._hist[self._pos], push=False):
                return
            del self._hist[self._pos]               # target no longer exists (deleted item)
            if d > 0:
                self._pos -= 1
        self._sync_nav()

    def back(self) -> None:
        self._step(-1)

    def forward(self) -> None:
        self._step(1)

    def _sync_nav(self) -> None:
        self.titlebar.set_nav(self._pos > 0, self._pos < len(self._hist) - 1)

    def go_home(self) -> None:
        self._go(("home",))

    def open_item(self, item_id: str, replace: bool = False) -> None:
        self._go(("item", item_id), replace=replace)

    def add_item(self, feature_id: str) -> None:
        """Start a new item: replaces this engine's draft with an empty one."""
        if self.ctx.registry.get(feature_id) is None:
            return
        self.ctx.drafts.new(feature_id, None)
        self.refresh_sidebar()
        self._go(("add", feature_id))

    def resume_draft(self, feature_id: str) -> None:
        self._go(("add", feature_id))

    def discard_draft(self, feature_id: str) -> None:
        page = self._page
        if isinstance(page, AddItemPage) and page.draft is not None and page.feature.id == feature_id:
            page.drop_draft()                        # the open form must not save it back on leave
        self.ctx.drafts.discard(feature_id)
        self.refresh_sidebar()
        if self._pos >= 0 and self._hist[self._pos] == ("add", feature_id):
            self.go_home()

    def edit_item(self, item_id: str) -> None:
        self._go(("edit", item_id))

    def go_tools(self) -> None:
        self._go(("tools",))

    def go_settings(self) -> None:
        self._go(("settings",))

    # ── internet ─────────────────────────────────────────────────────────────
    def show_offline(self, action: str = "") -> None:
        what = f"T9 can't {action} without internet. " if action else ""
        message(self, "No internet connection",
                what + "Backups, connection tests and tool downloads need it. T9 checks again every few "
                "seconds; the icon in the corner disappears when you are back online.", "warn")

    def require_online(self, action: str) -> bool:
        """Fresh check right before a network action; explains and refuses when offline."""
        if self.net.check_now():
            return True
        self.show_offline(action)
        return False

    def _net_changed(self, online: bool) -> None:
        self.titlebar.set_offline(not online)
        if not online and self.jobs.any_running():
            running = list(self.jobs._tasks)
            for item_id in running:
                self.jobs.cancel(item_id)
            toast(self, f"No internet - stopped {len(running)} running backup(s)", "warn")

    # ── item actions (shared by the item page and the sidebar menu) ─────────
    def start_backup(self, item_id: str) -> None:
        if not self.require_online("start a backup"):
            return
        try:
            self.jobs.start_backup(item_id)
        except Exception as e:
            message(self, "Cannot start backup", str(e), "err")

    def _job_finished(self, item_id: str, ok: bool, result) -> None:
        self.refresh_sidebar()
        try:
            name = self.ctx.items.get(item_id).name
        except KeyError:
            return
        # Dialogs open on the next event-loop turn, so every page reacts to the result first
        # (no modal over a progress bar that still spins behind it).
        if ok:
            toast(self, f"{name}: backup finished · {fmt.size(result.size)}", "ok")
        elif self.net.online is False:
            toast(self, f"{name}: backup stopped - no internet", "warn")
        elif isinstance(result, ToolMissing):
            QTimer.singleShot(0, lambda: self.offer_tools(result))
        elif "cancel" in str(result).lower():
            toast(self, f"{name}: backup cancelled", "warn")
        else:
            QTimer.singleShot(0, lambda: message(self, f"{name}: backup failed", str(result), "err"))

    def offer_tools(self, e: ToolMissing) -> None:
        d = Dialog(self, "Tool required", str(e), "wrench")
        d.add_button("Later", "ghost", 0)
        d.add_button("Open Tools", "primary", 1, default=True)
        if d.exec() == 1:
            self.go_tools()

    def delete_item(self, item_id: str) -> None:
        if self.jobs.running(item_id):
            message(self, "Backup running", "Cancel the running backup first.", "warn")
            return
        item = self.ctx.items.get(item_id)
        bs = backups.list_for(self.ctx.items.backups_dir(item_id), item_id)
        n = len(bs)
        body = (f"Its settings, credentials and {n} backup{'s' if n != 1 else ''} "
                f"({fmt.size(sum(b.size for b in bs))}) are deleted from disk. This cannot be undone.")
        if not confirm(self, f"Delete {item.name}?", body, "Delete item", danger=True):
            return
        self.ctx.items.delete(item_id)
        self.refresh_sidebar()
        if self._hist and self._pos >= 0 and self._hist[self._pos][1:2] == (item_id,):
            self.go_home()
        toast(self, "Item deleted", "ok")

    def refresh_sidebar(self) -> None:
        self.sidebar.refresh()

    def tools_changed(self) -> None:
        pass                                   # hook: pages read tools fresh on demand

    def toggle_sidebar(self) -> None:
        on = not self.sidebar.isVisible()
        self.sidebar.setVisible(on)
        self.sidebar_rule.setVisible(on)
        self.titlebar.set_brand_visible(on)

    # ── window ───────────────────────────────────────────────────────────────
    def bring_to_front(self) -> None:
        """Another T9 start was attempted: show this one instead."""
        if self.isMinimized():
            self.showNormal()
        self.show()
        self.raise_()
        self.activateWindow()

    def changeEvent(self, e) -> None:
        if e.type() == QEvent.Type.WindowStateChange:
            self.titlebar.sync_max_icon()
        super().changeEvent(e)

    def quit_now(self) -> None:
        """Ctrl+C / SIGTERM in the terminal: end everything, no questions (a running backup is cancelled)."""
        self._quitting = True
        self.close()
        QApplication.instance().quit()          # also leaves any open dialog's loop

    def closeEvent(self, e) -> None:
        if not getattr(self, "_quitting", False) and self.jobs.any_running() and not confirm(
                self, "Backup in progress", "Closing now cancels it. The unfinished backup is discarded.",
                "Close anyway", danger=True):
            e.ignore()
            return
        for item_id in list(self.jobs._tasks):
            self.jobs.cancel(item_id)
        self.net.stop()
        e.accept()
