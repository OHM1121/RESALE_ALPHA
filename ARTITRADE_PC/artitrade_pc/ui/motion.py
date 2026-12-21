"""Time-based animation (plan 3-12): value = f(elapsed / duration), independent of the monitor refresh rate. Android curves ported as formulas."""
from PySide6 import QtCore

def decelerate(f=1.0):
    """android.view.animation.DecelerateInterpolator(factor)"""
    return (lambda t: 1 - (1 - t) * (1 - t)) if f == 1.0 else (lambda t: 1 - (1 - t) ** (2 * f))

def path_interp(x1, y1, x2, y2):
    """android.view.animation.PathInterpolator(x1,y1,x2,y2): cubic bezier from (0,0) to (1,1), solved for x(t)=input by bisection."""
    def bez(a, b, t): return 3 * (1 - t) ** 2 * t * a + 3 * (1 - t) * t * t * b + t ** 3
    def f(x):
        if x <= 0: return 0.0
        if x >= 1: return 1.0
        lo, hi = 0.0, 1.0
        for _ in range(40):
            mid = (lo + hi) / 2
            if bez(x1, x2, mid) < x: lo = mid
            else: hi = mid
        return bez(y1, y2, (lo + hi) / 2)
    return f

SOFT = path_interp(0.2, 0.8, 0.2, 1.0)       # the phone's entrance curve
SPRING_OUT = path_interp(0.16, 1.0, 0.3, 1.0) # crisp expo-out curve for charts and bars

class Tween(QtCore.QObject):
    """Runs on_value(progress 0..1 after easing) for `ms` milliseconds using a monotonic clock, ~60 updates/s; a new start() replaces the old one."""
    def __init__(self, parent=None):
        super().__init__(parent); self._timer = QtCore.QTimer(self); self._timer.setInterval(16); self._timer.setTimerType(QtCore.Qt.PreciseTimer); self._timer.timeout.connect(self._tick)
        self._clock = QtCore.QElapsedTimer(); self._ms = 1; self._ease = decelerate(1); self._cb = None; self._done = None; self._delay = 0
    def start(self, ms, ease, on_value, on_done=None, delay_ms=0):
        self._ms, self._ease, self._cb, self._done, self._delay = max(1, ms), ease, on_value, on_done, delay_ms
        self._clock.start(); self._timer.start()
    def stop(self): self._timer.stop()
    def _tick(self):
        e = self._clock.elapsed() - self._delay
        if e < 0: return
        t = min(1.0, e / self._ms); self._cb(self._ease(t))
        if t >= 1.0:
            self._timer.stop()
            if self._done: self._done()
