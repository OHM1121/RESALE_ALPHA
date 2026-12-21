"""통합 보유종목 layout (0.3.42, owner 12-21): strategies stand side by side instead of one per row. A strategy takes as many columns as it has cards
(at most the whole width); the next one fills the space left in an earlier row. A folded strategy takes one column."""
from PySide6 import QtCore, QtWidgets

def pack(wants, cols):
    """[(row, column, span)] for blocks that want `wants` columns in a grid of `cols` columns (first row with room wins)."""
    used, out = [], []
    for want in wants:
        span = max(1, min(want, cols))
        for row, taken in enumerate(used):
            if taken + span <= cols: break
        else:
            used.append(0); row = len(used) - 1
        out.append((row, used[row], span)); used[row] += span
    return out

class GroupBlock(QtWidgets.QWidget):
    """One strategy: head line, the summary card (shown when folded) and the holding cards in `span` columns."""
    def __init__(self, head, summary, cards, folded=False, gap=10):
        super().__init__(); self.cards = list(cards); self.span = 0; self.folded = False
        v = QtWidgets.QVBoxLayout(self); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(6); v.addWidget(head)
        self.summary = summary; v.addWidget(summary)
        self.holder = QtWidgets.QWidget(); self.grid = QtWidgets.QGridLayout(self.holder); self.grid.setContentsMargins(0, 0, 0, 0); self.grid.setSpacing(gap)
        v.addWidget(self.holder); v.addStretch(1)
        self.set_folded(folded)
    def set_folded(self, folded):
        self.folded = bool(folded); self.summary.setVisible(self.folded); self.holder.setVisible(not self.folded)
    def want(self): return 1 if self.folded else max(1, len(self.cards))
    def set_span(self, span):
        if span == self.span: return
        for c in range(self.span): self.grid.setColumnStretch(c, 0)
        self.span = span
        for card in self.cards: self.grid.removeWidget(card)
        for i, card in enumerate(self.cards): self.grid.addWidget(card, i // span, i % span, QtCore.Qt.AlignTop)
        for c in range(span): self.grid.setColumnStretch(c, 1)

class GroupBoard(QtWidgets.QWidget):
    MIN_COL = 318
    def __init__(self, gap=10):
        super().__init__(); self.gap = gap; self.blocks = []; self.cols = 0; self._plan = None
        self.grid = QtWidgets.QGridLayout(self); self.grid.setContentsMargins(0, 0, 0, 0); self.grid.setSpacing(gap)
        self.setMinimumWidth(1)        # the page decides the width; otherwise the columns of the last layout would hold the page wider than the window
    def set_blocks(self, blocks):
        for old in self.blocks: self.grid.removeWidget(old); old.setParent(None); old.deleteLater()
        self.blocks = list(blocks); self._plan = None; self.place()
    def column_width(self):
        """Never narrower than the widest card needs, so that nothing is cut off at the right edge."""
        return max([self.MIN_COL] + [c.minimumSizeHint().width() for b in self.blocks for c in b.cards])
    def columns(self): return max(1, (self.width() + self.gap) // (self.column_width() + self.gap))
    def place(self):
        cols = self.columns(); plan = pack([b.want() for b in self.blocks], cols)
        if plan == self._plan and cols == self.cols: return
        for c in range(max(self.cols, cols)): self.grid.setColumnStretch(c, 1 if c < cols else 0)
        self.cols, self._plan = cols, plan
        for block, (row, col, span) in zip(self.blocks, plan):
            self.grid.removeWidget(block); self.grid.addWidget(block, row, col, 1, span); block.set_span(span)
    def resizeEvent(self, e): super().resizeEvent(e); self.place()
