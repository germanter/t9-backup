"""
Running backups, keyed by item. A job outlives the page that started it:
navigate away and come back, the progress is still there; the sidebar shows
a busy dot meanwhile.
"""
from __future__ import annotations

from PySide6.QtCore import QObject, Signal

from core import runner
from core.bootstrap import AppContext
from ui import tasks


class Jobs(QObject):
    started = Signal(str)
    progress = Signal(str, object, str)
    finished = Signal(str, bool, object)        # item_id, ok, Backup | Exception

    def __init__(self, ctx: AppContext):
        super().__init__()
        self.ctx = ctx
        self._tasks: dict[str, tasks.Task] = {}
        self.last: dict[str, tuple] = {}         # item_id -> (fraction, message)

    def running(self, item_id: str) -> bool:
        return item_id in self._tasks

    def any_running(self) -> bool:
        return bool(self._tasks)

    def start_backup(self, item_id: str) -> None:
        if item_id in self._tasks:
            return
        item = self.ctx.items.get(item_id)
        feature = self.ctx.registry.get(item.feature)
        if feature is None:
            raise RuntimeError("This engine is disabled in this build.")

        def work(progress, is_cancelled):
            return runner.run_backup(self.ctx.items, feature, item, self.ctx.vault, self.ctx.tools,
                                     progress, is_cancelled)

        def prog(f, m):
            self.last[item_id] = (f, m)
            self.progress.emit(item_id, f, m)

        def done(b):
            self._tasks.pop(item_id, None)
            self.last.pop(item_id, None)
            self.finished.emit(item_id, True, b)

        def fail(e):
            self._tasks.pop(item_id, None)
            self.last.pop(item_id, None)
            self.finished.emit(item_id, False, e)

        self.last[item_id] = (None, "Starting…")
        self._tasks[item_id] = tasks.run(work, done, fail, prog)
        self.started.emit(item_id)

    def cancel(self, item_id: str) -> None:
        t = self._tasks.get(item_id)
        if t:
            t.cancel()
