"""Cards of the history lists: trade group card (one card per trade with its buys and sells), evidence strip of one fill, flat pending card, extra block under a holding."""
import time
from PySide6 import QtCore, QtGui, QtWidgets
from .. import model as M
from .. import news_view as NV
from . import theme as T, history_core as H
from .widgets import label, card
from .history_widgets import (MetricTile, TradeCycleView, TradeGeometryView, SymbolLabel, chip, css, qcol, UP, DOWN, TONE, BUY_BG, BUY_FG, SELL_BG, SELL_FG)

PALETTE = {"stock/news": (245, 195, 108), "stock/at": (112, 166, 255), "stock/ma": (176, 150, 255), "stock/close": (255, 170, 110), "stock/gmo": (96, 214, 226), "stock/trend": (240, 128, 196), "coin/general": (74, 222, 160),
           "coin/unified": (46, 230, 200), "coin/swap": (98, 190, 255), "coin/panic": (255, 196, 92), "coin/ma": (226, 206, 84), "coin/trend": (255, 132, 120)}
def accent_of(market, strategy): return QtGui.QColor(*PALETTE.get(f"{market}/{strategy}", (160, 172, 190)))
def small_button(text, slot, pt=9.5):
    b = QtWidgets.QPushButton(text); b.setFont(T.app_font(pt)); b.setStyleSheet(f"QPushButton{{background:{T.SURFACE_HIGH};border:1px solid {T.LINE};border-radius:8px;padding:5px 12px;}}QPushButton:hover{{background:#1c222c;}}QPushButton:disabled{{color:#5a6475;}}"); b.clicked.connect(lambda _=False: slot()); return b
def stat_block(key, value, color=T.TEXT, stretch=1):
    box = QtWidgets.QWidget(); lay = QtWidgets.QVBoxLayout(box); lay.setContentsMargins(0, 0, 4, 0); lay.setSpacing(0); lay.addWidget(label(key, 8.5, muted=True)); v = label(value, 11, color=color, bold=True); v.setTextInteractionFlags(QtCore.Qt.TextSelectableByMouse); lay.addWidget(v); return box

class EvidenceStrip(QtWidgets.QWidget):
    """renderExecutionEvidenceStrip: horizontally scrollable cells + the full reason text below."""
    def __init__(self, item, evidence, loading, market):
        super().__init__(); lay = QtWidgets.QVBoxLayout(self); lay.setContentsMargins(0, 2, 0, 2); lay.setSpacing(3); cells, lines = H.evidence_cells(item, evidence, loading, market)
        scroll = QtWidgets.QScrollArea(); scroll.setFrameShape(QtWidgets.QFrame.NoFrame); scroll.setWidgetResizable(True); scroll.setFixedHeight(68); scroll.setVerticalScrollBarPolicy(QtCore.Qt.ScrollBarAlwaysOff); inner = QtWidgets.QWidget(); row = QtWidgets.QHBoxLayout(inner); row.setContentsMargins(0, 2, 0, 2); row.setSpacing(5)
        for title, value, width in cells:
            f = QtWidgets.QFrame(); f.setFixedWidth(int(width * 1.1)); f.setStyleSheet(f"QFrame{{background:{T.SURFACE_HIGH};border:1px solid {T.LINE};border-radius:6px;}}"); fl = QtWidgets.QVBoxLayout(f); fl.setContentsMargins(8, 3, 6, 3); fl.setSpacing(0)
            fl.addWidget(label(title, 8.5, muted=True)); v = label(value, 9, color=T.TEXT); v.setToolTip(value); v.setTextInteractionFlags(QtCore.Qt.TextSelectableByMouse); fl.addWidget(v); row.addWidget(f)
        row.addStretch(1); scroll.setWidget(inner); lay.addWidget(scroll)
        for t in lines: l = label(t, 9.5, color="#b5cadd"); l.setWordWrap(True); l.setTextInteractionFlags(QtCore.Qt.TextSelectableByMouse); lay.addWidget(l)

def _tag_pill(text, bg="#142033", fg="#8fb8ff", bd="#263c5e"):
    w = label(text, 8.8, color=fg, bold=True)
    w.setStyleSheet(f"color:{fg};background:{bg};border:1px solid {bd};border-radius:8px;padding:2px 8px;")
    return w

def trade_group_card(page, g, market):
    """buildTradeGroupCard: chip (보유 중 / 일부 청산 / 청산), clean symbol, strategy badge, result pill, buy -> sell cycle, quantity / amount / realized, entry R:R, expandable fills."""
    s = H.summarize_group(g, int(time.time() * 1000)); lead = s["lead"]; tone = TONE[s["tone"]]; accent = accent_of(market, lead.source)
    f = QtWidgets.QFrame(); f.setObjectName("card"); outer = QtWidgets.QHBoxLayout(f); outer.setContentsMargins(7, 9, 0, 9); outer.setSpacing(0)
    stripe = QtWidgets.QFrame(); stripe.setFixedWidth(4); stripe.setStyleSheet(f"background:{css(accent)};border-radius:2px;"); outer.addWidget(stripe)
    body = QtWidgets.QVBoxLayout(); body.setContentsMargins(10, 0, 10, 0); body.setSpacing(4); outer.addLayout(body, 1)
    top = QtWidgets.QHBoxLayout(); top.setSpacing(6); chip_text = "보유 중" if s["state"] == 0 else "일부 청산" if s["state"] == 1 else "청산"
    top.addWidget(chip(chip_text, QtGui.QColor(tone.red(), tone.green(), tone.blue(), 40), tone, 10, 78))
    sym = SymbolLabel(H.name_of(lead.row, market), lead.row, market, 11.5); top.addWidget(sym)
    btc = str((lead.row or {}).get("btc_follow") or "").strip()
    strat_txt = btc if btc else H.strategy_tag(lead.source, lead.frame)
    if H.is_trend_row(lead.row): strat_txt += " · 트렌드"
    top.addWidget(_tag_pill(strat_txt)); top.addStretch(1)
    pill_text = "진행" if s["state"] == 0 else H.signed_pct(s["rate"]) if M.finite(s["rate"]) else "—"; pill = label(pill_text, 11.5, color=css(tone), bold=True, align=QtCore.Qt.AlignCenter)
    pill.setStyleSheet(f"color:{css(tone)};background:{css(tone, 34)};border:1px solid {css(tone, 90)};border-radius:11px;padding:3px 12px;"); top.addWidget(pill); body.addLayout(top)
    cycle = TradeCycleView(); cycle.set("기록 없음" if not s["buys"] else H.short_kst(s["buy_at"]), M.price_of(lead.row, s["avg_buy"]) if M.finite(s["avg_buy"]) and s["avg_buy"] > 0 else "—",
                                     "" if not s["sells"] else H.short_kst(s["last_sell"]), M.price_of(lead.row, s["avg_sell"]) if M.finite(s["avg_sell"]) else "—", s["duration"], s["buy_at"], s["sell_ats"], s["state"], s["rate"]); body.addWidget(cycle)
    row1 = QtWidgets.QHBoxLayout(); known = s["buy_known"] or s["sell_known"]
    row1.addWidget(stat_block("수량", H.number(s["shown_qty"]) if known else "—"), 8); row1.addWidget(stat_block("매수금액", M.won(s["buy_amount"]) if s["buy_known"] and s["amount_known"] and s["buy_amount"] > 0 else "—"), 10)
    row1.addWidget(stat_block("실현손익", "—" if s["state"] == 0 or not s["pnl_known"] else M.signed_won(s["pnl"]), css(tone)), 13); body.addLayout(row1)
    rr_value, rr_levels, poor = H.rr_texts(s["entry_rr"]); row2 = QtWidgets.QHBoxLayout(); row2.addWidget(stat_block("매수시 손익비", rr_value, "#ffaebc" if poor else (T.MUTED if rr_value == "기록 없음" else T.TEXT)), 10); row2.addWidget(stat_block("1차 익절 / 손절", rr_levels), 13); body.addLayout(row2)
    open_ = g.key in page.expanded_groups
    toggle = small_button((f"세부 분할체결 {len(g.rows)}건 접기  ▴" if open_ else f"세부 분할체결 {len(g.rows)}건 보기  ▾"), lambda _=False: page.toggle_group(g.key)); body.addWidget(toggle)
    if open_:
        for fill in g.rows: body.addWidget(fill_line(page, fill, market))
    f.setAccessibleName(H.name_of(lead.row, market) + " · " + chip_text + (" · 실현손익 " + M.signed_won(s["pnl"]) if s["pnl_known"] else "")); return f

def fill_line(page, fill, market):
    """addTradeFillLine: tag, 'MM.dd HH:mm · price × qty · result', and the explicit evidence detail toggle."""
    box = QtWidgets.QWidget(); lay = QtWidgets.QVBoxLayout(box); lay.setContentsMargins(0, 4, 0, 0); lay.setSpacing(2); sell = H.trade_side_of(fill.row) == "매도"; row = QtWidgets.QHBoxLayout()
    row.addWidget(chip("매도" if sell else "매수", SELL_BG if sell else BUY_BG, SELL_FG if sell else BUY_FG, 9.5, 50)); q, pr, pp = H.fill_qty(fill.row), H.fill_price(fill.row), H.trade_pnl(fill.row, "executions")
    text = H.short_kst(fill.at) + "  ·  " + (M.price_of(fill.row, pr) if M.finite(pr) and pr > 0 else "가격 미기록") + " × " + (H.number(q) if M.finite(q) else "—") + ("  ·  " + M.signed_won(pp) if sell and M.finite(pp) else "")
    info = label(text, 9.5, color="#cddbec"); info.setTextInteractionFlags(QtCore.Qt.TextSelectableByMouse); row.addWidget(info, 1); lay.addLayout(row)
    key = H.trade_evidence_key(fill, market); opened = key in page.expanded_evidence
    lay.addWidget(small_button("상세 접기  ▴" if opened else "체결 상세  ▾", lambda _=False: page.toggle_evidence(fill), 9))
    if opened:
        lay.addWidget(small_button("열어둔 거래의 근거 다시 조회", lambda _=False: page.refresh_evidence(fill), 9)); lay.addWidget(EvidenceStrip(fill, page.store.get(fill, market), page.store.loading(fill, market), market))
    return box

def pending_card(page, item, market, buy_now_signal):
    """Sleek visual buy-wait card: accent stripe, clean symbol name + separate strategy/side badge, visual price/target/status pills, and R30 wait reason."""
    r = item.row; source = item.source; virtual = bool(r.get("ledger_is_virtual_only")); accent = accent_of(market, source)
    f = QtWidgets.QFrame(); f.setObjectName("card"); outer = QtWidgets.QHBoxLayout(f); outer.setContentsMargins(7, 10, 12, 10); outer.setSpacing(10)
    stripe = QtWidgets.QFrame(); stripe.setFixedWidth(4); stripe.setStyleSheet(f"background:{css(accent)};border-radius:2px;"); outer.addWidget(stripe)
    lay = QtWidgets.QVBoxLayout(); lay.setContentsMargins(0, 0, 0, 0); lay.setSpacing(7); outer.addLayout(lay, 1)
    top = QtWidgets.QHBoxLayout(); top.setSpacing(7)
    top.addWidget(chip("가상체결" if virtual else "매수대기", qcol(68, 59, 34), qcol(255, 215, 137), 9.5, 68))
    top.addWidget(SymbolLabel(H.name_of(r, market), r, market, 12.0))
    btc = str(r.get("btc_follow") or "").strip()
    strat_txt = btc if btc else (NV.tag_of(r) or H.strategy_tag(source, item.frame))
    if H.is_trend_row(r): strat_txt += " · 트렌드"
    is_short_tag = "숏" in strat_txt or str(r.get("leg_side") or "").upper() == "SHORT"
    top.addWidget(_tag_pill(strat_txt, bg="#281620" if is_short_tag else "#142033", fg="#ff9db0" if is_short_tag else "#8fb8ff", bd="#54283c" if is_short_tag else "#263c5e"))
    top.addStretch(1)
    st_txt = str(r.get("status_label") or r.get("status") or r.get("state") or "대기 중")
    top.addWidget(_tag_pill(st_txt[:18], bg="#1b2218", fg="#f5c36c", bd="#42371d"))
    lay.addLayout(top)
    wait_price = H.fmt_price(r, "limit_price", "gmo_buy_ceiling", "entry_price", "price")
    if wait_price == "미기록" and r.get("gmo_buy_wait_label"): wait_price = str(r.get("gmo_buy_wait_label"))
    target_price = H.fmt_price(r, "first_target", "target", "target_price")
    score_val = H.fmt_number(r, "score", "signal_score")
    metrics = [("매수대기가", wait_price, T.PROFIT), ("1차 목표가", target_price, "#8fb8ff")]
    if score_val != "미기록": metrics.append(("신호 점수", score_val, "#f5c36c"))
    mrow = QtWidgets.QHBoxLayout(); mrow.setSpacing(6)
    for k, v, col in metrics:
        pill_box = QtWidgets.QFrame(); pill_box.setStyleSheet("QFrame{background:#0b1018;border:1px solid #1c2636;border-radius:9px;}")
        pl = QtWidgets.QVBoxLayout(pill_box); pl.setContentsMargins(10, 5, 10, 5); pl.setSpacing(1)
        pl.addWidget(label(k, 8.2, muted=True))
        pl.addWidget(label(v, 10.5, color=col if v != "미기록" else T.MUTED, bold=True))
        mrow.addWidget(pill_box, 1)
    lay.addLayout(mrow)
    info_box = QtWidgets.QFrame(); info_box.setStyleSheet("QFrame{background:#090d14;border:1px solid #18202e;border-radius:8px;}")
    il = QtWidgets.QHBoxLayout(info_box); il.setContentsMargins(10, 6, 10, 6); il.setSpacing(10)
    when = label("접수 " + H.fill_time_of(r, "pending", source), 8.8, color="#8ea7c2"); when.setWordWrap(True)
    reason = M.wait_reason(r) if NV.is_news(r) else H.trade_reason_of(r, "매수")
    if NV.is_news(r) and r.get("basis"): reason = reason + " · 매수 근거 " + str(r.get("basis"))
    if r.get("gmo_buy_rule"): reason = str(r.get("gmo_buy_rule")) + " · " + reason
    why = label(reason, 9.0, color="#c2d6ea"); why.setWordWrap(True)
    il.addWidget(when, 10); il.addWidget(why, 18); lay.addWidget(info_box)
    if market == "stock" and (source == "gmo" or r.get("gmo") is True or r.get("preplan_status")):
        act_row = QtWidgets.QHBoxLayout(); act_row.addStretch(1); code = str(r.get("code") or "")
        b = small_button("즉시매수", lambda _=False: buy_now_signal.emit(code), 10.0)
        b.setStyleSheet(f"QPushButton{{background:#14362b;border:1px solid {T.PROFIT};border-radius:9px;padding:5px 16px;color:{T.TEXT};font-weight:bold;}}QPushButton:hover{{background:#1c4a3b;}}")
        act_row.addWidget(b); lay.addLayout(act_row)
    return f

def holding_extra(page, p, market, source):
    """What renderList adds under a holding card: the buy time + reference timeline (+ MA phase), the sell scenario, the reason block and 정책이력."""
    box = QtWidgets.QFrame(); box.setStyleSheet(f"QFrame{{background:#0a0c10;border:1px solid {T.LINE};border-radius:8px;}}"); lay = QtWidgets.QVBoxLayout(box); lay.setContentsMargins(10, 6, 10, 6); lay.setSpacing(3)
    ma_phase = str(p.get("ma_v061_kind_label") or "")
    if ma_phase:
        ma_phase += " · " + str(p.get("ma_v061_stage_label") or "")
        if p.get("ma_v061_kind") == "TURNPOINT": ma_phase += " · 1차 +" + str(p.get("ma_v061_first_target_pct") or "") + "%"
    pnl = H.trade_pnl(p, "positions"); rate = H.trade_return_pct(p, "positions", pnl)
    when = "매수  " + H.fill_time_of(p, "positions", source) + "\n" + H.reference_timeline_of(p, source) + ("\n" + ma_phase if ma_phase else "")
    l1 = label(when, 9.5, color="#97afc6"); l1.setWordWrap(True); lay.addWidget(l1)
    l2 = label(H.scenario_summary(p), 9.5, color="#7fd0b8"); l2.setWordWrap(True); lay.addWidget(l2)
    l3 = label(H.position_reason_text(p), 9.5, color="#b5cadd"); l3.setWordWrap(True); lay.addWidget(l3)
    if M.finite(rate): lay.addWidget(TradeGeometryView(rate, True))
    row = QtWidgets.QHBoxLayout(); row.addStretch(1); row.addWidget(small_button("정책이력", lambda _=False: page.open_policy(p, market, source))); lay.addLayout(row); return box
