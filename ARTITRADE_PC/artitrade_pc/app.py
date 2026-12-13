"""ARTITRADE PC application. `python -m artitrade_pc.app [--demo FILE] [--shot OUT.png --page KEY]`"""
import argparse, os, sys, threading, json, pathlib, time
from . import paths, PC_HOST_VERSION

def _ensure_utf8():
    if not sys.flags.utf8_mode and os.environ.get("ARTITRADE_PC_NO_REEXEC") != "1" and not getattr(sys, "frozen", False):
        os.environ["ARTITRADE_PC_NO_REEXEC"] = "1"; os.execv(sys.executable, [sys.executable, "-X", "utf8", "-m", "artitrade_pc.app"] + sys.argv[1:])

def main(argv=None):
    _ensure_utf8()
    ap = argparse.ArgumentParser(); ap.add_argument("--demo", help="show this records JSON instead of the engine (screens only; marked DEMO)"); ap.add_argument("--shot"); ap.add_argument("--page", default="home"); ap.add_argument("--size", default="1280x760"); a = ap.parse_args(argv)
    from PySide6 import QtWidgets, QtCore, QtGui
    from .ui import theme as T
    from .ui.main_window import MainWindow
    from .hub import Hub
    from .host import EngineHost, SingleInstance
    app = QtWidgets.QApplication(sys.argv[:1]); app.setStyleSheet(T.QSS); app.setFont(T.app_font(10.5)); app.setApplicationName("ARTITRADE")
    host = None; lock = SingleInstance()
    if not a.demo:
        if not lock.acquire(): QtWidgets.QMessageBox.warning(None, "ARTITRADE", "이미 실행 중입니다."); return 2
        host = EngineHost()
    hub = Hub(host=host, demo_file=a.demo); actions = {}
    win = MainWindow(hub, demo=bool(a.demo), actions=actions); w, h = (int(x) for x in a.size.split("x")); win.resize(w, h)
    if host:
        err = {}
        def boot():
            try: host.start()
            except Exception as e: err["e"] = e
            hub.start()
        threading.Thread(target=boot, name="engine-start", daemon=True).start()
        from .actions import install_actions; install_actions(win, host, hub, actions)
    else: hub.start()
    win.show(); win.go(a.page)
    if a.shot:
        def shot():
            win.grab().save(a.shot); app.quit()
        QtCore.QTimer.singleShot(2500, shot)
    code = app.exec(); hub.stop()
    if host: host.stop()
    return code

if __name__ == "__main__": sys.exit(main())
