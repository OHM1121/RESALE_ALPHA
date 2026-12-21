"""Drawn / styled widgets of the strategy board, holdings and home screens (ports of StrategyBoardUi, IntegratedBoardUi.Bar/WinBar, HoldingsOverviewUi, PnlSparklineView,
SignedAmountBarView, PriceLadderView, StrategyInsights.Glyph, foldPill). 1 dp of the phone = 1 logical px here; sp -> pt = x0.8 (14-inch laptop)."""
import math
from PySide6 import QtCore, QtGui, QtWidgets
from . import theme as T
from .motion import Tween, decelerate, SOFT
from .rolling import RollLabel, zeros
from .. import model as M

def pt(sp): return sp * 0.8
def mcolor(hexs, a=255): c = QtGui.QColor(hexs); c.setAlpha(a); return c
def tone_of(v, known=True): return T.MUTED if (not known or v != v) else T.PROFIT if v > 0 else T.LOSS if v < 0 else T.TEXT
def lighten(hexs, f): c = QtGui.QColor(hexs); return QtGui.QColor(int(c.red() + (255 - c.red()) * f), int(c.green() + (255 - c.green()) * f), int(c.blue() + (255 - c.blue()) * f))

class Box(QtWidgets.QFrame):
    """Rounded filled box painted by hand (no stylesheet cascade into children). Optional click."""
    clicked = QtCore.Signal()
    def __init__(self, fill=T.SURFACE, border=T.LINE, radius=14, clickable=False):
        super().__init__(); self.fill, self.border, self.radius = fill, border, radius; self._clickable = clickable
        if clickable: self.setCursor(QtCore.Qt.PointingHandCursor)
    def set_style(self, fill, border): self.fill, self.border = fill, border; self.update()
    def paintEvent(self, e):
        p = QtGui.QPainter(self); p.setRenderHint(QtGui.QPainter.Antialiasing); r = QtCore.QRectF(self.rect()).adjusted(.5, .5, -.5, -.5)
        p.setBrush(QtGui.QColor(self.fill) if isinstance(self.fill, str) else self.fill); p.setPen(QtGui.QPen(QtGui.QColor(self.border), 1) if self.border else QtCore.Qt.NoPen); p.drawRoundedRect(r, self.radius, self.radius)
    def mousePressEvent(self, e):
        if self._clickable and e.button() == QtCore.Qt.LeftButton: self.clicked.emit()
        else: super().mousePressEvent(e)

def lbl(text="", sp=12, color=T.TEXT, bold=False, align=None, single=True):
    l = RollLabel(text); f = T.app_font(pt(sp), bold); l.setFont(f); l.setStyleSheet(f"color:{color};background:transparent;border:none;")
    if align is not None: l.setAlignment(align | QtCore.Qt.AlignVCenter)
    else: l.setAlignment(QtCore.Qt.AlignVCenter | QtCore.Qt.AlignLeft)
    l.setWordWrap(not single); return l

class AutoLabel(RollLabel):
    """Single-line label that shrinks (setAutoSizeTextTypeUniformWithConfiguration) between max_sp and min_sp so its text always fits."""
    def __init__(self, text="", max_sp=14, min_sp=9, color=T.TEXT, bold=True, align=QtCore.Qt.AlignLeft):
        super().__init__(text); self.max_sp, self.min_sp, self.bold = max_sp, min_sp, bold; self.setAlignment(align | QtCore.Qt.AlignVCenter); self.set_color(color); self.setMinimumWidth(10); self._fit()
    def set_color(self, c): self.setStyleSheet(f"color:{c};background:transparent;border:none;")
    def setText(self, t): super().setText(t); self._fit()
    def resizeEvent(self, e): super().resizeEvent(e); self._fit()
    def _fit(self):
        sp = self.max_sp; w = max(10, self.width() - 2)
        while True:
            f = T.app_font(pt(sp), self.bold)
            if sp <= self.min_sp or QtGui.QFontMetrics(f).horizontalAdvance(self.text()) <= w: break
            sp -= 0.5
        self.setFont(T.app_font(pt(sp), self.bold))

class Glide(AutoLabel):
    """Number whose digits roll from the last remembered value to the new one. `memory` is the per-visit dict of the page (key -> last value).
    `animate` only decides the roll-up on the very first appearance: a value that changed always rolls."""
    def __init__(self, memory, key, max_sp=14, min_sp=9, bold=True, align=QtCore.Qt.AlignLeft): super().__init__("—", max_sp, min_sp, T.MUTED, bold, align); self.memory, self.key = memory, key
    def show_value(self, to, suffix="원", plain=False, color=None, animate=True):
        fmt = (lambda v: f"{round(v)}") if plain else (lambda v: M.signed_n(v)); last = self.memory.get(self.key); self.memory[self.key] = to
        self.set_color(color or tone_of(to)); text = fmt(to) + suffix
        if last is None and not animate: self.setText(text); return
        self.roll_to(text, abs(to) >= abs(last or 0.0), from_text=zeros(text) if last is None else fmt(last) + suffix)

class DivBar(QtWidgets.QWidget):
    """IntegratedBoardUi.Bar: diverging bar, loss to the left, profit to the right; glides from its last shown value to the target (720 ms, Decelerate 1.7)."""
    def __init__(self, h=6): super().__init__(); self.shown = 0.0; self.setFixedHeight(h); self.setMinimumWidth(20); self._tw = Tween(self)
    def set(self, frm, to, animate):
        self.shown = frm if animate else to; self.update()
        if not animate or abs(frm - to) < 0.002: self.shown = to; self.update(); return
        def step(p): self.shown = frm + (to - frm) * p; self.update()
        self._tw.start(450, decelerate(1.7), step)
    def paintEvent(self, e):
        p = QtGui.QPainter(self); p.setRenderHint(QtGui.QPainter.Antialiasing); w, h = self.width(), self.height(); rad = h / 2.0
        p.setPen(QtCore.Qt.NoPen); p.setBrush(QtGui.QColor(22, 28, 38)); p.drawRoundedRect(QtCore.QRectF(0, 0, w, h), rad, rad); cx = w / 2.0; ln = abs(self.shown) * w / 2.0
        if ln > .5:
            p.setBrush(QtGui.QColor(T.PROFIT if self.shown >= 0 else T.LOSS)); r = QtCore.QRectF(cx, 0, ln, h) if self.shown >= 0 else QtCore.QRectF(cx - ln, 0, ln, h); p.drawRoundedRect(r, rad, rad)
        p.setPen(QtGui.QPen(QtGui.QColor(70, 82, 100), 2)); p.drawLine(QtCore.QPointF(cx, 1), QtCore.QPointF(cx, h - 1))

def bar_scale(v, scale): return 0.0 if (v is None or v != v) else max(-1.0, min(1.0, v / scale))
def amount_line(memory, label, v, key, scale, animate=True, amount_px=78, sp=12, label_px=24):
    """label + diverging bar + the amount in won (the amount is written even when the bar is too short to see)."""
    w = QtWidgets.QWidget(); h = QtWidgets.QHBoxLayout(w); h.setContentsMargins(0, 0, 0, 0); h.setSpacing(2)
    k = lbl(label, 10, T.MUTED); k.setFixedWidth(label_px); h.addWidget(k); bar = DivBar(6); known = v == v; target = bar_scale(v, scale) if known else 0.0
    last = memory.get(key); bar.set(0.0 if last is None else last, target, animate or last is not None); memory[key] = target; h.addWidget(bar, 1); h.addSpacing(4)
    amt = Glide(memory, key + "|v", sp, 9, True, QtCore.Qt.AlignRight); amt.setFixedWidth(amount_px)
    if known: amt.show_value(v, "원", animate=animate)
    else: amt.setText("—"); amt.set_color(T.MUTED)
    h.addWidget(amt); w.setFixedHeight(22); return w

class WinBar(QtWidgets.QWidget):
    """Thin one-sided bar: the win rate (0..100 %), empty when there is no closed trade (-1)."""
    def __init__(self, width=72): super().__init__(); self.pct = -1.0; self.setFixedSize(width, 4)
    def set(self, pct): self.pct = pct; self.update()
    def paintEvent(self, e):
        p = QtGui.QPainter(self); p.setRenderHint(QtGui.QPainter.Antialiasing); w, h = self.width(), self.height(); p.setPen(QtCore.Qt.NoPen); p.setBrush(QtGui.QColor(28, 35, 46)); p.drawRoundedRect(QtCore.QRectF(0, 0, w, h), h / 2, h / 2)
        if self.pct > 0:
            p.setBrush(QtGui.QColor(T.PROFIT if self.pct >= 50 else T.WAIT if self.pct >= 35 else T.LOSS)); p.drawRoundedRect(QtCore.QRectF(0, 0, max(h, w * min(100.0, self.pct) / 100.0), h), h / 2, h / 2)

class SignedAmountBar(QtWidgets.QWidget):
    """SignedAmountBarView: sum of a group's holding result on a common scale (profit right, loss left)."""
    def __init__(self): super().__init__(); self.value = float("nan"); self.max = 1.0; self.setFixedHeight(10)
    def set(self, value, mx): self.value = value; self.max = mx if mx > 0 else 1.0; self.update()
    def paintEvent(self, e):
        p = QtGui.QPainter(self); p.setRenderHint(QtGui.QPainter.Antialiasing); w, h = self.width(), self.height(); mid = w / 2.0; th = min(h, 6); y = (h - th) / 2.0
        p.setPen(QtCore.Qt.NoPen); p.setBrush(QtGui.QColor(40, 45, 54)); p.drawRoundedRect(QtCore.QRectF(0, y, w, th), th / 2, th / 2)
        if M.finite(self.value) and self.value != 0:
            span = max(2.0, min(1.0, abs(self.value) / self.max) * (mid - 1)); up = self.value > 0; p.setBrush(QtGui.QColor(T.UP if up else T.DOWN))
            p.drawRoundedRect(QtCore.QRectF(mid, y, span, th) if up else QtCore.QRectF(mid - span, y, span, th), th / 2, th / 2)
        p.setBrush(QtGui.QColor(120, 132, 150)); p.drawRect(QtCore.QRectF(mid - .5, y - 1, 1, th + 2))

class CountGlyph(QtWidgets.QWidget):
    """StrategyBoardUi.Glyph: held = ring + dot, waiting = clock hands, bought = arrow in, sold = arrow out."""
    def __init__(self, kind, color): super().__init__(); self.kind, self.color = kind, color; self.setFixedSize(13, 13)
    def paintEvent(self, e):
        p = QtGui.QPainter(self); p.setRenderHint(QtGui.QPainter.Antialiasing); w, h = self.width(), self.height(); cx, cy = w / 2.0, h / 2.0; pen = QtGui.QPen(QtGui.QColor(self.color), 1.5, QtCore.Qt.SolidLine, QtCore.Qt.RoundCap); rad = min(w, h) / 2.0 - 1.5
        p.setPen(pen); p.setBrush(QtCore.Qt.NoBrush); p.drawEllipse(QtCore.QPointF(cx, cy), rad, rad); L = lambda a, b, c, d: p.drawLine(QtCore.QPointF(a, b), QtCore.QPointF(c, d))
        if self.kind == 0: p.setBrush(QtGui.QColor(self.color)); p.drawEllipse(QtCore.QPointF(cx, cy), rad * .38, rad * .38)
        elif self.kind == 1: L(cx, cy, cx, cy - rad * .6); L(cx, cy, cx + rad * .45, cy)
        elif self.kind == 2: L(cx, cy - rad * .5, cx, cy + rad * .45); L(cx - rad * .4, cy + rad * .05, cx, cy + rad * .45); L(cx + rad * .4, cy + rad * .05, cx, cy + rad * .45)
        else: L(cx, cy + rad * .5, cx, cy - rad * .45); L(cx - rad * .4, cy - rad * .05, cx, cy - rad * .45); L(cx + rad * .4, cy - rad * .05, cx, cy - rad * .45)

class InsightGlyph(QtWidgets.QWidget):
    """StrategyInsights.Glyph: good = circle with a check, risk = triangle with a bar, watch = diamond with a dot, info = ring with a dot."""
    COLORS = {0: T.PROFIT, 1: T.LOSS, 2: "#70a6ff", 3: T.MUTED}
    def __init__(self, kind): super().__init__(); self.kind = kind; self.setFixedSize(26, 26)
    def paintEvent(self, e):
        p = QtGui.QPainter(self); p.setRenderHint(QtGui.QPainter.Antialiasing); w, h = self.width(), self.height(); cx, cy = w / 2.0, h / 2.0; rad = min(w, h) / 2.0 - 1; col = QtGui.QColor(self.COLORS[self.kind])
        fill = QtGui.QColor(col); fill.setAlpha(0x33); pen = QtGui.QPen(col, 2, QtCore.Qt.SolidLine, QtCore.Qt.RoundCap, QtCore.Qt.RoundJoin); L = lambda a, b, c, d: p.drawLine(QtCore.QPointF(a, b), QtCore.QPointF(c, d))
        p.setBrush(fill); p.setPen(pen)
        if self.kind == 0: p.drawEllipse(QtCore.QPointF(cx, cy), rad, rad); L(cx - rad * .42, cy + rad * .02, cx - rad * .08, cy + rad * .38); L(cx - rad * .08, cy + rad * .38, cx + rad * .46, cy - rad * .32)
        elif self.kind == 1:
            p.drawPolygon(QtGui.QPolygonF([QtCore.QPointF(cx, cy - rad), QtCore.QPointF(cx + rad, cy + rad * .82), QtCore.QPointF(cx - rad, cy + rad * .82)])); L(cx, cy - rad * .28, cx, cy + rad * .20); p.drawPoint(QtCore.QPointF(cx, cy + rad * .52))
        elif self.kind == 2:
            p.drawPolygon(QtGui.QPolygonF([QtCore.QPointF(cx, cy - rad), QtCore.QPointF(cx + rad, cy), QtCore.QPointF(cx, cy + rad), QtCore.QPointF(cx - rad, cy)])); p.setBrush(col); p.setPen(QtCore.Qt.NoPen); p.drawEllipse(QtCore.QPointF(cx, cy), rad * .2, rad * .2)
        else: p.drawEllipse(QtCore.QPointF(cx, cy), rad, rad); L(cx, cy - rad * .05, cx, cy + rad * .45); p.drawPoint(QtCore.QPointF(cx, cy - rad * .42))

class PnlTrendChart(QtWidgets.QWidget):
    """PnlSparklineView: dated cumulative realized result. Header (caption left, latest value right), y-axis in full won, dashed grid, zero baseline, ONE line coloured by sign
    (drawn twice and clipped at the zero line), best / worst markers, halo on the latest value, first / last date under the axis."""
    def __init__(self, height=116): super().__init__(); self.values, self.timestamps, self.label = [], [], ""; self.setMinimumHeight(height); self.setFixedHeight(height)
    def set_series(self, series, label):
        vals = list(series.values) if series else []; tss = list(series.timestamps) if series else []
        if len(vals) > 160:
            n = len(vals); idxs = [int(i * (n - 1) / 159) for i in range(160)]
            vals = [vals[i] for i in idxs]
            if len(tss) == n: tss = [tss[i] for i in idxs]
        self.values = vals; self.timestamps = tss; self.label = label or ""; self.update()
    @staticmethod
    def _tick_date(ts):
        import datetime as dt
        return "날짜 없음" if ts <= 0 else dt.datetime.fromtimestamp(ts / 1000, M.KST).strftime("%m.%d")
    def _x(self, i, n, left, right):
        if n <= 1: return left + (right - left) * .5
        if len(self.timestamps) == n and self.timestamps[-1] > self.timestamps[0]: return left + (right - left) * (self.timestamps[i] - self.timestamps[0]) / float(self.timestamps[-1] - self.timestamps[0])
        return left + (right - left) * i / (n - 1.0)
    def _axis_labels(self, p, left, right, bottom):
        p.setFont(T.app_font(pt(12))); p.setPen(QtGui.QColor(T.MUTED)); first = self._tick_date(self.timestamps[0]) if self.timestamps else "날짜"
        p.drawText(QtCore.QPointF(left, bottom + 16), first)
        if len(self.timestamps) > 1: s = self._tick_date(self.timestamps[-1]); p.drawText(QtCore.QPointF(right - p.fontMetrics().horizontalAdvance(s), bottom + 16), s)
    def paintEvent(self, e):
        p = QtGui.QPainter(self); p.setRenderHint(QtGui.QPainter.Antialiasing); w, h = float(self.width()), float(self.height())
        if w <= 0 or h <= 0: return
        vals = [v for v in self.values if M.finite(v)]; has = len(self.values) > 0; last = self.values[-1] if has else 0.0
        line_color = QtGui.QColor("#ffc25b") if not has else QtGui.QColor(T.DOWN if last < 0 else T.UP)
        headline = M.signed_won(last) if has else "—"; sp = 15
        fm = QtGui.QFontMetrics(T.app_font(pt(sp), True))
        while fm.horizontalAdvance(headline) > w * .60 and sp > 12: sp -= .5; fm = QtGui.QFontMetrics(T.app_font(pt(sp), True))
        p.setFont(T.app_font(pt(sp), True)); p.setPen(line_color); hw = fm.horizontalAdvance(headline); p.drawText(QtCore.QPointF(w - 7 - hw, 17), headline)
        p.setFont(T.app_font(pt(12))); p.setPen(QtGui.QColor(215, 226, 239)); fm2 = p.fontMetrics(); cap = fm2.elidedText(self.label, QtCore.Qt.ElideRight, int(max(0, w - hw - 24))); p.drawText(QtCore.QPointF(6, 16), cap)
        axis_min = min([0.0] + vals); axis_max = max([0.0] + vals); fm3 = QtGui.QFontMetrics(T.app_font(pt(12)))
        left = min(w * .56, max(75.0, max(fm3.horizontalAdvance(M.won(axis_min)), fm3.horizontalAdvance(M.won(axis_max))) + 13)); right, top, bottom = w - 10, 35.0, h - 24
        if right <= left or bottom <= top: return
        if not has:
            p.setPen(QtGui.QPen(QtGui.QColor(T.LINE), .8)); p.drawLine(QtCore.QPointF(left, bottom), QtCore.QPointF(right, bottom)); p.setPen(QtGui.QColor("#ffc25b")); p.drawText(QtCore.QPointF(left + 3, top + (bottom - top) / 2), "실현손익 체결기록 없음"); self._axis_labels(p, left, right, bottom); return
        mn, mx = min(self.values[0], 0.0), max(self.values[0], 0.0)
        for v in self.values: mn, mx = min(mn, v), max(mx, v)
        if mx <= mn: mx = mn + 1; mn -= 1
        pad = (mx - mn) * .08; mn -= pad; mx += pad
        dash = QtGui.QPen(QtGui.QColor(T.LINE), .6); dash.setDashPattern([3, 4])
        for k in range(3):
            tick = mn + (mx - mn) * k / 2.0; y = bottom - (tick - mn) / (mx - mn) * (bottom - top); p.setPen(dash); p.drawLine(QtCore.QPointF(left, y), QtCore.QPointF(right, y))
            s = M.won(tick); f = 12.0; fmt = QtGui.QFontMetrics(T.app_font(pt(f)))
            while fmt.horizontalAdvance(s) > left - 7 and f > 10: f -= .4; fmt = QtGui.QFontMetrics(T.app_font(pt(f)))
            p.setFont(T.app_font(pt(f))); p.setPen(QtGui.QColor(T.MUTED)); p.drawText(QtCore.QPointF(left - 3 - fmt.horizontalAdvance(s), y + 3), s)
        n = len(self.values); xs = [self._x(i, n, left, right) for i in range(n)]; ys = [bottom - (v - mn) / (mx - mn) * (bottom - top) for v in self.values]; zero_y = bottom - (0 - mn) / (mx - mn) * (bottom - top)
        p.setPen(QtGui.QPen(QtGui.QColor(150, 162, 180, 150), .9)); p.drawLine(QtCore.QPointF(left, zero_y), QtCore.QPointF(right, zero_y))
        if n == 1:
            c = QtGui.QColor(T.DOWN if self.values[0] < 0 else T.UP); p.setPen(QtCore.Qt.NoPen); p.setBrush(QtGui.QColor(T.BG)); p.drawEllipse(QtCore.QPointF(xs[0], ys[0]), 5.2, 5.2); p.setBrush(c); p.drawEllipse(QtCore.QPointF(xs[0], ys[0]), 3.4, 3.4); self._axis_labels(p, left, right, bottom); return
        curve = QtGui.QPainterPath(QtCore.QPointF(xs[0], ys[0]))
        for i in range(1, n): mid = (xs[i - 1] + xs[i]) / 2.0; curve.cubicTo(QtCore.QPointF(mid, ys[i - 1]), QtCore.QPointF(mid, ys[i]), QtCore.QPointF(xs[i], ys[i]))
        area = QtGui.QPainterPath(curve); area.lineTo(xs[-1], zero_y); area.lineTo(xs[0], zero_y); area.closeSubpath()
        clip_top, clip_bottom = min(top, zero_y) - 6, max(bottom, zero_y) + 6
        for upper in (True, False):
            col = QtGui.QColor(T.UP if upper else T.DOWN); p.save()
            p.setClipRect(QtCore.QRectF(left - 8, clip_top, right - left + 16, zero_y - clip_top) if upper else QtCore.QRectF(left - 8, zero_y, right - left + 16, clip_bottom - zero_y))
            g = QtGui.QLinearGradient(0, min(top, zero_y), 0, zero_y) if upper else QtGui.QLinearGradient(0, zero_y, 0, max(bottom, zero_y)); a92, a0 = QtGui.QColor(col), QtGui.QColor(col); a92.setAlpha(92); a0.setAlpha(0)
            g.setColorAt(0, a92 if upper else a0); g.setColorAt(1, a0 if upper else a92); p.setPen(QtCore.Qt.NoPen); p.fillPath(area, g)
            p.setPen(QtGui.QPen(col, 2.4, QtCore.Qt.SolidLine, QtCore.Qt.RoundCap, QtCore.Qt.RoundJoin)); p.setBrush(QtCore.Qt.NoBrush); p.drawPath(curve); p.restore()
        hi = max(range(n), key=lambda i: self.values[i]); lo = min(range(n), key=lambda i: self.values[i]); p.setPen(QtCore.Qt.NoPen)
        f_ext = T.app_font(pt(10.5), True); fm_ext = QtGui.QFontMetricsF(f_ext)
        def _mark_ext(idx, is_hi):
            val = self.values[idx]; c = QtGui.QColor(T.UP if val >= 0 else T.DOWN)
            p.setPen(QtCore.Qt.NoPen); p.setBrush(QtGui.QColor(T.BG)); p.drawEllipse(QtCore.QPointF(xs[idx], ys[idx]), 5.2, 5.2)
            p.setBrush(c); p.drawEllipse(QtCore.QPointF(xs[idx], ys[idx]), 3.4, 3.4)
            dt_s = self._tick_date(self.timestamps[idx]) if len(self.timestamps) == n and self.timestamps[idx] > 0 else ""
            tag = ("최고 " if is_hi else "최저 ") + M.compact_won(round(val)) + "원" + (f" ({dt_s})" if dt_s else "")
            tw = fm_ext.horizontalAdvance(tag); tx = max(left + 2, min(right - tw - 2, xs[idx] - tw / 2.0))
            ty = max(top + 10, ys[idx] - 7) if is_hi else min(bottom - 2, ys[idx] + 14)
            p.setFont(f_ext); p.setPen(c); p.drawText(QtCore.QPointF(tx, ty), tag)
        _mark_ext(hi, True)
        if lo != hi: _mark_ext(lo, False)
        halo = QtGui.QColor(line_color); halo.setAlpha(60); p.setPen(QtCore.Qt.NoPen); p.setBrush(halo); p.drawEllipse(QtCore.QPointF(xs[-1], ys[-1]), 7, 7); p.setBrush(QtGui.QColor(T.BG)); p.drawEllipse(QtCore.QPointF(xs[-1], ys[-1]), 4.6, 4.6); p.setBrush(line_color); p.drawEllipse(QtCore.QPointF(xs[-1], ys[-1]), 3, 3)
        self._axis_labels(p, left, right, bottom)

class FoldPill(QtWidgets.QPushButton):
    """foldPill: '접기 ▴' (filled with the accent) / '펼치기 ▾' (outlined); the group keeps its container style (accent border when open, dim when folded)."""
    def __init__(self, folded, accent):
        super().__init__("펼치기  ▾" if folded else "접기  ▴"); self.setCursor(QtCore.Qt.PointingHandCursor); self.setFixedHeight(26); self.setFont(T.app_font(pt(11), True))
        if folded: self.setStyleSheet(f"QPushButton{{color:#b0bed0;background:#0c1016;border:1px solid {mcolor(accent, 150).name(QtGui.QColor.HexArgb)};border-radius:13px;padding:0 11px;}}")
        else: self.setStyleSheet(f"QPushButton{{color:#080c12;background:{accent};border:1px solid {accent};border-radius:13px;padding:0 11px;}}")
def fold_container_colors(folded, accent): return ("#0b0f15", T.LINE) if folded else (T.SURFACE, mcolor(accent, 190).name(QtGui.QColor.HexArgb))

class PriceLadder(QtWidgets.QWidget):
    """PriceLadderView: stop - buy price - first target on one bar with the current price dot; names above, price and percent below, stage note left / reward-risk right.
    Labels are spread so no two overlap; an unknown stop / target is a dashed open end with its note."""
    HEIGHT = 96
    def __init__(self): super().__init__(); self.stop = self.entry = self.target = self.current = float("nan"); self.notes = ("미확인", "", "", ""); self.setFixedHeight(self.HEIGHT)
    def set(self, stop, entry, target, current): self.stop, self.entry, self.target, self.current = stop, entry, target, current; self.update()
    def set_notes(self, stop_note, target_note, cap_left, cap_right): self.notes = (stop_note or "", target_note or "", cap_left or "", cap_right or ""); self.update()
    @staticmethod
    def spread(want, width, on, left, right, gap):
        n = len(want); c = list(want)
        for _ in range(8):
            for i in range(n):
                if on[i]: c[i] = max(left + width[i] / 2, min(right - width[i] / 2, c[i]))
            for i in range(n):
                for j in range(i + 1, n):
                    if not (on[i] and on[j]): continue
                    need = (width[i] + width[j]) / 2 + gap; have = c[j] - c[i]
                    if have < need: push = (need - have) / 2; c[i] -= push; c[j] += push
        for i in range(n):
            if on[i]: c[i] = max(left + width[i] / 2, min(right - width[i] / 2, c[i]))
        return c
    def paintEvent(self, e):
        p = QtGui.QPainter(self); p.setRenderHint(QtGui.QPainter.Antialiasing); w, h = float(self.width()), float(self.height())
        ok = lambda v: v == v and v > 0 and not math.isinf(v); left, right, th = 10.0, w - 10, 8.0; y_names = 12.0; y = 24 + th / 2; y_price = y + th / 2 + 15; y_pct = y_price + 12; y_now = y_pct + 18; y_cap = h - 4
        track = QtGui.QColor(40, 45, 54); p.setPen(QtCore.Qt.NoPen); sans = lambda sp, b=False: T.app_font(pt(sp), b)
        if not ok(self.entry):
            p.setBrush(track); p.drawRoundedRect(QtCore.QRectF(left, y - th / 2, right - left, th), th / 2, th / 2); p.setFont(sans(11)); p.setPen(QtGui.QColor(T.MUTED)); p.drawText(QtCore.QRectF(0, y + 8, w, 20), QtCore.Qt.AlignCenter, "매수가 확인 중"); return
        lo = hi = self.entry
        for v in (self.stop, self.target, self.current):
            if ok(v): lo, hi = min(lo, v), max(hi, v)
        if hi <= lo: hi, lo = lo * 1.01, lo * 0.99
        pad = (hi - lo) * .12; lo -= pad; hi += pad; X = lambda v: left + (v - lo) / (hi - lo) * (right - left); ex = X(self.entry)
        p.setBrush(track); p.drawRoundedRect(QtCore.QRectF(left, y - th / 2, right - left, th), th / 2, th / 2)
        def open_end(frm, to, col):
            pen = QtGui.QPen(mcolor(col, 150), 1.6); pen.setDashPattern([4, 4]); p.setPen(pen); p.drawLine(QtCore.QPointF(frm, y), QtCore.QPointF(to, y)); p.setPen(QtCore.Qt.NoPen)
        if ok(self.stop): sx = X(self.stop); p.setBrush(mcolor(T.DOWN, 170)); p.drawRoundedRect(QtCore.QRectF(min(sx, ex), y - th / 2, abs(ex - sx), th), th / 2, th / 2)
        else: open_end(ex, left, T.DOWN)
        if ok(self.target): tx = X(self.target); p.setBrush(mcolor(T.UP, 170)); p.drawRoundedRect(QtCore.QRectF(min(tx, ex), y - th / 2, abs(ex - tx), th), th / 2, th / 2)
        else: open_end(ex, right, T.UP)
        names, values, colors = ["손절", "매수", "목표"], [self.stop, self.entry, self.target], [T.DOWN, T.TEXT, T.UP]; known = [ok(v) for v in values]; xs = [0.0] * 3; ptxt = [""] * 3; pct = [""] * 3; drawn = [True] * 3
        for i in range(3):
            if known[i]: xs[i] = X(values[i]); ptxt[i] = M.price(values[i]); pct[i] = "" if i == 1 else f"{(values[i] / self.entry - 1.0) * 100.0:+.1f}%"
            else: xs[i] = left + 8 if i == 0 else right - 8; ptxt[i] = self.notes[0] if i == 0 else self.notes[1]; drawn[i] = i != 1 and bool(ptxt[i])
        fm = QtGui.QFontMetrics(sans(10.5)); wn = [fm.horizontalAdvance(n) for n in names]; nx = self.spread(xs, wn, [True] * 3, left, right, 4)
        for i in range(3):
            if known[i]: p.setPen(QtGui.QPen(QtGui.QColor(colors[i]), 2.0 if i == 1 else 1.6)); p.drawLine(QtCore.QPointF(xs[i], y - th / 2 - 3), QtCore.QPointF(xs[i], y + th / 2 + 3))
            p.setFont(sans(10.5)); p.setPen(QtGui.QColor(colors[i] if (known[i] or i == 1) else T.MUTED)); p.drawText(QtCore.QPointF(nx[i] - wn[i] / 2, y_names), names[i])
        fp, fq = QtGui.QFontMetrics(sans(11, True)), QtGui.QFontMetrics(sans(10)); wb = [max(fp.horizontalAdvance(ptxt[i]) if drawn[i] else 0, fq.horizontalAdvance(pct[i]) if drawn[i] else 0) for i in range(3)]; bx = self.spread(xs, wb, drawn, left, right, 6)
        for i in range(3):
            if not drawn[i]: continue
            p.setFont(sans(11, True)); p.setPen(QtGui.QColor(colors[i] if known[i] else T.MUTED)); a = fp.horizontalAdvance(ptxt[i]); p.drawText(QtCore.QPointF(bx[i] - a / 2, y_price), ptxt[i])
            if pct[i]: p.setFont(sans(10)); p.setPen(QtGui.QColor(T.MUTED)); b = fq.horizontalAdvance(pct[i]); p.drawText(QtCore.QPointF(bx[i] - b / 2, y_pct), pct[i])
        if ok(self.current):
            cx = X(self.current); tone = T.UP if self.current >= self.entry else T.DOWN; p.setPen(QtCore.Qt.NoPen); p.setBrush(mcolor(tone, 70)); p.drawEllipse(QtCore.QPointF(cx, y), 9, 9); p.setBrush(QtGui.QColor(T.BG)); p.drawEllipse(QtCore.QPointF(cx, y), 6.2, 6.2); p.setBrush(QtGui.QColor(tone)); p.drawEllipse(QtCore.QPointF(cx, y), 4.2, 4.2)
            label = "현재 " + M.price(self.current); fn = QtGui.QFontMetrics(sans(11, True)); half = fn.horizontalAdvance(label) / 2; tx = max(left + half, min(right - half, cx)); p.setFont(sans(11, True)); p.setPen(QtGui.QColor(tone)); p.drawText(QtCore.QPointF(tx - half, y_now), label)
        p.setFont(sans(10.5)); p.setPen(QtGui.QColor(T.MUTED)); fc = p.fontMetrics(); cl, cr = self.notes[2], self.notes[3]; wr = fc.horizontalAdvance(cr) if cr else 0
        if cr: p.drawText(QtCore.QPointF(right - wr, y_cap), cr)
        if cl and fc.horizontalAdvance(cl) + wr + 12 <= right - left: p.drawText(QtCore.QPointF(left, y_cap), cl)
