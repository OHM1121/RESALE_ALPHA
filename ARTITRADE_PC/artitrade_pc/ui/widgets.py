"""Drawn widgets, same draw logic as the phone's views (ShortBoardUi.BarView/SparkView, HoldingsOverviewUi.Donut, PremiumUi cards/pills)."""
import math
from PySide6 import QtCore, QtGui, QtWidgets
from . import theme as T
from .motion import Tween, decelerate, SOFT
from .. import model as M

def label(text="", pt=10.5, color=T.TEXT, bold=False, align=None, muted=False):
    l = QtWidgets.QLabel(text); l.setFont(T.app_font(pt, bold)); l.setStyleSheet(f"color:{T.MUTED if muted else color};background:transparent;border:none;")
    if align: l.setAlignment(align)
    return l

def card(layout_cls=QtWidgets.QVBoxLayout, margins=(14, 10, 14, 10), spacing=6):
    f = QtWidgets.QFrame(); f.setObjectName("card"); lay = layout_cls(f); lay.setContentsMargins(*margins); lay.setSpacing(spacing); return f, lay

class Pill(QtWidgets.QFrame):
    """확정 / 보유 / 금고 pill: tinted background (11% fill, 30% border) like PremiumUi.rounded."""
    def __init__(self, name, value=float("nan")):
        super().__init__(); lay = QtWidgets.QHBoxLayout(self); lay.setContentsMargins(11, 3, 11, 3)
        self.k = label(name, 9.5, muted=True); self.v = label("—", 11, bold=True, align=QtCore.Qt.AlignRight | QtCore.Qt.AlignVCenter)
        lay.addWidget(self.k); lay.addWidget(self.v, 1); self.shown = 0.0; self.set(value, animate=False); self._tw = Tween(self)
    def set(self, v, animate=True):
        known = M.finite(v); col = T.tone(v, known)
        if known and self.v.text() != "—" and abs(self.shown - v) < .5: return
        self.setStyleSheet(f"Pill{{background:{T.qc(col, 28).name(QtGui.QColor.HexArgb)};border:1px solid {T.qc(col, 77).name(QtGui.QColor.HexArgb)};border-radius:15px;}}")
        self.v.setStyleSheet(f"color:{col};background:transparent;border:none;")
        if not known: self.v.setText("—"); return
        a = self.shown if animate else v; self.shown = v
        if not animate or abs(a - v) < .5: self.v.setText(M.signed_won(v)); return
        ease = decelerate(1.6); self._tw.start(420, ease, lambda p: self.v.setText(M.signed_won(a + (v - a) * p)))

class GlideLabel(QtWidgets.QLabel):
    """Big number that glides from the last shown value to the new one (HoldingsOverviewUi.glide)."""
    def __init__(self, pt=26, bold=True): super().__init__("—"); self.setFont(T.app_font(pt, bold)); self.shown = None; self._tw = Tween(self); self.val = float("nan")
    def set(self, v, suffix="원", signed=True):
        self.val = v
        if not M.finite(v):
            if self.text() != "—": self.setText("—"); self.setStyleSheet(f"color:{T.MUTED};background:transparent;")
            self.shown = None; return
        if self.shown is not None and abs(self.shown - v) < .5: return
        self.setStyleSheet(f"color:{T.tone(v)};background:transparent;")
        fmt = (lambda x: M.signed_n(x) + suffix) if signed else (lambda x: f"{round(x):,}{suffix}")
        a = v if self.shown is None else self.shown; self.shown = v
        if abs(a - v) < .5: self.setText(fmt(v)); return
        self._tw.start(420, decelerate(1.6), lambda p: self.setText(fmt(a + (v - a) * p)))

class PnlSplit(QtWidgets.QWidget):
    """Diverging 확정 / 보유 bars: losses left of the centre line, profits right, with visible minimum bar + exact won label."""
    def __init__(self, rows=("확정", "보유")): super().__init__(); self.rows = [[r, float("nan"), 0.0] for r in rows]; self.scale = 1.0; self.setMinimumHeight(26 * len(rows)); self._tw = Tween(self)
    def set(self, values, scale, animate=True):
        old_vals = [r[1] for r in self.rows]; old = [r[2] for r in self.rows]; self.scale = max(scale, 1.0)
        for r, v in zip(self.rows, values): r[1] = v
        tgt = [(0.0 if not M.finite(r[1]) else max(-1.0, min(1.0, r[1] / self.scale))) for r in self.rows]
        same_t = all(abs(a - b) < 1e-4 for a, b in zip(old, tgt))
        same_v = all((not M.finite(a) and not M.finite(b)) or (M.finite(a) and M.finite(b) and abs(a - b) < 0.5) for a, b in zip(old_vals, values))
        if same_t and same_v: return
        if not animate or same_t:
            [r.__setitem__(2, t) for r, t in zip(self.rows, tgt)]; self.update(); return
        def step(p):
            for r, a, b in zip(self.rows, old, tgt): r[2] = a + (b - a) * p
            self.update()
        self._tw.start(420, decelerate(1.7), step)
    def paintEvent(self, e):
        p = QtGui.QPainter(self); p.setRenderHint(QtGui.QPainter.Antialiasing); w = self.width(); rh = 16; cx = w / 2
        for i, (name, v, shown) in enumerate(self.rows):
            top = 3 + i * 26; rect = QtCore.QRectF(0, top, w, rh); p.setPen(QtCore.Qt.NoPen); p.setBrush(T.qc((22, 28, 38))); p.drawRoundedRect(rect, rh / 2, rh / 2)
            ln = abs(shown) * w / 2
            if M.finite(v) and abs(v) >= 1.0 and ln < 5.0:
                ln = 5.0
            if ln > .5:
                pos = (v >= 0) if M.finite(v) else (shown >= 0)
                c = QtGui.QColor(T.PROFIT if pos else T.LOSS); x0, x1 = (cx, min(w, cx + ln)) if pos else (max(0.0, cx - ln), cx)
                g = QtGui.QLinearGradient(x0, 0, x1, 0); a, b = (QtGui.QColor(c), QtGui.QColor(c)); a.setAlpha(0x77 if pos else 255); b.setAlpha(255 if pos else 0x77)
                g.setColorAt(0, a); g.setColorAt(1, b); p.setBrush(g); p.drawRoundedRect(QtCore.QRectF(x0, top, max(2.0, x1 - x0), rh), rh / 2, rh / 2)
            p.setPen(QtGui.QPen(T.qc((70, 82, 100)), 2)); p.drawLine(QtCore.QPointF(cx, top + 1), QtCore.QPointF(cx, top + rh - 1))
            p.setPen(T.qc(T.MUTED)); p.setFont(T.app_font(8.5)); p.drawText(QtCore.QRectF(6, top - 1, 56, rh + 2), QtCore.Qt.AlignVCenter, name)
            if M.finite(v):
                p.setPen(QtGui.QColor(T.PROFIT if v > 0 else T.LOSS if v < 0 else T.MUTED))
                p.setFont(T.app_font(8.2, True))
                p.drawText(QtCore.QRectF(w - 110, top - 1, 104, rh + 2), QtCore.Qt.AlignVCenter | QtCore.Qt.AlignRight, M.signed_won(v))

class Donut(QtWidgets.QWidget):
    """Holdings per strategy; sweep grows 0 -> 360 deg in 900 ms (Decelerate 1.5), total in the middle."""
    def __init__(self, slices=(), size=120): super().__init__(); self.slices = list(slices); self.progress = 1.0; self.setFixedSize(size, size); self._tw = Tween(self)
    def set(self, slices, animate=True):
        self.slices = [(n, c, k) for n, c, k in slices]; self.progress = 0.0 if animate else 1.0; self.update()
        if animate: self._tw.start(900, decelerate(1.5), lambda p: (setattr(self, "progress", p), self.update()))
    def paintEvent(self, e):
        p = QtGui.QPainter(self); p.setRenderHint(QtGui.QPainter.Antialiasing); w, h = self.width(), self.height(); sw = 10; s = sw / 2 + 1
        r = QtCore.QRectF(s, s, w - 2 * s, h - 2 * s); pen = QtGui.QPen(T.qc((24, 30, 40)), sw); pen.setCapStyle(QtCore.Qt.FlatCap); p.setPen(pen); p.drawEllipse(r)
        total = sum(k for _, _, k in self.slices); start = -90.0; sweep_all = 360 * self.progress; gap = 3.0 if len(self.slices) > 1 else 0.0
        if total > 0:
            for _, col, cnt in self.slices:
                if cnt <= 0: continue
                span = 360.0 * cnt / total; draw = max(0.0, min(span, sweep_all - (start + 90)) - gap)
                if draw > 0:
                    pen.setColor(QtGui.QColor(col)); p.setPen(pen); p.drawArc(r, int(-(start + gap / 2) * 16), int(-draw * 16))
                start += span
        p.setPen(T.qc(T.TEXT)); p.setFont(T.app_font(20, True)); p.drawText(self.rect(), QtCore.Qt.AlignCenter, str(total))

class Spark(QtWidgets.QWidget):
    """Cumulative result curve that draws itself left to right (SparkView): dashed zero line, area gradient, round-capped line, end dot."""
    def __init__(self, height=84): super().__init__(); self.values = []; self.progress = 1.0; self.setMinimumHeight(height); self._tw = Tween(self)
    def set(self, values, animate=True):
        vals = list(values)
        if len(vals) > 180:
            n = len(vals); vals = [vals[int(i * (n - 1) / 179)] for i in range(180)]
        self.values = vals; self.progress = 0.0 if animate else 1.0; self.update()
        if animate: self._tw.start(900, decelerate(1.4), lambda p: (setattr(self, "progress", p), self.update()))
    def paintEvent(self, e):
        n = len(self.values)
        if n < 2: return
        p = QtGui.QPainter(self); p.setRenderHint(QtGui.QPainter.Antialiasing); w, h, pad = self.width(), self.height(), 6.0
        lo, hi = min(0, min(self.values)), max(0, max(self.values)); hi = lo + 1 if hi - lo < 1e-9 else hi
        y0 = pad + (hi - 0) / (hi - lo) * (h - 2 * pad); pen = QtGui.QPen(T.qc((48, 58, 74)), 1); pen.setDashPattern([6, 5]); p.setPen(pen); p.drawLine(QtCore.QPointF(0, y0), QtCore.QPointF(w, y0))
        if self.progress <= .001: return
        pts = [(pad + (w - 2 * pad) * i / (n - 1), pad + (hi - v) / (hi - lo) * (h - 2 * pad)) for i, v in enumerate(self.values)]
        segs = [math.dist(pts[i], pts[i + 1]) for i in range(n - 1)]; goal = sum(segs) * self.progress; part = [pts[0]]; acc = 0.0
        for i, sg in enumerate(segs):
            if acc + sg >= goal:
                t = (goal - acc) / sg if sg else 0; a, b = pts[i], pts[i + 1]; part.append((a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)); break
            part.append(pts[i + 1]); acc += sg
        col = QtGui.QColor(T.PROFIT if self.values[-1] >= 0 else T.LOSS); path = QtGui.QPainterPath(QtCore.QPointF(*part[0])); [path.lineTo(QtCore.QPointF(*q)) for q in part[1:]]
        fill = QtGui.QPainterPath(path); fill.lineTo(part[-1][0], y0); fill.lineTo(pad, y0); fill.closeSubpath()
        g = QtGui.QLinearGradient(0, 0, 0, h); a0 = QtGui.QColor(col); a0.setAlpha(0x44); a1 = QtGui.QColor(col); a1.setAlpha(0); g.setColorAt(0, a0); g.setColorAt(1, a1)
        p.setPen(QtCore.Qt.NoPen); p.fillPath(fill, g); p.setPen(QtGui.QPen(col, 2, QtCore.Qt.SolidLine, QtCore.Qt.RoundCap, QtCore.Qt.RoundJoin)); p.setBrush(QtCore.Qt.NoBrush); p.drawPath(path)
        p.setPen(QtCore.Qt.NoPen); p.setBrush(col); p.drawEllipse(QtCore.QPointF(*part[-1]), 3.5, 3.5)

class PriceLadder(QtWidgets.QWidget):
    """Stop - buy price - first target with the current price on it (PriceLadderView, simplified: one row)."""
    def __init__(self): super().__init__(); self.v = (float("nan"),) * 4; self.setFixedHeight(34)
    def set(self, stop, entry, target, current): self.v = (stop, entry, target, current); self.update()
    def paintEvent(self, e):
        stop, entry, target, cur = self.v; pts = [x for x in (stop, entry, target, cur) if M.finite(x) and x > 0]
        p = QtGui.QPainter(self); p.setRenderHint(QtGui.QPainter.Antialiasing); w = self.width(); y = 15
        p.setPen(QtGui.QPen(T.qc((40, 45, 54)), 4, QtCore.Qt.SolidLine, QtCore.Qt.RoundCap)); p.drawLine(6, y, w - 6, y)
        if len(pts) < 2: return
        lo, hi = min(pts), max(pts); span = (hi - lo) or 1.0; X = lambda v: 6 + (w - 12) * (v - lo) / span
        for v, c, txt in ((stop, T.LOSS, "손절"), (entry, "#9aa7b8", "매수"), (target, T.PROFIT, "목표")):
            if M.finite(v) and v > 0:
                p.setPen(QtGui.QPen(QtGui.QColor(c), 3)); p.drawLine(QtCore.QPointF(X(v), y - 7), QtCore.QPointF(X(v), y + 7))
                p.setPen(QtGui.QColor(c)); p.setFont(T.app_font(7.5)); p.drawText(QtCore.QPointF(min(max(0, X(v) - 9), w - 22), y + 20), txt)
        if M.finite(cur) and cur > 0:
            p.setPen(QtCore.Qt.NoPen); p.setBrush(QtGui.QColor(T.TEXT)); p.drawEllipse(QtCore.QPointF(X(cur), y), 5, 5)

def fade_in(widget, index=0):
    """Entrance: fade + short lift on the soft curve, 460 ms, 50 ms stagger (IntegratedBoardUi.rise)."""
    eff = QtWidgets.QGraphicsOpacityEffect(widget); eff.setOpacity(0.0); widget.setGraphicsEffect(eff); tw = Tween(widget)
    def step(p): eff.setOpacity(p)
    def done(): widget.setGraphicsEffect(None)
    tw.start(460, SOFT, step, done, delay_ms=min(index, 14) * 50); widget._tw_fade = tw
