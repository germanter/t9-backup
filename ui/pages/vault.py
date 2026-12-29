"""
Vault page: first-run master password setup, or unlock.
Argon2id runs on a worker thread so the window never freezes.
"""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QVBoxLayout, QWidget

from central.config import APP
from core.vault import MIN_LEN, strength
from ui import tasks
from ui.components.button import Button
from ui.components.input import TextInput
from ui.components.layout import Notice, hbox, text, vbox
from ui.components.logo import Logo
from ui.theme.tokens import SPACE

class VaultPage(QWidget):
    def __init__(self, win, parent=None):
        super().__init__(parent)
        self.win = win
        self.vault = win.ctx.vault
        self.setProperty("t9", "page")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.setup_mode = not self.vault.exists

        col = QVBoxLayout()
        col.setSpacing(SPACE["md"])
        col.addWidget(Logo(96), 0, Qt.AlignmentFlag.AlignHCenter)
        col.addSpacing(SPACE["md"])
        title = "Create your master password" if self.setup_mode else f"Unlock {APP['name']}"
        col.addWidget(text(title, "h1", align=Qt.AlignmentFlag.AlignCenter))
        sub = ("One password encrypts every backup. It is never stored - keep it in your password manager."
               if self.setup_mode else "Enter your master password.")
        col.addWidget(text(sub, "muted", wrap=True, align=Qt.AlignmentFlag.AlignCenter))
        col.addSpacing(SPACE["md"])

        self.pw = TextInput(placeholder="Master password", secret=True, on_submit=self._submit,
                            on_change=self._on_change)
        col.addWidget(self.pw)
        self.pw2 = None
        self.meter = text("", "faint")
        if self.setup_mode:
            self.pw2 = TextInput(placeholder="Repeat password", secret=True, on_submit=self._submit,
                                 on_change=self._on_change)
            col.addWidget(self.pw2)
            col.addWidget(self.meter)
        self.error = text("", "error", wrap=True)
        self.error.hide()
        col.addWidget(self.error)

        label = "Create vault" if self.setup_mode else "Unlock"
        self.go = Button(label, "arrow-right", "primary", on_click=self._submit, icon_right=True)
        col.addWidget(self.go)
        if self.setup_mode:
            col.addSpacing(SPACE["sm"])
            col.addWidget(Notice(
                "There is no recovery. Lose this password and every backup is unreadable - by design. "
                "Backups need only this password, so they survive a dead PC.", "warn"))

        box = QWidget()
        box.setLayout(col)
        box.setFixedWidth(400)
        self.setLayout(vbox("stretch", hbox("stretch", box, "stretch"), "stretch", "stretch"))
        self._on_change()

    def showEvent(self, e) -> None:
        super().showEvent(e)
        self.pw.setFocus()

    def _on_change(self, *_):
        self.error.hide()
        if self.setup_mode:
            tone, msg = strength(self.pw.text())
            match = self.pw2.text() == self.pw.text()
            if self.pw.text() and self.pw2.text() and not match:
                tone, msg = "err", "Passwords do not match"
            self.meter.setText(msg if self.pw.text() else f"Minimum {MIN_LEN} characters")
            self.go.setEnabled(tone != "err" and match and bool(self.pw.text()))

    def _fail(self, msg: str) -> None:
        self.error.setText(msg)
        self.error.show()
        self.go.setEnabled(True)
        self.go.setText("Create vault" if self.setup_mode else "Unlock")
        self.pw.setFocus()
        self.pw.selectAll()

    def _submit(self) -> None:
        pw = self.pw.text()
        if not pw or not self.go.isEnabled():
            return
        self.go.setEnabled(False)
        self.go.setText("Deriving key…")

        if self.setup_mode:
            tasks.run(lambda *_: self.vault.create(pw),
                      on_done=lambda _: self.win.unlocked(),
                      on_error=lambda e: self._fail(str(e)))
        else:
            tasks.run(lambda *_: self.vault.unlock(pw),
                      on_done=lambda ok: self.win.unlocked() if ok else self._fail("Wrong password."),
                      on_error=lambda e: self._fail(str(e)))
