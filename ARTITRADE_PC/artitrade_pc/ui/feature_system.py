"""System feature: live price overlay, 오류 page (renderErrors), start-up progress, broker checks, daily backup, hang supervisor / monitor / process health,
tray + toasts, auto-start, sleep guard. The logic lives in artitrade_pc/system_*.py (tested without a GUI); this file is the screens and the wiring."""
import json, time, threading
from PySide6 import QtCore, QtGui, QtWidgets
from . import theme as T
from .widgets import label, card
from .pages import Page, table, heading, clear_layout
from .dialogs import run_bg
from .. import edition, model as M, paths, system_errors as E, system_faults as F, system_price as P, system_boot as BO, system_probe as PR, system_backup as BK, system_service as SV

def _btn(text, slot):
    b = QtWidgets.QPushButton(text); b.setStyleSheet(f"QPushButton{{background:{T.SURFACE_HIGH};border:1px solid {T.LINE};border-radius:9px;padding:6px 14px;}}QPushButton:hover{{background:#1c222c;}}"); b.clicked.connect(slot); return b

TRAY = "ARTITRADE 실전" if edition.LIVE else "ARTITRADE · PAPER"

class ErrorsPage(Page):
    """renderErrors: market switch, visual KPI pills (전체 / 인증 / 시세 / 주문), live Google Drive folder sync (no ZIP extraction)."""
    COLS = ["stage", "reason", "when", "status"]; NAMES = {"stage": "단계", "reason": "내용", "when": "시각", "status": "상태"}
    def __init__(self, win):
        super().__init__(); self.win = win; self.market = "all"; self.q = E.ColumnQuery(*self.COLS); self._sig = None; self._data = None
        row = QtWidgets.QHBoxLayout(); self.chips = {}
        for k, t in (("all", "통합"), ("coin", "코인"), ("stock", "주식")):
            b = QtWidgets.QPushButton(t); b.setCheckable(True); b.setCursor(QtCore.Qt.PointingHandCursor)
            b.setStyleSheet(f"QPushButton{{background:{T.SURFACE_HIGH};border:1px solid {T.LINE};border-radius:12px;padding:5px 16px;}}QPushButton:checked{{background:#1a3d33;border-color:{T.PROFIT};}}"); b.clicked.connect(lambda _=False, kk=k: self._market(kk)); row.addWidget(b); self.chips[k] = b
        self.chips["all"].setChecked(True); row.addStretch(1); self.filter = QtWidgets.QLineEdit(); self.filter.setPlaceholderText("내용 필터"); self.filter.setFixedWidth(220); self.filter.textChanged.connect(self._filter); row.addWidget(self.filter)
        row.addWidget(_btn("실시간 저장 폴더 열기", self._open_live_dir)); row.addWidget(_btn("구글 드라이브 폴더 변경", self._change_live_dir)); self.col.addLayout(row)
        sc, scl = card(QtWidgets.QHBoxLayout, margins=(14, 8, 14, 8), spacing=10)
        self.sync_badge = label("● 구글 드라이브 실시간 저장 중", 9.2, color=T.PROFIT, bold=True)
        self.sync_badge.setStyleSheet("color:#2ee6a8;background:#0e241d;border:1px solid #1d4d3c;border-radius:8px;padding:2px 9px;")
        scl.addWidget(self.sync_badge)
        self.sync_path = label("", 9.0, muted=True); self.sync_path.setTextInteractionFlags(QtCore.Qt.TextSelectableByMouse); scl.addWidget(self.sync_path, 1)
        self.col.addWidget(sc)
        krow = QtWidgets.QHBoxLayout(); krow.setSpacing(8); self._kpi_vals = {}
        for kk, kt, kc in (("all", "전체 오류", T.TEXT), ("auth", "인증", "#f5c36c"), ("feed", "시세", "#7fb4ff"), ("order", "주문", T.LOSS)):
            kb, kl = card(margins=(12, 7, 12, 7), spacing=1)
            kl.addWidget(label(kt, 8.5, muted=True)); vl = label("0건", 14, color=kc, bold=True); kl.addWidget(vl)
            self._kpi_vals[kk] = vl; krow.addWidget(kb, 1)
        self.col.addLayout(krow)
        self.status = label("", 9.5, color=T.WAIT); self.col.addWidget(self.status); self.body = QtWidgets.QVBoxLayout(); self.col.addLayout(self.body); self.col.addStretch(1)
        self._refresh_sync_bar()
    def _refresh_sync_bar(self):
        try:
            from .. import live_mirror as LM
            cfg = LM.LiveMirror().get_config()
            on = bool(cfg.get("enabled", True)); folder = str(cfg.get("folder") or "")
            self.sync_badge.setText("● 실시간 자동 저장 중" if on else "○ 실시간 저장 꺼짐")
            self.sync_path.setText(folder)
        except Exception:
            self.sync_path.setText("저장 폴더 미지정")
    def _open_live_dir(self):
        try:
            from .. import live_mirror as LM
            d = LM.LiveMirror().target_dir(); d.mkdir(parents=True, exist_ok=True)
            QtGui.QDesktopServices.openUrl(QtCore.QUrl.fromLocalFile(str(d)))
        except Exception as e:
            self.status.setText(f"폴더 열기 실패: {e}")
    def _change_live_dir(self):
        sp = self.win.pages.get("settings")
        if sp is not None and hasattr(sp, "mirror_folder_requested"):
            sp.mirror_folder_requested.emit()
            QtCore.QTimer.singleShot(400, self._refresh_sync_bar)
    def _market(self, k):
        self.market = k; [b.setChecked(kk == k) for kk, b in self.chips.items()]; self._sig = None; self._data and self.update_data(self._data)
    def _filter(self, text): self.q.set_filter("reason", text); self._sig = None; self._data and self.update_data(self._data)
    def _sort(self, col): self.q.sort(self.COLS[col]); self._sig = None; self._data and self.update_data(self._data)
    def update_data(self, d):
        self._data = d; rows = E.market_errors(d.get("records"), d.get("snapshot"), self.market, F.faults().read()); rows = [r for r in rows if not E.is_notice(r)]; k = E.kpis(rows)
        sig = (self.market, len(rows), self.filter.text(), self.q.sort_column, self.q.descending, d.get("error"))
        if sig == self._sig: return
        self._sig = sig; self._refresh_sync_bar()
        for kk in ("all", "auth", "feed", "order"): self._kpi_vals[kk].setText(f"{k[kk]}건")
        vals = {id(r): E.list_values(r) for r in rows}
        shown = self.q.apply(rows, lambda r: vals[id(r)]); clear_layout(self.body)
        if d.get("error"): self.body.addWidget(label("화면 데이터 오류: " + d["error"], 10, color=T.LOSS))
        data = [(vals[id(r)]["when"], vals[id(r)]["stage"], vals[id(r)]["reason"][:200], vals[id(r)]["status"]) for r in shown[:600]]
        t = table(["시각", "단계", "내용", "상태"], data) if data else label("기록된 오류가 없습니다.", 10.5, muted=True); self.body.addWidget(t)
        if data: t.horizontalHeader().sectionClicked.connect(lambda i: self._sort({0: 2, 1: 0, 2: 1, 3: 3}[i]))

class Tray(QtCore.QObject):
    """Tray icon + toasts (the phone's foreground notification): tooltip = engine status text, balloon = fills / recovery / blocks. Close-to-tray when enabled."""
    def __init__(self, win):
        super().__init__(win); self.win = win; pm = QtGui.QPixmap(64, 64); pm.fill(QtCore.Qt.transparent); p = QtGui.QPainter(pm); p.setRenderHint(QtGui.QPainter.Antialiasing); p.setBrush(QtGui.QColor(T.PROFIT)); p.setPen(QtCore.Qt.NoPen); p.drawRoundedRect(4, 4, 56, 56, 14, 14); p.setPen(QtGui.QColor("#000")); p.setFont(T.app_font(22, True)); p.drawText(pm.rect(), QtCore.Qt.AlignCenter, "A"); p.end()
        self.icon = QtGui.QIcon(pm); self.tray = QtWidgets.QSystemTrayIcon(self.icon, win) if QtWidgets.QSystemTrayIcon.isSystemTrayAvailable() else None; self.quitting = False
        win.setWindowIcon(self.icon)
        if self.tray:
            m = QtWidgets.QMenu(); m.addAction("열기", self.show_window); m.addAction("종료", self.quit); self.tray.setContextMenu(m); self.tray.activated.connect(lambda r: self.show_window() if r == QtWidgets.QSystemTrayIcon.Trigger else None); self.tray.setToolTip(TRAY); self.tray.show(); self._menu = m
    def show_window(self): self.win.showNormal(); self.win.raise_(); self.win.activateWindow()
    def quit(self): self.quitting = True; QtWidgets.QApplication.quit()
    def status(self, text):
        if self.tray: self.tray.setToolTip(TRAY + "\n" + str(text)[:200])
    def toast(self, title, text):
        if self.tray and self.tray.supportsMessages(): self.tray.showMessage(title, text, QtWidgets.QSystemTrayIcon.Information, 8000)
    def close_to_tray(self, event):
        if SV.settings().get("close_to_tray", False) and self.tray and not self.quitting: event.ignore(); self.win.hide(); self.toast("ARTITRADE", "트레이에서 계속 실행 중입니다. 종료는 트레이 아이콘 우클릭 → 종료."); return True
        return False

class SystemCard(QtWidgets.QFrame):
    """Settings blocks: broker check, sell receipts, daily backup, run options."""
    def __init__(self, win, backup, autostart, sleep_guard, tray):
        super().__init__(); self.setObjectName("card"); self.win, self.backup, self.autostart, self.sleep_guard, self.tray = win, backup, autostart, sleep_guard, tray
        lay = QtWidgets.QVBoxLayout(self); lay.setContentsMargins(18, 14, 18, 14); lay.setSpacing(8); lay.addWidget(label("연결 · 백업 · 실행 옵션", 13, bold=True))
        self.probe_txt = label("", 10, muted=True); self.probe_txt.setWordWrap(True); self.probe_txt.setTextInteractionFlags(QtCore.Qt.TextSelectableByMouse)
        r = QtWidgets.QHBoxLayout()
        for t, k in ((("키움 · 업비트 · 바이비트 연결 확인", "live"),) if edition.LIVE else (("키움 연결 확인", "kiwoom"), ("업비트 연결 확인", "upbit"))): r.addWidget(_btn(t, lambda _=False, k=k: self.probe(k)))
        r.addWidget(_btn("키움 미체결 매도 조회(읽기 전용)", self.sells)); r.addStretch(1); lay.addLayout(r); lay.addWidget(self.probe_txt)
        self.bk_txt = label("", 10, muted=True); self.bk_txt.setWordWrap(True); lay.addWidget(self.bk_txt); r2 = QtWidgets.QHBoxLayout()
        r2.addWidget(_btn("지금 주식 백업", lambda _=False: self.run_backup("stock"))); r2.addWidget(_btn("지금 코인 백업", lambda _=False: self.run_backup("coin"))); r2.addWidget(_btn("최근 백업 검증(격리 폴더)", self.verify_backup)); r2.addWidget(_btn("백업 폴더 열기", lambda _=False: QtGui.QDesktopServices.openUrl(QtCore.QUrl.fromLocalFile(str(BK.backup_root()))))); r2.addStretch(1); lay.addLayout(r2)
        self.chk_auto = QtWidgets.QCheckBox("Windows 로그인 때 자동 시작"); self.chk_sleep = QtWidgets.QCheckBox("실행 중 절전 방지"); self.chk_tray = QtWidgets.QCheckBox("창을 닫으면 트레이에서 계속 실행")
        self.chk_auto.setChecked(autostart.is_enabled()); self.chk_auto.setEnabled(autostart.available); self.chk_sleep.setChecked(bool(SV.settings().get("sleep_guard", True))); self.chk_tray.setChecked(bool(SV.settings().get("close_to_tray", False)))
        self.chk_auto.toggled.connect(lambda on: self.note("자동 시작 " + ("켬" if autostart.set(on) else "끔"))); self.chk_sleep.toggled.connect(self.toggle_sleep); self.chk_tray.toggled.connect(lambda on: SV.set_setting("close_to_tray", bool(on)))
        for c in (self.chk_auto, self.chk_sleep, self.chk_tray): lay.addWidget(c)
        self.note_lbl = label("", 9.5, color=T.WAIT); lay.addWidget(self.note_lbl); self.refresh()
    def note(self, t): self.note_lbl.setText(t)
    def toggle_sleep(self, on):
        SV.set_setting("sleep_guard", bool(on)); (self.sleep_guard.enable if on else self.sleep_guard.disable)()
    def refresh(self):
        try: self.bk_txt.setText("\n".join(self.backup.status_lines()))
        except Exception as e: self.bk_txt.setText(f"백업 상태 읽기 실패: {type(e).__name__}")
        if edition.LIVE: return self.probe_txt.setText(PR.live_links_text(self.win.hub.last))
        stored = PR.stored_result()
        try:
            if stored: self.probe_txt.setText("  |  ".join(PR.probe_line(k, stored.get(k) or {}) for k in ("kiwoom", "upbit") if stored.get(k)))
        except Exception as e: self.probe_txt.setText(f"인증 검사 결과 읽기 실패: {type(e).__name__}")
    def probe(self, which):
        if edition.LIVE: self.refresh(); return self.note("확인 완료")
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
    """Standalone centered start-up preload splash window shown BEFORE MainWindow opens.
    Shows real measured progress (engine boot -> ledger load -> UI cache warm), then reveals the populated MainWindow."""
    def __init__(self, on_reveal=None):
        super().__init__(None, QtCore.Qt.Window | QtCore.Qt.FramelessWindowHint)
        self.setObjectName("preload_cover")
        self.setFixedSize(560, 290)
        self.setStyleSheet(f"QFrame#preload_cover{{background:{T.BG};border:1.5px solid #2b3a4f;border-radius:16px;}}")
        lay = QtWidgets.QVBoxLayout(self); lay.setContentsMargins(28, 24, 28, 22); lay.setSpacing(10)
        hdr = QtWidgets.QHBoxLayout()
        hdr.addWidget(label("ARTITRADE", 18, bold=True))
        hdr.addStretch(1)
        hdr.addWidget(label("사전 준비 중", 9.5, color="#9fd0ff", bold=True))
        lay.addLayout(hdr)
        self.stage_lbl = label("기존 주문원장·주식/코인 엔진 사전 준비 중…", 11.5, bold=True); self.stage_lbl.setWordWrap(True); lay.addWidget(self.stage_lbl)
        self.bar = QtWidgets.QProgressBar(); self.bar.setRange(0, 100); self.bar.setValue(5); self.bar.setFixedHeight(22); self.bar.setTextVisible(True)
        self.bar.setStyleSheet(f"QProgressBar{{background:{T.SURFACE_HIGH};border:1px solid {T.LINE};border-radius:8px;text-align:center;color:{T.TEXT};font-weight:bold;}}QProgressBar::chunk{{background:{T.PROFIT};border-radius:7px;}}")
        lay.addWidget(self.bar)
        self.pct_lbl = label("5% · 사전 작업 시작", 10, color="#9fd0ff", bold=True); lay.addWidget(self.pct_lbl)
        self.detail_lbl = label("원장과 화면 캐시를 미리 준비한 뒤 메인 창을 엽니다.", 9.5, muted=True); self.detail_lbl.setWordWrap(True); lay.addWidget(self.detail_lbl)
        self.eta_lbl = label("", 9.5, color=T.WAIT); lay.addWidget(self.eta_lbl)
        lay.addStretch(1)
        row = QtWidgets.QHBoxLayout(); row.addStretch(1)
        self.skip_btn = _btn("먼저 화면 보기 (백그라운드 계속 준비)", lambda _=False: self.dismiss("사용자가 사전로딩 중 화면을 먼저 열었습니다 · 백그라운드 계속 준비 중"))
        row.addWidget(self.skip_btn); lay.addLayout(row)
        self._dismissed = False; self._note_cb = None; self._on_reveal = on_reveal; self._stage_pct = 5
    def center_on_screen(self):
        scr = QtWidgets.QApplication.primaryScreen()
        if scr is not None:
            g = scr.availableGeometry()
            self.move(g.center().x() - self.width() // 2, g.center().y() - self.height() // 2)
    def dismiss(self, note=""):
        if self._dismissed: return
        self._dismissed = True; self.hide(); self.close()
        if note and self._note_cb: self._note_cb(note)
        if callable(self._on_reveal): self._on_reveal()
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
        if view.get("percent") or self._stage_pct <= 5:
            self.stage_lbl.setText(str(view.get("stage") or "사전 준비 중…"))
            self.pct_lbl.setText(str(view.get("percent_text") or f"{pct}%"))
        self.detail_lbl.setText(str(view.get("detail") or ""))
        self.eta_lbl.setText(str(view.get("eta") or ""))
        if view.get("finished"):
            self.bar.setValue(100 if view.get("engine_ready") else max(pct, 1))
            self.dismiss(str(view.get("exit_note") or ""))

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
        self.lbl.setText(f"빠른시작(저장된 원장 표시 중) · {text}")
        self.show()

def install(win):
    hub, bridge, demo = win.hub, win.bridge, win.demo; tray = Tray(win); win.tray = tray
    if bridge is not None and not demo and hasattr(hub, "overlays"): hub.overlays.append(P.PriceOverlay(bridge))
    errs = ErrorsPage(win); win.replace_page("errors", errs)
    backup = BK.DailyBackup(); autostart = SV.AutoStart(); sleep_guard = SV.SleepGuard(); card_ = SystemCard(win, backup, autostart, sleep_guard, tray); win.pages["settings"].col.insertWidget(1, card_); win.system_card = card_
    banner = BootBanner(); win.centralWidget().layout().itemAt(1).layout().insertWidget(1, banner) if win.centralWidget().layout() and win.centralWidget().layout().count() > 1 else None
    has_cache = bool((getattr(hub, "last", None) or {}).get("cached"))
    revealed = {"done": False}
    def _reveal_win():
        if revealed["done"]: return
        revealed["done"] = True
        if not win.isVisible(): win.show()
        win.raise_(); win.activateWindow()
    cover = None
    if not demo and bridge is not None:
        cover = PreloadCover(on_reveal=_reveal_win); cover._note_cb = banner.show_note
        win.preload_splash = cover
    tracker = BO.PreloadTracker(); last_exec = {"n": None, "rec_id": None, "warmed": False, "live_seen": False}
    def _warm_caches(d, stage_cb=None, fast=False):
        if not (d.get("records") or {}): return
        last_exec["warmed"] = True
        def _step(p, t):
            if callable(stage_cb): stage_cb(p, t)
            QtWidgets.QApplication.processEvents()
        try:
            _step(68 if fast else 86, "전략별 통계 및 차트 빠른 준비 중…" if fast else "전략별 통계 및 차트 사전 계산 중…")
            from . import strategy_board_pages as SB
            SB.board_data(d)
        except Exception: pass
        try:
            _step(88 if fast else 91, "메인 화면 구성 중…" if fast else "홈 · 통합 보유종목 · 일별수익 화면 사전 구성 중…")
            targets = ("home",) if fast else ("home", "holdings", "daily")
            for pk in targets:
                pg = win.pages.get(pk)
                if pg is not None: pg.update_data(d)
        except Exception: pass
        if not fast:
            try:
                _step(96, "체결이력 버킷 사전 정리 중…")
                hp = (getattr(win, "history_pages", None) or {}).get("executions")
                if hp is not None and hasattr(hp, "buckets"): hp.buckets.get(d)
            except Exception: pass
    def _on_boot_stage(pct, text):
        if cover is not None and not cover._dismissed:
            cover.apply_stage(pct, text)
        elif not last_exec["live_seen"]:
            banner.show_progress(pct, text)
    if hasattr(hub, "boot_stage"):
        hub.boot_stage.connect(_on_boot_stage)
    boot_ready = {"ok": False}
    boot_t0 = time.monotonic()
    def _finish_preload_and_reveal(d, fast=False):
        if cover is None or cover._dismissed:
            return
        _warm_caches(d, stage_cb=cover.apply_stage, fast=fast)
        cover.bar.setValue(100); cover.stage_lbl.setText("엔진 준비 완료 · 메인 창을 엽니다"); cover.pct_lbl.setText("100% · 완료")
        QtWidgets.QApplication.processEvents()
        QtCore.QTimer.singleShot(80, lambda: (cover.dismiss(""), (not last_exec["live_seen"]) and banner.show_progress(90, "엔진 실행 중 · 최신 원장 동기화 중…")))
    def _on_boot_signal(st, _det=""):
        if st in ("fresh", "blocked"):
            if cover is not None: cover.dismiss("")
            return
        if st == "ready":
            boot_ready["ok"] = True
            if cover is not None and not cover._dismissed:
                cover.apply_stage(85, "엔진 기동 완료 · 화면 데이터 준비 중…")
                d = getattr(hub, "last", None) or {}
                if has_cache and (d.get("records") or {}):
                    d_live = dict(d, snapshot=dict(d.get("snapshot") or {}, started=True))
                    _finish_preload_and_reveal(d_live, fast=True)
    if cover is not None and hasattr(hub, "boot"):
        hub.boot.connect(_on_boot_signal)
    if cover is not None:
        cover.apply_stage(8, "독립 엔진 프로세스 및 원장 무결성 준비 중…")
        cover.detail_lbl.setText("엔진 기동과 원장 준비가 완료된 뒤 메인 창을 엽니다. (준비 전에는 메인 창을 열지 않습니다)")
    def on_data(d):
        try:
            rec = d.get("records") or {}; snap = d.get("snapshot") or {}; is_cached = bool(d.get("cached"))
            if not is_cached and BO.ui_ready(rec):
                first_live = not last_exec["live_seen"]
                last_exec["live_seen"] = True
                if first_live and cover is not None and not cover._dismissed:
                    _finish_preload_and_reveal(d, fast=False)
                if banner.isVisible():
                    banner.hide()
            elif cover is not None and not cover._dismissed and not is_cached and boot_ready["ok"]:
                v = tracker.tick(snap, rec); cover.apply_view(v)
                if v.get("finished") and v.get("engine_ready"): banner.hide()
            if not is_cached and id(rec) != last_exec["rec_id"]:
                last_exec["rec_id"] = id(rec)
                n = sum(len(M._first_list(M.ledger(rec, m, s), "executions", "fills", "transactions", "trades")) for m in ("stock", "coin") for s, _ in M.dashboard_list(m))
                if last_exec["n"] is not None and n > last_exec["n"]: tray.toast("체결 기록", f"새 체결 {n - last_exec['n']}건" + ("" if edition.LIVE else " (PAPER)"))
                last_exec["n"] = n
            if win.current == "settings": card_.refresh()
        except Exception as e: F.add_fault("system_screen_update", e)
    hub.updated.connect(on_data)
    if cover is not None:
        pt = QtCore.QTimer(win)
        def _ptick():
            if cover._dismissed: pt.stop(); return
            sec = int(time.monotonic() - boot_t0)
            cover.eta_lbl.setText(f"경과 {sec}초 · 엔진 준비 완료 즉시 자동으로 열립니다")
            d = getattr(hub, "last", None) or {}
            if not boot_ready["ok"] or d.get("cached"): return
            v = tracker.tick(d.get("snapshot") or {}, d.get("records") or {}); cover.apply_view(v)
        pt.timeout.connect(_ptick); pt.start(500)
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
    if PR.auto_probe_due(win.secrets) if win.secrets and not edition.LIVE else False: QtCore.QTimer.singleShot(8000, lambda: card_.probe("kiwoom") if win.secrets.has_kiwoom() else None)

