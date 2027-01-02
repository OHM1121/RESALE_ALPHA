"""ARTITRADE PC application. `python -m artitrade_pc.app [--demo FILE] [--shot OUT.png --page KEY]`"""
import argparse, os, sys, threading, json, pathlib, time
from . import paths, PC_HOST_VERSION

def _ensure_utf8():
    if not sys.flags.utf8_mode and os.environ.get("ARTITRADE_PC_NO_REEXEC") != "1" and not getattr(sys, "frozen", False):
        os.environ["ARTITRADE_PC_NO_REEXEC"] = "1"; os.execv(sys.executable, [sys.executable, "-X", "utf8", "-m", "artitrade_pc.app"] + sys.argv[1:])

def _selftest(out):
    """Used by CI on the frozen exe: proves the bundled engine starts disarmed, writes a snapshot, and stops. No window."""
    import traceback
    res = {"version": PC_HOST_VERSION, "frozen": bool(getattr(sys, "frozen", False)), "utf8_mode": sys.flags.utf8_mode, "ok": False}
    try:
        from .host import EngineHost, SingleInstance
        from . import guard; lk = SingleInstance(); res["lock"] = lk.acquire(); h = EngineHost()
        try: r = h.start()
        except Exception as e:
            if type(e).__name__ != "FreshStartRequired": raise
            res["fresh_start"] = guard.fresh_start(); r = h.start()
        time.sleep(8); snap = h.snapshot()
        import importlib; bad = {}                         # every engine + vendor-core module must import inside the frozen exe too (lazy imports would otherwise fail only when a feature is used)
        for d in (paths.engine_python_dir(), paths.core_dir()):
            for f in sorted(d.glob("*.py")):
                try: importlib.import_module(f.stem)
                except Exception as e: bad[f.stem] = f"{type(e).__name__}: {str(e)[:100]}"
        for fname in ("strategy_board", "market", "history", "shorts", "system"):
            try: importlib.import_module(f"artitrade_pc.ui.feature_{fname}")
            except Exception as e: bad[f"feature_{fname}"] = f"{type(e).__name__}: {str(e)[:100]}"
        res["modules_failed"] = bad; res["modules_checked"] = sum(1 for d in (paths.engine_python_dir(), paths.core_dir()) for _ in d.glob("*.py")) + 5
        h.stop()
        res.update(ok=bool(r.get("ok") and r.get("started")) and not res.get("modules_failed"), live_enabled=r.get("live_enabled"), snapshot_keys=sorted(snap)[:12], ledger_dir=str(paths.ledger_dir()))
    except Exception as e: res["error"] = f"{type(e).__name__}: {e}"; res["trace"] = traceback.format_exc()[-1500:]
    pathlib.Path(out).write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8"); return 0 if res["ok"] else 1

def main(argv=None):
    _ensure_utf8()
    ap = argparse.ArgumentParser()
    ap.add_argument("--demo", help="show this records JSON instead of the engine (screens only; marked DEMO)")
    ap.add_argument("--shot"); ap.add_argument("--page", default="home"); ap.add_argument("--size", default="1280x760")
    ap.add_argument("--selftest", help="headless: start the engine, wait, write a JSON result to this path, exit")
    ap.add_argument("--engine-worker", action="store_true", help="internal: run trading engine in isolated process")
    ap.add_argument("--token", default=""); ap.add_argument("--ppid", type=int, default=0)
    ap.add_argument("--in-process", action="store_true", help="run engine in-process instead of isolated worker")
    a = ap.parse_args(argv)
    if a.engine_worker:
        from .engine_rpc import run_worker
        return run_worker(a.token, a.ppid)
    if a.selftest: return _selftest(a.selftest)
    paths.use_engine_modules()      # once for every button of the screen process (0.4.4: the "new ledger" button failed, as the daily backup had before 0.3.33)
    from PySide6 import QtWidgets, QtCore, QtGui
    from .ui import theme as T
    from .ui.main_window import MainWindow
    from .hub import Hub
    from .host import EngineHost, SingleInstance
    app = QtWidgets.QApplication(sys.argv[:1]); app.setStyleSheet(T.QSS); app.setFont(T.app_font(10.5)); app.setApplicationName("ARTITRADE")
    host = None; bridge = None; secrets = None; lock = SingleInstance()
    if not a.demo:
        pending_imp = (paths.state_dir() / "pending_import.json").is_file()
        relaunch = os.environ.get("ARTITRADE_PC_RELAUNCH") == "1"
        if not lock.acquire(wait_sec=12.0 if (pending_imp or relaunch) else 3.0):
            pid = lock.holder_pid()
            box = QtWidgets.QMessageBox(); box.setIcon(QtWidgets.QMessageBox.Warning); box.setWindowTitle("ARTITRADE")
            box.setText(f"이미 ARTITRADE가 실행 중입니다" + (f" (PID {pid})" if pid else "") + ".\n(창을 닫아도 우측 하단 시스템 트레이에 숨어 실행 중일 수 있습니다.)\n\n기존 실행을 종료하고 지금 새로 실행할까요?")
            btn_kill = box.addButton("기존 실행 종료 후 바로 시작", QtWidgets.QMessageBox.AcceptRole)
            box.addButton("취소", QtWidgets.QMessageBox.RejectRole); box.exec()
            if box.clickedButton() is not btn_kill or not (lock.terminate_holder() and lock.acquire(wait_sec=6.0)):
                return 2
        if pending_imp:
            time.sleep(0.3)
            from .ui import dialogs as _dlg
            _dlg.run_import_with_progress()
        from .secrets_store import Secrets; from .bridge import Bridge
        secrets = Secrets()
        if a.in_process or os.environ.get("ARTITRADE_PC_IN_PROCESS") == "1":
            host = EngineHost(secrets); bridge = Bridge(host)
        else:
            from .engine_rpc import RemoteHost, RemoteBridge
            host = RemoteHost(secrets); bridge = RemoteBridge(host)
            host.prewarm_async()
    hub = Hub(host=host, bridge=bridge, demo_file=a.demo); actions = {}
    if host: hub.load_display_cache()
    win = MainWindow(hub, demo=bool(a.demo), actions=actions, bridge=bridge, secrets=secrets); w, h = (int(x) for x in a.size.split("x")); win.resize(w, h)
    mirror = None
    if host:
        from .host import FreshStartRequired
        from . import guard
        from .live_mirror import LiveMirror
        mirror = LiveMirror()
        hub.overlays.append(mirror.on_hub_data)
        def boot():
            from . import boot_verdict as BV
            for attempt in range(40):          # 0.3.34: no answer / refused while the engine is busy is retried (about 10 min); only a GuardBlocked answer is a block
                try: host.start(on_stage=lambda p, t: hub.boot_stage.emit(int(p), str(t)))
                except FreshStartRequired: hub.boot.emit("fresh", ""); return
                except Exception as e:
                    k = BV.kind(e); BV.note("boot_" + k, {"attempt": attempt, "error": BV.detail(e)})
                    if k == BV.TRANSPORT:
                        if attempt >= 2: hub.boot.emit("stalled", BV.detail(e))
                        if attempt < 39: time.sleep(min(30.0, 3.0 * (attempt + 1))); continue
                        hub.boot.emit("unreachable", BV.detail(e)); return
                    hub.boot.emit("blocked" if k == BV.GUARD else "failed", BV.detail(e)); return
                break
            hub.boot.emit("ready", ""); hub.start(); mirror.start(initial_delay_sec=60.0)
        win.boot_fn = boot; win.hub_start = hub.start
        threading.Thread(target=boot, name="engine-start", daemon=True).start()
        from .actions import install_actions; install_actions(win, host, hub, actions, bridge, mirror=mirror, lock=lock)
    else: hub.start()
    try:
        from . import clock_check
        class _ClockWatch(QtCore.QObject):
            result = QtCore.Signal(str)
        watch = _ClockWatch(); watch.result.connect(win.set_clock_warning)
        def clock_loop():
            time.sleep(clock_check.FIRST_CHECK_AFTER_SECONDS)
            while True:
                try:
                    found = clock_check.measure()
                    if found:
                        clock_check.save(paths.state_dir() / "clock_offset.json", found)
                        watch.result.emit(clock_check.warning_text(found["offset_s"]))
                except Exception: pass
                time.sleep(clock_check.CHECK_EVERY_SECONDS)
        threading.Thread(target=clock_loop, name="clock-check", daemon=True).start()
        app._clock_watch = watch
    except Exception: pass
    win.go(a.page)
    splash = getattr(win, "preload_splash", None)
    if splash is not None and not a.shot:
        splash.center_on_screen(); splash.show(); splash.raise_()
    else:
        win.show()
    if a.shot:
        def shot():
            win.grab().save(a.shot); app.quit()
        QtCore.QTimer.singleShot(2500, shot)
    code = app.exec(); hub.stop(); hub.save_display_cache_now()
    if host: host.stop()
    if mirror: mirror.stop(final_snapshot=True)
    return code

if __name__ == "__main__": sys.exit(main())
