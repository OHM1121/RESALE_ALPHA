"""Research / scores / AI analysis / market screens (parity with the phone's renderResearch, renderScores, renderAiAnalysis, renderMarket).
Registered through win.add_page(...) / win.replace_page('market', ...). Read-only: nothing here writes a ledger, a setting or an order."""
import json, time
from PySide6 import QtCore, QtGui, QtWidgets
from . import theme as T
from .widgets import label, card, GlideLabel
from .pages import Page, heading, table, clear_layout
from . import research_model as R
from . import research_widgets as W
from . import research_export as X
from .. import model as M
from .. import analysis as A

PAGE_SIZE = 40          # HistoryPager.PAGE_SIZE

def _btn(text, slot=None, small=False):
    b = QtWidgets.QPushButton(text); b.setStyleSheet(f"QPushButton{{background:{T.SURFACE_HIGH};border:1px solid {T.LINE};border-radius:9px;padding:{4 if small else 7}px {10 if small else 16}px;}}QPushButton:hover{{background:#1c222c;}}QPushButton:disabled{{color:#566070;}}")
    if slot: b.clicked.connect(lambda _=False: slot())
    return b

def _hex(c): return "#%02x%02x%02x" % tuple(c)

class Chips(QtWidgets.QWidget):
    """Exclusive chip row (scope chips of the phone: 주식 / 코인, strategies)."""
    selected = QtCore.Signal(str)
    def __init__(self): super().__init__(); self.h = QtWidgets.QHBoxLayout(self); self.h.setContentsMargins(0, 0, 0, 0); self.h.setSpacing(6); self.btns = {}; self.key = ""
    def set_items(self, items, key):
        clear_layout(self.h); self.btns = {}; self.key = key
        for k, t in items:
            b = QtWidgets.QPushButton(t); b.setCheckable(True); b.setChecked(k == key); b.setStyleSheet(f"QPushButton{{background:{T.SURFACE_HIGH};border:1px solid {T.LINE};border-radius:12px;padding:5px 14px;}}QPushButton:checked{{background:#1a3d33;border-color:{T.PROFIT};}}")
            b.clicked.connect(lambda _=False, kk=k: self._pick(kk)); self.h.addWidget(b); self.btns[k] = b
        self.h.addStretch(1)
    def _pick(self, k):
        self.key = k
        for kk, b in self.btns.items(): b.setChecked(kk == k)
        self.selected.emit(k)

class ScopeBar(QtWidgets.QWidget):
    """Market + strategy selector (the phone keeps these in its shell state); strategies come from `strategies(market)`."""
    changed = QtCore.Signal()
    def __init__(self, strategies):
        super().__init__(); self.strategies = strategies; v = QtWidgets.QVBoxLayout(self); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(5); self.market = "stock"; self.strategy = strategies("stock")[0][0]
        self.mc = Chips(); self.sc = Chips(); v.addWidget(self.mc); v.addWidget(self.sc); self.mc.selected.connect(self._market); self.sc.selected.connect(self._strategy); self._fill()
    def _fill(self):
        self.mc.set_items([("stock", "주식"), ("coin", "코인 · 업비트")], self.market); items = self.strategies(self.market)
        if self.strategy not in [k for k, _ in items]: self.strategy = items[0][0]
        self.sc.set_items(items, self.strategy)
    def _market(self, k): self.market = k; self._fill(); self.changed.emit()
    def _strategy(self, k): self.strategy = k; self.changed.emit()

class Pager(QtWidgets.QWidget):
    """HistoryPager: 40 rows a page, never destructive."""
    moved = QtCore.Signal(int)
    def __init__(self): super().__init__(); h = QtWidgets.QHBoxLayout(self); h.setContentsMargins(0, 0, 0, 0); self.prev = _btn("◀ 이전", small=True); self.nxt = _btn("다음 ▶", small=True); self.lbl = label("", 9.5, muted=True, align=QtCore.Qt.AlignCenter); h.addWidget(self.prev); h.addWidget(self.lbl, 1); h.addWidget(self.nxt); self.offset = 0; self.total = 0; self.prev.clicked.connect(lambda _=False: self._go(-1)); self.nxt.clicked.connect(lambda _=False: self._go(1))
    @staticmethod
    def start(offset, total):
        if total <= 0: return 0
        last = ((total - 1) // PAGE_SIZE) * PAGE_SIZE; return min((max(0, offset) // PAGE_SIZE) * PAGE_SIZE, last)
    @staticmethod
    def end(offset, total): return 0 if total <= 0 else min(total, Pager.start(offset, total) + PAGE_SIZE)
    def set_state(self, total, offset):
        self.total = total; self.offset = self.start(offset, total); self.lbl.setText(f"{self.offset + 1 if total else 0}–{self.end(self.offset, total)} / {total}건"); self.prev.setEnabled(self.offset > 0); self.nxt.setEnabled(self.end(self.offset, total) < total); self.setVisible(total > PAGE_SIZE)
    def _go(self, d): self.moved.emit(self.start(self.offset + d * PAGE_SIZE, self.total))

class QueryBar(QtWidgets.QWidget):
    """Sort and filter of a list (the phone's 정렬·필터 table options): one sort column, direction, free-text filter over the row values."""
    changed = QtCore.Signal()
    def __init__(self, columns):
        super().__init__(); h = QtWidgets.QHBoxLayout(self); h.setContentsMargins(0, 0, 0, 0); self.cols = columns; self.combo = QtWidgets.QComboBox(); self.combo.addItem("정렬 안 함", ""); [self.combo.addItem(t, k) for k, t in columns]
        self.desc = QtWidgets.QPushButton("내림차순"); self.desc.setCheckable(True); self.desc.setChecked(True); self.edit = QtWidgets.QLineEdit(); self.edit.setPlaceholderText("필터 (종목·사유 …)"); h.addWidget(label("정렬·필터", 9.5, muted=True)); h.addWidget(self.combo); h.addWidget(self.desc); h.addWidget(self.edit, 1)
        self.combo.currentIndexChanged.connect(lambda _: self.changed.emit()); self.desc.toggled.connect(lambda _: self.changed.emit()); self.edit.textChanged.connect(lambda _: self.changed.emit())
    def apply(self, items, values_fn):
        text = self.edit.text().strip().lower(); key = self.combo.currentData()
        if text: items = [i for i in items if any(text in str(v).lower() for v in values_fn(i).values())]
        if key:
            def k(i):
                v = values_fn(i).get(key, "")
                try: return (0, float(v))
                except (TypeError, ValueError): return (1, str(v))
            items = sorted(items, key=k, reverse=self.desc.isChecked())
        return items

def _kpi(title, value, tint=T.TEXT):
    f, l = card(margins=(8, 6, 8, 6), spacing=1); l.addWidget(label(value, 15, color=tint, bold=True, align=QtCore.Qt.AlignCenter)); l.addWidget(label(title, 9, muted=True, align=QtCore.Qt.AlignCenter)); return f

class Grid2(QtWidgets.QWidget):
    """Responsive grid: 2 columns from 720 px (screenWidthDp >= 720 on the phone), else 1."""
    def __init__(self): super().__init__(); self.g = QtWidgets.QGridLayout(self); self.g.setContentsMargins(0, 0, 0, 0); self.g.setSpacing(8); self.items = []; self.cols = 0
    def set_items(self, widgets):
        for w in self.items: self.g.removeWidget(w); w.setParent(None); w.deleteLater()
        self.items = list(widgets); self.cols = 0; self._lay()
    def resizeEvent(self, e): super().resizeEvent(e); self._lay()
    def _lay(self):
        cols = 2 if self.width() >= 720 else 1
        if cols == self.cols: return
        self.cols = cols
        for i, w in enumerate(self.items): self.g.addWidget(w, i // cols, i % cols)
        for c in range(cols): self.g.setColumnStretch(c, 1)

def _run_bg(fn, done):
    from . import dialogs; dialogs.run_bg(fn, done)

# =====================================================================================================  연구 (renderResearch)
class ResearchPage(Page):
    """리서치: score-band x time-frame matrices (actual vs virtual), donuts, KPIs and the individual research evidence rows. The phone has no entry point to this screen in 1.8.4
    (page 'research' is redirected, see parity doc); it is kept reachable here because the owner asked for it."""
    FILTERS = {"stock": ["current", "all", "5m", "30m", "60m", "day", "gmo", "close"], "coin": ["current", "all", "5m", "30m", "60m", "day"]}
    def __init__(self, win=None):
        super().__init__(); self.win = win; self.rec = {}; self.flt = "current"; self.legacy = False; self.offset = 0; self._sig = None
        self.query = QueryBar([("name", "종목"), ("strategy", "전략"), ("when", "조건충족일"), ("score", "점수"), ("outcome", "결과"), ("reason", "근거"), ("buy", "매수"), ("sell", "매도")]); self.query.changed.connect(self._query_changed)
        self.scope = ScopeBar(lambda m: [(s, t) for s, t in M.strategy_list(m) if not M.is_short(s)]); self.scope.changed.connect(self._scope_changed); self.col.addWidget(self.scope)
        self.body = QtWidgets.QVBoxLayout(); self.col.addLayout(self.body); self.col.addStretch(1)
    def _scope_changed(self): self.flt = "current"; self.legacy = False; self.offset = 0; self._sig = None; self.refresh()
    def update_data(self, d): self.rec = d.get("records") or {}; self.refresh()
    def _flt_menu(self):
        m = self.scope.market; cb = QtWidgets.QComboBox(); cb.setFixedWidth(130)
        for f in self.FILTERS[m]: cb.addItem(R.filter_label(f), f)
        cb.setCurrentIndex(max(0, self.FILTERS[m].index(self.flt) if self.flt in self.FILTERS[m] else 0)); cb.currentIndexChanged.connect(lambda i: self._set_filter(cb.itemData(i))); return cb
    def _set_filter(self, f): self.flt = f; self.offset = 0; self._sig = None; self.refresh()
    def _export(self, scope):
        """현재 ZIP / 주식 통합 / 코인 통합 / 프로그램 전체 ZIP: the engine's make_bundle (kind 'research'), split parts <= 29 MB with SHA-256."""
        if not self.win or not getattr(self.win, "bridge", None) or getattr(self.win, "demo", False):
            QtWidgets.QMessageBox.information(self, "연구 ZIP", "엔진이 연결된 화면에서만 추출할 수 있습니다."); return
        out = QtWidgets.QFileDialog.getExistingDirectory(self, "연구 ZIP 저장 폴더 선택")
        if not out: return
        self.status.setText("연구 ZIP 만드는 중…")
        _run_bg(lambda: self.win.bridge.export_bundle(out, scope, "research"), lambda r: self.status.setText(f"완료: {r['parts']}개 파트 → {out}" if r.get("parts") else f"실패: {r.get('error', '')} {r.get('detail', '')}"))
    def refresh(self):
        m, s = self.scope.market, self.scope.strategy; rows = R.research_rows(self.rec, m, s, self.flt, self.legacy); items_n = len(R.research_items(self.rec, m, s))
        sig = (m, s, self.flt, self.legacy, self.offset, len(rows), sum(h.at for h in rows[:50]), items_n, self.query.edit.text(), self.query.combo.currentIndex(), self.query.desc.isChecked())
        if sig == self._sig: return
        self._sig = sig; had_focus = self.query.edit.hasFocus(); self.query.setParent(None); clear_layout(self.body); combined = self.flt == "all" and s not in ("ma", "at", "general", "trend")
        rs = R.research_node(self.rec, m, s); grids = R.prepare_grids(self.rec); grid = grids.get(f"{m}/all" if combined else f"{m}/{s}") or R.ResearchScoreGrid(); tally = grid.totals()
        head = QtWidgets.QHBoxLayout(); head.addWidget(self._flt_menu()); head.addWidget(label(f"리서치 · {len(rows)}", 14, bold=True), 1)
        if s == "ma": b = _btn("신규 MA" if self.legacy else "과거 MA", self._toggle_legacy, True); head.addWidget(b)
        head.addWidget(_btn("현재 ZIP", lambda _=False: self._export(m), True)); self.body.addLayout(head)
        br = QtWidgets.QHBoxLayout()
        for t, sc in (("주식 통합 ZIP", "stock"), ("코인 통합 ZIP", "coin"), ("프로그램 전체 ZIP", "all")): br.addWidget(_btn(t, lambda _=False, sc=sc: self._export(sc), True))
        self.body.addLayout(br); self.status = label("", 9.5, color=T.WAIT); self.body.addWidget(self.status)
        ls = str(rs.get("load_status", "")); failed = ls in ("ERROR", "QUERY_RETURNED_ZERO", "DB_MISSING", "TABLE_MISSING", "READ_ERROR", "ACCOUNT_STATE_MISSING")
        try: loaded = int(rs.get("loaded_items", items_n))
        except (TypeError, ValueError): loaded = items_n
        try: source = int(rs.get("source_total", -1))
        except (TypeError, ValueError): source = -1
        partial = source >= 0 and source > loaded; state = "오류" if failed else "일부조회" if partial else "완료" if ls == "OK" else "미완료"
        col = T.LOSS if failed else T.WAIT if partial else T.PROFIT if state == "완료" else T.MUTED
        self.body.addWidget(label("연구원장  " + state + (" · 화면은 최근 기록, 전체 원본은 ZIP에 포함" if partial else ""), 9.5, color=col))
        summ = QtWidgets.QHBoxLayout()
        for title, share, hit, cnt, pend in (("실제 확인도달 비중", tally.actual_confirmed_share(), tally.actual_hit, tally.actual_count, tally.actual_pending), ("가상 확인도달 비중", tally.virtual_confirmed_share(), tally.virtual_hit, tally.virtual_entered, tally.virtual_pending)):
            f, l = card(margins=(8, 6, 8, 6), spacing=1); dn = W.DonutMetric(); dn.set_metric(title, share, "—" if not M.finite(share) else f"{share:.0f}%"); l.addWidget(dn); l.addWidget(label(f"{hit}/{cnt}  · 판정보류 {pend}", 9.5, align=QtCore.Qt.AlignCenter)); summ.addWidget(f, 1)
        self.body.addLayout(summ); k = QtWidgets.QHBoxLayout()
        for t, v in (("전체 신호", tally.signals), ("실제", tally.actual_count), ("가상", tally.virtual_entered), ("미진입", tally.virtual_not_entered)): k.addWidget(_kpi(t, str(v)))
        self.body.addLayout(k); self.body.addWidget(label("시간봉 × 점수대  |  달성 확인 건수 / 진입종목 · 실제·가상 열 더블클릭", 11.5, color="#cfe2f7", bold=True))
        frames = (["5m", "30m", "60m", "day", "gmo", "close"] if m == "stock" else ["5m", "30m", "60m", "day"]) if combined else ((["30m", "60m", "day"] if s == "trend" else ["5m", "30m", "60m", "day"]) if s not in ("close", "gmo", "swap", "panic") else [s]); mats = []
        for tf in frames:
            if not combined and R.frame_norm(self.flt) and R.frame_norm(self.flt) != tf: continue
            mv = W.ScoreMatrix(); mv.set_grid(grid, tf, "수급매매" if tf == "gmo" else "종가베팅" if tf == "close" else R.tf_label(tf)); mv.band_double_tapped.connect(self._popup); mats.append(mv)
        g2 = Grid2(); g2.set_items(mats); self.body.addWidget(g2)
        self.body.addWidget(label(f"개별 연구 판단 근거 · {len(rows)}건", 12.5, bold=True)); self.body.addWidget(self.query); had_focus and self.query.edit.setFocus()
        rows = self.query.apply(rows, lambda h: R.list_values(h, m)); self._rows_all = rows
        if not rows: self.body.addWidget(label("이 전략의 연구기록 없음 · 원본 건수와 로딩상태 확인", 10.5, muted=True, align=QtCore.Qt.AlignCenter)); return
        pg = Pager(); pg.set_state(len(rows), self.offset); pg.moved.connect(self._moved); self.body.addWidget(pg); first, last = pg.offset, Pager.end(pg.offset, len(rows))
        for h in rows[first:last]: self.body.addWidget(self._row_card(h, m))
        pg2 = Pager(); pg2.set_state(len(rows), self.offset); pg2.moved.connect(self._moved); self.body.addWidget(pg2)
    def _query_changed(self): self.offset = 0; self._sig = None; self.refresh()
    def _moved(self, off): self.offset = off; self._sig = None; self.refresh()
    def _toggle_legacy(self): self.legacy = not self.legacy; self.offset = 0; self._sig = None; self.refresh()
    def _row_card(self, item, m):
        row = item.row; f, lay = card(margins=(12, 8, 12, 8), spacing=4); top = QtWidgets.QHBoxLayout(); top.addWidget(label(f"{M.name_of(row, m)}{R.btc_tag(row)} · {R.strategy_tag(item.source, item.frame)}", 11.5, bold=True), 1)
        sc = R.score_of(row); top.addWidget(label(f"{sc:g}" if M.finite(sc) else "—", 15, color="#fcc163", bold=True)); lay.addLayout(top)
        cols = QtWidgets.QHBoxLayout(); cols.setSpacing(12); ident, reason, obs = QtWidgets.QVBoxLayout(), QtWidgets.QVBoxLayout(), QtWidgets.QVBoxLayout()
        outcome = R.outcome_of(row); actual = R.bool_of(row, "bought"); unselected = R.bool_of(row, "unselected") or "UNSELECTED" in str(row.get("entry_status", ""))
        tag = "실거래" if actual else "불채택" if unselected else "PAPER"
        out_ko = ("1차 매도 확인" if actual else "가상 목표관측") if outcome == "HIT" else (("목표 미체결 종료" if actual else "가상 목표미도달") if outcome == "MISS" else "후속 관측 중")
        st = label(f"{tag} · {out_ko}\n신호 {R.time_of(row, item.source)}", 10, color="#3ee0b5" if outcome == "HIT" else "#ff7785" if outcome == "MISS" else "#ffc25b"); st.setWordWrap(True); ident.addWidget(st)
        rs = label("판단근거\n" + R.reason_of(row), 10, color="#b1c7df"); rs.setWordWrap(True); reason.addWidget(rs)
        try: ranked = int(row.get("origin_rank", 0) or 0)
        except (TypeError, ValueError): ranked = 0
        if unselected and ranked > 0:
            try: peers = int(row.get("cohort_size", 0) or 0)
            except (TypeError, ValueError): peers = 0
            rk = label(f"상대 순위  {ranked}" + (f" / {peers}" if peers > 0 else "") + f"  ·  {row.get('unselected_reason', '')}", 9.5, color="#faca7d"); rk.setWordWrap(True); reason.addWidget(rk)
        entry = M.num(row, "buy_price", "virtual_buy_price", "limit_price", "official_d1_open"); tgt = M.num(row, "first_target", "target", "observed_target_price")
        pf = label(f"매수·기준가 {M.price(entry) if M.finite(entry) and entry > 0 else '미기록'}  |  목표·관측가 {M.price(tgt) if M.finite(tgt) and tgt > 0 else '미기록'}", 9.5, color="#a7c4dc"); pf.setWordWrap(True); obs.addWidget(pf)
        mx = M.num(row, "observed_max_gain_pct", "observed_mfe_pct"); mn = M.num(row, "observed_min_gain_pct", "observed_mae_pct"); fin = M.num(row, "observed_return_pct")
        if not M.finite(mx) and M.finite(fin): mx = fin
        if not M.finite(mn) and M.finite(fin): mn = fin
        if M.finite(mx) or M.finite(mn): obs.addWidget(label(f"후속 관측  최고 {M.signed_pct(mx)}  /  최저 {M.signed_pct(mn)}", 9.5, color="#bcd1e3")); obs.addWidget(W.TradeRange(mn, mx))
        buy_at = R.first_value(row, "buy_at")
        if actual and buy_at is not None: ident.addWidget(label("실거래 매수 · " + R.research_moment(buy_at), 9.5, muted=True))
        sell_at = R.first_value(row, "sell_at")
        if actual and sell_at is not None and str(row.get("sell_evidence", "") or ""):
            obs.addWidget(label("실거래 매도 · " + R.research_moment(sell_at), 9.5, muted=True)); ex = label("매도 원인 · " + M.trade_reason(row, "매도"), 9.5); ex.setWordWrap(True); obs.addWidget(ex)
        for lyt, wgt in ((ident, 1.25), (reason, 1.55), (obs, 1.65)): cols.addLayout(lyt, int(wgt * 100))
        lay.addLayout(cols); return f
    def _popup(self, frame, band, side):
        m, s = self.scope.market, self.scope.strategy; src = R.band_popup_rows(R.research_rows(self.rec, m, s, self.flt, self.legacy), frame, band, side)
        section = "수급매매" if frame == "gmo" else "종가베팅" if frame == "close" else R.tf_label(frame); band_label = band if band == R.NO_SCORE else band + "점"; entry_label = "실제 매매" if side == "actual" else "가상 진입"
        d = QtWidgets.QDialog(self); d.setWindowTitle(f"{section} · {band_label} · {entry_label} 종목"); d.resize(1000, 560); lay = QtWidgets.QVBoxLayout(d); note = label("", 10, color="#aeccE8"); lay.addWidget(note)
        qb = QueryBar([("identity", "종목명 / 전략"), ("when", "조건충족일"), ("buy", "매수가"), ("sell", "매도가 / 목표관측"), ("goal", "목표달성")]); lay.addWidget(qb); tbl = QtWidgets.QTableWidget(); tbl.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers); lay.addWidget(tbl, 1)
        def redraw():
            shown = qb.apply(src, lambda h: R.popup_values(h, m)); cols = R.POPUP_COLUMNS; tbl.clear(); tbl.setColumnCount(len(cols)); tbl.setRowCount(len(shown)); tbl.setHorizontalHeaderLabels([t for _, t, _ in cols])
            for i, h in enumerate(shown):
                vals = R.popup_values(h, m)
                for j, (k, _, wgt) in enumerate(cols):
                    it = QtWidgets.QTableWidgetItem(vals.get(k, "미기록")); it.setForeground(QtGui.QColor("#4ce4b4" if vals.get(k) == "O" and k == "goal" else "#fb7991" if vals.get(k) == "X" and k == "goal" else "#96cff7" if k == "buy" else "#a2d6ba" if k == "sell" else T.TEXT)); tbl.setItem(i, j, it)
            tbl.resizeColumnsToContents(); tbl.resizeRowsToContents(); note.setText(f"{section} · {band_label} · {entry_label} {len(shown)}/{len(src)}건")
        qb.changed.connect(redraw); redraw(); close = _btn("닫기", d.accept); lay.addWidget(close); d.exec()

# =====================================================================================================  점수 비교 (renderScores)
class ScoresPage(Page):
    def __init__(self):
        super().__init__(); self.rec = {}; self.offset = 0; self._sig = None
        self.scope = ScopeBar(lambda m: M.dashboard_list(m)); self.scope.changed.connect(self._reset); self.col.addWidget(self.scope); self.query = QueryBar([("name", "종목"), ("strategy", "전략"), ("score", "점수"), ("decision", "판정"), ("reason", "근거"), ("when", "시각")]); self.query.changed.connect(self._reset)
        self.body = QtWidgets.QVBoxLayout(); self.col.addLayout(self.body); self.col.addStretch(1)
    def _reset(self): self.offset = 0; self._sig = None; self.refresh()
    def update_data(self, d): self.rec = d.get("records") or {}; self.refresh()
    def refresh(self):
        m, s = self.scope.market, self.scope.strategy; items = R.score_items(self.rec, m, s)
        sig = (m, s, self.offset, len(items), self.query.edit.text(), self.query.combo.currentIndex(), self.query.desc.isChecked())
        if sig == self._sig: return
        self._sig = sig; had_focus = self.query.edit.hasFocus(); self.query.setParent(None); clear_layout(self.body)
        rows = [R.HistoryRow(x, s, R.time_frame_of(x), R.row_timestamp(x)) for x in items]; self.body.addWidget(label(f"{self.scope.sc.btns[s].text() if s in self.scope.sc.btns else s} · 엔진 점수 비교", 15, bold=True)); self.body.addWidget(self.query); had_focus and self.query.edit.setFocus()
        hi, mid, low = R.score_counts(items); k = QtWidgets.QHBoxLayout()
        for t, v in (("후보", len(items)), ("61점+", hi), ("41~60", mid), ("40점↓", low)): k.addWidget(_kpi(t, f"{v}건"))
        self.body.addLayout(k); rows = self.query.apply(rows, lambda h: R.score_list_values(h, m))
        if not rows: self.body.addWidget(label("점수 비교 기록 없음 / 필터 조건을 확인하십시오.", 10.5, muted=True, align=QtCore.Qt.AlignCenter)); return
        pg = Pager(); pg.set_state(len(rows), self.offset); pg.moved.connect(self._moved); self.body.addWidget(pg)
        for h in rows[pg.offset:Pager.end(pg.offset, len(rows))]:
            r = h.row; f, lay = card(margins=(12, 8, 12, 8), spacing=3); top = QtWidgets.QHBoxLayout(); top.addWidget(label(M.name_of(r, m), 12.5, bold=True), 1); sc = M.num(r, "score", "diverse_11_score", "gmo_score_at_signal")
            top.addWidget(label(f"{sc:g}점" if M.finite(sc) else "점수 미기록", 11.5, color="#ffc95e")); lay.addLayout(top); cols = QtWidgets.QHBoxLayout()
            dec = str(r.get("decision") or r.get("status") or r.get("verdict") or "판정 미기록"); a = label(f"판정  {dec}\n{R.ref_label(s)} {R.time_of(r, s)}", 9.5, color="#99afc9"); a.setWordWrap(True); b = label("판단 근거  " + R.reason_of(r), 9.5, color="#b8c9dd"); b.setWordWrap(True)
            cols.addWidget(a, 120); cols.addWidget(b, 190); lay.addLayout(cols); self.body.addWidget(f)
        pg2 = Pager(); pg2.set_state(len(rows), self.offset); pg2.moved.connect(self._moved); self.body.addWidget(pg2)
    def _moved(self, off): self.offset = off; self._sig = None; self.refresh()

# =====================================================================================================  AI 전략 분석 (renderAiAnalysis)
class AiPage(Page):
    def __init__(self, win=None):
        super().__init__(); self.win = win; self.rec = {}; self.running = False; self.report = None; self.report_scope = ""; self.error = ""; self._sig = None
        self.scope = ScopeBar(lambda m: [(s, t) for s, t in M.strategy_list(m) if (m, s) in R.ai_valid_scopes()]); self.scope.changed.connect(self._changed); self.col.addWidget(self.scope); self.body = QtWidgets.QVBoxLayout(); self.col.addLayout(self.body); self.col.addStretch(1); self.build()
    def _changed(self): self._sig = None; self.build()
    def update_data(self, d): self.rec = d.get("records") or {}
    def aiscope(self): return f"{self.scope.market}/{self.scope.strategy}"
    def build(self):
        clear_layout(self.body); scope = self.aiscope(); f, lay = card(margins=(14, 10, 14, 10)); lay.addWidget(label("AI 전략 분석", 12, muted=True)); title = "·".join(["주식" if self.scope.market == "stock" else "코인", "마켓트렌드"]) if scope.endswith("/trend") else ("주식 " if self.scope.market == "stock" else "코인 ") + dict(M.strategy_list(self.scope.market)).get(self.scope.strategy, self.scope.strategy)
        lay.addWidget(label(title, 19, bold=True)); row = QtWidgets.QHBoxLayout(); self.start = _btn("분석 중" if self.running else "분석 시작", self.run); self.start.setEnabled(not self.running)
        self.exp = _btn("분석 추출 ZIP", self.export); self.exp.setEnabled(not self.running and scope == self.report_scope and self.report is not None); row.addWidget(self.start); row.addWidget(self.exp); lay.addLayout(row); self.status = label("", 9.5, color=T.WAIT); lay.addWidget(self.status); self.body.addWidget(f)
        if self.running and scope == self.report_scope:
            pf, pl = card(); pl.addWidget(label("현재 연구자료 분석 중", 14)); pr = QtWidgets.QProgressBar(); pr.setRange(0, 0); pl.addWidget(pr); self.body.addWidget(pf); return
        if scope != self.report_scope or self.report is None:
            ef, el = card(); el.addWidget(label(self.error or "이 전략의 분석을 시작하세요", 13, muted=True)); self.body.addWidget(ef); return
        rep = self.report
        if rep.get("scope") != scope: return
        if self.scope.strategy == "trend": self.trend_card(rep)
        fl = W.AiEvidenceFlow(); fl.set_report(rep); self.body.addWidget(fl); self.extra_cards(rep); frames = [x for x in rep.get("frames") or [] if isinstance(x, dict)]; g2 = Grid2(); g2.set_items([self.frame_card(x) for x in frames]); self.body.addWidget(g2)
    def run(self):
        if self.running: return
        if not self.win or not self.win.bridge or getattr(self.win, "demo", False): self.status.setText("전략 엔진 연결 전 · 데모 화면에서는 분석할 수 없습니다."); return
        m, s = self.scope.market, self.scope.strategy; scope = self.aiscope(); self.running = True; self.report_scope = scope; self.report = None; self.error = ""; self.build(); rec = self.rec
        def done(res):
            if scope == self.report_scope: self.report = res.get("report") if res.get("ok") else None; self.error = "" if res.get("ok") else res.get("message") or res.get("error", "")
            self.running = False; self.build()
        _run_bg(lambda: X.run_ai_analysis(rec, m, s), done)
    def export(self):
        scope = self.aiscope()
        if self.running or self.report is None or scope != self.report_scope or self.report.get("scope") != scope: QtWidgets.QMessageBox.information(self, "AI 분석자료 없음", "선택한 전략에서 '분석 시작'을 먼저 완료한 뒤 추출하십시오."); return
        out = QtWidgets.QFileDialog.getExistingDirectory(self, "AI 분석 자료 저장 폴더 선택")
        if not out: return
        snap = (self.win.hub.last or {}).get("snapshot") if self.win else None; self.status.setText("AI 정량자료 ZIP 만드는 중…")
        _run_bg(lambda: X.export_ai_evidence(out, scope, self.report, snap), lambda r: self.status.setText(f"완료: {r['parts']}개 파트 → {out}" if r.get("parts") else f"실패: {r.get('error', '')} {r.get('detail', '')}"))
    # ---- cards
    def _stat(self, row, title, value, tint):
        f = QtWidgets.QFrame(); f.setStyleSheet(f"background:{T.SURFACE_HIGH};border:1px solid {T.LINE};border-radius:10px;"); l = QtWidgets.QVBoxLayout(f); l.setContentsMargins(4, 6, 4, 7); l.setSpacing(0); l.addWidget(label(value, 17, color=tint, bold=True, align=QtCore.Qt.AlignCenter)); l.addWidget(label(title, 10, muted=True, align=QtCore.Qt.AlignCenter)); row.addWidget(f, 1)
    def _finding(self, parent, heading_, value, ink, action):
        f = QtWidgets.QFrame(); f.setStyleSheet(f"background:{T.SURFACE_HIGH};border:1px solid {T.LINE};border-radius:10px;"); l = QtWidgets.QVBoxLayout(f); l.setContentsMargins(12, 9, 12, 10); l.addWidget(label(heading_, 11, color=ink, bold=True)); v = label(value, 12, color="#6cebc2" if action else T.TEXT); v.setWordWrap(True); l.addWidget(v); parent.addWidget(f)
    def frame_card(self, fr):
        f, lay = card(margins=(12, 10, 12, 12), spacing=6); dg = fr.get("diagnosis") if isinstance(fr.get("diagnosis"), dict) else {}; head = QtWidgets.QHBoxLayout(); head.addWidget(label(str(fr.get("label", "전략")), 16, bold=True), 1)
        st = label(str(dg.get("confidence", "검증 중")), 9.5, color="#ecc480"); st.setStyleSheet(f"color:#ecc480;background:{T.SURFACE_HIGH};border:1px solid {T.LINE};border-radius:8px;padding:3px 6px;"); head.addWidget(st); lay.addLayout(head); meas = QtWidgets.QHBoxLayout()
        try: entries = max(int(fr.get("entries", 0) or 0), int(dg.get("sample_n", 0) or 0)); closed = int(fr.get("closed", 0) or 0)
        except (TypeError, ValueError): entries = closed = 0
        self._stat(meas, "관측 종목", f"{entries:,}건", "#c0dcf6"); self._stat(meas, "종료 거래", f"{closed:,}건", "#60dbb8"); lay.addLayout(meas)
        self._finding(lay, "01  손실 선행조건", str(dg.get("cause", "손실의 선행조건 비교 중")), "#fc98a5", False); self._finding(lay, "02  반복 하락패턴", str(dg.get("decline", "종목별 하락 전 공통조건 분석 중")), "#f8bb87", False)
        self._finding(lay, "03  반복 상승패턴", str(dg.get("rise", "종목별 상승 전 공통조건 분석 중")), "#67deb8", False); self._finding(lay, "04  개선 전략", str(dg.get("recommendation", "현재 전략 유지 · 비교표본 추가 확보")), "#7ec7ff", True)
        eff = dg.get("effect")
        if isinstance(eff, dict) and eff.get("delta_pp") is not None:
            lay.addWidget(label("정량 개선효과 · 과거 거래 비교", 12, color="#c6dcf0", bold=True)); ch = W.AiReturnCompare(); ch.set_result(eff); lay.addWidget(ch)
            try: dpp = float(eff["delta_pp"])
            except (TypeError, ValueError): dpp = 0.0
            lay.addWidget(label(f"{dpp:+.2f}%p  ·  손익기록 {int(eff.get('sample_n', 0) or 0)}건 비교", 13, color="#63dfb7" if dpp >= 0 else "#f7939d", bold=True))
        return f
    def trend_card(self, rep):
        t = rep.get("market_trend_rsi20")
        if not isinstance(t, dict) or int(t.get("signals", 0) or 0) <= 0: return
        f, l = card(); l.addWidget(label("마켓트렌드 RSI(20) 분석", 12.5, color="#6edab9")); l.addWidget(label(f"관측 신호 {int(t.get('signals', 0))}건 · 거래체결 {int(t.get('filled', 0) or 0)}건 · 미매수 가상 {int(t.get('virtual', 0) or 0)}건", 10)); l.addWidget(label(f"−9% 강제손절 {int(t.get('stop_exits', 0) or 0)}회 · 실거래·가상매매 성과 별도 집계", 9.5, muted=True)); self.body.addWidget(f)
    def extra_cards(self, rep):
        """Cards of addPostSaleV053Card / addComprehensiveV052Card / addApprovedEvidenceCard: not called by the 1.8.4 screen, shown here whenever the report carries their data."""
        ps = rep.get("post_sale_tracking_v053")
        if isinstance(ps, dict):
            f, l = card(spacing=3); l.addWidget(label("매도 이후 후속 고가 추적 · V053", 13, bold=True))
            if not ps.get("ok"): l.addWidget(label("후속 추적 자료를 확인하지 못함 · " + str(ps.get("reason", "매도 관측자료 없음")), 10, muted=True))
            else:
                actual = paper = complete = no_q = 0
                for g in ps.get("cohorts") or []:
                    if not isinstance(g, dict): continue
                    n = int(g.get("n", 0) or 0); actual += n if g.get("cohort") == "ACTUAL_FILLED" else 0; paper += n if g.get("cohort") == "PAPER" else 0; complete += n if g.get("status") == "COMPLETE" else 0; no_q += n if g.get("status") in ("ENDED_NO_OBSERVATION", "EXPIRED_NO_OBSERVATION") else 0
                l.addWidget(label(f"실제 매수 후 추적 {actual}건 · PAPER 가상 추적 {paper}건 · 완료 {complete}건", 10)); cases = [c for c in ps.get("cases") or [] if isinstance(c, dict)]
                if not cases: l.addWidget(label("아직 매도/가상매도 이후 확인된 추적 사례 없음", 10, muted=True))
                for c in cases[:8]:
                    lab = ("실제" if c.get("cohort") == "ACTUAL_FILLED" else "PAPER") + f" · {c.get('symbol', '')} · {R.tf_label(str(c.get('frame', '')))}"; l.addWidget(label(lab, 10, bold=True))
                    sold = int(c.get("exit_ts", 0) or 0); first = "매도" + (" 예상" if c.get("exit_evidence") == "EXPECTED" else " 확인") + " " + (M.kst_text(sold * 1000) if sold else "시각 미확인")
                    if c.get("peak") is not None: first += f" · 후속 최고 {M.price(float(c['peak']))} · 매수 대비 {float(c.get('peak_pct', 0)):+.2f}% · {M.kst_text(int(c.get('peak_at', 0) or 0) * 1000)}"
                    else: first += " · 후속 고가 미수신"
                    l.addWidget(label(first, 9.5, muted=True))
                    for h in ps.get("high_history_preview") or []:
                        if isinstance(h, dict) and c.get("case_id") == h.get("case_id"):
                            for step in [s for s in h.get("peak_updates") or [] if isinstance(s, dict)][:4]: l.addWidget(label(f" ↳ 최고가 갱신 {M.kst_text(int(step.get('high_at', 0) or 0) * 1000)}  {M.price(float(step.get('price', 0)))}  ({float(step.get('pct_from_buy', 0)):+.2f}%)", 9, muted=True))
                            break
                if no_q > 0 or int(ps.get("dropped_ticks", 0) or 0) > 0: l.addWidget(label(f"관측시세 누락 {no_q}건 · 시세 수신 버퍼 초과 {int(ps.get('dropped_ticks', 0) or 0)}회. 관측되지 않은 고가는 추정하지 않음", 9.5, color="#e5be7c"))
            self.body.addWidget(f)
        co = rep.get("comprehensive_v052")
        if isinstance(co, dict):
            f, l = card(spacing=3); l.addWidget(label("종목별 종합 분석 · 전체 저장자료 연계", 13, bold=True))
            if not co.get("ok"): l.addWidget(label("종합분석 미완료 · " + str(co.get("error", "근거자료 확인 필요")), 10, color="#f1a49b"))
            else:
                g = lambda k: int(co.get(k, 0) or 0); modes = co.get("by_execution_mode") if isinstance(co.get("by_execution_mode"), dict) else {}
                l.addWidget(label(f"연결된 종목 사례 {g('total_linked_cases'):,}건  ·  체결기록 {g('filled_cases'):,}건  ·  미매수 관측 {g('unfilled_virtual_candidates'):,}건  ·  수익률 확인 {g('closed_with_verified_roi'):,}건", 10))
                l.addWidget(label(f"실거래(가상계좌) {int(modes.get('PAPER', 0)) + int(modes.get('LIVE', 0)) + int(modes.get('UNKNOWN_FILLED_LEDGER', 0))} · PAPER(미매수) {int(modes.get('SHADOW_UNFILLED', 0))}", 9.5, muted=True))
                l.addWidget(label(f"원본 자료 {g('source_files_audited')}개 파일 · {g('source_tables_audited')}개 테이블 점검 · 정량 요인 {g('distinct_numeric_factors')}종 연결", 9.5)); l.addWidget(label("시점검증된 매수 전 요인 비교 · 자동 매매 반영 없음", 11, color="#c6dcf0", bold=True))
                fac = [x for x in co.get("factors_preview") or [] if isinstance(x, dict)]
                if not fac: l.addWidget(label("유효 거래·지표 표본 부족 또는 연결 근거 미확인 · 조건 변경 없이 계속 수집", 10, muted=True))
                for x in fac[:5]:
                    name = str(x.get("feature", "지표")); name = name[:42] + "…" if len(name) > 42 else name; l.addWidget(label(f"{name} · {x.get('frame', '')} · {x.get('execution_mode', '')} · 비교 {int(x.get('samples', 0) or 0)}건", 9.5))
                    l.addWidget(label(f"상위·하위 수익률 차이 {float(x.get('delta_pp', 0) or 0):+.2f}%p · " + ("기간 분리 방향 재현" if x.get("status") == "DIRECTION_REPLICATED" else "탐색 단계"), 9, muted=True))
                cut = len(co.get("sidecar_truncated") or {}) if isinstance(co.get("sidecar_truncated"), dict) else 0
                if g("source_tables_unlinked") > 0 or g("source_files_skipped") > 0 or cut > 0: l.addWidget(label(f"추가 연결 검증 필요: 미연결 원본 테이블 {g('source_tables_unlinked')}개 · 파일 점검 제외 {g('source_files_skipped')}개 · 분석 입력 제한 테이블 {cut}개 (원본 ZIP에는 보존)", 9.5, color="#e5be7c"))
            self.body.addWidget(f)
        ev = rep.get("approved_metrics_v048")
        if isinstance(ev, dict):
            f, l = card(spacing=2); l.addWidget(label("매수·보유·청산 정량 기록", 13, bold=True)); n = int(ev.get("entry_records", 0) or 0); roles = ev.get("by_role") if isinstance(ev.get("by_role"), dict) else {}
            l.addWidget(label(f"총 {n}건  ·  실제·모의 체결 {int(roles.get('ACTUAL', 0))}건  ·  가상추적 {int(roles.get('VIRTUAL', 0))}건", 10, muted=True)); cov = ev.get("coverage") if isinstance(ev.get("coverage"), dict) else {}
            for k, lab in zip(("02", "05", "09", "10", "11", "13", "14", "15", "16"), ("호가 스프레드", "주문 단계별 지연", "매수봉 캔들 형태", "ATR·볼린저", "진입 전 VWAP", "진입 후 MFE·MAE", "단계별 청산", "기준시장 대비 성과", "공격적 체결량·CVD")):
                known = int((cov.get(k) or {}).get("known", 0) or 0) if isinstance(cov.get(k), dict) else 0; l.addWidget(label(f"{lab}  {known}/{n}건 수집", 9.5, color="#6adfb7" if known > 0 else "#aabacd"))
            conf = ev.get("17") if isinstance(ev.get("17"), dict) else {}; l.addWidget(label(f"성과통계 검증 거래 {int(conf.get('verified_closed_n', 0) or 0)}건 · 95% 신뢰구간은 검증 종료거래 20건 이상에서 산출", 9.5, muted=True)); self.body.addWidget(f)

# =====================================================================================================  시장 점수 (renderMarket)
class MarketFullPage(Page):
    """시장 점수: stock and coin panels with the regime gauge, the factor tiles and the 10 score bands whose average return is by the score AT THE BUY of each finished trade (1.0.4).
    The score plane (score_snapshot_v005) is polled every 5 s like the phone's service; fresh <= 25 s, late <= 10 min shown WITH its age, older = 'delayed' notice."""
    def __init__(self, win=None):
        super().__init__(); self.win = win; self.rec = {}; self.plane = {}; self.plane_at = 0; self.collecting = False; self.last_start = 0.0; self.panels = {}; self._sig = None
        self.col.addWidget(label("시장 점수", 17, bold=True)); self.row = Grid2(); self.col.addWidget(self.row); self.col.addStretch(1); self.row.set_items([self._panel("stock"), self._panel("coin")])
        self.timer = QtCore.QTimer(self); self.timer.timeout.connect(self._poll); self.timer.start(1000)
    def _panel(self, which):
        f, l = card(margins=(11, 9, 11, 9), spacing=3); l.addWidget(label("코인 시장" if which == "coin" else "주식 시장", 15, bold=True)); st = label("수집 대기", 10, color="#9fbfe1"); st.setWordWrap(True); l.addWidget(st); g = W.MarketRegimeGauge(); l.addWidget(g)
        up = label("", 9, muted=True); l.addWidget(up); body = QtWidgets.QVBoxLayout(); body.setSpacing(2); l.addLayout(body); self.panels[which] = (st, g, up, body); return f
    def _poll(self):
        """scheduleMarketScoreV005: at most one request, at most every 5 s, only while the engine runs."""
        if self.collecting or time.time() - self.last_start < 5.0 or not self.win or not getattr(self.win, "bridge", None) or getattr(self.win, "demo", False): return
        self.collecting = True; self.last_start = time.time()
        def done(r):
            self.collecting = False
            if isinstance(r, dict) and r.get("schema") == "ARTITRADE_MARKET_SCORE_PLANE_V005": self.plane = r; self.plane_at = int(time.time() * 1000); self._sig = None; self.refresh()
        _run_bg(self.win.bridge.score_snapshot, done)
    def update_data(self, d):
        self.rec = d.get("records") or {}
        if d.get("demo") and self.rec.get("market_score_plane_v005"): self.plane = self.rec["market_score_plane_v005"]; self.plane_at = int(self.rec.get("market_score_plane_v005_at") or time.time() * 1000)
        self.refresh()
    def refresh(self):
        now = int(time.time() * 1000); stock, coin = R.choose_scores(self.plane, self.plane_at, now, self.rec.get("market_research"))
        sig = (json.dumps([stock, coin], sort_keys=True, default=str)[:4000], len(M.calc_stats(self.rec, "coin", "ma").executions), now // 5000)
        if sig == self._sig: return
        self._sig = sig
        for which, data in (("stock", stock), ("coin", coin)):
            st, g, up, body = self.panels[which]; st.setText(str(data.get("status") or "수집 대기")); g.set_score(data); asof = M.num(data, "asof")
            up.setText("갱신 " + R.format_kst(int(asof * 1000)) if M.finite(asof) and asof > 0 else ""); clear_layout(body); crypto = which == "coin"
            facs = [x for x in (data.get("factors") or []) if isinstance(x, dict)]
            if facs:
                body.addWidget(label("점수 요인", 11, bold=True)); fg = Grid2(); fg.set_items([self._evidence(x, crypto) for x in facs]); body.addWidget(fg)
            body.addWidget(label("매수 시점 점수 구간별 평균 손익률", 12.5, bold=True)); hdr = QtWidgets.QHBoxLayout()
            for t, al in (("시장점수", QtCore.Qt.AlignLeft), ("매수 후 평균 손익", QtCore.Qt.AlignRight), ("관측시간", QtCore.Qt.AlignRight)): hdr.addWidget(label(t, 10, muted=True, align=al), 1)
            body.addLayout(hdr)
            for band, active, text, sign, hours in R.market_band_rows(data, R.market_trades(self.rec, which)):
                f = QtWidgets.QFrame(); f.setStyleSheet(f"background:{T.SURFACE_HIGH if active else 'transparent'};border:1px solid {T.LINE if active else 'transparent'};border-radius:6px;"); h = QtWidgets.QHBoxLayout(f); h.setContentsMargins(4, 2, 4, 2)
                h.addWidget(label(band, 11, color="#67dfb9" if active else "#bcd2e9", bold=active), 1); h.addWidget(label(text, 11.5, color=(T.MUTED if sign is None else "#5adfb7" if sign else "#ff8595"), bold=True, align=QtCore.Qt.AlignRight), 1); h.addWidget(label(hours, 10.5, muted=True, align=QtCore.Qt.AlignRight), 1); body.addWidget(f)
    def _evidence(self, factor, crypto):
        """marketEvidenceCard: the signed contribution (-100..+100) is the figure; the raw value stays an observation."""
        f, l = card(margins=(9, 7, 8, 6), spacing=1); l.addWidget(label(str(factor.get("name", "근거 미기록")), 9, color="#a8c1db")); impact = M.num(factor, "impact"); disp = f"{impact:+.1f} / ±100" if M.finite(impact) else "점수 미기록"
        l.addWidget(label(disp, 11.5, color="#fd919b" if impact < 0 else "#77e5b4" if impact > 0 else "#e5edfd", bold=True)); obs = M.num(factor, "value")
        if M.finite(obs): l.addWidget(label(("기초지표 " if crypto else "관측값 ") + f"{obs:+.2f}", 8.5, muted=True))
        return f

def install(win):
    pages = {"research": ResearchPage(win), "scores": ScoresPage(), "ai": AiPage(win)}
    win.add_page("research", "연구", pages["research"], "분석 · 리서치"); win.add_page("scores", "점수 비교", pages["scores"], "분석 · 리서치"); win.add_page("ai", "AI 분석", pages["ai"], "분석 · 리서치")
    if "market" in win.pages: win.replace_page("market", MarketFullPage(win))
    win.research_pages = pages
