"""T9 Backup - entry point."""
import sys
import traceback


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
