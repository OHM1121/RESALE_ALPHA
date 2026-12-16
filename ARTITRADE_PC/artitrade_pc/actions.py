"""Window actions that stop/restart the engine: ledger import (ledger_import_v183, unchanged) and full ledger backup (android_ledger_backup, unchanged)."""
import json, os, pathlib, threading, time
from PySide6 import QtWidgets, QtCore, QtGui
from . import paths

def _clean_relaunch_env(base_env=None):
    """PyInstaller onefile relaunch guard: force child bootloader to unpack a fresh _MEI dir instead of inheriting parent's _MEIPASS2."""
    env = dict(os.environ if base_env is None else base_env)
    env["PYINSTALLER_RESET_ENVIRONMENT"] = "1"
    for k in ("_MEIPASS2", "PYTHONHOME", "PYTHONPATH", "TCL_LIBRARY", "TK_LIBRARY"):
        env.pop(k, None)
    return env

def install_actions(win, host, hub, actions, bridge=None, mirror=None, lock=None):
    page = win.pages["settings"]
    from . import importer; last = importer.last_result()
    if last: page.set_result(("원장 가져오기 완료: " if last.get("ok") else "원장 가져오기 거절됨(아무것도 바꾸지 않음): ") + json.dumps({k: v for k, v in last.items() if k != "finished_at"}, ensure_ascii=False)[:500])
    def run_bg(fn, busy):
        page.set_result(busy)
        def work():
            try: msg = fn()
            except Exception as e: msg = f"실패: {type(e).__name__}: {e}"
            QtCore.QTimer.singleShot(0, lambda: page.set_result(msg))
        threading.Thread(target=work, daemon=True).start()
    def _relaunch():
        import sys, subprocess
        args = [sys.executable] + ([] if getattr(sys, "frozen", False) else ["-X", "utf8", "-m", "artitrade_pc.app"])
        env = _clean_relaunch_env(); env["ARTITRADE_PC_RELAUNCH"] = "1"
        if getattr(win, "tray", None) is not None: win.tray.quitting = True
        hub.stop(); host.stop()
        if mirror is not None:
            try: mirror.stop(final_snapshot=False)
            except Exception: pass
        if lock is not None: lock.release()
        subprocess.Popen(args, env=env, close_fds=True)
        threading.Timer(2.0, lambda: os._exit(0)).start()
        QtWidgets.QApplication.quit()
    def do_change_root():
        picked = QtWidgets.QFileDialog.getExistingDirectory(win, "원장·이력·백업을 저장할 새 데이터 폴더 선택 (예: G:\\내 드라이브\\ARTITRADE)", str(paths.data_root()))
        if not picked: return
        cur = paths.data_root()
        if pathlib.Path(picked).resolve() == cur.resolve():
            QtWidgets.QMessageBox.information(win, "데이터 폴더 변경", "이미 같은 데이터 폴더를 사용 중입니다."); return
        if QtWidgets.QMessageBox.question(win, "데이터 폴더 변경", f"프로그램의 원장·이력·실시간 저장 경로를 아래 폴더로 바꾸고 재시작합니다.\n\n새 경로: {picked}\n\n(기존 폴더는 삭제되지 않습니다. 변경 후 '원장 가져오기…'로 백업을 불러오세요.)\n계속할까요?") != QtWidgets.QMessageBox.Yes:
            return
        try:
            paths.set_custom_data_root(picked)
        except Exception as e:
            QtWidgets.QMessageBox.warning(win, "데이터 폴더 변경 실패", f"폴더를 설정할 수 없습니다: {type(e).__name__}: {e}"); return
        _relaunch()
    def do_import():
        picked_list, _ = QtWidgets.QFileDialog.getOpenFileNames(win, "원장 백업 ZIP 파일 선택 (전체 선택 Ctrl+A 또는 1개만 선택해도 전체 파트 자동 복원)", "", "원장 백업 ZIP (*.zip);;모든 파일 (*.*)")
        if not picked_list: return
        from . import importer
        info = importer.inspect_source(picked_list)
        if not info.get("ok"):
            QtWidgets.QMessageBox.warning(win, "원장 가져오기", f"선택한 파일에서 유효한 원장 백업을 찾지 못했습니다.\n\n선택 수: {len(picked_list)}개\n사유: {info.get('reason', '')} {info.get('detail', '')}")
            return
        if info.get("kind") == "split" and info.get("parts", 0) < info.get("expected_parts", 1):
            QtWidgets.QMessageBox.warning(win, "원장 가져오기", f"분할 백업 파트가 일부 빠졌습니다.\n\n확인됨: {info.get('parts')}개 / 전체 {info.get('expected_parts')}개\n같은 폴더에 모든 PART ZIP 파일을 두고 다시 시도하세요.")
            return
        try:
            import shutil as _sh
            free_gb = _sh.disk_usage(paths.data_root() if paths.data_root().exists() else paths.data_root().parent).free / (1024 ** 3)
            if free_gb < 1.5:
                QtWidgets.QMessageBox.warning(win, "저장 공간 부족", f"현재 데이터 폴더 드라이브의 여유 공간이 부족합니다.\n\n경로: {paths.data_root()}\n남은 공간: {free_gb:.2f} GB\n\n먼저 '데이터 폴더 변경…' 버튼으로 여유 있는 드라이브(예: G: 드라이브)로 변경한 뒤 다시 원장 가져오기를 실행하세요.")
                return
        except OSError:
            pass
        req_path = info.get("first") or info.get("zip") or picked_list[0]
        summary = f"확인된 전체 원장 백업: 총 {info.get('parts', 1)}개 파트 모두 준비됨 ({info.get('name', '')})"
        box = QtWidgets.QMessageBox(win); box.setWindowTitle("원장 가져오기")
        box.setText(f"{summary}\n저장 위치: {paths.data_root()}\n\n프로그램을 다시 시작하면서 위 전체 파트를 합쳐 원장을 복원합니다(엔진이 열기 전에 처리).\n\n• 전체 원장 가져오기: 기존 원장 폴더는 .before_import_ 이름으로 보관하고 백업 전체로 교체합니다.\n• 수급매매만 복원: 백업의 수급매매 계좌만 넣고 나머지 기록은 유지합니다.")
        btn_full = box.addButton("전체 원장 가져오기", QtWidgets.QMessageBox.AcceptRole)
        btn_gmo = box.addButton("수급매매만 복원", QtWidgets.QMessageBox.ActionRole)
        box.addButton("취소", QtWidgets.QMessageBox.RejectRole); box.exec()
        clicked = box.clickedButton()
        if clicked not in (btn_full, btn_gmo): return
        importer.request(req_path, True, gmo_only=(clicked is btn_gmo))
        _relaunch()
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
    reg = {
        "export_errors_coin": make_export("errors", "coin", "코인 오류 ZIP"),
        "export_errors_stock": make_export("errors", "stock", "주식 오류 ZIP"),
        "export_research": make_export("research", "all", "연구 자료 ZIP"),
        "import": do_import,
        "backup": do_backup,
        "change_root": do_change_root,
        "restart": lambda: run_bg(lambda: (host.stop(), host.start(), hub.refresh_now(), "키를 저장하고 엔진을 다시 시작했습니다.")[-1], "엔진을 다시 시작하는 중…"),
    }
    actions.update(reg)
    if win.actions is not actions: win.actions.update(reg)
    if mirror is not None:
        def _refresh_mirror(): page.set_mirror_status(mirror.status())
        page.mirror_toggle_requested.connect(lambda on: (mirror.set_config(enabled=on), _refresh_mirror()))
        page.mirror_interval_requested.connect(lambda m: (mirror.set_config(interval_min=m), _refresh_mirror()))
        def _pick_folder():
            d = QtWidgets.QFileDialog.getExistingDirectory(win, "실시간 로컬 저장 폴더 선택", mirror.get_config()["folder"])
            if d: mirror.set_config(folder=d); _refresh_mirror()
        def _snap_now():
            def job():
                r = mirror.snapshot_now("manual")
                QtCore.QTimer.singleShot(0, _refresh_mirror)
                return f"최신 원장 갱신 완료: {r['path']} ({r['bytes'] // 1024:,} KB)" if r.get("ok") else f"최신 원장 갱신 실패: {r.get('reason', '')}"
            run_bg(job, "최신 원장 스냅샷 만드는 중…")
        def _open_mirror_dir():
            p = mirror.target_dir(); p.mkdir(parents=True, exist_ok=True); QtGui.QDesktopServices.openUrl(QtCore.QUrl.fromLocalFile(str(p)))
        page.mirror_folder_requested.connect(_pick_folder); page.mirror_now_requested.connect(_snap_now); page.mirror_open_requested.connect(_open_mirror_dir)
        hub.updated.connect(lambda _d: _refresh_mirror() if win.current == "settings" else None)
        _refresh_mirror()
