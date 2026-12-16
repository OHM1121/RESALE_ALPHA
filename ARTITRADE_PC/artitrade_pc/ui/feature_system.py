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
        row.addWidget(_btn("코인 오류 ZIP", lambda _=False: self._zip("coin"))); row.addWidget(_btn("주식 오류 ZIP", lambda _=False: self._zip("stock"))); self.col.addLayout(row)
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
        shown = self.q.apply(rows, lambda r: vals[id(r)]); clear_layout(self.body)
        if d.get("error"): self.body.addWidget(label("화면 데이터 오류: " + d["error"], 10, color=T.LOSS))
        data = [(vals[id(r)]["when"], vals[id(r)]["stage"], vals[id(r)]["reason"][:200], vals[id(r)]["status"]) for r in shown[:600]]
        t = table(["시각", "단계", "내용", "상태"], data) if data else label("기록된 오류가 없습니다.", 10.5, muted=True); self.body.addWidget(t)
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
    """Tray icon + toasts (the phone's foreground notification): tooltip = engine status text, balloon = fills / recovery / blocks. Close-to-tray when enabled."""
    def __init__(self, win):
        super().__init__(win); self.win = win; pm = QtGui.QPixmap(64, 64); pm.fill(QtCore.Qt.transparent); p = QtGui.QPainter(pm); p.setRenderHint(QtGui.QPainter.Antialiasing); p.setBrush(QtGui.QColor(T.PROFIT)); p.setPen(QtCore.Qt.NoPen); p.drawRoundedRect(4, 4, 56, 56, 14, 14); p.setPen(QtGui.QColor("#000")); p.setFont(T.app_font(22, True)); p.drawText(pm.rect(), QtCore.Qt.AlignCenter, "A"); p.end()
        self.icon = QtGui.QIcon(pm); self.tray = QtWidgets.QSystemTrayIcon(self.icon, win) if QtWidgets.QSystemTrayIcon.isSystemTrayAvailable() else None; self.quitting = False
        win.setWindowIcon(self.icon)
        if self.tray:
            m = QtWidgets.QMenu(); m.addAction("열기", self.show_window); m.addAction("종료", self.quit); self.tray.setContextMenu(m); self.tray.activated.connect(lambda r: self.show_window() if r == QtWidgets.QSystemTrayIcon.Trigger else None); self.tray.setToolTip("ARTITRADE · PAPER"); self.tray.show(); self._menu = m
    def show_window(self): self.win.showNormal(); self.win.raise_(); self.win.activateWindow()
    def quit(self): self.quitting = True; QtWidgets.QApplication.quit()
    def status(self, text):
        if self.tray: self.tray.setToolTip("ARTITRADE · PAPER\n" + str(text)[:200])
    def toast(self, title, text):
        if self.tray and self.tray.supportsMessages(): self.tray.showMessage(title, text, QtWidgets.QSystemTrayIcon.Information, 8000)
    def close_to_tray(self, event):
        if SV.settings().get("close_to_tray", True) and self.tray and not self.quitting: event.ignore(); self.win.hide(); self.toast("ARTITRADE", "트레이에서 계속 실행 중입니다. 종료는 트레이 아이콘 우클릭 → 종료."); return True
        return False

class SystemCard(QtWidgets.QFrame):
    """Settings blocks: broker check, sell receipts, daily backup, run options."""
    def __init__(self, win, backup, autostart, sleep_guard, tray):
        super().__init__(); self.setObjectName("card"); self.win, self.backup, self.autostart, self.sleep_guard, self.tray = win, backup, autostart, sleep_guard, tray
        lay = QtWidgets.QVBoxLayout(self); lay.setContentsMargins(18, 14, 18, 14); lay.setSpacing(8); lay.addWidget(label("연결 · 백업 · 실행 옵션", 13, bold=True))
        self.probe_txt = label("", 10, muted=True); self.probe_txt.setWordWrap(True); self.probe_txt.setTextInteractionFlags(QtCore.Qt.TextSelectableByMouse)
        r = QtWidgets.QHBoxLayout(); r.addWidget(_btn("키움 연결 확인", lambda _=False: self.probe("kiwoom"))); r.addWidget(_btn("업비트 연결 확인", lambda _=False: self.probe("upbit"))); r.addWidget(_btn("키움 미체결 매도 조회(읽기 전용)", self.sells)); r.addStretch(1); lay.addLayout(r); lay.addWidget(self.probe_txt)
        self.bk_txt = label("", 10, muted=True); self.bk_txt.setWordWrap(True); lay.addWidget(self.bk_txt); r2 = QtWidgets.QHBoxLayout()
        r2.addWidget(_btn("지금 주식 백업", lambda _=False: self.run_backup("stock"))); r2.addWidget(_btn("지금 코인 백업", lambda _=False: self.run_backup("coin"))); r2.addWidget(_btn("최근 백업 검증(격리 폴더)", self.verify_backup)); r2.addWidget(_btn("백업 폴더 열기", lambda _=False: QtGui.QDesktopServices.openUrl(QtCore.QUrl.fromLocalFile(str(BK.backup_root()))))); r2.addStretch(1); lay.addLayout(r2)
        self.chk_auto = QtWidgets.QCheckBox("Windows 로그인 때 자동 시작"); self.chk_sleep = QtWidgets.QCheckBox("실행 중 절전 방지"); self.chk_tray = QtWidgets.QCheckBox("창을 닫으면 트레이에서 계속 실행")
        self.chk_auto.setChecked(autostart.is_enabled()); self.chk_auto.setEnabled(autostart.available); self.chk_sleep.setChecked(bool(SV.settings().get("sleep_guard", True))); self.chk_tray.setChecked(bool(SV.settings().get("close_to_tray", True)))
        self.chk_auto.toggled.connect(lambda on: self.note("자동 시작 " + ("켬" if autostart.set(on) else "끔"))); self.chk_sleep.toggled.connect(self.toggle_sleep); self.chk_tray.toggled.connect(lambda on: SV.set_setting("close_to_tray", bool(on)))
        for c in (self.chk_auto, self.chk_sleep, self.chk_tray): lay.addWidget(c)
        self.note_lbl = label("", 9.5, color=T.WAIT); lay.addWidget(self.note_lbl); self.refresh()
    def note(self, t): self.note_lbl.setText(t)
    def toggle_sleep(self, on):
        SV.set_setting("sleep_guard", bool(on)); (self.sleep_guard.enable if on else self.sleep_guard.disable)()
    def refresh(self):
        try: self.bk_txt.setText("\n".join(self.backup.status_lines()))
        except Exception as e: self.bk_txt.setText(f"백업 상태 읽기 실패: {type(e).__name__}")
        stored = PR.stored_result()
        if stored: self.probe_txt.setText(" · ".join(PR.probe_message(k, stored.get(k) or {}) for k in ("kiwoom", "upbit") if stored.get(k)))
    def probe(self, which):
        if not self.win.secrets: return self.note("키 저장소를 쓸 수 없습니다.")
        self.note("연결 확인 중…"); run_bg(lambda: PR.run_probe(which, self.win.secrets), lambda r: (self.refresh(), self.note("확인 완료")))
    def sells(self):
        if not self.win.bridge: return
        self.note("키움 미체결 매도 조회 중…"); run_bg(lambda: PR.read_broker_sells(self.win.bridge), lambda r: self.note(PR.sell_receipt_status_text(r) if isinstance(r, dict) else str(r)))
    def run_backup(self, market):
        self.note(f"{market} 백업 중…"); run_bg(lambda: self.backup.run(market), lambda r: (self.refresh(), self.note(f"백업 결과: {r}")))
    def verify_backup(self):
        self.note("최근 백업을 격리 폴더에서 검증 중…"); run_bg(lambda: {m: self.backup.verify_latest_in_quarantine(m) for m in ("stock", "coin")}, lambda r: self.note("검증 결과: " + json.dumps(r, ensure_ascii=False, default=str)[:600]))

class PreloadCover(QtWidgets.QFrame):
    """APK-parity start-up preload cover (showBoot / renderMeasuredStartupProgress): real measured QProgressBar + stage + ETA + cache pre-warming.
    Covers the main content stack while engine + ledger + quotes warm up; bounded 40s watchdog or user skip dismisses cleanly without marking stale data fresh."""
    def __init__(self, parent_stack):
        super().__init__(parent_stack)
        self.setObjectName("preload_cover")
        self.setStyleSheet(f"QFrame#preload_cover{{background:{T.BG};}}")
        lay = QtWidgets.QVBoxLayout(self); lay.setContentsMargins(40, 40, 40, 40); lay.addStretch(1)
        box, bl = card(margins=(28, 24, 28, 22), spacing=12); box.setMaximumWidth(560); box.setMinimumWidth(460)
        bl.addWidget(label("ARTITRADE", 18, bold=True))
        self.stage_lbl = label("기존 주문원장·주식/코인 엔진 사전 준비 중…", 11.5, bold=True); self.stage_lbl.setWordWrap(True); bl.addWidget(self.stage_lbl)
        self.bar = QtWidgets.QProgressBar(); self.bar.setRange(0, 100); self.bar.setValue(0); self.bar.setFixedHeight(22); self.bar.setTextVisible(True)
        self.bar.setStyleSheet(f"QProgressBar{{background:{T.SURFACE_HIGH};border:1px solid {T.LINE};border-radius:8px;text-align:center;color:{T.TEXT};font-weight:bold;}}QProgressBar::chunk{{background:{T.PROFIT};border-radius:7px;}}")
        bl.addWidget(self.bar)
        self.pct_lbl = label("0% · 작업량 확인 중", 10, color="#9fd0ff", bold=True); bl.addWidget(self.pct_lbl)
        self.detail_lbl = label("원장과 실시간 시세를 미리 준비한 뒤 화면을 엽니다.", 9.5, muted=True); self.detail_lbl.setWordWrap(True); bl.addWidget(self.detail_lbl)
        self.eta_lbl = label("", 9.5, color=T.WAIT); bl.addWidget(self.eta_lbl)
        row = QtWidgets.QHBoxLayout(); row.addStretch(1)
        self.skip_btn = _btn("먼저 화면 보기 (백그라운드 계속 준비)", lambda _=False: self.dismiss("사용자가 사전로딩 중 화면을 먼저 열었습니다 · 백그라운드 계속 준비 중"))
        row.addWidget(self.skip_btn); bl.addLayout(row)
        center = QtWidgets.QHBoxLayout(); center.addStretch(1); center.addWidget(box); center.addStretch(1)
        lay.addLayout(center); lay.addStretch(1)
        self._dismissed = False; self._note_cb = None; self._stage_pct = 0
    def dismiss(self, note=""):
        if self._dismissed: return
        self._dismissed = True; self.hide()
        if note and self._note_cb: self._note_cb(note)
    def sync_geometry(self):
        if self.parentWidget() is not None: self.setGeometry(self.parentWidget().rect())
    def apply_stage(self, pct, text):
        if self._dismissed: return
        p = max(self._stage_pct, min(99, int(pct or 0)))
        self._stage_pct = p
        self.bar.setValue(p)
        if text: self.stage_lbl.setText(str(text))
        self.pct_lbl.setText(f"{p}% · 사전 준비 진행 중")
    def apply_view(self, view):
        if self._dismissed or not isinstance(view, dict): return
        pct = max(self._stage_pct, int(view.get("percent") or 0))
        self.bar.setValue(max(0, min(100, pct)))
        if view.get("percent") or self._stage_pct == 0:
            self.stage_lbl.setText(str(view.get("stage") or "사전 준비 중…"))
            self.pct_lbl.setText(str(view.get("percent_text") or f"{pct}%"))
        self.detail_lbl.setText(str(view.get("detail") or ""))
        self.eta_lbl.setText(str(view.get("eta") or ""))
        if view.get("finished"):
            self.bar.setValue(100 if view.get("engine_ready") else max(pct, 1))
            note = str(view.get("exit_note") or "")
            self.dismiss(note)

class BootBanner(QtWidgets.QFrame):
    """Thin top status strip for fast-start background engine boot progress or post-preload notes."""
    def __init__(self):
        super().__init__()
        self.setStyleSheet("QFrame{background:#10202a;border-bottom:1px solid #1f3b4d;}")
        lay = QtWidgets.QHBoxLayout(self); lay.setContentsMargins(16, 5, 16, 5); lay.setSpacing(10)
        self.lbl = QtWidgets.QLabel(""); self.lbl.setStyleSheet("color:#9fd0ff;background:transparent;"); self.lbl.setWordWrap(True); lay.addWidget(self.lbl, 1)
        self.bar = QtWidgets.QProgressBar(); self.bar.setRange(0, 100); self.bar.setValue(0); self.bar.setFixedSize(160, 14); self.bar.setTextVisible(True)
        self.bar.setStyleSheet(f"QProgressBar{{background:{T.SURFACE_HIGH};border:1px solid #1f3b4d;border-radius:6px;text-align:center;color:{T.TEXT};font-size:10px;}}QProgressBar::chunk{{background:{T.PROFIT};border-radius:5px;}}")
        self.bar.hide(); lay.addWidget(self.bar)
        self.hide()
    def show_note(self, text):
        if not text: self.hide(); return
        self.bar.hide(); self.lbl.setText(text); self.show()
    def show_progress(self, pct, text):
        p = max(0, min(100, int(pct or 0)))
        self.bar.setValue(p); self.bar.show()
        self.lbl.setText(f"빠른시작(최근 원장 표시 중) · {text}")
        self.show()

def install(win):
    hub, bridge, demo = win.hub, win.bridge, win.demo; tray = Tray(win); win.tray = tray
    if bridge is not None and not demo and hasattr(hub, "overlays"): hub.overlays.append(P.PriceOverlay(bridge))
    errs = ErrorsPage(win); win.replace_page("errors", errs)
    backup = BK.DailyBackup(); autostart = SV.AutoStart(); sleep_guard = SV.SleepGuard(); card_ = SystemCard(win, backup, autostart, sleep_guard, tray); win.pages["settings"].col.insertWidget(1, card_); win.system_card = card_
    banner = BootBanner(); win.centralWidget().layout().itemAt(1).layout().insertWidget(1, banner) if win.centralWidget().layout() and win.centralWidget().layout().count() > 1 else None
    has_cache = bool((getattr(hub, "last", None) or {}).get("cached"))
    cover = None
    if not demo and bridge is not None:
        if has_cache:
            banner.show_progress(10, "엔진 및 실시간 시세 백그라운드 연결 중…")
        else:
            cover = PreloadCover(win.stack); cover._note_cb = banner.show_note; cover.sync_geometry(); cover.show(); cover.raise_()
            old_resize = win.resizeEvent
            def _on_resize(ev):
                old_resize(ev)
                if cover is not None and not cover._dismissed: cover.sync_geometry(); cover.raise_()
            win.resizeEvent = _on_resize
    tracker = BO.PreloadTracker(); last_exec = {"n": None, "rec_id": None, "warmed": False, "live_seen": False}
    def _warm_caches(d):
        if last_exec["warmed"] or not (d.get("records") or {}): return
        last_exec["warmed"] = True
        try:
            from . import strategy_board_pages as SB
            SB.board_data(d)
        except Exception: pass
        try:
            hp = (getattr(win, "history_pages", None) or {}).get("executions")
            if hp is not None and hasattr(hp, "buckets"): hp.buckets.get(d)
        except Exception: pass
    def _on_boot_stage(pct, text):
        if cover is not None and not cover._dismissed:
            cover.apply_stage(pct, text)
        elif has_cache and not last_exec["live_seen"]:
            banner.show_progress(pct, text)
    if hasattr(hub, "boot_stage"):
        hub.boot_stage.connect(_on_boot_stage)
    def on_data(d):
        try:
            rec = d.get("records") or {}; snap = d.get("snapshot") or {}; is_cached = bool(d.get("cached"))
            if not is_cached and BO.ui_ready(rec):
                last_exec["live_seen"] = True
                _warm_caches(d)
                if cover is not None and not cover._dismissed:
                    cover.bar.setValue(100); cover.dismiss("")
                if banner.isVisible():
                    banner.hide()
            elif cover is not None and not cover._dismissed and not is_cached:
                v = tracker.tick(snap, rec); cover.sync_geometry(); cover.apply_view(v)
                if v.get("finished") and v.get("engine_ready"): banner.hide()
            if not is_cached and id(rec) != last_exec["rec_id"]:
                last_exec["rec_id"] = id(rec)
                n = sum(len(M._first_list(M.ledger(rec, m, s), "executions", "fills", "transactions", "trades")) for m in ("stock", "coin") for s, _ in M.strategy_list(m))
                if last_exec["n"] is not None and n > last_exec["n"]: tray.toast("체결 기록", f"새 체결 {n - last_exec['n']}건 (PAPER)")
                last_exec["n"] = n
            if win.current == "settings": card_.refresh()
        except Exception as e: F.add_fault("system_screen_update", e)
    hub.updated.connect(on_data)
    if cover is not None:
        pt = QtCore.QTimer(win)
        def _ptick():
            if cover._dismissed: pt.stop(); return
            d = getattr(hub, "last", None) or {}
            if d.get("cached"): return
            v = tracker.tick(d.get("snapshot") or {}, d.get("records") or {}); cover.sync_geometry(); cover.apply_view(v)
        pt.timeout.connect(_ptick); pt.start(900)
    old = win.closeEvent
    def closeEvent(ev):
        if tray.close_to_tray(ev): return
        old(ev)
    win.closeEvent = closeEvent
    if demo or bridge is None: return
    host = hub.host; health = SV.ProcessHealth(); health.install()
    pending = SV.pending_recovery_notice()
    if pending: tray.toast("엔진 복구", str(pending))
    if health.__dict__.get("previous_unclean"): tray.toast("이전 종료", "이전 실행이 정상 종료되지 않았습니다. 오류 화면에서 확인하세요.")
    if SV.settings().get("sleep_guard", True): sleep_guard.enable()
    mon = SV.Monitor(bridge, lambda: bool(host and host.started), on_status=tray.status, backup=backup, health=health, sleep_guard_on=lambda: bool(sleep_guard.active), manual_sell=lambda: bridge.sell_outstanding, anti_rollback_ready=lambda: bool(host and host.started))
    sup = SV.HangSupervisor(bridge, lambda: bool(host and host.started)); mon.start(); sup.start()
    app = QtWidgets.QApplication.instance(); app.aboutToQuit.connect(lambda: (mon.stop(), sup.stop(), sleep_guard.disable(), health.mark_clean_exit()))
    if PR.auto_probe_due(win.secrets) if win.secrets else False: QtCore.QTimer.singleShot(8000, lambda: card_.probe("kiwoom") if win.secrets.has_kiwoom() else None)

