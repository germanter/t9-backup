"""T9 Backup - entry point."""
import sys
import traceback


def _stop_on_terminal_signals(app, win) -> None:
    """Ctrl+C (and SIGTERM / Ctrl+Break) ends T9 completely instead of raising inside Qt."""
    import signal
    from PySide6.QtCore import QTimer
    for name in ("SIGINT", "SIGTERM", "SIGBREAK"):
        if hasattr(signal, name):
            signal.signal(getattr(signal, name), lambda *_: win.quit_now())
    # Python only runs signal handlers between its own bytecodes; while Qt's C++ loop waits,
    # this tick lets it notice the signal within a fifth of a second.
    tick = QTimer(app)
    tick.timeout.connect(lambda: None)
    tick.start(200)


def main() -> int:
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtWidgets import QApplication

    from central.config import APP, version_str
    from core.bootstrap import boot

    QGuiApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    app = QApplication(sys.argv)
    app.setApplicationName(APP["full_name"])
    app.setApplicationVersion(version_str())

    if sys.platform == "win32":                     # own taskbar icon instead of python's
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(f"{APP['id']}.backup")

    from ui.theme import fonts
    from ui.theme.manager import theme
    fonts.load()
    app.setFont(fonts.ui())          # same font before and after the stylesheet: sizes never drift

    from core import procs
    procs.bind_to_this_process()                    # pg_dump & co. end when T9 ends, however it ends

    from ui.instance import SingleInstance
    instance = SingleInstance.for_app()
    if not instance.acquire():                      # T9 is already running: it comes forward instead
        return 0

    try:
        ctx = boot()
    except Exception as e:                          # root could not be claimed, etc.
        from PySide6.QtWidgets import QMessageBox
        QMessageBox.critical(None, APP["full_name"], f"Startup failed:\n\n{e}")
        return 1

    theme.attach(app, ctx.settings.get("theme_mode"))

    from ui.shell.window import MainWindow
    win = MainWindow(ctx)
    instance.activated.connect(win.bring_to_front)
    _stop_on_terminal_signals(app, win)
    win.show()
    code = app.exec()
    instance.release()

    from ui import tasks
    if not tasks.shutdown():
        # a network call is still blocking (e.g. version lookup); nothing left to save
        import os
        os._exit(code)
    return code


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        traceback.print_exc()
        sys.exit(1)
