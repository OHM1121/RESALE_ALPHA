"""System feature: live price overlay, 오류 page (renderErrors), start-up progress, broker checks, daily backup, hang supervisor / monitor / process health,
tray + toasts, auto-start, sleep guard. The logic lives in artitrade_pc/system_*.py (tested without a GUI); this file is the screens and the wiring."""
import json, time, threading
from PySide6 import QtCore, QtGui, QtWidgets
from . import theme as T
from .widgets import label, card
from .pages import Page, table, heading, clear_layout
from .dialogs import run_bg
from .. import model as M, paths, system_errors as E, system_faults as F, system_price as P, system_boot as BO, system_probe as PR, system_backup as BK, system_service as SV

def _btn(text, slot):
    b = QtWidgets.QPushButton(text); b.setStyleSheet(f"QPushButton{{background:{T.SURFACE_HIGH};border:1px solid {T.LINE};border-radius:9px;padding:6px 14px;}}QPushButton:hover{{background:#1c222c;}}"); b.clicked.connect(slot); return b

class ErrorsPage(Page):
    """renderErrors: market switch, KPI strip (전체 / 인증 / 시세 / 주문), column sort + text filter (ColumnQuery), 오류 ZIP."""
    COLS = ["stage", "reason", "when", "status"]; NAMES = {"stage": "단계", "reason": "내용", "when": "시각", "status": "상태"}
    def __init__(self, win):
        super().__init__(); self.win = win; self.market = "all"; self.q = E.ColumnQuery(*self.COLS); self._sig = None; self._data = None
        row = QtWidgets.QHBoxLayout(); self.chips = {}
        for k, t in (("all", "통합"), ("coin", "코인"), ("stock", "주식")):
            b = QtWidgets.QPushButton(t); b.setCheckable(True); b.setStyleSheet(f"QPushButton{{background:{T.SURFACE_HIGH};border:1px solid {T.LINE};border-radius:12px;padding:5px 16px;}}QPushButton:checked{{background:#1a3d33;border-color:{T.PROFIT};}}"); b.clicked.connect(lambda _=False, kk=k: self._market(kk)); row.addWidget(b); self.chips[k] = b
        self.chips["all"].setChecked(True); row.addStretch(1); self.filter = QtWidgets.QLineEdit(); self.filter.setPlaceholderText("내용 필터"); self.filter.setFixedWidth(220); self.filter.textChanged.connect(self._filter); row.addWidget(self.filter)
        row.addWidget(_btn("코인 오류 ZIP", lambda: self._zip("coin"))); row.addWidget(_btn("주식 오류 ZIP", lambda: self._zip("stock"))); self.col.addLayout(row)
        self.kpi = label("", 10.5, muted=True); self.col.addWidget(self.kpi); self.status = label("", 9.5, color=T.WAIT); self.col.addWidget(self.status); self.body = QtWidgets.QVBoxLayout(); self.col.addLayout(self.body); self.col.addStretch(1)
    def _market(self, k):
        self.market = k; [b.setChecked(kk == k) for kk, b in self.chips.items()]; self._sig = None; self._data and self.update_data(self._data)
    def _filter(self, text): self.q.set_filter("reason", text); self._sig = None; self._data and self.update_data(self._data)
    def _sort(self, col): self.q.sort(self.COLS[col]); self._sig = None; self._data and self.update_data(self._data)
    def update_data(self, d):
        self._data = d; rows = E.market_errors(d.get("records"), d.get("snapshot"), self.market, F.faults().read()); k = E.kpis(rows)
        sig = (self.market, len(rows), self.filter.text(), self.q.sort_column, self.q.descending, d.get("error"))
        if sig == self._sig: return
        self._sig = sig; self.kpi.setText(f"전체 {k['all']}건 · 인증 {k['auth']}건 · 시세 {k['feed']}건 · 주문 {k['order']}건"); vals = {id(r): E.list_values(r) for r in rows}
        if not self.q.sort_column: rows = sorted(rows, key=lambda r: M.to_ms(r.get("at")) or 0, reverse=True)      # newest first unless the viewer sorts another column
        shown = self.q.apply(rows, lambda r: vals[id(r)]); clear_layout(self.body)
        if d.get("error"): self.body.addWidget(label("화면 데이터 오류: " + d["error"], 10, color=T.LOSS))
        data = [(vals[id(r)]["when"], vals[id(r)]["stage"], vals[id(r)]["reason"][:200], vals[id(r)]["status"]) for r in shown[:600]]
        if len(shown) > 600: self.body.addWidget(label(f"최근 600건만 표시 (전체 {len(shown)}건 · 전체는 오류 ZIP)", 9.5, muted=True))
        t = table(["시각", "단계", "내용", "상태"], data) if data else label("기록된 오류가 없습니다." if not rows else "필터 조건에 해당하는 오류 없음", 10.5, muted=True); self.body.addWidget(t)
        if data: t.horizontalHeader().sectionClicked.connect(lambda i: self._sort({0: 2, 1: 0, 2: 1, 3: 3}[i]))
    def _zip(self, scope):
        out = QtWidgets.QFileDialog.getExistingDirectory(self.win, "오류 ZIP 저장 폴더 선택")
        if not out: return
        self.status.setText("오류 ZIP 만드는 중…")
        def job():
            try:
                info = E.export_errors(out, scope, F.faults().read(), str(SV.health_prefs().get("last_memory_sample", "")), int(SV.health_prefs().get("last_checked_exit_ms", 0) or 0))
                return f"오류 ZIP 완료: {info['parts']}개 파트 → {out}"
            except E.ExportCancelled: return "오류 ZIP 취소됨"
            except Exception as e: return f"오류 ZIP 실패: {type(e).__name__}: {e}"
        run_bg(job, lambda msg: self.status.setText(msg))

class Tray(QtCore.QObject):
    """Tray icon + toasts (the phone's foreground notification): tooltip = engine status text, balloon = fills / recovery / blocks. Close-to-tray when enabled
    (an event filter on the window: instance-assigned closeEvent overrides are not reliable in PySide)."""
    def __init__(self, win):
        super().__init__(win); self.win = win; pm = QtGui.QPixmap(64, 64); pm.fill(QtCore.Qt.transparent); p = QtGui.QPainter(pm); p.setRenderHint(QtGui.QPainter.Antialiasing); p.setBrush(QtGui.QColor(T.PROFIT)); p.setPen(QtCore.Qt.NoPen); p.drawRoundedRect(4, 4, 56, 56, 14, 14); p.setPen(QtGui.QColor("#000")); p.setFont(T.app_font(22, True)); p.drawText(pm.rect(), QtCore.Qt.AlignCenter, "A"); p.end()
        self.icon = QtGui.QIcon(pm); self.tray = QtWidgets.QSystemTrayIcon(self.icon, win) if QtWidgets.QSystemTrayIcon.isSystemTrayAvailable() else None; self.quitting = False
        win.setWindowIcon(self.icon); win.installEventFilter(self)
        if self.tray:
            m = QtWidgets.QMenu(); m.addAction("열기", self.show_window); m.addAction("종료", self.quit); self.tray.setContextMenu(m); self.tray.activated.connect(lambda r: self.show_window() if r == QtWidgets.QSystemTrayIcon.Trigger else None); self.tray.setToolTip("ARTITRADE"); self.tray.show(); self._menu = m
    def show_window(self): self.win.showNormal(); self.win.raise_(); self.win.activateWindow()
    def quit(self): self.quitting = True; QtWidgets.QApplication.quit()
    def status(self, text):
        if self.tray: self.tray.setToolTip("ARTITRADE\n" + str(text)[:200])
    def toast(self, title, text):
        if self.tray and self.tray.supportsMessages(): self.tray.showMessage(title, text, QtWidgets.QSystemTrayIcon.Information, 8000)
    def wants_tray_on_close(self): return bool(SV.settings().get("close_to_tray", True) and self.tray and self.tray.isVisible() and not self.quitting)
    def eventFilter(self, obj, ev):
        if obj is self.win and ev.type() == QtCore.QEvent.Close and self.wants_tray_on_close():
            ev.ignore(); self.win.hide(); self.toast("ARTITRADE", "트레이에서 계속 실행 중입니다. 종료는 트레이 아이콘 우클릭 → 종료."); return True
        return False

class SystemCard(QtWidgets.QFrame):
    """Settings drawer blocks of the phone that exist on the PC: 실시간 연결 · 백그라운드 status, API 인증 검사 + broker lines, 키움 미체결 매도 조회, 시세 진단,
    내보내기 진행 상황 + 취소, 자동 일일 백업, run options (auto-start / sleep guard / tray)."""
    def __init__(self, win, backup, autostart, sleep_guard, tray):
        super().__init__(); self.setObjectName("card"); self.win, self.backup, self.autostart, self.sleep_guard, self.tray = win, backup, autostart, sleep_guard, tray
        lay = QtWidgets.QVBoxLayout(self); lay.setContentsMargins(18, 14, 18, 14); lay.setSpacing(8); lay.addWidget(label("실시간 연결 · 백업 · 실행 옵션", 13, bold=True))
        self.conn_txt = label("실시간 연결 확인 중", 10, muted=True); self.conn_txt.setWordWrap(True); lay.addWidget(self.conn_txt)
        self.broker_txt = label("", 10, muted=True); self.broker_txt.setWordWrap(True); lay.addWidget(self.broker_txt)
        self.probe_txt = label("", 10, muted=True); self.probe_txt.setWordWrap(True); self.probe_txt.setTextInteractionFlags(QtCore.Qt.TextSelectableByMouse)
        r = QtWidgets.QHBoxLayout(); r.addWidget(_btn("키움 인증 검사", lambda: self.probe("kiwoom"))); r.addWidget(_btn("업비트 인증 검사", lambda: self.probe("upbit"))); r.addWidget(_btn("키움 시세 진단", self.feed_diag)); r.addWidget(_btn("키움 미체결 매도 조회(읽기 전용)", self.sells)); r.addStretch(1); lay.addLayout(r); lay.addWidget(self.probe_txt)
        self.export_txt = label("", 10, muted=True); self.export_txt.setWordWrap(True); er = QtWidgets.QHBoxLayout(); er.addWidget(label("내보내기 진행 상황", 11, bold=True)); er.addWidget(_btn("진행 중인 오류 추출 취소", self.cancel_export)); er.addStretch(1); lay.addLayout(er); lay.addWidget(self.export_txt)
        self.bk_txt = label("", 10, muted=True); self.bk_txt.setWordWrap(True); lay.addWidget(label("자동 일일 백업 (주식 20:10 · 코인 11:30, 이 PC 폴더에 보관)", 11, bold=True)); lay.addWidget(self.bk_txt); r2 = QtWidgets.QHBoxLayout()
        r2.addWidget(_btn("지금 주식 백업", lambda: self.run_backup("stock"))); r2.addWidget(_btn("지금 코인 백업", lambda: self.run_backup("coin"))); r2.addWidget(_btn("최근 백업 검증(격리 폴더)", self.verify_backup)); r2.addWidget(_btn("백업 폴더 열기", lambda: QtGui.QDesktopServices.openUrl(QtCore.QUrl.fromLocalFile(str(BK.backup_root()))))); r2.addStretch(1); lay.addLayout(r2)
        lay.addWidget(label("원장 정책: 새 PAPER만 유지 · 과거 PC 승계 차단", 9.5, muted=True))
        self.chk_auto = QtWidgets.QCheckBox("Windows 로그인 때 자동 시작"); self.chk_sleep = QtWidgets.QCheckBox("실행 중 절전 방지"); self.chk_tray = QtWidgets.QCheckBox("창을 닫으면 트레이에서 계속 실행")
        self.chk_auto.setChecked(autostart.is_enabled()); self.chk_auto.setEnabled(autostart.available); self.chk_sleep.setChecked(bool(SV.settings().get("sleep_guard", True))); self.chk_tray.setChecked(bool(SV.settings().get("close_to_tray", True)))
        self.chk_auto.toggled.connect(lambda on: self.note("자동 시작 " + ("켬" if autostart.set(on) else "끔"))); self.chk_sleep.toggled.connect(self.toggle_sleep); self.chk_tray.toggled.connect(lambda on: SV.set_setting("close_to_tray", bool(on)))
        for c in (self.chk_auto, self.chk_sleep, self.chk_tray): lay.addWidget(c)
        self.note_lbl = label("", 9.5, color=T.WAIT); self.note_lbl.setWordWrap(True); lay.addWidget(self.note_lbl); self.snapshot = {}; self.refresh()
    def note(self, t): self.note_lbl.setText(str(t))
    def toggle_sleep(self, on):
        SV.set_setting("sleep_guard", bool(on)); (self.sleep_guard.enable if on else self.sleep_guard.disable)()
    def set_snapshot(self, snap): self.snapshot = snap or {}
    def refresh(self):
        """Cheap, no network: stored texts only."""
        try: self.bk_txt.setText("\n".join(self.backup.status_lines()))
        except Exception as e: self.bk_txt.setText(f"백업 상태 읽기 실패: {type(e).__name__}")
        stored = PR.stored_result()
        try:
            stg = PR.storage_status(self.win.secrets) if self.win.secrets else {}
            self.broker_txt.setText(PR.broker_status_text("kiwoom", stg, stored) + "\n" + PR.broker_status_text("upbit", stg, stored))
        except Exception as e: self.broker_txt.setText(f"키 저장 상태 읽기 실패: {type(e).__name__}")
        parts = []
        for k in ("kiwoom", "upbit"):
            if isinstance(stored.get(k), dict): title, msg = PR.probe_message(k, stored[k]); parts.append(f"{title}: {msg.splitlines()[0]}")
        self.probe_txt.setText(" · ".join(parts))
        prog = E.read_progress()
        if isinstance(prog, dict) and prog: self.export_txt.setText(f"{prog.get('stage', '')} · {prog.get('percent', 0)}% · {prog.get('detail', '')}")
        else: self.export_txt.setText("진행 중인 내보내기 없음")
        snap = self.snapshot; hb = SV.health_prefs()
        self.conn_txt.setText(BO.readable_feed_readiness(snap) + "\n" + BO.readable_background_health({"last_heartbeat_ms": hb.get("last_heartbeat_ms", 0), "service_running": hb.get("service_running", False), "cpu_lock": hb.get("cpu_lock", False)}))
    def probe(self, which):
        if not self.win.secrets: return self.note("키 저장소를 쓸 수 없습니다.")
        self.note("인증 검사 중…")
        def done(r):
            self.refresh()
            if isinstance(r, tuple): title, msg = PR.probe_message(which, r[0]); QtWidgets.QMessageBox.information(self.win, title, msg); self.note("")
            else: self.note(f"인증 검사 실패: {r}")
        run_bg(lambda: PR.run_probe(which, self.win.secrets), done)
    def feed_diag(self):
        stored = PR.stored_result(); stg = PR.storage_status(self.win.secrets) if self.win.secrets else {}
        QtWidgets.QMessageBox.information(self.win, "키움 시세 진단", PR.feed_diagnosis_text(self.snapshot, stored, stg))
    def sells(self):
        if not self.win.bridge: return
        self.note("키움 미체결 매도 조회 중…"); run_bg(lambda: PR.read_broker_sells(self.win.bridge), lambda r: self.note(PR.sell_receipt_status_text(r) if isinstance(r, dict) else str(r)))
    def cancel_export(self):
        E.request_cancel(); self.note("오류 추출 취소를 요청했습니다 (진행 중인 단계가 끝나면 멈춥니다).")
    def run_backup(self, market):
        self.note(f"{market} 백업 중…"); run_bg(lambda: self.backup.run(market), lambda r: (self.refresh(), self.note(f"백업 결과: {r}")))
    def verify_backup(self):
        self.note("최근 백업을 격리 폴더에서 검증 중…")
        def job():
            out = {}
            for m in ("stock", "coin"):
                try: out[m] = self.backup.verify_latest_in_quarantine(m)
                except Exception as e: out[m] = {"ok": False, "error": f"{type(e).__name__}: {e}"}
            return out
        run_bg(job, lambda r: self.note("검증 결과: " + json.dumps(r, ensure_ascii=False, default=str)[:700]))

class BootBanner(QtWidgets.QLabel):
    """Start-up progress strip (showBoot / renderMeasuredStartupProgress): real measured percent and ETA only; hidden once the preload watchdog / completion fired."""
    def __init__(self): super().__init__(); self.setStyleSheet("background:#10202a;color:#9fd0ff;border-bottom:1px solid #1f3b4d;padding:7px 16px;"); self.setWordWrap(True); self.hide()
    def set(self, view):
        if not view or view.get("finished"):
            if view and view.get("exit_note"): self.setText(view["exit_note"]); self.show()      # partial exit by the watchdog: say so once, never claim 100 %
            else: self.hide()
            return
        lines = [f"시작 준비 중 · {view.get('percent_text', '')}", str(view.get("stage", ""))]
        if view.get("eta"): lines.append(view["eta"])
        if view.get("detail"): lines.append(str(view["detail"]))
        self.setText("\n".join(x for x in lines if x)); self.show()

def _insert_before_stack(win, widget):
    """Place a strip above the page stack, whatever the window's layout nesting is."""
    root = win.centralWidget().layout()
    for i in range(root.count() if root else 0):
        lay = root.itemAt(i).layout()
        if lay is not None and lay.indexOf(win.stack) >= 0: lay.insertWidget(lay.indexOf(win.stack), widget); return True
    return False

def _latest_fill_ms(records):
    """Newest execution time over every strategy ledger (cheap: no statistics)."""
    best = 0
    for m in ("stock", "coin"):
        for s, _ in M.strategy_list(m):
            for r in (M.ledger(records, m, s).get("executions") or []):
                if isinstance(r, dict): best = max(best, M.row_ts(r))
    return best

def install(win):
    hub, bridge, demo = win.hub, win.bridge, win.demo; tray = Tray(win); win.tray = tray
    if not hasattr(win, "banner"):                      # main_window.on_boot writes into win.banner: make sure it exists (blocked ledger / new-install notes)
        win.banner = QtWidgets.QLabel(""); win.banner.setWordWrap(True); win.banner.setStyleSheet("background:#2a1217;color:#ff7b8f;border-bottom:1px solid #5a1c28;padding:8px 16px;"); win.banner.hide(); _insert_before_stack(win, win.banner)
    if bridge is not None and not demo and hasattr(hub, "overlays"): hub.overlays.append(P.PriceOverlay(bridge))
    errs = ErrorsPage(win); win.replace_page("errors", errs)
    backup = BK.DailyBackup(); autostart = SV.AutoStart(); sleep_guard = SV.SleepGuard(); card_ = SystemCard(win, backup, autostart, sleep_guard, tray); win.pages["settings"].col.insertWidget(1, card_); win.system_card = card_
    banner = BootBanner(); _insert_before_stack(win, banner)
    tracker = BO.PreloadTracker(); last_fill = {"ms": None}; net = SV.NetInfo()
    try: net.prime()
    except Exception: pass
    def on_data(d):
        try:
            snap = d.get("snapshot") or {}; rec = d.get("records") or {}
            banner.set(tracker.tick(snap, rec) if not demo else None); card_.set_snapshot(snap)
            ms = _latest_fill_ms(rec)
            if last_fill["ms"] is not None and ms > last_fill["ms"]: tray.toast("체결 기록", "새 체결이 기록되었습니다 (PAPER)")
            last_fill["ms"] = ms if last_fill["ms"] is None else max(last_fill["ms"], ms)
            if win.current == "settings": card_.refresh()
        except Exception as e: F.add_fault("system_screen_update", e)
    hub.updated.connect(on_data)
    if demo or bridge is None: return
    host = hub.host; health = SV.ProcessHealth(); health.install(); win.process_health = health
    pending = SV.pending_recovery_notice()
    if pending: tray.toast(*pending)
    if health.previous_unclean: tray.toast("이전 종료", "이전 실행이 정상 종료되지 않았습니다. 오류 화면에서 확인하세요.")
    if SV.settings().get("sleep_guard", True): sleep_guard.enable()
    mon = SV.Monitor(bridge, lambda: bool(host and host.started), on_status=tray.status, backup=backup, health=health, net=net, sleep_guard_on=lambda: bool(sleep_guard.active), manual_sell=lambda: bridge.sell_outstanding, anti_rollback_ready=lambda: bool(host and host.started))
    sup = SV.HangSupervisor(bridge, lambda: bool(host and host.started)); mon.start(); sup.start(); win.system_threads = (mon, sup)
    app = QtWidgets.QApplication.instance(); app.aboutToQuit.connect(lambda: (mon.stop(), sup.stop(), sleep_guard.disable(), health.mark_clean_exit()))
    if win.secrets is not None and PR.auto_probe_due(win.secrets): QtCore.QTimer.singleShot(8000, lambda: card_.probe("kiwoom") if win.secrets.has_kiwoom() else card_.probe("upbit"))
