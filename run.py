# -*- coding: utf-8 -*-
"""VelaCut launcher: installs missing UI components, never dies silently, logs crashes."""
import faulthandler
import importlib
import os
import subprocess
import sys
import time
import traceback

APP_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, APP_DIR)
from vela import deps  # noqa: E402

LOG = os.path.join(deps.DATA_DIR, "velacut.log")


def log(msg):
    try:
        with open(LOG, "a", encoding="utf-8") as f:
            f.write("[%s] %s\n" % (time.strftime("%Y-%m-%d %H:%M:%S"), msg))
    except OSError:
        pass


def qt_ok():
    try:
        importlib.invalidate_caches()
        importlib.import_module("PyQt5.QtWidgets")
        importlib.import_module("PyQt5.QtMultimedia")
        importlib.import_module("PyQt5.QtMultimediaWidgets")
        return True
    except ImportError:
        return False


def ensure_qt():
    if qt_ok():
        return True
    req = os.path.join(APP_DIR, "requirements.txt")
    print("Installing UI components (one time only)...")
    for extra in ([], ["--user"]):
        subprocess.call([sys.executable, "-m", "pip", "install"] + extra + ["-r", req])
        if qt_ok():
            return True
    return False


def main():
    if "--setup" in sys.argv:
        ok_qt = ensure_qt()
        ok_ff = deps.have_ffmpeg()
        if not ok_ff:
            ok_ff, msg = deps.download_ffmpeg(lambda f, t: print("  %3d%%  %s" % (f * 100, t)))
            print(msg)
        print("UI components:", "OK" if ok_qt else "FAILED")
        print("FFmpeg:", "OK" if ok_ff else "FAILED (VelaCut will offer to download it on first start)")
        return 0 if ok_qt else 1
    try:
        faulthandler.enable(open(os.path.join(deps.DATA_DIR, "native_crash.log"), "a"))
    except Exception:
        pass
    if not ensure_qt():
        log("PyQt5 install failed")
        print("Could not install PyQt5. Run setup_windows.bat or: pip install PyQt5")
        input("Press Enter to close...")
        return 1
    from PyQt5.QtCore import Qt
    from PyQt5.QtGui import QIcon
    from PyQt5.QtWidgets import QApplication, QMessageBox

    def hook(et, ev, tb):
        text = "".join(traceback.format_exception(et, ev, tb))
        log("UNHANDLED\n" + text)
        try:
            if QApplication.instance():
                QMessageBox.warning(None, "VelaCut - recovered from an error",
                                    "Something went wrong, but VelaCut is still running and your work is safe.\n\n"
                                    "%s\n\nDetails were saved to:\n%s" % (ev, LOG))
        except Exception:
            pass
    sys.excepthook = hook

    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling, True)
    QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps, True)
    if os.name == "nt":
        try:
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("VelaCut.Editor.1")
        except Exception:
            pass
    app = QApplication(sys.argv)
    app.setApplicationName("VelaCut")
    app.setStyle("Fusion")
    from vela import theme
    app.setStyleSheet(theme.QSS)
    lp = os.path.join(deps.RES_DIR, "assets", "logo.png")
    if os.path.isfile(lp):
        app.setWindowIcon(QIcon(lp))
    from vela.app import MainWindow
    win = MainWindow()
    win.show()
    for a in sys.argv[1:]:
        if a.lower().endswith(".vcut") and os.path.isfile(a):
            from vela import engine
            win.load_into(engine.load_project(a), a)
    return app.exec_()


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        log("FATAL\n" + traceback.format_exc())
        print(traceback.format_exc())
        input("VelaCut hit a startup error (logged to %s). Press Enter..." % LOG)
