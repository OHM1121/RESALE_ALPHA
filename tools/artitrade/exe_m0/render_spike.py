"""M0 render spike: the real draw code of ShortBoardUi.SparkView/BarView and HoldingsOverviewUi.Donut (same numbers,
colors, strokes, gradients) drawn by candidate A = skia-python and candidate B = Qt QPainter; pixel difference A vs B.
No phone reference image exists in the repo, so a diff to the phone is NOT measured here (see M0 results). Usage: render_spike.py <outdir>"""
import sys, math, os, pathlib
import numpy as np, skia
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6 import QtGui, QtCore
D = 2.625  # ASSUMPTION: S21+ default density (unconfirmed); dp->px
def dp(x): return x * D
PROFIT, LOSS, TEXT, BAR_TRACK = (67,223,175), (255,123,143), (243,247,251), (22,28,38)
VALUES = [0, 12000, 8000, 21000, 15000, 33000, 28000, 41000, 36000, 52000, 47000, 60500]
def decel(t, f): return 1 - (1 - t) ** (2 * f)           # android.view.animation.DecelerateInterpolator
W, H = int(dp(340)), int(dp(300)); OUT = pathlib.Path(sys.argv[1]); OUT.mkdir(parents=True, exist_ok=True)
# ---------- geometry shared by both (same arithmetic as the Java code) ----------
def spark_pts(w, h):
    pad = dp(6); lo, hi = min(0, min(VALUES)), max(0, max(VALUES)); y0 = pad + (hi - 0) / (hi - lo) * (h - 2 * pad)
    return [(pad + (w - 2 * pad) * i / (len(VALUES) - 1), pad + (hi - v) / (hi - lo) * (h - 2 * pad)) for i, v in enumerate(VALUES)], y0, pad
def segment(pts, frac):
    segs = [math.dist(pts[i], pts[i+1]) for i in range(len(pts)-1)]; goal = sum(segs) * frac; out = [pts[0]]; acc = 0
    for i, s in enumerate(segs):
        if acc + s >= goal:
            t = (goal - acc) / s if s else 0; a, b = pts[i], pts[i+1]; out.append((a[0] + (b[0]-a[0])*t, a[1] + (b[1]-a[1])*t)); return out
        out.append(pts[i+1]); acc += s
    return out
SPARK = (0, 0, W, int(dp(70))); BAR = (0, int(dp(90)), W, int(dp(14))); DONUT = (0, int(dp(120)), int(dp(120)), int(dp(120)))
BARS = [-0.6, 0.35, 0.9]; SLICES = [(3, (130,165,255)), (2, (63,222,176)), (1, (245,195,108))]
# ---------- candidate A: skia ----------
def argb(c, a=255): return skia.Color(c[0], c[1], c[2], a)
def draw_skia(progress):
    surf = skia.Surface(W, H); cv = surf.getCanvas(); cv.clear(skia.ColorBLACK)
    w, h = SPARK[2], SPARK[3]; pts, y0, pad = spark_pts(w, h)
    base = skia.Paint(AntiAlias=True, Color=argb((48,58,74)), StrokeWidth=dp(1), PathEffect=skia.DashPathEffect.Make([dp(6), dp(5)], 0))
    cv.drawLine(0, y0, w, y0, base)
    path = skia.Path(); path.moveTo(*pts[0]); [path.lineTo(*p) for p in pts[1:]]
    col = PROFIT; pm = skia.PathMeasure(path, False); L = pm.getLength(); part = skia.Path(); pm.getSegment(0, L * progress, part, True)
    pos = pm.getPosTan(L * progress)[0]
    fill = skia.Path(part); fill.lineTo(pos.x(), y0); fill.lineTo(pad, y0); fill.close()
    area = skia.Paint(AntiAlias=True, Shader=skia.GradientShader.MakeLinear([(0, 0), (0, h)], [skia.Color(*col, 0x44), skia.Color(*col, 0)], mode=skia.TileMode.kClamp))
    cv.drawPath(fill, area)
    line = skia.Paint(AntiAlias=True, Style=skia.Paint.kStroke_Style, StrokeWidth=dp(2), StrokeCap=skia.Paint.kRound_Cap, StrokeJoin=skia.Paint.kRound_Join, Color=argb(col))
    cv.drawPath(part, line); cv.drawCircle(pos.x(), pos.y(), dp(3.5), skia.Paint(AntiAlias=True, Color=argb(col)))
    # bars
    for k, v in enumerate(BARS):
        top = BAR[1] + k * dp(18); hh = BAR[3]; r = hh / 2; cx = W / 2; s = v * progress; ln = abs(s) * (W / 2)
        cv.drawRoundRect(skia.Rect(0, top, W, top + hh), r, r, skia.Paint(AntiAlias=True, Color=argb(BAR_TRACK)))
        if ln > 0.5:
            c = PROFIT if s >= 0 else LOSS; x0, x1 = (cx, cx + ln) if s >= 0 else (cx - ln, cx)
            cols = [skia.Color(*c, 0x66), argb(c)] if s >= 0 else [argb(c), skia.Color(*c, 0x66)]
            cv.drawRoundRect(skia.Rect(x0, top, x1, top + hh), r, r, skia.Paint(AntiAlias=True, Shader=skia.GradientShader.MakeLinear([(x0, 0), (x1, 0)], cols, mode=skia.TileMode.kClamp)))
        cv.drawLine(cx, top + 1, cx, top + hh - 1, skia.Paint(AntiAlias=True, Color=argb((70,82,100)), StrokeWidth=2))
    # donut
    x, y, dw, dh = DONUT; sw = dp(10); s = sw / 2 + 1; rect = skia.Rect(x + s, y + s, x + dw - s, y + dh - s)
    ring = skia.Paint(AntiAlias=True, Style=skia.Paint.kStroke_Style, StrokeWidth=sw, StrokeCap=skia.Paint.kButt_Cap, Color=argb((24,30,40)))
    cv.drawOval(rect, ring); total = sum(c for c, _ in SLICES); start = -90.0; sweep_all = 360 * progress; gap = 3.0
    for cnt, colr in SLICES:
        span = 360.0 * cnt / total; draw = max(0.0, min(span, sweep_all - (start + 90)) - gap)
        if draw > 0: ring.setColor(argb(colr)); cv.drawArc(rect, start + gap / 2, draw, False, ring)
        start += span
    font = skia.Font(skia.Typeface("DejaVu Sans", skia.FontStyle.Bold()), dp(24)); tp = skia.Paint(AntiAlias=True, Color=argb(TEXT))
    tw = font.measureText("6"); cv.drawString("6", x + dw / 2 - tw / 2, y + dh / 2 + dp(24) * 0.36, font, tp)
    return surf.makeImageSnapshot().toarray(colorType=skia.kRGBA_8888_ColorType, alphaType=skia.kUnpremul_AlphaType)[:, :, :3]
# ---------- candidate B: Qt QPainter ----------
def qc(c, a=255): return QtGui.QColor(c[0], c[1], c[2], a)
def draw_qt(progress):
    img = QtGui.QImage(W, H, QtGui.QImage.Format_ARGB32_Premultiplied); img.fill(QtGui.QColor(0, 0, 0)); p = QtGui.QPainter(img)
    p.setRenderHints(QtGui.QPainter.Antialiasing | QtGui.QPainter.TextAntialiasing)
    w, h = SPARK[2], SPARK[3]; pts, y0, pad = spark_pts(w, h)
    pen = QtGui.QPen(qc((48,58,74)), dp(1)); pen.setDashPattern([6, 5]); pen.setCapStyle(QtCore.Qt.FlatCap); p.setPen(pen); p.drawLine(QtCore.QPointF(0, y0), QtCore.QPointF(w, y0))
    part = segment(pts, progress); end = part[-1]; col = PROFIT
    fp = QtGui.QPainterPath(QtCore.QPointF(*part[0])); [fp.lineTo(QtCore.QPointF(*q)) for q in part[1:]]
    stroke_path = QtGui.QPainterPath(fp); fp.lineTo(end[0], y0); fp.lineTo(pad, y0); fp.closeSubpath()
    g = QtGui.QLinearGradient(0, 0, 0, h); g.setColorAt(0, qc(col, 0x44)); g.setColorAt(1, qc(col, 0)); p.setPen(QtCore.Qt.NoPen); p.fillPath(fp, QtGui.QBrush(g))
    lp = QtGui.QPen(qc(col), dp(2), QtCore.Qt.SolidLine, QtCore.Qt.RoundCap, QtCore.Qt.RoundJoin); p.setPen(lp); p.setBrush(QtCore.Qt.NoBrush); p.drawPath(stroke_path)
    p.setPen(QtCore.Qt.NoPen); p.setBrush(qc(col)); p.drawEllipse(QtCore.QPointF(*end), dp(3.5), dp(3.5))
    for k, v in enumerate(BARS):
        top = BAR[1] + k * dp(18); hh = BAR[3]; r = hh / 2; cx = W / 2; s = v * progress; ln = abs(s) * (W / 2)
        p.setPen(QtCore.Qt.NoPen); p.setBrush(qc(BAR_TRACK)); p.drawRoundedRect(QtCore.QRectF(0, top, W, hh), r, r)
        if ln > 0.5:
            c = PROFIT if s >= 0 else LOSS; x0, x1 = (cx, cx + ln) if s >= 0 else (cx - ln, cx)
            gg = QtGui.QLinearGradient(x0, 0, x1, 0); a, b = (qc(c, 0x66), qc(c)) if s >= 0 else (qc(c), qc(c, 0x66)); gg.setColorAt(0, a); gg.setColorAt(1, b)
            p.setBrush(QtGui.QBrush(gg)); p.drawRoundedRect(QtCore.QRectF(x0, top, x1 - x0, hh), r, r)
        p.setPen(QtGui.QPen(qc((70,82,100)), 2, QtCore.Qt.SolidLine, QtCore.Qt.FlatCap)); p.drawLine(QtCore.QPointF(cx, top + 1), QtCore.QPointF(cx, top + hh - 1))
    x, y, dw, dh = DONUT; sw = dp(10); s = sw / 2 + 1; rect = QtCore.QRectF(x + s, y + s, dw - 2 * s, dh - 2 * s)
    rp = QtGui.QPen(qc((24,30,40)), sw); rp.setCapStyle(QtCore.Qt.FlatCap); p.setPen(rp); p.setBrush(QtCore.Qt.NoBrush); p.drawEllipse(rect)
    total = sum(c for c, _ in SLICES); start = -90.0; sweep_all = 360 * progress; gap = 3.0
    for cnt, colr in SLICES:
        span = 360.0 * cnt / total; draw = max(0.0, min(span, sweep_all - (start + 90)) - gap)
        if draw > 0:
            ap = QtGui.QPen(qc(colr), sw); ap.setCapStyle(QtCore.Qt.FlatCap); p.setPen(ap); p.drawArc(rect, int(-(start + gap / 2) * 16), int(-draw * 16))  # Qt: CCW positive, 1/16 deg
        start += span
    f = QtGui.QFont("DejaVu Sans"); f.setPixelSize(int(dp(24))); f.setBold(True); p.setFont(f); p.setPen(qc(TEXT)); fm = QtGui.QFontMetricsF(f)
    p.drawText(QtCore.QPointF(x + dw / 2 - fm.horizontalAdvance("6") / 2, y + dh / 2 + dp(24) * 0.36), "6"); p.end()
    img = img.convertToFormat(QtGui.QImage.Format_RGB888); ptr = img.constBits(); arr = np.frombuffer(ptr, np.uint8).reshape(img.height(), img.bytesPerLine())[:, :img.width() * 3]
    return arr.reshape(img.height(), img.width(), 3).copy()
if __name__ == "__main__":
    from PIL import Image
    app = QtGui.QGuiApplication([])
    print(f"canvas {W}x{H}px (density {D}, ASSUMED); candidate A=skia-python {__import__('skia').__version__}, B=Qt {QtCore.qVersion()}")
    print("| 시점(애니메이션 t/지속시간, Decelerate) | 진행값 | 평균 절대 차이(0~255) | 8 초과 픽셀 % | 32 초과 픽셀 % | 최대 차이 |\n|---|---|---|---|---|---|")
    for t in (0.0, 0.25, 0.5, 1.0):
        pr = decel(t, 1.4) if t < 1 else 1.0; a, b = draw_skia(pr), draw_qt(pr); d = np.abs(a.astype(int) - b.astype(int)).max(axis=2)
        Image.fromarray(a).save(OUT / f"skia_t{int(t*100):03d}.png"); Image.fromarray(b).save(OUT / f"qt_t{int(t*100):03d}.png")
        Image.fromarray(np.clip(d * 4, 0, 255).astype(np.uint8)).save(OUT / f"diff_t{int(t*100):03d}.png")
        print(f"| {t:.2f} | {pr:.3f} | {np.abs(a.astype(int) - b.astype(int)).mean():.3f} | {(d > 8).mean() * 100:.2f} | {(d > 32).mean() * 100:.2f} | {d.max()} |")
