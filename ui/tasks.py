"""
Background work for the UI. Core calls (backups, installs, KDF) run on a
worker thread; progress/result/error come back on the UI thread as signals.

    task = run(fn, on_done=…, on_error=…, on_progress=…)
    fn(progress, is_cancelled) -> result
    task.cancel()
"""
from __future__ import annotations

import logging
import threading
import traceback
from typing import Any, Callable

from PySide6.QtCore import QObject, QThread, Signal, Slot

log = logging.getLogger("t9.ui.tasks")
_alive: set["Task"] = set()


class _Worker(QObject):
    progress = Signal(object, str)
    done = Signal(object)
    failed = Signal(object)

    def __init__(self, fn: Callable, cancel_flag: threading.Event):
        super().__init__()
        self._fn, self._flag = fn, cancel_flag

    def run(self) -> None:
        try:
            res = self._fn(lambda f, m="": self.progress.emit(f, m), self._flag.is_set)
            self.done.emit(res)
        except BaseException as e:      # noqa: BLE001 - every failure must reach the UI
            log.error("task failed: %s\n%s", e, traceback.format_exc())
            self.failed.emit(e)


class Task(QObject):
    """Lives on the UI thread; its slots receive the worker's signals queued."""

    def __init__(self, fn, on_done, on_error, on_progress, on_finally):
        super().__init__()
        self._cbs = (on_done, on_error, on_progress, on_finally)
        self._flag = threading.Event()
        self._thread = QThread()
        self._worker = _Worker(fn, self._flag)
        self._worker.moveToThread(self._thread)
        self._thread.started.connect(self._worker.run)
        self._worker.progress.connect(self._on_progress)
        self._worker.done.connect(self._on_done)
        self._worker.failed.connect(self._on_failed)
        _alive.add(self)
        self._thread.start()

    @Slot(object, str)
    def _on_progress(self, fraction, message) -> None:
        if self._cbs[2]:
            self._cbs[2](fraction, message)

    @Slot(object)
    def _on_done(self, result) -> None:
        self._finish(self._cbs[0], result)

    @Slot(object)
    def _on_failed(self, error) -> None:
        self._finish(self._cbs[1], error)

    def _finish(self, cb, value) -> None:
        self._thread.quit()
        self._thread.wait()
        _alive.discard(self)
        try:
            if self._cbs[3]:
                self._cbs[3]()
        finally:
            if cb:
                cb(value)

    def cancel(self) -> None:
        self._flag.set()

    @property
    def running(self) -> bool:
        return self._thread.isRunning()


def run(fn: Callable[[Callable, Callable[[], bool]], Any], on_done: Callable | None = None,
        on_error: Callable | None = None, on_progress: Callable | None = None,
        on_finally: Callable | None = None) -> Task:
    return Task(fn, on_done, on_error, on_progress, on_finally)


def shutdown(timeout_ms: int = 3000) -> bool:
    """Ask every task to stop and wait for it. Returns True if all threads ended."""
    for t in list(_alive):
        t.cancel()
    ok = True
    for t in list(_alive):
        t._thread.quit()
        ok = t._thread.wait(timeout_ms) and ok
    return ok


def busy() -> bool:
    return any(t.running for t in _alive)
