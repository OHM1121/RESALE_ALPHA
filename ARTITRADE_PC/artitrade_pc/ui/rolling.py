"""Odometer numbers (0.3.42, owner 12-21): when a number changes, every digit column rolls on its own through the digits between the old and the new value
(1 > 2 > 3); a wide jump skips some (1 > 3 > 7 > 9). The label's text() is always the new value - only the painting is in motion."""
import math
from PySide6 import QtCore, QtGui, QtWidgets
from .motion import Tween, decelerate

ROLL_MS = 450        # 0.3.43: was 700; the new figure is readable sooner

def digit_path(a, b, rising):
    """Digits one column shows from a to b (both ends included), upwards when the number grows."""
    d = (b - a) % 10 if rising else (a - b) % 10
    if d == 0: return [b]
    offsets = range(d + 1) if d <= 4 else (0, 2, d - 2, d)
    return [(a + o) % 10 if rising else (a - o) % 10 for o in offsets]

def plan_roll(old, new, rising):
    """One list of glyphs per character of `new` (columns aligned from the right, so 원 / % and the units digit stay in place); the first glyph is what is on screen now."""
    shift = len(old) - len(new); out = []
    for i, ch in enumerate(new):
        j = i + shift; was = old[j] if 0 <= j < len(old) else ""
        if was == ch: out.append([ch])
        elif was.isdigit() and ch.isdigit(): out.append([str(x) for x in digit_path(int(was), int(ch), rising)])
        else: out.append([was, ch])
    return out

def zeros(text):
    """The same shape with every digit 0: what a number rolls up from on its first appearance."""
    return "".join("0" if c.isdigit() else c for c in text)

class RollLabel(QtWidgets.QLabel):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs); self._cells = None; self._progress = 1.0; self._rising = True; self._roll_tw = None; self._geom = None
    def setText(self, text):
        if self._cells is not None:
            self._cells = None; self._roll_tw.stop()
        super().setText(text); self.update()
    def shown_text(self):
        """What the eye sees now (mid-roll: the nearest glyph of every column), so that a value arriving during a roll continues from there."""
        if self._cells is None: return self.text()
        return "".join(seq[int(round(self._progress * (len(seq) - 1)))] for seq in self._cells)
    def roll_to(self, text, rising=True, from_text=None, ms=ROLL_MS):
        old = self.shown_text() if from_text is None else from_text
        self.setText(text)
        if old == text or not any(c.isdigit() for c in text) or self.wordWrap(): return
        self._cells = plan_roll(old, text, rising); self._geom = None; self._rising = rising; self._progress = 0.0
        if self._roll_tw is None: self._roll_tw = Tween(self)
        self._roll_tw.start(ms, decelerate(1.5), self._roll_step, self._roll_done)
    def rolling(self): return self._cells is not None
    def _roll_step(self, p): self._progress = p; self.update()
    def _roll_done(self): self._cells = None; self.update()
    def _layout(self):
        """Positions for this roll, measured once: (still text runs, rolling columns, clip top, line height, baseline)."""
        key = (self.width(), self.height())
        if self._geom is not None and self._geom[0] == key: return self._geom[1]
        fm = QtGui.QFontMetricsF(self.font()); text = self.text(); r = QtCore.QRectF(self.contentsRect()); total = fm.horizontalAdvance(text); al = self.alignment()
        x = r.left() + (r.width() - total if al & QtCore.Qt.AlignRight else (r.width() - total) / 2 if al & QtCore.Qt.AlignHCenter else 0.0)
        line = fm.height(); top = r.top() + (r.height() - line) / 2; base = top + fm.ascent()
        edges = [x + fm.horizontalAdvance(text[:i]) for i in range(len(text) + 1)]
        still, moving, run = [], [], None
        for i, seq in enumerate(self._cells):
            if len(seq) == 1:
                if run is None: run = i
                continue
            if run is not None: still.append((edges[run], text[run:i])); run = None
            w = edges[i + 1] - edges[i]
            moving.append((QtCore.QRectF(edges[i] - 1, top, w + 2, line), seq, [edges[i] + (w - fm.horizontalAdvance(g)) / 2 for g in seq]))
        if run is not None: still.append((edges[run], text[run:]))
        out = (still, moving, line, base); self._geom = (key, out); return out
    def paintEvent(self, e):
        if self._cells is None: return super().paintEvent(e)
        p = QtGui.QPainter(self); p.setRenderHint(QtGui.QPainter.TextAntialiasing)
        opt = QtWidgets.QStyleOption(); opt.initFrom(self); self.style().drawPrimitive(QtWidgets.QStyle.PE_Widget, opt, p, self)   # stylesheet background / border
        p.setFont(self.font()); p.setPen(self.palette().color(self.foregroundRole()))
        still, moving, line, base = self._layout(); way = 1 if self._rising else -1
        for x, chars in still: p.drawText(QtCore.QPointF(x, base), chars)
        for clip, seq, lefts in moving:
            pos = self._progress * (len(seq) - 1); k = min(int(pos), len(seq) - 1); frac = pos - k
            p.save(); p.setClipRect(clip)
            for n, off in ((k, -frac), (k + 1, 1.0 - frac)):
                if n < len(seq) and seq[n]: p.drawText(QtCore.QPointF(lefts[n], base + way * off * line), seq[n])
            p.restore()

_MEMORY = {}

def roll_remembered(lbl, key, value):
    """For cards that are rebuilt with every data change: `lbl` already shows the new text; roll it from what the same key showed before."""
    new = lbl.text(); old = _MEMORY.get(key); _MEMORY[key] = (new, value)
    if old is None or old[0] == new: return
    known = all(isinstance(v, (int, float)) and math.isfinite(v) for v in (value, old[1]))
    lbl.roll_to(new, abs(value) >= abs(old[1]) if known else True, from_text=old[0])
