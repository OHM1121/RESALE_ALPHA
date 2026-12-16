"""Screens. Same information and visual language as the phone; layout adapts to the window width (14-inch laptop first)."""
from PySide6 import QtCore, QtGui, QtWidgets
from . import theme as T
from .widgets import label, card, Pill, GlideLabel, PnlSplit, Donut, Spark, PriceLadder, fade_in
from .. import model as M

def clear_layout(lay):
    """Remove and delete every widget of a layout (the widget is fetched ONCE: after setParent(None) the layout item no longer knows it)."""
    while lay.count():
        it = lay.takeAt(0); w = it.widget()
        if w is not None: w.setParent(None); w.deleteLater()
        elif it.layout() is not None: clear_layout(it.layout())

class Flow(QtWidgets.QWidget):
    """Responsive grid: as many columns as fit (min_w each)."""
    def __init__(self, min_w=360, gap=10): super().__init__(); self.min_w, self.gap = min_w, gap; self.g = QtWidgets.QGridLayout(self); self.g.setContentsMargins(0, 0, 0, 0); self.g.setSpacing(gap); self.items = []; self._cols = 0
    def set_items(self, widgets):
        for w in self.items: self.g.removeWidget(w); w.setParent(None); w.deleteLater()
        self.items = list(widgets); self._cols = 0; self._lay()
    def resizeEvent(self, e): super().resizeEvent(e); self._lay()
    def _lay(self):
        cols = max(1, (self.width() + self.gap) // (self.min_w + self.gap))
        if cols == self._cols: return
        self._cols = cols
        for i, w in enumerate(self.items): self.g.addWidget(w, i // cols, i % cols)
        for c in range(cols): self.g.setColumnStretch(c, 1)

class Page(QtWidgets.QScrollArea):
    def __init__(self):
        super().__init__(); self.setWidgetResizable(True); self.setFrameShape(QtWidgets.QFrame.NoFrame); self.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarAlwaysOff)
        self.verticalScrollBar().setSingleStep(36)
        self.body = QtWidgets.QWidget(); self.col = QtWidgets.QVBoxLayout(self.body); self.col.setContentsMargins(18, 14, 18, 24); self.col.setSpacing(10); self.setWidget(self.body); self.entered = False
    def clear(self):
        clear_layout(self.col)
    def update_data(self, data): raise NotImplementedError

def heading(text, accent=None, right=None):
    w = QtWidgets.QWidget(); h = QtWidgets.QHBoxLayout(w); h.setContentsMargins(4, 8, 4, 2)
    if accent: bar = QtWidgets.QFrame(); bar.setFixedSize(4, 18); bar.setStyleSheet(f"background:{accent};border-radius:2px;"); h.addWidget(bar)
    h.addWidget(label(text, 12, bold=True)); h.addStretch(1)
    if right is not None: h.addWidget(right)
    return w

class Tile(QtWidgets.QFrame):
    """One strategy result tile: title, big total, 확정/보유 bars, win rate and counts as a slim strip (R29: counts smaller than the result)."""
    clicked = QtCore.Signal(str, str)
    def __init__(self, m, s, title, accent):
        super().__init__(); self.m, self.s = m, s; self.setObjectName("card"); self.setCursor(QtCore.Qt.PointingHandCursor); lay = QtWidgets.QVBoxLayout(self); lay.setContentsMargins(14, 10, 14, 10); lay.setSpacing(4)
        top = QtWidgets.QHBoxLayout(); bar = QtWidgets.QFrame(); bar.setFixedSize(4, 16); bar.setStyleSheet(f"background:{accent};border-radius:2px;"); top.addWidget(bar); top.addWidget(label(title, 11.5, bold=True)); top.addStretch(1)
        self.err = label("원장 조회 오류", 8.5, color=T.LOSS); self.err.hide(); top.addWidget(self.err); lay.addLayout(top)
        self.total = GlideLabel(20); lay.addWidget(self.total); self.split = PnlSplit(); self.split.setMinimumHeight(52); lay.addWidget(self.split)
        self.strip = label("", 9, muted=True); lay.addWidget(self.strip)
    def mousePressEvent(self, e): self.clicked.emit(self.m, self.s)
    def set(self, st, scale, vault=float("nan")):
        self.total.set(st.total); real = st.realized - vault if M.finite(vault) and M.finite(st.realized) else st.realized
        self.split.set([real, st.unrealized], scale); self.err.setVisible(st.source_error)
        win = f"승률 {st.win:.0f}%" if M.finite(st.win) else "승률 —"
        self.strip.setText(f"보유 {st.held}건  ·  매도 {st.closed}건  ·  {win}" + (f"  ·  금고 {M.won(vault)}" if M.finite(vault) else ""))

class HomePage(Page):
    open_strategy = QtCore.Signal(str, str)
    def __init__(self):
        super().__init__(); hero, hl = card(margins=(18, 12, 18, 12)); self.col.addWidget(hero)
        self.total = GlideLabel(30); hl.addWidget(self.total); pills = QtWidgets.QHBoxLayout(); self.p_real, self.p_hold, self.p_vault = Pill("확정"), Pill("보유"), Pill("금고")
        for p in (self.p_real, self.p_hold, self.p_vault): pills.addWidget(p, 1)
        hl.addLayout(pills); self.note = label("", 9, muted=True); hl.addWidget(self.note)
        tc, tl = card(margins=(14, 8, 14, 8)); tl.addWidget(label("전 전략 실현손익 추세 · 주식 + 코인 합산", 9.5, muted=True)); self.spark = Spark(140); tl.addWidget(self.spark); self.col.addWidget(tc)
        self.groups = {}; self._folded = {"stock": False, "coin": False}; self._fold_btns = {}; self._summary_cards = {}
        for m, title, acc in (("stock", "주식", T.STOCK), ("coin", "코인 · 업비트", T.COIN)):
            fb = QtWidgets.QPushButton("접기  ▴"); fb.setCursor(QtCore.Qt.PointingHandCursor); fb.setFixedHeight(26)
            fb.setStyleSheet(f"QPushButton{{color:#080c12;background:{acc};border:1px solid {acc};border-radius:12px;padding:0 12px;font-weight:bold;font-size:11px;}}")
            fb.clicked.connect(lambda _=False, mk=m, ac=acc: self._toggle_market(mk, ac))
            self._fold_btns[m] = fb
            self.col.addWidget(heading(title, acc, right=fb))
            sc, sl = card(margins=(16, 10, 16, 10), spacing=4)
            s_top = QtWidgets.QHBoxLayout()
            bar = QtWidgets.QFrame(); bar.setFixedSize(4, 16); bar.setStyleSheet(f"background:{acc};border-radius:2px;"); s_top.addWidget(bar)
            s_top.addWidget(label(f"{title} 전체 합산", 11.5, bold=True)); s_top.addStretch(1)
            s_tot = GlideLabel(20); s_top.addWidget(s_tot); sl.addLayout(s_top)
            s_split = PnlSplit(); s_split.setMinimumHeight(52); sl.addWidget(s_split)
            s_strip = label("", 9, muted=True); sl.addWidget(s_strip)
            sc.hide(); self.col.addWidget(sc)
            self._summary_cards[m] = (sc, s_tot, s_split, s_strip)
            fl = Flow(330); self.groups[m] = fl; self.col.addWidget(fl)
        self.col.addStretch(1); self._sig = None
    def _toggle_market(self, m, acc):
        folded = not self._folded[m]; self._folded[m] = folded
        b = self._fold_btns[m]; b.setText("펼치기  ▾" if folded else "접기  ▴")
        if folded: b.setStyleSheet(f"QPushButton{{color:#b0bed0;background:#0c1016;border:1px solid {acc};border-radius:12px;padding:0 12px;font-weight:bold;font-size:11px;}}")
        else: b.setStyleSheet(f"QPushButton{{color:#080c12;background:{acc};border:1px solid {acc};border-radius:12px;padding:0 12px;font-weight:bold;font-size:11px;}}")
        self._summary_cards[m][0].setVisible(folded)
        self.groups[m].setVisible(not folded)
    def update_data(self, d):
        rec = d.get("records") or {}; snap = d.get("snapshot") or {}
        live_rev = str((snap.get("stock_quote_live_v086") or {}).get("revision", "")) if isinstance(snap.get("stock_quote_live_v086"), dict) else ""
        price_rev = str(d.get("price_rev") or "")
        key = (id(rec), live_rev, price_rev)
        if key == getattr(self, "_last_key", None): return
        self._last_key = key
        real = unreal = 0.0; kr = ku = n = 0; err = False; stats = {}
        vault = M.swap_vault(rec); allexec = []
        for m in ("stock", "coin"):
            for s, title in M.dashboard_list(m):
                st = M.calc_stats(rec, m, s, snap, price_rev); stats[(m, s)] = (title, st); n += 1; err |= st.source_error; allexec += st.executions
                if M.finite(st.realized): real += st.realized; kr += 1
                if M.finite(st.unrealized): unreal += st.unrealized; ku += 1
        complete = kr == n and ku == n
        self.total.set(real + unreal if complete else float("nan")); r = (real - vault if M.finite(vault) else real) if kr else float("nan")
        self.p_real.set(r); self.p_hold.set(unreal if ku else float("nan")); self.p_vault.setVisible(M.finite(vault)); self.p_vault.set(vault)
        self.note.setText("" if complete else ("원장 조회 오류" if err else "원장 확인 중")); self.note.setVisible(not complete)
        scale = max([1.0] + [abs(st.total) for _, st in stats.values() if M.finite(st.total)] + [abs(st.unrealized) for _, st in stats.values() if M.finite(st.unrealized)])
        sig = (len(allexec),)
        if sig != self._sig:
            tss, vals = M.cumulative_realized_dated(allexec)
            self.spark.set(vals, animate=False, timestamps=tss); self._sig = sig
        for m, fl in self.groups.items():
            mlist = M.dashboard_list(m)
            if not fl.items or len(fl.items) != len(mlist):
                tiles = []
                for i, (s, title) in enumerate(mlist):
                    t = Tile(m, s, title, T.STOCK if m == "stock" else T.COIN); t.clicked.connect(self.open_strategy); tiles.append(t)
                fl.set_items(tiles)
            m_real = m_unreal = 0.0; m_kr = m_ku = m_held = m_closed = 0
            for t in fl.items:
                st = stats[(t.m, t.s)][1]
                t.set(st, scale, vault if (t.m, t.s) == ("coin", "swap") else float("nan"))
                if M.finite(st.realized): m_real += st.realized; m_kr += 1
                if M.finite(st.unrealized): m_unreal += st.unrealized; m_ku += 1
                m_held += st.held; m_closed += st.closed
            _, s_tot, s_split, s_strip = self._summary_cards[m]
            m_tot = (m_real + m_unreal) if (m_kr and m_ku) else (m_real if m_kr else float("nan"))
            m_real_disp = (m_real - vault) if (m == "coin" and M.finite(vault) and m_kr) else (m_real if m_kr else float("nan"))
            s_tot.set(m_tot)
            s_split.set([m_real_disp, m_unreal if m_ku else float("nan")], max(scale, abs(m_tot) if M.finite(m_tot) else 1.0), animate=False)
            s_strip.setText(f"전략 {len(mlist)}개  ·  보유 {m_held}건  ·  매도 {m_closed}건")
        self.entered = True

def position_card(p, m, s, accent, on_sell=None, on_detail=None):
    f, lay = card(margins=(12, 8, 12, 8), spacing=4)
    if on_detail: f.setCursor(QtCore.Qt.PointingHandCursor); f.setToolTip("더블클릭: 거래 상세 · 사유"); f.mouseDoubleClickEvent = lambda e: on_detail(p, m, s)
    pnl, rate = M.pos_pnl(p), M.pos_rate(p); col = T.tone(pnl if M.finite(pnl) else rate, M.finite(pnl) or M.finite(rate))
    top = QtWidgets.QHBoxLayout(); b = label(M.frame_badge(p, s), 9, color="#9ac7ff", bold=True); b.setStyleSheet("color:#9ac7ff;background:#253758;border-radius:6px;padding:3px 8px;"); top.addWidget(b)
    top.addWidget(label(M.name_of(p, m), 12.5, bold=True), 1); pill = label(M.signed_pct(rate), 12, color=col, bold=True); pill.setStyleSheet(f"color:{col};background:{T.qc(col, 34).name(QtGui.QColor.HexArgb)};border:1px solid {T.qc(col, 90).name(QtGui.QColor.HexArgb)};border-radius:11px;padding:3px 10px;"); top.addWidget(pill); lay.addLayout(top)
    row = QtWidgets.QHBoxLayout()
    for k, v, c in (("평가손익", M.signed_won(pnl) if M.finite(pnl) else "—", col), ("현재가", M.price(M.pos_mark(p)) if M.finite(M.pos_mark(p)) else "조회 중", col)):
        cl = QtWidgets.QVBoxLayout(); cl.addWidget(label(k, 8.5, muted=True)); cl.addWidget(label(v, 12, color=c, bold=True)); row.addLayout(cl, 1)
    lay.addLayout(row); lad = PriceLadder(); lad.set(M.num(p, "stop_loss_price"), M.pos_entry(p), M.num(p, "first_profit_target", "profit_target_price", "target_price"), M.pos_mark(p)); lay.addWidget(lad)
    paid = M.num(p, "buy_amount", "gmo_cost_basis"); q = M.pos_qty(p); e = M.pos_entry(p); paid = paid if M.finite(paid) else (e * q if M.finite(e) and M.finite(q) else float("nan"))
    info = QtWidgets.QHBoxLayout()
    for title, rows in (("투입", (("매수가", M.price(e)), ("수량", f"{q:,.8g}" if M.finite(q) else "—"), ("매수금액", M.won(paid)))), ("시점", (("매수 시각", M.kst_text(M.row_ts(p))),))):
        box = QtWidgets.QFrame(); box.setStyleSheet(f"background:#0a0c10;border:1px solid {T.LINE};border-radius:8px;"); bl = QtWidgets.QVBoxLayout(box); bl.setContentsMargins(8, 5, 8, 5); bl.setSpacing(1); bl.addWidget(label(title, 8.5, muted=True))
        for k, v in rows: r = QtWidgets.QHBoxLayout(); r.addWidget(label(k, 9, muted=True)); r.addStretch(1); r.addWidget(label(v, 9.5)); bl.addLayout(r)
        info.addWidget(box, 1)
    lay.addLayout(info)
    if on_sell and (s in ("swap", "panic") or not M.is_short(s)):
        row = QtWidgets.QHBoxLayout(); b = QtWidgets.QPushButton("강제매도"); b.setStyleSheet(f"QPushButton{{background:{T.SURFACE_HIGH};border:1px solid {T.LINE};border-radius:8px;padding:5px 14px;}}QPushButton:hover{{background:#2a1a20;border-color:{T.LOSS};}}"); b.clicked.connect(lambda _=False: on_sell(p, m, s)); row.addStretch(1); row.addWidget(b); lay.addLayout(row)
    stripe = QtWidgets.QFrame(); stripe.setFixedHeight(3); stripe.setStyleSheet(f"background:{accent};border-radius:1px;"); lay.addWidget(stripe); return f

def table(headers, rows, aligns=None, on_open=None):
    t = QtWidgets.QTableWidget(len(rows), len(headers)); t.setHorizontalHeaderLabels(headers); t.verticalHeader().hide(); t.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers); t.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectRows)
    t.setFont(T.app_font(9.5)); t.horizontalHeader().setStretchLastSection(True); t.horizontalHeader().setSectionResizeMode(QtWidgets.QHeaderView.ResizeToContents); t.setAlternatingRowColors(False)
    for i, r in enumerate(rows):
        for j, v in enumerate(r):
            if isinstance(v, tuple) and v and v[0] == "__btn__":
                b = QtWidgets.QPushButton(v[1]); b.setStyleSheet(f"QPushButton{{background:{T.SURFACE_HIGH};border:1px solid {T.LINE};border-radius:7px;padding:3px 10px;}}QPushButton:hover{{background:#1c222c;}}"); b.clicked.connect(v[2]); t.setCellWidget(i, j, b); continue
            txt, col = (v if isinstance(v, tuple) else (v, None)); it = QtWidgets.QTableWidgetItem(str(txt))
            if col: it.setForeground(QtGui.QColor(col))
            if aligns and aligns[j] == "r": it.setTextAlignment(QtCore.Qt.AlignRight | QtCore.Qt.AlignVCenter)
            t.setItem(i, j, it)
    if on_open: t.cellDoubleClicked.connect(lambda r, c: on_open(r)); t.setToolTip("더블클릭: 거래 상세 · 사유")
    t.setMinimumHeight(min(420, 34 + 28 * max(1, len(rows)))); return t

class StrategyPage(Page):
    sell_requested = QtCore.Signal(object, str, str); buy_now_requested = QtCore.Signal(str); detail_requested = QtCore.Signal(object, str, str, str)
    def __init__(self, m, s, title):
        super().__init__(); self.m, self.s, self.title = m, s, title; self.accent = T.STOCK if m == "stock" else T.COIN
        hero, hl = card(margins=(18, 12, 18, 12)); self.col.addWidget(hero); hl.addWidget(label(title, 13, bold=True)); self.total = GlideLabel(28); hl.addWidget(self.total)
        self.split = PnlSplit(); hl.addWidget(self.split); self.strip = label("", 9.5, muted=True); hl.addWidget(self.strip); self.status = label("", 9, color=T.WAIT); self.status.setWordWrap(True); hl.addWidget(self.status)
        self.body = QtWidgets.QVBoxLayout(); self.col.addLayout(self.body); self.col.addStretch(1); self._sig = None
    def update_data(self, d):
        rec = d.get("records") or {}; st = M.calc_stats(rec, self.m, self.s); vault = M.swap_vault(rec) if (self.m, self.s) == ("coin", "swap") else float("nan")
        self.total.set(st.total); real = st.realized - vault if M.finite(vault) and M.finite(st.realized) else st.realized
        self.split.set([real, st.unrealized], max(1.0, abs(st.total) if M.finite(st.total) else 1.0))
        self.strip.setText(f"보유 {st.held}건 · 대기 {len(st.pending)}건 · 매수 {st.bought}건 · 매도 {st.closed}건 · " + (f"승률 {st.win:.0f}%" if M.finite(st.win) else "승률 —") + (f" · 금고 {M.won(vault)}" if M.finite(vault) else ""))
        diag = (M.ledger(rec, self.m, self.s).get("load_diagnostic") or {}); self.status.setText(f"{diag.get('stage','')} {diag.get('message','')}".strip() if not st.source_ready or st.source_error else "")
        sig = (len(st.positions), len(st.pending), len(st.executions), tuple(round(M.pos_pnl(p), 2) if M.finite(M.pos_pnl(p)) else 0 for p in st.positions))
        if sig == self._sig: return
        self._sig = sig
        clear_layout(self.body)
        self.body.addWidget(heading(f"보유 {len(st.positions)}건", self.accent)); fl = Flow(400); fl.set_items([position_card(p, self.m, self.s, self.accent, self.sell_requested.emit, lambda p_, m_, s_: self.detail_requested.emit(p_, m_, self.title, "position")) for p in st.positions]); self.body.addWidget(fl)
        if not st.positions: self.body.addWidget(label("보유 중인 종목이 없습니다.", 10, muted=True))
        self.body.addWidget(heading(f"매수 대기 {len(st.pending)}건", T.WAIT))
        gmo = (self.m, self.s) == ("stock", "gmo")
        rows = [(M.name_of(c, self.m), M.frame_badge(c, self.s), M.kst_text(M.row_ts(c)), M.wait_reason(c)) + ((("__btn__", "즉시매수", (lambda _=False, code=str(c.get("code", "")): self.buy_now_requested.emit(code))),) if gmo else ()) for c in st.pending]
        self.body.addWidget(table(["종목", "구분", "시각", "상태 / 사유"] + (["즉시매수"] if gmo else []), rows, on_open=lambda i, pend=st.pending: self.detail_requested.emit(pend[i], self.m, self.title, "pending"))) if rows else self.body.addWidget(label("대기 중인 주문이 없습니다.", 10, muted=True))
        ex = sorted(st.executions, key=M.row_ts, reverse=True)[:300]; self.body.addWidget(heading(f"체결 이력 {len(st.executions)}건", T.MUTED))
        rows = [(M.kst_text(M.row_ts(r)), M.name_of(r, self.m), (M.trade_side(r), T.PROFIT if M.trade_side(r) == "매수" else T.LOSS if M.trade_side(r) == "매도" else None), M.price(M.num(r, "price", "fill_price", "avg_price")), (M.signed_won(M.exec_profit(r)) if M.finite(M.exec_profit(r)) else "—", T.tone(M.exec_profit(r), M.finite(M.exec_profit(r))))) for r in ex]
        self.body.addWidget(table(["시각", "종목", "구분", "체결가", "손익"], rows, ["l", "l", "l", "r", "r"], on_open=lambda i, exs=ex: self.detail_requested.emit(exs[i], self.m, self.title, "execution"))) if rows else self.body.addWidget(label("체결 이력이 없습니다.", 10, muted=True))

class HoldingsPage(Page):
    sell_requested = QtCore.Signal(object, str, str); detail_requested = QtCore.Signal(object, str, str, str)
    def __init__(self):
        super().__init__(); top, tl = card(QtWidgets.QHBoxLayout, margins=(18, 10, 18, 10)); self.donut = Donut(size=120); tl.addWidget(self.donut); self.legend = QtWidgets.QVBoxLayout(); tl.addLayout(self.legend, 1); self.col.addWidget(top); self.body = QtWidgets.QVBoxLayout(); self.col.addLayout(self.body); self.col.addStretch(1); self._sig = None
    def update_data(self, d):
        rec = d.get("records") or {}; snap = d.get("snapshot") or {}
        live_rev = str((snap.get("stock_quote_live_v086") or {}).get("revision", "")) if isinstance(snap.get("stock_quote_live_v086"), dict) else ""
        key = (id(rec), live_rev)
        if key == getattr(self, "_last_key", None): return
        self._last_key = key
        groups = []
        for m in ("stock", "coin"):
            for s, title in M.dashboard_list(m):
                st = M.calc_stats(rec, m, s)
                if st.positions: groups.append((m, s, title, st))
        sig = tuple((m, s, len(st.positions), tuple(round(M.pos_pnl(p)) if M.finite(M.pos_pnl(p)) else 0 for p in st.positions)) for m, s, _, st in groups)
        if sig == self._sig: return
        first = self._sig is None; self._sig = sig
        pal = ["#82a5ff", "#3fdeb0", "#f5c36c", "#b096ff", "#ff7b8f", "#6fd3ff", "#e6a4ff"]; slices = [(t, pal[i % len(pal)], len(st.positions)) for i, (_, _, t, st) in enumerate(groups)]
        self.setUpdatesEnabled(False)
        try:
            self.donut.set(slices, animate=first)
            clear_layout(self.legend)
            for t, c, n in slices: self.legend.addWidget(label(f"● {t}  {n}건", 10.5, color=c))
            if not slices: self.legend.addWidget(label("보유 중인 종목이 없습니다.", 10.5, muted=True))
            clear_layout(self.body)
            for i, (m, s, title, st) in enumerate(groups):
                self.body.addWidget(heading(f"{title} · {len(st.positions)}건", pal[i % len(pal)])); fl = Flow(400); fl.set_items([position_card(p, m, s, pal[i % len(pal)], self.sell_requested.emit, lambda p_, m_, s_, t=title: self.detail_requested.emit(p_, m_, t, "position")) for p in st.positions]); self.body.addWidget(fl)
        finally:
            self.setUpdatesEnabled(True)

class TradesPage(Page):
    detail_requested = QtCore.Signal(object, str, str, str)
    def __init__(self): super().__init__(); self.body = QtWidgets.QVBoxLayout(); self.col.addLayout(self.body); self.col.addStretch(1); self._sig = None
    def update_data(self, d):
        rec = d.get("records") or {}; rows = []
        for m in ("stock", "coin"):
            for s, title in M.dashboard_list(m):
                for r in M.calc_stats(rec, m, s).executions: rows.append((M.row_ts(r), title, m, r))
        rows.sort(key=lambda x: x[0], reverse=True); sig = len(rows)
        if sig == self._sig: return
        self._sig = sig
        clear_layout(self.body)
        self.body.addWidget(heading(f"전체 체결 이력 {len(rows)}건 (최근 500건 표시)", T.MUTED))
        data = [(M.kst_text(ts), t, M.name_of(r, m), (M.trade_side(r), T.PROFIT if M.trade_side(r) == "매수" else T.LOSS if M.trade_side(r) == "매도" else None), M.price(M.num(r, "price", "fill_price", "avg_price")), (M.signed_won(M.exec_profit(r)) if M.finite(M.exec_profit(r)) else "—", T.tone(M.exec_profit(r), M.finite(M.exec_profit(r))))) for ts, t, m, r in rows[:500]]
        self.body.addWidget(table(["시각", "전략", "종목", "구분", "체결가", "손익"], data, ["l", "l", "l", "l", "r", "r"], on_open=lambda i, rs=rows[:500]: self.detail_requested.emit(rs[i][3], rs[i][2], rs[i][1], "execution"))) if data else self.body.addWidget(label("체결 이력이 없습니다.", 10.5, muted=True))

class CalendarGrid(QtWidgets.QWidget):
    """APK-parity interactive month calendar (7-col) or year 12-month grid (4x3) with click selection."""
    day_clicked = QtCore.Signal(object)    # datetime.date
    month_clicked = QtCore.Signal(int, int) # (year, month)
    def __init__(self):
        super().__init__(); self.year = self.month = 0; self.days = {}; self.months = {}; self.year_mode = False; self.selected = None
        self._rects = []; self.setMinimumHeight(340); self.setCursor(QtCore.Qt.PointingHandCursor)
    def set(self, year, month, days, months=None, year_mode=False, selected=None):
        self.year, self.month, self.days = year, month, (days or {})
        self.months = months if months is not None else M.monthly(self.days)
        self.year_mode = bool(year_mode); self.selected = selected
        self.setMinimumHeight(280 if self.year_mode else 356)
        self.update()
    def mousePressEvent(self, e):
        pos = e.position() if hasattr(e, "position") else e.localPos()
        for rect, payload in self._rects:
            if rect.contains(pos):
                if self.year_mode:
                    self.month_clicked.emit(payload[0], payload[1])
                else:
                    self.selected = payload; self.update(); self.day_clicked.emit(payload)
                return
    def paintEvent(self, e):
        import calendar, datetime
        self._rects = []
        if not self.year: return
        p = QtGui.QPainter(self); p.setRenderHint(QtGui.QPainter.Antialiasing); w, h = self.width(), self.height()
        today = datetime.datetime.now(M.KST).date()
        if self.year_mode:
            cw, rh = w / 3.0, h / 4.0
            for idx in range(12):
                r, c = divmod(idx, 3); mo = idx + 1
                rect = QtCore.QRectF(c * cw + 4, r * rh + 4, cw - 8, rh - 8)
                self._rects.append((rect, (self.year, mo)))
                v = self.months.get((self.year, mo)); is_cur = (today.year == self.year and today.month == mo)
                col = QtGui.QColor(T.MUTED if not v else (T.PROFIT if v[0] > 0 else T.LOSS if v[0] < 0 else T.TEXT))
                bg = QtGui.QColor(col); bg.setAlpha(40 if v else 10)
                p.setPen(QtGui.QPen(QtGui.QColor("#7fb4ff") if is_cur else T.qc(T.LINE), 1.8 if is_cur else 1.0))
                p.setBrush(bg); p.drawRoundedRect(rect, 10, 10)
                p.setPen(T.qc(T.TEXT if is_cur else T.MUTED)); p.setFont(T.app_font(9.5, True))
                p.drawText(rect.adjusted(10, 6, -6, 0), QtCore.Qt.AlignTop | QtCore.Qt.AlignLeft, f"{mo}월")
                if v:
                    p.setPen(col); p.setFont(T.app_font(12, True))
                    p.drawText(rect.adjusted(4, 14, -4, -10), QtCore.Qt.AlignCenter, M.compact_won(v[0]) + "원")
                    p.setPen(T.qc(T.MUTED)); p.setFont(T.app_font(8))
                    p.drawText(rect.adjusted(6, 0, -8, -5), QtCore.Qt.AlignBottom | QtCore.Qt.AlignRight, f"{v[1]}건 · 승{v[2]}/패{v[3]}")
                else:
                    p.setPen(T.qc(T.MUTED)); p.setFont(T.app_font(9))
                    p.drawText(rect.adjusted(0, 10, 0, 0), QtCore.Qt.AlignCenter, "—")
            return
        cw = w / 7.0; weeks = calendar.Calendar(6).monthdayscalendar(self.year, self.month); rh = (h - 26) / max(1, len(weeks))
        p.setFont(T.app_font(9, True))
        for i, n in enumerate(["일", "월", "화", "수", "목", "금", "토"]):
            p.setPen(QtGui.QColor("#ff8595" if i == 0 else "#7fb4ff" if i == 6 else T.MUTED))
            p.drawText(QtCore.QRectF(i * cw, 0, cw, 22), QtCore.Qt.AlignCenter, n)
        for r, wk in enumerate(weeks):
            for c, day in enumerate(wk):
                if not day: continue
                d_obj = datetime.date(self.year, self.month, day)
                rect = QtCore.QRectF(c * cw + 3, 26 + r * rh + 3, cw - 6, rh - 6)
                self._rects.append((rect, d_obj))
                v = self.days.get(d_obj); is_today = (d_obj == today); is_sel = (d_obj == self.selected)
                col = QtGui.QColor(T.MUTED if not v else (T.PROFIT if v[0] > 0 else T.LOSS if v[0] < 0 else T.TEXT))
                bg = QtGui.QColor(col); bg.setAlpha(46 if v else 10)
                border_col = QtGui.QColor("#7fb4ff") if is_sel else (QtGui.QColor(T.PROFIT) if is_today else T.qc(T.LINE))
                p.setPen(QtGui.QPen(border_col, 2.0 if (is_sel or is_today) else 1.0))
                p.setBrush(bg); p.drawRoundedRect(rect, 9, 9)
                p.setPen(QtGui.QColor("#ff8595" if c == 0 else "#7fb4ff" if c == 6 else T.TEXT if is_today else T.MUTED))
                p.setFont(T.app_font(8.5, is_today or is_sel))
                p.drawText(rect.adjusted(7, 4, 0, 0), QtCore.Qt.AlignTop | QtCore.Qt.AlignLeft, str(day))
                if v:
                    p.setPen(col); p.setFont(T.app_font(10.5, True))
                    p.drawText(rect.adjusted(2, 10, -2, -6), QtCore.Qt.AlignCenter, M.compact_won(v[0]) + "원")
                    p.setPen(T.qc(T.MUTED)); p.setFont(T.app_font(7.8))
                    p.drawText(rect.adjusted(0, 0, -6, -4), QtCore.Qt.AlignBottom | QtCore.Qt.AlignRight, f"{v[1]}건")

class DailyPage(Page):
    """일별수익 (APK renderDailyProfit parity): scope/strategy filters, monthly calendar & 12-month grid, summary card, cumulative trend Spark, weekday table."""
    def __init__(self):
        super().__init__(); self.cur = None; self.days = {}; self.months = []; self.scope = "all"; self.strategy = "all"; self.year_mode = False; self._rec = None; self._sig = None
        self.col.addWidget(label("일별 수익현황", 15, bold=True))
        srow = QtWidgets.QHBoxLayout(); srow.setSpacing(6); self._scope_btns = {}
        for k, t in (("all", "전체"), ("stock", "주식"), ("coin", "코인")):
            b = QtWidgets.QPushButton(t); b.setCheckable(True); b.setCursor(QtCore.Qt.PointingHandCursor)
            b.setStyleSheet(f"QPushButton{{background:{T.SURFACE_HIGH};border:1px solid {T.LINE};border-radius:12px;padding:4px 14px;color:{T.MUTED};}}QPushButton:checked{{background:#19352d;border-color:{T.PROFIT};color:{T.TEXT};font-weight:bold;}}")
            b.clicked.connect(lambda _=False, kk=k: self._set_scope(kk)); srow.addWidget(b); self._scope_btns[k] = b
        self._scope_btns["all"].setChecked(True); srow.addStretch(1); self.col.addLayout(srow)
        self._strat_row = QtWidgets.QHBoxLayout(); self._strat_row.setSpacing(6); self._strat_wrap = QtWidgets.QWidget(); self._strat_wrap.setLayout(self._strat_row); self._strat_wrap.hide(); self.col.addWidget(self._strat_wrap)
        nav = QtWidgets.QHBoxLayout(); self.prev = QtWidgets.QPushButton("◀"); self.nextb = QtWidgets.QPushButton("▶"); self.mt = label("", 14, bold=True, align=QtCore.Qt.AlignCenter); self.mode_btn = QtWidgets.QPushButton("월별")
        for b in (self.prev, self.nextb, self.mode_btn):
            b.setCursor(QtCore.Qt.PointingHandCursor); b.setStyleSheet(f"QPushButton{{background:{T.SURFACE_HIGH};border:1px solid {T.LINE};border-radius:8px;padding:5px 12px;}}QPushButton:hover{{background:#1c222c;}}")
        self.prev.setFixedWidth(46); self.nextb.setFixedWidth(46); self.mode_btn.setFixedWidth(68)
        self.prev.clicked.connect(lambda _=False: self._shift(-1)); self.nextb.clicked.connect(lambda _=False: self._shift(1)); self.mode_btn.clicked.connect(lambda _=False: self._toggle_mode())
        nav.addWidget(self.prev); nav.addWidget(self.mt, 1); nav.addWidget(self.nextb); nav.addWidget(self.mode_btn); self.col.addLayout(nav)
        sc, scl = card(margins=(14, 10, 14, 10), spacing=2); self.sum_total = label("월 합계  0원", 16, bold=True); self.summary = label("", 9.8, muted=True); scl.addWidget(self.sum_total); scl.addWidget(self.summary); self.col.addWidget(sc)
        c, cl = card(margins=(10, 10, 10, 10), spacing=6); self.cal = CalendarGrid(); cl.addWidget(self.cal)
        self.day_note = label("날짜를 클릭하면 해당 일자의 상세 손익이 표시됩니다.", 9.2, muted=True); cl.addWidget(self.day_note); self.col.addWidget(c)
        self.cal.day_clicked.connect(self._on_day_click); self.cal.month_clicked.connect(self._on_month_click)
        tc, tl = card(margins=(14, 8, 14, 8), spacing=4); self.spark_lbl = label("선택 기간 누적 실현손익 추세", 9.5, muted=True); tl.addWidget(self.spark_lbl); self.spark = Spark(90); tl.addWidget(self.spark); self.col.addWidget(tc)
        self.body = QtWidgets.QVBoxLayout(); self.col.addLayout(self.body); self.col.addStretch(1)
    def _set_scope(self, k):
        self.scope = k; self.strategy = "all"
        for kk, b in self._scope_btns.items(): b.setChecked(kk == k)
        clear_layout(self._strat_row)
        if k in ("stock", "coin"):
            opts = [("all", "전체")] + list(M.dashboard_list(k))
            for sk, title in opts:
                b = QtWidgets.QPushButton(title); b.setCheckable(True); b.setChecked(sk == "all"); b.setCursor(QtCore.Qt.PointingHandCursor)
                b.setStyleSheet(f"QPushButton{{background:{T.SURFACE_HIGH};border:1px solid {T.LINE};border-radius:10px;padding:3px 11px;color:{T.MUTED};font-size:11px;}}QPushButton:checked{{background:#1b2c3f;border-color:#7fb4ff;color:{T.TEXT};font-weight:bold;}}")
                b.clicked.connect(lambda _=False, ss=sk: self._set_strategy(ss)); self._strat_row.addWidget(b)
            self._strat_row.addStretch(1); self._strat_wrap.show()
        else:
            self._strat_wrap.hide()
        self._sig = None; self._rebuild()
    def _set_strategy(self, sk):
        self.strategy = sk
        for i in range(self._strat_row.count()):
            w = self._strat_row.itemAt(i).widget()
            if isinstance(w, QtWidgets.QPushButton):
                want = ("전체" if sk == "all" else dict(M.dashboard_list(self.scope)).get(sk, ""))
                w.setChecked(w.text() == want)
        self._sig = None; self._rebuild()
    def _toggle_mode(self):
        self.year_mode = not self.year_mode; self.mode_btn.setText("일별" if self.year_mode else "월별"); self._paint()
    def _shift(self, d):
        if not self.cur: return
        y, m = self.cur
        if self.year_mode: self.cur = (y + d, m)
        else:
            nm = m + d
            if nm < 1: y -= 1; nm = 12
            elif nm > 12: y += 1; nm = 1
            self.cur = (y, nm)
        self._paint()
    def _on_day_click(self, d_obj):
        v = self.days.get(d_obj)
        if not v:
            self.day_note.setText(f"{d_obj.month}/{d_obj.day}  확정 0원 · 매도 없음")
            self.day_note.setStyleSheet(f"color:{T.MUTED};background:transparent;")
        else:
            self.day_note.setText(f"{d_obj.month}/{d_obj.day}  확정 {M.signed_won(v[0])} · 매도 {v[1]}건 (이익 {v[2]} · 손실 {v[3]})")
            self.day_note.setStyleSheet(f"color:{T.tone(v[0])};background:transparent;font-weight:bold;")
    def _on_month_click(self, y, m):
        self.cur = (y, m); self.year_mode = False; self.mode_btn.setText("월별"); self._paint()
    def _paint(self):
        import calendar, datetime
        today = datetime.datetime.now(M.KST).date()
        if not self.cur: self.cur = (today.year, today.month)
        y, m = self.cur; mo_map = M.monthly(self.days)
        self.mt.setText(f"{y}년" if self.year_mode else f"{y}년 {m}월")
        self.cal.set(y, m, self.days, months=mo_map, year_mode=self.year_mode)
        if self.year_mode:
            s_sum = sum(v[0] for (yy, _), v in mo_map.items() if yy == y)
            s_cnt = sum(v[1] for (yy, _), v in mo_map.items() if yy == y)
            s_win = sum(v[2] for (yy, _), v in mo_map.items() if yy == y)
            s_los = sum(v[3] for (yy, _), v in mo_map.items() if yy == y)
            p_days = sum(1 for k, v in self.days.items() if k.year == y and v[0] > 0)
            l_days = sum(1 for k, v in self.days.items() if k.year == y and v[0] < 0)
            self.sum_total.setText(f"연 합계  {M.signed_won(s_sum)}"); self.sum_total.setStyleSheet(f"color:{T.tone(s_sum)};background:transparent;")
            self.summary.setText(f"수익일 {p_days} · 손실일 {l_days} · 매도 {s_cnt}건 (이익 {s_win} · 손실 {s_los})")
            vals, tss, acc = [], [], 0.0
            for mm in range(1, 13):
                if (y, mm) > (today.year, today.month): break
                acc += mo_map.get((y, mm), [0.0])[0]; vals.append(acc)
                tss.append(int(datetime.datetime(y, mm, 1, tzinfo=M.KST).timestamp() * 1000))
            self.spark_lbl.setText(f"{y}년 월별 누적 실현손익 추세"); self.spark.set(vals, animate=False, timestamps=tss)
        else:
            mo = mo_map.get((y, m), [0.0, 0, 0, 0])
            p_days = sum(1 for k, v in self.days.items() if k.year == y and k.month == m and v[0] > 0)
            l_days = sum(1 for k, v in self.days.items() if k.year == y and k.month == m and v[0] < 0)
            self.sum_total.setText(f"월 합계  {M.signed_won(mo[0])}"); self.sum_total.setStyleSheet(f"color:{T.tone(mo[0])};background:transparent;")
            self.summary.setText(f"수익일 {p_days} · 손실일 {l_days} · 매도 {mo[1]}건 (이익 {mo[2]} · 손실 {mo[3]})")
            last_d = today.day if (y, m) == (today.year, today.month) else (0 if (y, m) > (today.year, today.month) else calendar.monthrange(y, m)[1])
            vals, tss, acc = [], [], 0.0
            for dd in range(1, last_d + 1):
                acc += self.days.get(datetime.date(y, m, dd), [0.0])[0]; vals.append(acc)
                tss.append(int(datetime.datetime(y, m, dd, tzinfo=M.KST).timestamp() * 1000))
            self.spark_lbl.setText(f"{y}년 {m}월 일별 누적 실현손익 추세"); self.spark.set(vals, animate=False, timestamps=tss)
    def _rebuild(self):
        rec = self._rec or {}
        days = {}; wk = [[0, 0, 0.0] for _ in range(7)]
        for m in ("stock", "coin"):
            if self.scope != "all" and self.scope != m: continue
            for s, _ in M.strategy_list(m):
                if M.is_short(s) and not (self.scope == "coin" and self.strategy == s): continue
                if self.scope != "all" and self.strategy != "all" and self.strategy != s: continue
                ex = M.calc_stats(rec, m, s).executions; M.daily_add(days, ex); M.weekday_add(wk, ex)
        sig = (self.scope, self.strategy, len(days), sum(v[1] for v in days.values()), round(sum(v[0] for v in days.values())))
        if sig == self._sig: return
        self._sig = sig; self.days = days; self.months = sorted({(k.year, k.month) for k in days})
        if self.cur is None or (self.months and self.cur not in self.months and self._rec is not None and not self.year_mode):
            import datetime
            today = datetime.datetime.now(M.KST).date()
            self.cur = self.months[-1] if self.months else (today.year, today.month)
        self._paint()
        clear_layout(self.body)
        self.body.addWidget(heading("요일별 수익 분포 (매수한 요일 기준)", T.STOCK))
        wc, wl = card(margins=(14, 12, 14, 12), spacing=8)
        tot = [sum(b[0] for b in wk), sum(b[1] for b in wk), sum(b[2] for b in wk)]
        max_abs = max([1.0] + [abs(b[1]) for b in wk])
        for i, b in enumerate(wk):
            row_w = QtWidgets.QWidget(); rl = QtWidgets.QHBoxLayout(row_w); rl.setContentsMargins(0, 2, 0, 2); rl.setSpacing(10)
            dl = label(M.WEEKDAYS[i], 10.5, bold=True); dl.setFixedWidth(28); rl.addWidget(dl)
            bar_w = PnlSplit(rows=("",)); bar_w.setFixedHeight(22); bar_w.set([b[1] if b[0] > 0 else float("nan")], max_abs, animate=False); rl.addWidget(bar_w, 1)
            cnt_l = label(f"{b[0]}건", 9.5, muted=True, align=QtCore.Qt.AlignRight); cnt_l.setFixedWidth(48); rl.addWidget(cnt_l)
            pct_s = f"{100.0 * b[1] / b[2]:+.2f}%" if b[2] > 0 else "—"
            pct_l = label(pct_s, 9.5, color=T.tone(b[1], b[0] > 0), bold=True, align=QtCore.Qt.AlignRight); pct_l.setFixedWidth(64); rl.addWidget(pct_l)
            wl.addWidget(row_w)
        sum_pct = f"{100.0 * tot[1] / tot[2]:+.2f}%" if tot[2] > 0 else "—"
        wl.addWidget(label(f"합계  {tot[0]}건  ·  {M.signed_won(tot[1])}  ({sum_pct})", 10.5, color=T.tone(tot[1], tot[0] > 0), bold=True))
        self.body.addWidget(wc)
    def update_data(self, d):
        rec = d.get("records") or {}
        if id(rec) == getattr(self, "_last_rec_id", None): return
        self._last_rec_id = id(rec); self._rec = rec; self._rebuild()

class ErrorsPage(Page):
    def __init__(self): super().__init__(); self.body = QtWidgets.QVBoxLayout(); self.col.addLayout(self.body); self.col.addStretch(1); self._sig = None
    def update_data(self, d):
        snap = d.get("snapshot") or {}; errs = list(snap.get("errors") or []); errs = [e for e in errs if isinstance(e, dict)][-300:][::-1]
        sig = (len(errs), d.get("error")); 
        if sig == self._sig: return
        self._sig = sig
        clear_layout(self.body)
        if d.get("error"): self.body.addWidget(label("화면 데이터 오류: " + d["error"], 10, color=T.LOSS))
        self.body.addWidget(heading(f"엔진 오류 기록 {len(errs)}건", T.LOSS))
        rows = [(str(e.get("at", ""))[:19].replace("T", " "), str(e.get("stage", "")), str(e.get("type", "")), str(e.get("message", ""))[:160]) for e in errs]
        self.body.addWidget(table(["시각", "단계", "종류", "내용"], rows)) if rows else self.body.addWidget(label("기록된 오류가 없습니다.", 10.5, muted=True))

class SettingsPage(Page):
    """Info + the ledger actions of the phone drawer (전체 원장 백업 / 원장 가져오기). Actions are delegated to the window (they stop/restart the engine)."""
    import_requested = QtCore.Signal(); backup_requested = QtCore.Signal(); open_folder_requested = QtCore.Signal(); change_root_requested = QtCore.Signal(); keys_requested = QtCore.Signal(); pause_requested = QtCore.Signal(); export_requested = QtCore.Signal(str)
    mirror_toggle_requested = QtCore.Signal(bool); mirror_folder_requested = QtCore.Signal(); mirror_interval_requested = QtCore.Signal(int); mirror_now_requested = QtCore.Signal(); mirror_open_requested = QtCore.Signal()
    def __init__(self):
        super().__init__(); c, cl = card(margins=(18, 14, 18, 14), spacing=8); self.col.addWidget(c); cl.addWidget(label("설정 · 관리", 13, bold=True)); self.info = label("", 10, muted=True); self.info.setTextInteractionFlags(QtCore.Qt.TextSelectableByMouse); cl.addWidget(self.info)
        row = QtWidgets.QHBoxLayout()
        for txt, sig in (("API 키 입력…", self.keys_requested), ("전략 운영 정지·재개…", self.pause_requested), ("원장 가져오기…", self.import_requested), ("전체 원장 백업…", self.backup_requested), ("데이터 폴더 변경…", self.change_root_requested), ("데이터 폴더 열기", self.open_folder_requested)):
            b = QtWidgets.QPushButton(txt); b.setProperty("class", "act"); b.setStyleSheet(f"QPushButton{{background:{T.SURFACE_HIGH};border:1px solid {T.LINE};border-radius:9px;padding:8px 16px;}}QPushButton:hover{{background:#1c222c;}}"); b.clicked.connect(sig); row.addWidget(b)
        row.addStretch(1); cl.addLayout(row); row2 = QtWidgets.QHBoxLayout()
        for txt, key in (("코인 오류 ZIP", "export_errors_coin"), ("주식 오류 ZIP", "export_errors_stock"), ("연구 자료 ZIP", "export_research")):
            b = QtWidgets.QPushButton(txt); b.setStyleSheet(f"QPushButton{{background:{T.SURFACE_HIGH};border:1px solid {T.LINE};border-radius:9px;padding:8px 16px;}}QPushButton:hover{{background:#1c222c;}}"); b.clicked.connect(lambda _=False, k=key: self.export_requested.emit(k)); row2.addWidget(b)
        row2.addStretch(1); cl.addLayout(row2); self.result = label("", 10, color=T.WAIT); self.result.setWordWrap(True); cl.addWidget(self.result)
        mc, ml = card(margins=(18, 12, 18, 12), spacing=8); self.col.addWidget(mc)
        ml.addWidget(label("실시간 로컬 저장 (추출 없이 바로 전달)", 12, bold=True))
        self.mirror_info = label("오류 이력은 실시간, 원장은 안전한 스냅샷(latest_ledger.zip)으로 지정 폴더에 자동 저장합니다.", 9.8, muted=True); self.mirror_info.setWordWrap(True); self.mirror_info.setTextInteractionFlags(QtCore.Qt.TextSelectableByMouse); ml.addWidget(self.mirror_info)
        mrow = QtWidgets.QHBoxLayout()
        self.mirror_chk = QtWidgets.QCheckBox("자동 저장 켜기"); self.mirror_chk.setChecked(True); self.mirror_chk.toggled.connect(self.mirror_toggle_requested); mrow.addWidget(self.mirror_chk)
        mrow.addWidget(label("원장 주기:", 9.5, muted=True))
        self.mirror_interval = QtWidgets.QComboBox(); [self.mirror_interval.addItem(f"{m}분", m) for m in (5, 15, 30, 60)]; self.mirror_interval.setCurrentIndex(1)
        self.mirror_interval.currentIndexChanged.connect(lambda i: self.mirror_interval_requested.emit(int(self.mirror_interval.itemData(i) or 15))); mrow.addWidget(self.mirror_interval)
        for txt, sig in (("저장 폴더 변경…", self.mirror_folder_requested), ("지금 갱신", self.mirror_now_requested), ("저장 폴더 열기", self.mirror_open_requested)):
            b = QtWidgets.QPushButton(txt); b.setStyleSheet(f"QPushButton{{background:{T.SURFACE_HIGH};border:1px solid {T.LINE};border-radius:9px;padding:6px 14px;}}QPushButton:hover{{background:#1c222c;}}"); b.clicked.connect(sig); mrow.addWidget(b)
        mrow.addStretch(1); ml.addLayout(mrow)
        n, nl = card(margins=(18, 12, 18, 12)); nl.addWidget(label("안전 상태", 12, bold=True)); nl.addWidget(label("PAPER(모의) 전용입니다. 실주문은 꺼져 있고 이 프로그램은 실주문을 보내지 않습니다. 증권사·거래소 API 키는 폰과 마찬가지로 이전하지 않고 다시 입력합니다.", 10, muted=True)); self.col.addWidget(n); self.col.addStretch(1)
    def set_info(self, text): self.info.setText(text)
    def set_result(self, text): self.result.setText(text)
    def set_mirror_status(self, st):
        if not isinstance(st, dict): return
        self.mirror_chk.blockSignals(True); self.mirror_chk.setChecked(bool(st.get("enabled", True))); self.mirror_chk.blockSignals(False)
        iv = int(st.get("interval_min", 15) or 15); idx = self.mirror_interval.findData(iv)
        if idx >= 0: self.mirror_interval.blockSignals(True); self.mirror_interval.setCurrentIndex(idx); self.mirror_interval.blockSignals(False)
        snap_txt = "아직 없음" if not st.get("last_snapshot_kst") else f"{st['last_snapshot_kst']} ({int(st.get('last_snapshot_bytes', 0)) // 1024:,} KB)"
        if st.get("last_snapshot_ok") is False and st.get("last_snapshot_error"): snap_txt += f" · 최근 실패: {st['last_snapshot_error']}"
        err_txt = f"{int(st.get('error_total', 0))}건" + (f" (최근 {st['last_error_kst']})" if st.get("last_error_kst") else "")
        self.mirror_info.setText(f"상태: {'켜짐' if st.get('enabled') else '꺼짐'} · 폴더: {st.get('folder', '')}\n오류 이력(errors_live.jsonl): {err_txt} · 최신 원장(latest_ledger.zip): {snap_txt}")
    def update_data(self, d): pass


class WaitingPage(Page):
    """매수대기 across strategies. R30: every waiting row says WHY it waits; a row that does nothing never stays silent."""
    buy_now_requested = QtCore.Signal(str)
    def __init__(self): super().__init__(); self.body = QtWidgets.QVBoxLayout(); self.col.addLayout(self.body); self.col.addStretch(1); self._sig = None
    def update_data(self, d):
        rec = d.get("records") or {}; rows = []
        for m in ("stock", "coin"):
            for s, title in M.dashboard_list(m):
                for c in M.calc_stats(rec, m, s).pending: rows.append((M.row_ts(c), m, s, title, c))
        rows.sort(key=lambda x: x[0], reverse=True); sig = tuple((m, s, str(c.get("code")), M.wait_reason(c)) for _, m, s, _, c in rows)
        if sig == self._sig: return
        self._sig = sig
        clear_layout(self.body)
        self.body.addWidget(heading(f"매수 대기 {len(rows)}건", T.WAIT))
        if not rows: self.body.addWidget(label("대기 중인 주문이 없습니다.", 10.5, muted=True)); return
        data = []
        for ts, m, s, title, c in rows:
            code = str(c.get("code", "")); gmo = (m, s) == ("stock", "gmo")
            data.append((title, M.name_of(c, m), M.frame_badge(c, s), M.kst_text(ts), M.wait_reason(c), ("__btn__", "즉시매수", (lambda _=False, cd=code: self.buy_now_requested.emit(cd))) if gmo else ""))
        self.body.addWidget(table(["전략", "종목", "구분", "시각", "상태 / 사유", ""], data))

class GaugeBar(QtWidgets.QWidget):
    """Market score -100..100 on a red-to-green track with a marker (MarketRegimeGraphicView, simplified)."""
    def __init__(self): super().__init__(); self.score = float("nan"); self.setFixedHeight(46)
    def set(self, v): self.score = v; self.update()
    def paintEvent(self, e):
        p = QtGui.QPainter(self); p.setRenderHint(QtGui.QPainter.Antialiasing); w = self.width() - 12; g = QtGui.QLinearGradient(6, 0, 6 + w, 0)
        for pos, col in ((0, T.LOSS), (.5, "#5a6475"), (1, T.PROFIT)): g.setColorAt(pos, QtGui.QColor(col))
        p.setPen(QtCore.Qt.NoPen); p.setBrush(g); p.drawRoundedRect(QtCore.QRectF(6, 16, w, 12), 6, 6)
        p.setPen(T.qc(T.MUTED)); p.setFont(T.app_font(8)); p.drawText(6, 12, "-100"); p.drawText(QtCore.QPointF(6 + w / 2 - 6, 12), "0"); p.drawText(QtCore.QPointF(6 + w - 24, 12), "100")
        if M.finite(self.score):
            x = 6 + w * (max(-100, min(100, self.score)) + 100) / 200; p.setBrush(QtGui.QColor(T.TEXT)); p.setPen(QtGui.QPen(QtGui.QColor("#000000"), 2)); p.drawEllipse(QtCore.QPointF(x, 22), 8, 8)

class MarketPage(Page):
    """시장 점수 (renderMarket / marketResearchPanel). Source: records.market_research.{stock,coin} (same tree the phone reads); band averages come from the engine's own bands."""
    def __init__(self):
        super().__init__(); self.panels = {}; row = QtWidgets.QHBoxLayout(); row.setSpacing(10); self.col.addLayout(row)
        for m, title in (("stock", "주식 시장"), ("coin", "코인 시장")):
            c, cl = card(margins=(14, 10, 14, 10)); cl.addWidget(label(title, 15, bold=True)); st = label("수집 대기", 10, color="#9fbfe1"); st.setWordWrap(True); cl.addWidget(st); sc = GlideLabel(26); cl.addWidget(sc)
            g = GaugeBar(); cl.addWidget(g); up = label("", 9, muted=True); cl.addWidget(up); body = QtWidgets.QVBoxLayout(); cl.addLayout(body); self.panels[m] = (st, sc, g, up, body); row.addWidget(c, 1)
        self.col.addStretch(1)
    def update_data(self, d):
        rec = (d.get("records") or {}).get("market_research") or {}
        for m, (st, sc, g, up, body) in self.panels.items():
            r = rec.get(m) or {}; score = M.num(r, "score"); st.setText(str(r.get("status") or "수집 대기")); sc.set(score, suffix="점", signed=False) if M.finite(score) else sc.set(float("nan")); g.set(score)
            asof = M.num(r, "asof"); up.setText("갱신 " + M.kst_text(int(asof * 1000)) if M.finite(asof) else "")
            clear_layout(body)
            facs = [f for f in (r.get("factors") or []) if isinstance(f, dict)]
            if facs:
                body.addWidget(label("점수 요인", 11, bold=True))
                for f in facs: body.addWidget(label(f"{f.get('name', '')}   값 {f.get('value', '—')}  ·  비중 {f.get('weight', '—')}  ·  기여 {f.get('impact', '—')}", 9.5, muted=True))
            bands = [b for b in (r.get("bands") or []) if isinstance(b, dict)]
            body.addWidget(label("시장점수 구간", 11, bold=True))
            rows = [((b.get("band", ""), T.PROFIT if b.get("band") == r.get("active_band") else None), (f"{b['avg_change_pp']:+.2f}%p" if isinstance(b.get("avg_change_pp"), (int, float)) else "—"), f"{(b.get('observed_minutes') or 0):.0f}분") for b in bands]
            if rows: body.addWidget(table(["시장점수", "구간 중 평균 변화", "관측시간"], rows, ["l", "r", "r"]))

class LinkPage(Page):
    """연결·시세 상태: engine feed health + link status (renderMarket link chips / Kiwoom feed diagnosis, read-only)."""
    def __init__(self): super().__init__(); self.body = QtWidgets.QVBoxLayout(); self.col.addLayout(self.body); self.col.addStretch(1); self._sig = None
    def update_data(self, d):
        snap = d.get("snapshot") or {}; rec = d.get("records") or {}; health = rec.get("market_feed_health_v004") or {}
        sig = (str(health)[:2000], str((snap.get("private_feeds") or {}))[:500], str(snap.get("stock"))[:200], str(snap.get("coin"))[:200])
        if sig == self._sig: return
        self._sig = sig
        clear_layout(self.body)
        def kv_card(title, data, accent):
            c, cl = card(margins=(14, 10, 14, 10), spacing=3); cl.addWidget(label(title, 12.5, bold=True)); self.body.addWidget(heading("", accent)) if False else None
            for k, v in (data or {}).items():
                if isinstance(v, (dict, list)): v = str(v)[:140]
                r = QtWidgets.QHBoxLayout(); r.addWidget(label(str(k), 9.5, muted=True)); r.addStretch(1); lv = label(str(v)[:140], 9.5); lv.setTextInteractionFlags(QtCore.Qt.TextSelectableByMouse); r.addWidget(lv); cl.addLayout(r)
            self.body.addWidget(c)
        kv_card("업비트 시세", health.get("coin"), T.COIN); kv_card("주식 시세", health.get("stock"), T.STOCK)
        kv_card("엔진 상태 · 주식", snap.get("stock"), T.STOCK); kv_card("엔진 상태 · 코인", snap.get("coin"), T.COIN); kv_card("개인 피드", {k: (v.get("connected") if isinstance(v, dict) else v) for k, v in (snap.get("private_feeds") or {}).items()}, T.MUTED)


class OperationPage(Page):
    """계좌 설정: per strategy / time frame seed (원) and max positions (renderOperation, saveOperationAll). The replaced strategies (기준봉 / 코인 마켓트렌드) are not shown."""
    save_requested = QtCore.Signal(dict)
    FRAMES = ["5m", "30m", "60m", "day"]; FR_KO = {"5m": "5분", "30m": "30분", "60m": "60분", "day": "일봉"}
    ROWS = {"stock": [("ma", "MA"), ("trend", "마켓트렌드"), ("close", "종가베팅"), ("gmo", "수급매매")], "coin": [("ma", "MA")]}
    def __init__(self):
        super().__init__(); self.settings = {}; self.edits = {}; self.body = QtWidgets.QVBoxLayout(); self.col.addLayout(self.body); self.col.addStretch(1); self._loaded = False; self.bridge = None
    def update_data(self, d):
        if self._loaded or not self.bridge: return
        s = self.bridge.operation_settings()
        if not s: return
        self._loaded = True; self.settings = s; self._build()
    def _build(self):
        clear_layout(self.body)
        self.edits = {}
        for m, mt in (("stock", "주식"), ("coin", "코인 · 업비트")):
            self.body.addWidget(heading(mt + " 계좌", T.STOCK if m == "stock" else T.COIN)); c, cl = card(margins=(14, 10, 14, 10)); g = QtWidgets.QGridLayout(); g.setHorizontalSpacing(10); cl.addLayout(g)
            for j, h in enumerate(("전략 / 시간봉", "시드 (원)", "최대 보유 (건)")): g.addWidget(label(h, 9.5, muted=True), 0, j)
            r = 1
            for sid, title in self.ROWS[m]:
                node = (self.settings.get(m) or {}).get(sid)
                if not isinstance(node, dict): continue                                    # a strategy the engine does not report is not shown
                if "frames" in node: items = [(f"{title} · {self.FR_KO[f]}", ("frames", f), node["frames"][f]) for f in self.FRAMES if isinstance(node["frames"].get(f), dict)]
                else: items = [(title, None, node)]
                for text, sub, vals in items:
                    g.addWidget(label(text, 10.5), r, 0); es = []
                    for j, key in enumerate(("seed", "max_positions")):
                        e = QtWidgets.QLineEdit(str(vals.get(key, ""))); e.setAlignment(QtCore.Qt.AlignRight); e.setValidator(QtGui.QIntValidator(0, 2_000_000_000)); e.setFixedWidth(150); g.addWidget(e, r, 1 + j); es.append(e)
                    self.edits[(m, sid, sub[1] if sub else None)] = es; r += 1
            g.setColumnStretch(0, 1); self.body.addWidget(c)
        row = QtWidgets.QHBoxLayout(); b = QtWidgets.QPushButton("계좌 설정 저장"); b.setStyleSheet(f"QPushButton{{background:#1a3d33;border:1px solid {T.PROFIT};border-radius:9px;padding:9px 22px;font-weight:bold;}}QPushButton:hover{{background:#21503f;}}"); b.clicked.connect(self._save); row.addStretch(1); row.addWidget(b); self.body.addLayout(row)
        self.result = label("", 10, color=T.WAIT); self.result.setWordWrap(True); self.body.addWidget(self.result)
    def _save(self):
        import copy
        s = copy.deepcopy(self.settings)
        try:
            for (m, sid, fr), (se, mp) in self.edits.items():
                node = s.setdefault(m, {}).setdefault(sid, {}); tgt = node.setdefault("frames", {}).setdefault(fr, {}) if fr else node
                tgt["seed"], tgt["max_positions"] = int(se.text()), int(mp.text())
        except ValueError: self.result.setText("시드와 최대 보유에는 정수를 입력하세요."); return
        self.save_requested.emit(s)
    def show_result(self, res, settings):
        if res.get("ok"): self.settings = settings; self.result.setText("엔진 계좌설정 적용 완료")
        else: self.result.setText(f"적용 실패: {res.get('error', '')} {res.get('detail', '')}")


class AnalysisPage(Page):
    """분석 · 무엇을 바꾸면 손익이 나아지나 (renderAnalysisTab): per strategy suggestions + evidence tables. The virtual-short block is not shown (coin shorts are off the dashboard)."""
    TF = {"5m": "5분봉", "30m": "30분봉", "60m": "60분봉", "day": "일봉"}
    def __init__(self):
        super().__init__(); self.scope = "all"; row = QtWidgets.QHBoxLayout()
        self.chips = {}
        for k, t in (("all", "전체"), ("stock", "주식"), ("coin", "코인")):
            b = QtWidgets.QPushButton(t); b.setCheckable(True); b.setStyleSheet(f"QPushButton{{background:{T.SURFACE_HIGH};border:1px solid {T.LINE};border-radius:12px;padding:5px 16px;}}QPushButton:checked{{background:#1a3d33;border-color:{T.PROFIT};}}"); b.clicked.connect(lambda _=False, kk=k: self._set(kk)); row.addWidget(b); self.chips[k] = b
        self.chips["all"].setChecked(True); row.addStretch(1); self.col.addLayout(row); self.body = QtWidgets.QVBoxLayout(); self.col.addLayout(self.body); self.col.addStretch(1); self._data = None; self._sig = None
    def _set(self, k):
        self.scope = k
        for kk, b in self.chips.items(): b.setChecked(kk == k)
        self._sig = None
        if self._data: self.update_data(self._data)
    def update_data(self, d):
        from .. import analysis as A
        self._data = d; rec = d.get("records") or {}
        key = (self.scope, id(rec))
        if key == getattr(self, "_last_key", None): return
        self._last_key = key
        per = []; allt = []
        for m in ("stock", "coin"):
            if self.scope not in ("all", m): continue
            for s, title in M.dashboard_list(m):
                ts = A.trades(M.calc_stats(rec, m, s).executions); per.append((("주식 " if m == "stock" else "코인 ") + title, ts)); allt += ts
        sig = (self.scope, sum(len(t) for _, t in per), round(sum(t.pnl for t in allt)))
        if sig == self._sig: return
        self._sig = sig
        clear_layout(self.body)
        tot = A.analyse(allt); sum_all = sum(t.pnl for t in allt); c, cl = card(margins=(14, 8, 14, 8))
        cl.addWidget(label("끝난 거래 없음" if not tot.trades else f"끝난 거래 {tot.trades}건 · 승률 {tot.win_rate:.0f}% · 손익 {M.signed_won(sum_all)}", 12.5, bold=True))
        note = label("아래 금액은 \"그 변경이 과거에 있었다면 같은 거래의 손익이 얼마 달라졌나\"입니다. 같은 자료에서 찾은 규칙이라 앞으로의 성과를 보장하지 않습니다.", 9, muted=True); note.setWordWrap(True); cl.addWidget(note); self.body.addWidget(c)
        for name, ts in per:
            c, cl = card(margins=(12, 7, 12, 7), spacing=3); w = sum(t.win() for t in ts); sm = sum(t.pnl for t in ts)
            cl.addWidget(label(f"{name} · " + ("거래 없음" if not ts else f"{len(ts)}건 · 승률 {w * 100.0 / len(ts):.0f}% · 손익 {M.signed_won(sm)}"), 11, bold=True)); sg = A.suggestions(ts)
            if not sg: cl.addWidget(label(f"거래가 {A.MIN_N * 2}건 미만이라 세팅 변경을 제안할 수 없음" if len(ts) < A.MIN_N * 2 else "세팅을 바꿀 만큼 뚜렷하고 일관된 근거가 없음", 10, muted=True))
            for g in sg:
                if g.kind == "FRAME": what, how = self.TF.get(g.bucket, g.bucket) + " 매수 정지", "‘전략 운영’에서 이 시간봉 정지"
                elif g.kind == "HOUR": what, how = g.bucket + " 신규매수 제한", "앱에 시간대 제한 기능이 아직 없음(만들어야 함)"
                elif g.kind == "WEEKDAY": what, how = g.bucket + "요일 신규매수 제한", "앱에 요일 제한 기능이 아직 없음(만들어야 함)"
                elif g.kind == "SCORE": what, how = f"매수 시점 시장점수 {g.bucket} 구간 신규매수 제한", "앱에 시장점수 구간 제한 기능이 아직 없음(만들어야 함) · 점수는 매수 순간의 값입니다"
                elif g.kind == "BTC": what, how = g.bucket + " 코인 신규매수 제한", "앱에 BTC 연동 제한 기능이 아직 없음(만들어야 함)"
                else: what, how = f"손절을 {g.bucket}에 설정", "상한 추정: 중간에 -3%를 찍고 이익으로 끝난 거래는 체결 기록에 없어 실제 효과는 더 작을 수 있음"
                ln = label(f"▶ {what}  →  과거 손익 {M.signed_won(g.gain)}", 11, bold=True, color=T.PROFIT if g.consistent or g.kind == "STOP" else T.TEXT); cl.addWidget(ln)
                why = ("-3% 이하로 끝난 " if g.kind == "STOP" else "해당 ") + f"{g.n}건 합계 {M.signed_won(g.pnl_of_those)}" + ("" if g.kind == "STOP" else f" (승률 {g.win_rate:.0f}%)" + (" · 전반·후반 모두 손실" if g.consistent else " · 전반·후반 중 한쪽은 손실 아님(참고만)"))
                dl = label(why + "\n" + how, 9.5, muted=True); dl.setWordWrap(True); cl.addWidget(dl)
            self.body.addWidget(c)
        def tbl(title, buckets):
            self.body.addWidget(heading(title, T.MUTED)); rows = [(b.label, f"{b.n}건", f"{b.win_rate():.0f}%" if b.n else "—", f"{b.avg_pct():+.2f}%" if b.pct_n else "—", f"{b.big_losses}건") for b in buckets.values()]
            self.body.addWidget(table(["구분", "거래", "승률", "평균 수익률", "-3% 이하 손실"], rows, ["l", "r", "r", "r", "r"]))
        tbl("근거 · 매수 시간대별 (한국시간)", tot.by_hour); tbl("근거 · 시간봉별", tot.by_frame); tbl("근거 · 매수 시점 시장점수 구간별 (매수 순간의 점수 기준)", tot.by_buy_score); tbl("근거 · BTC 연동별 (코인)", tot.by_btc)
        cover = f"시장점수 기록: 매수 시점 {tot.with_buy_score}/{tot.trades}건 · 매도 시점 {tot.with_sell_score}건" + ("" if not M.finite(tot.avg_sell_minus_buy) else f" · 매수→매도 평균 점수 변화 {tot.avg_sell_minus_buy:+.1f}") + " · 기록이 없는 거래(점수 기록 1시간 이상 공백·장외)는 이 표에서 빠집니다. BTC 연동은 0.10.0 이후 기록된 코인만 들어갑니다."
        cv = label(cover, 9, muted=True); cv.setWordWrap(True); self.body.addWidget(cv)
