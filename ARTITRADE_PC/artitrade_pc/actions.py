"""Window actions that stop/restart the engine: ledger import (ledger_import_v183, unchanged) and full ledger backup (android_ledger_backup, unchanged)."""
import json, pathlib, threading, time
from PySide6 import QtWidgets, QtCore
from . import paths

def install_actions(win, host, hub, actions, bridge=None):
    page = win.pages["settings"]
    def run_bg(fn, busy):
        page.set_result(busy)
        def work():
            try: msg = fn()
            except Exception as e: msg = f"실패: {type(e).__name__}: {e}"
            QtCore.QTimer.singleShot(0, lambda: page.set_result(msg))
        threading.Thread(target=work, daemon=True).start()
    def do_import():
        folder = QtWidgets.QFileDialog.getExistingDirectory(win, "전체 원장 백업 파트(ZIP)가 있는 폴더 선택")
        if not folder: return
        ans = QtWidgets.QMessageBox.question(win, "원장 가져오기", "엔진을 잠시 멈추고 이 백업으로 원장을 가져옵니다.\n기존 원장 폴더는 지우지 않고 .before_import_ 이름으로 보관합니다.\n계속할까요?")
        if ans != QtWidgets.QMessageBox.Yes: return
        def job():
            host.stop(); import ledger_import_v183 as li
            r = json.loads(li.restore_json(folder, str(paths.data_root() / "files"), "1"))
            if r.get("ok"):
                from . import guard; guard.clear_witnesses()          # the restored ledger becomes the baseline (the module already removed the disk witness)
            try: host.start(); hub.refresh_now()
            except Exception as e: hub.boot.emit("blocked", f"{type(e).__name__}: {e}")
            return ("가져오기 완료: " if r.get("ok") else "거절됨(아무것도 바꾸지 않음): ") + json.dumps(r, ensure_ascii=False)[:600]
        run_bg(job, "원장을 가져오는 중… (엔진 정지)")
    def do_backup():
        out = QtWidgets.QFileDialog.getExistingDirectory(win, "백업 파트를 저장할 폴더 선택")
        if not out: return
        def job():
            import android_ledger_backup as lb
            path = lb.make_backup(str(paths.ledger_dir()), str(pathlib.Path(out) / f"ARTITRADE_LEDGER_BACKUP_{time.strftime('%Y%m%d_%H%M%S')}.zip"))
            return f"백업 완료: {path}"
        run_bg(job, "원장 백업 중…")
    def make_export(kind, scope, title):
        def go():
            out = QtWidgets.QFileDialog.getExistingDirectory(win, f"{title} 저장 폴더 선택")
            if not out: return
            def job():
                info = bridge.export_bundle(out, scope, kind)
                if not info.get("parts"): return f"{title} 실패: {info.get('error', '')} {info.get('detail', '')}"
                return f"{title} 완료: {info['parts']}개 파트 → {out}\n" + "\n".join(f"{f.get('name')} ({f.get('bytes', 0):,}바이트)" for f in info.get("files", [])[:8])
            run_bg(job, f"{title} 만드는 중…")
        return go
    actions["export_errors_coin"], actions["export_errors_stock"], actions["export_research"] = make_export("errors", "coin", "코인 오류 ZIP"), make_export("errors", "stock", "주식 오류 ZIP"), make_export("research", "all", "연구 자료 ZIP")
    def do_restart():
        def job():
            host.stop(); host.start(); hub.refresh_now(); return "키를 저장하고 엔진을 다시 시작했습니다."
        run_bg(job, "엔진을 다시 시작하는 중…")
    actions["import"], actions["backup"], actions["restart"] = do_import, do_backup, do_restart
