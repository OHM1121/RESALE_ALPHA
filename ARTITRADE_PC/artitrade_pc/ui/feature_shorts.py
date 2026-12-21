"""Virtual shorts 기준봉(S) / MA(S), the shadow-short block, the MA entry observations and the short operation settings (feature module, see features.py).
Ports: ShortBoardUi (board: rule rows, frame chips, curve, trades), ShortControl (seed / pause control file), ShadowShortSummary + renderShadowShort,
renderMaEntryObservations + strategyStopped, isShortRow cards (usdt / priceAge). Replaced / dead phone code is NOT built: renderTrendWatchPending (coin 마켓트렌드 is
retired, its tab is hidden by isDiscardedStrategy since 1.6.5, R37) and confirmManualTrend (no caller on the phone, same retired strategy) - see docs/artitrade/exe/parity_shorts.md."""
import json, math, time
from PySide6 import QtCore, QtGui, QtWidgets
from . import theme as T, shorts_model as SM
from .motion import Tween, decelerate
from .widgets import label, card, Spark, GlideLabel, fade_in
from .pages import Page, heading, Flow, table, clear_layout, fold_all_button
from .rolling import zeros
from .. import model as M

TONE = {"profit": T.PROFIT, "loss": T.LOSS, "wait": T.WAIT, "muted": T.MUTED, "text": T.TEXT}
_SEL = {}                                   # scope -> "rule|frame" (shortBoardSel): the open rule survives refreshes
_MEMORY = {}                                # scope -> {key: last shown number} (shortBoardMemory): glides start from the last shown value

def _rgba(hex_or_rgb, alpha):
    c = QtGui.QColor(*hex_or_rgb) if isinstance(hex_or_rgb, tuple) else QtGui.QColor(hex_or_rgb); c.setAlpha(alpha); return c.name(QtGui.QColor.HexArgb)
def _rounded(bg, border, radius): return f"background:{bg};border:1px solid {border};border-radius:{radius}px;"
def _rgb(t): return "#%02x%02x%02x" % t

def glide(lbl, memory, key, to, suffix, tweens):
    """ShortBoardUi.glide: the digits roll from the last shown value (kept in memory) to the new one."""
    last = memory.get(key); memory[key] = to; text = SM.signed_n(to) + suffix
    from_text = zeros(text) if last is None else SM.signed_n(last) + suffix
    lbl.setText(from_text); lbl.roll_to(text, abs(to) >= abs(last or 0.0), from_text=from_text)

class RuleBar(QtWidgets.QWidget):
    """ShortBoardUi.BarView: losses left of the centre line, profits right; glides 720 ms Decelerate(1.7); the reference rows are grey."""
    def __init__(self, muted=False): super().__init__(); self.muted = muted; self.shown = 0.0; self.setFixedHeight(8); self._tw = Tween(self)
    def set(self, frm, to, animate):
        self.shown = frm if animate else to; self.update()
        if not animate or abs(frm - to) < 0.002: self.shown = to; return
        self._tw.start(450, decelerate(1.7), lambda p: (setattr(self, "shown", frm + (to - frm) * p), self.update()))
    def paintEvent(self, e):
        p = QtGui.QPainter(self); p.setRenderHint(QtGui.QPainter.Antialiasing); w, h = self.width(), self.height(); rad = h / 2; p.setPen(QtCore.Qt.NoPen); p.setBrush(T.qc((22, 28, 38))); p.drawRoundedRect(QtCore.QRectF(0, 0, w, h), rad, rad)
        cx = w / 2; ln = abs(self.shown) * (w / 2)
        if ln > 0.5:
            col = QtGui.QColor(110, 122, 140) if self.muted else QtGui.QColor(T.PROFIT if self.shown >= 0 else T.LOSS); x0, x1 = (cx, cx + ln) if self.shown >= 0 else (cx - ln, cx)
            g = QtGui.QLinearGradient(x0, 0, x1, 0); a, b = QtGui.QColor(col), QtGui.QColor(col); (a if self.shown >= 0 else b).setAlpha(0x66); g.setColorAt(0, a); g.setColorAt(1, b)
            p.setBrush(g); p.drawRoundedRect(QtCore.QRectF(x0, 0, x1 - x0, h), rad, rad)
        p.setPen(QtGui.QPen(T.qc((70, 82, 100)), 2)); p.drawLine(QtCore.QPointF(cx, 1), QtCore.QPointF(cx, h - 1))

class Clickable(QtWidgets.QFrame):
    clicked = QtCore.Signal()
    def __init__(self): super().__init__(); self.setCursor(QtCore.Qt.PointingHandCursor)
    def mousePressEvent(self, e): self.clicked.emit()

def _lbl(text, pt, color=T.TEXT, bold=False, align=None, single=True):
    l = label(text, pt, color=color, bold=bold, align=align)
    if single: l.setWordWrap(False)
    return l

# ---------------------------------------------------------------- the board
class ShortBoard(QtWidgets.QWidget):
    """One compact board per virtual-short strategy (ShortBoardUi). Rebuilt on every data change; numbers glide from `memory`."""
    def __init__(self, scope, ledger, paused, link, memory, entrance, on_toggle_pause, on_remember):
        super().__init__(); self.scope, self.ledger, self.memory, self.entrance = scope, ledger or {}, memory, entrance; self.on_toggle_pause, self.on_remember = on_toggle_pause, on_remember
        self.tweens = []; self.slots = {}; self.rows = {}; self.open_rule = ""
        sel = _SEL.get(scope, ""); self.sel_rule = sel.split("|")[0] if sel else ""; self.sel_frame = (sel.split("|", 1)[1] if "|" in sel else "all") or "all"
        self.root = QtWidgets.QVBoxLayout(self); self.root.setContentsMargins(0, 0, 0, 0); self.root.setSpacing(6); self._build(SM.STRATEGY_TITLE.get(scope, scope), paused, link)
    def _build(self, title, paused, link):
        summary = self.ledger.get("rule_summary") or {}
        head = QtWidgets.QHBoxLayout(); head.addWidget(_lbl(title, 17, bold=True), 1); txt, ck = SM.link_text(paused, link); col = TONE[ck]
        head.addWidget(fold_all_button(self.fold_all))
        dot = QtWidgets.QLabel("● " + txt); dot.setFont(T.app_font(9)); dot.setStyleSheet(f"color:{col};background:{_rgba(col, 0x24)};border:1px solid {_rgba(col, 0x55)};border-radius:12px;padding:3px 9px;"); head.addWidget(dot)
        pb = QtWidgets.QPushButton("재개" if paused else "일시정지"); pb.setCursor(QtCore.Qt.PointingHandCursor); pb.setStyleSheet(f"QPushButton{{{_rounded(T.SURFACE_HIGH, T.LINE, 12)}padding:3px 10px;font-weight:bold;}}QPushButton:hover{{background:#1c222c;}}"); pb.clicked.connect(self.on_toggle_pause); head.addWidget(pb); self.root.addLayout(head)
        tot = SM.board_totals(summary); hero = QtWidgets.QWidget(); hl = QtWidgets.QVBoxLayout(hero); hl.setContentsMargins(2, 2, 2, 8); hl.setSpacing(0)
        total = label("0", 26, bold=True); total.setStyleSheet(f"color:{TONE[SM.tone_key(tot['net'], tot['closed'] > 0)]};background:transparent;"); glide(total, self.memory, "total", tot["net"], "원", self.tweens); hl.addWidget(total)
        hl.addWidget(_lbl(SM.hero_sub(tot), 9.5, T.MUTED)); self.root.addWidget(hero); self._rise(hero, 0)
        order = SM.order_rules(summary)
        if not self.sel_rule and order: self.sel_rule = SM.RULES[order[0]]                  # the leading rule is open by default
        rank = 0
        for n, i in enumerate(order):
            if not SM.REF[i]: rank += 1
            holder = QtWidgets.QWidget(); hv = QtWidgets.QVBoxLayout(holder); hv.setContentsMargins(0, 0, 0, 0); hv.setSpacing(0)
            row = self._rule_row(i, 0 if SM.REF[i] else rank, summary.get(SM.RULES[i]) if isinstance(summary.get(SM.RULES[i]), dict) else None, tot["max_abs"]); hv.addWidget(row)
            slot = QtWidgets.QWidget(); sv = QtWidgets.QVBoxLayout(slot); sv.setContentsMargins(0, 0, 0, 0); hv.addWidget(slot); self.slots[SM.RULES[i]] = slot; self.rows[SM.RULES[i]] = row
            self.root.addWidget(holder); self._rise(holder, n + 1)
        if self.sel_rule != "none" and self.sel_rule in self.slots: self.open_rule = self.sel_rule; self._fill(self.sel_rule, False)
    def _rise(self, w, index):
        if self.entrance: fade_in(w, index)
    def _row_style(self, selected): return _rounded("#111821" if selected else T.SURFACE, "#4a78b2" if selected else T.LINE, 13)
    def _rule_row(self, i, rank, s, max_abs):
        rule = SM.RULES[i]; closed = int(SM.jnum(s, "closed", 0)) if s else 0; net = SM.jnum(s, "net_krw", 0.0) if s else 0.0; ref = SM.REF[i]
        row = Clickable(); row.setObjectName("rulerow"); row.setStyleSheet("QFrame#rulerow{" + self._row_style(rule == self.sel_rule) + "}"); row.clicked.connect(lambda _=False, r=rule: self.select(r)); v = QtWidgets.QVBoxLayout(row); v.setContentsMargins(12, 9, 12, 9); v.setSpacing(5)
        top = QtWidgets.QHBoxLayout(); rk = QtWidgets.QLabel("참" if ref else str(rank)); rk.setFixedSize(18, 18); rk.setAlignment(QtCore.Qt.AlignCenter); rk.setFont(T.app_font(7.5, True)); rk.setStyleSheet(f"color:{T.MUTED};{_rounded(T.SURFACE_HIGH, T.LINE, 9)}"); top.addWidget(rk)
        nm = _lbl(SM.RULE_NAME[i] + ("  · 참고" if ref else ""), 10.5, T.MUTED if ref else T.TEXT, True); top.addWidget(nm, 1)
        amount = label("—", 11, bold=True, align=QtCore.Qt.AlignRight | QtCore.Qt.AlignVCenter); amount.setStyleSheet(f"color:{T.MUTED if ref else TONE[SM.tone_key(net, closed > 0)]};background:transparent;")
        if closed > 0: glide(amount, self.memory, "rule|" + rule, net, "원", self.tweens)
        top.addWidget(amount); v.addLayout(top)
        bar = RuleBar(muted=ref); target = 0.0 if closed == 0 else max(-1.0, min(1.0, net / max_abs)); last = self.memory.get("bar|" + rule); bar.set(0.0 if last is None else last, target, True); self.memory["bar|" + rule] = target; v.addWidget(bar)
        line, few = SM.rule_line(s); meta = QtWidgets.QHBoxLayout(); meta.addWidget(_lbl(line, 8.5, T.MUTED), 1)
        if few: f = QtWidgets.QLabel("표본 부족"); f.setFont(T.app_font(7.5, True)); f.setStyleSheet(f"color:{T.WAIT};background:{_rgba(T.WAIT, 0x24)};border:1px solid {_rgba(T.WAIT, 0x55)};border-radius:8px;padding:1px 7px;"); meta.addWidget(f)
        v.addLayout(meta); return row
    def fold_all(self):
        if self.open_rule: self.select(self.open_rule)
    # -- selection (second tap on the open rule closes it)
    def select(self, rule):
        prev = self.open_rule
        if rule == prev:
            self._collapse(rule); self.open_rule = ""; self.sel_rule = "none"; self._style(rule, False); self.on_remember("none", self.sel_frame); return
        if prev: self._collapse(prev); self._style(prev, False)
        self.open_rule = self.sel_rule = rule; self.sel_frame = "all"; self._style(rule, True); self._fill(rule, True); self.on_remember(rule, self.sel_frame)
    def _style(self, rule, selected):
        row = self.rows.get(rule)
        if row: row.setStyleSheet("QFrame#rulerow{" + self._row_style(selected) + "}")
    def select_frame(self, rule, frame):
        self.sel_frame = frame; self.on_remember(rule, frame); self._fill(rule, False)
    def _collapse(self, rule):
        slot = self.slots.get(rule)
        if slot is None or slot.layout().count() == 0: return
        child = slot.layout().itemAt(0).widget(); h = max(1, child.height()); tw = Tween(slot); self.tweens.append(tw)
        child.setMaximumHeight(h); tw.start(240, decelerate(1.4), lambda p: child.setMaximumHeight(max(0, int(h * (1 - p)))), lambda: clear_layout(slot.layout()))
    def _fill(self, rule, animate_open):
        slot = self.slots.get(rule)
        if slot is None: return
        clear_layout(slot.layout()); box = QtWidgets.QWidget(); bv = QtWidgets.QVBoxLayout(box); bv.setContentsMargins(4, 8, 4, 2); bv.setSpacing(5)
        chips = QtWidgets.QHBoxLayout(); chips.setSpacing(4)
        for k in range(-1, len(SM.FRAMES)):
            key = "all" if k < 0 else SM.FRAMES[k]; cnet, cclosed = SM.frame_chip(self.ledger, rule, key); on = key == self.sel_frame
            chip = Clickable(); chip.setStyleSheet(_rounded("#192636" if on else "#10161f", "#70a6ff" if on else "#243040", 10)); cv = QtWidgets.QVBoxLayout(chip); cv.setContentsMargins(2, 6, 2, 6); cv.setSpacing(1)
            l1 = _lbl("전체" if k < 0 else SM.FRAME_NAME[k], 8.5, T.TEXT if on else T.MUTED, True, QtCore.Qt.AlignCenter); l2 = _lbl("—" if cclosed == 0 else SM.signed_n(cnet), 8.5, TONE[SM.tone_key(cnet, cclosed > 0)], True, QtCore.Qt.AlignCenter); l3 = _lbl(f"{cclosed}건", 7, T.MUTED, False, QtCore.Qt.AlignCenter)
            for l in (l1, l2, l3): l.setStyleSheet(l.styleSheet().replace("border:none;", "border:none;")); cv.addWidget(l)
            chip.clicked.connect(lambda key=key, r=rule: self.select_frame(r, key)); chips.addWidget(chip, 1)
        bv.addLayout(chips)
        series = SM.detail_series(self.ledger, rule, self.sel_frame)
        if series:
            sp = Spark(70); mkey = f"spark|{rule}|{self.sel_frame}|{len(series)}"; fresh = mkey not in self.memory; self.memory[mkey] = 1.0; sp.set(series, animate=fresh); bv.addWidget(sp)
        else: bv.addWidget(_lbl("결과 곡선은 청산이 2건 쌓이면 그려집니다", 8.5, T.MUTED))
        shown = 0; now = int(time.time() * 1000)
        for t in SM.detail_trades(self.ledger, rule, self.sel_frame):
            bv.addWidget(self._trade_row(t, now)); shown += 1
        if shown == 0: bv.addWidget(_lbl("이 칸에는 아직 거래가 없습니다", 8.5, T.MUTED))
        slot.layout().addWidget(box)
        if animate_open: self._expand(slot, box)
    def _expand(self, slot, box):
        box.adjustSize(); target = max(1, box.sizeHint().height()); tw = Tween(slot); self.tweens.append(tw); box.setMaximumHeight(1)
        tw.start(320, decelerate(1.5), lambda p: box.setMaximumHeight(max(1, int(target * p))), lambda: box.setMaximumHeight(16777215))
    def _trade_row(self, t, now):
        who, result, tk, l1, l2 = SM.trade_texts(t, now); f = QtWidgets.QFrame(); f.setStyleSheet(_rounded("#0e131b", "#1f2937", 10)); v = QtWidgets.QVBoxLayout(f); v.setContentsMargins(10, 6, 10, 7); v.setSpacing(1)
        top = QtWidgets.QHBoxLayout(); top.addWidget(_lbl(who, 9.5, T.TEXT, True), 1); top.addWidget(_lbl(result, 9.5, TONE[tk], True)); v.addLayout(top); v.addWidget(_lbl(l1, 8.5, T.MUTED)); v.addWidget(_lbl(l2, 8.5, T.MUTED)); return f

# ---------------------------------------------------------------- open short positions (isShortRow cards)
def short_position_card(p):
    """buildHoldingCard for a virtual short: result first, USDT prices, no stop / target ladder, no manual sell (viewable only)."""
    pnl = M.num(p, "net_pnl", "unrealized_pnl", "paper_pnl", "pnl"); paid = M.num(p, "buy_amount")
    rate = pnl / paid * 100.0 if M.finite(pnl) and M.finite(paid) and paid > 0 else M.NAN      # KRW result over KRW notional (the phone divides by the USDT notional)
    col = T.tone(pnl if M.finite(pnl) else rate, M.finite(pnl) or M.finite(rate)); f, lay = card(margins=(12, 8, 12, 8), spacing=4)
    top = QtWidgets.QHBoxLayout(); b = label(SM.frame_name(str(p.get("tf", ""))), 9, color="#9ac7ff", bold=True); b.setStyleSheet("color:#9ac7ff;background:#253758;border-radius:6px;padding:3px 8px;"); top.addWidget(b)
    nm = label(M.name_of(p, "coin"), 12, bold=True); top.addWidget(nm, 1); pill = label(M.signed_pct(rate), 11.5, color=col, bold=True); pill.setStyleSheet(f"color:{col};background:{_rgba(col, 34)};border:1px solid {_rgba(col, 90)};border-radius:11px;padding:3px 10px;"); top.addWidget(pill); lay.addLayout(top)
    row = QtWidgets.QHBoxLayout(); entry = M.pos_entry(p); mark = M.num(p, "last_price", "mark", "current_price", "market_price"); long_ = p.get("leg_side") != "SHORT"
    for k, v, c in (("평가손익", M.signed_won(pnl) if M.finite(pnl) else "—", col), ("현재가 · " + SM.price_age(int(M.num(p, "mark_at") if M.finite(M.num(p, "mark_at")) else 0)), (SM.usdt(mark) + " USDT") if M.finite(mark) and mark > 0 else "조회 중", col)):
        cl = QtWidgets.QVBoxLayout(); cl.addWidget(label(k, 8.5, muted=True)); cl.addWidget(label(v, 11.5, color=c, bold=True)); row.addLayout(cl, 1)
    lay.addLayout(row); qty = M.pos_qty(p); bought = M.row_ts(p) or SM.parse_millis(p.get("entry_at")); now = int(time.time() * 1000)
    hold = SM.elapsed(bought, now) or "—"; score = M.num(p, "buy_score")
    info = QtWidgets.QHBoxLayout()
    for title, rows in (("투입", (("롱 진입가" if long_ else "숏 진입가", (SM.usdt(entry) + " USDT") if M.finite(entry) and entry > 0 else "—"), ("수량", f"{qty:,.8g}" if M.finite(qty) else "—"), ("진입금액", M.won(paid)))),
                        ("시점", (("진입 시각", M.kst_text(bought) if bought else "시각 미기록"), ("보유 기간", hold), ("진입 시장점수", SM.score_text(score))))):
        box = QtWidgets.QFrame(); box.setStyleSheet(f"background:#0a0c10;border:1px solid {T.LINE};border-radius:8px;"); bl = QtWidgets.QVBoxLayout(box); bl.setContentsMargins(8, 5, 8, 5); bl.setSpacing(1); bl.addWidget(label(title, 8.5, muted=True))
        for k, v in rows: r = QtWidgets.QHBoxLayout(); r.addWidget(label(k, 9, muted=True)); r.addStretch(1); r.addWidget(label(v, 9.5)); bl.addLayout(r)
        info.addWidget(box, 1)
    lay.addLayout(info); stripe = QtWidgets.QFrame(); stripe.setFixedHeight(3); stripe.setStyleSheet(f"background:{T.COIN};border-radius:1px;"); lay.addWidget(stripe); return f

class ShortBoardPage(Page):
    """The tab of 기준봉(S) / MA(S): the board, then the open short positions and the latest fills. Viewable only: no profit figure of the dashboard includes it."""
    def __init__(self, scope):
        super().__init__(); self.scope, self.kind = scope, SM.KIND_OF[scope]; self.board_host = QtWidgets.QVBoxLayout(); self.col.addLayout(self.board_host); self.rest = QtWidgets.QVBoxLayout(); self.col.addLayout(self.rest); self.col.addStretch(1)
        self._sig = None; self._visit = True; self.board = None
    def showEvent(self, e): super().showEvent(e)
    def update_data(self, d):
        led = M.ledger(d.get("records") or {}, "coin", self.scope); paused = SM.board_paused(self.kind); summ = SM.ShadowSummary.read(); link = SM.link_of(summ)
        sel = _SEL.get(self.scope, ""); sig = (hashlib_sig(led), paused, link, sel)
        if sig == self._sig: return
        self._sig = sig; mem = _MEMORY.setdefault(self.scope, {})
        if self._visit: mem.pop("entered", None); self._visit = False
        entrance = "entered" not in mem; mem["entered"] = 1.0
        clear_layout(self.board_host); clear_layout(self.rest)
        def toggle(): SM.toggle_pause(self.kind); self._sig = None; self.update_data(d)
        def remember(r, f): _SEL[self.scope] = f"{r}|{f}"
        self.board = ShortBoard(self.scope, led, paused, link, mem, entrance, toggle, remember); self.board_host.addWidget(self.board)
        pos = [p for p in (led.get("positions") or []) if isinstance(p, dict)]; self.rest.addWidget(heading(f"진행 중 포지션 {len(pos)}건 · 가상(주문 없음)", T.COIN))
        if pos: fl = Flow(420); fl.set_items([short_position_card(p) for p in pos]); self.rest.addWidget(fl)
        else: self.rest.addWidget(label("진행 중인 가상 포지션이 없습니다.", 10, muted=True))
        ex = sorted([r for r in (led.get("executions") or []) if isinstance(r, dict)], key=M.row_ts, reverse=True)[:100]; self.rest.addWidget(heading(f"최근 체결 {len(led.get('executions') or [])}건 (최근 100건 표시)", T.MUTED))
        rows = [(M.kst_text(M.row_ts(r)), str(r.get("name", "")), ("진입" if r.get("side") == "BUY" else "청산", T.PROFIT if r.get("side") == "BUY" else T.LOSS), (SM.usdt(M.num(r, "price", "fill_price")) + " USDT"), (M.signed_won(M.exec_profit(r)) if M.finite(M.exec_profit(r)) else "—", T.tone(M.exec_profit(r), M.finite(M.exec_profit(r))))) for r in ex]
        self.rest.addWidget(table(["시각", "종목 · 규칙", "구분", "체결가", "손익"], rows, ["l", "l", "l", "r", "r"])) if rows else self.rest.addWidget(label("체결 이력이 없습니다.", 10, muted=True))
def hashlib_sig(obj):
    import hashlib
    return hashlib.md5(json.dumps(obj, sort_keys=True, default=str).encode("utf-8")).hexdigest()

# ---------------------------------------------------------------- shadow short block (analysis tab / own page)
class ShadowShortBlock(QtWidgets.QFrame):
    """renderShadowShort: 'Bybit 상위 50' virtual short of the coin signals in six rules, read-only from coin/short_shadow_v108_summary.json."""
    def __init__(self): super().__init__(); self.setObjectName("card"); self.lay = QtWidgets.QVBoxLayout(self); self.lay.setContentsMargins(13, 11, 13, 12); self.lay.setSpacing(4); self._sig = None
    def refresh(self, summary="auto"):
        s = SM.ShadowSummary.read() if summary == "auto" else summary; link = SM.link_of(s); sig = (json.dumps(s.root, sort_keys=True) if s else None, link)
        if sig == self._sig: return
        self._sig = sig; clear_layout(self.lay); self._build(s, link)
    def _tile(self, title, leg, best):
        f = QtWidgets.QFrame(); f.setStyleSheet(_rounded("#10161f", T.PROFIT if best else "#243040", 12)); v = QtWidgets.QVBoxLayout(f); v.setContentsMargins(5, 9, 5, 9); v.setSpacing(1)
        v.addWidget(_lbl(title, 9, T.MUTED, False, QtCore.Qt.AlignCenter)); v.addWidget(_lbl(SM.shadow_pct(leg.avg) if leg.n > 0 else "—", 15, TONE[SM.shadow_tone(leg.avg)], True, QtCore.Qt.AlignCenter))
        v.addWidget(_lbl(f"승률 {int(math.floor(leg.win_rate + 0.5))}% · {leg.n}건" if leg.n > 0 else "거래 없음", 9, T.MUTED, False, QtCore.Qt.AlignCenter)); return f
    def _group(self, title, caption, s, lo, hi):
        self.lay.addSpacing(6); self.lay.addWidget(_lbl(title, 10, T.TEXT, True)); c = _lbl(caption, 9, T.MUTED); c.setWordWrap(True); self.lay.addWidget(c)
        row = QtWidgets.QHBoxLayout(); row.setSpacing(6); best = s.best_leg(lo, hi)
        for i in range(lo, hi): row.addWidget(self._tile(SM.SHADOW_TITLES[i], s.all(SM.SHADOW_LEGS[i]), i == best), 1)
        self.lay.addLayout(row)
    def _cells(self, texts, tones, bold=False):
        row = QtWidgets.QHBoxLayout()
        for i, (t, tn) in enumerate(zip(texts, tones)):
            l = _lbl(t, 9, TONE[tn], bold, QtCore.Qt.AlignLeft if i == 0 else QtCore.Qt.AlignRight); row.addWidget(l, 3 if i == 0 else 2)
        return row
    def _kind_row(self, name, s, kind):
        legs = [s.kind(kind, l) for l in SM.SHADOW_LEGS]; n = max(l.n for l in legs)
        return self._cells([name + (f"  {n}건" if n > 0 else "")] + [SM.shadow_pct(l.avg) if l.n > 0 else "—" for l in legs], ["text"] + [SM.shadow_tone(l.avg) if l.n > 0 else "muted" for l in legs], True)
    def _build(self, s, link):
        head = QtWidgets.QHBoxLayout(); tv = QtWidgets.QVBoxLayout(); tv.setSpacing(0); tv.addWidget(_lbl("가상 숏 · Bybit 상위 50", 12.5, T.TEXT, True)); tv.addWidget(_lbl("코인 기준봉·MA 신호를 롱·숏 6가지 규칙으로 같이 가상 매매 · 주문 없음", 9, T.MUTED)); head.addLayout(tv, 1)
        txt, ck = SM.shadow_link_chip(link); col = TONE[ck]; chip = QtWidgets.QLabel(txt); chip.setFont(T.app_font(9)); chip.setStyleSheet(f"color:{col};background:{_rgba(col, 0x2a)};border:1px solid {_rgba(col, 0x66)};border-radius:11px;padding:3px 9px;"); head.addWidget(chip); self.lay.addLayout(head)
        if s is None or s.exits == 0:
            e = QtWidgets.QFrame(); e.setStyleSheet(_rounded("#10161f", "#243040", 12)); ev = QtWidgets.QVBoxLayout(e); ev.setContentsMargins(8, 16, 8, 14)
            ev.addWidget(_lbl("아직 기록이 없습니다" if s is None else "아직 끝난 거래가 없습니다", 12, T.TEXT, True, QtCore.Qt.AlignCenter))
            ev.addWidget(_lbl("앱이 Bybit에 연결되면 이곳에 롱·숏 성적이 쌓입니다." if s is None else f"감시 {s.universe}종목 · 신호 {s.signals}건 · 체결 {s.fills}건 · 대기 {s.pending}건 · 진행 {s.open}건", 9.5, T.MUTED, False, QtCore.Qt.AlignCenter))
            if s is not None and link == "STALE" and s.last_error: ev.addWidget(_lbl("마지막 오류: " + s.last_error, 9.5, T.LOSS, False, QtCore.Qt.AlignCenter))
            self.lay.addWidget(e); return
        self._group("① 전매 · 목표 또는 손절에 닿으면 전량 청산", "기존(숏) = 롱과 같은 폭, 방향만 반대 · 거울(숏) = 롱의 목표 폭과 손절 폭을 서로 바꿈", s, 0, 3)
        self._group("② 분할 · 롱의 실제 청산 과정 (분할매도·보호선·고점추적)", "기존(숏) = 내릴 때 분할 익절, 오르면 전량 손절 · 거울(숏) = 오를 때 나눠 손절, 내리면 전량 익절", s, 3, 6)
        n = max(s.all(l).n for l in SM.SHADOW_LEGS)
        if n < SM.MIN_SAMPLE: self.lay.addWidget(_lbl(f"표본 {n}건 · {SM.MIN_SAMPLE}건이 쌓이기 전에는 참고만 하세요", 9.5, T.WAIT))
        self.lay.addSpacing(8); self.lay.addWidget(_lbl("전략별 평균 수익률", 9.5, T.MUTED)); self.lay.addLayout(self._cells([""] + SM.SHADOW_SHORT_TITLES, ["muted"] * 7))
        self.lay.addLayout(self._kind_row("기준봉", s, "reference")); self.lay.addLayout(self._kind_row("MA", s, "ma"))
        self.lay.addWidget(_lbl(f"체결 {s.fills}건 · 미체결 만료 {s.expired}건 · 대기 {s.pending}건 · 진행 {s.open}건", 9.5, T.MUTED))
        if s.recent:
            self.lay.addSpacing(8); self.lay.addWidget(_lbl("최근 끝난 거래 · 분할(롱) / 분할 기존(숏) / 분할 거울(숏)", 9.5, T.MUTED))
            for r in s.recent:
                coin = r.symbol[:-4] if r.symbol.endswith("USDT") else r.symbol
                self.lay.addLayout(self._cells([f"{coin} · {'MA' if r.kind == 'ma' else '기준봉'} {r.frame}"] + [SM.shadow_pct(r.net[k]) for k in (3, 4, 5)], ["text"] + [SM.shadow_tone(r.net[k]) for k in (3, 4, 5)]))
        note = _lbl(SM.shadow_note(s.ambiguous_total()), 9.5, T.MUTED); note.setWordWrap(True); self.lay.addSpacing(6); self.lay.addWidget(note)

def shadow_short_block():
    """Reusable block (the analysis tab shows it above the evidence tables for scope all / coin)."""
    b = ShadowShortBlock(); b.refresh(); return b

class ShadowShortPage(Page):
    def __init__(self): super().__init__(); self.block = ShadowShortBlock(); self.col.addWidget(self.block); self.col.addStretch(1)
    def update_data(self, d): self.block.refresh()

# ---------------------------------------------------------------- MA entry observations
def _stage_chip(text, bg, fg):
    l = label(text, 12, color=fg, bold=True, align=QtCore.Qt.AlignCenter); l.setFixedWidth(64); l.setStyleSheet(f"color:{fg};background:{bg};border-radius:12px;padding:6px 0;"); return l

class MaWaitPage(Page):
    """renderMaEntryObservations: the MA buy-wait orders, then every symbol whose MA120 slopes down while >= 3 of the 4 short MA lines (5/10/20/60) slope up now."""
    def __init__(self, market, price_hook=None):
        super().__init__(); self.market, self.price_hook = market, price_hook; self.body = QtWidgets.QVBoxLayout(); self.col.addLayout(self.body); self.col.addStretch(1); self._sig = None
    def _price_line(self, r):
        v = self.price_hook(str(r.get("code") or r.get("market") or ""), self.market) if self.price_hook else None
        return ("관측 현재가 " + M.price(v)) if M.finite(v) else "관측 현재가 조회 중"
    def update_data(self, d):
        rec = d.get("records") or {}; st = M.calc_stats(rec, self.market, "ma"); pending = [c for c in st.pending if not SM.strategy_stopped(self.market, "ma", SM.frame_of(c))]
        obs = SM.ma_observations(self.market); why = SM.wait_status_text(rec) if self.market == "coin" else ""
        sig = (json.dumps(pending, sort_keys=True, default=str)[:4000], json.dumps(obs, sort_keys=True, default=str)[:4000], why)
        if sig == self._sig: return
        self._sig = sig; clear_layout(self.body)
        self.body.addWidget(heading(f"MA 매수대기 · {len(pending)}건", T.WAIT))
        if pending:
            for c in pending:
                f, lay = card(margins=(12, 8, 12, 8), spacing=3); top = QtWidgets.QHBoxLayout(); top.addWidget(_stage_chip("대기", "#443b22", "#ffd789")); top.addWidget(label(f"{M.name_of(c, self.market)} · MA {SM.tf_label(SM.frame_of(c))}", 12, bold=True), 1); lay.addLayout(top)
                fig = QtWidgets.QHBoxLayout()
                for k, v in (("매수대기", M.price(M.num(c, "limit_price", "price")) if M.finite(M.num(c, "limit_price", "price")) else "미기록"), ("목표가", M.price(M.num(c, "first_target", "target")) if M.finite(M.num(c, "first_target", "target")) else "미기록"), ("사유", M.wait_reason(c))):
                    cl = QtWidgets.QVBoxLayout(); cl.addWidget(label(k, 8.5, muted=True)); vv = label(v, 10.5, bold=True); vv.setWordWrap(True); cl.addWidget(vv); fig.addLayout(cl, 1)
                lay.addLayout(fig); self.body.addWidget(f)
        else:
            self.body.addWidget(label("선택한 목록에 기록 없음", 10.5, muted=True))
            if why: w = label(why, 9.5, color="#b5cadd"); w.setWordWrap(True); self.body.addWidget(w)                  # 1.8.0: why the coin MA has no buy-wait
        self.body.addWidget(heading(f"MA 매수 임박 · 120선 하락 · 4개 선 중 3개 이상 상승 · {len(obs)}건", T.COIN if self.market == "coin" else T.STOCK))
        if not obs: self.body.addWidget(label("해당 종목 없음", 10.5, muted=True)); return
        for r in obs:
            up = int(SM.jnum(r, "ma_up", 0)); f, lay = card(margins=(12, 10, 12, 10), spacing=4); top = QtWidgets.QHBoxLayout(); top.addWidget(_stage_chip("대기", "#443b22", "#ffd789"))
            top.addWidget(label(f"{r.get('name') or r.get('code') or ''} · MA {SM.tf_label(str(r.get('tf') or ''))}", 12.5, bold=True), 1)
            lines = label(f"{up}/4", 14, color=T.UP if up >= 4 else "#ffc25b", bold=True, align=QtCore.Qt.AlignRight | QtCore.Qt.AlignVCenter); top.addWidget(lines); lay.addLayout(top)
            fig = QtWidgets.QHBoxLayout()
            for k, v in (("상승 MA", f"{up}/4"), ("매수대기", M.price(M.num(r, "limit_price", "price")) if M.finite(M.num(r, "limit_price", "price")) else "미기록"), ("목표가", M.price(M.num(r, "first_target", "target")) if M.finite(M.num(r, "first_target", "target")) else "미기록"), ("120선", "하락")):
                cl = QtWidgets.QVBoxLayout(); cl.addWidget(label(k, 8.5, muted=True)); cl.addWidget(label(v, 10.5, bold=True)); fig.addLayout(cl, 1)
            lay.addLayout(fig); lay.addWidget(label("● " + self._price_line(r), 9.5)); self.body.addWidget(f)

# ---------------------------------------------------------------- operation (seed / pause) of the virtual shorts
class OperationShortsPage(Page):
    """operationShortCard / addShortOperationSection / showStrategyPauseDialog (short part): wallet seed per time frame and pause of the strategy or one frame."""
    def __init__(self):
        super().__init__(); self.edits = {}; self.boxes = {}; self.body = QtWidgets.QVBoxLayout(); self.col.addLayout(self.body); self.col.addStretch(1); self._built = False; self.syncing = False
    def update_data(self, d):
        if not self._built: self._built = True; self._build()
    def _build(self):
        ctl = SM.control_read()
        for kind, title in (("reference", "기준봉(S) · Bybit 가상 숏"), ("ma", "MA(S) · Bybit 가상 숏")):
            self.body.addWidget(heading(title, T.COIN)); f, lay = card(margins=(14, 10, 14, 10), spacing=6); g = QtWidgets.QGridLayout(); g.setHorizontalSpacing(10); lay.addLayout(g)
            for j, h in enumerate(("시간봉", "운용시드 (원)", "운영")): g.addWidget(label(h, 9.5, muted=True), 0, j)
            whole = QtWidgets.QCheckBox(f"{SM.KIND_LABEL[kind]} 전체 운영"); whole.setChecked(not SM.control_paused(ctl, kind)); whole.toggled.connect(lambda on, k=kind: self._pause(k, None, on)); lay.addWidget(whole); self.boxes[(kind, None)] = whole
            for r, fr in enumerate(SM.FRAMES, 1):
                g.addWidget(label(SM.tf_label(fr), 10.5), r, 0); e = QtWidgets.QLineEdit(f"{SM.control_seed(ctl, kind, fr):,}"); e.setAlignment(QtCore.Qt.AlignRight); e.setFixedWidth(170); e.setStyleSheet(f"QLineEdit{{background:#0a0c10;color:{T.TEXT};border:1px solid {T.LINE};border-radius:8px;padding:5px 8px;}}QLineEdit:focus{{border-color:#4a78b2;}}"); g.addWidget(e, r, 1); self.edits[(kind, fr)] = e
                cb = QtWidgets.QCheckBox("운영 중"); cb.setChecked(not SM.control_paused(ctl, kind) and not SM.control_frame_paused(ctl, kind, fr)); cb.setEnabled(not SM.control_paused(ctl, kind)); cb.toggled.connect(lambda on, k=kind, fr_=fr: self._pause(k, fr_, on)); g.addWidget(cb, r, 2); self.boxes[(kind, fr)] = cb
            g.setColumnStretch(0, 1); self.body.addWidget(f)
        row = QtWidgets.QHBoxLayout(); b = QtWidgets.QPushButton("가상 숏 시드 저장"); b.setStyleSheet(f"QPushButton{{background:#1a3d33;border:1px solid {T.PROFIT};border-radius:9px;padding:9px 22px;font-weight:bold;}}QPushButton:hover{{background:#21503f;}}"); b.clicked.connect(self.save); row.addStretch(1); row.addWidget(b); self.body.addLayout(row)
        self.result = label("", 10, color=T.WAIT); self.result.setWordWrap(True); self.body.addWidget(self.result)
        n = label("일시정지 = 새 신호·대기 주문이 없고(이미 걸린 가상 대기 주문은 취소), 보유 중인 가상 포지션은 규칙대로 청산됩니다. 시드를 바꾸면 그 시간봉 지갑의 시드와 현금이 같은 금액만큼 움직입니다(실현 손익·보유 포지션은 그대로). 시드는 1만원~20억원.", 9, muted=True); n.setWordWrap(True); self.body.addWidget(n)
    def _pause(self, kind, frame, on):
        if self.syncing: return
        try: SM.control_set_paused(kind, frame, not on)
        except Exception as e: self.result.setText(f"저장 실패: {type(e).__name__}: {e}"); return
        ctl = SM.control_read(); self.syncing = True
        try:
            whole = SM.control_paused(ctl, kind)
            for fr in SM.FRAMES:
                cb = self.boxes.get((kind, fr))
                if cb: cb.setEnabled(not whole); cb.setChecked(not whole and not SM.control_frame_paused(ctl, kind, fr))
        finally: self.syncing = False
        self.result.setText("")
    def save(self):
        try:
            allseeds = {}
            for kind in SM.KINDS:                                              # validate EVERYTHING first: an invalid field writes nothing (no half-saved pair)
                seeds = {}
                for fr in SM.FRAMES:
                    raw = self.edits[(kind, fr)].text().replace(",", "").strip(); v = int(raw)
                    if v < SM.SEED_MIN or v > SM.SEED_MAX: raise ValueError("시드는 1만원~20억원 범위")
                    seeds[fr] = v
                allseeds[kind] = seeds
            for kind, seeds in allseeds.items(): SM.control_set_seeds(kind, seeds)
        except ValueError as e: self.result.setText(str(e) if "범위" in str(e) else "시드에는 정수를 입력하세요."); return
        except Exception as e: self.result.setText(f"저장 실패: {type(e).__name__}: {e}"); return
        self.result.setText("가상 숏 시드를 저장했습니다. 엔진이 다음 주기에 읽어 적용합니다.")

# ---------------------------------------------------------------- install
def install(win):
    hook = getattr(win, "live_price", None)
    for scope in ("sref", "sma"): win.add_page(f"coin/{scope}", SM.STRATEGY_TITLE[scope], ShortBoardPage(scope), "가상 숏 · 임박")
    win.add_page("coin/ma_wait", "코인 MA 매수 임박", MaWaitPage("coin", hook), "가상 숏 · 임박")
    win.add_page("stock/ma_wait", "주식 MA 매수 임박", MaWaitPage("stock", hook), "가상 숏 · 임박")
    win.add_page("shadow_short", "가상 숏 · Bybit", ShadowShortPage(), "가상 숏 · 임박")
    win.add_page("operation_shorts", "가상 숏 설정", OperationShortsPage(), "가상 숏 · 임박")
