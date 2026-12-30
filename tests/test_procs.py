"""
Ending T9 ends everything: Ctrl+C / SIGTERM in the terminal, X on the window, and no child
process (pg_dump …) survives T9, however T9 ends. Real processes, real signals.
"""
import os
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
unix = pytest.mark.skipif(sys.platform == "win32", reason="POSIX signals")


def _alive(pid: int) -> bool:
    if sys.platform == "win32":
        out = subprocess.run(["tasklist", "/FI", f"PID eq {pid}", "/NH"], capture_output=True, text=True).stdout
        return str(pid) in out
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    st = Path(f"/proc/{pid}/stat")
    return not (st.exists() and st.read_text().split(")")[1].split()[0] == "Z")      # zombie = gone


def _wait_gone(pid: int, seconds: float = 5) -> bool:
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if not _alive(pid):
            return True
        time.sleep(0.1)
    return False


@unix
@pytest.mark.parametrize("sig", [signal.SIGINT, signal.SIGTERM])
def test_terminal_signal_ends_the_app(tmp_path, sig):
    """`python main.py`, then Ctrl+C: the app quits at once, cleanly, without a traceback."""
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen", XDG_DATA_HOME=str(tmp_path / "data"),
               TMPDIR=str(tmp_path))                     # own instance lock, own data
    p = subprocess.Popen([sys.executable, str(ROOT / "main.py")], env=env, cwd=ROOT,
                         stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    end = time.monotonic() + 20
    while not list(tmp_path.glob("t9-*.lock")) and time.monotonic() < end:   # lock = window is coming up
        assert p.poll() is None, p.stderr.read()
        time.sleep(0.1)
    time.sleep(1.5)                                       # into the Qt event loop
    p.send_signal(sig)
    t0 = time.monotonic()
    code = p.wait(10)
    err = p.stderr.read()
    assert code == 0, err
    assert time.monotonic() - t0 < 3
    assert "KeyboardInterrupt" not in err and "Traceback" not in err
    assert not list(tmp_path.glob("t9-*.lock"))            # the instance lock was released


def test_quit_now_skips_the_backup_question_and_closes(monkeypatch):
    """Ctrl+C while a backup runs: no dialog, the backup is cancelled, the window closes."""
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])
    from core.bootstrap import boot
    import ui.shell.window as window_mod
    monkeypatch.setenv("XDG_DATA_HOME", tempfile.mkdtemp())
    monkeypatch.setenv("LOCALAPPDATA", tempfile.mkdtemp())
    ctx = boot()
    ctx.vault.create("correct horse battery")
    win = window_mod.MainWindow(ctx)
    win.show()
    monkeypatch.setattr(win.jobs, "any_running", lambda: True)
    win.jobs._tasks["x"] = None
    cancelled = []
    monkeypatch.setattr(win.jobs, "cancel", lambda i: cancelled.append(i))
    monkeypatch.setattr(window_mod, "confirm", lambda *a, **k: pytest.fail("Ctrl+C must not ask"))
    win.quit_now()
    app.processEvents()
    assert not win.isVisible() and cancelled == ["x"]


# A stand-in for T9: ties children to itself, starts a long child, prints its pid, then dies hard.
PARENT = r"""
import os, subprocess, sys
sys.path.insert(0, sys.argv[1])
from core import procs
procs.bind_to_this_process()
cmd = ["ping", "-n", "120", "127.0.0.1"] if sys.platform == "win32" else ["sleep", "120"]
child = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, **procs.child_kw())
print(child.pid, flush=True)
os._exit(0)                     # like a crash, or the forced exit after a stuck shutdown
"""


@pytest.mark.skipif(sys.platform not in ("win32", "linux"), reason="Windows job object / Linux pdeathsig")
def test_children_die_with_t9():
    p = subprocess.run([sys.executable, "-c", PARENT, str(ROOT)], capture_output=True, text=True, timeout=30)
    pid = int(p.stdout.strip())
    try:
        assert _wait_gone(pid), "the child outlived T9"
    finally:
        if _alive(pid):
            os.kill(pid, signal.SIGTERM if sys.platform != "win32" else signal.SIGTERM)
