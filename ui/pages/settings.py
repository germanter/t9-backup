"""
Settings - one file, every section: appearance, data root, security,
engines, about. Locked decisions (central/config.py) are shown, not editable.
"""
from __future__ import annotations

import platform
import sys

import PySide6
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QWidget

from assets.lucide_icons import VERSION as LUCIDE_VERSION
from central.config import APP, FEATURES, ROOT, THEME, version_str
from core import backups, creds
from core.root import slot_name
from core.vault import strength
from ui import tasks
from ui.actions import copy, open_path
from ui.components.badge import Badge
from ui.components.button import Button
from ui.components.dialog import Dialog, confirm, message
from ui.components.dropdown import Dropdown
from ui.components.input import TextInput
from ui.components.layout import Card, Divider, Notice, Scroll, hbox, text, vbox
from ui.components.progress import ProgressLine
from ui.components.toast import toast
from ui.components.toggle import Toggle
from ui.theme.manager import theme


def _row(title: str, desc: str, *controls) -> object:
    row = hbox(spacing="lg")
    row.addLayout(vbox(text(title, "strong"), text(desc, "faint", wrap=True) if desc else None, spacing="xxs"), 1)
    for c in controls:
        row.addWidget(c, 0, Qt.AlignmentFlag.AlignVCenter)
    return row


def _section(title: str, *rows) -> Card:
    card = Card(text(title.upper(), "caption"), pad="xl", spacing="lg")
    for i, r in enumerate(rows):
        if i:
            card.add(Divider())
        card.add(r)
    return card


class SettingsPage(QWidget):
    def __init__(self, win, parent=None):
        super().__init__(parent)
        self.win, self.ctx = win, win.ctx
        self.setProperty("t9", "page")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.scroll = Scroll(max_width=820)
        self.setLayout(vbox(self.scroll))
        self.scroll.add(text("Settings", "h1"))
        self.scroll.add(self._appearance())
        self.scroll.add(self._data())
        self.scroll.add(self._security())
        self.scroll.add(self._engines())
        self.scroll.add(self._about())

    # ── appearance ───────────────────────────────────────────────────────────
    def _appearance(self) -> Card:
        if theme.can_switch:
            mode = Dropdown([("dark", "Dark", "moon"), ("light", "Light", "sun"), ("system", "System", "monitor")],
                            theme.setting, self._set_theme, width=180)
        else:
            mode = Badge(f"Locked · {THEME['default']}")
        group = Toggle(self.ctx.settings.get("sidebar_group_by_feature"), self._set_group)
        return _section("Appearance",
                        _row("Theme", "" if theme.can_switch else "Fixed in central/config.py (THEME).", mode),
                        _row("Group sidebar by engine", "Show items under PostgreSQL, S3 … headings.", group))

    def _set_theme(self, mode: str) -> None:
        theme.set_mode(mode)
        self.ctx.settings.set("theme_mode", mode)

    def _set_group(self, on: bool) -> None:
        self.ctx.settings.set("sidebar_group_by_feature", on)
        self.win.refresh_sidebar()

    # ── data root ────────────────────────────────────────────────────────────
    def _data(self) -> Card:
        r = self.ctx.root
        path = text(str(r.path), "mono", select=True)
        rows = [
            hbox(vbox(hbox(text("Data folder", "strong"), Badge("signed", "ok"), "stretch", spacing="sm"),
                      path, spacing="xs"), "stretch",
                 Button("Copy", "copy", "ghost", "sm", lambda: (copy(str(r.path)), toast(self, "Path copied", "ok"))),
                 Button("Open", "folder-open", "secondary", "sm", lambda: open_path(r.path)), spacing="sm"),
        ]
        if r.slot > 0:
            taken = ", ".join(slot_name(i) for i in range(r.slot))
            rows.append(Notice(f"Using {r.name}: {taken} exist{'s' if r.slot == 1 else ''} but "
                               f"{'is' if r.slot == 1 else 'are'} not signed by T9, so "
                               f"{'it was' if r.slot == 1 else 'they were'} left untouched.", "info"))
        if r.other_signed:
            rows.append(Notice("Other signed T9 folders were found and ignored: "
                               + ", ".join(p.name for p in r.other_signed) + ". The lowest slot wins.", "warn"))
        rows.append(_row("Signature", f"Empty file named {ROOT['signature']} marks this folder as T9's. "
                         "Deletes outside a signed folder are refused.", ))
        return _section("Data", *rows)

    # ── security ─────────────────────────────────────────────────────────────
    def _security(self) -> Card:
        self.pw_progress = ProgressLine()
        backend = (("Windows DPAPI", "ok") if creds.BACKEND == "dpapi"
                   else ("Key file · this user + PC", "neutral"))
        return _section(
            "Security",
            vbox(_row("Master password", "Encrypts every backup. Changing it re-wraps each backup's key - "
                      "fast, no re-encryption.",
                      Button("Change…", "key-round", "secondary", "sm", self._change_password)),
                 self.pw_progress, spacing="sm"),
            _row("Ask password on login", "Off: T9 opens without asking. The key is then kept sealed to this "
                 "user and PC. Decrypting a backup always asks.",
                 Toggle(self.ctx.settings.get("ask_password_on_login"), self._set_ask_password)),
            _row("Credentials", "Connection secrets are sealed per field with a random salt.",
                 Badge(*backend),
                 Button("Re-seal", "refresh-cw", "ghost", "sm", self._reseal)),
        )

    def _change_password(self) -> None:
        if self.win.jobs.any_running():
            message(self, "Backup running", "Wait for running backups to finish first.", "warn")
            return
        d = Dialog(self, "Change master password", "All backups stay readable. Old password stops working.",
                   "key-round", width=460)
        cur = TextInput(placeholder="Current password", secret=True)
        new = TextInput(placeholder="New password", secret=True)
        rep = TextInput(placeholder="Repeat new password", secret=True)
        for w in (cur, new, rep):
            d.add_field(w)
        hint = text("", "faint")
        d.extra.addWidget(hint)
        d.add_button("Cancel", "ghost", 0)
        go = d.add_button("Change password", "primary", 1, default=True)

        def check(*_):
            tone, msg = strength(new.text())
            if rep.text() and rep.text() != new.text():
                tone, msg = "err", "Passwords do not match"
            hint.setText(msg if new.text() else "")
            go.setEnabled(bool(cur.text()) and tone != "err" and rep.text() == new.text())
        for w in (cur, new, rep):
            w.textChanged.connect(check)
        check()
        if d.exec() != 1:
            return
        files = backups.all_encrypted_files(self.ctx.root.sub("items"))
        self.pw_progress.start(f"Re-wrapping {len(files)} backup file(s)…")
        old_pw, new_pw = cur.text(), new.text()

        def work(prog, _c):
            return self.ctx.vault.change_password(old_pw, new_pw, files,
                                                  lambda i, n, name: prog(i / max(1, n), f"{i}/{n} · {name}"))

        tasks.run(work,
                  lambda n: toast(self, f"Password changed · {n} file(s) re-wrapped", "ok"),
                  lambda e: message(self, "Password not changed", str(e), "err"),
                  self.pw_progress.update_progress, on_finally=self.pw_progress.stop)

    def _set_ask_password(self, on: bool) -> None:
        if on:
            self.ctx.vault.forget()
        else:
            self.ctx.vault.remember()
        self.ctx.settings.set("ask_password_on_login", on)
        toast(self, "T9 will ask for the password on start" if on else "T9 will open without asking", "ok")

    def _reseal(self) -> None:
        if confirm(self, "Re-seal all credentials?", "Every stored secret is decrypted and sealed again "
                   "with fresh random salts. Values do not change.", "Re-seal"):
            n = self.ctx.creds.reseal_all()
            toast(self, f"{n} secret(s) re-sealed", "ok")

    # ── engines ──────────────────────────────────────────────────────────────
    def _engines(self) -> Card:
        rows = []
        for fid, cfg in FEATURES.items():
            feat = self.ctx.registry.get(fid)
            if fid in self.ctx.registry.failed:
                badge = Badge("failed", "err")
            elif feat:
                badge = Badge("enabled", "ok")
            else:
                badge = Badge("disabled")
            rows.append(_row(feat.name if feat else fid, cfg["module"], badge))
        rows.append(text("Engines are switched in central/config.py (FEATURES). Items of a disabled engine "
                         "stay on disk and their backups remain decryptable.", "faint", wrap=True))
        return _section("Engines", *rows)

    # ── about ────────────────────────────────────────────────────────────────
    def _about(self) -> Card:
        facts = [
            ("Version", version_str()),
            ("Python", platform.python_version()),
            ("Qt / PySide", PySide6.__version__),
            ("Icons", f"Lucide {LUCIDE_VERSION}"),
            ("Platform", f"{platform.system()} {platform.release()} · {'frozen' if getattr(sys, 'frozen', False) else 'source'}"),
        ]
        grid = vbox(spacing="xs")
        for k, v in facts:
            grid.addLayout(hbox(text(k, "muted"), "stretch", text(v, "mono", select=True)))
        return _section(f"About {APP['full_name']}", grid)
