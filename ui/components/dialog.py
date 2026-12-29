"""
Modal dialogs drawn inside the app window: a scrim over the window and a
centred card. Helpers: confirm(), ask_password(), ask_text(), message().

Behaviour, for every dialog:
  • closes only through its own buttons, the X in the corner, or Esc -
    a click on the scrim never closes it
  • Enter in a field moves to the next field; Enter in the last field (or
    with no field focused) presses the primary button, if it is enabled
  • no Qt "auto-default" buttons: Enter can never hit Cancel by accident
"""
from __future__ import annotations

from PySide6.QtCore import QEvent, QRect, Qt
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QDialog, QFrame, QLineEdit, QPushButton, QVBoxLayout, QWidget

from ui.components.button import Button, IconButton
from ui.components.icon import Icon
from ui.components.input import TextInput
from ui.components.layout import hbox, text, vbox
from ui.theme.manager import theme
from ui.theme.tokens import SPACE

ENTER = (Qt.Key.Key_Return, Qt.Key.Key_Enter)


def _rgba(s: str) -> QColor:
    if s.startswith("rgba"):
        r, g, b, a = (int(float(x)) for x in s[5:-1].split(","))
        return QColor(r, g, b, a)
    return QColor(s)


class Dialog(QDialog):
    def __init__(self, parent: QWidget, title: str, body: str = "", icon: str | None = None,
                 tone: str = "text_2", width: int = 440):
        top = parent.window()
        super().__init__(top)
        self.setWindowFlags(Qt.WindowType.Dialog | Qt.WindowType.FramelessWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setModal(True)
        self.setGeometry(QRect(top.mapToGlobal(top.rect().topLeft()), top.size()))
        self._fields: list[QLineEdit] = []
        self.primary: Button | None = None

        self.card = QFrame()
        self.card.setProperty("t9", "dialog")
        self.card.setFixedWidth(width)
        p = SPACE["xl"]
        self.content = vbox(spacing="md", margins=(p, SPACE["lg"], SPACE["lg"], SPACE["lg"]))
        head = hbox(spacing="gap")
        if icon:
            head.addWidget(Icon(icon, 20, tone), 0, Qt.AlignmentFlag.AlignVCenter)
        head.addWidget(text(title, "h3", wrap=True), 1)
        self.close_btn = IconButton("x", "Close  (Esc)", self.reject, size="sm")
        head.addWidget(self.close_btn, 0, Qt.AlignmentFlag.AlignTop)
        self.content.addLayout(head)
        inner = vbox(spacing="md", margins=(0, 0, SPACE["xl"] - SPACE["lg"], 0))
        if body:
            inner.addWidget(text(body, "muted", wrap=True, select=True))
        self.extra = vbox(spacing="sm")
        inner.addLayout(self.extra)
        self.buttons = hbox("stretch", spacing="sm", margins=(0, SPACE["sm"], 0, 0))
        inner.addLayout(self.buttons)
        self.content.addLayout(inner)
        self.card.setLayout(self.content)

        outer = QVBoxLayout(self)
        outer.addStretch(1)
        outer.addLayout(hbox("stretch", self.card, "stretch"))
        outer.addStretch(2)

    # ── building ─────────────────────────────────────────────────────────────
    def add_field(self, field: QLineEdit) -> QLineEdit:
        """Add an input; it takes part in Enter-to-next-field."""
        self._fields.append(field)
        field.installEventFilter(self)
        self.extra.addWidget(field)
        return field

    def add_button(self, label: str, variant: str = "secondary", result: int | None = None,
                   icon: str | None = None, default: bool = False) -> Button:
        """default=True marks the primary button (the one Enter presses)."""
        b = Button(label, icon, variant)
        b.clicked.connect(lambda: self.done(result if result is not None else 1))
        if default:
            self.primary = b
        self.buttons.addWidget(b)
        return b

    # ── keyboard ─────────────────────────────────────────────────────────────
    def _press_primary(self) -> None:
        if self.primary is not None and self.primary.isEnabled():
            self.primary.click()

    def eventFilter(self, obj, e) -> bool:
        if obj in self._fields and e.type() == QEvent.Type.KeyPress and e.key() in ENTER:
            i = self._fields.index(obj)
            if i < len(self._fields) - 1:
                self._fields[i + 1].setFocus()
            else:
                self._press_primary()
            return True
        return super().eventFilter(obj, e)

    def keyPressEvent(self, e) -> None:
        if e.key() in ENTER:
            self._press_primary()
            return
        super().keyPressEvent(e)                     # Esc → reject

    def showEvent(self, e) -> None:
        for b in self.findChildren(QPushButton):     # Qt would make the first button auto-default
            b.setAutoDefault(False)
            b.setDefault(False)
        super().showEvent(e)
        if self._fields:
            self._fields[0].setFocus()
        else:
            self.setFocus()

    def paintEvent(self, _e) -> None:
        p = QPainter(self)
        p.fillRect(self.rect(), _rgba(theme.p["scrim"]))
        p.end()


def confirm(parent, title: str, body: str = "", confirm_label: str = "Confirm",
            danger: bool = False, icon: str | None = None) -> bool:
    d = Dialog(parent, title, body, icon or ("triangle-alert" if danger else None), "err" if danger else "text_2")
    d.add_button("Cancel", "ghost", 0)
    d.add_button(confirm_label, "danger-solid" if danger else "primary", 1, default=True)
    return d.exec() == 1


def message(parent, title: str, body: str = "", tone: str = "info") -> None:
    icon = {"info": "info", "err": "circle-x", "ok": "circle-check", "warn": "triangle-alert"}[tone]
    t = {"info": "text_2", "err": "err", "ok": "ok", "warn": "warn"}[tone]
    d = Dialog(parent, title, body, icon, t, width=480)
    d.add_button("OK", "primary", 1, default=True)
    d.exec()


def ask_text(parent, title: str, body: str = "", placeholder: str = "", secret: bool = False,
             confirm_label: str = "Continue", value: str = "") -> str | None:
    d = Dialog(parent, title, body, "key-round" if secret else None)
    field = d.add_field(TextInput(value, placeholder, secret=secret))
    d.add_button("Cancel", "ghost", 0)
    go = d.add_button(confirm_label, "primary", 1, default=True)
    go.setEnabled(bool(value))
    field.textChanged.connect(lambda t: go.setEnabled(bool(t)))
    return field.text() if d.exec() == 1 and field.text() else None


def ask_password(parent, title: str = "Master password", body: str = "") -> str | None:
    return ask_text(parent, title, body, "Password", secret=True, confirm_label="Unlock")
