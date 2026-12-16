"""Qt widgets of the history screens: TradeCycleView / TradeGeometryView drawings, metric tiles, evidence strip, trade group card, flat row cards, pager, sortable table with the
phone's column menu (sort / filter / move / hide), table-options dialogs and persisted table preferences."""
import time
from PySide6 import QtCore, QtGui, QtWidgets
from .. import guard, model as M
from . import theme as T, history_core as H
from .widgets import label, card

def qcol(r, g, b, a=255): return QtGui.QColor(r, g, b, a)
UP, DOWN, WARN, TRACK = qcol(62, 224, 181), qcol(255, 119, 133), qcol(255, 201, 94), qcol(26, 30, 38)
TONE = {"wait": qcol(255, 201, 94), "unknown": qcol(160, 172, 190), "up": UP, "down": DOWN}
BUY_BG, BUY_FG, SELL_BG, SELL_FG = qcol(28, 72, 67), qcol(118, 245, 208), qcol(79, 34, 46), qcol(255, 174, 188)
def css(c, a=None): c = QtGui.QColor(c); c.setAlpha(c.alpha() if a is None else a); return c.name(QtGui.QColor.HexArgb)

def chip(text, bg, fg, pt=10.5, width=None):
    l = label(text, pt, bold=True, align=QtCore.Qt.AlignCenter); l.setStyleSheet(f"color:{css(fg)};background:{css(bg)};border-radius:10px;padding:3px 9px;")
    if width: l.setFixedWidth(width)
    return l

class MetricTile(QtWidgets.QFrame):
    """tradeMetricTile: a 11sp key over a 16sp value, centred, in a dark tile."""
    def __init__(self, key, value, highlight=False):
        super().__init__(); self.setStyleSheet(f"MetricTile{{background:#121821;border:1px solid #273445;border-radius:9px;}}"); lay = QtWidgets.QVBoxLayout(self); lay.setContentsMargins(8, 4, 6, 4); lay.setSpacing(0)
        self.key = label(key, 8.5, color="#97acc3", align=QtCore.Qt.AlignCenter); self.val = label(value, 11.5, color="#e3effc" if highlight else "#cddbec", bold=True, align=QtCore.Qt.AlignCenter); self.val.setTextInteractionFlags(QtCore.Qt.TextSelectableByMouse)
        lay.addWidget(self.key); lay.addWidget(self.val)

class TradeCycleView(QtWidgets.QWidget):
    """IntegratedVisualViews.TradeCycleView: buy node -> (dashed while open) line -> sell node, intermediate sells placed by time, duration pill in the middle."""
    def __init__(self): super().__init__(); self.setMinimumHeight(74); self.buy_time = self.sell_time = self.buy_price = self.sell_price = self.duration = ""; self.buy_at = 0; self.sell_ats = []; self.state = 0; self.rate = float("nan")
    def set(self, buy_time, buy_price, sell_time, sell_price, duration, buy_at, sell_ats, state, rate):
        self.buy_time, self.buy_price, self.sell_time, self.sell_price, self.duration, self.buy_at, self.sell_ats, self.state, self.rate = buy_time or "", buy_price or "", sell_time or "", sell_price or "", duration or "", buy_at, list(sell_ats or []), state, rate; self.update()
    def paintEvent(self, e):
        w, h = self.width(), self.height(); p = QtGui.QPainter(self); p.setRenderHint(QtGui.QPainter.Antialiasing)
        if w <= 0 or h <= 0: return
        left, right, y = 10.0, w - 10.0, h * .5; buy = qcol(112, 166, 255); tone = TONE["wait"] if self.state == 0 else TONE["unknown"] if not M.finite(self.rate) else (UP if self.rate >= 0 else DOWN)
        pen = QtGui.QPen(TRACK, 5, QtCore.Qt.SolidLine, QtCore.Qt.RoundCap); p.setPen(pen); p.drawLine(QtCore.QPointF(left, y), QtCore.QPointF(right, y))
        if self.state == 0:
            c = QtGui.QColor(buy); c.setAlpha(150); pen = QtGui.QPen(c, 2, QtCore.Qt.CustomDashLine, QtCore.Qt.RoundCap); pen.setDashPattern([2.5, 2.5]); p.setPen(pen); p.drawLine(QtCore.QPointF(left, y), QtCore.QPointF(right, y))
        else:
            g = QtGui.QLinearGradient(left, 0, right, 0); g.setColorAt(0, buy); g.setColorAt(1, tone); p.setPen(QtGui.QPen(QtGui.QBrush(g), 5, QtCore.Qt.SolidLine, QtCore.Qt.RoundCap)); p.drawLine(QtCore.QPointF(left, y), QtCore.QPointF(right, y))
        p.setPen(QtCore.Qt.NoPen); last = max([t for t in self.sell_ats if t > 0] or [0]); bg = QtGui.QColor(T.BG)
        if self.state != 0 and self.buy_at > 0 and last > self.buy_at:
            for t in self.sell_ats:
                if t <= 0 or t == last: continue
                x = left + (right - left) * min(1.0, max(0.0, (t - self.buy_at) / (last - self.buy_at))); p.setBrush(bg); p.drawEllipse(QtCore.QPointF(x, y), 6, 6); p.setBrush(tone); p.drawEllipse(QtCore.QPointF(x, y), 3.8, 3.8)
        p.setBrush(bg); p.drawEllipse(QtCore.QPointF(left, y), 9, 9); p.setBrush(buy); p.drawEllipse(QtCore.QPointF(left, y), 6.3, 6.3); p.setBrush(bg); p.drawEllipse(QtCore.QPointF(right, y), 9, 9)
        if self.state == 0: p.setBrush(QtCore.Qt.NoBrush); p.setPen(QtGui.QPen(tone, 2)); p.drawEllipse(QtCore.QPointF(right, y), 5.5, 5.5)
        else: p.setBrush(tone); p.drawEllipse(QtCore.QPointF(right, y), 6.3, 6.3)
        font = T.app_font(8.5); fb = T.app_font(8.5, True); half = (right - left) * .5 - 5; p.setFont(font); fm = QtGui.QFontMetricsF(font)
        def elide(t, f): return QtGui.QFontMetricsF(f).elidedText(t, QtCore.Qt.ElideRight, max(1, half))
        p.setPen(buy); p.drawText(QtCore.QPointF(left - 4, y - 16), elide("매수  " + self.buy_time, font)); p.setPen(QtGui.QColor(T.TEXT)); p.setFont(fb); p.drawText(QtCore.QPointF(left - 4, y + 30), elide(self.buy_price, fb))
        head = "보유 중" if self.state == 0 else ("일부 매도  " if self.state == 1 else "매도  ") + self.sell_time
        p.setFont(font); p.setPen(tone); t = elide(head, font); p.drawText(QtCore.QPointF(right + 4 - QtGui.QFontMetricsF(font).horizontalAdvance(t), y - 16), t)
        p.setFont(fb); p.setPen(QtGui.QColor(T.TEXT)); t = elide(self.sell_price, fb); p.drawText(QtCore.QPointF(right + 4 - QtGui.QFontMetricsF(fb).horizontalAdvance(t), y + 30), t)
        if self.duration:
            p.setFont(font); tw = fm.horizontalAdvance(self.duration) + 16; rect = QtCore.QRectF(w / 2 - tw / 2, y - 10, tw, 20); p.setPen(QtCore.Qt.NoPen); p.setBrush(QtGui.QColor(T.SURFACE_HIGH)); p.drawRoundedRect(rect, 10, 10); p.setPen(QtGui.QColor(T.MUTED)); p.drawText(rect, QtCore.Qt.AlignCenter, self.duration)

class TradeGeometryView(QtWidgets.QWidget):
    """Entry-to-mark / entry-to-exit comparison: zero is the fixed centre, profit extends right, loss left (+-20 % = half width). No claim when the rate is unknown."""
    def __init__(self, percent, known=True): super().__init__(); self.pct = percent; self.known = known and M.finite(percent); self.setFixedHeight(26)
    def paintEvent(self, e):
        w, h = self.width(), self.height(); p = QtGui.QPainter(self); p.setRenderHint(QtGui.QPainter.Antialiasing); left, right = 10.0, w - 10.0; center = (left + right) * .5; mid = h * .52; track = 5
        p.setPen(QtCore.Qt.NoPen); p.setBrush(qcol(40, 53, 70)); p.drawRoundedRect(QtCore.QRectF(left, mid - track / 2, right - left, track), track / 2, track / 2, )
        p.setPen(QtGui.QPen(qcol(96, 120, 145), 1)); p.drawLine(QtCore.QPointF(center, 3), QtCore.QPointF(center, h - 3))
        for i in (-2, -1, 1, 2): x = center + (right - left) * i / 5.0; p.setPen(QtGui.QPen(qcol(62, 76, 95), 1)); p.drawLine(QtCore.QPointF(x, mid - 3), QtCore.QPointF(x, mid + 3))
        if not self.known: return
        up = self.pct >= 0; reach = min(.5, abs(self.pct) / 20.0); end = center + (1 if up else -1) * reach * (right - left)
        if abs(end - center) < 3: end = center + (1 if up else -1) * 3
        col = UP if up else DOWN; g = QtGui.QLinearGradient(center if up else end, 0, end if up else center, 0); a, b = (col.darker(143), col.lighter(118)) if up else (col.lighter(118), col.darker(143)); g.setColorAt(0, a); g.setColorAt(1, b)
        p.setPen(QtCore.Qt.NoPen); p.setBrush(g); p.drawRoundedRect(QtCore.QRectF(min(center, end), mid - 5, abs(end - center), 10), 5, 5); p.setBrush(qcol(230, 240, 251)); p.drawEllipse(QtCore.QPointF(end, mid), 3.1, 3.1)

class SymbolLabel(QtWidgets.QLabel):
    """Symbol name; double-click or the context menu opens the exchange page (the phone: four quick taps, kept as well). Never triggers any trading action."""
    def __init__(self, text, row, market, pt=11.5):
        super().__init__(text); self.row, self.market = row, market; self.setFont(T.app_font(pt, True)); self.setStyleSheet(f"color:{T.TEXT};background:transparent;"); self.setCursor(QtCore.Qt.PointingHandCursor); self._taps = H.FourTap()
        self.setToolTip("더블클릭 또는 우클릭: 거래소 페이지 열기"); self.setContextMenuPolicy(QtCore.Qt.CustomContextMenu); self.customContextMenuRequested.connect(self._menu)
    def open_url(self):
        url = H.symbol_url(self.row, self.market)
        if url: QtGui.QDesktopServices.openUrl(QtCore.QUrl(url)); return True
        return False
    def mouseDoubleClickEvent(self, e): self.open_url()
    def mousePressEvent(self, e):
        if e.button() == QtCore.Qt.LeftButton and self._taps.tap(self.market + ":" + str(self.row.get("code") or self.row.get("market") or "").strip(), int(time.monotonic() * 1000)): self.open_url()
    def _menu(self, pos):
        m = QtWidgets.QMenu(self); a = m.addAction("거래소 페이지 열기 (" + ("네이버 금융" if self.market == "stock" else "업비트") + ")"); a.setEnabled(H.symbol_url(self.row, self.market) is not None); a.triggered.connect(self.open_url); m.exec(self.mapToGlobal(pos))

class PagerBar(QtWidgets.QWidget):
    """addHistoryPager: '시작~끝 / 전체건' with 이전 / 다음 (40 rows a page); hidden when everything fits one page."""
    changed = QtCore.Signal(int)
    def __init__(self): super().__init__(); lay = QtWidgets.QHBoxLayout(self); lay.setContentsMargins(0, 4, 0, 5); self.count = label("", 9.5, color="#9cb1cc"); self.prev = QtWidgets.QPushButton("이전"); self.next = QtWidgets.QPushButton("다음"); lay.addWidget(self.count, 1); lay.addWidget(self.prev); lay.addWidget(self.next); self.offset = 0; self.total = 0; self.prev.clicked.connect(lambda _=False: self._go(H.pager_previous(self.offset, self.total))); self.next.clicked.connect(lambda _=False: self._go(H.pager_next(self.offset, self.total)))
    def _go(self, off): self.offset = off; self.changed.emit(off)
    def set(self, offset, total):
        self.offset, self.total = offset, total; start = H.pager_start(offset, total); end = H.pager_end(start, total); self.setVisible(total > H.PAGE_SIZE); self.count.setText(f"{start + 1}~{end} / {total}건"); self.prev.setEnabled(start > 0); self.next.setEnabled(end < total)

# ------------------------------------------------------------------ table preferences + dialogs (tableQuery / saveTableQuery / editTableFilter / tableColumnMenu / tableOptionsDialog)
PREF_NAME = "artitrade_table_preferences_v036"
class TablePrefs:
    """One ColumnQuery per table id, kept in memory and saved to pc_state/prefs (the phone's artitrade_table_preferences_v036)."""
    _queries = {}
    @classmethod
    def query(cls, table_id, *fields):
        if table_id in cls._queries: return cls._queries[table_id]
        try: saved = guard.Prefs(PREF_NAME).get(table_id, "")
        except Exception: saved = ""
        q = H.ColumnQuery.from_saved(fields, saved); cls._queries[table_id] = q; return q
    @classmethod
    def save(cls, table_id, q):
        try: guard.Prefs(PREF_NAME).put(**{table_id: q.to_json()})
        except Exception: pass
    @classmethod
    def forget_memory(cls): cls._queries.clear()
def edit_table_filter(parent, table_id, q, key, redraw):
    text, ok = QtWidgets.QInputDialog.getText(parent, f"{H.human_column_name(key)} · 값 필터", "포함된 값 입력 (정확히 일치: =값, 비우면 해제)", text=q.filters.get(key, ""))
    if not ok: return
    q.set_filter(key, text); TablePrefs.save(table_id, q); redraw()
def table_column_menu(parent, pos, table_id, q, key, redraw):
    menu = QtWidgets.QMenu(parent); acts = [("오름차순 정렬", 0), ("내림차순 정렬", 1), ("값 필터 편집", 2), ("열 왼쪽으로", 3), ("열 오른쪽으로", 4), ("열 다시 표시" if key in q.hidden else "열 숨기기", 5), ("전체 필터 초기화", 6)]
    for text, a in acts: menu.addAction(text).triggered.connect(lambda _=False, a=a: apply_column_action(parent, table_id, q, key, a, redraw))
    menu.exec(pos)
def apply_column_action(parent, table_id, q, key, action, redraw):
    if action == 2: edit_table_filter(parent, table_id, q, key, redraw); return
    if action in (0, 1): q.sort_column = key; q.descending = action == 1
    elif action == 3: q.move(key, -1)
    elif action == 4: q.move(key, 1)
    elif action == 5: q.hide(key, key not in q.hidden)
    elif action == 6: q.filters.clear(); q.sort_column = ""; q.descending = False
    TablePrefs.save(table_id, q); redraw()
def table_options_dialog(parent, table_id, q, redraw):
    """'정렬·필터': first the column list (hidden / filtered / sorted marks), then the actions of the chosen column. Card lists only sort / filter; true tables (policy/, popup/) also hide / move."""
    choices = ["필터/정렬 초기화 · 모든 열 표시"] + [("[숨김] " if k in q.hidden else "") + H.human_column_name(k) + (" · 필터 중" if k in q.filters else "") + ((" · 내림차순" if q.descending else " · 오름차순") if q.sort_column == k else "") for k in q.order]
    picked, ok = QtWidgets.QInputDialog.getItem(parent, "표시 순서 · 정렬 · 필터", "열을 고르세요", choices, 0, False)
    if not ok: return
    w = choices.index(picked)
    if w == 0: q.filters.clear(); q.hidden.clear(); q.sort_column = ""; q.descending = False; TablePrefs.save(table_id, q); redraw(); return
    key = q.order[w - 1]; true_table = table_id.startswith("popup/") or table_id.startswith("policy/")
    actions = ["오름차순", "내림차순", "값 필터", "열 왼쪽으로", "열 오른쪽으로", "열 표시" if key in q.hidden else "열 숨김"] if true_table else ["오름차순 정렬", "내림차순 정렬", "값 필터"]
    a, ok = QtWidgets.QInputDialog.getItem(parent, H.human_column_name(key), "동작", actions, 0, False)
    if ok: apply_column_action(parent, table_id, q, key, actions.index(a), redraw)

class SortableTable(QtWidgets.QTableWidget):
    """Policy-history style true table: header click sorts (▲▼), right-click opens the column menu, a • marks a filtered column. Columns follow the ColumnQuery."""
    def __init__(self, table_id, q, labels, redraw):
        super().__init__(); self.table_id, self.q, self.labels, self.redraw = table_id, q, labels, redraw; self.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers); self.verticalHeader().hide(); self.setFont(T.app_font(9.5)); self.setWordWrap(True)
        self.horizontalHeader().setSectionsClickable(True); self.horizontalHeader().setContextMenuPolicy(QtCore.Qt.CustomContextMenu); self.horizontalHeader().customContextMenuRequested.connect(self._hmenu); self.horizontalHeader().sectionClicked.connect(self._click)
        self.horizontalHeader().setStretchLastSection(True)
    def header_text(self, key): return self.labels.get(key, key) + ((" ▼" if self.q.descending else " ▲") if key == self.q.sort_column else "") + (" •" if key in self.q.filters else "")
    def fill(self, columns, rows, colors=None):
        self.setColumnCount(len(columns)); self.setRowCount(len(rows)); self.columns = columns; self.setHorizontalHeaderLabels([self.header_text(c) for c in columns])
        for i, row in enumerate(rows):
            for j, c in enumerate(columns):
                it = QtWidgets.QTableWidgetItem(str(row.get(c, "미기록"))); col = (colors or (lambda c, v: None))(c, row.get(c))
                if col: it.setForeground(QtGui.QColor(col))
                self.setItem(i, j, it)
        self.resizeColumnsToContents(); self.resizeRowsToContents()
    def _click(self, i):
        if 0 <= i < len(getattr(self, "columns", [])): self.q.sort(self.columns[i]); TablePrefs.save(self.table_id, self.q); self.redraw()
    def _hmenu(self, pos):
        i = self.horizontalHeader().logicalIndexAt(pos)
        if 0 <= i < len(self.columns): table_column_menu(self, self.horizontalHeader().mapToGlobal(pos), self.table_id, self.q, self.columns[i], self.redraw)
