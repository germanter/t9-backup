"""
UI behaviour, driven like a user (offscreen Qt):
  • no stray top-level windows ever appear (the "tiny T9 window" bug)
  • every dropdown opens and a pick reaches its handler
  • navigation: Home everywhere, back / forward, sidebar toggle
"""
import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEvent, QObject, Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication, QWidget  # noqa: E402


@pytest.fixture(scope="module")
def app():
    a = QApplication.instance() or QApplication([])
    from ui.theme import fonts
    fonts.load()
    yield a


class StraySpy(QObject):
    """Records every window that becomes visible, other than the allowed ones."""

    def __init__(self, allowed):
        super().__init__()
        self.allowed = allowed
        self.shown: list[str] = []

    def eventFilter(self, obj, ev):
        if ev.type() == QEvent.Type.Show and isinstance(obj, QWidget) and obj.isWindow():
            if not any(isinstance(obj, t) for t in self.allowed):
                self.shown.append(type(obj).__name__)
        return False


@pytest.fixture
def win(app, ctx, monkeypatch):
    # UI tests never touch the network: the Tools page gets a fixed version list
    from core.tools import RemoteVersion
    from features.postgres.tool import SPEC
    monkeypatch.setattr(SPEC, "remote_versions",
                        lambda: [RemoteVersion("18.7", 18, True, True), RemoteVersion("17.12", 17, True, False)])
    import core.net
    monkeypatch.setattr(core.net, "online", lambda *a, **k: True)       # tests set offline explicitly
    from ui.components.dialog import Dialog
    from ui.components.dropdown import _Popup
    from ui.shell.window import MainWindow
    from ui.theme.manager import theme
    from ui import tasks
    theme.attach(app, "dark")
    ctx.vault.create("correct horse battery")
    ctx.items.create("postgres", "supabase", "Prod DB", {"host": "h", "port": 5432, "database": "postgres",
                     "user": "u", "sslmode": "require"}, {"password": "p"})
    ctx.items.create("s3", "r2", "Media", {"endpoint": "https://x", "region": "auto", "bucket": "b"},
                     {"access_key_id": "k", "secret_access_key": "s"})
    w = MainWindow(ctx)
    spy = StraySpy((MainWindow, _Popup, Dialog))
    app.installEventFilter(spy)
    w.show()
    app.processEvents()
    w.spy = spy
    yield w
    app.removeEventFilter(spy)
    w.close()
    tasks.shutdown(5000)
    w.deleteLater()
    # processEvents() does not run deferred deletes; without this every old window
    # lives on and gets re-styled by each later test (setup time grew test by test)
    QApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    app.processEvents()
    assert not [x for x in QApplication.topLevelWidgets() if type(x).__name__ == "MainWindow" and x is w]


def _pages(w):
    items = w.ctx.items.list()
    return [w.go_home, w.go_settings, w.go_tools, lambda: w.add_item("postgres"), lambda: w.add_item("s3"),
            lambda: w.open_item(items[0].id), lambda: w.open_item(items[1].id), lambda: w.edit_item(items[0].id)]


def _pick(app, dd, index=0):
    from ui.components.dropdown import _Popup  # noqa: F401
    QTest.mouseClick(dd.content.label, Qt.MouseButton.LeftButton)       # click the text, like a user
    app.processEvents()
    pop = dd._popup
    assert pop is not None and pop.isVisible(), "dropdown did not open"
    opt = pop._options[index]
    c = opt.rect().center()
    QTest.mousePress(opt, Qt.MouseButton.LeftButton, pos=c)
    QTest.mouseRelease(opt, Qt.MouseButton.LeftButton, pos=c)
    app.processEvents()
    assert dd._popup is None, "dropdown did not close after a pick"


def test_no_stray_windows_anywhere(app, win):
    from ui.components.dropdown import Dropdown
    from ui.theme.manager import theme
    for mode in ("dark", "light"):
        theme.set_mode(mode)
        for go in _pages(win):
            go()
            app.processEvents()
            for dd in win._page.findChildren(Dropdown):
                if dd.button.isEnabled() and any(i.kind == "option" and not i.disabled for i in dd._items):
                    dd.open()
                    app.processEvents()
                    dd._popup.close()
                    app.processEvents()
        win.toggle_sidebar()
        win.toggle_sidebar()
        win.sidebar.refresh()
        app.processEvents()
    assert win.spy.shown == [], f"stray windows: {win.spy.shown}"


def test_settings_theme_dropdown_changes_theme(app, win):
    from ui.components.dropdown import Dropdown
    from ui.theme.manager import theme
    win.go_settings()
    dd = win._page.findChildren(Dropdown)[0]
    start = theme.mode
    target = 1 if start == "dark" else 0                                 # items: dark, light, system
    _pick(app, dd, target)
    assert theme.mode != start and win.ctx.settings.get("theme_mode") == theme.mode
    assert win.spy.shown == []


def test_preset_dropdown_updates_form(app, win):
    from ui.components.dropdown import Dropdown
    win.add_item("postgres")
    page = win._page
    _pick(app, page.preset, 1)                                           # Neon
    assert page.preset.value() == "neon"
    host = page.form._widgets["host"]
    assert "neon" in host.placeholderText()


def test_buttons_respond_to_clicks_on_their_text(app, win):
    from ui.components.button import Button
    win.go_home()
    btns = [b for b in win.findChildren(Button) if b.text()]
    win.go_settings()
    btns = [b for b in win._page.findChildren(Button) if b.text() == "Copy"]
    hits = []
    btns[0].clicked.connect(lambda: hits.append(1))
    QTest.mouseClick(btns[0].content.label, Qt.MouseButton.LeftButton)
    assert hits == [1]


def test_navigation_history_and_home(app, win):
    def page():
        return type(win._page).__name__
    win.go_settings()
    win.go_tools()
    win.back()
    assert page() == "SettingsPage"
    win.back()
    assert page() == "HomePage"
    win.forward()
    assert page() == "SettingsPage"
    QTest.mouseClick(win.sidebar.nav["home"], Qt.MouseButton.LeftButton)        # Home in the sidebar
    assert page() == "HomePage" and win.sidebar.nav["home"].property("checked_look")
    win.go_settings()
    assert win.sidebar.nav["settings"].property("checked_look") and not win.sidebar.nav["home"].property("checked_look")
    item = win.ctx.items.list()[0]
    win.open_item(item.id)
    win.ctx.items.delete(item.id)
    win.go_home()
    win.back()                                                            # deleted item is skipped
    assert page() in ("HomePage", "ToolsPage", "SettingsPage")


# ── dialogs ──────────────────────────────────────────────────────────────────
def _dialog(win, n_fields=3):
    from ui.components.dialog import Dialog
    from ui.components.input import TextInput
    d = Dialog(win, "Test", "body")
    fields = [d.add_field(TextInput(placeholder=f"f{i}")) for i in range(n_fields)]
    d.add_button("Cancel", "ghost", 0)
    go = d.add_button("Go", "primary", 1, default=True)
    return d, fields, go


def test_dialog_ignores_clicks_outside(app, win):
    from PySide6.QtCore import QPoint
    d, _, _ = _dialog(win)
    d.open()
    app.processEvents()
    QTest.mouseClick(d, Qt.MouseButton.LeftButton, pos=QPoint(5, 5))          # on the scrim
    app.processEvents()
    assert d.isVisible()
    d.reject()


def test_dialog_x_closes(app, win):
    d, _, _ = _dialog(win)
    d.open()
    app.processEvents()
    QTest.mouseClick(d.close_btn, Qt.MouseButton.LeftButton)
    app.processEvents()
    assert not d.isVisible() and d.result() == 0


def test_dialog_enter_walks_fields_then_presses_primary(app, win):
    d, fields, go = _dialog(win)
    d.open()
    app.processEvents()
    for i, f in enumerate(fields[:-1]):
        f.setFocus()
        QTest.keyClick(f, Qt.Key.Key_Return)
        app.processEvents()
        assert d.isVisible(), "Enter in a middle field must not close the dialog"
        assert QApplication.focusWidget() is fields[i + 1]
    go.setEnabled(False)
    QTest.keyClick(fields[-1], Qt.Key.Key_Return)
    app.processEvents()
    assert d.isVisible(), "disabled primary: Enter does nothing"
    go.setEnabled(True)
    QTest.keyClick(fields[-1], Qt.Key.Key_Return)
    app.processEvents()
    assert not d.isVisible() and d.result() == 1, "Enter in the last field presses the primary button"


def test_dialog_without_fields_enter_is_primary_not_cancel(app, win):
    d, _, _ = _dialog(win, 0)
    d.open()
    app.processEvents()
    QTest.keyClick(d, Qt.Key.Key_Return)
    app.processEvents()
    assert d.result() == 1


# ── law 2: only clickable things hover ──────────────────────────────────────
def test_only_clickable_rows_hover(app, win):
    from PySide6.QtCore import QEvent, QPointF
    from PySide6.QtGui import QEnterEvent
    from ui.components.list_row import ListRow
    plain, link = ListRow("info"), ListRow("go", on_click=lambda: None)
    for r in (plain, link):
        QApplication.sendEvent(r, QEnterEvent(QPointF(1, 1), QPointF(1, 1), QPointF(1, 1)))
    assert not plain.property("hover") and link.property("hover")


# ── dropdown: trigger toggles, leaving the app closes it ───────────────────
def test_dropdown_trigger_toggles_and_app_switch_closes(app, win):
    from ui.components.dropdown import Dropdown
    win.go_settings()
    dd = win._page.findChildren(Dropdown)[0]
    dd.open()
    assert dd._popup is not None
    dd.open()                                     # second press on the trigger: just close
    app.processEvents()
    assert dd._popup is None
    dd._closed_at = 0
    dd.open()
    dd._popup._app_state(Qt.ApplicationState.ApplicationInactive)
    app.processEvents()
    assert dd._popup is None


# ── item page: header fixed, only the list scrolls ──────────────────────────
def test_item_header_does_not_scroll(app, win):
    item = win.ctx.items.list()[0]
    for _ in range(80):
        win.ctx.items.log(item.id, "backup_started", backup="x")
    win.open_item(item.id)
    page = win._page
    page._switch("activity")
    app.processEvents()
    scrolled = page.scroll.area.widget()
    assert not scrolled.isAncestorOf(page.tabs) and not scrolled.isAncestorOf(page.backup_btn)
    assert page.clear_log.isVisibleTo(page)


def test_clear_activity(app, win, monkeypatch):
    import ui.pages.item as item_page
    monkeypatch.setattr(item_page, "confirm", lambda *a, **k: True)
    item = win.ctx.items.list()[0]
    win.open_item(item.id)
    win._page._switch("activity")
    win._page._clear_log()
    assert win.ctx.items.logs(item.id) == []


# ── sidebar ⋯ menu ───────────────────────────────────────────────────────────
def test_sidebar_row_menu(app, win, monkeypatch):
    import ui.shell.sidebar as sidebar_mod
    import ui.shell.window as window_mod
    from ui.components.dropdown import Dropdown
    opened = []
    monkeypatch.setattr(sidebar_mod, "open_path", lambda p: opened.append(p))
    monkeypatch.setattr(window_mod, "confirm", lambda *a, **k: True)
    item = next(i for i in win.ctx.items.list() if i.feature == "s3")
    row = win.sidebar._rows[item.id]
    menu = row.findChildren(Dropdown)[0]
    assert {i.value for i in menu._items if i.kind == "option"} == {"backup", "folder", "edit", "pin", "delete"}
    menu.changed.emit("folder")
    assert opened and opened[0] == win.ctx.items.backups_dir(item.id)
    menu.changed.emit("edit")
    assert type(win._page).__name__ == "AddItemPage"
    win.sidebar._rows[item.id].findChildren(Dropdown)[0].changed.emit("delete")
    with pytest.raises(KeyError):
        win.ctx.items.get(item.id)
    assert item.id not in win.sidebar._rows


# ── private / public ────────────────────────────────────────────────────────
def test_new_item_can_be_public_and_it_stays_fixed(app, win):
    win.add_item("s3")
    page = win._page
    page.visibility.set_value("public")
    page.name.setText("Open bucket")
    w = page.form._widgets
    w["bucket"].setText("b")
    w["access_key_id"].setText("k")
    w["secret_access_key"].setText("s")
    page._save()
    item = next(i for i in win.ctx.items.list() if i.name == "Open bucket")
    assert item.encrypted is False
    win.edit_item(item.id)
    assert not win._page.visibility.button.isEnabled() and win._page.visibility.value() == "public"


# ── ask password on login ───────────────────────────────────────────────────
def test_ask_password_off_opens_without_password(app, win):
    from ui.components.toggle import Toggle
    from ui.shell.window import MainWindow
    win.go_settings()
    toggle = [t for t in win._page.findChildren(Toggle) if t.isChecked()][-1]   # ask-password (on)
    toggle.setChecked(False)
    assert win.ctx.settings.get("ask_password_on_login") is False and win.ctx.vault.remembered
    win.ctx.vault.lock()
    w2 = MainWindow(win.ctx)                      # next start
    assert win.ctx.vault.unlocked and w2.vault_page is None
    toggle.setChecked(True)
    assert not win.ctx.vault.remembered
    w2.deleteLater()


# ── dates follow the device format ──────────────────────────────────────────
def test_dates_use_device_format(app, win):
    from datetime import datetime, timezone
    from PySide6.QtCore import QDateTime, QLocale
    from shared import fmt
    dt = datetime(2026, 12, 29, 11, 49, tzinfo=timezone.utc)
    loc = QLocale.system()
    expected = loc.toString(QDateTime.fromMSecsSinceEpoch(int(dt.timestamp() * 1000)),
                            loc.dateTimeFormat(QLocale.FormatType.ShortFormat))
    assert fmt.stamp(dt) == expected


# ── drafts ───────────────────────────────────────────────────────────────────
def _fill_pg_draft(app, win, name="Half done", host="db.example.com", pw="s3cret-pw"):
    win.add_item("postgres")
    page = win._page
    page.name.setText(name)
    page.form._widgets["host"].setText(host)
    page.form._widgets["password"].setText(pw)
    page.visibility.set_value("public", emit=True)
    return page


def test_draft_survives_navigation_and_comes_back_from_sidebar(app, win):
    _fill_pg_draft(app, win)
    win.go_settings()                                  # the "accidental click" - leaving saves at once
    app.processEvents()
    row = win.sidebar._rows["draft:postgres"]
    assert row.title.full_text() == "Half done"
    QTest.mouseClick(row, Qt.MouseButton.LeftButton)
    page = win._page
    assert type(page).__name__ == "AddItemPage"
    assert page.name.text() == "Half done"
    assert page.form._widgets["host"].text() == "db.example.com"
    assert page.form._widgets["password"].text() == "s3cret-pw"
    assert page.visibility.value() == "public"
    assert win.sidebar._rows["draft:postgres"].property("selected")
    win.go_tools()
    win.back()                                         # history also returns to the draft
    assert win._page.name.text() == "Half done"


def test_new_replaces_the_draft(app, win):
    _fill_pg_draft(app, win)
    win.go_home()
    win.add_item("postgres")                           # "New" again
    assert win._page.name.text() == "" and win._page.form._widgets["password"].text() == ""
    assert len([d for d in win.ctx.drafts.list() if d["feature"] == "postgres"]) == 1


def test_creating_the_item_removes_the_draft(app, win):
    page = _fill_pg_draft(app, win)
    page.form._widgets["user"].setText("postgres")
    page._save()
    assert win.ctx.drafts.get("postgres") is None and "draft:postgres" not in win.sidebar._rows
    assert any(i.name == "Half done" for i in win.ctx.items.list())


def test_discard_draft_from_sidebar_menu(app, win):
    from ui.components.dropdown import Dropdown
    _fill_pg_draft(app, win)
    menu = win.sidebar._rows["draft:postgres"].findChildren(Dropdown)[0]
    menu.changed.emit("discard")
    assert win.ctx.drafts.get("postgres") is None and type(win._page).__name__ == "HomePage"


def test_snippet_copy_button_copies(app, win, monkeypatch):
    import ui.pages.add_item as add_page
    from ui.components.button import Button
    copied = []
    monkeypatch.setattr(add_page, "copy", lambda s: copied.append(s))
    win.add_item("postgres")                           # Supabase preset has a snippet
    btn = next(b for b in win._page.findChildren(Button) if b.text() == "Copy")
    QTest.mouseClick(btn, Qt.MouseButton.LeftButton)
    assert copied and "backup_reader" in copied[0]


def test_menu_labels_are_never_clipped(app, win):
    """'Clean up' showed as 'Clear': hidden on the Activity tab, the trigger re-measured
    itself without its icon and came back ~22 px too narrow."""
    from ui.components.dropdown import Dropdown
    item = win.ctx.items.list()[0]
    win.open_item(item.id)
    page = win._page
    page.backups = [object()]                          # pretend there is something to clean up
    app.processEvents()

    def check():
        for dd in [d for d in page.findChildren(Dropdown) if d._mode == "menu" and d.content.text()]:
            if dd.isHidden():
                continue
            lab = dd.content.label
            need = lab.fontMetrics().horizontalAdvance(lab.text())
            assert lab.width() >= need, f"{lab.text()!r} clipped: {lab.width()} < {need}"

    page.clear.setVisible(True)
    app.processEvents()
    check()
    for tab in ("activity", "backups", "activity", "backups"):
        page.tabs.set_value(tab)
        page.tab = tab
        page.clear.setVisible(tab == "backups")
        page.clear.updateGeometry()
        app.processEvents()
        check()



# ── internet awareness ──────────────────────────────────────────────────────
def test_offline_indicator_follows_the_connection(app, win):
    win.net._set(True)
    assert win.titlebar.offline_btn.isHidden()
    win.net._set(False)
    assert not win.titlebar.offline_btn.isHidden()
    win.net._set(True)
    assert win.titlebar.offline_btn.isHidden()


def test_no_backup_starts_offline(app, win, monkeypatch):
    import core.net
    import ui.shell.window as window_mod
    shown = []
    monkeypatch.setattr(core.net, "online", lambda *a, **k: False)
    monkeypatch.setattr(window_mod, "message", lambda *a, **k: shown.append(a[1]))
    item = win.ctx.items.list()[0]
    win.start_backup(item.id)
    assert not win.jobs.running(item.id) and shown == ["No internet connection"]
    assert not win.titlebar.offline_btn.isHidden()          # the fresh check also updates the icon


def test_going_offline_stops_running_backups(app, win, monkeypatch):
    cancelled = []
    item = win.ctx.items.list()[0]
    win.jobs._tasks[item.id] = type("T", (), {"cancel": lambda self: cancelled.append(1), "running": True})()
    win.net._set(True)
    win.net._set(False)
    win.jobs._tasks.clear()
    assert cancelled == [1]


def test_failure_dialog_waits_for_pages_to_update(app, win, monkeypatch):
    import ui.shell.window as window_mod
    shown = []
    monkeypatch.setattr(window_mod, "message", lambda *a, **k: shown.append(a[1]))
    item = win.ctx.items.list()[0]
    win.net._set(True)
    win._job_finished(item.id, False, RuntimeError("boom"))
    assert shown == [], "the modal must not open before the pages have reacted"
    app.processEvents()
    QTest.qWait(10)
    assert shown and "backup failed" in shown[0]
    shown.clear()
    win.net._set(False)                                     # offline: a quiet toast, no modal
    win._job_finished(item.id, False, RuntimeError("could not resolve host"))
    QTest.qWait(10)
    assert shown == []


def test_sidebar_rule_runs_full_height(app, win):
    """The sidebar divider continues through the title bar: one unbroken line, top to bottom."""
    from PySide6.QtCore import QPoint
    def column(): return win.titlebar.rule.mapTo(win, QPoint(0, 0)), win.sidebar_rule.mapTo(win, QPoint(0, 0))
    top, body = column()
    assert top.x() == body.x() and top.y() == 0
    assert top.y() + win.titlebar.rule.height() == body.y()
    assert body.y() + win.sidebar_rule.height() == win.height()
    img = win.grab().toImage()
    line = img.pixelColor(body.x(), win.height() // 2).rgb()
    assert {img.pixelColor(body.x(), y).rgb() for y in (2, win.titlebar.height() // 2, win.height() - 2)} == {line}
    win.toggle_sidebar()
    app.processEvents()
    assert not win.titlebar.rule.isVisible() and not win.sidebar_rule.isVisible()
    win.toggle_sidebar()
    app.processEvents()
    assert win.titlebar.rule.isVisible() and win.sidebar_rule.isVisible()
    assert column() == (top, body)
    # after the password screen (Ask password on login) the line is back too
    win.ctx.vault.lock()
    win._show_vault()
    app.processEvents()
    assert not win.titlebar.rule.isVisible()
    win.ctx.vault.unlock("correct horse battery")
    win.unlocked()
    app.processEvents()
    assert win.titlebar.rule.isVisible() and column() == (top, body)


# ── pinning ─────────────────────────────────────────────────────────────────
def _order(win):
    from ui.components.list_row import ListRow
    rows = [win.sidebar.list.itemAt(n).widget() for n in range(win.sidebar.list.count())]
    return [r.title.text() for r in rows if isinstance(r, ListRow)]


def _menu(win, item_id):
    from ui.components.dropdown import Dropdown
    return win.sidebar._rows[item_id].findChildren(Dropdown)[0]


def test_pin_from_row_menu_flat_list(app, win):
    win.ctx.settings.set("sidebar_group_by_feature", False)
    win.sidebar.refresh()
    assert _order(win) == ["Media", "Prod DB"]
    prod = next(i for i in win.ctx.items.list() if i.name == "Prod DB")
    _menu(win, prod.id).changed.emit("pin")
    assert _order(win) == ["Prod DB", "Media"]                   # pinned goes to the top
    values = {i.value for i in _menu(win, prod.id)._items if i.kind == "option"}
    assert "unpin" in values and "pin" not in values             # the menu now offers Unpin
    from ui.components.icon import Icon
    assert win.sidebar._rows[prod.id].findChildren(Icon)        # and the row shows a pin
    _menu(win, prod.id).changed.emit("unpin")
    assert _order(win) == ["Media", "Prod DB"]


def test_pin_stays_inside_its_group(app, win):
    win.ctx.items.create("postgres", "supabase", "Analytics", {"host": "h", "port": 5432, "database": "d",
                         "user": "u", "sslmode": "require"}, {"password": "p"})
    win.ctx.settings.set("sidebar_group_by_feature", True)
    win.sidebar.refresh()
    assert _order(win) == ["Analytics", "Prod DB", "Media"]       # postgres group, then s3 group
    prod = next(i for i in win.ctx.items.list() if i.name == "Prod DB")
    _menu(win, prod.id).changed.emit("pin")
    assert _order(win) == ["Prod DB", "Analytics", "Media"]       # top of its group, groups unchanged
    win.ctx.settings.set("sidebar_group_by_feature", False)
    win.sidebar.refresh()
    assert _order(win)[0] == "Prod DB"                             # same pin, flat list: top of all


def test_editing_does_not_unpin(app, win):
    win.ctx.settings.set("sidebar_group_by_feature", False)
    item = next(i for i in win.ctx.items.list() if i.name == "Media")
    _menu(win, item.id).changed.emit("pin")
    win.edit_item(item.id)
    win._page.name.setText("Media 2")
    win._page._save()
    assert win.ctx.items.get(item.id).pinned and _order(win)[0] == "Media 2"


def test_sidebar_row_gives_its_width_to_the_title(app, win):
    """The ⋮ menu takes the place of time/pin/status on hover: it never reserves width of its own."""
    from PySide6.QtCore import QPoint
    from ui.components.dropdown import Dropdown
    item = win.ctx.items.list()[0]
    win.ctx.items.log(item.id, "backup_ok")
    win.ctx.items.set_pinned(item.id, True)
    win.sidebar.refresh()
    app.processEvents()
    row = win.sidebar._rows[item.id]
    menu = row.findChildren(Dropdown)[0]
    before = row.title.width()
    assert not menu.isVisible() and row.info.isVisible()
    row._show_hover(True)
    app.processEvents()
    assert menu.isVisible() and not row.info.isVisible()
    assert row.title.width() == before                      # no jump when the menu appears
    row._show_hover(False)
    # the title's space ends where time / pin / status begin, with one small gap
    assert row.info.mapTo(row, QPoint(0, 0)).x() - (row.title.mapTo(row, QPoint(0, 0)).x() + before) <= 12
    # rows and the search line end at the same right edge, close to the divider
    right = lambda w: w.mapTo(win, QPoint(w.width(), 0)).x()
    new_btn = next(b for b in win.sidebar.findChildren(type(win.sidebar.theme_btn)) if b.toolTip() == "New item")
    assert right(new_btn) == right(row)
    assert win.sidebar_rule.mapTo(win, QPoint(0, 0)).x() - right(row) <= 16


@pytest.mark.parametrize("mode", ["dark", "light"])
@pytest.mark.parametrize("row_state", ["hover", "selected"])
def test_row_menu_button_shows_its_hover_on_any_row(app, win, mode, row_state):
    """The ⋮ button's hover must stand out from the row, whether the row is open or not."""
    from PySide6.QtCore import QPoint, Qt
    from PySide6.QtGui import QCursor
    from ui.components.dropdown import Dropdown
    from ui.components.layout import set_prop
    from ui.theme.manager import theme
    theme.set_mode(mode)
    item = win.ctx.items.list()[0]
    row = win.sidebar._rows[item.id]
    set_prop(row, row_state, True)
    row._show_hover(True)
    btn = row.findChildren(Dropdown)[0].button
    app.processEvents()

    def px(at):                                            # read from the row, so the button's own
        return row.grab().toImage().pixelColor(at).rgb()  # transparency shows what is under it
    row_bg = px(QPoint(3, row.height() // 2))
    edge = btn.mapTo(row, QPoint(3, btn.height() // 2))    # inside the button, off the icon
    assert px(edge) == row_bg                              # at rest it is part of the row
    for state in ("under_mouse", "open"):
        if state == "under_mouse":
            # hover as Qt decides it (cursor over the button + under-mouse flag), without sending
            # mouse events: synthetic moves leave Qt pointing at widgets of windows torn down later
            QCursor.setPos(btn.mapToGlobal(btn.rect().center()))
            btn.setAttribute(Qt.WidgetAttribute.WA_UnderMouse, True)
            btn.update()
        else:
            btn.setAttribute(Qt.WidgetAttribute.WA_UnderMouse, False)
            set_prop(btn, "open", True)
        app.processEvents()
        assert px(edge) != row_bg, f"{state} on a {row_state} row in {mode}"
    set_prop(btn, "open", False)
    QCursor.setPos(0, 0)


def test_quit_now_skips_the_backup_question_and_closes(app, win, monkeypatch):
    """Ctrl+C while a backup runs: no dialog, the backup is cancelled, the window closes."""
    import ui.shell.window as window_mod
    monkeypatch.setattr(win.jobs, "any_running", lambda: True)
    monkeypatch.setitem(win.jobs._tasks, "x", None)
    cancelled = []
    monkeypatch.setattr(win.jobs, "cancel", lambda i: cancelled.append(i))
    monkeypatch.setattr(window_mod, "confirm", lambda *a, **k: pytest.fail("Ctrl+C must not ask"))
    monkeypatch.setattr(QApplication, "quit", lambda *a: None)   # the test app keeps running
    win.quit_now()
    app.processEvents()
    assert not win.isVisible() and cancelled == ["x"]
