"""History feature: 체결이력 (trade groups with buys / sells / evidence), 보유 종목 · 대기 목록 detail lists, 정책이력 (policy history table) with the phone's filters, pager, table
preferences and trade evidence. Port of renderList / renderPolicyHistory and their helpers (see docs/artitrade/exe/parity_history.md)."""
import json, time
from PySide6 import QtCore, QtGui, QtWidgets
from .. import guard, model as M, paths, news_view as NV
from . import theme as T, history_core as H
from .widgets import label, card
from .pages import Page, clear_layout, heading, position_card, fold_all_button
from .history_bridge import EvidenceStore
from .history_widgets import PagerBar, TablePrefs, SortableTable, table_options_dialog, css
from .history_cards import trade_group_card, pending_card, holding_extra, small_button, accent_of

NAV_PREF = "artitrade_ui_navigation_v1"
FILTERS = {"stock": ["current", "all", "5m", "30m", "60m", "day", "gmo", "close"], "coin": ["current", "all", "5m", "30m", "60m", "day"]}
LIST_COLUMNS = ("name", "strategy", "side", "when", "buy", "current", "price", "qty", "pnl", "reason", "score", "status")
KIND_TITLE = {"positions": "보유 종목", "pending": "매수 대기", "executions": "체결 이력"}

def pause_state():
    """The engine's strategy pause answer as the shims keep it ({"result": '{"ok":true,"state":{...}}'}); {} when unknown."""
    try: return json.loads(json.loads((paths.state_dir() / "ma_wait_pause.json").read_text(encoding="utf-8"))["result"])
    except Exception: return {}

class Buckets:
    """prepareHistories, cached until the ledger records or the live stock quotes change."""
    def __init__(self): self.sig = None; self.value = {}
    def get(self, d):
        rec = d.get("records") or {}; snap = d.get("snapshot") or {}; live = (snap.get("stock_quote_live_v086") or {}).get("revision", "")
        sig = (id(rec), live)
        if sig != self.sig: self.value = H.prepare_histories(rec, snap); self.sig = sig
        return self.value

class _Base(Page):
    sell_requested = QtCore.Signal(object, str, str); buy_now_requested = QtCore.Signal(str); detail_requested = QtCore.Signal(object, str, str, str)
    def __init__(self, win, store, buckets):
        super().__init__(); self.win, self.store, self.buckets = win, store, buckets; self.data = None; self._sig = None
        self.market = "coin"; self.offset = 0; self.context = ""; self.expanded_groups = set(); self.expanded_evidence = set()
        self.control_row = QtWidgets.QHBoxLayout(); self.col.addLayout(self.control_row); self.body = QtWidgets.QVBoxLayout(); self.body.setSpacing(6); self.col.addLayout(self.body); self.col.addStretch(1)
        store.changed.connect(self.rerender)
    def rerender(self, *_):
        self._sig = None
        if self.data is not None and self.isVisible(): self.render()
    def _keep_scroll(self, fn):
        bar = self.verticalScrollBar(); pos = bar.value(); fn(); QtCore.QTimer.singleShot(0, lambda: bar.setValue(pos))
    def toggle_group(self, key):
        (self.expanded_groups.discard if key in self.expanded_groups else self.expanded_groups.add)(key); self._sig = None; self._keep_scroll(self.render)
    def toggle_evidence(self, fill):
        key = H.trade_evidence_key(fill, self.market)
        if key in self.expanded_evidence: self.expanded_evidence.discard(key)
        else: self.expanded_evidence.add(key); self.store.drop(key); self.store.request([fill], self.market)       # every explicit open asks fresh read-only details
        self._sig = None; self._keep_scroll(self.render)
    def refresh_evidence(self, fill):
        self.store.drop(H.trade_evidence_key(fill, self.market)); self.store.request([fill], self.market); self._sig = None; self._keep_scroll(self.render)
    def open_policy(self, position, market, source): self.win.open_policy_for_position(position, market, source)

class HistoryListPage(_Base):
    """renderList for one kind. Controls: market, strategy, list filter (목록 ▾), 정렬·필터, (과거 MA), (정책이력)."""
    def __init__(self, win, store, buckets, kind):
        super().__init__(win, store, buckets); self.kind = kind; self.strategy = "swap"; self.show_legacy_ma = False; prefs = guard.Prefs(NAV_PREF); self.filters = {"stock": prefs.get("stock_filter_v2", "current"), "coin": prefs.get("coin_filter_v2", "current")}
        self.mcombo = QtWidgets.QComboBox(); self.mcombo.addItems(["코인 · 업비트", "주식"]); self.scombo = QtWidgets.QComboBox(); self.filter_btn = small_button("", lambda _=False: None); self.title = label("", 13, bold=True); self.arrange = small_button("정렬·필터", self.open_options)
        self.legacy_btn = small_button("과거 MA", self.toggle_legacy); self.policy_btn = small_button("정책이력", lambda _=False: win.open_policy_all(self.market)); self.pager = PagerBar(); self.pager.changed.connect(self.set_offset)
        for w in (self.mcombo, self.scombo, self.filter_btn): self.control_row.addWidget(w)
        self.control_row.addWidget(self.title, 1)
        for w in (self.legacy_btn, self.arrange, self.policy_btn): self.control_row.addWidget(w)
        self.fold_btn = fold_all_button(self.fold_all); self.control_row.addWidget(self.fold_btn); self.fold_btn.setVisible(kind == "executions")
        self.legacy_btn.hide(); self.policy_btn.setVisible(kind == "positions"); self.mcombo.currentIndexChanged.connect(self._market_changed); self.scombo.currentIndexChanged.connect(self._strategy_changed); self.filter_btn.clicked.connect(self.filter_menu)
        self._fill_strategies(); self.query = TablePrefs.query(self.table_id(), *LIST_COLUMNS)
    # --- state
    def table_id(self): return f"list/{self.market}/{self.strategy}/{self.kind}"
    def _fill_strategies(self):
        self.scombo.blockSignals(True); self.scombo.clear(); items = M.strategy_list(self.market) + ([M.NEWS_STRATEGY] if self.market == "stock" and self.news_on() else [])
        for s, t in items: self.scombo.addItem(t if self.market == "stock" else t, s)
        if self.strategy not in [s for s, _ in items]: self.strategy = items[0][0]
        self.scombo.setCurrentIndex([s for s, _ in items].index(self.strategy)); self.scombo.blockSignals(False)
    def news_on(self): return NV.news_present(((self.data or {}).get("records")) or {})
    def _market_changed(self, i):
        self.market = "coin" if i == 0 else "stock"; self.strategy = M.strategy_list(self.market)[0][0]; self.show_legacy_ma = False; self._fill_strategies(); self._reset(); self.render()
    def _strategy_changed(self, i):
        self.strategy = self.scombo.itemData(i); self.show_legacy_ma = False; self._reset(); self.render()
    def _reset(self): self.context = ""; self.offset = 0; self.query = TablePrefs.query(self.table_id(), *LIST_COLUMNS); self._sig = None
    def active_filter(self):
        chosen = self.filters[self.market]
        if chosen in H.NEWS_FILTERS and not (self.market == "stock" and self.news_on()): return "current"      # 0.3.33: a saved news filter never hides everything while no news ledger exists
        return "current" if self.strategy == "trend" and chosen == "5m" else chosen
    def filter_menu(self):
        menu = QtWidgets.QMenu(self)
        for choice in FILTERS[self.market] + (list(H.NEWS_FILTERS) if self.market == "stock" and self.news_on() else []):
            if self.strategy == "trend" and choice == "5m": continue
            a = menu.addAction(H.filter_label(choice)); a.setCheckable(True); a.setChecked(choice == self.active_filter()); a.triggered.connect(lambda _=False, c=choice: self.set_filter(c))
        menu.exec(self.filter_btn.mapToGlobal(QtCore.QPoint(0, self.filter_btn.height())))
    def set_filter(self, choice):
        self.filters[self.market] = choice; guard.Prefs(NAV_PREF).put(**{("stock_filter_v2" if self.market == "stock" else "coin_filter_v2"): choice}); self.context = ""; self.offset = 0; self._sig = None; self.render()
    def fold_all(self):
        """Close every opened split-fill list and fill detail."""
        self.expanded_groups.clear(); self.expanded_evidence.clear(); self._sig = None; self._keep_scroll(self.render)
    def toggle_legacy(self): self.show_legacy_ma = not self.show_legacy_ma; self.context = ""; self.offset = 0; self._sig = None; self.render()
    def set_offset(self, off): self.offset = off; self._sig = None; self.render()
    def open_options(self): table_options_dialog(self, self.table_id(), self.query, lambda: (setattr(self, "_sig", None), self.render()))
    def selected(self):
        return list(self.buckets.value.get(H.history_key(self.market, self.strategy, self.kind, self.active_filter()), []))
    def legacy_rows(self):
        led = H_ledger(self.data, self.market, "ma"); rows = ((led.get("legacy_history") or {}).get(self.kind)) or []; flt = self.active_filter(); out = []
        for row in rows:
            if not isinstance(row, dict): continue
            frame = H.time_frame_of(row)
            if flt in ("all", "current") or flt == frame: out.append(H.HistoryRow(row, "ma", frame, H.row_timestamp(row), self.market))
        return out
    # --- render
    def update_data(self, d):
        rec = (d or {}).get("records")
        if rec is not None and id(rec) == getattr(self, "_last_rec_id", None): return
        self._last_rec_id = id(rec); self.data = d; self.buckets.get(d)
        if self.market == "stock" and self.news_on() != (self.scombo.findData("news") >= 0): self._fill_strategies()      # the news entry appears / disappears with the news ledger
        self.render()
    def render(self):
        if self.data is None: return
        history = self.selected()
        if self.strategy == "ma" and self.kind == "executions" and self.show_legacy_ma: history = self.legacy_rows()
        if self.kind == "pending":
            ps = pause_state(); history = [x for x in history if not H.strategy_stopped(ps, self.market, self.strategy, x.frame)]
        full = list(history)
        ctx = f"{self.market}/{self.strategy}/{self.kind}/{self.active_filter()}"
        if ctx != self.context: self.context = ctx; self.offset = 0
        self.legacy_btn.setVisible(self.strategy == "ma" and self.kind == "executions"); self.legacy_btn.setText("신규 MA" if self.show_legacy_ma else "과거 MA"); self.filter_btn.setText("목록 ▾ " + H.filter_label(self.active_filter()))
        q = self.query; H.filter_and_sort_history(history, q, lambda x: H.history_column_values(x, self.kind, self.market))
        grouped = self.kind == "executions"; groups = H.group_executions(full, history, self.market) if grouped else None
        total = len(groups) if grouped else len(history); title = KIND_TITLE[self.kind] + (" · 매수 대기 · 중심선 상향 마감 대기" if self.kind == "pending" and self.market == "stock" and self.strategy == "trend" else "")
        self.title.setText(f"{title} · {total}" + ("거래" if grouped else "건"))
        first = H.pager_start(self.offset, total); last = H.pager_end(first, total); self.offset = first
        sig = (self.market, self.strategy, self.kind, self.active_filter(), self.show_legacy_ma, q.to_json(), first, total, tuple(sorted(self.expanded_groups)), tuple(sorted(self.expanded_evidence)), self._rows_sig(groups, history, first, last, grouped))
        if sig == self._sig: return
        self._sig = sig; self.setUpdatesEnabled(False)
        try:
            self._keep_scroll(lambda: self._draw(history, groups, first, last, total, grouped))
        finally: self.setUpdatesEnabled(True)
    def _rows_sig(self, groups, history, first, last, grouped):
        if grouped: return tuple((g.key, len(g.rows), g.rows[-1].at) for g in groups[first:last])
        return tuple((H.trade_evidence_key(x, self.market), round(H.trade_pnl(x.row, self.kind), 2) if M.finite(H.trade_pnl(x.row, self.kind)) else None, str(x.row.get("status") or "")) for x in history[first:last])
    def _keep_pager(self):
        """The pager lives in the body layout, and clear_layout() deleteLater()s every widget of it: detach it first (and rebuild it if an earlier render already lost it), so a list that switches empty <-> filled keeps working."""
        try: self.body.removeWidget(self.pager); self.pager.setParent(None)
        except RuntimeError: self.pager = PagerBar(); self.pager.changed.connect(self.set_offset)
    def _draw(self, history, groups, first, last, total, grouped):
        self._keep_pager(); clear_layout(self.body)
        if total == 0:
            self.body.addWidget(label("선택한 목록에 기록 없음" if (self.data.get("records") or {}) else "원장 화면 사전로딩 중", 10.5, muted=True))
            if self.market == "coin" and self.strategy == "ma" and self.kind in ("pending", "positions"):
                why = str((((self.data.get("records") or {}).get("coin") or {}).get("ma") or {}).get("wait_status", {}).get("text") or "")
                if why: l = label(why, 10, color="#b5cadd"); l.setWordWrap(True); self.body.addWidget(l)
            return
        self.pager.set(self.offset, total); self.body.addWidget(self.pager)
        if grouped:
            self.store.request([r for g in groups[first:last] for r in g.rows][:40], self.market)               # the page's fills ask their evidence only when opened; opened rows were asked on open
            for g in groups[first:last]: self.body.addWidget(trade_group_card(self, g, self.market))
        else:
            for item in history[first:last]:
                r = item.row
                if self.kind == "positions":
                    acc = css(accent_of(self.market, item.source)); w = QtWidgets.QWidget(); lay = QtWidgets.QVBoxLayout(w); lay.setContentsMargins(0, 0, 0, 0); lay.setSpacing(3)
                    lay.addWidget(position_card(r, self.market, item.source, acc, self.sell_requested.emit, lambda p_, m_, s_, t=H.strategy_name(self.market, item.source): self.detail_requested.emit(p_, m_, t, "position"))); lay.addWidget(holding_extra(self, r, self.market, item.source)); self.body.addWidget(w)
                else: self.body.addWidget(pending_card(self, item, self.market, self.buy_now_requested))
        bottom = PagerBar(); bottom.changed.connect(self.set_offset); bottom.set(self.offset, total); self.body.addWidget(bottom)

def H_ledger(data, market, strategy): return M.ledger((data or {}).get("records") or {}, market, strategy)

class PolicyPage(_Base):
    """renderPolicyHistory: every REAL fill with its reason, time, evidence and post-sale facts; scoped to one holding's market / strategy / symbol (exact match), or all of a market."""
    def __init__(self, win, store, buckets):
        super().__init__(win, store, buckets); self.target = ("", "", ""); self.mcombo = QtWidgets.QComboBox(); self.mcombo.addItems(["코인 · 업비트", "주식"]); self.title = label("", 13, bold=True); self.prefs_btn = small_button("열 · 필터", self.open_options); self.all_btn = small_button("전체", self.clear_target)
        self.control_row.addWidget(self.title, 1); self.control_row.addWidget(self.mcombo); self.control_row.addWidget(self.prefs_btn); self.control_row.addWidget(self.all_btn); self.pager = PagerBar(); self.pager.changed.connect(self.set_offset); self.table = None
        self.mcombo.currentIndexChanged.connect(self._market_changed); self.query = TablePrefs.query(self.table_id(), *H.POLICY_COLUMNS)
    def scoped(self): return bool(self.target[2]) and self.market == self.target[0]
    def table_id(self): return f"policy/{self.market}/{self.target[1] if self.scoped() else 'all'}"
    def _market_changed(self, i): self.market = "coin" if i == 0 else "stock"; self._reset(); self.render()
    def _reset(self): self.offset = 0; self.context = ""; self.query = TablePrefs.query(self.table_id(), *H.POLICY_COLUMNS); self._sig = None
    def set_target(self, market, strategy, code):
        self.target = (market, strategy, code); self.market = market; self.mcombo.blockSignals(True); self.mcombo.setCurrentIndex(0 if market == "coin" else 1); self.mcombo.blockSignals(False); self._reset()
    def clear_target(self): self.target = ("", "", ""); self._reset(); self.render()
    def set_offset(self, off): self.offset = off; self._sig = None; self.render()
    def open_options(self): table_options_dialog(self, self.table_id(), self.query, lambda: (setattr(self, "_sig", None), self.render()))
    def update_data(self, d):
        rec = (d or {}).get("records")
        if rec is not None and id(rec) == getattr(self, "_last_rec_id", None): return
        self._last_rec_id = id(rec); self.data = d; self.buckets.get(d); self.render()
    def render(self):
        if self.data is None: return
        scoped = self.scoped(); entries = H.policy_entries(self.buckets.value, self.market, scoped, *self.target)
        q = self.query; values = {id(x): H.policy_values(x, self.store.get(x, self.market), self.market) for x in entries}
        H.filter_and_sort_history(entries, q, lambda x: values[id(x)]); self.title.setText((self.target[2] + " · 정책이력") if scoped else ("주식" if self.market == "stock" else "코인") + " · 정책이력"); self.all_btn.setVisible(scoped)
        first = H.pager_start(self.offset, len(entries)); last = H.pager_end(first, len(entries)); self.offset = first
        sig = (self.market, self.target, q.to_json(), first, len(entries), tuple(tuple(sorted(values[id(x)].items())) for x in entries[first:last]))
        if sig == self._sig: return
        self._sig = sig; clear_layout(self.body)
        if entries: self.store.request(entries[first:last], self.market)
        if not entries: self.body.addWidget(label("해당 종목의 기록 없음 / 적용한 필터 확인" if scoped else "조건에 맞는 실제 체결 기록 없음", 10.5, muted=True)); return
        self.pager.set(self.offset, len(entries)); self.body.addWidget(self.pager)
        labels = {c: H.policy_label(c, self.strategy_for_labels()) for c in H.POLICY_COLUMNS}; redraw = lambda: (setattr(self, "_sig", None), self.render())
        self.table = SortableTable(self.table_id(), q, labels, redraw); cols = q.visible_columns(); rows = [values[id(x)] for x in entries[first:last]]
        def color(c, v): return (T.PROFIT if v == "매수" else T.LOSS if v == "매도" else T.MUTED) if c == "side" else ("#91d5f6" if c == "score" else "#bed1e2")
        self.table.fill(cols, rows, color); self.table.setMinimumHeight(min(900, 60 + 78 * len(rows))); self.body.addWidget(self.table)
        bottom = PagerBar(); bottom.changed.connect(self.set_offset); bottom.set(self.offset, len(entries)); self.body.addWidget(bottom)
    def strategy_for_labels(self): return self.target[1] if self.scoped() else ""

class _Store(EvidenceStore, QtCore.QObject):
    changed = QtCore.Signal()
    def __init__(self, **kw): QtCore.QObject.__init__(self); EvidenceStore.__init__(self, on_change=lambda: self.changed.emit(), **kw)

def install(win):
    store = _Store(report=lambda stage, err: None); buckets = Buckets()
    trades = HistoryListPage(win, store, buckets, "executions"); win.replace_page("trades", trades)
    positions = win.add_page("history_positions", "보유 종목 · 상세", HistoryListPage(win, store, buckets, "positions"), "분석 · 리서치", show_in_nav=False)
    pending = win.add_page("history_pending", "매수 대기 · 상세", HistoryListPage(win, store, buckets, "pending"), "분석 · 리서치", show_in_nav=False)
    policy = win.add_page("policy", "정책이력", PolicyPage(win, store, buckets), "분석 · 리서치")
    def open_policy_for_position(position, market, source):
        selected = H.policy_symbol(position.get("code") or position.get("market") or "")
        if not selected:
            QtWidgets.QMessageBox.information(win, "정책이력 확인 불가", "이 보유종목의 원본 코드가 없어 다른 종목 이력을 표시하지 않습니다."); return
        policy.set_target(market, source, selected); win.go("policy")
    def open_policy_all(market): policy.clear_target(); policy.market = market; policy.mcombo.blockSignals(True); policy.mcombo.setCurrentIndex(0 if market == "coin" else 1); policy.mcombo.blockSignals(False); policy._reset(); win.go("policy")
    win.open_policy_for_position = open_policy_for_position; win.open_policy_all = open_policy_all; win.history_store = store; win.history_pages = {"executions": trades, "positions": positions, "pending": pending, "policy": policy}
