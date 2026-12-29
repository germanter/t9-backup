"""
Renders a feature's declared fields with the standard components. Features
never touch Qt; adding an engine needs no UI code.
"""
from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QGridLayout, QWidget

from core.feature import Feature, Field, Preset
from ui.components.dropdown import Dropdown
from ui.components.input import TextArea, TextInput
from ui.components.layout import hbox, text, vbox
from ui.components.toggle import Toggle
from ui.theme.tokens import SPACE

SAVED = "•••••••• saved - leave empty to keep"


class FeatureForm(QWidget):
    changed = Signal()                       # any field edited (drives draft autosave)

    def __init__(self, feature: Feature, values: dict | None = None, saved_secrets: set[str] | None = None,
                 parent=None):
        super().__init__(parent)
        self.feature = feature
        self._saved = saved_secrets or set()
        self._widgets: dict[str, QWidget] = {}
        self._errors: dict[str, object] = {}
        grid = QGridLayout(self)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(SPACE["lg"])
        grid.setVerticalSpacing(SPACE["md"] + 2)
        grid.setColumnMinimumWidth(0, 150)
        grid.setColumnStretch(1, 1)
        values = values or {}
        for row, f in enumerate(feature.fields):
            w = self._make(f, values.get(f.key, f.default))
            self._widgets[f.key] = w
            self._watch(w)
            label = text(f.label + (" *" if f.required and f.kind != "bool" else ""), "muted")
            grid.addWidget(label, row, 0, Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
            label.setContentsMargins(0, 8 if f.kind != "bool" else 2, 0, 0)
            col = vbox(spacing="xs")
            col.addWidget(w, 0, Qt.AlignmentFlag.AlignLeft if f.kind == "bool" else Qt.AlignmentFlag(0))
            err = text("", "error")
            err.hide()
            self._errors[f.key] = err
            col.addWidget(err)
            if f.help:
                col.addWidget(text(f.help, "faint", wrap=True))
            grid.addLayout(col, row, 1)

    def _watch(self, w: QWidget) -> None:
        if isinstance(w, Toggle):
            w.toggled.connect(lambda *_: self.changed.emit())
        elif isinstance(w, Dropdown):
            w.changed.connect(lambda *_: self.changed.emit())
        else:
            w.textChanged.connect(lambda *_: self.changed.emit())

    def set_secrets(self, values: dict[str, str]) -> None:
        """Refill secret fields (a resumed draft)."""
        for f in self.feature.fields:
            if f.secret and values.get(f.key):
                self._widgets[f.key].setText(values[f.key])

    def _make(self, f: Field, value) -> QWidget:
        if f.kind == "bool":
            return Toggle(bool(value))
        if f.kind == "choice":
            return Dropdown(list(f.choices), value if value is not None else (f.choices[0][0] if f.choices else None))
        if f.kind == "multiline":
            return TextArea(str(value or ""), f.placeholder, mono=f.mono)
        if f.kind == "secret":
            ph = SAVED if f.key in self._saved else (f.placeholder or "")
            return TextInput("", ph, secret=True, mono=True)
        return TextInput("" if value is None else str(value), f.placeholder, mono=f.mono, integer=f.kind == "int")

    def apply_preset(self, preset: Preset | None) -> None:
        if preset is None:
            return
        for f in self.feature.fields:
            w = self._widgets[f.key]
            if f.key in preset.defaults:
                self._set(f, w, preset.defaults[f.key])
            if isinstance(w, TextInput) and f.kind != "secret":
                w.setPlaceholderText(preset.placeholders.get(f.key, f.placeholder))

    def _set(self, f: Field, w: QWidget, v) -> None:
        if isinstance(w, Toggle):
            w.setChecked(bool(v))
        elif isinstance(w, Dropdown):
            w.set_value(v)
        elif isinstance(w, (TextInput, TextArea)) and f.kind != "secret":
            w.setPlainText(str(v)) if isinstance(w, TextArea) else w.setText(str(v))

    def collect(self, validate: bool = True) -> tuple[dict, dict, bool]:
        """Returns (config, secrets, ok). Empty saved secrets are left out = keep."""
        config, secrets, ok = {}, {}, True
        for f in self.feature.fields:
            w = self._widgets[f.key]
            if isinstance(w, Toggle):
                v = w.isChecked()
            elif isinstance(w, Dropdown):
                v = w.value()
            else:
                v = w.text().strip()
            missing = f.required and f.kind not in ("bool",) and v in ("", None) and not (
                f.secret and f.key in self._saved)
            bad_int = f.kind == "int" and v not in ("", None) and not str(v).isdigit()
            err = self._errors[f.key]
            if validate and (missing or bad_int):
                ok = False
                err.setText("Required" if missing else "Must be a number")
                err.show()
                if isinstance(w, TextInput):
                    w.set_invalid(True)
            else:
                err.hide()
                if isinstance(w, TextInput):
                    w.set_invalid(False)
            if f.kind == "int" and v not in ("", None) and str(v).isdigit():
                v = int(v)
            if f.secret:
                if v:
                    secrets[f.key] = v
            else:
                config[f.key] = v
        return config, secrets, ok
