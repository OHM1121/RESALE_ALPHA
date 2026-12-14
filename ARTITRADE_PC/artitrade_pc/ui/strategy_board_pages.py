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
def board_data(d):
    """totals / frame stats / trends of one refresh, computed once and shared by the Home, strategy and holdings pages."""
    rec = d.get("records") or {}; snap = d.get("snapshot") or {}; live = snap.get("stock_quote_live_v086") if isinstance(snap.get("stock_quote_live_v086"), dict) else {}
    key = (id(rec), str(live.get("revision", "")), int(time.time() // 5))
    if _cache["key"] != key:
        now = int(time.time() * 1000); _cache["val"] = B.build_all(rec, snap, now); _cache["key"] = key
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
        acts.addWidget(btn("강제매도", lambda: on_sell and on_sell(p, market, strategy)), 1); acts.addWidget(btn("정책이력", lambda: on_policy and on_policy(p, market, strategy)), 1)
        key = B.holding_drawer_key(p, market, strategy); expanded = expanded if expanded is not None else set()
        why = lbl(B.position_buy_reason(p), 12, "#b5cadd", single=False); why.setVisible(key in expanded); why.setContentsMargins(0, 6, 0, 0)
        rb = btn("매수 근거 ▴" if key in expanded else "매수 근거 ▾", lambda: None)
        def toggle(_=False, rb=rb, why=why, key=key):
            show = key not in expanded; expanded.add(key) if show else expanded.discard(key); why.setVisible(show); rb.setText("매수 근거 ▴" if show else "매수 근거 ▾")
        rb.clicked.connect(toggle); acts.addWidget(rb, 1); body.addLayout(acts); body.addWidget(why)
    if on_detail: tile.setToolTip("더블클릭: 거래 상세 · 사유"); tile.mouseDoubleClickEvent = lambda e: on_detail(p, market, strategy)
    return tile

# ------------------------------------------------------------------ strategy board page
class StrategyBoardPage(Page):
    sell_requested = QtCore.Signal(object, str, str); buy_now_requested = QtCore.Signal(str); detail_requested = QtCore.Signal(object, str, str, str); policy_requested = QtCore.Signal(object, str, str); navigate = QtCore.Signal(str)
    def __init__(self, market, strategy, title):
        super().__init__(); self.m, self.s, self.title = market, strategy, title; self.memory = {}; self.sel = "all"; self._sig = None; self.expanded = set(); self.live_prices = []; self.entered = False
        self.pending_renderer = None; self.executions_renderer = None; self.sections = {}; self._pending_scroll = None
    def showEvent(self, e): super().showEvent(e); self.entered = False; self._sig = None; self.memory.pop("entered", None)
    def set_selected(self, key): self.sel = key; self._sig = None
    def _scroll_to(self, name):
        w = self.sections.get(name)
        if w is not None: self.ensureWidgetVisible(w, 0, 20)
    def update_data(self, d):
        rec = d.get("records") or {}; snap = d.get("snapshot") or {}; totals, frames, trends = board_data(d); st = totals[(self.m, self.s)]; pause = B.pause_state(); collapsed = collapsed_groups()
        scopes = B.build_scopes(self.m, self.s, st, frames, trends, pause)
        if self.sel not in [sc.key for sc in scopes]: self.sel = "all"
        feed = B.feed_info(snap, self.m); trades = A.trades(st.executions); insights = B.insights_of(self.m, self.s, trades)
        sig = (ledger_block_reason(), self.sel, tuple((sc.key, sc.total, sc.realized, sc.unrealized, sc.win, sc.holding, sc.pending, sc.bought, sc.sold, len(sc.series)) for sc in scopes), tuple(insights), feed["line"], feed["badge"],
               len(st.positions), len(st.pending), len(st.executions), tuple(round(B.trade_pnl(p), 2) if M.finite(B.trade_pnl(p)) else 0 for p in st.positions), tuple(sorted(self.expanded)), B.cw_error_note(rec, self.m, self.s), B.gmo_status(rec, st, self.m, self.s))
        if sig == self._sig: return
        self._sig = sig; animate = not self.entered; self.entered = True; clear_layout(self.col); self.live_prices = []; self.sections = {}
        if ledger_block_reason(): self.col.addWidget(blocked_widget()); self.col.addStretch(1); return
        self.col.addWidget(self._tabs()); note = B.cw_error_note(rec, self.m, self.s)
        if note: self.col.addWidget(lbl(note, 11, T.LOSS, single=False))
        g = B.gmo_status(rec, st, self.m, self.s)
        if g: self.col.addWidget(lbl(g[0], 11, "#ff7785" if g[1] else T.MUTED))
        self.col.addWidget(lbl(B.strategy_name(self.m, self.s), 20, T.TEXT, True)); self.col.addWidget(self._feed_card(feed)); self._board(scopes, insights, animate)
        self._lists(rec, st, d)
        self.col.addStretch(1)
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
        chip.clicked.connect(lambda key=s.key: self._choose(key)); return chip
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
    # ---- the lists below the board (positions / pending / executions pages of the phone)
    def _lists(self, rec, st, d):
        self._last = d; accent = B.palette(self.m, self.s); w = heading(f"보유 {len(st.positions)}건", accent); self.col.addWidget(w); self.sections["positions"] = w; fl = Flow(430)
        fl.set_items([holding_card(p, self.m, self.s, B.trade_pnl(p), B.trade_return_pct(p, B.trade_pnl(p)), accent, True, self.sell_requested.emit, self.policy_requested.emit, lambda p_, m_, s_: self.detail_requested.emit(p_, m_, self.title, "position"), self.expanded, self.live_prices) for p in st.positions]); self.col.addWidget(fl)
        if not st.positions: self.col.addWidget(lbl("보유 중인 종목이 없습니다.", 10.5, T.MUTED))
        w = heading(f"매수 대기 {len(st.pending)}건", T.WAIT); self.col.addWidget(w); self.sections["pending"] = w
        if self.pending_renderer: self.col.addWidget(self.pending_renderer(rec, st))
        elif st.pending:
            gmo = (self.m, self.s) == ("stock", "gmo")
            rows = [(M.name_of(c, self.m), M.frame_badge(c, self.s), M.kst_text(M.row_ts(c)), M.wait_reason(c)) + ((("__btn__", "즉시매수", (lambda _=False, code=str(c.get("code", "")): self.buy_now_requested.emit(code))),) if gmo else ()) for c in st.pending]
            self.col.addWidget(table(["종목", "구분", "시각", "상태 / 사유"] + (["즉시매수"] if gmo else []), rows, on_open=lambda i, pend=st.pending: self.detail_requested.emit(pend[i], self.m, self.title, "pending")))
        else: self.col.addWidget(lbl("대기 중인 주문이 없습니다. " + ("(조건이 충족되면 여기에 사유와 함께 표시됩니다)"), 10.5, T.MUTED))
        w = heading(f"체결 이력 {len(st.executions)}건", T.MUTED); self.col.addWidget(w); self.sections["executions"] = w
        if self.executions_renderer: self.col.addWidget(self.executions_renderer(rec, st))
        else:
            ex = sorted(st.executions, key=M.row_ts, reverse=True)[:300]
            rows = [(M.kst_text(M.row_ts(r)), M.name_of(r, self.m), (M.trade_side(r), T.PROFIT if M.trade_side(r) == "매수" else T.LOSS if M.trade_side(r) == "매도" else None), M.price(M.num(r, "price", "fill_price", "avg_price")), (M.signed_won(M.exec_profit(r)) if M.finite(M.exec_profit(r)) else "—", T.tone(M.exec_profit(r), M.finite(M.exec_profit(r))) if hasattr(T, "tone") else None)) for r in ex]
            self.col.addWidget(table(["시각", "종목", "구분", "체결가", "손익"], rows, ["l", "l", "l", "r", "r"], on_open=lambda i, exs=ex: self.detail_requested.emit(exs[i], self.m, self.title, "execution"))) if rows else self.col.addWidget(lbl("체결 이력이 없습니다.", 10.5, T.MUTED))

# ------------------------------------------------------------------ shared bits of the home and holdings pages
def _tint_box(color, fill_alpha, border_alpha, radius):
    """PremiumUi.rounded(color-with-alpha fill, color-with-alpha border): the tinted pill of the phone."""
    return Box(mcolor(color, fill_alpha), mcolor(color, border_alpha), radius)

def _pill(label_text, v, key, memory, animate=True):
    """IntegratedBoardUi.pill: label + gliding amount in won, tinted by the sign (fill 0x1C, border 0x4D, radius 15). The label keeps its own width (never wraps)."""
    known = M.finite(v); col = tone_of(v, known); box = _tint_box(col, 0x1C, 0x4D, 15); box.setFixedHeight(30); h = QtWidgets.QHBoxLayout(box); h.setContentsMargins(9, 0, 9, 0); h.setSpacing(6)
    k = lbl(label_text, 12, T.MUTED); h.addWidget(k); amt = Glide(memory, key, 13, 9, True, QtCore.Qt.AlignRight)
    if known: amt.show_value(v, "원", animate=animate)
    else: amt.setText("—"); amt.set_color(T.MUTED)
    h.addWidget(amt, 1); return box

def _rise(widget, state):
    """IntegratedBoardUi.rise: entrance once per visit (fade + short lift on the soft curve, 460 ms, 50 ms stagger); the counter orders the blocks of the page."""
    index = state["i"]; state["i"] += 1
    if state["entrance"]: fade_in(widget, index)

def _fold_toggle(page, keys):
    def go(*_):
        folded = keys[0] in collapsed_groups(); set_collapsed(keys, not folded); page._sig = None
        if getattr(page, "_last", None) is not None: page.update_data(page._last)
    return go

# ------------------------------------------------------------------ home (IntegratedBoardUi + renderIntegratedHome)
GROUP_DEFS = (("stock", "주식", "#70a6ff"), ("coin", "코인 · 업비트", "#4adea0"))
WIN_BAR_PX = 64

class HomeBoardPage(Page):
    """The integrated dashboard: hero (total, 확정 / 보유 / 금고 pills), the all-strategy realized-result trend directly under it, then the strategies in two groups (stock / coin on
    Upbit), each foldable. A folded group still shows its summed 확정 / 보유 bars. A strategy with nothing to show is a single line (거래 없음). Click -> that strategy's board."""
    open_strategy = QtCore.Signal(str, str)
    def __init__(self):
        super().__init__(); self.memory = {}; self._sig = None; self.entered = False; self._last = None; self.col.setSpacing(4)
    def showEvent(self, e): super().showEvent(e); self.entered = False; self._sig = None; self.memory.pop("entered", None)
    # -- model ------------------------------------------------------------------
    @staticmethod
    def build_model(rec, totals, trends):
        """renderIntegratedHome's arithmetic: sums over dashboardList only, an unknown figure makes the hero unknown (never a partial sum), 스와핑's 금고 leaves its 확정."""
        vault = M.swap_vault(rec); realized = unreal = 0.0; kr = ku = n = 0; any_err = False; groups = []
        for m, title, accent in GROUP_DEFS:
            tiles = []
            for s, t in B.dashboard_list(m):
                v = totals[(m, s)]; n += 1; any_err = any_err or bool(v.source_error)
                if M.finite(v.realized): realized += v.realized; kr += 1
                if M.finite(v.unrealized): unreal += v.unrealized; ku += 1
                tile = {"market": m, "strategy": s, "title": t, "total": v.total, "realized": v.realized, "unrealized": v.unrealized, "win": v.win, "closed": v.flow_sold, "held": len(v.positions), "error": bool(v.source_error), "vault": float("nan")}
                if m == "coin" and s == "swap" and M.finite(vault):
                    tile["vault"] = vault
                    if M.finite(tile["realized"]): tile["realized"] -= vault
                tiles.append(tile)
            groups.append({"title": title, "accent": accent, "tiles": tiles})
        complete = kr == n and ku == n
        return {"vault": vault, "total": realized + unreal, "realized": ((realized - vault) if M.finite(vault) else realized) if kr > 0 else float("nan"), "unrealized": unreal if ku > 0 else float("nan"),
                "complete": complete, "incomplete_text": "원장 조회 오류" if any_err else "원장 확인 중", "groups": groups, "trend": trends.get("integrated/all")}
    # -- screen ------------------------------------------------------------------
    def update_data(self, d):
        self._last = d; rec = d.get("records") or {}; totals, frames, trends = board_data(d); model = self.build_model(rec, totals, trends); fold = collapsed_groups()
        sig = (ledger_block_reason(), model["total"], model["realized"], model["unrealized"], model["vault"], model["complete"], model["incomplete_text"], len(model["trend"].values) if model["trend"] else -1,
               tuple(sorted(k for k in fold if k.startswith("home/"))), tuple((g["title"], tuple((t["strategy"], t["total"], t["realized"], t["unrealized"], t["win"], t["closed"], t["held"], t["error"]) for t in g["tiles"])) for g in model["groups"]))
        if sig == self._sig: return
        self._sig = sig; mem = self.memory; entrance = "entered" not in mem; mem["entered"] = 1; state = {"i": 0, "entrance": entrance}; clear_layout(self.col)
        if ledger_block_reason(): self.col.addWidget(blocked_widget()); self.col.addStretch(1); return
        self._hero(model, state); self._trend(model, state)
        for g in model["groups"]: self._group(g, state, g["title"] in {k[5:] for k in fold if k.startswith("home/")})
        self.col.addStretch(1)
    def _hero(self, m, state):
        box = Box(T.SURFACE, T.LINE, 16); v = QtWidgets.QVBoxLayout(box); v.setContentsMargins(16, 12, 16, 12); v.setSpacing(6)
        value = Glide(self.memory, "hero|total", 32, 18); value.setFixedHeight(42)
        if m["complete"]: value.show_value(m["total"], "원")
        else: value.setText(m["incomplete_text"]); value.set_color(tone_of(m["total"], False))
        v.addWidget(value); row = QtWidgets.QHBoxLayout(); row.setSpacing(8); row.addWidget(_pill("확정", m["realized"], "hero|realized", self.memory), 1); row.addWidget(_pill("보유", m["unrealized"], "hero|unrealized", self.memory), 1)
        if M.finite(m["vault"]): row.addWidget(_pill("금고", m["vault"], "hero|vault", self.memory), 1)          # 1.7.4: 확정 / 보유 / 금고 - the money set aside leaves 확정 and lives in 금고
        v.addLayout(row); self.col.addSpacing(6); self.col.addWidget(box); _rise(box, state)
    def _trend(self, m, state):
        card = Box(T.SURFACE, T.LINE, 13); l = QtWidgets.QVBoxLayout(card); l.setContentsMargins(6, 6, 6, 4); chart = PnlTrendChart(92); chart.set_series(m["trend"], "전 전략 실현손익 추세 · 주식 + 코인 합산"); l.addWidget(chart)
        self.col.addWidget(card); self.col.addSpacing(2); _rise(card, state)
    def _group(self, g, state, folded):
        tiles = g["tiles"]; vals = [t["total"] for t in tiles if M.finite(t["total"])]; head = QtWidgets.QWidget(); h = QtWidgets.QHBoxLayout(head); h.setContentsMargins(4, 10, 4, 5); h.setSpacing(8)
        bar = QtWidgets.QFrame(); bar.setFixedSize(4, 18); bar.setStyleSheet(f"background:{g['accent']};border-radius:2px;"); h.addWidget(bar); h.addWidget(lbl(g["title"], 15, T.TEXT, True), 1)
        total = Glide(self.memory, "group|" + g["title"], 15, 11, True, QtCore.Qt.AlignRight); total.setFixedHeight(22)
        if vals: total.show_value(sum(vals), "원")
        else: total.setText("—"); total.set_color(T.MUTED)
        h.addWidget(total); pill = FoldPill(folded, g["accent"]); pill.setToolTip(g["title"] + (" 펼치기" if folded else " 접기")); pill.clicked.connect(_fold_toggle(self, ["home/" + g["title"]])); h.addWidget(pill)
        self.col.addWidget(head); _rise(head, state); rule = QtWidgets.QFrame(); rule.setFixedHeight(1); rule.setStyleSheet(f"background:{T.LINE};"); self.col.addWidget(rule); self.col.addSpacing(2)
        group_max = 10000.0
        for t in tiles:
            for k in ("realized", "unrealized"):
                if M.finite(t[k]): group_max = max(group_max, abs(t[k]))
        if folded:                                                                              # 1.4.2: a folded group still shows its 확정 / 보유 bars
            sr = [t["realized"] for t in tiles if M.finite(t["realized"])]; su = [t["unrealized"] for t in tiles if M.finite(t["unrealized"])]
            fold_max = max(10000.0, abs(sum(sr)), abs(sum(su))); box = Box(T.SURFACE, T.LINE, 14); l = QtWidgets.QVBoxLayout(box); l.setContentsMargins(12, 7, 12, 7); l.setSpacing(2)
            l.addWidget(amount_line(self.memory, "확정", sum(sr) if sr else float("nan"), "frbar|" + g["title"], fold_max, True, 100)); l.addWidget(amount_line(self.memory, "보유", sum(su) if su else float("nan"), "fhbar|" + g["title"], fold_max, True, 100))
            self.col.addWidget(box); _rise(box, state); return
        for t in tiles: row = self._row(t, g["accent"], group_max); self.col.addWidget(row); _rise(row, state)
    def _row(self, t, accent, group_max):
        """strategyRow: one compact row per strategy; an idle strategy is a single line."""
        known = M.finite(t["total"]); idle = not t["error"] and t["closed"] == 0 and t["held"] == 0 and (not known or abs(t["total"]) < 0.5)
        box = Box(T.SURFACE, T.LINE, 14, True); box.clicked.connect(lambda m=t["market"], s=t["strategy"]: self.open_strategy.emit(m, s)); l = QtWidgets.QVBoxLayout(box); l.setContentsMargins(12, 6 if idle else 8, 12, 6 if idle else 8); l.setSpacing(0)
        if idle:
            one = QtWidgets.QHBoxLayout(); n = lbl(t["title"], 13, T.TEXT, True); n.setFixedHeight(20); one.addWidget(n, 1); q = lbl("거래 없음", 11, T.MUTED); q.setFixedHeight(20); one.addWidget(q); l.addLayout(one); return box
        line = QtWidgets.QHBoxLayout(); line.setSpacing(0); left = QtWidgets.QVBoxLayout(); left.setSpacing(0); nl = QtWidgets.QHBoxLayout(); nl.setSpacing(5); name = lbl(t["title"], 13, T.TEXT, True); name.setFixedHeight(18); nl.addWidget(name)
        if t["held"] > 0:
            badge = lbl(str(t["held"]), 10, "#080c12", True, QtCore.Qt.AlignCenter); badge.setFixedSize(16, 16); badge.setStyleSheet(f"color:#080c12;background:{accent};border-radius:8px;"); badge.setToolTip(f"보유 {t['held']}건"); nl.addWidget(badge)
        nl.addStretch(1); left.addLayout(nl); wb = WinBar(WIN_BAR_PX); wb.set(-1.0 if t["win"] != t["win"] else t["win"]); wbw = QtWidgets.QHBoxLayout(); wbw.setContentsMargins(0, 3, 8, 3); wbw.addWidget(wb); wbw.addStretch(1); left.addLayout(wbw)
        win_text = "조회 오류" if t["error"] else ("승률 —" if t["win"] != t["win"] else f"승률 {round(t['win'])}%") + f" · {t['closed']}건"
        sub = lbl(win_text, 10, T.LOSS if t["error"] else T.MUTED); sub.setFixedHeight(14); left.addWidget(sub); line.addLayout(left, 31)
        right = QtWidgets.QVBoxLayout(); right.setSpacing(2); key = f"{t['market']}|{t['strategy']}"
        right.addWidget(amount_line(self.memory, "확정", t["realized"], "rbar|" + key, group_max, True)); right.addWidget(amount_line(self.memory, "보유", t["unrealized"], "hbar|" + key, group_max, True))
        if M.finite(t["vault"]): right.addWidget(amount_line(self.memory, "금고", t["vault"], "vbar|" + key, group_max, True))     # 1.7.4: the 스와핑 tile carries its 금고 line
        line.addLayout(right, 69); l.addLayout(line); return box

# ------------------------------------------------------------------ holdings (renderIntegratedPositions + HoldingsOverviewUi)
class HoldingsOverview(Box):
    """HoldingsOverviewUi: donut of the holdings per strategy (the sweep grows once per visit, the centre number is the count) next to the summed holding result with three counters."""
    def __init__(self, slices, total, total_sum, sum_known, profit_n, loss_n, unknown_n, memory):
        super().__init__(T.SURFACE, T.LINE, 16); h = QtWidgets.QHBoxLayout(self); h.setContentsMargins(14, 12, 14, 12); h.setSpacing(14); first = "holdings|donut" not in memory; memory["holdings|donut"] = 1
        self.donut = Donut([(n, c, k) for n, c, k in slices], size=92); self.donut.set(self.donut.slices, animate=first); h.addWidget(self.donut); right = QtWidgets.QVBoxLayout(); right.setSpacing(8)
        value = Glide(memory, "holdings|sum", 26, 16); value.setFixedHeight(34)
        if sum_known: value.show_value(total_sum, "원")
        else: value.setText("—"); value.set_color(T.MUTED)
        right.addWidget(value); counters = QtWidgets.QHBoxLayout(); counters.setSpacing(6)
        for n, col in ((profit_n, T.PROFIT), (loss_n, T.LOSS), (unknown_n, "#788496")): counters.addWidget(self._counter(n, col), 1)
        right.addLayout(counters); h.addLayout(right, 1); self.first = first
    @staticmethod
    def _counter(n, color):
        box = _tint_box(color, 0x1C, 0x4D, 14); box.setFixedHeight(28); l = QtWidgets.QHBoxLayout(box); l.setContentsMargins(0, 0, 0, 0); l.setSpacing(7); l.addStretch(1)
        dot = QtWidgets.QFrame(); dot.setFixedSize(8, 8); dot.setStyleSheet(f"background:{color};border-radius:4px;"); l.addWidget(dot); l.addWidget(lbl(str(n), 14, T.TEXT, True)); l.addStretch(1); return box

class HoldingsBoardPage(Page):
    """통합 보유종목: heading with the count, overview (donut + summed result + counters), then one foldable section per strategy with its holding cards."""
    sell_requested = QtCore.Signal(object, str, str); detail_requested = QtCore.Signal(object, str, str, str); policy_requested = QtCore.Signal(object, str, str); buy_now_requested = QtCore.Signal(str)
    def __init__(self):
        super().__init__(); self.memory = {}; self._sig = None; self._last = None; self.live_prices = []; self.expanded = set()
    def showEvent(self, e): super().showEvent(e); self._sig = None; self.memory.clear()                         # holdingsBoardMemory.clear() on every visit
    @staticmethod
    def build_model(rec, snap, totals):
        held = B.integrated_holdings(rec, snap, totals); items = []; short_held = 0
        for h in held:
            pnl = B.trade_pnl(h.row); rate = B.trade_return_pct(h.row, pnl); short = B.is_short(h.strategy); short_held += short; items.append((h, pnl, rate, short))
        prof = loss = unk = known = 0; total = 0.0
        for h, pnl, rate, short in items:
            if short: continue                                                              # 1.3.2: shown, never summed or counted
            if not M.finite(pnl): unk += 1; continue
            known += 1; total += pnl; prof += pnl > 0; loss += pnl < 0
        groups = {}
        for m in ("stock", "coin"):
            for s, _ in B.strategy_list_held(rec, m, snap): groups[(m, s)] = []
        for i, it in enumerate(items): groups.get((it[0].market, it[0].strategy), []).append(i)
        subtotal, max_sub = {}, 1.0
        for key, idx in groups.items():
            vals = [items[i][1] for i in idx if M.finite(items[i][1])]
            if vals: subtotal[key] = sum(vals); max_sub = max(max_sub, abs(subtotal[key]))
        slices = [(B.scope_title(rec, m, s, snap), B.palette(m, s), len(idx)) for (m, s), idx in groups.items() if idx and not B.is_short(s)]
        return {"items": items, "short_held": short_held, "count": len(items), "profit": prof, "loss": loss, "unknown": unk, "sum": total, "sum_known": known > 0, "groups": groups, "subtotal": subtotal, "max_sub": max_sub, "slices": slices}
    def update_data(self, d):
        self._last = d; rec = d.get("records") or {}; snap = d.get("snapshot") or {}; totals, frames, trends = board_data(d); m = self.build_model(rec, snap, totals); fold = collapsed_groups()
        sig = (ledger_block_reason(), m["count"], m["short_held"], m["profit"], m["loss"], m["unknown"], round(m["sum"], 2), tuple(sorted(k for k in fold if k.startswith("pos/"))),
               tuple((k[0] + "/" + k[1], tuple((round(m["items"][i][1], 2) if M.finite(m["items"][i][1]) else 0.0) for i in idx)) for k, idx in m["groups"].items()))
        if sig == self._sig: return
        self._sig = sig; clear_layout(self.col); self.live_prices = []
        if ledger_block_reason(): self.col.addWidget(blocked_widget()); self.col.addStretch(1); return
        self.col.addWidget(lbl(f"통합 보유종목 · {m['count'] - m['short_held']}건" + (f" (숏 {m['short_held']}건 합계 제외)" if m["short_held"] > 0 else ""), 19, T.TEXT, True))
        if not m["items"]: self.col.addWidget(lbl("주식·코인 전략에서 확인된 보유종목 없음", 13, T.MUTED)); self.col.addStretch(1); return
        ov = HoldingsOverview(m["slices"], m["count"] - m["short_held"], m["sum"], m["sum_known"], m["profit"], m["loss"], m["unknown"], self.memory); self.col.addWidget(ov)
        if ov.first: fade_in(ov, 0)
        for (mk, s), idx in m["groups"].items():
            if not idx: continue
            accent = B.palette(mk, s); key = f"{mk}/{s}"; fold_key = "pos/" + key; folded = fold_key in fold; sub = m["subtotal"].get((mk, s)); short = B.is_short(s); toggle = _fold_toggle(self, [fold_key])
            fill, border = fold_container_colors(folded, accent); header = Box(fill, border, 13, True); header.clicked.connect(toggle); h = QtWidgets.QHBoxLayout(header); h.setContentsMargins(10, 6, 10, 6); h.setSpacing(8)
            dot = QtWidgets.QFrame(); dot.setFixedSize(11, 11); dot.setStyleSheet(f"background:{accent};border-radius:5px;"); h.addWidget(dot); title = B.scope_title(rec, mk, s, snap); h.addWidget(lbl(f"{title} · {len(idx)}종목", 15, T.TEXT, True), 1)
            sc = QtWidgets.QVBoxLayout(); sc.setSpacing(0); k = lbl("보유 손익 (합계 제외)" if short else "보유 손익 합계", 10, T.MUTED, align=QtCore.Qt.AlignRight); sc.addWidget(k)
            sv = lbl(M.signed_won(sub) if sub is not None else "—", 15, tone_of(sub, sub is not None) if sub is not None else T.MUTED, True, QtCore.Qt.AlignRight); sc.addWidget(sv); h.addLayout(sc)
            pill = FoldPill(folded, accent); pill.clicked.connect(toggle); h.addWidget(pill); header.setToolTip(f"{title} {len(idx)}종목 · {'접힘' if folded else '펼침'} · 클릭하면 {'펼치기' if folded else '접기'}")
            self.col.addSpacing(4); self.col.addWidget(header); bar = SignedAmountBar(); bar.set(sub if sub is not None else float("nan"), m["max_sub"]); bw = QtWidgets.QWidget(); bl = QtWidgets.QVBoxLayout(bw); bl.setContentsMargins(6, 5, 6, 6); bl.addWidget(bar); self.col.addWidget(bw)
            if folded: continue
            fl = Flow(430); cards = []
            for i in idx:
                hld, pnl, rate, _ = m["items"][i]
                cards.append(holding_card(hld.row, hld.market, hld.strategy, pnl, rate, accent, False, self.sell_requested.emit, self.policy_requested.emit, lambda p_, m_, s_, t=title: self.detail_requested.emit(p_, m_, t, "position"), self.expanded, self.live_prices))
            fl.set_items(cards); self.col.addWidget(fl)
        self.col.addStretch(1)

