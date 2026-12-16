"""Screens of the strategy board feature: StrategyBoardPage (renderHome + StrategyBoardUi), HoldingsBoardPage (renderIntegratedPositions + HoldingsOverviewUi),
HomeBoardPage (renderIntegratedHome + IntegratedBoardUi) and the full holding card (buildHoldingCard)."""
import time
from PySide6 import QtCore, QtGui, QtWidgets
from . import theme as T
from .motion import Tween, decelerate
from .pages import Page, Flow, clear_layout, table, heading
from .widgets import Spark, Donut, fade_in
from .strategy_board_widgets import (Box, lbl, AutoLabel, Glide, DivBar, amount_line, WinBar, SignedAmountBar, CountGlyph, InsightGlyph, PnlTrendChart, FoldPill,
                                     fold_container_colors, PriceLadder, pt, mcolor, tone_of, bar_scale)
from .. import model as M, analysis as A, guard, strategy_board_model as B

NAV_PREFS = "artitrade_ui_navigation_v1"
def ui_prefs(): return guard.Prefs(NAV_PREFS)
def collapsed_groups(): v = ui_prefs().get("collapsed_groups_v1", []); return set(v) if isinstance(v, list) else set()
def set_collapsed(keys, folded):
    cur = collapsed_groups()
    for k in keys: cur.add(k) if folded else cur.discard(k)
    ui_prefs().put(collapsed_groups_v1=sorted(cur))

_cache = {"key": None, "val": None}
_insights_cache = {}
def board_data(d):
    """totals / frame stats / trends of one refresh, computed once and shared by the Home, strategy and holdings pages."""
    rec = d.get("records") or {}; snap = d.get("snapshot") or {}; live = snap.get("stock_quote_live_v086") if isinstance(snap.get("stock_quote_live_v086"), dict) else {}
    key = (id(rec), str(live.get("revision", "")))
    if _cache["key"] != key:
        now = int(time.time() * 1000); _cache["val"] = B.build_all(rec, snap, now); _cache["key"] = key; _insights_cache.clear()
    return _cache["val"]

def ledger_block_reason(): return str(guard.Prefs(guard.GUARD_PREF).get("blocked_reason", "") or "")
def blocked_widget():
    box = QtWidgets.QWidget(); l = QtWidgets.QVBoxLayout(box); l.setContentsMargins(10, 20, 10, 8); l.addWidget(lbl("원장 무결성 오류 · 매매 중단", 19, "#ff919b", True))
    why = str(guard.Prefs(guard.GUARD_PREF).get("release_reason_v0850", "") or "")
    d = lbl("체결기록이 이전 상태로 변경되었을 수 있어 원장 복원과 전략 실행을 차단했습니다. 기존 기록을 자동 덮어쓰지 않습니다." + (f"\n\n재검증 결과: {why}" if why else ""), 13, T.MUTED, single=False); l.addWidget(d); return box

def fmt_qty(v):
    if not M.finite(v): return "—"
    return f"{v:,.0f}" if abs(v) >= 100 else f"{v:,.2f}".rstrip("0").rstrip(".") if v != int(v) else f"{int(v):,}"
def row_timestamp(r):
    for k in ("filled_at", "executed_at", "fill_time", "trade_time", "exit_at", "sold_at", "closed_at", "ts", "time", "at", "timestamp", "created_at", "buy_at", "entry_at", "entry_ts", "ref_ts", "ref_at", "reference_ts", "event_date", "gmo_event_date", "event_day"):
        if r.get(k) not in (None, ""):
            t = M.to_ms(r[k])
            if t: return t
    return 0
def short_kst(ms):
    import datetime as dt
    return "시각 미기록" if ms <= 0 else dt.datetime.fromtimestamp(ms / 1000, M.KST).strftime("%m.%d %H:%M")
def fill_time_of(row, kind="positions"):
    keys = ("buy_filled_at", "entry_filled_at", "filled_at", "buy_at", "entry_at", "entry_ts", "buy_ts", "time", "ts", "created_at") if kind == "positions" else ("submitted_at", "ordered_at", "order_at", "created_at", "since_ts", "buy_at", "at", "ts")
    for k in keys:
        v = row.get(k)
        if v in (None, "") or not str(v).strip(): continue
        ms = M.to_ms(v)
        if ms: return M.kst_full(v)
    return "체결시각 미기록"

# ------------------------------------------------------------------ the full holding card (buildHoldingCard)
def info_panel(title, accent):
    box = Box("#10161f", "#243040", 11); l = QtWidgets.QVBoxLayout(box); l.setContentsMargins(9, 6, 9, 7); l.setSpacing(0)
    head = QtWidgets.QHBoxLayout(); bar = QtWidgets.QFrame(); bar.setFixedSize(3, 11); bar.setStyleSheet(f"background:{accent};border-radius:2px;"); head.addWidget(bar); head.addSpacing(3)
    from .strategy_board_widgets import lighten
    head.addWidget(lbl(title, 11, lighten(accent, .25).name(), True)); head.addStretch(1); l.addLayout(head); return box, l
def panel_row(layout, key, value, color):
    r = QtWidgets.QHBoxLayout(); r.setSpacing(4); k = lbl(key, 11, T.MUTED); k.setFixedHeight(22); r.addWidget(k, 7); v = AutoLabel(value, 13, 8, color, True, QtCore.Qt.AlignRight); v.setFixedHeight(22); r.addWidget(v, 16); layout.addLayout(r)
def hero_stat(parent_layout, key, value, color, weight, dot=None):
    col = QtWidgets.QVBoxLayout(); col.setSpacing(0); kr = QtWidgets.QHBoxLayout(); kr.setSpacing(3); kr.addWidget(lbl(key, 11, T.MUTED))
    if dot is not None: kr.addWidget(dot)
    kr.addStretch(1); col.addLayout(kr); v = AutoLabel(value, 20, 13, color, True); v.setFixedHeight(30); col.addWidget(v); parent_layout.addLayout(col, int(weight * 100)); return v

def holding_card(p, market, strategy, pnl, rate, accent, with_actions, on_sell=None, on_policy=None, on_detail=None, expanded=None, live_prices=None):
    """buildHoldingCard: strategy stripe, return pill, evaluated result + current price, price ladder (stop / buy / target), invested + timing panels, buy-reason drawer, 강제매도 / 정책이력."""
    tone = T.MUTED if (not M.finite(pnl) and not M.finite(rate)) else tone_of(pnl if M.finite(pnl) else rate)
    tile = Box(T.SURFACE, T.LINE, 13); outer = QtWidgets.QHBoxLayout(tile); outer.setContentsMargins(7, 9, 0, 9); outer.setSpacing(0)
    stripe = QtWidgets.QFrame(); stripe.setFixedWidth(4); stripe.setStyleSheet(f"background:{accent};border-radius:2px;"); outer.addWidget(stripe)
    bodyw = QtWidgets.QWidget(); body = QtWidgets.QVBoxLayout(bodyw); body.setContentsMargins(10, 0, 10, 0); body.setSpacing(2); outer.addWidget(bodyw, 1)
    top = QtWidgets.QHBoxLayout(); badge = lbl(M.frame_badge(p, strategy), 11, "#9ac7ff", True, QtCore.Qt.AlignCenter); badge.setFixedSize(57, 28); badge.setStyleSheet("color:#9ac7ff;background:#253758;border-radius:8px;"); top.addWidget(badge)
    name = M.name_of(p, market) + B.btc_tag(p) + (" · 트렌드" if B.is_trend_row(p) else ""); sym = AutoLabel(name, 16, 11, T.TEXT, True); sym.setFixedHeight(28); sym.setToolTip("더블클릭: 거래소 차트 열기")
    url = B.symbol_url(p, market)
    if url: sym.setCursor(QtCore.Qt.PointingHandCursor); sym.mouseDoubleClickEvent = lambda e, u=url: QtGui.QDesktopServices.openUrl(QtCore.QUrl(u))
    top.addSpacing(8); top.addWidget(sym, 1); top.addSpacing(6)
    pill = lbl(M.signed_pct(rate) if M.finite(rate) else "—", 16, tone, True, QtCore.Qt.AlignCenter); pill.setFixedHeight(28)
    pill.setStyleSheet(f"color:{tone};background:{mcolor(tone, 34).name(QtGui.QColor.HexArgb)};border:1px solid {mcolor(tone, 90).name(QtGui.QColor.HexArgb)};border-radius:12px;padding:0 10px;"); top.addWidget(pill); body.addLayout(top)
    qty, entry, current = B.position_qty(p), B.position_entry(p), B.position_mark(p); paid = M.num(p, "buy_amount", "gmo_cost_basis")
    if not M.finite(paid) and M.finite(entry) and entry > 0 and M.finite(qty) and qty > 0: paid = entry * qty
    dot = lbl("●", 10, "#78849a", align=QtCore.Qt.AlignCenter); dot.setFixedSize(14, 14); dot.setToolTip("시세 상태 확인 중")
    res = QtWidgets.QHBoxLayout(); res.setContentsMargins(0, 6, 0, 0); hero_stat(res, "평가손익", M.signed_won(pnl) if M.finite(pnl) else "—", tone, 1.35)
    vshort = B.is_short_row(p); quote_label = "저장가" if (M.is_stock_code(p) and p.get("stock_quote_status") == "LAST_LEDGER") else "현재가"
    if vshort: quote_label = "현재가 · " + B.price_age(int(p.get("mark_at", 0) or 0))
    now_text = (B.usdt(current) + " USDT" if vshort else M.price(current)) if M.finite(current) and current > 0 else "조회 중"
    now_value = hero_stat(res, quote_label, now_text, tone, 1.0, dot); body.addLayout(res)
    if live_prices is not None: live_prices.append({"position": p, "market": market, "strategy": strategy, "now_label": now_value, "dot": dot, "tone": tone})
    if not vshort:
        stop = M.num(p, "stop_loss_price"); first = B.first_profit_target_value(p, market, strategy); second = M.num(p, "second_profit_target"); stage = int(round(M.num(p, "profit_stage") if M.finite(M.num(p, "profit_stage")) else 0))
        show_second = stage == 1 and M.finite(second) and second > 0; all_sold = stage >= 2; target = second if show_second else (float("nan") if all_sold else first)
        ladder = PriceLadder(); ladder.set(stop, entry, target, current)
        exit_note = ""
        if M.finite(target) and M.finite(stop) and M.finite(entry) and stop < entry and target > entry: exit_note = f"손익비 1 : {round((target - entry) / (entry - stop) * 10) / 10:g}"
        stage_note = "1차 매도 완료" if stage == 1 else "1·2차 매도 완료" if all_sold else ""; known_t = M.finite(target) and target > 0
        target_open = "" if known_t else ("고점 추적" if all_sold else B.first_profit_target_text(p, market, strategy)); ladder.set_notes("미확인", target_open, stage_note, exit_note); body.addWidget(ladder)
    inv, il = info_panel("투입", "#70a6ff")
    if vshort: panel_row(il, "숏 진입가" if p.get("leg_side") == "SHORT" else "롱 진입가", (B.usdt(entry) + " USDT") if M.finite(entry) and entry > 0 else "—", T.TEXT)
    else: panel_row(il, "매수가", M.price(entry) if M.finite(entry) and entry > 0 else "—", T.TEXT)
    panel_row(il, "수량", fmt_qty(qty), T.TEXT); panel_row(il, "진입금액" if vshort else "매수금액", M.won(paid) if M.finite(paid) else "—", T.TEXT)
    if vshort:
        fp = M.num(p, "funding_pct")
        panel_row(il, "누적 펀비(반영됨)", f"{fp:+.2f}%" if M.finite(fp) else "0.00%", T.UP if M.finite(fp) and fp > 0 else T.DOWN if M.finite(fp) and fp < 0 else T.MUTED)
    when, wl = info_panel("시점", "#b096ff"); bought = row_timestamp(p); import datetime as dt; now_ms = int(dt.datetime.now().timestamp() * 1000)
    panel_row(wl, "진입 시각" if vshort else "매수 시각", short_kst(bought) if bought > 0 else fill_time_of(p), "#a8c1db")
    if M.is_stock_code(p): hd = p.get("hold_diagnostic") or {}; held = B.stock_label(bought, now_ms, strategy == "gmo", int(hd.get("hold_days", 0) or 0) if isinstance(hd, dict) else 0)
    else: held = B.coin_label(bought, now_ms, B.parse_millis(str(p.get("hold_until") or "")))
    if not held: held = B.hold_duration(bought, now_ms)
    panel_row(wl, "보유 기간", held or "—", "#a8c1db")
    bs = M.num(p, "buy_score")
    if not M.finite(bs):
        ms = ((p.get("entry_ctx") or {}).get("market_score") or {}) if isinstance(p.get("entry_ctx"), dict) else {}; bs = M.num(ms, "score") if isinstance(ms, dict) else float("nan")
    panel_row(wl, "진입 시장점수" if vshort else "매수 시장점수", f"{bs:+.1f}" if M.finite(bs) else "기록 없음", T.MUTED if not M.finite(bs) else T.UP if bs > 0 else T.DOWN if bs < 0 else "#a8c1db")
    lower = QtWidgets.QHBoxLayout(); lower.setContentsMargins(0, 6, 0, 0); lower.setSpacing(6); lower.addWidget(inv, 115); lower.addWidget(when, 100); body.addLayout(lower)
    if with_actions and (not vshort or strategy in ("swap", "panic")):
        acts = QtWidgets.QHBoxLayout(); acts.setContentsMargins(0, 8, 0, 0); acts.setSpacing(6)
        def btn(text, slot): b = QtWidgets.QPushButton(text); b.setFixedHeight(35); b.setFont(T.app_font(pt(12))); b.setStyleSheet(f"QPushButton{{background:{T.SURFACE_HIGH};border:1px solid {T.LINE};border-radius:9px;color:{T.TEXT};}}QPushButton:hover{{background:#1c222c;}}"); b.clicked.connect(slot); return b
        acts.addWidget(btn("강제매도", lambda _=False: on_sell and on_sell(p, market, strategy)), 1); acts.addWidget(btn("정책이력", lambda _=False: on_policy and on_policy(p, market, strategy)), 1)
        key = B.holding_drawer_key(p, market, strategy); expanded = expanded if expanded is not None else set()
        why = lbl(B.position_buy_reason(p), 12, "#b5cadd", single=False); why.setVisible(key in expanded); why.setContentsMargins(0, 6, 0, 0)
        rb = btn("매수 근거 ▴" if key in expanded else "매수 근거 ▾", lambda _=False: None)
        def toggle(_=False, rb=rb, why=why, key=key):
            show = key not in expanded; expanded.add(key) if show else expanded.discard(key); why.setVisible(show); rb.setText("매수 근거 ▴" if show else "매수 근거 ▾")
        rb.clicked.connect(toggle); acts.addWidget(rb, 1); body.addLayout(acts); body.addWidget(why)
    if on_detail: tile.setToolTip("더블클릭: 거래 상세 · 사유"); tile.mouseDoubleClickEvent = lambda e: on_detail(p, market, strategy)
    return tile

class _NullStore:
    def get(self, *_): return None
    def loading(self, *_): return False
    def request(self, *_): pass
    def drop(self, *_): pass

# ------------------------------------------------------------------ strategy board page
class StrategyBoardPage(Page):
    sell_requested = QtCore.Signal(object, str, str); buy_now_requested = QtCore.Signal(str); detail_requested = QtCore.Signal(object, str, str, str); policy_requested = QtCore.Signal(object, str, str); navigate = QtCore.Signal(str)
    def __init__(self, market, strategy, title):
        super().__init__(); self.m, self.s, self.title = market, strategy, title; self.memory = {}; self.sel = "all"; self.subtab = "dashboard"; self.exec_offset = 0
        self._sig = None; self._fast_key = None; self.expanded = set(); self.expanded_groups = set(); self.expanded_evidence = set(); self.live_prices = []; self.entered = False
        self.pending_renderer = None; self.executions_renderer = None; self.sections = {}; self._pending_scroll = None; self.store = _NullStore()
    def set_store(self, store):
        if store is not None:
            self.store = store
            try: store.changed.connect(self._on_evidence_changed)
            except Exception: pass
    def _on_evidence_changed(self, *_):
        if self.subtab == "executions" and self.isVisible() and getattr(self, "_last", None) is not None:
            self._sig = None; self.update_data(self._last)
    def showEvent(self, e): super().showEvent(e)
    def set_selected(self, key): self.sel = key; self._sig = None
    def _set_subtab(self, tab):
        if tab == self.subtab: return
        self.subtab = tab; self._sig = None; self.verticalScrollBar().setValue(0)
        d = getattr(self, "_last", None)
        if d is not None: self.update_data(d)
    def _set_exec_offset(self, off):
        self.exec_offset = off; self._sig = None; self.verticalScrollBar().setValue(0)
        d = getattr(self, "_last", None)
        if d is not None: self.update_data(d)
    def _keep_scroll_refresh(self):
        bar = self.verticalScrollBar(); pos = bar.value(); self._sig = None
        d = getattr(self, "_last", None)
        if d is not None: self.update_data(d)
        QtCore.QTimer.singleShot(0, lambda: bar.setValue(pos))
    def toggle_group(self, key):
        (self.expanded_groups.discard if key in self.expanded_groups else self.expanded_groups.add)(key); self._keep_scroll_refresh()
    def toggle_evidence(self, fill):
        from . import history_core as H
        key = H.trade_evidence_key(fill, self.m)
        if key in self.expanded_evidence: self.expanded_evidence.discard(key)
        else: self.expanded_evidence.add(key); self.store.drop(key); self.store.request([fill], self.m)
        self._keep_scroll_refresh()
    def refresh_evidence(self, fill):
        from . import history_core as H
        self.store.drop(H.trade_evidence_key(fill, self.m)); self.store.request([fill], self.m); self._keep_scroll_refresh()
    def _scroll_to(self, name):
        if name in ("dashboard", "positions", "pending", "executions"): self._set_subtab(name)
    def update_data(self, d):
        self._last = d
        rec = d.get("records") or {}; snap = d.get("snapshot") or {}
        live = snap.get("stock_quote_live_v086") if isinstance(snap.get("stock_quote_live_v086"), dict) else {}
        fk = (id(rec), str(live.get("revision", "")), self.subtab, self.sel, self.exec_offset, len(self.expanded), len(self.expanded_groups), len(self.expanded_evidence))
        if self._sig is not None and fk == self._fast_key: return
        self._fast_key = fk
        totals, frames, trends = board_data(d); st = totals[(self.m, self.s)]; pause = B.pause_state()
        scopes = B.build_scopes(self.m, self.s, st, frames, trends, pause)
        if self.sel not in [sc.key for sc in scopes]: self.sel = "all"
        feed = B.feed_info(snap, self.m)
        ikey = (self.m, self.s, id(rec))
        insights = _insights_cache.get(ikey)
        if insights is None:
            trades = A.trades(st.executions); insights = B.insights_of(self.m, self.s, trades); _insights_cache[ikey] = insights
        sig = (ledger_block_reason(), self.subtab, self.sel, self.exec_offset,
               tuple((sc.key, round(sc.total) if M.finite(sc.total) else None, round(sc.realized) if M.finite(sc.realized) else None, round(sc.unrealized) if M.finite(sc.unrealized) else None, sc.holding, sc.pending, sc.bought, sc.sold, len(sc.series)) for sc in scopes),
               tuple(insights), feed["line"], feed["badge"],
               len(st.positions), len(st.pending), len(st.executions),
               tuple(round(B.trade_pnl(p)) if M.finite(B.trade_pnl(p)) else 0 for p in st.positions) if self.subtab == "positions" else (),
               tuple(sorted(self.expanded)) if self.subtab == "positions" else (),
               tuple(sorted(self.expanded_groups)) if self.subtab == "executions" else (),
               tuple(sorted(self.expanded_evidence)) if self.subtab == "executions" else (),
               B.cw_error_note(rec, self.m, self.s), B.gmo_status(rec, st, self.m, self.s))
        if sig == self._sig: return
        self._sig = sig; animate = not self.entered; self.entered = True; self.setUpdatesEnabled(False)
        try:
            clear_layout(self.col); self.live_prices = []; self.sections = {}
            if ledger_block_reason(): self.col.addWidget(blocked_widget()); self.col.addStretch(1); return
            self.col.addWidget(self._tabs())
            note = B.cw_error_note(rec, self.m, self.s)
            if note: self.col.addWidget(lbl(note, 11, T.LOSS, single=False))
            g = B.gmo_status(rec, st, self.m, self.s)
            if g: self.col.addWidget(lbl(g[0], 11, "#ff7785" if g[1] else T.MUTED))
            self.col.addWidget(lbl(B.strategy_name(self.m, self.s), 20, T.TEXT, True))
            self.col.addWidget(self._subtabs(st))
            if self.subtab == "dashboard":
                self.col.addWidget(self._feed_card(feed)); self._board(scopes, insights, animate)
            elif self.subtab == "positions":
                self._render_positions(st)
            elif self.subtab == "pending":
                self._render_pending(rec, st)
            else:
                self._render_executions(rec, st)
            self.col.addStretch(1)
        finally:
            self.setUpdatesEnabled(True)
    def _subtabs(self, st):
        w = QtWidgets.QWidget(); h = QtWidgets.QHBoxLayout(w); h.setContentsMargins(0, 2, 0, 4); h.setSpacing(6)
        accent = B.palette(self.m, self.s)
        items = (("dashboard", "대시보드 · 패턴"), ("positions", f"보유종목 ({len(st.positions)})"), ("pending", f"매수대기 ({len(st.pending)})"), ("executions", f"체결이력 ({len(st.executions)})"))
        for key, text in items:
            active = key == self.subtab; b = QtWidgets.QPushButton(text); b.setFixedHeight(32); b.setCursor(QtCore.Qt.PointingHandCursor); b.setFont(T.app_font(pt(12.5), active))
            b.setStyleSheet(f"QPushButton{{background:{'#192a3d' if active else T.SURFACE};border:1.5px solid {accent if active else T.LINE};border-radius:10px;color:{T.TEXT if active else T.MUTED};padding:0 14px;}}QPushButton:hover{{border-color:{accent};color:{T.TEXT};}}")
            b.clicked.connect(lambda _=False, k=key: self._set_subtab(k)); h.addWidget(b)
        h.addStretch(1); return w
    # ---- strategy bar / tabs (buildStrategyBar)
    def _tabs(self):
        w = QtWidgets.QWidget(); h = QtWidgets.QHBoxLayout(w); h.setContentsMargins(0, 0, 0, 0); h.setSpacing(4)
        for s, t in B.dashboard_list(self.m):
            active = s == self.s; b = QtWidgets.QPushButton(t); b.setFixedHeight(26); b.setCursor(QtCore.Qt.PointingHandCursor); b.setFont(T.app_font(pt(12), active))
            b.setStyleSheet(f"QPushButton{{color:{T.TEXT if active else T.MUTED};background:{'#1a2230' if active else 'transparent'};border:1px solid {B.palette(self.m, s) if active else T.LINE};border-radius:9px;padding:0 12px;}}QPushButton:hover{{background:#141a24;}}")
            b.clicked.connect(lambda _=False, key=f"{self.m}/{s}": self.navigate.emit(key)); h.addWidget(b)
        h.addStretch(1); return w
    # ---- feedCard
    def _feed_card(self, feed):
        col = {"profit": T.UP, "loss": T.DOWN, "wait": "#ffc25b"}[feed["color"]]; box = Box(T.SURFACE, T.LINE, 14); h = QtWidgets.QHBoxLayout(box); h.setContentsMargins(13, 6, 13, 6)
        dot = lbl("●", 10, col, align=QtCore.Qt.AlignCenter); dot.setFixedWidth(20); h.addWidget(dot); v = QtWidgets.QVBoxLayout(); v.setSpacing(0); v.addWidget(lbl(B.feed_title(self.m, self.s), 13, "#dce2ef", True))
        x = lbl(feed["line"], 12, col, single=False); v.addWidget(x)
        if feed["offhours"]: v.addWidget(lbl(feed["offhours"], 12, "#ffc25b" if feed["offhours_paused"] else T.UP))
        h.addLayout(v, 1); badge = lbl(feed["badge"], 11, col, True, QtCore.Qt.AlignCenter); badge.setFixedSize(52, 22); badge.setStyleSheet(f"color:{col};background:#161a24;border:1px solid #30364a;border-radius:11px;"); h.addWidget(badge); return box
    # ---- StrategyBoardUi
    def _board(self, scopes, insights, animate):
        mem, bid, accent = self.memory, f"{self.m}/{self.s}", B.palette(self.m, self.s); allsc = scopes[0]; blocks = []
        hero = Box(T.SURFACE, T.LINE, 16); h = QtWidgets.QHBoxLayout(hero); h.setContentsMargins(14, 9, 12, 9); left = QtWidgets.QVBoxLayout(); left.setSpacing(2)
        total = Glide(mem, bid + "|total", 24, 14); total.setFixedHeight(34)
        if M.finite(allsc.total): total.show_value(allsc.total, "원", animate=animate)
        else: total.setText("—"); total.set_color(T.MUTED)
        left.addWidget(total); wb = WinBar(72); wb.set(-1.0 if allsc.win != allsc.win else allsc.win); left.addWidget(wb); left.addWidget(lbl(("승률 —" if allsc.win != allsc.win else f"승률 {round(allsc.win)}%") + f" · {allsc.sold}건", 10, T.MUTED))
        h.addLayout(left, 36); hero_max = max(10000.0, abs(allsc.realized) if M.finite(allsc.realized) else 0.0, abs(allsc.unrealized) if M.finite(allsc.unrealized) else 0.0); right = QtWidgets.QVBoxLayout(); right.setSpacing(3)
        right.addWidget(amount_line(mem, "확정", allsc.realized, bid + "|realized", hero_max, animate, 80, 13)); right.addWidget(amount_line(mem, "보유", allsc.unrealized, bid + "|unrealized", hero_max, animate, 80, 13)); h.addLayout(right, 64)
        self.col.addWidget(hero); blocks.append(hero)
        cur = next((sc for sc in scopes if sc.key == self.sel), scopes[0]); detail = self._detail(cur, bid, animate); self.col.addWidget(detail); blocks.append(detail)
        strip = Box("#0b0f15", T.LINE, 15); sh = QtWidgets.QHBoxLayout(strip); sh.setContentsMargins(4, 0, 4, 0); sh.setSpacing(0); strip.setFixedHeight(30)
        for i, (label_, val, page, color) in enumerate((("보유", cur.holding, "positions", T.PROFIT), ("대기", cur.pending, "pending", T.WAIT), ("매수", cur.bought, "executions", accent), ("매도", cur.sold, "executions", "#b096ff"))):
            if i: dv = QtWidgets.QFrame(); dv.setFixedSize(1, 14); dv.setStyleSheet(f"background:{T.LINE};"); sh.addWidget(dv)
            sh.addWidget(self._count_cell(label_, val, page, color, i, bid))
        self.col.addWidget(strip); blocks.append(strip)
        if len(scopes) > 1:
            bar_max = 10000.0
            for sc in scopes:
                for v in (sc.realized, sc.unrealized):
                    if M.finite(v): bar_max = max(bar_max, abs(v))
            row = QtWidgets.QWidget(); rl = QtWidgets.QHBoxLayout(row); rl.setContentsMargins(0, 0, 0, 0); rl.setSpacing(4)
            for sc in scopes: rl.addWidget(self._frame_chip(sc, bar_max, bid, animate), 1)
            self.col.addWidget(row); blocks.append(row)
        if insights: ib = self._insights(insights, animate); self.col.addWidget(ib); blocks.append(ib)
        if animate:
            for i, b in enumerate(blocks): fade_in(b, i)
    def _detail(self, s, bid, animate):
        box = Box(T.SURFACE, T.LINE, 14); l = QtWidgets.QVBoxLayout(box); l.setContentsMargins(12, 6, 12, 6); l.setSpacing(2); top = QtWidgets.QHBoxLayout(); top.addWidget(lbl(f"{s.label} 실현손익 추세", 12, T.MUTED, True), 1)
        if s.win == s.win: top.addWidget(lbl(f"승률 {round(s.win)}%", 11, T.MUTED))
        l.addLayout(top); pills = QtWidgets.QHBoxLayout()
        for name, v in (("확정", s.realized), ("보유", s.unrealized)):
            pw = QtWidgets.QWidget(); ph = QtWidgets.QHBoxLayout(pw); ph.setContentsMargins(0, 0, 0, 0); dotw = QtWidgets.QFrame(); dotw.setFixedSize(8, 8); dotw.setStyleSheet(f"background:{tone_of(v)};border-radius:4px;"); ph.addWidget(dotw); ph.addSpacing(6)
            ph.addWidget(lbl(name, 11, T.MUTED)); ph.addSpacing(6); ph.addWidget(lbl(M.signed_n(v) + "원" if M.finite(v) else "—", 13, tone_of(v, M.finite(v)), True)); ph.addStretch(1); pills.addWidget(pw, 1)
        l.addLayout(pills)
        if len(s.series) >= 2:
            sp = Spark(64); mk = f"{bid}|spark|{s.key}|{len(s.series)}"; fresh = mk not in self.memory; self.memory[mk] = 1; sp.set(s.series, animate and (fresh or True) if False else (animate or fresh)); l.addWidget(sp)
        else: n = lbl("체결이 쌓이면 곡선이 그려집니다", 12, T.MUTED, align=QtCore.Qt.AlignCenter); n.setFixedHeight(34); l.addWidget(n)
        return box
    def _count_cell(self, label_, value, page, color, index, bid):
        cell = QtWidgets.QWidget(); cell.setCursor(QtCore.Qt.PointingHandCursor); h = QtWidgets.QHBoxLayout(cell); h.setContentsMargins(0, 0, 0, 0); h.setSpacing(4); h.addStretch(1); h.addWidget(CountGlyph(index, color)); h.addWidget(lbl(label_, 10, T.MUTED))
        n = Glide(self.memory, f"{bid}|chip|{label_}|{self.sel}", 13, 9); n.show_value(value, "", plain=True, color=T.TEXT, animate=True); n.setFixedWidth(40); h.addWidget(n); h.addStretch(1); cell.setToolTip(f"{label_} {value}건"); cell.mousePressEvent = lambda e, pg=page: self._scroll_to(pg); return cell
    def _frame_chip(self, s, bar_max, bid, animate):
        on = s.key == self.sel; chip = Box("#192636" if on else T.SURFACE, "#70a6ff" if on else T.LINE, 13, True); v = QtWidgets.QVBoxLayout(chip); v.setContentsMargins(6, 9, 6, 10); v.setSpacing(0)
        v.addWidget(lbl(s.label, 12, T.TEXT if on else T.MUTED, True, QtCore.Qt.AlignCenter)); known = M.finite(s.total); amt = AutoLabel(M.signed_n(s.total) + "원" if known else "—", 18, 8, tone_of(s.total, known), True, QtCore.Qt.AlignCenter); amt.setFixedHeight(26); v.addWidget(amt); v.addSpacing(6)
        for letter, val, key in (("확", s.realized, f"{bid}|fr|{s.key}"), ("보", s.unrealized, f"{bid}|fh|{s.key}")):
            w = QtWidgets.QWidget(); r = QtWidgets.QHBoxLayout(w); r.setContentsMargins(0, 0, 0, 0); r.setSpacing(2); k = lbl(letter, 9, T.MUTED, align=QtCore.Qt.AlignCenter); k.setFixedWidth(12); r.addWidget(k)
            bar = DivBar(9); target = bar_scale(val, bar_max) if M.finite(val) else 0.0; last = self.memory.get(key); bar.set(0.0 if last is None else last, target, animate); self.memory[key] = target; r.addWidget(bar, 1); w.setFixedHeight(14); v.addWidget(w); v.addSpacing(3)
        chip.setToolTip(f"{s.label} 누적 {M.signed_n(s.total) + '원' if known else '—'} · 확정 {M.signed_n(s.realized) + '원' if M.finite(s.realized) else '—'} · 보유 {M.signed_n(s.unrealized) + '원' if M.finite(s.unrealized) else '—'}")
        chip.clicked.connect(lambda _=False, key=s.key: self._choose(key)); return chip
    def _choose(self, key):
        if key == self.sel: return
        self.sel = key; self._sig = None; self.entered = True; d = getattr(self, "_last", None)
        if d is not None: self.update_data(d)
    def _insights(self, items, animate):
        box = Box(T.SURFACE, T.LINE, 14); l = QtWidgets.QVBoxLayout(box); l.setContentsMargins(12, 8, 12, 6); l.setSpacing(0); head = QtWidgets.QHBoxLayout(); head.addWidget(lbl("패턴", 13, T.TEXT, True), 1); head.addWidget(lbl(B.AS_OF, 10, T.MUTED)); l.addLayout(head)
        for kind, hd, detail in items:
            rule = QtWidgets.QFrame(); rule.setFixedHeight(1); rule.setStyleSheet(f"background:{T.LINE};"); l.addSpacing(5); l.addWidget(rule); line = QtWidgets.QHBoxLayout(); line.setContentsMargins(0, 6, 0, 6); line.addWidget(InsightGlyph(kind)); line.addSpacing(10)
            t = QtWidgets.QVBoxLayout(); t.setSpacing(0); t.addWidget(lbl(hd, 10, T.MUTED)); dl = AutoLabel(detail, 13, 9, T.TEXT, True); dl.setFixedHeight(20); t.addWidget(dl); line.addLayout(t, 1); l.addLayout(line); box.setToolTip("")
        return box
    # ---- sub-tab renderers (APK parity: only the active tab is rendered)
    def _render_positions(self, st):
        accent = B.palette(self.m, self.s); self.col.addWidget(heading(f"보유 {len(st.positions)}건", accent))
        if st.positions:
            fl = Flow(430)
            fl.set_items([holding_card(p, self.m, self.s, B.trade_pnl(p), B.trade_return_pct(p, B.trade_pnl(p)), accent, True, self.sell_requested.emit, self.policy_requested.emit, lambda p_, m_, s_: self.detail_requested.emit(p_, m_, self.title, "position"), self.expanded, self.live_prices) for p in st.positions])
            self.col.addWidget(fl)
        else: self.col.addWidget(lbl("보유 중인 종목이 없습니다.", 10.5, T.MUTED))
    def _render_pending(self, rec, st):
        self.col.addWidget(heading(f"매수 대기 {len(st.pending)}건", T.WAIT))
        if self.pending_renderer: self.col.addWidget(self.pending_renderer(rec, st))
        elif st.pending:
            gmo = (self.m, self.s) == ("stock", "gmo")
            rows = [(M.name_of(c, self.m), M.frame_badge(c, self.s), M.kst_text(M.row_ts(c)), M.wait_reason(c)) + ((("__btn__", "즉시매수", (lambda _=False, code=str(c.get("code", "")): self.buy_now_requested.emit(code))),) if gmo else ()) for c in st.pending]
            self.col.addWidget(table(["종목", "구분", "시각", "상태 / 사유"] + (["즉시매수"] if gmo else []), rows, on_open=lambda i, pend=st.pending: self.detail_requested.emit(pend[i], self.m, self.title, "pending")))
        else: self.col.addWidget(lbl("대기 중인 주문이 없습니다. (조건이 충족되면 여기에 사유와 함께 표시됩니다)", 10.5, T.MUTED))
    def _render_executions(self, rec, st):
        from . import history_core as H
        from .history_cards import trade_group_card
        from .history_widgets import PagerBar
        if self.executions_renderer:
            self.col.addWidget(heading(f"체결 이력 {len(st.executions)}건", T.MUTED))
            self.col.addWidget(self.executions_renderer(rec, st)); return
        items = [H.HistoryRow(r, self.s, H.time_frame_of(r), H.row_timestamp(r), self.m) for r in st.executions if isinstance(r, dict)]
        groups = H.group_executions(items, items, self.m)
        total = len(groups)
        self.col.addWidget(heading(f"체결 이력 · 포지션별 {total}거래 (원본 체결 {len(st.executions)}건)", T.MUTED))
        if not groups:
            self.col.addWidget(lbl("체결 이력이 없습니다.", 10.5, T.MUTED)); return
        first = H.pager_start(self.exec_offset, total); last = H.pager_end(first, total); self.exec_offset = first
        top_pg = PagerBar(); top_pg.changed.connect(self._set_exec_offset); top_pg.set(self.exec_offset, total); self.col.addWidget(top_pg)
        for g in groups[first:last]:
            self.col.addWidget(trade_group_card(self, g, self.m))
        bot_pg = PagerBar(); bot_pg.changed.connect(self._set_exec_offset); bot_pg.set(self.exec_offset, total); self.col.addWidget(bot_pg)
