"""Screens. Same information and visual language as the phone; layout adapts to the window width (14-inch laptop first)."""
from PySide6 import QtCore, QtGui, QtWidgets
from . import theme as T
from .motion import Tween, decelerate
from .widgets import label, card, Pill, GlideLabel, PnlSplit, Donut, Spark, PriceLadder, fade_in
from .. import model as M, edition
from .. import news_view as NV
from .news_tier_bar import TierFilterBar
from .rolling import roll_remembered
from .group_board import GroupBoard, GroupBlock
from .slide_drawer import SlideDrawer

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

def style_fold_button(b, folded, acc):
    b.setText("펼치기  ▾" if folded else "접기  ▴")
    if folded: b.setStyleSheet(f"QPushButton{{color:#b0bed0;background:#0c1016;border:1px solid {acc};border-radius:12px;padding:0 12px;font-weight:bold;font-size:11px;}}")
    else: b.setStyleSheet(f"QPushButton{{color:#080c12;background:{acc};border:1px solid {acc};border-radius:12px;padding:0 12px;font-weight:bold;font-size:11px;}}")

def fold_button(folded, acc):
    b = QtWidgets.QPushButton(); b.setCursor(QtCore.Qt.PointingHandCursor); b.setFixedHeight(26); style_fold_button(b, folded, acc); return b

def fold_all_button(slot, text="모두 접기  ▴"):
    """0.3.42 (owner 12-21): every screen with folding sections has one button for all of them."""
    b = QtWidgets.QPushButton(text); b.setCursor(QtCore.Qt.PointingHandCursor); b.setFixedHeight(28); b.setObjectName("foldall")
    b.setStyleSheet(f"QPushButton{{color:{T.TEXT};background:{T.SURFACE_HIGH};border:1px solid #3a4b66;border-radius:12px;padding:0 14px;font-weight:bold;font-size:11px;}}QPushButton:hover{{background:#1c2738;}}")
    b.clicked.connect(lambda _=False: slot()); return b

class CountChips(QtWidgets.QWidget):
    """0.3.33 (owner 12-18): 보유 / 매도 / 매수대기 / 승률 as four separate boxes, each with its own colour, instead of one line of text."""
    KINDS = (("held", "보유", "#7fb4ff", "#0e1826", "#22406a"), ("closed", "매도", "#c9d4e2", "#121821", "#2a3646"),
             ("pending", "매수대기", "#f5c36c", "#1f1a0e", "#59471d"), ("win", "승률", "#4fd1a1", "#0d2019", "#1f5440"))
    def __init__(self):
        super().__init__(); h = QtWidgets.QHBoxLayout(self); h.setContentsMargins(0, 2, 0, 0); h.setSpacing(5); self.vals = {}; self.last = {}
        for key, name, col, bg, bd in self.KINDS:
            box = QtWidgets.QFrame(); box.setStyleSheet(f"QFrame{{background:{bg};border:1px solid {bd};border-radius:7px;}}")
            bl = QtWidgets.QVBoxLayout(box); bl.setContentsMargins(7, 3, 7, 3); bl.setSpacing(0)
            k = label(name, 7.8, muted=True); k.setStyleSheet("border:none;background:transparent;"); bl.addWidget(k)
            v = label("—", 10.2, color=col, bold=True); v.setStyleSheet(f"border:none;background:transparent;color:{col};"); bl.addWidget(v)
            self.vals[key] = v; h.addWidget(box, 1)
    def set(self, held, closed, pending, win):
        for key, text, value in (("held", f"{int(held)}건", held), ("closed", f"{int(closed)}건", closed), ("pending", f"{int(pending)}건", pending), ("win", f"{win:.0f}%" if M.finite(win) else "—", win)):
            box = self.vals[key]; old = self.last.get(key); self.last[key] = value
            if old is not None and M.finite(value) and M.finite(old) and box.text() != text: box.roll_to(text, value >= old)
            else: box.setText(text)

class Tile(QtWidgets.QFrame):
    """One strategy result tile: title, big total, 확정/보유 bars, win rate and counts as a slim strip (R29: counts smaller than the result)."""
    clicked = QtCore.Signal(str, str)
    def __init__(self, m, s, title, accent):
        super().__init__(); self.m, self.s = m, s; self.setObjectName("card"); self.setCursor(QtCore.Qt.PointingHandCursor); lay = QtWidgets.QVBoxLayout(self); lay.setContentsMargins(14, 10, 14, 10); lay.setSpacing(4)
        top = QtWidgets.QHBoxLayout(); bar = QtWidgets.QFrame(); bar.setFixedSize(4, 16); bar.setStyleSheet(f"background:{accent};border-radius:2px;"); top.addWidget(bar); top.addWidget(label(title, 11.5, bold=True)); top.addStretch(1)
        self.err = label("원장 조회 오류", 8.5, color=T.LOSS); self.err.hide(); top.addWidget(self.err); lay.addLayout(top)
        self.total = GlideLabel(20); lay.addWidget(self.total); self.split = PnlSplit(); self.split.setMinimumHeight(52); lay.addWidget(self.split)
        self.chips = CountChips(); lay.addWidget(self.chips)
        self.strip = label("", 8.6, color="#f5c36c"); self.strip.hide(); lay.addWidget(self.strip)
    def mousePressEvent(self, e): self.clicked.emit(self.m, self.s)
    def set(self, st, scale, vault=float("nan")):
        self.total.set(st.total); real = st.realized - vault if M.finite(vault) and M.finite(st.realized) else st.realized
        self.split.set([real, st.unrealized], scale); self.err.setVisible(st.source_error)
        self.chips.set(st.held, st.closed, len(st.pending or []), st.win)
        self.strip.setVisible(M.finite(vault)); self.strip.setText(f"금고 {M.won(vault)}" if M.finite(vault) else "")

class RatioBar(QtWidgets.QWidget):
    """Sleek two-tone horizontal proportion bar with smooth Tween fill animation (R38: visual shapes instead of plain text)."""
    def __init__(self, left_col=T.PROFIT, right_col=T.LOSS):
        super().__init__(); self.lc, self.rc = left_col, right_col; self.lv = self.rv = 0.0; self.lt = self.rt = ""; self.title = ""
        self._progress = 1.0; self._sig = None; self._tw = Tween(self); self.setFixedHeight(32)
    def set(self, title, left_val, right_val, left_text, right_text, animate=True):
        lv, rv = float(left_val or 0), float(right_val or 0)
        sig = (title, round(lv, 2), round(rv, 2), str(left_text), str(right_text))
        if sig == self._sig: return
        self._sig = sig; self.title, self.lv, self.rv, self.lt, self.rt = title, lv, rv, str(left_text), str(right_text)
        if animate and (lv > 0 or rv > 0):
            self._progress = 0.0; self.update()
            self._tw.start(520, decelerate(1.6), lambda p: (setattr(self, "_progress", p), self.update()))
        else:
            self._tw.stop(); self._progress = 1.0; self.update()
    def paintEvent(self, e):
        p = QtGui.QPainter(self); p.setRenderHint(QtGui.QPainter.Antialiasing); w = self.width()
        p.setFont(T.app_font(8.5, True)); p.setPen(T.qc(T.MUTED)); p.drawText(0, 11, self.title)
        p.setPen(QtGui.QColor(self.lc)); p.drawText(QtCore.QRectF(0, 0, w, 13), QtCore.Qt.AlignRight, f"{self.lt}  /  {self.rt}")
        y, bh = 18, 9; tot = self.lv + self.rv
        p.setPen(QtCore.Qt.NoPen); p.setBrush(QtGui.QColor("#141b26")); p.drawRoundedRect(QtCore.QRectF(0, y, w, bh), 4.5, 4.5)
        if tot > 0:
            eff_w = w * max(0.0, min(1.0, self._progress))
            lw = max(6.0 if self.lv > 0 else 0.0, eff_w * (self.lv / tot))
            if self.rv > 0 and lw > eff_w - 6.0: lw = max(0.0, eff_w - 6.0)
            if lw > 0.5: p.setBrush(QtGui.QColor(self.lc)); p.drawRoundedRect(QtCore.QRectF(0, y, lw, bh), 4.5, 4.5)
            rw = eff_w - lw - (2.0 if lw > 0 and self.rv > 0 else 0.0)
            if self.rv > 0 and rw > 0.5: p.setBrush(QtGui.QColor(self.rc)); p.drawRoundedRect(QtCore.QRectF(w - rw, y, rw, bh), 4.5, 4.5)

class HomePage(Page):
    open_strategy = QtCore.Signal(str, str)
    def __init__(self):
        super().__init__(); hero, hl = card(margins=(18, 12, 18, 12), spacing=8); self.col.addWidget(hero)
        hrow = QtWidgets.QHBoxLayout(); hrow.setSpacing(16)
        tbox = QtWidgets.QVBoxLayout(); tbox.setSpacing(2)
        tbox.addWidget(label("총 손익", 8.8, muted=True))
        self.total = GlideLabel(28); tbox.addWidget(self.total)
        self.note = label("", 9, muted=True); tbox.addWidget(self.note)
        hrow.addLayout(tbox, 4)
        pills = QtWidgets.QHBoxLayout(); pills.setSpacing(8); self.p_real, self.p_hold, self.p_vault = Pill("확정"), Pill("보유"), Pill("금고")
        for p in (self.p_real, self.p_hold, self.p_vault): pills.addWidget(p, 1)
        hrow.addLayout(pills, 6); hl.addLayout(hrow)
        tc, tl = card(margins=(14, 8, 14, 8)); tl.addWidget(label("실현손익 추세", 9.5, muted=True)); self.spark = Spark(140); tl.addWidget(self.spark); self.col.addWidget(tc)
        self.groups = {}; self._folded = {"stock": False, "coin": False}; self._fold_btns = {}; self._summary_cards = {}
        tools = QtWidgets.QHBoxLayout(); tools.setContentsMargins(4, 0, 4, 0); tools.addStretch(1)
        self.all_btn = fold_all_button(self._toggle_all); tools.addWidget(self.all_btn); self.col.addLayout(tools)
        split_row = QtWidgets.QHBoxLayout(); split_row.setSpacing(14); split_row.setContentsMargins(0, 0, 0, 0)
        for m, title, acc in (("stock", "주식", T.STOCK), ("coin", "코인", T.COIN)):
            mcol = QtWidgets.QVBoxLayout(); mcol.setSpacing(8); mcol.setContentsMargins(0, 0, 0, 0)
            fb = QtWidgets.QPushButton("접기  ▴"); fb.setCursor(QtCore.Qt.PointingHandCursor); fb.setFixedHeight(26)
            fb.setStyleSheet(f"QPushButton{{color:#080c12;background:{acc};border:1px solid {acc};border-radius:12px;padding:0 12px;font-weight:bold;font-size:11px;}}")
            fb.clicked.connect(lambda _=False, mk=m, ac=acc: self._toggle_market(mk, ac))
            self._fold_btns[m] = fb
            mcol.addWidget(heading(title, acc, right=fb))
            sc, sl = card(margins=(14, 10, 14, 10), spacing=4)
            s_top = QtWidgets.QHBoxLayout()
            bar = QtWidgets.QFrame(); bar.setFixedSize(4, 16); bar.setStyleSheet(f"background:{acc};border-radius:2px;"); s_top.addWidget(bar)
            s_top.addWidget(label(f"{title} 전체 합산", 11.2, bold=True)); s_top.addStretch(1)
            s_tot = GlideLabel(18); s_top.addWidget(s_tot); sl.addLayout(s_top)
            s_split = PnlSplit(); s_split.setMinimumHeight(52); sl.addWidget(s_split)
            s_strip = CountChips(); sl.addWidget(s_strip)
            sc.hide(); mcol.addWidget(sc)
            self._summary_cards[m] = (sc, s_tot, s_split, s_strip)
            fl = Flow(240, gap=8); self.groups[m] = fl; mcol.addWidget(fl)
            mcol.addStretch(1)
            split_row.addLayout(mcol, 1)
        self.col.addLayout(split_row)
        self._rec = {}
        self.col.addWidget(heading("전략별 지갑 현황", "#7fb4ff"))
        self.wallet_flow = Flow(320, gap=10); self.col.addWidget(self.wallet_flow)
        self.col.addStretch(1); self._sig = None; self._wallet_sig = None; self._wallet_built = None
    def _toggle_market(self, m, acc):
        folded = not self._folded[m]; self._folded[m] = folded
        b = self._fold_btns[m]; b.setText("펼치기  ▾" if folded else "접기  ▴")
        if folded: b.setStyleSheet(f"QPushButton{{color:#b0bed0;background:#0c1016;border:1px solid {acc};border-radius:12px;padding:0 12px;font-weight:bold;font-size:11px;}}")
        else: b.setStyleSheet(f"QPushButton{{color:#080c12;background:{acc};border:1px solid {acc};border-radius:12px;padding:0 12px;font-weight:bold;font-size:11px;}}")
        self._summary_cards[m][0].setVisible(folded)
        self.groups[m].setVisible(not folded)
        self.all_btn.setText("모두 펼치기  ▾" if all(self._folded.values()) else "모두 접기  ▴")
    def _toggle_all(self):
        fold = not all(self._folded.values())
        for m, acc in (("stock", T.STOCK), ("coin", T.COIN)):
            if self._folded[m] != fold: self._toggle_market(m, acc)
    def _make_wallet_card(self, m, s, title, w):
        acc = T.STOCK if m == "stock" else T.COIN
        c, cl = card(margins=(14, 10, 14, 10), spacing=6)
        c.setCursor(QtCore.Qt.PointingHandCursor)
        c.mousePressEvent = lambda e, mk=m, sk=s: self.open_strategy.emit(mk, sk)
        top = QtWidgets.QHBoxLayout(); top.setSpacing(6)
        bar = QtWidgets.QFrame(); bar.setFixedSize(4, 15); bar.setStyleSheet(f"background:{acc};border-radius:2px;"); top.addWidget(bar)
        top.addWidget(label(title, 11.2, bold=True))
        if w.get("paused"):
            ctag = label("운용 정지", 8.2, color=T.WAIT, bold=True)
            ctag.setStyleSheet("color:#f5c36c;background:#261f10;border:1px solid #59471d;border-radius:7px;padding:1px 6px;")
        else:
            ctag = label("청산 전용" if w.get("wind_down") else "복리" if w["compound"] else "고정", 8.2, color=T.PROFIT if w["compound"] else "#9ab3d4", bold=True)
            ctag.setStyleSheet(f"color:{T.PROFIT if w['compound'] else '#9ab3d4'};background:{'#0f261e' if w['compound'] else '#141e2e'};border:1px solid {'#1f5440' if w['compound'] else '#263854'};border-radius:7px;padding:1px 6px;")
        top.addWidget(ctag); top.addStretch(1)
        rc = T.tone(w["roi"], M.finite(w["roi"]))
        rp = label("정지" if w.get("paused") else (M.signed_pct(w["roi"]) if M.finite(w["roi"]) else "—"), 9.8, color=T.MUTED if w.get("paused") else rc, bold=True)
        rp.setStyleSheet(f"color:{T.MUTED if w.get('paused') else rc};background:{T.qc(T.MUTED if w.get('paused') else rc, 30).name(QtGui.QColor.HexArgb)};border:1px solid {T.qc(T.MUTED if w.get('paused') else rc, 80).name(QtGui.QColor.HexArgb)};border-radius:8px;padding:1px 8px;")
        top.addWidget(rp); cl.addLayout(top); roll_remembered(rp, ("wallet", m, s, "roi"), w["roi"])
        values = {}
        rb = RatioBar("#4fa3ff", T.PROFIT)
        cv = w["cash"] if M.finite(w["cash"]) and w["cash"] > 0 else 0.0
        iv = w["invested"] if M.finite(w["invested"]) and w["invested"] > 0 else 0.0
        rb.set("현금 / 투자", cv, iv, f"현금 {M.won(cv) if M.finite(w['cash']) else '—'}", f"투자 {M.won(iv)}")
        cl.addWidget(rb)
        mrow = QtWidgets.QHBoxLayout(); mrow.setSpacing(6)
        cells = [("총 자산", M.won(w["equity"]) if M.finite(w["equity"]) else "—", T.TEXT),
                 ("운용 시드", "0원 (정지)" if w.get("paused") else (M.won(w["seed"]) if M.finite(w["seed"]) else "—"), T.MUTED if w.get("paused") else "#a8c1db")]
        if M.finite(w["vault"]): cells.append(("금고", M.won(w["vault"]), "#f5c36c"))
        else: cells.append(("보유", f"{w['held']}종목", "#7fb4ff"))
        for k, v, col in cells:
            pb = QtWidgets.QFrame(); pb.setStyleSheet("QFrame{background:#0b1018;border:1px solid #1c2636;border-radius:8px;}")
            pl = QtWidgets.QVBoxLayout(pb); pl.setContentsMargins(8, 4, 8, 4); pl.setSpacing(0)
            pl.addWidget(label(k, 8.0, muted=True)); vl = label(v, 9.6, color=col, bold=True); values[k] = vl; pl.addWidget(vl); mrow.addWidget(pb, 1)
            if k == "총 자산": roll_remembered(vl, ("wallet", m, s, "equity"), w["equity"])
        cl.addLayout(mrow)
        def update_wallet(w):
            paused = w.get("paused"); rc = T.MUTED if paused else T.tone(w["roi"], M.finite(w["roi"]))
            set_value(rp, ("wallet", m, s, "roi"), w["roi"], "정지" if paused else (M.signed_pct(w["roi"]) if M.finite(w["roi"]) else "—"), f"color:{rc};background:{T.qc(rc, 30).name(QtGui.QColor.HexArgb)};border:1px solid {T.qc(rc, 80).name(QtGui.QColor.HexArgb)};border-radius:8px;padding:1px 8px;")
            cv = w["cash"] if M.finite(w["cash"]) and w["cash"] > 0 else 0.0
            iv = w["invested"] if M.finite(w["invested"]) and w["invested"] > 0 else 0.0
            rb.set("현금 / 투자", cv, iv, f"현금 {M.won(cv) if M.finite(w['cash']) else '—'}", f"투자 {M.won(iv)}", animate=False)
            set_value(values["총 자산"], ("wallet", m, s, "equity"), w["equity"], M.won(w["equity"]) if M.finite(w["equity"]) else "—")
            values["운용 시드"].setText("0원 (정지)" if paused else (M.won(w["seed"]) if M.finite(w["seed"]) else "—"))
            if "금고" in values: values["금고"].setText(M.won(w["vault"]))
            else: values["보유"].setText(f"{w['held']}종목")
        c.update_wallet = update_wallet; return c
    def update_data(self, d):
        rec = d.get("records") or {}; snap = d.get("snapshot") or {}
        live_rev = str((snap.get("stock_quote_live_v086") or {}).get("revision", "")) if isinstance(snap.get("stock_quote_live_v086"), dict) else ""
        price_rev = str(d.get("price_rev") or "")
        key = (id(rec), live_rev, price_rev)
        if key == getattr(self, "_last_key", None): return
        self._last_key = key; self._rec = rec
        real = unreal = 0.0; kr = ku = n = 0; err = False; stats = {}
        vault = M.vault_total(rec); allexec = []
        for m in ("stock", "coin"):
            for s, title in M.dashboard_list(m, rec):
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
            self.spark.set(vals, animate=self._sig is None, timestamps=tss); self._sig = sig
        for m, fl in self.groups.items():
            mlist = M.dashboard_list(m, rec)
            if not fl.items or len(fl.items) != len(mlist):
                tiles = []
                for i, (s, title) in enumerate(mlist):
                    t = Tile(m, s, title, T.STOCK if m == "stock" else T.COIN); t.clicked.connect(self.open_strategy); tiles.append(t)
                fl.set_items(tiles)
            m_real = m_unreal = 0.0; m_kr = m_ku = m_held = m_closed = m_pending = 0; m_exec = []
            for t in fl.items:
                st = stats[(t.m, t.s)][1]
                t.set(st, scale, M.vault_of(rec, t.m, t.s))
                if M.finite(st.realized): m_real += st.realized; m_kr += 1
                if M.finite(st.unrealized): m_unreal += st.unrealized; m_ku += 1
                m_held += st.held; m_closed += st.closed; m_pending += len(st.pending or []); m_exec += [dict(r, position_id=f"{t.s}:{M.trade_key(r) or r.get('position_id') or r.get('position_uid') or r.get('pid') or id(r)}") for r in M.finished(st.executions, st.positions)]
            _, s_tot, s_split, s_strip = self._summary_cards[m]
            m_tot = (m_real + m_unreal) if (m_kr and m_ku) else (m_real if m_kr else float("nan"))
            m_real_disp = (m_real - vault) if (m == "coin" and M.finite(vault) and m_kr) else (m_real if m_kr else float("nan"))
            s_tot.set(m_tot)
            s_split.set([m_real_disp, m_unreal if m_ku else float("nan")], max(scale, abs(m_tot) if M.finite(m_tot) else 1.0), animate=False)
            s_strip.set(m_held, m_closed, m_pending, M.position_win_rate(m_exec))
        w_rows = []
        w_sig = []
        for m in ("stock", "coin"):
            for s, title in M.dashboard_list(m, rec):
                st = stats[(m, s)][1]; w = M.wallet_summary(rec, m, s, st)
                w_rows.append((m, s, title, w))
                w_sig.append((m, s, bool(w.get("paused")), round(w["seed"]) if M.finite(w["seed"]) else None, round(w["equity"]) if M.finite(w["equity"]) else None, round(w["cash"]) if M.finite(w["cash"]) else None, round(w["invested"])))
        w_sig_t = tuple(w_sig)
        w_built = tuple((m, s, t, bool(w.get("paused")), bool(w.get("compound")), M.finite(w["vault"])) for m, s, t, w in w_rows)
        if w_built != self._wallet_built:
            self._wallet_built, self._wallet_sig = w_built, w_sig_t
            self.wallet_flow.set_items([self._make_wallet_card(m, s, t, w) for m, s, t, w in w_rows])
        elif w_sig_t != self._wallet_sig:
            self._wallet_sig = w_sig_t
            for c, (_, _, _, w) in zip(self.wallet_flow.items, w_rows): c.update_wallet(w)
        self.entered = True

def card_badge(p, s, in_group):
    btc = str(p.get("btc_follow") or "").strip(); text = btc if btc else (NV.tag_of(p) or M.frame_badge(p, s))
    return text.replace("뉴스매매 > ", "") if in_group else text          # the group heading above already says 뉴스매매; the card stays narrow

def card_identity(p, m, s, in_group=True):
    """Everything on a holding card that a price tick does not move; while it is equal the card is updated, not rebuilt."""
    return tuple(str(x) for x in (M.name_of(p, m), card_badge(p, s, in_group), str(p.get("leg_side") or ""), M.pos_entry(p), M.pos_qty(p), M.num(p, "buy_amount", "gmo_cost_basis"), M.row_ts(p)))

def set_value(lbl, key, value, text, css=None):
    """New figure on a label that is already on screen: restyle only on a colour change, roll only when the digits changed."""
    if css is not None and css != lbl.styleSheet(): lbl.setStyleSheet(css)
    if lbl.text() == text: return
    lbl.setText(text); roll_remembered(lbl, key, value)

def pill_css(col):
    return f"color:{col};background:{T.qc(col, 34).name(QtGui.QColor.HexArgb)};border:1px solid {T.qc(col, 90).name(QtGui.QColor.HexArgb)};border-radius:11px;padding:3px 10px;"

def text_css(col): return f"color:{col};background:transparent;border:none;"

def position_card(p, m, s, accent, on_sell=None, on_detail=None, in_group=False):
    f, lay = card(margins=(12, 8, 12, 8), spacing=4)
    now = {"p": p}                                  # the row the card shows; update_position swaps it
    if on_detail: f.setCursor(QtCore.Qt.PointingHandCursor); f.setToolTip("더블클릭: 거래 상세 · 사유"); f.mouseDoubleClickEvent = lambda e: on_detail(now["p"], m, s)
    pnl, rate = M.pos_pnl(p), M.pos_rate(p); col = T.tone(pnl if M.finite(pnl) else rate, M.finite(pnl) or M.finite(rate))
    who = (m, s, M.name_of(p, m), M.pos_entry(p), M.pos_qty(p))
    top = QtWidgets.QHBoxLayout(); top.setSpacing(6)
    badge_txt = card_badge(p, s, in_group)
    is_short_tag = "숏" in badge_txt or str(p.get("leg_side") or "").upper() == "SHORT"
    b = label(badge_txt, 8.8, color="#ff9db0" if is_short_tag else "#9ac7ff", bold=True)
    b.setStyleSheet(f"color:{'#ff9db0' if is_short_tag else '#9ac7ff'};background:{'#2e1722' if is_short_tag else '#1d2d47'};border:1px solid {'#5b2b42' if is_short_tag else '#304970'};border-radius:7px;padding:2px 8px;")
    top.addWidget(b)
    nm = label(M.name_of(p, m), 12.5, bold=True); nm.setWordWrap(True); top.addWidget(nm, 1); pill = label(M.signed_pct(rate), 12, color=col, bold=True); pill.setStyleSheet(f"color:{col};background:{T.qc(col, 34).name(QtGui.QColor.HexArgb)};border:1px solid {T.qc(col, 90).name(QtGui.QColor.HexArgb)};border-radius:11px;padding:3px 10px;"); top.addWidget(pill); lay.addLayout(top)
    roll_remembered(pill, who + ("rate",), rate)
    row = QtWidgets.QHBoxLayout(); values = {}
    for k, v, c, num_ in (("평가손익", M.signed_won(pnl) if M.finite(pnl) else "—", col, pnl), ("현재가", M.price_of(p, M.pos_mark(p)) if M.finite(M.pos_mark(p)) else "조회 중", col, M.pos_mark(p))):
        cl = QtWidgets.QVBoxLayout(); cl.addWidget(label(k, 8.5, muted=True)); vl = label(v, 12, color=c, bold=True); values[k] = vl; cl.addWidget(vl); row.addLayout(cl, 1); roll_remembered(vl, who + (k,), num_)
    lay.addLayout(row); lad = PriceLadder(); lad.set(M.num(p, "stop_loss_price"), M.pos_entry(p), M.num(p, "first_profit_target", "profit_target_price", "target_price"), M.pos_mark(p)); lay.addWidget(lad)
    paid = M.num(p, "buy_amount", "gmo_cost_basis"); q = M.pos_qty(p); e = M.pos_entry(p); paid = paid if M.finite(paid) else (e * q if M.finite(e) and M.finite(q) else float("nan"))
    info = QtWidgets.QHBoxLayout()
    for title, rows in (("투입", (("매수가", M.price_of(p, e)), ("수량", f"{q:,.8g}" if M.finite(q) else "—"), ("매수금액", M.won(paid)))), ("시점", (("매수 시각", M.kst_text(M.row_ts(p))),))):
        box = QtWidgets.QFrame(); box.setStyleSheet(f"background:#0a0c10;border:1px solid {T.LINE};border-radius:8px;"); bl = QtWidgets.QVBoxLayout(box); bl.setContentsMargins(8, 5, 8, 5); bl.setSpacing(1); bl.addWidget(label(title, 8.5, muted=True))
        for k, v in rows: r = QtWidgets.QHBoxLayout(); r.addWidget(label(k, 9, muted=True)); r.addStretch(1); r.addWidget(label(v, 9.5)); bl.addLayout(r)
        info.addWidget(box, 1)
    lay.addLayout(info)
    if on_sell and (s in ("swap", "panic", "unified") or not M.is_short(s)):
        row = QtWidgets.QHBoxLayout(); b = QtWidgets.QPushButton("강제매도"); b.setStyleSheet(f"QPushButton{{background:{T.SURFACE_HIGH};border:1px solid {T.LINE};border-radius:8px;padding:5px 14px;}}QPushButton:hover{{background:#2a1a20;border-color:{T.LOSS};}}"); b.clicked.connect(lambda _=False: on_sell(now["p"], m, s)); row.addStretch(1); row.addWidget(b); lay.addLayout(row)
    stripe = QtWidgets.QFrame(); stripe.setFixedHeight(3); stripe.setStyleSheet(f"background:{accent};border-radius:1px;"); lay.addWidget(stripe)
    def update_position(p):
        now["p"] = p
        pnl, rate = M.pos_pnl(p), M.pos_rate(p); col = T.tone(pnl if M.finite(pnl) else rate, M.finite(pnl) or M.finite(rate)); mark = M.pos_mark(p)
        set_value(pill, who + ("rate",), rate, M.signed_pct(rate), pill_css(col))
        set_value(values["평가손익"], who + ("평가손익",), pnl, M.signed_won(pnl) if M.finite(pnl) else "—", text_css(col))
        set_value(values["현재가"], who + ("현재가",), mark, M.price_of(p, mark) if M.finite(mark) else "조회 중", text_css(col))
        lad.set(M.num(p, "stop_loss_price"), M.pos_entry(p), M.num(p, "first_profit_target", "profit_target_price", "target_price"), mark)
    f.update_position = update_position; return f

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
        rec = d.get("records") or {}; st = M.calc_stats(rec, self.m, self.s); vault = M.vault_of(rec, self.m, self.s)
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
        if st.pending:
            from . import history_core as H
            from .history_cards import pending_card
            pfl = Flow(420); pfl.set_items([pending_card(self, H.HistoryRow(c, self.s, H.time_frame_of(c), H.row_timestamp(c), self.m), self.m, self.buy_now_requested) for c in st.pending[:120]]); self.body.addWidget(pfl)
        else: self.body.addWidget(label("대기 중인 주문이 없습니다.", 10, muted=True))
        ex = sorted(st.executions, key=M.row_ts, reverse=True)[:300]; self.body.addWidget(heading(f"체결 이력 {len(st.executions)}건", T.MUTED))
        rows = [(M.kst_text(M.row_ts(r)), M.name_of(r, self.m), (M.trade_side(r), T.PROFIT if M.trade_side(r) == "매수" else T.LOSS if M.trade_side(r) == "매도" else None), M.price_of(r, M.num(r, "price", "fill_price", "avg_price")), (M.signed_won(M.exec_profit(r)) if M.finite(M.exec_profit(r)) else "—", T.tone(M.exec_profit(r), M.finite(M.exec_profit(r))))) for r in ex]
        self.body.addWidget(table(["시각", "종목", "구분", "체결가", "손익"], rows, ["l", "l", "l", "r", "r"], on_open=lambda i, exs=ex: self.detail_requested.emit(exs[i], self.m, self.title, "execution"))) if rows else self.body.addWidget(label("체결 이력이 없습니다.", 10, muted=True))

class OverviewTile(QtWidgets.QFrame):
    """One strategy at a glance: name, number of holdings, the result (large), money in and how many are up / down. A click jumps to its cards."""
    clicked = QtCore.Signal()
    def __init__(self, title, acc, count, pnl, invested, up, down, key):
        super().__init__(); self.setObjectName("ovtile"); self.setCursor(QtCore.Qt.PointingHandCursor); self.setToolTip("누르면 해당 전략 종목으로 이동")
        self.setStyleSheet(f"QFrame#ovtile{{background:{T.SURFACE};border:1px solid {T.LINE};border-left:4px solid {acc};border-radius:10px;}}QFrame#ovtile:hover{{border-color:{acc};}}")
        v = QtWidgets.QVBoxLayout(self); v.setContentsMargins(10, 6, 10, 7); v.setSpacing(1)
        top = QtWidgets.QHBoxLayout(); top.addWidget(label(title, 9.8, bold=True)); top.addStretch(1); top.addWidget(label(f"{count}건", 9.0, color=acc, bold=True)); v.addLayout(top)
        self.key = key; self.total = label(M.signed_won(pnl) if M.finite(pnl) else "—", 14, color=T.tone(pnl, M.finite(pnl)), bold=True); v.addWidget(self.total); roll_remembered(self.total, ("overview", key), pnl)
        self.inv = label(f"투입 {M.won(invested)}" if invested > 0 else "투입 —", 8.4, muted=True); v.addWidget(self.inv)
        self.updown = label(f"수익 {up}건 · 손실 {down}건", 8.4, muted=True); v.addWidget(self.updown)
    def set(self, pnl, invested, up, down):
        set_value(self.total, ("overview", self.key), pnl, M.signed_won(pnl) if M.finite(pnl) else "—", text_css(T.tone(pnl, M.finite(pnl))))
        self.inv.setText(f"투입 {M.won(invested)}" if invested > 0 else "투입 —"); self.updown.setText(f"수익 {up}건 · 손실 {down}건")
    def mousePressEvent(self, e): self.clicked.emit()

class HoldingsPage(Page):
    sell_requested = QtCore.Signal(object, str, str); detail_requested = QtCore.Signal(object, str, str, str)
    def __init__(self):
        super().__init__()
        self._folded = {}; self._sec_widgets = {}
        top, tl = card(QtWidgets.QHBoxLayout, margins=(18, 12, 18, 12), spacing=18)
        self.donut = Donut(size=126); tl.addWidget(self.donut)
        self.legend = QtWidgets.QVBoxLayout(); self.legend.setSpacing(4); tl.addLayout(self.legend, 3)
        dv = QtWidgets.QFrame(); dv.setFixedWidth(1); dv.setStyleSheet(f"background:{T.LINE};"); tl.addWidget(dv)
        kpi_col = QtWidgets.QVBoxLayout(); kpi_col.setSpacing(8)
        k_top = QtWidgets.QHBoxLayout(); k_top.setSpacing(12)
        pbox = QtWidgets.QVBoxLayout(); pbox.setSpacing(1)
        pbox.addWidget(label("총 보유 평가손익", 8.5, muted=True))
        self.tot_pnl = GlideLabel(20); pbox.addWidget(self.tot_pnl); k_top.addLayout(pbox, 1)
        ibox = QtWidgets.QVBoxLayout(); ibox.setSpacing(1)
        ibox.addWidget(label("총 투입금액", 8.5, muted=True))
        self.tot_inv = label("—", 13, bold=True); ibox.addWidget(self.tot_inv); k_top.addLayout(ibox, 1)
        kpi_col.addLayout(k_top)
        self.win_bar = RatioBar(T.PROFIT, T.LOSS); kpi_col.addWidget(self.win_bar)
        self.mkt_bar = RatioBar(T.STOCK, T.COIN); kpi_col.addWidget(self.mkt_bar)
        hl_row = QtWidgets.QHBoxLayout(); hl_row.setSpacing(8)
        self.best_pill = label("최고 수익 —", 8.8, color=T.PROFIT, bold=True)
        self.best_pill.setStyleSheet("color:#2ee6a8;background:#0e241d;border:1px solid #1d4d3c;border-radius:8px;padding:4px 10px;")
        self.worst_pill = label("최대 손실 —", 8.8, color=T.LOSS, bold=True)
        self.worst_pill.setStyleSheet("color:#ff6b81;background:#261218;border:1px solid #54222f;border-radius:8px;padding:4px 10px;")
        hl_row.addWidget(self.best_pill, 1); hl_row.addWidget(self.worst_pill, 1); kpi_col.addLayout(hl_row)
        tl.addLayout(kpi_col, 6)
        self.col.addWidget(top)
        self.overview = Flow(150, gap=8); self.overview.setMinimumWidth(1); self.col.addWidget(self.overview)
        tools = QtWidgets.QHBoxLayout(); tools.setContentsMargins(4, 0, 4, 0); tools.addStretch(1)
        self.all_btn = fold_all_button(self._toggle_all); tools.addWidget(self.all_btn); self.col.addLayout(tools)
        self.board = GroupBoard(); self.col.addWidget(self.board)
        self.empty = label("보유 중인 종목이 없습니다.", 10.5, muted=True); self.empty.hide(); self.col.addWidget(self.empty)
        self.col.addStretch(1); self._sig = None; self._data = None; self._built = None; self._live = {}
    def _set_group(self, key, folded):
        self._folded[key] = folded
        rec = self._sec_widgets.get(key)
        if not rec: return
        btn, block, acc = rec; style_fold_button(btn, folded, acc); block.set_folded(folded)
    def _after_fold(self):
        self.board.place(); self._sync_all_button()
    def _toggle_group(self, key, acc=None):
        self._set_group(key, not self._folded.get(key, False)); self._after_fold()
    def _toggle_all(self):
        folded = any(not self._folded.get(k, False) for k in self._sec_widgets)
        for k in self._sec_widgets: self._set_group(k, folded)
        self._after_fold()
    def _sync_all_button(self):
        self.all_btn.setText("모두 접기  ▴" if any(not self._folded.get(k, False) for k in self._sec_widgets) else "모두 펼치기  ▾"); self.all_btn.setVisible(bool(self._sec_widgets))
    def _jump(self, key):
        if self._folded.get(key, False): self._set_group(key, False); self._after_fold()
        rec = self._sec_widgets.get(key)
        if rec: QtCore.QTimer.singleShot(0, lambda: self._scroll_to_block(rec[1]))
    def _scroll_to_block(self, block):
        try: y = block.mapTo(self.body, QtCore.QPoint(0, 0)).y()
        except RuntimeError: return
        bar = self.verticalScrollBar(); start = bar.value(); end = max(0, min(bar.maximum(), y - 8))
        if getattr(self, "_scroll_tw", None) is None: self._scroll_tw = Tween(self)
        self._scroll_tw.start(260, decelerate(1.6), lambda p: bar.setValue(int(round(start + (end - start) * p))))
    def update_data(self, d):
        rec = d.get("records") or {}; snap = d.get("snapshot") or {}
        live_rev = str((snap.get("stock_quote_live_v086") or {}).get("revision", "")) if isinstance(snap.get("stock_quote_live_v086"), dict) else ""
        price_rev = str(d.get("price_rev") or "")
        self._data = d
        key = (id(rec), live_rev, price_rev)
        if key == getattr(self, "_last_key", None): return
        self._last_key = key
        groups = []
        for m in ("stock", "coin"):
            for s, title in M.dashboard_list(m, rec):
                st = M.calc_stats(rec, m, s, snap, price_rev)
                if st.positions: groups.append((m, s, title, st))
        sig = tuple((m, s, len(st.positions), tuple(round(M.pos_pnl(p)) if M.finite(M.pos_pnl(p)) else 0 for p in st.positions), tuple(str(M.pos_mark(p)) for p in st.positions)) for m, s, _, st in groups)
        if sig == self._sig: return
        first = self._sig is None; self._sig = sig
        built = tuple((m, s, tuple(card_identity(p, m, s) for p in st.positions)) for m, s, _, st in groups)
        same = built == self._built          # 0.3.43: a price tick keeps the cards and writes the new figures into them
        pal = ["#82a5ff", "#3fdeb0", "#f5c36c", "#b096ff", "#ff7b8f", "#6fd3ff", "#e6a4ff"]
        slices = [(t, pal[i % len(pal)], len(st.positions)) for i, (_, _, t, st) in enumerate(groups)]
        all_pos = [(m, s, p, M.pos_pnl(p), M.pos_rate(p)) for m, s, _, st in groups for p in st.positions]
        tot_pnl = sum(pnl for _, _, _, pnl, _ in all_pos if M.finite(pnl)) if any(M.finite(pnl) for _, _, _, pnl, _ in all_pos) else float("nan")
        def money_in(rows):
            return sum(c for c in (M.pos_cost(p) for p in rows) if M.finite(c) and c > 0)
        tot_inv = money_in([p for _, _, p, _, _ in all_pos])
        n_win = sum(1 for _, _, _, pnl, rt in all_pos if (M.finite(pnl) and pnl > 0) or (not M.finite(pnl) and M.finite(rt) and rt > 0))
        n_los = sum(1 for _, _, _, pnl, rt in all_pos if (M.finite(pnl) and pnl < 0) or (not M.finite(pnl) and M.finite(rt) and rt < 0))
        n_stk = sum(1 for m, _, _, _, _ in all_pos if m == "stock"); n_cn = sum(1 for m, _, _, _, _ in all_pos if m == "coin")
        rated = [(m, p, pnl, rt) for m, _, p, pnl, rt in all_pos if M.finite(rt)]
        best = max(rated, key=lambda x: x[3]) if rated else None
        worst = min(rated, key=lambda x: x[3]) if rated else None
        scale = max([1.0] + [abs(st.unrealized) for _, _, _, st in groups if M.finite(st.unrealized)])
        bar = self.verticalScrollBar(); pos = bar.value()
        self.setUpdatesEnabled(False)
        try:
            if not same:
                self.donut.set(slices, animate=first)
                clear_layout(self.legend)
                tot_cnt = max(1, len(all_pos))
                for t, c, n in slices:
                    self.legend.addWidget(label(f"● {t}  {n}건 ({round(100 * n / tot_cnt)}%)", 9.8, color=c, bold=True))
                if not slices: self.legend.addWidget(label("보유 중인 종목이 없습니다.", 10.5, muted=True))
                self.legend.addStretch(1)
            self.tot_pnl.set(tot_pnl)
            self.tot_inv.setText(M.won(tot_inv) if tot_inv > 0 else "—"); roll_remembered(self.tot_inv, ("holdings", "invested"), tot_inv)
            self.win_bar.set("수익 / 손실 종목", n_win, n_los, f"수익 {n_win}건", f"손실 {n_los}건")
            self.mkt_bar.set("주식 / 코인 비중", n_stk, n_cn, f"주식 {n_stk}건", f"코인 {n_cn}건")
            self.best_pill.setText(f"최고  {M.name_of(best[1], best[0])}  {M.signed_pct(best[3])}" if best else "최고 수익 —")
            self.worst_pill.setText(f"최저  {M.name_of(worst[1], worst[0])}  {M.signed_pct(worst[3])}" if worst else "최대 손실 —")
            if not same: self._sec_widgets = {}; self._live = {}
            tiles, blocks = [], []
            for i, (m, s, title, st) in enumerate(groups):
                acc = pal[i % len(pal)]; gkey = (m, s); folded = bool(self._folded.get(gkey, False))
                gw = sum(1 for p in st.positions if M.finite(M.pos_pnl(p)) and M.pos_pnl(p) > 0)
                gl = sum(1 for p in st.positions if M.finite(M.pos_pnl(p)) and M.pos_pnl(p) < 0)
                if same:
                    tile, s_tot, s_split, counts, cards = self._live[gkey]
                    tile.set(st.unrealized, money_in(st.positions), gw, gl)
                    set_value(s_tot, ("holdings", gkey), st.unrealized, M.signed_won(st.unrealized) if M.finite(st.unrealized) else "—", text_css(T.tone(st.unrealized, M.finite(st.unrealized))))
                    s_split.set([st.unrealized], scale)
                    counts.setText(f"보유 {len(st.positions)}종목  ·  수익 {gw}건 / 손실 {gl}건")
                    for c, p in zip(cards, st.positions): c.update_position(p)
                    continue
                tile = OverviewTile(title, acc, len(st.positions), st.unrealized, money_in(st.positions), gw, gl, gkey)
                tile.clicked.connect(lambda _=False, gk=gkey: self._jump(gk)); tiles.append(tile)
                fb = fold_button(folded, acc); fb.clicked.connect(lambda _=False, gk=gkey: self._toggle_group(gk))
                head = heading(f"{title} · {len(st.positions)}건", acc, right=fb)
                sc, sl = card(margins=(16, 10, 16, 10), spacing=4)
                st_top = QtWidgets.QHBoxLayout()
                sbar = QtWidgets.QFrame(); sbar.setFixedSize(4, 16); sbar.setStyleSheet(f"background:{acc};border-radius:2px;"); st_top.addWidget(sbar)
                st_top.addWidget(label(f"{title} 보유 합계", 11.2, bold=True)); st_top.addStretch(1)
                s_tot = label(M.signed_won(st.unrealized) if M.finite(st.unrealized) else "—", 17, color=T.tone(st.unrealized, M.finite(st.unrealized)), bold=True); st_top.addWidget(s_tot); sl.addLayout(st_top)
                roll_remembered(s_tot, ("holdings", gkey), st.unrealized)
                s_split = PnlSplit(rows=("평가손익",)); s_split.setFixedHeight(28); s_split.set([st.unrealized], scale, animate=first); sl.addWidget(s_split)
                counts = label(f"보유 {len(st.positions)}종목  ·  수익 {gw}건 / 손실 {gl}건", 9.0, muted=True); sl.addWidget(counts)
                cards = [position_card(p, m, s, acc, self.sell_requested.emit, lambda p_, m_, s_, t=title: self.detail_requested.emit(p_, m_, t, "position"), in_group=True) for p in st.positions]
                block = GroupBlock(head, sc, cards, folded); blocks.append(block)
                self._sec_widgets[gkey] = (fb, block, acc); self._live[gkey] = (tile, s_tot, s_split, counts, cards)
            if not same:
                self.overview.set_items(tiles); self.overview.setVisible(bool(tiles))
                self.board.set_blocks(blocks); self.board.setVisible(bool(blocks)); self.empty.setVisible(not blocks)
                self._sync_all_button()
            self._built = built
        finally:
            self.setUpdatesEnabled(True)
        if not first and not same: QtCore.QTimer.singleShot(0, lambda: bar.setValue(pos))

class TradesPage(Page):
    detail_requested = QtCore.Signal(object, str, str, str)
    def __init__(self):
        super().__init__(); self.bar = TierFilterBar(); self.bar.changed.connect(self._refilter); self.col.addWidget(self.bar)
        self.body = QtWidgets.QVBoxLayout(); self.col.addLayout(self.body); self.col.addStretch(1); self._sig = None; self._data = None
    def _refilter(self, _k=None):
        self._sig = None
        if self._data is not None: self.update_data(self._data)
    def update_data(self, d):
        rec = d.get("records") or {}; rows = []; self._data = d; self.bar.set_present(NV.news_present(rec), NV.last_read_text(rec)); flt = self.bar.value
        for m in ("stock", "coin"):
            for s, title in M.dashboard_list(m, rec):
                if flt != "all" and s != "news": continue
                for r in (M.news_filtered(M.calc_stats(rec, m, s), flt) if s == "news" else M.calc_stats(rec, m, s)).executions: rows.append((M.row_ts(r), NV.tag_of(r) or title, m, r))
        rows.sort(key=lambda x: x[0], reverse=True); sig = (len(rows), flt)
        if sig == self._sig: return
        self._sig = sig
        clear_layout(self.body)
        self.body.addWidget(heading(f"전체 체결 이력 {len(rows)}건 (최근 500건 표시)", T.MUTED))
        data = [(M.kst_text(ts), t, M.name_of(r, m), (M.trade_side(r), T.PROFIT if M.trade_side(r) == "매수" else T.LOSS if M.trade_side(r) == "매도" else None), M.price_of(r, M.num(r, "price", "fill_price", "avg_price")), (M.signed_won(M.exec_profit(r)) if M.finite(M.exec_profit(r)) else "—", T.tone(M.exec_profit(r), M.finite(M.exec_profit(r))))) for ts, t, m, r in rows[:500]]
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

def sales_add(sales, market, strategy_title, executions):
    """sales: {KST date: [sale]} - exactly the rows the calendar counts (model.daily_add: a SELL with its own net result on its fill day)."""
    for i, r in enumerate(executions):
        if not isinstance(r, dict) or not M._is_sell(r): continue
        pnl, at = M._first_num(r, M._D_PNL), M._first_ts(r, M._D_TS)
        if not M.finite(pnl) or at <= 0: continue
        cost = M.num(r, "buy_amount")
        if not (M.finite(cost) and cost > 0):
            q, buy, price = M.num(r, "qty", "filled_qty", "quantity"), M.num(r, "buy_price", "entry_price"), M.num(r, "price", "fill_price", "avg_price")
            cost = buy * q if M.finite(buy) and M.finite(q) and buy > 0 else price * q - pnl if M.finite(price) and M.finite(q) else float("nan")
        sales.setdefault(M.kst_day(at), []).append({"market": market, "strategy": strategy_title, "name": M.name_of(r, market), "key": M._exec_pos_key(r, i), "at": at, "pnl": pnl, "cost": cost,
                                                    "pct": M.num(r, "realized_pct")})

def day_sales_lines(sales):
    """One line per position of the day (partial sells added up), newest first."""
    lines = {}
    for x in sales:
        k = (x["market"], x["strategy"], x["name"], x["key"])
        g = lines.get(k)
        if g is None: g = lines[k] = dict(x, fills=0, pnl=0.0, cost=0.0, known=True, own_pct=x["pct"])
        g["fills"] += 1; g["pnl"] += x["pnl"]; g["at"] = max(g["at"], x["at"])
        if M.finite(x["cost"]) and x["cost"] > 0: g["cost"] += x["cost"]
        else: g["known"] = False
    out = sorted(lines.values(), key=lambda g: g["at"], reverse=True)
    for g in out:
        g["time"] = M.kst_text(g["at"])[-5:]
        g["pct"] = g["own_pct"] if g["fills"] == 1 and M.finite(g["own_pct"]) else (g["pnl"] / g["cost"] * 100.0 if g["known"] and g["cost"] > 0 else float("nan"))
    return out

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
        sc, scl = card(QtWidgets.QHBoxLayout, margins=(16, 10, 16, 10), spacing=18)
        sleft = QtWidgets.QVBoxLayout(); sleft.setSpacing(2)
        sleft.addWidget(label("선택 기간 확정 손익", 8.5, muted=True))
        self.sum_total = label("월 확정 손익  0원", 17, bold=True); sleft.addWidget(self.sum_total)
        self.summary = label("", 9.2, muted=True); sleft.addWidget(self.summary)
        scl.addLayout(sleft, 5)
        sdv = QtWidgets.QFrame(); sdv.setFixedWidth(1); sdv.setStyleSheet(f"background:{T.LINE};"); scl.addWidget(sdv)
        sright = QtWidgets.QVBoxLayout(); sright.setSpacing(6)
        self.day_bar = RatioBar(T.PROFIT, T.LOSS); sright.addWidget(self.day_bar)
        self.trade_bar = RatioBar(T.PROFIT, T.LOSS); sright.addWidget(self.trade_bar)
        scl.addLayout(sright, 5)
        self.col.addWidget(sc)
        c, cl = card(margins=(10, 10, 10, 10), spacing=6); self.cal = CalendarGrid(); cl.addWidget(self.cal)
        self.day_note = label("", 9.2, muted=True); cl.addWidget(self.day_note); self.col.addWidget(c)
        self.cal.day_clicked.connect(self._on_day_click); self.cal.month_clicked.connect(self._on_month_click)
        self.sel_day = None; self.sales = {}; self.drawer = SlideDrawer(); self.col.addWidget(self.drawer)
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
        self.year_mode = not self.year_mode; self.mode_btn.setText("일별" if self.year_mode else "월별")
        if self.sel_day: self._close_day()
        self._paint()
    def _shift(self, d):
        if not self.cur: return
        y, m = self.cur
        if self.year_mode: self.cur = (y + d, m)
        else:
            nm = m + d
            if nm < 1: y -= 1; nm = 12
            elif nm > 12: y += 1; nm = 1
            self.cur = (y, nm)
        if self.sel_day: self._close_day()
        self._paint()
    def _on_day_click(self, d_obj):
        if d_obj == self.sel_day and self.drawer.opened: self._close_day(); return
        self.sel_day = d_obj; self.drawer._apply(0); self.drawer.set_content(self._day_panel(d_obj)); self.drawer.open()
        v = self.days.get(d_obj)
        if not v:
            self.day_note.setText(f"{d_obj.month}/{d_obj.day}  확정 0원 · 매도 없음")
            self.day_note.setStyleSheet(f"color:{T.MUTED};background:transparent;")
        else:
            self.day_note.setText(f"{d_obj.month}/{d_obj.day}  확정 {M.signed_won(v[0])} · 매도 {v[1]}건 (이익 {v[2]} · 손실 {v[3]})")
            self.day_note.setStyleSheet(f"color:{T.tone(v[0])};background:transparent;font-weight:bold;")
    def _close_day(self):
        self.sel_day = None; self.cal.selected = None; self.cal.update(); self.drawer.close_drawer()
        self.day_note.setText(""); self.day_note.setStyleSheet(f"color:{T.MUTED};background:transparent;")
    def _day_panel(self, d_obj):
        """거래이력 of one day: what was sold, realized result and return, one line per position."""
        rows = day_sales_lines(self.sales.get(d_obj, []))
        c, cl = card(margins=(16, 10, 16, 12), spacing=6)
        head = QtWidgets.QHBoxLayout(); head.addWidget(label(f"거래이력 · {d_obj.month}월 {d_obj.day}일 ({M.WEEKDAYS[d_obj.weekday()]})", 11.5, bold=True))
        if rows:
            total = sum(x["pnl"] for x in rows); sells = sum(x["fills"] for x in rows)
            head.addSpacing(10); head.addWidget(label(f"매도 {sells}건 · {len(rows)}종목", 9.2, muted=True)); head.addSpacing(10); head.addWidget(label(f"실현손익 {M.signed_won(total)}", 11.5, color=T.tone(total), bold=True))
        head.addStretch(1); close = QtWidgets.QPushButton("닫기  ▴"); close.setCursor(QtCore.Qt.PointingHandCursor); close.setFixedHeight(26)
        close.setStyleSheet(f"QPushButton{{background:{T.SURFACE_HIGH};border:1px solid {T.LINE};border-radius:12px;padding:0 12px;}}"); close.clicked.connect(lambda _=False: self._close_day()); head.addWidget(close); cl.addLayout(head)
        if not rows: cl.addWidget(label("이 날짜에 매도한 종목이 없습니다.", 10, muted=True)); return c
        grid = QtWidgets.QGridLayout(); grid.setHorizontalSpacing(14); grid.setVerticalSpacing(5); grid.setColumnStretch(1, 1)
        right = QtCore.Qt.AlignRight | QtCore.Qt.AlignVCenter
        for j, name in enumerate(("구분", "종목명", "전략", "매도 시각", "실현손익", "수익률")): grid.addWidget(label(name, 8.4, muted=True, align=right if j >= 4 else None), 0, j)
        for i, x in enumerate(rows, 1):
            stock = x["market"] == "stock"; col = T.tone(x["pnl"])
            chip = label("주식" if stock else "코인", 8.4, color=T.STOCK if stock else T.COIN, bold=True)
            chip.setStyleSheet(f"color:{T.STOCK if stock else T.COIN};border:1px solid {T.LINE};border-radius:6px;padding:1px 7px;background:{T.SURFACE_HIGH};"); grid.addWidget(chip, i, 0, QtCore.Qt.AlignLeft)
            grid.addWidget(label(x["name"] + (f"  (분할 {x['fills']}회)" if x["fills"] > 1 else ""), 10, bold=True), i, 1)
            grid.addWidget(label(x["strategy"], 9.2, muted=True), i, 2); grid.addWidget(label(x["time"], 9.2, muted=True), i, 3)
            grid.addWidget(label(M.signed_won(x["pnl"]), 10.2, color=col, bold=True, align=right), i, 4)
            grid.addWidget(label(M.signed_pct(x["pct"]) if M.finite(x["pct"]) else "—", 10.2, color=col, bold=True, align=right), i, 5)
        cl.addLayout(grid); return c
    def _on_month_click(self, y, m):
        self.cur = (y, m); self.year_mode = False; self.mode_btn.setText("월별"); self._paint()
    def _paint(self):
        import calendar, datetime
        today = datetime.datetime.now(M.KST).date()
        if not self.cur: self.cur = (today.year, today.month)
        y, m = self.cur; mo_map = M.monthly(self.days)
        self.mt.setText(f"{y}년" if self.year_mode else f"{y}년 {m}월")
        self.cal.set(y, m, self.days, months=mo_map, year_mode=self.year_mode, selected=self.sel_day)
        if self.year_mode:
            s_sum = sum(v[0] for (yy, _), v in mo_map.items() if yy == y)
            s_cnt = sum(v[1] for (yy, _), v in mo_map.items() if yy == y)
            s_win = sum(v[2] for (yy, _), v in mo_map.items() if yy == y)
            s_los = sum(v[3] for (yy, _), v in mo_map.items() if yy == y)
            p_days = sum(1 for k, v in self.days.items() if k.year == y and v[0] > 0)
            l_days = sum(1 for k, v in self.days.items() if k.year == y and v[0] < 0)
            self.sum_total.setText(f"연 확정 손익  {M.signed_won(s_sum)}"); self.sum_total.setStyleSheet(f"color:{T.tone(s_sum)};background:transparent;")
            self.summary.setText(f"총 매도 {s_cnt}건 · 승률 {round(100 * s_win / max(1, s_win + s_los))}%")
            self.day_bar.set("수익일 / 손실일", p_days, l_days, f"수익 {p_days}일", f"손실 {l_days}일")
            self.trade_bar.set("익절 / 손절 거래", s_win, s_los, f"익절 {s_win}건", f"손절 {s_los}건")
            vals, tss, acc = [], [], 0.0
            for mm in range(1, 13):
                if (y, mm) > (today.year, today.month): break
                acc += mo_map.get((y, mm), [0.0])[0]; vals.append(acc)
                tss.append(int(datetime.datetime(y, mm, 1, tzinfo=M.KST).timestamp() * 1000))
            fresh = self.spark_lbl.text() != f"{y}년 월별 누적 실현손익 추세"; self.spark_lbl.setText(f"{y}년 월별 누적 실현손익 추세"); self.spark.set(vals, animate=fresh, timestamps=tss)
        else:
            mo = mo_map.get((y, m), [0.0, 0, 0, 0])
            p_days = sum(1 for k, v in self.days.items() if k.year == y and k.month == m and v[0] > 0)
            l_days = sum(1 for k, v in self.days.items() if k.year == y and k.month == m and v[0] < 0)
            self.sum_total.setText(f"월 확정 손익  {M.signed_won(mo[0])}"); self.sum_total.setStyleSheet(f"color:{T.tone(mo[0])};background:transparent;")
            self.summary.setText(f"총 매도 {mo[1]}건 · 승률 {round(100 * mo[2] / max(1, mo[2] + mo[3]))}%")
            self.day_bar.set("수익일 / 손실일", p_days, l_days, f"수익 {p_days}일", f"손실 {l_days}일")
            self.trade_bar.set("익절 / 손절 거래", mo[2], mo[3], f"익절 {mo[2]}건", f"손절 {mo[3]}건")
            last_d = today.day if (y, m) == (today.year, today.month) else (0 if (y, m) > (today.year, today.month) else calendar.monthrange(y, m)[1])
            vals, tss, acc = [], [], 0.0
            for dd in range(1, last_d + 1):
                acc += self.days.get(datetime.date(y, m, dd), [0.0])[0]; vals.append(acc)
                tss.append(int(datetime.datetime(y, m, dd, tzinfo=M.KST).timestamp() * 1000))
            fresh = self.spark_lbl.text() != f"{y}년 {m}월 일별 누적 실현손익 추세"; self.spark_lbl.setText(f"{y}년 {m}월 일별 누적 실현손익 추세"); self.spark.set(vals, animate=fresh, timestamps=tss)
    def _rebuild(self):
        rec = self._rec or {}
        days = {}; wk = [[0, 0, 0.0] for _ in range(7)]; sales = {}
        for m in ("stock", "coin"):
            if self.scope != "all" and self.scope != m: continue
            for s, title in M.strategy_list(m) + ([M.NEWS_STRATEGY] if m == "stock" and NV.news_present(rec) else []):
                if M.is_short(s) and not (self.scope == "coin" and self.strategy == s): continue
                if self.scope != "all" and self.strategy != "all" and self.strategy != s: continue
                ex = M.calc_stats(rec, m, s).executions; M.daily_add(days, ex); M.weekday_add(wk, ex); sales_add(sales, m, title, ex)
        sig = (self.scope, self.strategy, len(days), sum(v[1] for v in days.values()), round(sum(v[0] for v in days.values())))
        self.sales = sales
        if sig == self._sig: return
        self._sig = sig; self.days = days; self.months = sorted({(k.year, k.month) for k in days})
        if self.cur is None or (self.months and self.cur not in self.months and self._rec is not None and not self.year_mode):
            import datetime
            today = datetime.datetime.now(M.KST).date()
            self.cur = self.months[-1] if self.months else (today.year, today.month)
        self._paint()
        if self.sel_day and self.drawer.opened: self.drawer.set_content(self._day_panel(self.sel_day))
        clear_layout(self.body)
        self.body.addWidget(heading("매수 요일별 수익 분포", T.STOCK))
        wc, wl = card(margins=(14, 12, 14, 12), spacing=8)
        tot = [sum(b[0] for b in wk), sum(b[1] for b in wk), sum(b[2] for b in wk)]
        max_abs = max([1.0] + [abs(b[1]) for b in wk])
        for i, b in enumerate(wk):
            row_w = QtWidgets.QWidget(); rl = QtWidgets.QHBoxLayout(row_w); rl.setContentsMargins(0, 2, 0, 2); rl.setSpacing(10)
            dl = label(M.WEEKDAYS[i], 10.5, bold=True); dl.setFixedWidth(28); rl.addWidget(dl)
            bar_w = PnlSplit(rows=("",)); bar_w.setFixedHeight(22); bar_w.set([b[1] if b[0] > 0 else float("nan")], max_abs, animate=True); rl.addWidget(bar_w, 1)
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
        b_open_err = QtWidgets.QPushButton("실시간 오류 폴더 열기 (구글 드라이브)"); b_open_err.setStyleSheet(f"QPushButton{{background:#142820;border:1px solid {T.PROFIT};border-radius:9px;padding:8px 16px;font-weight:bold;}}QPushButton:hover{{background:#1b382d;}}"); b_open_err.clicked.connect(self.mirror_open_requested); row2.addWidget(b_open_err)
        b_res = QtWidgets.QPushButton("연구 자료 ZIP"); b_res.setStyleSheet(f"QPushButton{{background:{T.SURFACE_HIGH};border:1px solid {T.LINE};border-radius:9px;padding:8px 16px;}}QPushButton:hover{{background:#1c222c;}}"); b_res.clicked.connect(lambda _=False: self.export_requested.emit("export_research")); row2.addWidget(b_res)
        row2.addStretch(1); cl.addLayout(row2); self.result = label("", 10, color=T.WAIT); self.result.setWordWrap(True); self.result.hide(); cl.addWidget(self.result)
        mc, ml = card(margins=(18, 12, 18, 12), spacing=8); self.col.addWidget(mc)
        ml.addWidget(label("구글 드라이브 실시간 저장", 12, bold=True))
        self.mirror_info = label("", 9.8, muted=True); self.mirror_info.setWordWrap(True); self.mirror_info.setTextInteractionFlags(QtCore.Qt.TextSelectableByMouse); self.mirror_info.hide(); ml.addWidget(self.mirror_info)
        mrow = QtWidgets.QHBoxLayout()
        self.mirror_chk = QtWidgets.QCheckBox("자동 저장 켜기"); self.mirror_chk.setChecked(True); self.mirror_chk.toggled.connect(self.mirror_toggle_requested); mrow.addWidget(self.mirror_chk)
        mrow.addWidget(label("원장 주기:", 9.5, muted=True))
        self.mirror_interval = QtWidgets.QComboBox(); [self.mirror_interval.addItem(f"{m}분", m) for m in (5, 15, 30, 60)]; self.mirror_interval.setCurrentIndex(1)
        self.mirror_interval.currentIndexChanged.connect(lambda i: self.mirror_interval_requested.emit(int(self.mirror_interval.itemData(i) or 15))); mrow.addWidget(self.mirror_interval)
        for txt, sig in (("저장 폴더 변경…", self.mirror_folder_requested), ("지금 갱신", self.mirror_now_requested), ("저장 폴더 열기", self.mirror_open_requested)):
            b = QtWidgets.QPushButton(txt); b.setStyleSheet(f"QPushButton{{background:{T.SURFACE_HIGH};border:1px solid {T.LINE};border-radius:9px;padding:6px 14px;}}QPushButton:hover{{background:#1c222c;}}"); b.clicked.connect(sig); mrow.addWidget(b)
        mrow.addStretch(1); ml.addLayout(mrow)
    def set_info(self, text): self.info.setText(text)
    def set_result(self, text): self.result.setText(text); self.result.setVisible(bool(text))
    def set_mirror_status(self, st):
        if not isinstance(st, dict): return
        self.mirror_chk.blockSignals(True); self.mirror_chk.setChecked(bool(st.get("enabled", True))); self.mirror_chk.blockSignals(False)
        iv = int(st.get("interval_min", 15) or 15); idx = self.mirror_interval.findData(iv)
        if idx >= 0: self.mirror_interval.blockSignals(True); self.mirror_interval.setCurrentIndex(idx); self.mirror_interval.blockSignals(False)
        snap_txt = "아직 없음" if not st.get("last_snapshot_kst") else f"{st['last_snapshot_kst']} ({int(st.get('last_snapshot_bytes', 0)) // 1024:,} KB)"
        if st.get("last_snapshot_ok") is False and st.get("last_snapshot_error"): snap_txt += f" · 최근 실패: {st['last_snapshot_error']}"
        err_txt = f"{int(st.get('error_total', 0))}건" + (f" (최근 {st['last_error_kst']})" if st.get("last_error_kst") else "")
        self.mirror_info.setText(f"상태: {'켜짐' if st.get('enabled') else '꺼짐'} · 폴더: {st.get('folder', '')}\n오류 이력(errors_live.jsonl): {err_txt} · 최신 원장(latest_ledger.zip): {snap_txt}"); self.mirror_info.show()
    def update_data(self, d): pass


class WaitingPage(Page):
    """매수대기 across strategies. R30/R38: sleek visual cards (no Excel tables), every card says WHY it waits."""
    buy_now_requested = QtCore.Signal(str)
    def __init__(self):
        super().__init__(); self.bar = TierFilterBar(); self.bar.changed.connect(self._refilter); self.col.addWidget(self.bar)
        self.body = QtWidgets.QVBoxLayout(); self.col.addLayout(self.body); self.col.addStretch(1); self._sig = None; self._data = None
    def _refilter(self, _k=None):
        self._sig = None
        if self._data is not None: self.update_data(self._data)
    def update_data(self, d):
        rec = d.get("records") or {}; rows = []; self._data = d; self.bar.set_present(NV.news_present(rec), NV.last_read_text(rec)); flt = self.bar.value
        for m in ("stock", "coin"):
            for s, title in M.dashboard_list(m, rec):
                if flt != "all" and s != "news": continue
                for c in (M.news_filtered(M.calc_stats(rec, m, s), flt) if s == "news" else M.calc_stats(rec, m, s)).pending: rows.append((M.row_ts(c), m, s, title, c))
        rows.sort(key=lambda x: x[0], reverse=True); sig = tuple((m, s, str(c.get("code")), M.wait_reason(c)) for _, m, s, _, c in rows)
        if (flt, sig) == getattr(self, "_key", None) and self._sig is not None: return   # the tier filter is part of the key, not of the row signature
        self._key = (flt, sig); self._sig = sig
        clear_layout(self.body)
        self.body.addWidget(heading(f"매수 대기 {len(rows)}건", T.WAIT))
        if not rows: self.body.addWidget(label("대기 중인 주문이 없습니다.", 10.5, muted=True)); return
        from . import history_core as H
        from .history_cards import pending_card
        fl = Flow(420)
        fl.set_items([pending_card(self, H.HistoryRow(c, s, H.time_frame_of(c), ts, m), m, self.buy_now_requested) for ts, m, s, _title, c in rows[:120]])
        self.body.addWidget(fl)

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
    """연결·시세 상태: concise Korean visual diagnostics (인터넷 / 거래소 API / 시세 수신 / 엔진·작업 부하)."""
    def __init__(self): super().__init__(); self.body = QtWidgets.QVBoxLayout(); self.body.setSpacing(12); self.col.addLayout(self.body); self.col.addStretch(1); self._sig = None
    def _badge(self, text, col):
        w = label(text, 9.2, color=col, bold=True)
        w.setStyleSheet(f"color:{col};background:{T.qc(col, 32).name(QtGui.QColor.HexArgb)};border:1px solid {T.qc(col, 95).name(QtGui.QColor.HexArgb)};border-radius:9px;padding:2px 9px;")
        return w
    def _diag_card(self, title, state_txt, col, chips):
        c, cl = card(margins=(14, 12, 14, 12), spacing=8)
        top = QtWidgets.QHBoxLayout()
        dot = label("●", 11, color=col); dot.setFixedWidth(16); top.addWidget(dot)
        top.addWidget(label(title, 11.2, bold=True)); top.addStretch(1)
        top.addWidget(self._badge(state_txt, col)); cl.addLayout(top)
        crow = QtWidgets.QHBoxLayout(); crow.setSpacing(6)
        for k, v, vc in chips:
            pb = QtWidgets.QFrame(); pb.setStyleSheet("QFrame{background:#0b1018;border:1px solid #1c2636;border-radius:8px;}")
            pl = QtWidgets.QVBoxLayout(pb); pl.setContentsMargins(8, 4, 8, 4); pl.setSpacing(1)
            pl.addWidget(label(k, 8.0, muted=True)); pl.addWidget(label(v, 9.8, color=vc, bold=True)); crow.addWidget(pb, 1)
        cl.addLayout(crow); return c
    def update_data(self, d):
        import json
        from .. import paths
        snap = d.get("snapshot") or {}; rec = d.get("records") or {}; health = rec.get("market_feed_health_v004") or {}
        if not isinstance(health, dict) or not health:
            health = snap.get("market_feed_health_v004") if isinstance(snap.get("market_feed_health_v004"), dict) else {}
        pre = snap.get("startup_preload_v081") if isinstance(snap.get("startup_preload_v081"), dict) else {}
        pre_c = pre.get("coin") if isinstance(pre.get("coin"), dict) else {}
        pre_s = pre.get("stock") if isinstance(pre.get("stock"), dict) else {}
        coin_st = snap.get("coin") if isinstance(snap.get("coin"), dict) else {}
        stock_st = snap.get("stock") if isinstance(snap.get("stock"), dict) else {}
        sfeed = snap.get("stock_feed") if isinstance(snap.get("stock_feed"), dict) else {}
        ch = health.get("coin") if isinstance(health.get("coin"), dict) else {}
        sh = health.get("stock") if isinstance(health.get("stock"), dict) else {}
        sdiag = (rec.get("stock") or {}).get("display_quote_diagnostic_v066") if isinstance(rec.get("stock"), dict) else {}
        if not isinstance(sdiag, dict): sdiag = {}
        try: ls = json.loads(json.loads((paths.state_dir() / "link_status_v0760.json").read_text(encoding="utf-8"))["state"])
        except Exception: ls = {}
        errs = [e for e in (snap.get("errors") or []) if isinstance(e, dict)]
        ch_age = ch.get("last_ws_quote_age_sec")
        ch_ws_ok = bool(ch.get("ws_connected") and (ch_age is None or float(ch_age) < 30.0))
        sh_ws_ok = bool(sh.get("ws_registered") or sdiag.get("connected"))
        started = bool(snap.get("started") or snap.get("engine_initialized") or pre.get("engine_initialized") or ch_ws_ok or sh_ws_ok or (not d.get("cached") and bool(health)))
        coin_on = bool(coin_st.get("connected") or pre_c.get("ws_ready") or ch_ws_ok)
        stock_on = bool(stock_st.get("connected") or pre_s.get("ws_ready") or sfeed.get("ws_session_confirmed") or sh_ws_ok)
        sig = (started, coin_on, stock_on, str(ls), str([(k, x.get("key"), bool(x.get("at")), x.get("ok")) for k, x in (rec.get("live_links") or {}).items()]), len(errs), str(ch)[:220], str(sh)[:220], str(sfeed)[:180], pre_c.get("subscriptions_requested"), pre_s.get("subscriptions"), sdiag.get("captured_stock_venue_pairs"))
        if sig == self._sig: return
        self._sig = sig
        clear_layout(self.body)
        def st_info(v):
            if v == "ok": return ("정상", T.PROFIT)
            if v in ("down", "bad"): return ("끊김", T.LOSS)
            if v == "break": return ("일시휴장", T.WAIT)
            if v == "closed": return ("장마감", T.WAIT)
            if v in ("slow", "wait"): return ("대기", T.WAIT)
            if v in ("nokey", "off"): return ({"nokey": "API 키 없음", "off": "꺼 둠"}[v], T.MUTED)
            if v == "denied": return ("계좌 읽기 실패", T.LOSS)
            return ("확인중", T.MUTED)
        from datetime import datetime as _dt, timedelta as _td, timezone as _tz
        _kst = _dt.now(_tz(_td(hours=9)))
        _hm = _kst.hour * 60 + _kst.minute
        _is_break = _kst.weekday() < 5 and ((530 <= _hm < 540) or (930 <= _hm < 940))
        net_raw = str(ls.get("internet") or ("ok" if (coin_on or stock_on) else "unk"))
        net_s, net_c = st_info(net_raw)
        up_raw = "ok" if coin_on else str(ls.get("upbit") or "wait")
        if started and not coin_on and up_raw == "ok": up_raw = "wait"
        _closed_now = _kst.weekday() >= 5 or _hm < 480 or _hm >= 1200   # 0.3.33: session first; an open socket after 20:00 is not live quotes
        kw_raw = "closed" if (_closed_now or pre_s.get("session_required") is False) else ("break" if _is_break else ("ok" if stock_on else str(ls.get("kiwoom") or "wait")))
        if started and not stock_on and kw_raw == "ok": kw_raw = "wait"
        by_raw = str(ls.get("bybit") or "unk")
        if edition.LIVE:
            from .. import system_probe as PR
            up_raw, kw_raw, by_raw = (PR.account_state(rec, k, v) for k, v in (("upbit", up_raw), ("kiwoom", kw_raw), ("bybit", by_raw)))
        up_s, up_c = st_info(up_raw); kw_s, kw_c = st_info(kw_raw); by_s, by_c = st_info(by_raw)
        api_bad = any(x in ("down", "bad", "denied") for x in (up_raw, kw_raw, by_raw))
        api_ok = up_raw == "ok" and kw_raw in ("ok", "break", "closed", "off") and (by_raw == "ok" or not edition.LIVE)
        api_s, api_c = ("오류", T.LOSS) if api_bad else (("정상", T.PROFIT) if api_ok else ("대기", T.WAIT))
        kw_off = kw_raw in ("break", "closed", "off")
        kw_feed_lbl = "꺼 둠" if kw_raw == "off" else "일시휴장" if kw_raw == "break" else ("장마감" if kw_raw == "closed" else ("수신" if stock_on else "대기"))
        feed_s, feed_c = ("정상", T.PROFIT) if (coin_on and (stock_on or kw_off)) else (("일부 수신", T.WAIT) if (coin_on or stock_on) else ("대기", T.WAIT))
        q_coin = int(M.num(ch, "queue_size", "pending_queue", "backlog", "dropped") if M.finite(M.num(ch, "queue_size", "pending_queue", "backlog", "dropped")) else 0)
        q_stock = int(sfeed.get("receive_queue_depth") or (M.num(sh, "queue_size", "pending_queue", "backlog", "dropped") if M.finite(M.num(sh, "queue_size", "pending_queue", "backlog", "dropped")) else 0))
        q_tot = max(0, q_coin + q_stock)
        stale_cnt = int(sfeed.get("receive_frames_discarded") or (M.num(sh, "stale_drops", "watchdog_stale") if M.finite(M.num(sh, "stale_drops", "watchdog_stale")) else 0))
        load_s, load_c = ("과부하", T.LOSS) if (q_tot >= 50 or stale_cnt >= 20) else (("주의", T.WAIT) if (q_tot > 0 or len(errs) >= 10) else ("쾌적", T.PROFIT))
        self.body.addWidget(heading("실시간 원인 진단", "#7fb4ff"))
        top_row = QtWidgets.QHBoxLayout(); top_row.setSpacing(10)
        top_row.addWidget(self._diag_card("인터넷", net_s, net_c, [("회선", net_s, net_c), ("엔진", "가동" if started else "준비", T.PROFIT if started else T.WAIT)]), 1)
        top_row.addWidget(self._diag_card("거래소 API", api_s, api_c, [("업비트", up_s, up_c), ("키움", kw_s, kw_c), ("바이비트", by_s, by_c)]), 1)
        top_row.addWidget(self._diag_card("시세 수신", feed_s, feed_c, [("코인", "수신" if coin_on else "대기", T.PROFIT if coin_on else T.WAIT), ("주식", kw_feed_lbl, T.WAIT if kw_off else (T.PROFIT if stock_on else T.WAIT))]), 1)
        top_row.addWidget(self._diag_card("프로그램 부하", load_s, load_c, [("밀림", f"{q_tot}건", T.LOSS if q_tot > 10 else T.PROFIT), ("오류", f"{len(errs)}건", T.WAIT if errs else T.PROFIT)]), 1)
        self.body.addLayout(top_row)
        self.body.addWidget(heading("시장별 시세 · 작업량", T.COIN))
        det_row = QtWidgets.QHBoxLayout(); det_row.setSpacing(12)
        coin_subs = int(ch.get("active_ticker_count") or ch.get("requested_ticker_count") or pre_c.get("subscriptions_requested") or 0)
        stock_subs = int(sfeed.get("subscribed") or pre_s.get("subscriptions") or sdiag.get("captured_stock_venue_pairs") or 0)
        coin_lat = (float(ch_age) * 1000.0) if ch_age not in (None, "") else None
        stock_lat = sfeed.get("receive_max_lag_ms")
        if stock_lat in (None, "") and sh.get("last_0b_exchange_age_sec") not in (None, ""):
            stock_lat = float(sh.get("last_0b_exchange_age_sec")) * 1000.0
        for title, acc, st_d, h_d, on_flag, sub_n, q_n, lat_override, off_lbl in (
            ("코인 · 업비트 / 바이비트", T.COIN, coin_st, ch, coin_on, coin_subs, q_coin, coin_lat, ""),
            ("주식 · 키움", T.STOCK, stock_st, sh, stock_on, stock_subs, q_stock, stock_lat, "일시휴장" if kw_raw == "break" else ("장마감" if kw_raw == "closed" else "")),
        ):
            dc, dl = card(margins=(16, 12, 16, 12), spacing=8)
            htop = QtWidgets.QHBoxLayout()
            bar = QtWidgets.QFrame(); bar.setFixedSize(4, 16); bar.setStyleSheet(f"background:{acc};border-radius:2px;"); htop.addWidget(bar)
            htop.addWidget(label(title, 11.5, bold=True)); htop.addStretch(1)
            htop.addWidget(self._badge("실시간" if on_flag else (off_lbl or "대기"), T.PROFIT if on_flag else T.WAIT)); dl.addLayout(htop)
            lat = float(lat_override) if lat_override not in (None, "") else M.num(h_d, "latency_ms", "max_delay_ms", "age_ms", "delay_ms")
            lat_s = f"{int(lat)}ms" if M.finite(lat) and lat >= 0 else "—"
            rb = RatioBar(T.PROFIT, T.LOSS)
            rb.set("수신 정상도 / 지연", 100.0 if on_flag else 20.0, min(100.0, max(0.0, q_n * 5.0 + (25.0 if not on_flag else 0.0))), "정상" if on_flag else "대기", f"밀림 {q_n}건")
            dl.addWidget(rb)
            mrow = QtWidgets.QHBoxLayout(); mrow.setSpacing(6)
            for k, v, vc in (("구독 종목", f"{sub_n}종목" if sub_n > 0 else "—", T.TEXT), ("응답 지연", lat_s, T.LOSS if M.finite(lat) and lat > 2000 else T.PROFIT), ("작업 밀림", f"{q_n}건", T.LOSS if q_n > 10 else T.PROFIT)):
                pb = QtWidgets.QFrame(); pb.setStyleSheet("QFrame{background:#0b1018;border:1px solid #1c2636;border-radius:8px;}")
                pl = QtWidgets.QVBoxLayout(pb); pl.setContentsMargins(9, 5, 9, 5); pl.setSpacing(1)
                pl.addWidget(label(k, 8.2, muted=True)); pl.addWidget(label(v, 10.5, color=vc, bold=True)); mrow.addWidget(pb, 1)
            dl.addLayout(mrow); det_row.addWidget(dc, 1)
        self.body.addLayout(det_row)


class OperationPage(Page):
    """계좌 설정: per strategy / time frame seed (원) and max positions (renderOperation, saveOperationAll)."""
    save_requested = QtCore.Signal(dict)
    FRAMES = ["5m", "30m", "60m", "day"]; FR_KO = {"5m": "5분", "30m": "30분", "60m": "60분", "day": "일봉"}
    ROWS = {"stock": [("ma", "MA"), ("trend", "마켓트렌드"), ("close", "종가베팅"), ("gmo", "수급매매"), ("news", "뉴스매매")], "coin": [("unified", "유니파이드 전략 · 현물 + 선물")]}
    def __init__(self):
        super().__init__(); self.settings = {}; self.edits = {}; self.body = QtWidgets.QVBoxLayout(); self.col.addLayout(self.body); self.col.addStretch(1); self._loaded = False; self.bridge = None; self._wait_shown = False
    def reload_settings(self):
        self._loaded = False; self._wait_shown = False; self.update_data({})
    def update_data(self, d):
        if self._loaded or not self.bridge: return
        s = self.bridge.operation_settings()
        if not isinstance(s, dict) or not (isinstance(s.get("stock"), dict) or isinstance(s.get("coin"), dict)):
            if not self._wait_shown:
                self._wait_shown = True; clear_layout(self.body)
                c, cl = card(margins=(16, 14, 16, 14), spacing=8)
                cl.addWidget(label("엔진 준비 후 계좌 설정을 불러오는 중입니다…", 11, color=T.WAIT, bold=True))
                rb = QtWidgets.QPushButton("다시 불러오기"); rb.setCursor(QtCore.Qt.PointingHandCursor); rb.clicked.connect(self.reload_settings)
                rb.setStyleSheet(f"QPushButton{{background:{T.SURFACE_HIGH};border:1px solid {T.LINE};border-radius:8px;padding:6px 14px;}}QPushButton:hover{{border-color:{T.PROFIT};}}")
                cl.addWidget(rb, 0, QtCore.Qt.AlignLeft); self.body.addWidget(c)
            return
        self._loaded = True; self.settings = s; self._build()
    def _build(self):
        clear_layout(self.body)
        self.edits = {}; self.cash_boxes = {}
        info_c, info_l = card(QtWidgets.QHBoxLayout, margins=(14, 10, 14, 10), spacing=10)
        b1 = label("복리 운용: 수급매매 · 종가베팅 · 유니파이드 전략(코인)", 9.5, color=T.PROFIT, bold=True)
        b1.setStyleSheet("color:#2ee6a8;background:#0e241d;border:1px solid #1d4d3c;border-radius:8px;padding:4px 10px;")
        b2 = label("고정 시드: 주식 MA · 마켓트렌드 · 뉴스매매", 9.5, color="#9ab3d4", bold=True)
        b2.setStyleSheet("color:#9ab3d4;background:#131d2d;border:1px solid #263854;border-radius:8px;padding:4px 10px;")
        info_l.addWidget(b1); info_l.addWidget(b2); info_l.addStretch(1)
        rb = QtWidgets.QPushButton("새로고침"); rb.setCursor(QtCore.Qt.PointingHandCursor); rb.clicked.connect(self.reload_settings)
        rb.setStyleSheet(f"QPushButton{{background:{T.SURFACE_HIGH};border:1px solid {T.LINE};border-radius:8px;padding:4px 12px;}}QPushButton:hover{{border-color:{T.PROFIT};}}")
        info_l.addWidget(rb); self.body.addWidget(info_c)
        for m, mt in (("stock", "주식"), ("coin", "코인 · 업비트 현물 + 바이비트 선물")):
            self.body.addWidget(heading(mt + " 계좌", T.STOCK if m == "stock" else T.COIN)); c, cl = card(margins=(14, 10, 14, 10)); g = QtWidgets.QGridLayout(); g.setHorizontalSpacing(10); g.setVerticalSpacing(6); cl.addLayout(g)
            for j, h in enumerate(("전략" if edition.LIVE else "전략 / 시간봉", "시드 (원)", "최대 보유 (건)", *(("계좌 현금",) if edition.LIVE else ()))): g.addWidget(label(h, 9.5, muted=True), 0, j)
            r = 1
            for sid, title in self.ROWS[m]:
                node = (self.settings.get(m) or {}).get(sid)
                if not isinstance(node, dict): continue
                if "frames" in node: items = [(f"{title} · {self.FR_KO[f]}", ("frames", f), node["frames"][f]) for f in self.FRAMES if isinstance(node["frames"].get(f), dict) and (sid, f) != ("trend", "5m")]      # 마켓트렌드 5분 buys nothing any more
                else: items = [(title, None, node)]
                first = r
                for text, sub, vals in items:
                    g.addWidget(label(text, 10.5, bold=True), r, 0); es = []
                    for j, key in enumerate(("seed", "max_positions")):
                        if sid == "unified" and j:                         # the slots belong to the rules of this strategy
                            g.addWidget(label("현물 8 · 선물 6 (고정)", 10, muted=True), r, 2, QtCore.Qt.AlignRight); continue
                        e = QtWidgets.QLineEdit(str(vals.get(key, ""))); e.setAlignment(QtCore.Qt.AlignRight); e.setValidator(QtGui.QIntValidator(0, 2_000_000_000)); e.setFixedWidth(160); g.addWidget(e, r, 1 + j); es.append(e)
                    self.edits[(m, sid, sub[1] if sub else None)] = es; r += 1
                if edition.LIVE and items: g.addWidget(self._all_cash(m, sid, title, node), first, 3, r - first, 1, QtCore.Qt.AlignVCenter)
            g.setColumnStretch(0, 1)
            self.body.addWidget(c)
        row = QtWidgets.QHBoxLayout(); b = QtWidgets.QPushButton("계좌 설정 저장"); b.setCursor(QtCore.Qt.PointingHandCursor); b.setStyleSheet(f"QPushButton{{background:#1a3d33;border:1px solid {T.PROFIT};border-radius:9px;padding:9px 22px;font-weight:bold;}}QPushButton:hover{{background:#21503f;}}"); b.clicked.connect(self._save); row.addStretch(1); row.addWidget(b); self.body.addLayout(row)
        self.result = label("", 10, color=T.WAIT); self.result.setWordWrap(True); self.body.addWidget(self.result)
    def _all_cash(self, m, sid, title, node):
        """실전 (owner 2027-01-02): the strategy uses all the cash in the account; its typed seed is kept and counts again when the mark is taken off."""
        b = QtWidgets.QCheckBox("계좌 내 모든 시드 활용"); b.setCursor(QtCore.Qt.PointingHandCursor); b.setAccessibleName(f"{title} 계좌 내 모든 시드 활용"); b.setToolTip("이 계좌의 현금 전부로 매매합니다. 원래 갖고 계신 종목은 팔지도, 더 사지도 않습니다."); b.setChecked(node.get("all_cash") is True); self.cash_boxes[(m, sid)] = b
        def show(on):
            for (mm, ss, _), es in self.edits.items():
                if (mm, ss) == (m, sid): es[0].setEnabled(not on); es[0].setStyleSheet("color:#46536a;" if on else "")      # kept, not used while the box is on
        def changed(on): show(on); self.result.setText("아래 '계좌 설정 저장'을 눌러야 적용됩니다.")
        show(b.isChecked()); b.toggled.connect(changed); return b
    def _save(self):
        import copy
        s = copy.deepcopy(self.settings)
        for (m, sid), b in self.cash_boxes.items():
            node = s.setdefault(m, {}).setdefault(sid, {}); node.pop("all_cash", None)
            if b.isChecked(): node["all_cash"] = True
        try:
            for (m, sid, fr), es in self.edits.items():
                node = s.setdefault(m, {}).setdefault(sid, {}); tgt = node.setdefault("frames", {}).setdefault(fr, {}) if fr else node
                for key, e in zip(("seed", "max_positions"), es): tgt[key] = int(e.text().replace(",", "").strip())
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
                st = M.calc_stats(rec, m, s); ts = A.trades(M.finished(st.executions, st.positions)); per.append((("주식 " if m == "stock" else "코인 ") + title, ts)); allt += ts
        sig = (self.scope, sum(len(t) for _, t in per), round(sum(t.pnl for t in allt)))
        if sig == self._sig: return
        self._sig = sig
        clear_layout(self.body)
        tot = A.analyse(allt); sum_all = sum(t.pnl for t in allt); c, cl = card(margins=(14, 8, 14, 8))
        cl.addWidget(label("끝난 거래 없음" if not tot.trades else f"끝난 거래 {tot.trades}건 · 승률 {tot.win_rate:.0f}% · 손익 {M.signed_won(sum_all)}", 12.5, bold=True))
        self.body.addWidget(c)
        for name, ts in per:
            c, cl = card(margins=(12, 7, 12, 7), spacing=3); w = sum(t.win() for t in ts); sm = sum(t.pnl for t in ts)
            cl.addWidget(label(f"{name} · " + ("거래 없음" if not ts else f"{len(ts)}건 · 승률 {w * 100.0 / len(ts):.0f}% · 손익 {M.signed_won(sm)}"), 11, bold=True)); sg = A.suggestions(ts)
            if not sg: cl.addWidget(label("제안 없음", 10, muted=True))
            for g in sg:
                if g.kind == "FRAME": what = self.TF.get(g.bucket, g.bucket) + " 매수 정지"
                elif g.kind == "HOUR": what = g.bucket + " 신규매수 제한"
                elif g.kind == "WEEKDAY": what = g.bucket + "요일 신규매수 제한"
                elif g.kind == "SCORE": what = f"매수 시점 시장점수 {g.bucket} 구간 신규매수 제한"
                elif g.kind == "BTC": what = g.bucket + " 코인 신규매수 제한"
                else: what = f"손절을 {g.bucket}에 설정"
                ln = label(f"▶ {what}  →  과거 손익 {M.signed_won(g.gain)}", 11, bold=True, color=T.PROFIT if g.consistent or g.kind == "STOP" else T.TEXT); cl.addWidget(ln)
                why = ("-3% 이하로 끝난 " if g.kind == "STOP" else "해당 ") + f"{g.n}건 합계 {M.signed_won(g.pnl_of_those)}" + ("" if g.kind == "STOP" else f" (승률 {g.win_rate:.0f}%)" + (" · 전반·후반 모두 손실" if g.consistent else ""))
                dl = label(why, 9.5, muted=True); dl.setWordWrap(True); cl.addWidget(dl)
            self.body.addWidget(c)
        def tbl(title, buckets):
            self.body.addWidget(heading(title, T.MUTED)); rows = [(b.label, f"{b.n}건", f"{b.win_rate():.0f}%" if b.n else "—", f"{b.avg_pct():+.2f}%" if b.pct_n else "—", f"{b.big_losses}건") for b in buckets.values()]
            self.body.addWidget(table(["구분", "거래", "승률", "평균 수익률", "-3% 이하 손실"], rows, ["l", "r", "r", "r", "r"]))
        tbl("근거 · 매수 시간대별", tot.by_hour); None if edition.LIVE else tbl("근거 · 시간봉별", tot.by_frame); tbl("근거 · 매수 시점 시장점수 구간별", tot.by_buy_score); tbl("근거 · BTC 연동별", tot.by_btc)
