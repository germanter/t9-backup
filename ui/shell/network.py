"""
Internet awareness. Probes every NETWORK["interval_s"] seconds on a worker
thread and tells the window when the state flips. `check_now()` is the fresh
check run right before anything that needs the network.
"""
from __future__ import annotations

from PySide6.QtCore import QObject, Qt, QTimer, Signal
from PySide6.QtGui import QGuiApplication

from central.config import NETWORK
from core import net
from ui import tasks


class Network(QObject):
    changed = Signal(bool)                      # True = online

    def __init__(self, parent=None):
        super().__init__(parent)
        self.online: bool | None = None         # None until the first probe answers
        self._busy = False
        self._timer = QTimer(self, interval=int(NETWORK["interval_s"] * 1000), timeout=self._tick)

    def start(self) -> None:
        self._timer.start()
        self._tick()

    def stop(self) -> None:
        self._timer.stop()

    def _tick(self) -> None:
        if self._busy:
            return
        self._busy = True
        tasks.run(lambda *_: net.online(), self._set, lambda _e: self._set(False),
                  on_finally=self._done)

    def _done(self) -> None:
        self._busy = False

    def _set(self, state: bool) -> None:
        state = bool(state)
        if state != self.online:
            self.online = state
            self.changed.emit(state)

    def check_now(self) -> bool:
        """Fresh probe (≤ timeout_s), used right before a network action."""
        QGuiApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            state = net.online()
        finally:
            QGuiApplication.restoreOverrideCursor()
        self._set(state)
        return state
