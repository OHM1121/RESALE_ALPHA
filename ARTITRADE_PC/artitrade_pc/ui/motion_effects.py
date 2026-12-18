"""Phone motions that need more than a number glide: page entrance (EntranceMotion), tap feedback (tapMotion), settings slide-in (the drawer's TranslateAnimation).
One graphics effect draws a widget with an offset, a scale and an opacity; all timings are wall-clock (motion.Tween), curves are Android's DecelerateInterpolator."""
from PySide6 import QtCore, QtGui, QtWidgets
from .motion import Tween, decelerate

class MotionEffect(QtWidgets.QGraphicsEffect):
    """Draws the source with translation (dx, dy px), uniform scale about its centre and opacity."""
    def __init__(self, parent=None, opacity=1.0, dx=0.0, dy=0.0, scale=1.0):
        super().__init__(parent); self._o, self._dx, self._dy, self._s = opacity, dx, dy, scale
    def set(self, opacity=None, dx=None, dy=None, scale=None):
        if opacity is not None: self._o = opacity
        if dx is not None: self._dx = dx
        if dy is not None: self._dy = dy
        if scale is not None: self._s = scale
        self.updateBoundingRect(); self.update()
    def values(self): return (self._o, self._dx, self._dy, self._s)
    def boundingRectFor(self, rect):
        """Room for the offset (the default would clip a moved copy)."""
        m = int(abs(self._dx) + abs(self._dy)) + 2; return QtCore.QRectF(rect).adjusted(-m, -m, m, m)
    def draw(self, painter):
        pm = self.sourcePixmap(QtCore.Qt.LogicalCoordinates)            # (PySide6: passing a pad mode here crashes, so the default is used)
        if pm.isNull(): self.drawSource(painter); return
        off = self.sourceBoundingRect(QtCore.Qt.LogicalCoordinates).topLeft(); painter.save(); painter.setOpacity(max(0.0, min(1.0, self._o)))
        if self._s != 1.0:
            c = QtCore.QPointF(off.x() + pm.width() / 2.0, off.y() + pm.height() / 2.0); painter.translate(c); painter.scale(self._s, self._s); painter.translate(-c)
        painter.drawPixmap(QtCore.QPointF(off.x() + self._dx, off.y() + self._dy), pm); painter.restore()

def _dp(w): return 1.0 * (w.devicePixelRatioF() if hasattr(w, "devicePixelRatioF") else 1.0)

def run(widget, ms, ease, frm, to, delay_ms=0, on_done=None, keep=False):
    """Animate MotionEffect values frm -> to (dicts of opacity/dx/dy/scale) on widget for ms; the effect is removed again at the end (a lingering effect slows painting)."""
    if widget.graphicsEffect() is not None and not isinstance(widget.graphicsEffect(), MotionEffect): return None       # another effect (e.g. the fade_in of widgets.py) owns it
    eff = widget.graphicsEffect() if isinstance(widget.graphicsEffect(), MotionEffect) else MotionEffect(widget); widget.setGraphicsEffect(eff); eff.set(**frm); tw = Tween(widget)
    def step(p): eff.set(**{k: frm[k] + (to[k] - frm[k]) * p for k in frm})
    def done():
        if not keep and widget.graphicsEffect() is eff: widget.setGraphicsEffect(None)       # keep=True: the pressed look stays until the release animation ends
        if on_done: on_done()
    widget._motion_tween = tw; tw.start(ms, ease, step, done, delay_ms=delay_ms); return tw

def entrance(container_layout_owner, count_max=12):
    """entranceMotion: the first 12 blocks of a page fade in and rise 10 dp, 26 ms apart, 220 ms each, Decelerate."""
    lay = container_layout_owner.layout() if hasattr(container_layout_owner, "layout") else None
    if lay is None: return 0
    n = 0
    for i in range(min(lay.count(), count_max)):
        it = lay.itemAt(i); w = it.widget() if it else None
        if w is None or not w.isVisible(): continue
        run(w, 220, decelerate(1.0), {"opacity": 0.0, "dy": 10.0}, {"opacity": 1.0, "dy": 0.0}, delay_ms=i * 26); n += 1
    return n

def slide_in_from_right(widget, width=None, ms=220):
    """The settings drawer: TranslateAnimation(width -> 0, 220 ms)."""
    run(widget, ms, decelerate(1.0), {"opacity": 1.0, "dx": float(width or widget.width() or 380)}, {"opacity": 1.0, "dx": 0.0})

class TapFilter(QtCore.QObject):
    """tapMotion: pressed = scale 0.975 + alpha 0.91 in 85 ms, released = back in 155 ms (Decelerate). Never swallows the event (click, long click, scroll stay)."""
    def eventFilter(self, obj, ev):
        t = ev.type()
        if t not in (QtCore.QEvent.MouseButtonPress, QtCore.QEvent.MouseButtonRelease): return False
        if not isinstance(obj, QtWidgets.QPushButton) and not getattr(obj, "tap_motion", False): return False
        if not obj.isEnabled(): return False
        pressed = t == QtCore.QEvent.MouseButtonPress; eff = obj.graphicsEffect()
        if eff is not None and not isinstance(eff, MotionEffect): return False
        cur = eff.values() if isinstance(eff, MotionEffect) else (1.0, 0.0, 0.0, 1.0)
        run(obj, 85 if pressed else 155, decelerate(1.0), {"opacity": cur[0], "scale": cur[3]}, {"opacity": 0.91 if pressed else 1.0, "scale": 0.975 if pressed else 1.0}, keep=pressed); return False

def install(win):
    """Called once by MainWindow: tap feedback everywhere, page entrance on every page change, settings slide-in."""
    app = QtWidgets.QApplication.instance(); win._tap_filter = TapFilter(win)
    if app is not None: app.installEventFilter(win._tap_filter)
    win._last_entrance = None
    def on_page(key):
        if key == win._last_entrance: return
        win._last_entrance = key; page = win.pages.get(key)
        body = (page.widget() if isinstance(page, QtWidgets.QScrollArea) else page) if page is not None else None
        if key == "settings" and page is not None: slide_in_from_right(page, ms=220); return
        if body is not None: QtCore.QTimer.singleShot(0, lambda b=body: entrance(b))
    win._on_page_motion = on_page
