"""
Add / edit an item: preset → name → engine form → test → save.
The right column shows the preset's hints and setup snippet.

A new item is always a draft (core/drafts.py): every edit is saved, so
leaving the page loses nothing; the sidebar row brings it back.
"""
from __future__ import annotations

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QWidget

from core.feature import Feature
from core.items import Item
from ui import tasks
from ui.actions import copy, open_url
from ui.components.button import Button
from ui.components.dropdown import Dropdown
from ui.components.form import FeatureForm
from ui.components.icon import Icon
from ui.components.icon_label import IconLabel
from ui.components.input import CodeBlock, TextInput
from ui.components.layout import Card, Divider, Notice, Scroll, clear_layout, hbox, text, vbox
from ui.components.toast import toast
from ui.theme.tokens import SPACE


AUTOSAVE_MS = 300


class AddItemPage(QWidget):
    def __init__(self, win, feature: Feature, item: Item | None = None, draft: dict | None = None, parent=None):
        super().__init__(parent)
        self.win, self.ctx, self.feature, self.item = win, win.ctx, feature, item
        self.setProperty("t9", "page")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        editing = item is not None
        self.draft = None if editing else (draft or self.ctx.drafts.new(feature.id, None))
        fresh = not editing and not self.draft.get("config")

        self.scroll = Scroll(max_width=1060)
        self.setLayout(vbox(self.scroll))

        # header
        self.scroll.add(hbox(IconLabel(f"Edit {item.name}" if editing else f"New {feature.name} item",
                                       feature.icon, 22, role="h1", icon_tone="text"), "stretch"))
        self.scroll.add(text(feature.description, "muted", wrap=True))

        # left column: form
        presets = [(p.id, p.name, p.icon or None) for p in feature.presets]
        default = feature.presets[0].id if feature.presets else None
        start = item.preset if editing else (self.draft.get("preset") or default)
        self.preset = Dropdown(presets, start, self._preset_changed, icon="layers")
        self.name = TextInput(item.name if editing else self.draft.get("name", ""), "e.g. Production DB")
        # private / public is chosen once, at creation; afterwards it is shown but locked
        self.visibility = Dropdown([
            ("private", "Private", "lock", "Backups are encrypted with your master password"),
            ("public", "Public", "lock-open", "Backups are stored unencrypted"),
        ], "private" if (item.encrypted if editing else self.draft.get("encrypted", True)) else "public", width=200,
            tooltip="Fixed once the item is created" if editing else "")
        self.visibility.setEnabled(not editing)
        saved = {k for k in feature.secret_keys() if editing and self.ctx.creds.has(item.id, k)}
        self.form = FeatureForm(feature, item.config if editing else (self.draft.get("config") or None), saved)
        if not editing:
            self.form.set_secrets(self.ctx.drafts.secrets(feature.id))

        top = Card(pad="xl", spacing="lg")
        top.add(vbox(text("Name *", "muted"), self.name, spacing="xs"))
        provider_col = vbox(text("Provider", "muted"), self.preset, spacing="xs")
        row = hbox(spacing="lg")
        row.addLayout(provider_col, 1)
        row.addLayout(vbox(text("Visibility" + (" (fixed)" if editing else ""), "muted"), self.visibility,
                           spacing="xs"))
        top.add(row)
        top.add(Divider())
        top.add(self.form)

        self.result = Notice("", "info")
        self.result.hide()
        self.test_btn = Button("Test connection", "plug-zap", "secondary", on_click=self._test)
        self.save_btn = Button("Save changes" if editing else "Create item", "check", "primary", on_click=self._save)
        cancel = (Button("Cancel", None, "ghost", on_click=lambda: win.open_item(item.id)) if editing
                  else Button("Discard draft", "trash-2", "ghost", on_click=self._discard))
        top.add(self.result)
        top.add(hbox(self.test_btn, "stretch", cancel, self.save_btn))

        # right column: hints
        self.hints = vbox(spacing="md")
        side = QWidget()
        side.setLayout(self.hints)
        side.setFixedWidth(330)

        row = hbox(spacing="lg")
        row.addWidget(top, 1, Qt.AlignmentFlag.AlignTop)
        row.addWidget(side, 0, Qt.AlignmentFlag.AlignTop)
        self.scroll.add(row)

        if fresh:
            self.form.apply_preset(feature.preset(start))
        self._render_hints(feature.preset(start))

        # draft autosave: debounced while typing, and once more when the page is left
        self._autosave = QTimer(self, singleShot=True, interval=AUTOSAVE_MS, timeout=self.save_draft)
        if not editing:
            for sig in (self.name.textChanged, self.preset.changed, self.visibility.changed, self.form.changed):
                sig.connect(lambda *_: self._autosave.start())
            if fresh:
                self.save_draft()

    # ── preset ───────────────────────────────────────────────────────────────
    def _preset_changed(self, pid) -> None:
        p = self.feature.preset(pid)
        self.form.apply_preset(p)
        self._render_hints(p)

    def _render_hints(self, preset) -> None:
        clear_layout(self.hints)
        if preset is None:
            return
        if preset.hints:
            card = Card(text("NOTES", "caption"), pad="lg", spacing="md")
            for h in preset.hints:
                card.add(hbox(Icon("dot", 16, "text_3"), text(h, "muted", wrap=True, select=True), spacing="gap"))
            self.hints.addWidget(card)
        if preset.snippet:
            code = CodeBlock(preset.snippet, 8)
            copy_btn = Button("Copy", "copy", "ghost", "sm",
                              on_click=lambda s=preset.snippet: (copy(s), toast(self, "Copied to clipboard", "ok")))
            card = Card(hbox(text(preset.snippet_title.upper() or "SNIPPET", "caption"), "stretch", copy_btn),
                        code, text(preset.snippet_note, "faint", wrap=True) if preset.snippet_note else None,
                        pad="lg", spacing="sm")
            self.hints.addWidget(card)
        if preset.docs_url:
            self.hints.addWidget(Button("Documentation", "external-link", "ghost", "sm",
                                        on_click=lambda u=preset.docs_url: open_url(u)))

    # ── draft ────────────────────────────────────────────────────────────────
    def save_draft(self) -> None:
        if self.draft is None:
            return
        self._autosave.stop()
        config, secrets, _ = self.form.collect(validate=False)
        name = self.name.text().strip()
        self.draft = self.ctx.drafts.save(self.feature.id, self.preset.value(), name,
                                          self.visibility.value() == "private", config, secrets)
        self.win.sidebar.update_draft(self.feature.id, name)

    def hideEvent(self, e) -> None:
        if self.draft is not None and self._autosave.isActive():
            self.save_draft()                         # leaving the page: keep the last keystrokes
        super().hideEvent(e)

    def drop_draft(self) -> None:
        """Forget the draft in this page (no further autosave)."""
        self._autosave.stop()
        self.draft = None

    def _discard(self) -> None:
        self.win.discard_draft(self.feature.id)

    # ── actions ──────────────────────────────────────────────────────────────
    def _secrets_for_test(self, secrets: dict) -> dict:
        if self.item is None:
            return secrets
        merged = self.ctx.items.secrets(self.item.id)
        merged.update(secrets)
        return merged

    def _test(self) -> None:
        config, secrets, ok = self.form.collect()
        if not ok or not self.win.require_online("test the connection"):
            return
        secrets = self._secrets_for_test(secrets)
        self.test_btn.setEnabled(False)
        self.test_btn.setText("Testing…")
        self.result.set("Connecting…", "info")
        self.result.show()

        def done(r):
            self.result.set(r.message, "ok" if r.ok else "err")

        def fail(e):
            self.result.set(str(e), "err")

        def reset():
            self.test_btn.setEnabled(True)
            self.test_btn.setText("Test connection")

        tasks.run(lambda *_: self.feature.test_connection(config, secrets), done, fail, on_finally=reset)

    def _save(self) -> None:
        config, secrets, ok = self.form.collect()
        name = self.name.text().strip()
        self.name.set_invalid(not name)
        if not ok or not name:
            return
        if self.item is None:
            item = self.ctx.items.create(self.feature.id, self.preset.value(), name, config, secrets,
                                         encrypted=self.visibility.value() == "private")
            self._autosave.stop()
            self.ctx.drafts.discard(self.feature.id)      # the draft became a real item
            self.draft = None
            toast(self, f"{name} created", "ok")
        else:
            self.item.name, self.item.preset, self.item.config = name, self.preset.value(), config
            item = self.ctx.items.update(self.item, secrets)
            toast(self, "Saved", "ok")
        self.win.refresh_sidebar()
        self.win.open_item(item.id, replace=True)       # back skips the finished form
