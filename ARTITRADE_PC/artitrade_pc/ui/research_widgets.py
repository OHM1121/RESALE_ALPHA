"""Drawn widgets of the research / market area, same geometry as the phone's views:
ResearchScoreMatrixView, DonutMetricView, TradeRangeView, MarketRegimeGraphicView, AiReturnCompareV040, AiEvidenceFlowV046 (dp -> px with DP)."""
import math
from PySide6 import QtCore, QtGui, QtWidgets
from . import theme as T
from . import research_model as R
from .. import model as M

DP = 1.25     # 1 dp of the phone layout in PC pixels (14-inch laptop, 125 % scaling baseline)
def dp(v): return v * DP
def _c(rgb, a=255): return QtGui.QColor(rgb[0], rgb[1], rgb[2], a)
UP, DOWN, WARN = (62, 224, 181), (255, 119, 133), (255, 201, 94)
def zone(v): return UP if v >= 60 else WARN if v >= 40 else DOWN
def lighten(c, a): return tuple(int(x + (255 - x) * a) for x in c)
def darken(c, a): return tuple(int(x * (1 - a)) for x in c)
def with_alpha(c, a): return QtGui.QColor(c[0], c[1], c[2], a)

def _font(pt, bold=False): return T.app_font(pt, bold)

class DonutMetric(QtWidgets.QWidget):
    """DonutMetricView: ring (round caps) with a gradient arc in the 60+/40+/else colour zone, big centre text, title below."""
    def __init__(self): super().__init__(); self.value = M.NAN; self.title = ""; self.center = "—"; self.setMinimumHeight(int(dp(93)))
    def set_metric(self, title, value, center): self.title, self.value, self.center = title, value, center or "—"; self.update()
    def paintEvent(self, e):
        p = QtGui.QPainter(self); p.setRenderHint(QtGui.QPainter.Antialiasing); w, h = self.width(), self.height(); size = min(w, h) * .70; cx, cy = w / 2, h * .48; sw = max(10.0, size * .13)
        r = QtCore.QRectF(cx - size / 2, cy - size / 2, size, size); pen = QtGui.QPen(T.qc(T.LINE), sw); pen.setCapStyle(QtCore.Qt.RoundCap); p.setPen(pen); p.drawArc(r, -90 * 16, -360 * 16)
        if M.finite(self.value):
            sweep = max(0.0, min(100.0, self.value)) * 3.6; z = zone(self.value)
            if sweep > 8:
                g = QtGui.QConicalGradient(cx, cy, 90); g.setColorAt(0, _c(darken(z, .35))); g.setColorAt(max(.02, sweep / 360.0), _c(lighten(z, .12))); pen.setBrush(QtGui.QBrush(g))
            else: pen.setColor(_c(z))
            p.setPen(pen); p.drawArc(r, 90 * 16, int(-sweep * 16))
        p.setPen(_c((240, 247, 255))); p.setFont(_font(max(11.0, size * .13), True)); p.drawText(QtCore.QRectF(0, cy - sw * 1.2, w, sw * 2.4), QtCore.Qt.AlignCenter, self.center)
        p.setPen(_c((151, 160, 181))); p.setFont(_font(8.5)); p.drawText(QtCore.QRectF(0, cy + size / 2 + 2, w, 20), QtCore.Qt.AlignCenter, self.title)

class TradeRange(QtWidgets.QWidget):
    """TradeRangeView: range of observed post-candidate returns (never a profit plot); +-20 % around the centre line."""
    def __init__(self, low, high): super().__init__(); self.lo, self.hi = low, high; self.setFixedHeight(int(dp(25)))
    @staticmethod
    def point(v, center, span): return center + span * max(-.5, min(.5, v / 40.0))
    def paintEvent(self, e):
        w, h = self.width(), self.height()
        if w <= 0 or h <= 0: return
        p = QtGui.QPainter(self); p.setRenderHint(QtGui.QPainter.Antialiasing); left, right = dp(12), w - dp(12); center = (left + right) / 2; y = h * .54
        p.setPen(QtCore.Qt.NoPen); p.setBrush(_c((51, 63, 80))); p.drawRoundedRect(QtCore.QRectF(left, y - dp(2), right - left, dp(4)), dp(2), dp(2))
        p.setPen(QtGui.QPen(_c((114, 133, 157)), dp(1))); p.drawLine(QtCore.QPointF(center, dp(2)), QtCore.QPointF(center, h - dp(2)))
        lo, hi = M.finite(self.lo), M.finite(self.hi)
        if not lo and not hi: return
        x1 = self.point(self.lo, center, right - left) if lo else center; x2 = self.point(self.hi, center, right - left) if hi else center; a, b = min(x1, x2), max(x1, x2)
        p.setPen(QtCore.Qt.NoPen)
        for (x0, xe, col, grows_right) in ((a, center, DOWN, False), (center, b, UP, True)):
            if (x0 < center and not grows_right) or (xe > center and grows_right):
                g = QtGui.QLinearGradient(x0 if grows_right else xe, 0, xe if grows_right else x0, 0); g.setColorAt(0, _c(darken(col, .30))); g.setColorAt(1, _c(lighten(col, .18))); p.setBrush(g)
                p.drawRoundedRect(QtCore.QRectF(x0, y - dp(5), xe - x0, dp(10)), dp(4), dp(4))
        if lo: p.setBrush(_c((255, 177, 186))); p.drawEllipse(QtCore.QPointF(x1, y), dp(3), dp(3))
        if hi: p.setBrush(_c((154, 255, 222))); p.drawEllipse(QtCore.QPointF(x2, y), dp(3), dp(3))

class ScoreMatrix(QtWidgets.QWidget):
    """ResearchScoreMatrixView: one strategy, one candle frame, actual vs virtual hit shares per score band; double-click a band row/column -> popup."""
    band_double_tapped = QtCore.Signal(str, str, str)       # frame, band, side
    def __init__(self): super().__init__(); self.grid = R.ResearchScoreGrid(); self.frame = ""; self.title = ""; self.setMinimumHeight(int(dp(218))); self.setMinimumWidth(int(dp(190)))
    def set_grid(self, grid, frame, title):
        self.grid = grid or R.ResearchScoreGrid(); self.frame, self.title = frame or "", title or ""
        self.setFixedHeight(int(dp(246 if self.grid.cell(self.frame, R.NO_SCORE).signals > 0 else 218))); self.update()
    def _rows(self): return 6 if self.grid.any(self.frame) and self.grid.cell(self.frame, R.NO_SCORE).signals > 0 else 5
    def mouseDoubleClickEvent(self, ev):
        if self.width() < dp(190): return
        band = R.band_at_y(ev.position().y(), self.height(), DP, self._rows()); side = R.tap_side(ev.position().x(), self.width(), DP)
        if band and side: self.band_double_tapped.emit(self.frame, band, side)
    @staticmethod
    def shade(rate): return T.MUTED if not M.finite(rate) else "#4ad9a1" if rate >= 60 else "#f5ba64" if rate >= 40 else "#f86b7b"
    def _text(self, p, text, x, base, size, color, align, bold=False):
        p.setFont(_font(size * .78, bold)); p.setPen(QtGui.QColor(color)); fm = p.fontMetrics(); w = fm.horizontalAdvance(text)
        p.drawText(QtCore.QPointF(x if align == "l" else x - w if align == "r" else x - w / 2, base), text)
    def _rate(self, p, cell, actual, left, right, baseline):
        v = cell.actual_confirmed_share() if actual else cell.virtual_confirmed_share(); hit = cell.actual_hit if actual else cell.virtual_hit
        miss = cell.actual_miss if actual else cell.virtual_miss; pend = cell.actual_pending if actual else cell.virtual_pending
        pct = "—" if not M.finite(v) else f"{v:.0f}%"; detail = f"{hit}/{hit + miss + pend}" + (f" · 대기{pend}" if pend > 0 else ""); avail = right - left - dp(8)
        fm = QtGui.QFontMetricsF(_font(11 * .78))
        if fm.horizontalAdvance(detail) > avail: detail = f"{hit}/{hit + miss}"
        if fm.horizontalAdvance(detail) > avail: detail = f"N{hit + miss}"
        if fm.horizontalAdvance(detail) > avail: detail = ""
        cw = fm.horizontalAdvance(detail); pw = QtGui.QFontMetricsF(_font(14 * .78, True)).horizontalAdvance(pct); stacked = pw + cw > avail; accent = self.shade(v)
        self._text(p, pct, left + dp(3), baseline - dp(3) if stacked else baseline, 14, accent, "l", True); self._text(p, detail, right - dp(2), baseline + dp(7) if stacked else baseline, 11, T.MUTED, "r")
        top = baseline + dp(11 if stacked else 5); h = dp(3 if stacked else 5); p.setPen(QtCore.Qt.NoPen); p.setBrush(T.qc(T.LINE)); p.drawRoundedRect(QtCore.QRectF(left, top, right - left, h), dp(3), dp(3))
        if M.finite(v) and v > 0: p.setBrush(QtGui.QColor(accent)); p.drawRoundedRect(QtCore.QRectF(left, top, (right - left) * min(1.0, max(0.0, v / 100.0)), h), dp(3), dp(3))
    def paintEvent(self, e):
        p = QtGui.QPainter(self); p.setRenderHint(QtGui.QPainter.Antialiasing); w, h, pad = self.width(), self.height(), dp(10)
        p.setBrush(QtGui.QColor(T.SURFACE)); p.setPen(QtGui.QPen(QtGui.QColor(T.LINE), dp(.7))); p.drawRoundedRect(QtCore.QRectF(0, 0, w, h), dp(14), dp(14))
        if w < dp(190): return
        self._text(p, self.title, pad, dp(24), 16, "#e3efff", "l", True); self._text(p, f"N={self.grid.count_frame(self.frame)}" if self.grid.any(self.frame) else "N=0", w - pad, dp(24), 12, T.MUTED, "r")
        score_right = pad + dp(66); gap = dp(9); col = (w - score_right - pad - gap * 2) / 2.0; ax = score_right + gap; vx = ax + col + gap
        self._text(p, "점수", pad, dp(48), 12, T.MUTED, "l"); self._text(p, "실제 · 도달/전체", ax + dp(2), dp(48), 11, "#a8c7ec", "l"); self._text(p, "가상 · 도달/전체", vx + dp(2), dp(48), 11, "#9ad4bd", "l")
        rows = self._rows(); row_h = (h - dp(58) - pad) / rows
        for i in range(rows):
            y = dp(59) + i * row_h; mid = y + row_h * .48; band = R.BANDS[i]; cell = self.grid.cell(self.frame, band)
            if i % 2 == 0: p.setPen(QtCore.Qt.NoPen); p.setBrush(QtGui.QColor(T.SURFACE_HIGH)); p.drawRoundedRect(QtCore.QRectF(pad - dp(2), y, w - 2 * pad + dp(4), row_h - dp(1)), dp(5), dp(5))
            self._text(p, "—" if band == R.NO_SCORE else band, pad, mid + dp(3), 13, "#bac9e2", "l", True); self._rate(p, cell, True, ax, ax + col, mid); self._rate(p, cell, False, vx, vx + col, mid)

class MarketRegimeGauge(QtWidgets.QWidget):
    """MarketRegimeGraphicView, exact geometry: gradient track -100 .. +100, ticks at -50 / 0 / +50, bar from the centre to the score, caption + big value."""
    def __init__(self): super().__init__(); self.score = M.NAN; self.setFixedHeight(int(dp(105)))
    def set_score(self, snapshot): v = snapshot.get("score") if isinstance(snapshot, dict) else None; self.score = M.num({"s": v}, "s") if v is not None else M.NAN; self.update()
    def paintEvent(self, e):
        p = QtGui.QPainter(self); p.setRenderHint(QtGui.QPainter.Antialiasing); left, right = dp(13), self.width() - dp(13); w = max(1.0, right - left); top, height = dp(47), dp(22)
        g = QtGui.QLinearGradient(left, 0, right, 0); g.setColorAt(0, with_alpha(DOWN, 70)); g.setColorAt(.5, _c((30, 34, 46))); g.setColorAt(1, with_alpha(UP, 70)); p.setPen(QtCore.Qt.NoPen); p.setBrush(g); p.drawRoundedRect(QtCore.QRectF(left, top, w, height), dp(9), dp(9))
        for tick in (-50, 0, 50):
            tx = left + w * R.score_position(tick); p.setBrush(_c((150, 159, 182) if tick == 0 else (67, 72, 91))); hw = dp(1.0 if tick == 0 else .5); p.drawRect(QtCore.QRectF(tx - hw, top, hw * 2, height))
        def txt(s, size, x, y, color, heavy=False): p.setFont(_font(size * .8, heavy)); p.setPen(QtGui.QColor(color) if isinstance(color, str) else _c(color)); p.drawText(QtCore.QPointF(x, y), s)
        txt("시장 점수 (-100 ~ +100)", 12, left, dp(23), (177, 202, 230))
        if R.score_valid(self.score):
            col = (248, 116, 127) if self.score < 0 else (93, 218, 170) if self.score > 0 else (236, 193, 102); center = left + w * .5; end = left + w * R.score_position(self.score)
            bar = QtCore.QRectF(min(center, end), top, abs(end - center), height); p.setPen(QtCore.Qt.NoPen)
            gg = QtGui.QLinearGradient(center if self.score > 0 else center, 0, end, 0); gg.setColorAt(0, _c(darken(col, .30))); gg.setColorAt(1, _c(lighten(col, .18))); p.setBrush(gg)
            if self.score == 0: p.drawRect(QtCore.QRectF(center - dp(2), top, dp(4), height))
            else: p.drawRoundedRect(bar, dp(6), dp(6))
            p.setBrush(_c((240, 247, 255))); p.drawEllipse(QtCore.QPointF(end, top + height / 2), dp(3.5), dp(3.5)); txt(f"{self.score:+.1f} / ±100", 17, right - dp(125), dp(26), col, True)
        else: txt("자료 미수신", 14, right - dp(96), dp(26), (248, 180, 99))
        txt("-100", 10, left, top + height + dp(18), (133, 151, 174)); txt("0", 10, left + w * .5 - dp(3), top + height + dp(18), (133, 151, 174)); txt("+100", 10, right - dp(23), top + height + dp(18), (133, 151, 174))

class AiReturnCompare(QtWidgets.QWidget):
    """AiReturnCompareV040: two bars, observed vs avoided-entry scenario; never paints an unverified forecast."""
    def __init__(self): super().__init__(); self.before = self.scenario = None; self.verified = False; self.setFixedHeight(int(dp(89)))
    def set_result(self, effect):
        if not effect: self.before = self.scenario = None; self.verified = False
        else:
            self.before = effect.get("baseline_pct"); self.scenario = effect.get("scenario_pct"); self.verified = bool(effect.get("validated", False))
        self.update()
    def paintEvent(self, e):
        p = QtGui.QPainter(self); p.setRenderHint(QtGui.QPainter.Antialiasing); w = self.width()
        if w < 40: return
        if self.before is None or self.scenario is None: p.setPen(T.qc(T.MUTED)); p.setFont(_font(11.5)); p.drawText(QtCore.QPointF(dp(9), dp(43)), "종료 손익 축적 후 비교 가능"); return
        nums = [float(self.before), float(self.scenario)]; mx = max(.5, max(abs(n) for n in nums)); names = ["현재 성과", "조건 제외"]; tint = [(134, 168, 200), (78, 220, 176) if self.verified else (251, 190, 110)]
        left, right = dp(91), w - dp(82); size = max(20.0, right - left)
        for i in range(2):
            y = dp(22 + i * 40); p.setPen(T.qc(T.TEXT)); p.setFont(_font(10.5)); p.drawText(QtCore.QPointF(dp(4), y + dp(4)), names[i])
            p.setPen(QtCore.Qt.NoPen); p.setBrush(_c((48, 57, 70))); p.drawRoundedRect(QtCore.QRectF(left, y - dp(6), size, dp(13)), dp(5), dp(5))
            ratio = abs(nums[i]) / mx; p.setBrush(_c(tint[i]))
            if ratio > 0: p.drawRoundedRect(QtCore.QRectF(left, y - dp(6), ratio * size, dp(13)), dp(5), dp(5))
            p.setPen(_c((255, 135, 151) if nums[i] < 0 else (90, 222, 179))); p.setFont(_font(11.5)); s = f"{nums[i]:+.2f}%"; p.drawText(QtCore.QPointF(w - dp(3) - p.fontMetrics().horizontalAdvance(s), y + dp(4)), s)

class AiEvidenceFlow(QtWidgets.QWidget):
    """AiEvidenceFlowV046: signals -> real positions -> P&L verified, with open / unverified / virtual chips."""
    def __init__(self): super().__init__(); self.t = R.ai_flow_totals({}); self.setFixedHeight(int(dp(159)))
    def set_report(self, report): self.t = R.ai_flow_totals(report); self.update()
    def paintEvent(self, e):
        p = QtGui.QPainter(self); p.setRenderHint(QtGui.QPainter.Antialiasing); w, h = self.width(), self.height()
        if w < dp(210): return
        g = QtGui.QLinearGradient(0, 0, w, h); g.setColorAt(0, _c((20, 29, 43))); g.setColorAt(1, _c((12, 23, 28))); p.setPen(QtCore.Qt.NoPen); p.setBrush(g); p.drawRoundedRect(QtCore.QRectF(dp(1), dp(1), w - dp(2), h - dp(2)), dp(14), dp(14))
        pad, gap = dp(10), dp(11); tile = (w - 2 * pad - 2 * gap) / 3; top, bottom = dp(18), dp(96); names = ["관측 신호", "실제 포지션", "순손익 검증"]; nums = [self.t["signals"], self.t["positions"], self.t["verified"]]; colors = [(147, 191, 249), (86, 224, 182), (242, 202, 132)]
        def box(rect, fill, border): p.setBrush(_c(fill)); p.setPen(QtGui.QPen(_c(border), dp(1))); p.drawRoundedRect(rect, dp(10), dp(10))
        def write(s, x, y, size, color, heavy): p.setPen(_c(color)); p.setFont(_font(size * .8, heavy)); p.drawText(QtCore.QPointF(x - p.fontMetrics().horizontalAdvance(s) / 2, y), s)
        for i in range(3):
            left = pad + i * (tile + gap); box(QtCore.QRectF(left, top, tile, bottom - top), (24, 32, 43), (51, 64, 78)); write(f"{nums[i]:,}", left + tile / 2, top + dp(34), 23, colors[i], True); write(names[i], left + tile / 2, top + dp(58), 11, (194, 207, 225), False)
            if i < 2:
                x, y = left + tile + dp(2), top + dp(39); p.setPen(QtGui.QPen(_c((131, 154, 175)), dp(1.4))); p.drawLine(QtCore.QPointF(x, y), QtCore.QPointF(x + gap - dp(4), y)); p.drawLine(QtCore.QPointF(x + gap - dp(6), y - dp(3)), QtCore.QPointF(x + gap - dp(3), y)); p.drawLine(QtCore.QPointF(x + gap - dp(6), y + dp(3)), QtCore.QPointF(x + gap - dp(3), y))
        chip_y = dp(113); second = [f"보유 중 {self.t['open']}", f"손익 미확인 {self.t['unverified']}", f"별도 가상 {self.t['virtual']}" if self.t["virtual_available"] else "가상 해당 없음"]
        for i in range(3):
            left = pad + i * (tile + gap); box(QtCore.QRectF(left, chip_y, tile, dp(34)), (21, 26, 33), (43, 54, 63)); write(second[i], left + tile / 2, chip_y + dp(22), 10, (182, 156, 225) if i == 2 else (180, 191, 207), False)
