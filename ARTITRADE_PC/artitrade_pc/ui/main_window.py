import json, os, pathlib, sys, time
from PySide6 import QtCore, QtGui, QtWidgets
from . import theme as T
from .widgets import label, fade_in
from .pages import HomePage, StrategyPage, HoldingsPage, TradesPage, DailyPage, ErrorsPage, SettingsPage, WaitingPage, MarketPage, LinkPage, OperationPage, AnalysisPage
from . import dialogs
from .. import paths, edition, PC_HOST_VERSION, model as M

NAV = [("home", "홈", None), ("holdings", "통합 보유종목", None), ("daily", "일별수익", None),
       ("sep", "주식", None), ("stock/gmo", "수급매매", None), ("stock/close", "종가베팅", None), ("stock/news", "뉴스매매", None), ("stock/ma", "주식 MA", None), ("stock/trend", "마켓트렌드", None),
       ("sep", "코인", None), ("coin/unified", "유니파이드 전략", None),
       *(() if edition.LIVE else (("sep", "코인 · 청산 전용", "collapsed"), ("coin/swap", "스와핑", None), ("coin/panic", "마켓패닉", None), ("coin/ma", "코인 MA", None))),
       ("sep", "분석 · 기록", "collapsed"), ("market", "시장 점수", None), ("analysis", "분석", None), ("trades", "통합 체결이력", None),
       ("sep", "관리", None), ("operation", "계좌 설정", None), ("link", "연결·시세", None), ("errors", "오류 기록", None)]

# Feature modules (ui/feature_*.py) add pages / nav entries / top-bar buttons without touching this file: FEATURES lists them, each has install(win).
from . import features

class MainWindow(QtWidgets.QMainWindow):
    def __init__(self, hub, demo=False, actions=None, bridge=None, secrets=None):
        super().__init__(); self.hub, self.demo, self.actions, self.bridge, self.secrets = hub, demo, ({} if actions is None else actions), bridge, secrets; self.setWindowTitle(f"{edition.NAME} {PC_HOST_VERSION}" + (" — DEMO 데이터" if demo else "")); self.resize(1280, 760); self.setMinimumSize(900, 560)
        root = QtWidgets.QWidget(); root.setObjectName("root"); self.setCentralWidget(root); h = QtWidgets.QHBoxLayout(root); h.setContentsMargins(0, 0, 0, 0); h.setSpacing(0)
        nav = QtWidgets.QFrame(); nav.setObjectName("nav"); nav.setMinimumWidth(0); nav.setMaximumWidth(216); self._nav_frame = nav; self._nav_open = True; self._nav_anim = None
        outer = QtWidgets.QVBoxLayout(nav); outer.setContentsMargins(0, 0, 0, 0); navscroll = QtWidgets.QScrollArea(); navscroll.setWidgetResizable(True); navscroll.setFrameShape(QtWidgets.QFrame.NoFrame); navscroll.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarAlwaysOff); navscroll.setStyleSheet("background:transparent;"); navbody = QtWidgets.QWidget(); navbody.setStyleSheet("background:transparent;"); navscroll.setWidget(navbody); outer.addWidget(navscroll); nl = QtWidgets.QVBoxLayout(navbody); nl.setContentsMargins(10, 14, 10, 14); nl.setSpacing(3)
        brand_row = QtWidgets.QHBoxLayout(); brand_row.setContentsMargins(2, 0, 2, 0); brand_row.setSpacing(6)
        brand_row.addWidget(label(edition.NAME, 12 if edition.LIVE else 14, bold=True))
        ver_lbl = label(PC_HOST_VERSION, 8.2, color="#8fb8ff", bold=True)
        ver_lbl.setStyleSheet("color:#8fb8ff;background:#132033;border:1px solid #243b5c;border-radius:7px;padding:1px 6px;")
        brand_row.addWidget(ver_lbl); brand_row.addStretch(1); nl.addLayout(brand_row)
        nl.addWidget(label("자동매매", 8.5, muted=True)); nl.addSpacing(8)
        self.stack = QtWidgets.QStackedWidget(); self.pages = {}; self.btns = {}; self._btn_section = {}
        self.pages["home"] = HomePage(); self.pages["holdings"] = HoldingsPage(); self.pages["trades"] = TradesPage(); self.pages["daily"] = DailyPage(); self.pages["errors"] = ErrorsPage(); self.pages["settings"] = SettingsPage(); self.pages["waiting"] = WaitingPage(); self.pages["market"] = MarketPage(); self.pages["link"] = LinkPage(); self.pages["operation"] = OperationPage(); self.pages["analysis"] = AnalysisPage(); self.pages["operation"].bridge = None if demo else bridge
        self.nav_sections = {}; self._section_boxes = {}; self._section_headers = {}; self._cur_section = None; self._nav_layout = nl
        for key, title, mode in NAV:
            if key == "sep":
                self._create_nav_section(nl, title, collapsible=(mode == "collapsed"), collapsed=(mode == "collapsed"))
                self._cur_section = title
                if title == "관리":
                    pb = QtWidgets.QPushButton("전략 운영"); pb.setObjectName("navbtn"); pb.setCursor(QtCore.Qt.PointingHandCursor)
                    pb.setStyleSheet(f"QPushButton{{text-align:left;padding:8px 12px;border-radius:9px;color:#9ed4ff;background:#0e1b2a;border:1px solid #1f3954;font-weight:bold;}}QPushButton:hover{{background:#15283d;border-color:{T.PROFIT};color:{T.TEXT};}}")
                    pb.clicked.connect(self.pause); self.nav_sections["관리"].addWidget(pb)
                continue
            if "/" in key: m, s = key.split("/"); self.pages[key] = StrategyPage(m, s, title)
            target_lay = self.nav_sections.get(self._cur_section, nl) if self._cur_section else nl
            self._add_nav_button(target_lay, key, title, section=self._cur_section)
        for p in self.pages.values(): self.stack.addWidget(p)
        self.nav_titles = {k: t for k, t, _ in NAV if k != "sep"}
        self.nav_titles.setdefault("waiting", "매수대기")
        self.nav_titles.setdefault("settings", "설정")
        nl.addStretch(1); self.engine_lbl = label("엔진 시작 중…", 8.5, muted=True); nl.addWidget(self.engine_lbl); h.addWidget(nav)
        right = QtWidgets.QVBoxLayout(); right.setContentsMargins(0, 0, 0, 0); right.setSpacing(0); h.addLayout(right, 1)
        bar = QtWidgets.QFrame(); bar.setStyleSheet(f"background:#080b11;border-bottom:1px solid {T.LINE};"); bar.setFixedHeight(46); bl = QtWidgets.QHBoxLayout(bar); bl.setContentsMargins(12, 0, 16, 0); bl.setSpacing(8)
        self.nav_toggle = QtWidgets.QPushButton("☰"); self.nav_toggle.setFixedSize(32, 30); self.nav_toggle.setCursor(QtCore.Qt.PointingHandCursor); self.nav_toggle.setToolTip("왼쪽 메뉴 접기 / 펼치기")
        self.nav_toggle.setStyleSheet(f"QPushButton{{background:#121925;border:1px solid #243248;border-radius:9px;padding:0;font-size:12pt;color:{T.MUTED};}}QPushButton:hover{{background:#1c2738;border-color:{T.PROFIT};color:{T.TEXT};}}")
        self.nav_toggle.clicked.connect(lambda _=False: self.toggle_sidebar()); bl.addWidget(self.nav_toggle)
        self.title = label("홈", 12.5, bold=True); bl.addWidget(self.title); bl.addStretch(1); self.chips = QtWidgets.QHBoxLayout(); self.chips.setSpacing(6); bl.addLayout(self.chips)
        self._link_pills = {}; self._last_chip_state = None; self._last_chip_read = 0.0; self._last_chip_live_key = None; self._last_engine_state = None; self._page_anim = None
        for k, n in (("internet", "인터넷"), ("upbit", "업비트"), ("kiwoom", "키움"), ("bybit", "바이비트")):
            p_btn = QtWidgets.QPushButton(f"● {n}"); p_btn.setCursor(QtCore.Qt.PointingHandCursor); p_btn.setFixedHeight(26); p_btn.setFont(T.app_font(8.8, True))
            p_btn.clicked.connect(lambda _=False: self.go("link")); self.chips.addWidget(p_btn); self._link_pills[k] = (p_btn, n)
        if demo: d = label("DEMO 데이터 — 실제 원장이 아닙니다", 9, bold=True); d.setStyleSheet("color:#ff7b8f;background:#2a1217;border:1px solid #5a1c28;border-radius:10px;padding:3px 10px;"); bl.addWidget(d)
        sb = QtWidgets.QPushButton("⚙ 설정"); sb.setCursor(QtCore.Qt.PointingHandCursor); sb.setFixedHeight(28)
        sb.setStyleSheet(f"QPushButton{{background:#131b28;border:1px solid #26354d;border-radius:9px;padding:3px 12px;color:{T.TEXT};font-weight:bold;}}QPushButton:hover{{background:#1b283b;border-color:{T.PROFIT};}}")
        sb.clicked.connect(lambda _=False: self.go("settings")); bl.addWidget(sb); self.btns["settings"] = sb
        self.clock = label("", 9.5, muted=True); bl.addWidget(self.clock); right.addWidget(bar)
        self.banner = label("", 9.5, color=T.LOSS); self.banner.setWordWrap(True); self.banner.setStyleSheet("color:#ff9aa9;background:#2a1217;border-bottom:1px solid #5a1c28;padding:8px 16px;"); self.banner.hide(); right.addWidget(self.banner)
        self.clock_banner = label("", 9.5, color=T.LOSS); self.clock_banner.setWordWrap(True); self.clock_banner.setStyleSheet("color:#ffd49a;background:#2a2012;border-bottom:1px solid #5a431c;padding:8px 16px;"); self.clock_banner.hide(); right.addWidget(self.clock_banner)
        right.addWidget(self.stack, 1)
        sp = self.pages["settings"]; sp.import_requested.connect(lambda: self._run_action("import")); sp.backup_requested.connect(lambda: self._run_action("backup")); sp.export_requested.connect(self._run_action); sp.change_root_requested.connect(lambda: self._run_action("change_root")); sp.open_folder_requested.connect(self.open_folder)
        self.pages["home"].open_strategy.connect(lambda m, s: self.go(f"{m}/{s}" if f"{m}/{s}" in self.pages else "home"))
        for k, pg in self.pages.items():
            if hasattr(pg, "sell_requested"): pg.sell_requested.connect(self.sell)
            if hasattr(pg, "buy_now_requested"): pg.buy_now_requested.connect(self.buy_now)
            if hasattr(pg, "detail_requested"): pg.detail_requested.connect(lambda row, m, title, kind: dialogs.trade_detail(self, row, m, title, kind))
        self.pages["operation"].save_requested.connect(self.save_operation); sp.keys_requested.connect(self.keys); sp.pause_requested.connect(self.pause)
        self.current = None; self.boot_fn = None; self.hub_start = None; hub.boot.connect(self.on_boot); self.topbar = bl; self.topbar_anchor = self.clock
        features.install_all(self)
        self._chips({}, force=True)
        self.current = None; self.go("home"); hub.updated.connect(self.on_data); t = QtCore.QTimer(self); t.timeout.connect(self._tick); t.start(1000); self._tick()
    def toggle_sidebar(self):
        self._nav_open = not self._nav_open
        anim = QtCore.QPropertyAnimation(self._nav_frame, b"maximumWidth", self)
        anim.setDuration(160); anim.setEasingCurve(QtCore.QEasingCurve.OutCubic)
        anim.setStartValue(self._nav_frame.width()); anim.setEndValue(216 if self._nav_open else 0)
        self._nav_anim = anim; anim.start()
    def _create_nav_section(self, nl, title, collapsible=False, collapsed=False):
        nl.addSpacing(8)
        box = QtWidgets.QWidget(); box.setStyleSheet("background:transparent;"); bl = QtWidgets.QVBoxLayout(box); bl.setContentsMargins(0, 0, 0, 0); bl.setSpacing(2)
        if collapsible:
            hdr = QtWidgets.QPushButton(f"{'▸' if collapsed else '▾'}  {title}")
            hdr.setCursor(QtCore.Qt.PointingHandCursor); hdr.setFont(T.app_font(8.8, True))
            hdr.setStyleSheet(f"QPushButton{{color:{T.MUTED};background:transparent;border:none;text-align:left;padding:4px 6px;border-radius:6px;}}QPushButton:hover{{color:{T.TEXT};background:#121720;}}")
            hdr.clicked.connect(lambda _=False, t=title: self._toggle_section(t))
            nl.addWidget(hdr); self._section_headers[title] = hdr; box.setVisible(not collapsed)
        else:
            nl.addWidget(label(title, 8.5, muted=True))
        nl.addWidget(box); self._section_boxes[title] = box; self.nav_sections[title] = bl
    def _toggle_section(self, title, expand=None):
        box = self._section_boxes.get(title); hdr = self._section_headers.get(title)
        if box is None: return
        show = (not box.isVisible()) if expand is None else bool(expand)
        box.setVisible(show)
        if hdr is not None: hdr.setText(f"{'▾' if show else '▸'}  {title}")
    def _add_nav_button(self, layout, key, title, section=None):
        b = QtWidgets.QPushButton(title); b.setObjectName("navbtn"); b.setCursor(QtCore.Qt.PointingHandCursor); b.clicked.connect(lambda _=False, k=key: self.go(k))
        layout.addWidget(b); self.btns[key] = b
        if section: self._btn_section[key] = section
    def add_page(self, key, title, page, section=None, show_in_nav=True):
        """Register a screen (called by feature modules). section = nav group name; show_in_nav=False keeps page accessible by code without cluttering sidebar."""
        self.pages[key] = page; self.stack.addWidget(page); self.nav_titles[key] = title
        if show_in_nav:
            sec = section or "분석 · 기록"
            if sec == "기록": sec = "분석 · 기록"
            elif sec == "코인 · 업비트": sec = "코인"
            lay = self.nav_sections.get(sec) or self.nav_sections.get("분석 · 기록") or self._nav_layout
            self._add_nav_button(lay, key, title, section=sec)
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
        prev = self.current; self.current = key; page = self.pages[key]; self.stack.setCurrentWidget(page); self.title.setText(self.nav_titles.get(key, key))
        sec = self._btn_section.get(key)
        if sec and sec in self._section_headers: self._toggle_section(sec, expand=True)
        for k in (prev, key):
            b = self.btns.get(k)
            if b is not None: b.setProperty("active", k == key); b.style().unpolish(b); b.style().polish(b)
        d = self.hub.last
        if d:
            page.update_data(d)
            if key == "settings": self._update_settings_info(d)
        if prev != key:
            fade_in(page, index=0, ms=100)
    def _tick(self): self.clock.setText(time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime(time.time() + 9 * 3600)) + " KST")
    def _update_settings_info(self, d):
        snap = d.get("snapshot") or {}; started = bool(snap.get("started") or snap.get("engine_initialized"))
        self.pages["settings"].set_info(f"버전 {PC_HOST_VERSION} (PC)\n데이터 폴더: {paths.data_root()}\n원장 폴더: {paths.ledger_dir()}\n엔진: {'데모 데이터' if d.get('demo') else ('실행 중' if started else '확인 중')}\n마지막 갱신: {time.strftime('%H:%M:%S')}")
    def on_data(self, d):
        self.pages[self.current].update_data(d)
        snap = d.get("snapshot") or {}
        pre = snap.get("startup_preload_v081") if isinstance(snap.get("startup_preload_v081"), dict) else {}
        started = bool(snap.get("started") or snap.get("engine_initialized") or pre.get("engine_initialized") or (self.hub and getattr(self.hub, "host", None) and getattr(self.hub.host, "started", False)))
        demo = bool(d.get("demo"))
        eng_st = (demo, started, bool(d.get("cached")))
        if eng_st != self._last_engine_state:
            self._last_engine_state = eng_st
            if demo: txt, col = "데모 데이터", T.PROFIT
            elif started: txt, col = "엔진 실행 중", T.PROFIT
            elif d.get("cached"): txt, col = "캐시 표시 · 엔진 시작 중…", T.WAIT
            else: txt, col = "엔진 확인 중…", T.MUTED
            self.engine_lbl.setText(txt); self.engine_lbl.setStyleSheet(f"color:{col};background:transparent;")
        self._chips(snap, d.get("records"))
        if self.current == "settings": self._update_settings_info(d)
    def _chips(self, snap, rec=None, force=False):
        snap = snap if isinstance(snap, dict) else {}
        rec = rec if isinstance(rec, dict) else {}
        health = rec.get("market_feed_health_v004") if isinstance(rec.get("market_feed_health_v004"), dict) else (snap.get("market_feed_health_v004") if isinstance(snap.get("market_feed_health_v004"), dict) else {})
        ch = health.get("coin") if isinstance(health.get("coin"), dict) else {}
        sh = health.get("stock") if isinstance(health.get("stock"), dict) else {}
        pre = snap.get("startup_preload_v081") if isinstance(snap.get("startup_preload_v081"), dict) else {}
        pre_c = pre.get("coin") if isinstance(pre.get("coin"), dict) else {}
        pre_s = pre.get("stock") if isinstance(pre.get("stock"), dict) else {}
        sfeed = snap.get("stock_feed") if isinstance(snap.get("stock_feed"), dict) else {}
        ch_age = ch.get("last_ws_quote_age_sec")
        ch_ws_ok = bool(ch.get("ws_connected") and (ch_age is None or float(ch_age) < 30.0))
        sh_ws_ok = bool(sh.get("ws_registered"))
        started = bool(snap.get("started") or snap.get("engine_initialized") or pre.get("engine_initialized") or ch_ws_ok or sh_ws_ok or (self.hub and getattr(self.hub, "host", None) and getattr(self.hub.host, "started", False)))
        coin_st = snap.get("coin") if isinstance(snap.get("coin"), dict) else None
        stock_st = snap.get("stock") if isinstance(snap.get("stock"), dict) else None
        coin_on = bool((coin_st and coin_st.get("connected")) or pre_c.get("ws_ready") or ch_ws_ok)
        stock_on = bool((stock_st and stock_st.get("connected")) or pre_s.get("ws_ready") or sfeed.get("ws_session_confirmed") or sh_ws_ok)
        stock_sess_req = pre_s.get("session_required")
        live_key = (self.demo, started, coin_on, stock_on, stock_sess_req, str([(k, x.get("key"), bool(x.get("at")), x.get("ok")) for k, x in (rec.get("live_links") or {}).items()]))
        now = time.monotonic()
        if not force and live_key == self._last_chip_live_key and now - self._last_chip_read < 1.0: return
        self._last_chip_read = now; self._last_chip_live_key = live_key
        try:
            ls = json.loads(json.loads((paths.state_dir() / "link_status_v0760.json").read_text(encoding="utf-8"))["state"])
        except Exception: ls = {}
        vals = {k: str(ls.get(k, "") or "unk") for k in ("internet", "upbit", "kiwoom", "bybit")}
        from datetime import datetime, timedelta, timezone
        _kst = datetime.now(timezone(timedelta(hours=9)))
        _hm = _kst.hour * 60 + _kst.minute
        _is_break = _kst.weekday() < 5 and ((530 <= _hm < 540) or (930 <= _hm < 940))
        _off_st = "break" if _is_break else "closed"
        _closed_now = _kst.weekday() >= 5 or _hm < 480 or _hm >= 1200
        if not self.demo:
            if not started:
                for k in ("upbit", "kiwoom", "bybit"):
                    if vals[k] == "ok": vals[k] = "wait"
            else:
                if coin_on: vals["upbit"] = "ok"
                elif vals["upbit"] == "ok": vals["upbit"] = "wait"
                # 0.3.33 (owner 12-18): the session decides first - after 20:00 / before 08:00 / weekends the Kiwoom socket may still be open but no quotes come, so it is 장마감, not 정상
                if _closed_now or stock_sess_req is False: vals["kiwoom"] = "closed"
                elif _is_break: vals["kiwoom"] = "break"
                elif stock_on: vals["kiwoom"] = "ok"
                elif vals["kiwoom"] == "ok": vals["kiwoom"] = "wait"
                if vals["internet"] == "unk" and (coin_on or stock_on): vals["internet"] = "ok"
        if edition.LIVE and not self.demo:
            from .. import system_probe as PR
            vals = {k: PR.account_state(rec, k, v) for k, v in vals.items()}
        state_tuple = tuple(vals[k] for k in ("internet", "upbit", "kiwoom", "bybit"))
        if state_tuple == self._last_chip_state: return
        self._last_chip_state = state_tuple
        labels = {"ok": "정상", "break": "일시휴장", "closed": "장마감", "slow": "지연", "wait": "시세 대기 · 준비 중", "down": "끊김", "bad": "불안정", "unk": "확인 중", "nokey": "API 키 없음", "off": "꺼 둠", "check": "계좌 확인 중", "denied": "계좌 읽기 실패"}
        for (k, (btn, name)), v in zip(self._link_pills.items(), state_tuple):
            btn.setText(f"● {name}" + {"nokey": " 키 없음", "off": " 꺼 둠", "denied": " 계좌 실패"}.get(v, ""))
            if v == "ok": fg, bg, bd = T.PROFIT, "#0f271e", "#1e543f"
            elif v in ("down", "bad", "denied"): fg, bg, bd = T.LOSS, "#2a1218", "#5f2330"
            elif v in ("break", "closed", "slow", "wait", "check"): fg, bg, bd = T.WAIT, "#272010", "#59471d"
            else: fg, bg, bd = T.MUTED, T.SURFACE_HIGH, T.LINE
            btn.setStyleSheet(f"QPushButton{{color:{fg};background:{bg};border:1px solid {bd};border-radius:12px;padding:2px 10px;}}QPushButton:hover{{border-color:{fg};}}")
            btn.setToolTip(f"{name} 연결 상태: {labels.get(v, v)} (클릭하여 연결·시세 화면으로 이동)")
    def open_folder(self): QtGui.QDesktopServices.openUrl(QtCore.QUrl.fromLocalFile(str(paths.data_root())))
    def _run_action(self, key):
        fn = self.actions.get(key)
        if callable(fn): fn()
        else: QtWidgets.QMessageBox.information(self, "ARTITRADE", "데모 화면이거나 아직 작업이 준비되지 않았습니다.")

    def _need_bridge(self):
        if self.bridge is None or self.demo: QtWidgets.QMessageBox.information(self, "ARTITRADE", "데모 화면에서는 엔진 동작을 쓸 수 없습니다."); return False
        return True
    def sell(self, position, market, owner):
        if self._need_bridge(): dialogs.manual_sell(self, self.bridge, position, market, owner, on_finished=self.hub.refresh_now)
    def pause(self):
        if self._need_bridge(): dialogs.pause_dialog(self, self.bridge)
    def buy_now(self, code):
        if not self._need_bridge() or not code: return
        if QtWidgets.QMessageBox.question(self, "즉시매수", (f"{code} 종목을 지금 실제 계좌의 돈으로 삽니다. 계속할까요?" if edition.LIVE else f"{code} 종목을 가상계좌(PAPER)로 지금 매수 시도합니다. 실주문은 나가지 않습니다. 계속할까요?")) != QtWidgets.QMessageBox.Yes: return
        dialogs.run_bg(lambda: self.bridge.gmo_immediate_buy(code), lambda r: (QtWidgets.QMessageBox.information(self, "즉시매수 결과", ("접수: " if r.get("ok") else "거절: ") + str({k: v for k, v in r.items() if k != "ok"})[:600]), self.hub.refresh_now()))
    def keys(self):
        if self.secrets is None or self.demo: QtWidgets.QMessageBox.information(self, "ARTITRADE", "데모 화면에서는 키를 저장할 수 없습니다."); return
        dialogs.keys_dialog(self, self.secrets, self._keys_saved)
    def _keys_saved(self, new):
        """실전: used at once, the program stays open. The paper program's engine reads its keys only at the start."""
        if not edition.LIVE or any(k.startswith("kiwoom") for k in new): self._run_action("restart"); return
        host = self.hub.host
        def job():
            if not getattr(host, "started", False): return {"ok": True}      # the engine reads the saved keys when it starts
            if getattr(host, "_client", None) is not None: return host._client.call("live_keys", timeout=30.0)
            from .. import live; res = live.new_keys(self.secrets.get()); return {"ok": res is not None, "links": res or {}}
        def done(r):
            self.hub.refresh_now(); bad = [f"{ {'coin': '업비트', 'perp': '바이비트'}.get(m, m)}: {why}" for m, why in (r.get("links") or {}).items() if why]
            if not r.get("ok"): QtWidgets.QMessageBox.warning(self, "API 키", "키는 저장했지만 바로 적용하지 못했습니다. 프로그램을 다시 켜면 적용됩니다.")
            elif bad: QtWidgets.QMessageBox.warning(self, "API 키", "키는 저장했지만 계좌를 읽지 못했습니다.\n" + "\n".join(bad))
        dialogs.run_bg(job, done)

    def save_operation(self, settings):
        if not self._need_bridge(): return
        dialogs.run_bg(lambda: self.bridge.apply_operation(settings), lambda r: (self.pages["operation"].show_result(r, settings), self.hub.refresh_now()))

    def set_clock_warning(self, text):
        """0.3.32: PC clock offset warning (own banner: the engine-start banner is cleared by 'ready')."""
        try:
            if text: self.clock_banner.setText(text); self.clock_banner.show()
            else: self.clock_banner.hide()
        except Exception: pass

    def on_boot(self, state, detail):
        """Start-up gate of the ledger guards (FreshEpochGate / anti-rollback). There is no way around a block: no engine, no orders."""
        if state == "ready": self.banner.hide(); return
        from .. import boot_verdict as BV
        if state == "blocked" and BV.kind_of_text(detail) == BV.TRANSPORT: state = "stalled"   # 0.3.34: a caller that still says 'blocked' for a missing answer is corrected here
        if state == "stalled":
            self.banner.setText("엔진 응답 지연 · 원장 보호장치 거절이 아닙니다: " + detail + "\n엔진이 바빠 화면 요청에 제때 답하지 못했습니다. 매매는 엔진이 계속 수행하며 화면이 자동으로 다시 확인합니다. 응답이 오면 이 표시는 사라집니다."); self.banner.show(); return
        if state == "unreachable":
            self.banner.setText("엔진이 약 10분간 응답하지 않습니다 · 원장 보호장치 거절이 아닙니다: " + detail + "\n프로그램을 종료한 뒤 다시 실행하세요. 원장은 그대로 보존됩니다."); self.banner.show(); return
        if state == "failed":
            self.banner.setText("엔진 시작 실패 · 원장 보호장치 거절이 아닙니다: " + detail + "\n프로그램을 다시 실행하세요. 같은 표시가 반복되면 오류 ZIP을 만들어 확인하세요."); self.banner.show(); return
        if state == "blocked":
            self.banner.setText("엔진 시작 차단 · 원장 보호장치가 거절했습니다: " + detail + "\n기존 데이터는 자동으로 고치거나 덮어쓰지 않습니다. 폰에서 받은 정상 백업을 '설정 → 원장 가져오기'로 가져오거나 오류 ZIP을 만들어 확인하세요."); self.banner.show(); return
        box = QtWidgets.QMessageBox(self); box.setWindowTitle("새 설치 · 신규 원장"); box.setText("이 PC에는 아직 원장이 없습니다.\n\n· 폰의 '전체 원장 백업'이 있으면 [원장 가져오기]를 고르세요(폰의 기록 이어서 사용).\n· 없으면 [새 원장으로 시작]: 모든 전략이 0건에서 시작하는 새 원장을 만듭니다.")
        imp = box.addButton("원장 가져오기…", QtWidgets.QMessageBox.AcceptRole); fresh = box.addButton("새 원장으로 시작", QtWidgets.QMessageBox.DestructiveRole); box.addButton("나중에", QtWidgets.QMessageBox.RejectRole); box.exec(); clicked = box.clickedButton()
        if clicked is imp: self.go("settings"); self._run_action("import")
        elif clicked is fresh:
            from . import dialogs
            def job():
                from .. import guard; from ..host import FreshStartRequired
                guard.fresh_start(); self.hub.host.start(); return {"ok": True}
            dialogs.run_bg(job, lambda r: (self.hub.boot.emit("ready", "") if r.get("ok") else self.hub.boot.emit("blocked" if "GuardBlocked" in f"{r.get('error')} {r.get('detail')}" else "failed", f"{r.get('error')} {r.get('detail')}"), self.hub_start() if r.get("ok") and self.hub_start else None))
        else: self.banner.setText("원장이 없어 엔진이 시작되지 않았습니다. 설정에서 원장을 가져오거나 프로그램을 다시 시작해 새 원장을 만드세요."); self.banner.show()
