"""Drawn widgets, same draw logic as the phone's views (ShortBoardUi.BarView/SparkView, HoldingsOverviewUi.Donut, PremiumUi cards/pills)."""
import math
from PySide6 import QtCore, QtGui, QtWidgets
from . import theme as T
from .motion import Tween, decelerate, SOFT
from .rolling import RollLabel, zeros
from .. import model as M

def label(text="", pt=10.5, color=T.TEXT, bold=False, align=None, muted=False):
    l = RollLabel(text); l.setFont(T.app_font(pt, bold)); l.setStyleSheet(f"color:{T.MUTED if muted else color};background:transparent;border:none;")
    if align: l.setAlignment(align)
    return l

def card(layout_cls=QtWidgets.QVBoxLayout, margins=(14, 10, 14, 10), spacing=6):
    f = QtWidgets.QFrame(); f.setObjectName("card"); lay = layout_cls(f); lay.setContentsMargins(*margins); lay.setSpacing(spacing); return f, lay

class Pill(QtWidgets.QFrame):
    """확정 / 보유 / 금고 pill: tinted background (11% fill, 30% border) with APK count-up & live delta glow."""
    def __init__(self, name, value=float("nan")):
        super().__init__(); lay = QtWidgets.QHBoxLayout(self); lay.setContentsMargins(11, 3, 11, 3)
        self.k = label(name, 9.5, muted=True); self.v = label("—", 11, bold=True, align=QtCore.Qt.AlignRight | QtCore.Qt.AlignVCenter)
        lay.addWidget(self.k); lay.addWidget(self.v, 1); self.shown = None; self._tw = Tween(self); self._tw_flash = Tween(self)
        self.set(value, animate=False)
    def _apply_pill_style(self, col, boost=0.0):
        bg_a = int(28 + 38 * boost)
        bd_a = int(77 + 125 * boost)
        self.setStyleSheet(f"Pill{{background:{T.qc(col, bg_a).name(QtGui.QColor.HexArgb)};border:1px solid {T.qc(col, bd_a).name(QtGui.QColor.HexArgb)};border-radius:15px;}}")
    def set(self, v, animate=True):
        known = M.finite(v); col = T.tone(v, known)
        if known and self.shown is not None and self.v.text() != "—" and abs(self.shown - v) < .5: return
        self._apply_pill_style(col, 0.0)
        self.v.setStyleSheet(f"color:{col};background:transparent;border:none;")
        if not known: self.shown = None; self.v.setText("—"); return
        first_show = self.shown is None
        a = 0.0 if first_show else self.shown
        delta = v - a
        self.shown = v
        text = M.signed_won(v)
        if first_show and not animate: self.v.setText(text); return
        self.v.roll_to(text, abs(v) >= abs(a), from_text=zeros(text) if first_show else None)
        if not first_show and abs(delta) >= .5:
            fcol = T.PROFIT if delta > 0 else T.LOSS
            self._tw_flash.start(520, decelerate(1.4), lambda p: self._apply_pill_style(fcol if p < 0.7 else col, max(0.0, 1.0 - p)), lambda: self._apply_pill_style(col, 0.0))

class GlideLabel(RollLabel):
    """Big number whose digits roll from 0 (first show) or the last shown value to the new one, with a live direction pulse (HoldingsOverviewUi.glide)."""
    def __init__(self, pt=26, bold=True):
        super().__init__("—"); self.setFont(T.app_font(pt, bold)); self.shown = None; self._tw_pulse = Tween(self); self.val = float("nan")
    def _set_col(self, col, bg_alpha=0):
        if bg_alpha > 2:
            bg = T.qc(col, bg_alpha).name(QtGui.QColor.HexArgb)
            self.setStyleSheet(f"color:{col};background:{bg};border-radius:8px;padding:0px 4px;")
        else:
            self.setStyleSheet(f"color:{col};background:transparent;")
    def set(self, v, suffix="원", signed=True):
        self.val = v
        if not M.finite(v):
            if self.text() != "—": self.setText("—"); self._set_col(T.MUTED)
            self.shown = None; return
        if self.shown is not None and abs(self.shown - v) < .5: return
        col = T.tone(v); self._set_col(col)
        fmt = (lambda x: M.signed_n(x) + suffix) if signed else (lambda x: f"{round(x):,}{suffix}")
        first_show = self.shown is None
        a = 0.0 if first_show else self.shown
        delta = v - a
        self.shown = v
        text = fmt(v)
        self.roll_to(text, abs(v) >= abs(a), from_text=zeros(text) if first_show else None)
        if not first_show and abs(delta) >= .5:
            pcol = T.PROFIT if delta > 0 else T.LOSS
            self._tw_pulse.start(520, decelerate(1.4), lambda p: self._set_col(col, int(44 * (1.0 - p))), lambda: self._set_col(col, 0))

class PnlSplit(QtWidgets.QWidget):
    """Diverging 확정 / 보유 bars: losses left of the centre line, profits right, with visible minimum bar + exact won label."""
    VALUE_W = 96        # column of the amounts (0.3.42: the amount was drawn on the bar in the bar's own colour and could not be read)
    def __init__(self, rows=("확정", "보유")):
        super().__init__(); self.rows = [[r, float("nan"), 0.0] for r in rows]; self.scale = 1.0; self.setMinimumHeight(26 * len(rows)); self._tw = Tween(self)
        fm = QtGui.QFontMetrics(T.app_font(8.5)); self.name_w = max([0] + [fm.horizontalAdvance(r) + 10 for r in rows if r])
        self.amounts = []
        for _ in rows:
            a = label("", 8.6, color=T.TEXT, bold=True); a.setParent(self); a.setAlignment(QtCore.Qt.AlignRight | QtCore.Qt.AlignVCenter); self.amounts.append(a)
    def resizeEvent(self, e):
        super().resizeEvent(e)
        for i, a in enumerate(self.amounts): a.setGeometry(self.width() - self.VALUE_W, i * 26 + 1, self.VALUE_W - 2, 20)
    def _amounts(self, old_vals, animate):
        for a, r, old in zip(self.amounts, self.rows, old_vals):
            v = r[1]
            if not M.finite(v): a.setText(""); continue
            text = M.signed_won(v)
            if M.finite(old) and a.text(): a.roll_to(text, abs(v) >= abs(old))
            elif animate: a.roll_to(text, True, from_text=zeros(text))
            else: a.setText(text)
    def set(self, values, scale, animate=True):
        old_vals = [r[1] for r in self.rows]; old = [r[2] for r in self.rows]; self.scale = max(scale, 1.0)
        for r, v in zip(self.rows, values): r[1] = v
        tgt = [(0.0 if not M.finite(r[1]) else max(-1.0, min(1.0, r[1] / self.scale))) for r in self.rows]
        same_t = all(abs(a - b) < 1e-4 for a, b in zip(old, tgt))
        same_v = all((not M.finite(a) and not M.finite(b)) or (M.finite(a) and M.finite(b) and abs(a - b) < 0.5) for a, b in zip(old_vals, values))
        if same_t and same_v: return
        self._amounts(old_vals, animate)
        if not animate or same_t:
            [r.__setitem__(2, t) for r, t in zip(self.rows, tgt)]; self.update(); return
        def step(p):
            for r, a, b in zip(self.rows, old, tgt): r[2] = a + (b - a) * p
            self.update()
        self._tw.start(480, decelerate(1.7), step)
    def paintEvent(self, e):
        p = QtGui.QPainter(self); p.setRenderHint(QtGui.QPainter.Antialiasing); rh = 16
        left = float(self.name_w); right = max(left + 20.0, float(self.width() - self.VALUE_W - 4)); w = right - left; cx = left + w / 2
        for i, (name, v, shown) in enumerate(self.rows):
            top = 3 + i * 26; rect = QtCore.QRectF(left, top, w, rh); p.setPen(QtCore.Qt.NoPen); p.setBrush(T.qc((22, 28, 38))); p.drawRoundedRect(rect, rh / 2, rh / 2)
            ln = abs(shown) * w / 2
            if M.finite(v) and abs(v) >= 1.0 and ln < 5.0:
                ln = 5.0
            if ln > .5:
                pos = (v >= 0) if M.finite(v) else (shown >= 0)
                c = QtGui.QColor(T.PROFIT if pos else T.LOSS); x0, x1 = (cx, min(right, cx + ln)) if pos else (max(left, cx - ln), cx)
                g = QtGui.QLinearGradient(x0, 0, x1, 0); a, b = (QtGui.QColor(c), QtGui.QColor(c)); a.setAlpha(0x77 if pos else 255); b.setAlpha(255 if pos else 0x77)
                g.setColorAt(0, a); g.setColorAt(1, b); p.setBrush(g); p.drawRoundedRect(QtCore.QRectF(x0, top, max(2.0, x1 - x0), rh), rh / 2, rh / 2)
            p.setPen(QtGui.QPen(T.qc((70, 82, 100)), 2)); p.drawLine(QtCore.QPointF(cx, top + 1), QtCore.QPointF(cx, top + rh - 1))
            if name: p.setPen(T.qc(T.MUTED)); p.setFont(T.app_font(8.5)); p.drawText(QtCore.QRectF(2, top - 1, left - 2, rh + 2), QtCore.Qt.AlignVCenter, name)

class Donut(QtWidgets.QWidget):
    """Holdings per strategy; sweep grows 0 -> 360 deg in 880 ms (Decelerate 1.5), animated total in the middle."""
    def __init__(self, slices=(), size=120):
        super().__init__(); self.slices = list(slices); self.progress = 1.0; self._sig = None; self.setFixedSize(size, size); self._tw = Tween(self)
    def set(self, slices, animate=True):
        new_slices = [(n, c, k) for n, c, k in slices]
        if new_slices == self._sig: return
        self._sig = new_slices; self.slices = new_slices; self.progress = 0.0 if animate else 1.0; self.update()
        if animate: self._tw.start(880, decelerate(1.5), lambda p: (setattr(self, "progress", p), self.update()))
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
        shown_n = int(round(total * self.progress)) if self.progress < 1.0 else total
        p.setPen(T.qc(T.TEXT)); p.setFont(T.app_font(20, True)); p.drawText(self.rect(), QtCore.Qt.AlignCenter, str(shown_n))

class Spark(QtWidgets.QWidget):
    """Cumulative profit line chart: APK left-to-right draw animation with glowing frontier dot, green >= 0, red < 0, X-axis dates, Y-axis profit ticks, high/low circle markers."""
    def __init__(self, height=130):
        super().__init__(); self.values = []; self.timestamps = []; self.progress = 1.0; self._sig = None
        self.setMinimumHeight(max(115, height)); self._tw = Tween(self)
    def set(self, values, animate=True, timestamps=None):
        vals = list(values)
        tss = list(timestamps) if timestamps is not None else []
        if len(vals) > 180:
            n = len(vals); idxs = [int(i * (n - 1) / 179) for i in range(180)]
            vals = [vals[i] for i in idxs]
            if len(tss) == n: tss = [tss[i] for i in idxs]
        sig = (len(vals), round(vals[0], 1) if vals else 0, round(vals[-1], 1) if vals else 0, round(min(vals), 1) if vals else 0, round(max(vals), 1) if vals else 0, tss[-1] if tss else 0)
        if sig == self._sig: return
        self._sig = sig
        self.values = vals; self.timestamps = tss if len(tss) == len(vals) else []
        if animate and len(vals) >= 2:
            self.progress = 0.0; self.update()
            self._tw.start(1000, SOFT, lambda p: (setattr(self, "progress", p), self.update()), delay_ms=self.DRAW_DELAY_MS)
        else:
            self._tw.stop(); self.progress = 1.0; self.update()
    DRAW_DELAY_MS = 320       # the card around the chart fades in first: drawing during that fade stuttered
    @staticmethod
    def tip_at(xs, ys, x):
        """Point of the polyline at horizontal position x."""
        if x <= xs[0]: return xs[0], ys[0]
        for i in range(1, len(xs)):
            if xs[i] >= x:
                span = xs[i] - xs[i - 1]; t = (x - xs[i - 1]) / span if span > 1e-9 else 1.0
                return x, ys[i - 1] + (ys[i] - ys[i - 1]) * t
        return xs[-1], ys[-1]
    @staticmethod
    def _fmt_date(ts):
        import datetime as dt
        if not ts or ts <= 0: return ""
        return dt.datetime.fromtimestamp(ts / 1000.0, M.KST).strftime("%m.%d")
    def paintEvent(self, e):
        n = len(self.values)
        p = QtGui.QPainter(self); p.setRenderHint(QtGui.QPainter.Antialiasing)
        w, h = float(self.width()), float(self.height())
        if w <= 20 or h <= 20: return
        left, right, top, bottom = 58.0, w - 12.0, 20.0, h - 22.0
        if n < 2 or right <= left or bottom <= top:
            p.setPen(T.qc(T.MUTED)); p.setFont(T.app_font(8.5))
            p.drawText(self.rect(), QtCore.Qt.AlignCenter, "체결이 쌓이면 수익 곡선이 표시됩니다"); return
        lo = min(0.0, min(self.values)); hi = max(0.0, max(self.values))
        if hi - lo < 1e-6: hi = lo + 1.0; lo -= 1.0
        pad = (hi - lo) * 0.10; lo -= pad; hi += pad
        def Y(v): return bottom - (v - lo) / (hi - lo) * (bottom - top)
        def X(i):
            if self.timestamps and self.timestamps[-1] > self.timestamps[0]:
                return left + (right - left) * (self.timestamps[i] - self.timestamps[0]) / float(self.timestamps[-1] - self.timestamps[0])
            return left + (right - left) * i / float(n - 1)
        # Y-axis grid & profit labels
        dash = QtGui.QPen(T.qc((42, 52, 68)), 1); dash.setDashPattern([4, 4])
        p.setFont(T.app_font(7.8))
        for frac in (0.0, 0.5, 1.0):
            tv = lo + (hi - lo) * frac; yy = Y(tv)
            p.setPen(dash); p.drawLine(QtCore.QPointF(left, yy), QtCore.QPointF(right, yy))
            p.setPen(T.qc(T.MUTED))
            lbl_y = "0원" if abs(tv) < 0.5 else M.compact_won(round(tv)) + "원"
            p.drawText(QtCore.QRectF(2, yy - 8, left - 6, 16), QtCore.Qt.AlignRight | QtCore.Qt.AlignVCenter, lbl_y)
        # Zero baseline
        y0 = Y(0.0)
        p.setPen(QtGui.QPen(T.qc((96, 110, 130)), 1.0)); p.drawLine(QtCore.QPointF(left, y0), QtCore.QPointF(right, y0))
        # Curve + area clipped horizontally by progress (0..1) and vertically at y0: green above 0, red below 0
        xs = [X(i) for i in range(n)]; ys = [Y(v) for v in self.values]
        reveal_x = left + (right - left) * max(0.0, min(1.0, self.progress))
        path = QtGui.QPainterPath(QtCore.QPointF(xs[0], ys[0]))
        for i in range(1, n): path.lineTo(QtCore.QPointF(xs[i], ys[i]))
        area = QtGui.QPainterPath(path); area.lineTo(xs[-1], y0); area.lineTo(xs[0], y0); area.closeSubpath()
        rw = max(0.0, (reveal_x - left) + 4.0)
        for upper in (True, False):
            col = QtGui.QColor(T.PROFIT if upper else T.LOSS)
            p.save()
            clip = QtCore.QRectF(left - 2, top - 10, rw, max(0.0, y0 - (top - 10))) if upper else QtCore.QRectF(left - 2, y0, rw, max(0.0, (bottom + 10) - y0))
            p.setClipRect(clip)
            g = QtGui.QLinearGradient(0, top if upper else y0, 0, y0 if upper else bottom)
            a0, a1 = QtGui.QColor(col), QtGui.QColor(col); a0.setAlpha(0x52); a1.setAlpha(0x04)
            g.setColorAt(0, a0 if upper else a1); g.setColorAt(1, a1 if upper else a0)
            p.setPen(QtCore.Qt.NoPen); p.fillPath(area, g)
            p.setPen(QtGui.QPen(col, 2.0, QtCore.Qt.SolidLine, QtCore.Qt.RoundCap, QtCore.Qt.RoundJoin))
            p.setBrush(QtCore.Qt.NoBrush); p.drawPath(path)
            p.restore()
        # Glowing frontier tip while drawing
        if 0.02 < self.progress < 0.995:
            tx, ty = self.tip_at(xs, ys, reveal_x)
            tc = QtGui.QColor(T.PROFIT if ty <= y0 else T.LOSS)
            halo = QtGui.QColor(tc); halo.setAlpha(90)
            p.setPen(QtCore.Qt.NoPen); p.setBrush(halo); p.drawEllipse(QtCore.QPointF(tx, ty), 7.0, 7.0)
            p.setBrush(tc); p.drawEllipse(QtCore.QPointF(tx, ty), 3.4, 3.4)
        # Highest & Lowest points pop in once sweep passes them
        hi_i = max(range(n), key=lambda i: self.values[i])
        lo_i = min(range(n), key=lambda i: self.values[i])
        f_tag = T.app_font(7.8, True); fm = QtGui.QFontMetricsF(f_tag)
        def _draw_ext(idx, is_hi):
            vx, vy, val = xs[idx], ys[idx], self.values[idx]
            if vx > reveal_x + 1.0: return
            c = QtGui.QColor(T.PROFIT if val >= 0 else T.LOSS)
            p.setPen(QtCore.Qt.NoPen); p.setBrush(QtGui.QColor(T.BG)); p.drawEllipse(QtCore.QPointF(vx, vy), 5.2, 5.2)
            p.setBrush(c); p.drawEllipse(QtCore.QPointF(vx, vy), 3.4, 3.4)
            dt_s = self._fmt_date(self.timestamps[idx]) if self.timestamps else ""
            prefix = "최고 " if is_hi else "최저 "
            tag = f"{prefix}{M.compact_won(round(val))}원" + (f" ({dt_s})" if dt_s else "")
            tw = fm.horizontalAdvance(tag)
            tx = max(left + 2, min(right - tw - 2, vx - tw / 2.0))
            ty = max(12.0, vy - 7.0) if is_hi else min(bottom - 2.0, vy + 14.0)
            p.setFont(f_tag); p.setPen(c); p.drawText(QtCore.QPointF(tx, ty), tag)
        _draw_ext(hi_i, True)
        if lo_i != hi_i:
            _draw_ext(lo_i, False)
        # X-axis date ticks (first, middle, last)
        p.setFont(T.app_font(7.8)); p.setPen(T.qc(T.MUTED))
        if self.timestamps:
            f_txt = self._fmt_date(self.timestamps[0]); l_txt = self._fmt_date(self.timestamps[-1])
            p.drawText(QtCore.QPointF(left, h - 5), f_txt)
            if n >= 3:
                m_txt = self._fmt_date(self.timestamps[n // 2])
                if m_txt and m_txt not in (f_txt, l_txt):
                    mw = p.fontMetrics().horizontalAdvance(m_txt)
                    p.drawText(QtCore.QPointF((left + right) / 2.0 - mw / 2.0, h - 5), m_txt)
            lw = p.fontMetrics().horizontalAdvance(l_txt)
            p.drawText(QtCore.QPointF(right - lw, h - 5), l_txt)

class PriceLadder(QtWidgets.QWidget):
    """Stop - buy price - first target with smooth animated current-price marker + halo."""
    def __init__(self):
        super().__init__(); self.v = (float("nan"),) * 4; self._cur_shown = float("nan"); self._tw = Tween(self); self.setFixedHeight(34)
    def set(self, stop, entry, target, current):
        old_cur = self._cur_shown
        self.v = (stop, entry, target, current)
        if not M.finite(current) or current <= 0:
            self._cur_shown = current; self.update(); return
        if not M.finite(old_cur) or old_cur <= 0 or abs(old_cur - current) / max(current, 1e-9) < 1e-5:
            self._cur_shown = current; self.update(); return
        self._tw.start(420, decelerate(1.7), lambda p: (setattr(self, "_cur_shown", old_cur + (current - old_cur) * p), self.update()))
    def paintEvent(self, e):
        stop, entry, target, cur = self.v
        shown_cur = self._cur_shown if M.finite(self._cur_shown) and self._cur_shown > 0 else cur
        pts = [x for x in (stop, entry, target, shown_cur) if M.finite(x) and x > 0]
        p = QtGui.QPainter(self); p.setRenderHint(QtGui.QPainter.Antialiasing); w = self.width(); y = 15
        p.setPen(QtGui.QPen(T.qc((40, 45, 54)), 4, QtCore.Qt.SolidLine, QtCore.Qt.RoundCap)); p.drawLine(6, y, w - 6, y)
        if len(pts) < 2: return
        lo, hi = min(pts), max(pts); span = (hi - lo) or 1.0; X = lambda v: 6 + (w - 12) * (v - lo) / span
        for v, c, txt in ((stop, T.LOSS, "손절"), (entry, "#9aa7b8", "매수"), (target, T.PROFIT, "목표")):
            if M.finite(v) and v > 0:
                p.setPen(QtGui.QPen(QtGui.QColor(c), 3)); p.drawLine(QtCore.QPointF(X(v), y - 7), QtCore.QPointF(X(v), y + 7))
                p.setPen(QtGui.QColor(c)); p.setFont(T.app_font(7.5)); p.drawText(QtCore.QPointF(min(max(0, X(v) - 9), w - 22), y + 20), txt)
        if M.finite(shown_cur) and shown_cur > 0:
            cx = X(shown_cur)
            p.setPen(QtCore.Qt.NoPen); p.setBrush(T.qc(T.TEXT, 55)); p.drawEllipse(QtCore.QPointF(cx, y), 8.0, 8.0)
            p.setBrush(QtGui.QColor(T.TEXT)); p.drawEllipse(QtCore.QPointF(cx, y), 4.6, 4.6)

def fade_in(widget, index=0, ms=280):
    """Entrance: lightweight fade on the soft curve, cleans up graphicsEffect on finish."""
    eff = QtWidgets.QGraphicsOpacityEffect(widget); eff.setOpacity(0.0); widget.setGraphicsEffect(eff); tw = Tween(widget)
    def step(p): eff.setOpacity(p)
    def done(): widget.setGraphicsEffect(None)
    tw.start(ms, SOFT, step, done, delay_ms=min(index, 12) * 35); widget._tw_fade = tw
