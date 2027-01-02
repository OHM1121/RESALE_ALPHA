"""시장 점수: the stock and coin market score, its factors and the average result of finished trades by the score at the buy.
Replaces the plain market page through win.replace_page. Read-only: nothing here writes a ledger, a setting or an order."""
import datetime as dt, json, re, time
from PySide6 import QtCore, QtGui, QtWidgets
from . import theme as T
from .widgets import label, card
from .pages import Page, clear_layout
from .. import model as M
from .. import analysis as A

NAN, finite = float("nan"), M.finite
KST = M.KST
_OUT = "%Y-%m-%d %H:%M:%S"
def trade_kst(raw, naive_utc=False):
    """TradeExplanation.kst: real KST rendering of an epoch, ISO + offset/Z or a documented naive zone."""
    if raw is None: return "체결시각 미기록"
    s = str(raw).strip()
    if not s or s.lower() == "null": return "체결시각 미기록"
    def fmt(d): return d.astimezone(KST).strftime(_OUT) + " KST"
    try:
        if re.fullmatch(r"\d{13}", s): return fmt(dt.datetime.fromtimestamp(int(s) / 1000, dt.timezone.utc))
        if re.fullmatch(r"\d{10}", s): return fmt(dt.datetime.fromtimestamp(int(s), dt.timezone.utc))
        if re.fullmatch(r"\d{8}", s): return fmt(dt.datetime.strptime(s, "%Y%m%d").replace(tzinfo=KST))
        zone = dt.timezone.utc if naive_utc else KST
        if re.fullmatch(r"\d{14}", s): return fmt(dt.datetime.strptime(s, "%Y%m%d%H%M%S").replace(tzinfo=zone))
        if re.fullmatch(r"\d{12}", s): return fmt(dt.datetime.strptime(s, "%Y%m%d%H%M").replace(tzinfo=zone))
    except ValueError: pass
    explicit = s.replace(" ", "T")
    if explicit.endswith("TUTC"): explicit = explicit[:-4] + "Z"
    if explicit.endswith("TKST"): explicit = explicit[:-4] + "+09:00"
    try:
        d = dt.datetime.fromisoformat(explicit.replace("Z", "+00:00"))
        if d.tzinfo is not None: return fmt(d)
    except ValueError: pass
    local = s.replace("T", " ")
    for pat in ("%Y-%m-%d %H:%M:%S.%f", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y/%m/%d %H:%M:%S", "%Y/%m/%d %H:%M"):
        try: return fmt(dt.datetime.strptime(local, pat).replace(tzinfo=dt.timezone.utc if naive_utc else KST))
        except ValueError: pass
    return "시각 형식 확인 필요"
def format_kst(v):
    t = trade_kst(v, False)
    return "미기록" if t.startswith("시각 형식") or t.startswith("체결시각 미기록") else t
MARKET_BANDS = ["-100~-81", "-80~-61", "-60~-41", "-40~-21", "-20~-1", "0~19", "20~39", "40~59", "60~79", "80~100"]
def score_valid(s): return finite(s) and -100 <= s <= 100
def score_position(s): return (s + 100.0) / 200.0 if score_valid(s) else NAN
def late_score(kept, age_ms, label):
    c = dict(kept); old = str(c.get("status", "") or ""); c["status"] = f"{label} 시장점수 전달 지연 · {int(age_ms // 1000)}초 전 값" + (f" · {old}" if old else ""); return c
def choose_scores(plane, written_ms, now_ms, records_research):
    """renderMarket: (stock, coin) packets. The score plane wins while fresh (<= 25 s, clock skew <= 3 s); a late delivery (<= 10 min) is shown WITH its age; older = 'delayed' notice; no plane -> records.market_research."""
    rr = records_research or {}; stock, coin = rr.get("stock"), rr.get("coin")
    if isinstance(plane, dict) and plane.get("schema") == "ARTITRADE_MARKET_SCORE_PLANE_V005":
        age = now_ms - (written_ms or 0)
        if written_ms and -3000 <= age <= 25000: stock, coin = plane.get("stock"), plane.get("coin")
        elif written_ms and 25000 < age <= 600000 and isinstance(plane.get("stock"), dict) and isinstance(plane.get("coin"), dict):
            stock, coin = late_score(plane["stock"], age, "주식"), late_score(plane["coin"], age, "코인")
        else:
            stock = {"status": "주식 시장점수 전달 지연 · 상태 확인 중", "stale": True}; coin = {"status": "코인 시장점수 전달 지연 · 상태 확인 중", "stale": True}
    return stock or {}, coin or {}
def market_trades(rec, m):
    out = []
    for s, _ in M.strategy_list(m):
        if M.is_short(s): continue                       # 1.3.2: the virtual shorts are not part of the market result
        st = M.calc_stats(rec, m, s); out += A.trades(M.finished(st.executions, st.positions))
    return out
def market_band_rows(data, trades):
    """Per band: (band, active, avg_pct_text, color_sign, hours_text) - the average is by the score AT THE BUY of each finished trade (1.0.4)."""
    stats = A.analyse(trades); groups = [g for g in (data.get("bands") or []) if isinstance(g, dict)]; rows = []
    for band in MARKET_BANDS:
        found = next((g for g in groups if g.get("band") == band), None); active = band == data.get("active_band", "")
        tb = stats.by_buy_score.get(band); has = tb is not None and tb.pct_n > 0; delta = tb.avg_pct() if has else 0.0
        text = f"{delta:+.2f}% ({tb.n}건)" if has else "—"
        try: hours = float((found or {}).get("observed_seconds", 0) or 0) / 3600.0
        except (TypeError, ValueError): hours = 0.0
        hour_text = f"{hours:.2f}시간" if 0 < hours < 0.1 else f"{hours:.1f}시간"
        rows.append((band, active, text, (None if not has else delta >= 0), hour_text))
    return rows

DP = 1.25     # 1 dp of the phone layout in PC pixels (14-inch laptop, 125 % scaling baseline)
def dp(v): return v * DP
def _c(rgb, a=255): return QtGui.QColor(rgb[0], rgb[1], rgb[2], a)
UP, DOWN, WARN = (62, 224, 181), (255, 119, 133), (255, 201, 94)
def lighten(c, a): return tuple(int(x + (255 - x) * a) for x in c)
def darken(c, a): return tuple(int(x * (1 - a)) for x in c)
def with_alpha(c, a): return QtGui.QColor(c[0], c[1], c[2], a)
def _font(pt, bold=False): return T.app_font(pt, bold)
class MarketRegimeGauge(QtWidgets.QWidget):
    """MarketRegimeGraphicView, exact geometry: gradient track -100 .. +100, ticks at -50 / 0 / +50, bar from the centre to the score, caption + big value."""
    def __init__(self): super().__init__(); self.score = M.NAN; self.setFixedHeight(int(dp(105)))
    def set_score(self, snapshot): v = snapshot.get("score") if isinstance(snapshot, dict) else None; self.score = M.num({"s": v}, "s") if v is not None else M.NAN; self.update()
    def paintEvent(self, e):
        p = QtGui.QPainter(self); p.setRenderHint(QtGui.QPainter.Antialiasing); left, right = dp(13), self.width() - dp(13); w = max(1.0, right - left); top, height = dp(47), dp(22)
        g = QtGui.QLinearGradient(left, 0, right, 0); g.setColorAt(0, with_alpha(DOWN, 70)); g.setColorAt(.5, _c((30, 34, 46))); g.setColorAt(1, with_alpha(UP, 70)); p.setPen(QtCore.Qt.NoPen); p.setBrush(g); p.drawRoundedRect(QtCore.QRectF(left, top, w, height), dp(9), dp(9))
        for tick in (-50, 0, 50):
            tx = left + w * score_position(tick); p.setBrush(_c((150, 159, 182) if tick == 0 else (67, 72, 91))); hw = dp(1.0 if tick == 0 else .5); p.drawRect(QtCore.QRectF(tx - hw, top, hw * 2, height))
        def txt(s, size, x, y, color, heavy=False): p.setFont(_font(size * .8, heavy)); p.setPen(QtGui.QColor(color) if isinstance(color, str) else _c(color)); p.drawText(QtCore.QPointF(x, y), s)
        txt("시장 점수 (-100 ~ +100)", 12, left, dp(23), (177, 202, 230))
        if score_valid(self.score):
            col = (248, 116, 127) if self.score < 0 else (93, 218, 170) if self.score > 0 else (236, 193, 102); center = left + w * .5; end = left + w * score_position(self.score)
            bar = QtCore.QRectF(min(center, end), top, abs(end - center), height); p.setPen(QtCore.Qt.NoPen)
            gg = QtGui.QLinearGradient(center if self.score > 0 else center, 0, end, 0); gg.setColorAt(0, _c(darken(col, .30))); gg.setColorAt(1, _c(lighten(col, .18))); p.setBrush(gg)
            if self.score == 0: p.drawRect(QtCore.QRectF(center - dp(2), top, dp(4), height))
            else: p.drawRoundedRect(bar, dp(6), dp(6))
            p.setBrush(_c((240, 247, 255))); p.drawEllipse(QtCore.QPointF(end, top + height / 2), dp(3.5), dp(3.5)); txt(f"{self.score:+.1f} / ±100", 17, right - dp(125), dp(26), col, True)
        else: txt("자료 미수신", 14, right - dp(96), dp(26), (248, 180, 99))
        txt("-100", 10, left, top + height + dp(18), (133, 151, 174)); txt("0", 10, left + w * .5 - dp(3), top + height + dp(18), (133, 151, 174)); txt("+100", 10, right - dp(23), top + height + dp(18), (133, 151, 174))

class Grid2(QtWidgets.QWidget):
    """Responsive grid: 2 columns from 720 px (screenWidthDp >= 720 on the phone), else 1."""
    def __init__(self): super().__init__(); self.g = QtWidgets.QGridLayout(self); self.g.setContentsMargins(0, 0, 0, 0); self.g.setSpacing(8); self.items = []; self.cols = 0
    def set_items(self, widgets):
        for w in self.items: self.g.removeWidget(w); w.setParent(None); w.deleteLater()
        self.items = list(widgets); self.cols = 0; self._lay()
    def resizeEvent(self, e): super().resizeEvent(e); self._lay()
    def _lay(self):
        cols = 2 if self.width() >= 720 else 1
        if cols == self.cols: return
        self.cols = cols
        for i, w in enumerate(self.items): self.g.addWidget(w, i // cols, i % cols)
        for c in range(cols): self.g.setColumnStretch(c, 1)
def _run_bg(fn, done):
    from . import dialogs; dialogs.run_bg(fn, done)
class MarketFullPage(Page):
    """시장 점수: stock and coin panels with the regime gauge, the factor tiles and the 10 score bands whose average return is by the score AT THE BUY of each finished trade (1.0.4).
    The score plane (score_snapshot_v005) is polled every 5 s like the phone's service; fresh <= 25 s, late <= 10 min shown WITH its age, older = 'delayed' notice."""
    def __init__(self, win=None):
        super().__init__(); self.win = win; self.rec = {}; self.plane = {}; self.plane_at = 0; self.collecting = False; self.last_start = 0.0; self.panels = {}; self._sig = None
        self.col.addWidget(label("시장 점수", 17, bold=True)); self.row = Grid2(); self.col.addWidget(self.row); self.col.addStretch(1); self.row.set_items([self._panel("stock"), self._panel("coin")])
        self.timer = QtCore.QTimer(self); self.timer.timeout.connect(self._poll); self.timer.start(1000)
    def _panel(self, which):
        f, l = card(margins=(11, 9, 11, 9), spacing=3); l.addWidget(label("코인 시장" if which == "coin" else "주식 시장", 15, bold=True)); st = label("수집 대기", 10, color="#9fbfe1"); st.setWordWrap(True); l.addWidget(st); g = MarketRegimeGauge(); l.addWidget(g)
        up = label("", 9, muted=True); l.addWidget(up); body = QtWidgets.QVBoxLayout(); body.setSpacing(2); l.addLayout(body); self.panels[which] = (st, g, up, body); return f
    def _poll(self):
        """scheduleMarketScoreV005: at most one request, at most every 5 s, only while the engine runs."""
        if self.collecting or time.time() - self.last_start < 5.0 or not self.win or not getattr(self.win, "bridge", None) or getattr(self.win, "demo", False): return
        self.collecting = True; self.last_start = time.time()
        def done(r):
            self.collecting = False
            if isinstance(r, dict) and r.get("schema") == "ARTITRADE_MARKET_SCORE_PLANE_V005": self.plane = r; self.plane_at = int(time.time() * 1000); self._sig = None; self.refresh()
        _run_bg(self.win.bridge.score_snapshot, done)
    def update_data(self, d):
        self.rec = d.get("records") or {}
        if d.get("demo") and self.rec.get("market_score_plane_v005"): self.plane = self.rec["market_score_plane_v005"]; self.plane_at = int(self.rec.get("market_score_plane_v005_at") or time.time() * 1000)
        self.refresh()
    def refresh(self):
        now = int(time.time() * 1000); stock, coin = choose_scores(self.plane, self.plane_at, now, self.rec.get("market_research"))
        sig = (json.dumps([stock, coin], sort_keys=True, default=str)[:4000], len(M.calc_stats(self.rec, "coin", "ma").executions), now // 5000)
        if sig == self._sig: return
        self._sig = sig
        for which, data in (("stock", stock), ("coin", coin)):
            st, g, up, body = self.panels[which]; st.setText(str(data.get("status") or "수집 대기").replace(" · 실험적 점수", "")); g.set_score(data); asof = M.num(data, "asof")
            up.setText("갱신 " + format_kst(int(asof * 1000)) if M.finite(asof) and asof > 0 else ""); clear_layout(body); crypto = which == "coin"
            facs = [x for x in (data.get("factors") or []) if isinstance(x, dict)]
            if facs:
                body.addWidget(label("점수 요인", 11, bold=True)); fg = Grid2(); fg.set_items([self._evidence(x, crypto) for x in facs]); body.addWidget(fg)
            body.addWidget(label("매수 시점 점수 구간별 평균 손익률", 12.5, bold=True)); hdr = QtWidgets.QHBoxLayout()
            for t, al in (("시장점수", QtCore.Qt.AlignLeft), ("매수 후 평균 손익", QtCore.Qt.AlignRight), ("관측시간", QtCore.Qt.AlignRight)): hdr.addWidget(label(t, 10, muted=True, align=al), 1)
            body.addLayout(hdr)
            for band, active, text, sign, hours in market_band_rows(data, market_trades(self.rec, which)):
                f = QtWidgets.QFrame(); f.setStyleSheet(f"background:{T.SURFACE_HIGH if active else 'transparent'};border:1px solid {T.LINE if active else 'transparent'};border-radius:6px;"); h = QtWidgets.QHBoxLayout(f); h.setContentsMargins(4, 2, 4, 2)
                h.addWidget(label(band, 11, color="#67dfb9" if active else "#bcd2e9", bold=active), 1); h.addWidget(label(text, 11.5, color=(T.MUTED if sign is None else "#5adfb7" if sign else "#ff8595"), bold=True, align=QtCore.Qt.AlignRight), 1); h.addWidget(label(hours, 10.5, muted=True, align=QtCore.Qt.AlignRight), 1); body.addWidget(f)
    def _evidence(self, factor, crypto):
        """marketEvidenceCard: the signed contribution (-100..+100) is the figure; the raw value stays an observation."""
        f, l = card(margins=(9, 7, 8, 6), spacing=1); l.addWidget(label(str(factor.get("name", "근거 미기록")), 9, color="#a8c1db")); impact = M.num(factor, "impact"); disp = f"{impact:+.1f} / ±100" if M.finite(impact) else "점수 미기록"
        l.addWidget(label(disp, 11.5, color="#fd919b" if impact < 0 else "#77e5b4" if impact > 0 else "#e5edfd", bold=True)); obs = M.num(factor, "value")
        if M.finite(obs): l.addWidget(label(("기초지표 " if crypto else "관측값 ") + f"{obs:+.2f}", 8.5, muted=True))
        return f

def install(win):
    if "market" in win.pages: win.replace_page("market", MarketFullPage(win))
