import json, os, pathlib, sys, time
from PySide6 import QtCore, QtGui, QtWidgets
from . import theme as T
from .widgets import label
from .pages import HomePage, StrategyPage, HoldingsPage, TradesPage, DailyPage, ErrorsPage, SettingsPage, WaitingPage, MarketPage, LinkPage, OperationPage, AnalysisPage
from . import dialogs
from .. import paths, PC_HOST_VERSION, model as M

NAV = [("home", "홈", None), ("holdings", "보유", None), ("waiting", "매수대기", None), ("market", "시장 점수", None), ("sep", "코인 · 업비트", None), ("coin/swap", "스와핑", None), ("coin/panic", "마켓패닉", None), ("coin/ma", "코인 MA", None),
       ("sep", "주식", None), ("stock/gmo", "수급매매", None), ("stock/close", "종가베팅", None), ("stock/ma", "주식 MA", None), ("stock/trend", "마켓트렌드(주식)", None),
       ("sep", "기록", None), ("trades", "체결이력", None), ("daily", "일별수익", None), ("analysis", "분석", None), ("link", "연결·시세", None), ("errors", "오류", None), ("operation", "계좌 설정", None), ("settings", "설정", None)]

# Feature modules (ui/feature_*.py) add pages / nav entries / top-bar buttons without touching this file: FEATURES lists them, each has install(win).
from . import features

class MainWindow(QtWidgets.QMainWindow):
    def __init__(self, hub, demo=False, actions=None, bridge=None, secrets=None):
        super().__init__(); self.hub, self.demo, self.actions, self.bridge, self.secrets = hub, demo, actions or {}, bridge, secrets; self.setWindowTitle("ARTITRADE" + (" — DEMO 데이터" if demo else " — PAPER")); self.resize(1280, 760); self.setMinimumSize(900, 560)
        root = QtWidgets.QWidget(); root.setObjectName("root"); self.setCentralWidget(root); h = QtWidgets.QHBoxLayout(root); h.setContentsMargins(0, 0, 0, 0); h.setSpacing(0)
        nav = QtWidgets.QFrame(); nav.setObjectName("nav"); nav.setFixedWidth(206); outer = QtWidgets.QVBoxLayout(nav); outer.setContentsMargins(0, 0, 0, 0); navscroll = QtWidgets.QScrollArea(); navscroll.setWidgetResizable(True); navscroll.setFrameShape(QtWidgets.QFrame.NoFrame); navscroll.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarAlwaysOff); navscroll.setStyleSheet("background:transparent;"); navbody = QtWidgets.QWidget(); navbody.setStyleSheet("background:transparent;"); navscroll.setWidget(navbody); outer.addWidget(navscroll); nl = QtWidgets.QVBoxLayout(navbody); nl.setContentsMargins(10, 12, 10, 12); nl.setSpacing(2)
        nl.addWidget(label("ARTITRADE", 14, bold=True)); nl.addWidget(label("자동매매 · PAPER" , 8.5, muted=True)); nl.addSpacing(8)
        self.stack = QtWidgets.QStackedWidget(); self.pages = {}; self.btns = {}
        self.pages["home"] = HomePage(); self.pages["holdings"] = HoldingsPage(); self.pages["trades"] = TradesPage(); self.pages["daily"] = DailyPage(); self.pages["errors"] = ErrorsPage(); self.pages["settings"] = SettingsPage(); self.pages["waiting"] = WaitingPage(); self.pages["market"] = MarketPage(); self.pages["link"] = LinkPage(); self.pages["operation"] = OperationPage(); self.pages["analysis"] = AnalysisPage(); self.pages["operation"].bridge = None if demo else bridge
        self.nav_sections = {}; self._cur_section = None; self._nav_layout = nl
        for key, title, _ in NAV:
            if key == "sep":
                nl.addSpacing(6); nl.addWidget(label(title, 8.5, muted=True)); self._cur_section = title; self.nav_sections[title] = nl.count(); continue
            if "/" in key: m, s = key.split("/"); self.pages[key] = StrategyPage(m, s, title)
            self._add_nav_button(nl, key, title)
            if self._cur_section: self.nav_sections[self._cur_section] = nl.count()
        for p in self.pages.values(): self.stack.addWidget(p)
        self.nav_titles = {k: t for k, t, _ in NAV if k != "sep"}
        nl.addStretch(1); self.engine_lbl = label("엔진 시작 중…", 8.5, muted=True); nl.addWidget(self.engine_lbl); h.addWidget(nav)
        right = QtWidgets.QVBoxLayout(); right.setContentsMargins(0, 0, 0, 0); right.setSpacing(0); h.addLayout(right, 1)
        bar = QtWidgets.QFrame(); bar.setStyleSheet(f"background:#07090c;border-bottom:1px solid {T.LINE};"); bar.setFixedHeight(42); bl = QtWidgets.QHBoxLayout(bar); bl.setContentsMargins(16, 0, 16, 0)
        self.title = label("홈", 12.5, bold=True); bl.addWidget(self.title); bl.addStretch(1); self.chips = QtWidgets.QHBoxLayout(); bl.addLayout(self.chips)
        paper = label("PAPER · 실주문 꺼짐", 9, color="#f5c36c", bold=True); paper.setStyleSheet("color:#f5c36c;background:#2a2312;border:1px solid #5a4a1c;border-radius:10px;padding:3px 10px;"); bl.addWidget(paper)
        if demo: d = label("DEMO 데이터 — 실제 원장이 아닙니다", 9, bold=True); d.setStyleSheet("color:#ff7b8f;background:#2a1217;border:1px solid #5a1c28;border-radius:10px;padding:3px 10px;"); bl.addWidget(d)
        pb = QtWidgets.QPushButton("전략 운영"); pb.setStyleSheet(f"QPushButton{{background:{T.SURFACE_HIGH};border:1px solid {T.LINE};border-radius:9px;padding:4px 12px;}}QPushButton:hover{{background:#1c222c;}}"); pb.clicked.connect(self.pause); bl.addWidget(pb)
        self.clock = label("", 9.5, muted=True); bl.addWidget(self.clock); right.addWidget(bar); right.addWidget(self.stack, 1)
        sp = self.pages["settings"]; sp.import_requested.connect(lambda: self.actions.get("import", lambda: None)()); sp.backup_requested.connect(lambda: self.actions.get("backup", lambda: None)()); sp.open_folder_requested.connect(self.open_folder)
        self.pages["home"].open_strategy.connect(lambda m, s: self.go(f"{m}/{s}" if f"{m}/{s}" in self.pages else "home"))
        for k, pg in self.pages.items():
            if hasattr(pg, "sell_requested"): pg.sell_requested.connect(self.sell)
            if hasattr(pg, "buy_now_requested"): pg.buy_now_requested.connect(self.buy_now)
            if hasattr(pg, "detail_requested"): pg.detail_requested.connect(lambda row, m, title, kind: dialogs.trade_detail(self, row, m, title, kind))
        self.pages["operation"].save_requested.connect(self.save_operation); sp.keys_requested.connect(self.keys); sp.pause_requested.connect(self.pause)
        self.current = None; self.boot_fn = None; self.hub_start = None; hub.boot.connect(self.on_boot); self.topbar = bl; self.topbar_anchor = self.clock
        features.install_all(self)
        self.current = None; self.go("home"); hub.updated.connect(self.on_data); t = QtCore.QTimer(self); t.timeout.connect(self._tick); t.start(1000); self._tick()
    def _add_nav_button(self, layout, key, title, index=None):
        b = QtWidgets.QPushButton(title); b.setObjectName("navbtn"); b.setCursor(QtCore.Qt.PointingHandCursor); b.clicked.connect(lambda _=False, k=key: self.go(k))
        layout.insertWidget(index, b) if index is not None else layout.addWidget(b); self.btns[key] = b
    def add_page(self, key, title, page, section=None):
        """Register a screen (called by feature modules). section = the nav heading to list it under ('코인 · 업비트', '주식', '기록'), None = '기록'."""
        self.pages[key] = page; self.stack.addWidget(page); self.nav_titles[key] = title; section = section or "기록"
        idx = self.nav_sections.get(section); self._add_nav_button(self._nav_layout, key, title, idx)
        for k, v in list(self.nav_sections.items()):
            if idx is not None and v >= idx: self.nav_sections[k] = v + 1
        if hasattr(page, "sell_requested"): page.sell_requested.connect(self.sell)
        if hasattr(page, "buy_now_requested"): page.buy_now_requested.connect(self.buy_now)
        if hasattr(page, "detail_requested"): page.detail_requested.connect(lambda row, m, t, kind: dialogs.trade_detail(self, row, m, t, kind))
        return page
    def replace_page(self, key, page):
        """Swap an existing screen for a richer one (feature modules); the nav button and title stay."""
        old = self.pages[key]; idx = self.stack.indexOf(old); self.stack.removeWidget(old); old.deleteLater(); self.pages[key] = page; self.stack.insertWidget(idx, page)
        if hasattr(page, "sell_requested"): page.sell_requested.connect(self.sell)
        if hasattr(page, "buy_now_requested"): page.buy_now_requested.connect(self.buy_now)
        if hasattr(page, "detail_requested"): page.detail_requested.connect(lambda row, m, t, kind: dialogs.trade_detail(self, row, m, t, kind))
        if self.current == key: self.stack.setCurrentWidget(page); self.hub.last and page.update_data(self.hub.last)
        return page
    def add_topbar_button(self, text, slot):
        b = QtWidgets.QPushButton(text); b.setStyleSheet(f"QPushButton{{background:{T.SURFACE_HIGH};border:1px solid {T.LINE};border-radius:9px;padding:4px 12px;}}QPushButton:hover{{background:#1c222c;}}"); b.clicked.connect(slot)
        self.topbar.insertWidget(self.topbar.indexOf(self.topbar_anchor), b); return b
    def go(self, key):
        self.current = key; self.stack.setCurrentWidget(self.pages[key]); self.title.setText(self.nav_titles.get(key, key))
        for k, b in self.btns.items(): b.setProperty("active", k == key); b.style().unpolish(b); b.style().polish(b)
        d = self.hub.last
        if d: self.pages[key].update_data(d)
    def _tick(self): self.clock.setText(time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime(time.time() + 9 * 3600)) + " KST")
    def on_data(self, d):
        self.pages[self.current].update_data(d)
        snap = d.get("snapshot") or {}; started = snap.get("started")
        self.engine_lbl.setText("데모 데이터" if d.get("demo") else ("엔진 실행 중" if started else "엔진 확인 중…")); self.engine_lbl.setStyleSheet(f"color:{T.PROFIT if started or d.get('demo') else T.MUTED};background:transparent;")
        self._chips(snap); self.pages["settings"].set_info(f"버전 {PC_HOST_VERSION} (PC)\n데이터 폴더: {paths.data_root()}\n원장 폴더: {paths.ledger_dir()}\n엔진: {'데모 데이터' if d.get('demo') else ('실행 중' if started else '확인 중')}\n마지막 갱신: {time.strftime('%H:%M:%S')}")
    def _chips(self, snap):
        while self.chips.count():
            it = self.chips.takeAt(0)
            if it.widget(): it.widget().deleteLater()
        try:
            ls = json.loads(json.loads((paths.state_dir() / "link_status_v0760.json").read_text(encoding="utf-8"))["state"])
        except Exception: ls = {}
        for k, n in (("internet", "인터넷"), ("upbit", "업비트"), ("kiwoom", "키움")):
            v = str(ls.get(k, "")); col = T.PROFIT if v == "ok" else T.WAIT if v in ("closed", "") else T.LOSS
            self.chips.addWidget(label(f"● {n}", 9, color=col))
    def open_folder(self): QtGui.QDesktopServices.openUrl(QtCore.QUrl.fromLocalFile(str(paths.data_root())))

    def _need_bridge(self):
        if self.bridge is None or self.demo: QtWidgets.QMessageBox.information(self, "ARTITRADE", "데모 화면에서는 엔진 동작을 쓸 수 없습니다."); return False
        return True
    def sell(self, position, market, owner):
        if self._need_bridge(): dialogs.manual_sell(self, self.bridge, position, market, owner, on_finished=self.hub.refresh_now)
    def pause(self):
        if self._need_bridge(): dialogs.pause_dialog(self, self.bridge)
    def buy_now(self, code):
        if not self._need_bridge() or not code: return
        if QtWidgets.QMessageBox.question(self, "즉시매수", f"{code} 종목을 가상계좌(PAPER)로 지금 매수 시도합니다. 실주문은 나가지 않습니다. 계속할까요?") != QtWidgets.QMessageBox.Yes: return
        dialogs.run_bg(lambda: self.bridge.gmo_immediate_buy(code), lambda r: (QtWidgets.QMessageBox.information(self, "즉시매수 결과", ("접수: " if r.get("ok") else "거절: ") + str({k: v for k, v in r.items() if k != "ok"})[:600]), self.hub.refresh_now()))
    def keys(self):
        if self.secrets is None or self.demo: QtWidgets.QMessageBox.information(self, "ARTITRADE", "데모 화면에서는 키를 저장할 수 없습니다."); return
        dialogs.keys_dialog(self, self.secrets, lambda: self.actions.get("restart", lambda: None)())

    def save_operation(self, settings):
        if not self._need_bridge(): return
        dialogs.run_bg(lambda: self.bridge.apply_operation(settings), lambda r: (self.pages["operation"].show_result(r, settings), self.hub.refresh_now()))

    def on_boot(self, state, detail):
        """Start-up gate of the ledger guards (FreshEpochGate / anti-rollback). There is no way around a block: no engine, no orders."""
        if state == "ready": self.banner.hide(); return
        if state == "blocked":
            self.banner.setText("엔진 시작 차단 · 원장 보호장치가 거절했습니다: " + detail + "\n기존 데이터는 자동으로 고치거나 덮어쓰지 않습니다. 폰에서 받은 정상 백업을 '설정 → 원장 가져오기'로 가져오거나 오류 ZIP을 만들어 확인하세요."); self.banner.show(); return
        box = QtWidgets.QMessageBox(self); box.setWindowTitle("새 설치 · 신규 PAPER 원장"); box.setText("이 PC에는 아직 원장이 없습니다.\n\n· 폰의 '전체 원장 백업'이 있으면 [원장 가져오기]를 고르세요(폰의 기록 이어서 사용).\n· 없으면 [새 원장으로 시작]: 모든 전략이 0건에서 시작하는 새 PAPER 원장을 만듭니다.")
        imp = box.addButton("원장 가져오기…", QtWidgets.QMessageBox.AcceptRole); fresh = box.addButton("새 원장으로 시작", QtWidgets.QMessageBox.DestructiveRole); box.addButton("나중에", QtWidgets.QMessageBox.RejectRole); box.exec(); clicked = box.clickedButton()
        if clicked is imp: self.go("settings"); self.actions.get("import", lambda: None)()
        elif clicked is fresh:
            from . import dialogs
            def job():
                from .. import guard; from ..host import FreshStartRequired
                guard.fresh_start(); self.hub.host.start(); return {"ok": True}
            dialogs.run_bg(job, lambda r: (self.hub.boot.emit("ready", "") if r.get("ok") else self.hub.boot.emit("blocked", f"{r.get('error')} {r.get('detail')}"), self.hub_start() if r.get("ok") and self.hub_start else None))
        else: self.banner.setText("원장이 없어 엔진이 시작되지 않았습니다. 설정에서 원장을 가져오거나 프로그램을 다시 시작해 새 원장을 만드세요."); self.banner.show()
