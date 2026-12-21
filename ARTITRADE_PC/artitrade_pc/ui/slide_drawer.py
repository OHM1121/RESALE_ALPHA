"""A panel that slides down from under the block above it (0.3.42: the trade history of a calendar day). The content keeps its full height and moves
from above into view while the drawer grows, so nothing is squeezed during the motion."""
from PySide6 import QtWidgets
from .motion import Tween, decelerate

class SlideDrawer(QtWidgets.QWidget):
    def __init__(self):
        super().__init__(); self.content = None; self.h = 0; self.opened = False; self._tw = Tween(self); self.setFixedHeight(0); self.hide()
    def full_height(self):
        c = self.content
        if c is None: return 0
        c.ensurePolished()
        h = c.heightForWidth(self.width()) if c.hasHeightForWidth() else -1
        return max(h, c.sizeHint().height(), c.minimumSizeHint().height())
    def set_content(self, widget):
        """Show `widget`; while open, the height follows the new content without a new slide."""
        if self.content is not None: self.content.hide(); self.content.setParent(None); self.content.deleteLater()
        self.content = widget; widget.setParent(self); widget.show()
        if self.opened and not self._tw._timer.isActive(): self._apply(self.full_height())
        else: self._place()
    def open(self):
        self.opened = True; self.show(); start = self.h
        def step(p): self._apply(int(round(start + (self.full_height() - start) * p)))
        self._tw.start(420, decelerate(1.8), step)
    def close_drawer(self):
        self.opened = False; start = self.h
        self._tw.start(280, decelerate(1.5), lambda p: self._apply(int(round(start * (1 - p)))), self.hide)
    def _apply(self, h):
        self.h = h; self.setFixedHeight(h); self._place()
    def _place(self):
        if self.content is None: return
        full = self.full_height(); self.content.setGeometry(0, self.h - full, self.width(), full)
    def resizeEvent(self, e):
        super().resizeEvent(e)
        if self.opened and not self._tw._timer.isActive() and self.full_height() != self.h: self._apply(self.full_height())
        else: self._place()
