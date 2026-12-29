"""One T9 per user: tested with real separate processes, as two app starts would be."""
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


@pytest.fixture
def qapp():
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])

# A stand-in for a running T9: takes the lock, then reports whether it was asked to show itself.
HOLDER = r"""
import sys
sys.path.insert(0, sys.argv[1])
from PySide6.QtCore import QCoreApplication, QTimer
from ui.instance import SingleInstance
app = QCoreApplication([])
inst = SingleInstance(sys.argv[2], sys.argv[3])
print("acquired" if inst.acquire() else "refused", flush=True)
if sys.argv[4] == "crash":
    import os; os._exit(0)                                  # dies holding the lock
inst.activated.connect(lambda: (print("activated", flush=True), app.quit()))
QTimer.singleShot(15000, app.quit)
app.exec()
inst.release()
"""


def _start(key, folder, mode="wait"):
    p = subprocess.Popen([sys.executable, "-c", HOLDER, str(ROOT), key, str(folder), mode],
                         stdout=subprocess.PIPE, text=True,
                         env=dict(os.environ, QT_QPA_PLATFORM="offscreen"))
    assert p.stdout.readline().strip() == "acquired"
    return p


def _key(tmp_path):
    return f"t9test-{os.getpid()}-{tmp_path.name}"[:40]


def test_second_start_is_refused_and_wakes_the_first(qapp, tmp_path):
    from ui.instance import SingleInstance
    key = _key(tmp_path)
    first = _start(key, tmp_path)
    try:
        second = SingleInstance(key, tmp_path)
        assert second.acquire() is False
        assert first.stdout.readline().strip() == "activated"
        assert first.wait(10) == 0
    finally:
        first.kill()
    # the first one has quit and released: the next start runs
    third = SingleInstance(key, tmp_path)
    assert third.acquire() is True
    third.release()


def test_lock_of_a_crashed_t9_is_taken_over(qapp, tmp_path):
    from ui.instance import SingleInstance
    key = _key(tmp_path)
    p = _start(key, tmp_path, "crash")
    p.wait(10)
    assert (tmp_path / f"{key}.lock").exists()              # left behind by the crash
    t0 = time.monotonic()
    inst = SingleInstance(key, tmp_path)
    assert inst.acquire() is True
    assert time.monotonic() - t0 < 5
    inst.release()


def test_app_key_is_per_user():
    from ui.instance import SingleInstance
    key = SingleInstance.for_app().key
    assert key.startswith("t9-") and key.replace("-", "").isalnum()
