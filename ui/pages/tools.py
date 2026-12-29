"""
Tools page: install, update, verify and remove external tools (pg_dump …).
Specs come from the enabled engines; nothing is listed by hand.
"""
from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFileDialog, QWidget

from core.tools import InstalledTool, RemoteVersion, ToolSpec, vkey
from shared import fmt
from ui import tasks
from ui.actions import open_path
from ui.components.badge import Badge
from ui.components.button import Button, IconButton
from ui.components.dialog import confirm, message
from ui.components.dropdown import Dropdown, DropdownItem
from ui.components.icon import Icon
from ui.components.layout import Card, Divider, Notice, Scroll, clear_layout, hbox, text, vbox
from ui.components.list_row import ListRow
from ui.components.progress import ProgressLine
from ui.components.toast import toast

REMOTE_OK = sys.platform == "win32"


class ToolCard(Card):
    def __init__(self, page: "ToolsPage", spec: ToolSpec):
        super().__init__(pad="xl", spacing="md")
        self.page, self.spec, self.tools = page, spec, page.ctx.tools
        self.remote: list[RemoteVersion] = []

        self.install = Dropdown([DropdownItem("__loading", "Loading versions…", "loader", disabled=True)],
                                mode="menu", label="Install", icon="download", on_change=self._install_choice,
                                align="right", popup_width=300)
        self.add(hbox(Icon("terminal", 20, "text"),
                      vbox(text(spec.name, "h3"), text(" · ".join(spec.executables), "mono"), spacing="xxs"),
                      "stretch", self.install, spacing="gap"))
        self.progress = ProgressLine()
        self.add(self.progress)
        self.add(Divider())
        self.rows = vbox(spacing="xxs")
        self.add(self.rows)
        self.system: list[tuple[Path, str]] = []
        self._error = ""
        self.refresh()
        self._remote_ok = False
        self._load_system()
        if REMOTE_OK:                                  # official downloads exist for Windows only
            self._load_remote()
            page.win.net.changed.connect(self._net_changed)

    # ── data ─────────────────────────────────────────────────────────────────
    def _net_changed(self, online: bool) -> None:
        if online and not self._remote_ok:
            self._load_remote()                       # back online: fetch the list we missed
        elif not online and not self._remote_ok:
            self._fill_menu(error="offline")

    def _load_system(self) -> None:
        def done(found):
            self.system = found
            self._fill_menu(self._error)
        tasks.run(lambda *_: self.tools.system_found(self.spec.id), done, lambda _e: None)

    def _load_remote(self) -> None:
        if self.page.win.net.online is False:
            self._fill_menu(error="offline")
            return

        def done(vs):
            self.remote = vs
            self._remote_ok = True
            self._fill_menu()
            self.refresh()

        def fail(e):
            self.remote = []
            self._error = str(e)
            self._fill_menu(error=str(e))

        tasks.run(lambda *_: self.spec.remote_versions(), done, fail)

    def _fill_menu(self, error: str = "") -> None:
        self._error = error
        items = []
        # 1. what the OS already has (linked, kept current by the package manager)
        items.append(DropdownItem(kind="header", label="On this system"))
        for folder, version in self.system:
            items.append(DropdownItem(f"sys:{folder}", f"Use system {version}", "link", str(folder)))
        if not self.system:
            hint = ("Install postgresql-client with your package manager, e.g. "
                    "sudo apt install postgresql-client-17" if not REMOTE_OK else "No PostgreSQL installation found")
            items.append(DropdownItem("__none", "None found", "search-x", hint, disabled=True))
        # 2. official downloads (Windows)
        if REMOTE_OK:
            items.append(DropdownItem(kind="header", label="Download official build"))
            if error == "offline":
                items.append(DropdownItem("__x", "Offline", "wifi-off", "Connect to the internet to download",
                                          disabled=True))
            elif error:
                items.append(DropdownItem("__x", "Version list unavailable", "wifi-off", error[:80], disabled=True))
            for i, v in enumerate(r for r in self.remote if r.supported):
                items.append(DropdownItem(v.version, f"PostgreSQL {v.version}", "download",
                                          "latest" if i == 0 else "supported"))
        # 3. by hand
        items.append(DropdownItem(kind="separator"))
        if REMOTE_OK:
            items.append(DropdownItem("__zip", "From .zip archive…", "file-archive",
                                      "An official binaries zip you downloaded"))
        items.append(DropdownItem("__folder", "Copy from folder…", "folder", "A bin folder on this PC (copied into T9)"))
        self.install.set_items(items)

    def _newer_for(self, t: InstalledTool) -> RemoteVersion | None:
        same = [r for r in self.remote if r.major == t.major]
        return same[0] if same and vkey(same[0].version) > vkey(t.version) else None

    def refresh(self) -> None:
        clear_layout(self.rows)
        installed = self.tools.installed(self.spec.id)
        if not installed:
            self.rows.addWidget(Notice("Not installed. Engines that need it will ask before backing up.", "info"))
            return
        for t in installed:
            tone = {"ok": "ok", "broken": "err"}.get(t.status, "neutral")
            trailing = [Badge(t.status if t.status != "ok" else "ready", tone)]
            newer = self._newer_for(t)
            if newer and REMOTE_OK:
                trailing.append(Button(f"Update to {newer.version}", "arrow-up", "secondary", "sm",
                                       on_click=lambda tt=t, nv=newer: self._update(tt, nv)))
            elif newer:
                trailing.append(Badge(f"{newer.version} available", "warn"))
            trailing += [
                IconButton("shield-check", "Verify files", lambda tt=t: self._verify(tt), size="sm"),
                IconButton("folder-open", "Open folder", lambda tt=t: open_path(tt.path), size="sm"),
                IconButton("trash-2", "Remove", lambda tt=t: self._remove(tt), size="sm"),
            ]
            src = t.doc.get("source", "")
            sub = f"{Path(src).name if '://' in src else src}"
            when = fmt.ago_text(t.doc.get("installed_utc"))
            row = ListRow(f"{self.spec.name} {t.version}" + ("  (system)" if t.linked else ""), sub, when,
                          leading=Icon("link" if t.linked else "package", 16, "text_2"),
                          trailing=trailing, mono_subtitle=True)
            if t.problem:
                row.setToolTip(t.problem)
            self.rows.addWidget(row)

    # ── actions ──────────────────────────────────────────────────────────────
    def _run(self, label: str, fn, ok_msg: str) -> None:
        self.progress.start(label)
        self.install.setEnabled(False)

        def done(res):
            toast(self, ok_msg.format(v=getattr(res, "version", "")), "ok")
            self.page.win.tools_changed()

        def fail(e):
            message(self, "Install failed", str(e), "err")

        def fin():
            self.progress.stop()
            self.install.setEnabled(True)
            self.refresh()

        tasks.run(lambda prog, _c: fn(prog), done, fail, self.progress.update_progress, on_finally=fin)

    def _install_choice(self, choice: str) -> None:
        if choice.startswith("sys:"):
            folder = Path(choice[4:])
            self._run("Linking…", lambda p: self.tools.link_system(self.spec.id, folder), "Linked {v}")
        elif choice == "__zip":
            path, _ = QFileDialog.getOpenFileName(self, "Choose binaries zip", "", "Zip archives (*.zip)")
            if path:
                self._run("Reading archive…", lambda p: self.tools.install_archive(self.spec.id, Path(path), p),
                          "Installed {v}")
        elif choice == "__folder":
            path = QFileDialog.getExistingDirectory(self, "Choose the folder containing the binaries")
            if path:
                self._run("Copying…", lambda p: self.tools.install_folder(self.spec.id, Path(path), p), "Installed {v}")
        elif not choice.startswith("__"):
            if not self.page.win.require_online("download tools"):
                return
            self._run(f"Installing {choice}…", lambda p: self.tools.install_remote(self.spec.id, choice, p),
                      "Installed {v}")

    def _update(self, old: InstalledTool, new: RemoteVersion) -> None:
        if not self.page.win.require_online("download tools"):
            return
        def work(p):
            t = self.tools.install_remote(self.spec.id, new.version, p)
            if t.version != old.version:
                self.tools.remove(self.spec.id, old.version)
            return t
        self._run(f"Updating to {new.version}…", work, "Updated to {v}")

    def _verify(self, t: InstalledTool) -> None:
        def done(res: InstalledTool):
            if res.status == "ok":
                toast(self, f"{t.version}: all files intact", "ok")
            else:
                message(self, "Verification failed", f"{t.version}: {res.problem}\nReinstall it from the Install menu.",
                        "err")
            self.refresh()
        tasks.run(lambda *_: self.tools.verify(self.spec.id, t.version), done,
                  lambda e: message(self, "Verification failed", str(e), "err"))

    def _remove(self, t: InstalledTool) -> None:
        body = ("Only T9's link is removed; the system installation stays as it is." if t.linked
                else "Backups are not affected. You can reinstall it any time.")
        if confirm(self, f"Remove {self.spec.name} {t.version}?", body, "Remove", danger=True):
            self.tools.remove(self.spec.id, t.version)
            self.refresh()
            self.page.win.tools_changed()


class ToolsPage(QWidget):
    def __init__(self, win, parent=None):
        super().__init__(parent)
        self.win, self.ctx = win, win.ctx
        self.setProperty("t9", "page")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.scroll = Scroll(max_width=900)
        self.setLayout(vbox(self.scroll))
        self.scroll.add(text("Tools", "h1"))
        self.scroll.add(text("External programs the engines use. Nothing is bundled or installed until you "
                             "ask; installs live in the T9 folder and stay until you remove them.", "muted", wrap=True))
        specs = list(self.ctx.tools.specs.values())
        for spec in specs:
            self.scroll.add(ToolCard(self, spec))
        if not specs:
            self.scroll.add(Notice("No enabled engine needs external tools.", "info"))
