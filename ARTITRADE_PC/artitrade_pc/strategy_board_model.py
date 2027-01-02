"""Data model of the strategy board / holdings / home screens: faithful port of UnifiedVisualActivity.calculateStats / calculateStatsTf / prepareTrends / integratedHoldings /
tradePnL, RealizedTrend (cumulative, anchored), DashboardCountPolicyV0570 / V0980, HoldSessions, StrategyInsights, StrategyPattern, StrategyDashboardScope, IntegratedPalette.
Everything is pure Python (no Qt) so it is unit-tested directly. A missing / unreadable source stays NaN, never a fake 0 (same rule as the phone)."""
import datetime as dt, json, math, pathlib, re
from dataclasses import dataclass, field
from . import model as M, analysis as A, edition, paths

NAN = float("nan"); finite = M.finite; num = M.num

# ------------------------------------------------------------------ names, frames, palette
def strategy_name(m, s):
    if s == "trend": return "마켓트렌드"
    if s == "unified": return "유니파이드 전략"
    if s == "swap": return "스와핑"
    if s == "panic": return "마켓패닉"
    if s == "sref": return "기준봉(S)"
    if s == "sma": return "MA(S)"
    if m == "coin": return "MA" if s == "ma" else "기준봉"
    return {"ma": "MA", "close": "종가베팅", "gmo": "수급매매"}.get(s, "기준봉")
def tf_label(tf): return {"5m": "5분", "30m": "30분", "60m": "1시간", "day": "일봉"}.get(tf, tf)
def norm_frame(raw):
    """HistorySelection.frame"""
    x = (raw or "").strip().lower()
    if x in ("5m", "5min", "5", "5분"): return "5m"
    if x in ("30m", "30min", "30", "30분"): return "30m"
    if x in ("60m", "60min", "60", "1h", "1시간"): return "60m"
    if x in ("day", "1d", "d", "daily", "일봉"): return "day"
    return ""
def time_frame_of(row):
    if edition.LIVE: return ""
    for k in ("tf", "timeframe", "frame", "account_frame", "strategy_tf"):
        if row.get(k) not in (None, ""): return norm_frame(str(row[k]))
    return ""
_PALETTE = {"stock/at": "#70a6ff", "stock/ma": "#b096ff", "stock/close": "#ffaa6e", "stock/gmo": "#60d6e2", "stock/trend": "#f080c4",
            "coin/general": "#4adea0", "coin/unified": "#2ee6c8", "coin/swap": "#62beff", "coin/panic": "#ffc45c", "coin/ma": "#e2ce54", "coin/trend": "#ff8478"}
def palette(m, s): return _PALETTE.get(f"{m}/{s}", "#a0acbe")
def show_frame_charts(s): return not edition.LIVE and s not in ("close", "gmo", "swap", "panic", "unified")
def frames_of(s): return ["30m", "60m", "day"] if s == "trend" else ["5m", "30m", "60m", "day"]
def is_discarded(m, s): return (m == "coin" and s in ("general", "trend")) or (m == "stock" and s == "at")
def is_short(s): return s in ("sref", "sma")

def strategy_table(m): return [("at", "기준봉"), ("ma", "MA"), ("close", "종가베팅"), ("gmo", "수급매매"), ("trend", "마켓트렌드")] if m == "stock" else [("unified", "유니파이드 전략"), ("swap", "스와핑"), ("panic", "마켓패닉"), ("general", "기준봉"), ("sref", "기준봉(S)"), ("ma", "MA"), ("sma", "MA(S)"), ("trend", "마켓트렌드")]
def strategy_list(m): return [d for d in strategy_table(m) if not is_discarded(m, d[0]) and not is_short(d[0]) and not M._gone(m, d[0])]
def dashboard_list(m): return [(s, M.with_badge(m, s, t)) for s, t in strategy_list(m) if not is_short(s)]
def strategy_list_held(rec, m, snapshot=None):
    """Holdings / waiting lists: a position or waiting order of a discarded strategy that is still open stays listed (an open position must never become invisible)."""
    out = []
    for s, t in strategy_table(m):
        if not is_discarded(m, s): out.append((s, t)); continue
        st = calc_ext(rec, m, s, snapshot)
        if st.positions or st.pending: out.append((s, t))
    return out

# ------------------------------------------------------------------ row helpers
def tag(r):
    for k in ("strategy", "strategy_name", "engine", "tf", "mode", "account", "bucket"):
        v = str(r.get(k) or "").lower()
        if v: return v
    return ""
def belongs(r, m, s):
    if m == "coin" or s == "close" or s == "ma": return True
    t = tag(r)
    if s == "gmo": return "gmo" in t or "수급" in t
    return not any(x in t for x in ("ma", "gmo", "close", "cw", "종가", "수급"))
def _array(o, *keys):
    for k in keys:
        if isinstance(o.get(k), list): return o[k]
    return []
def rows(o, m, s, *keys):
    src = _array(o, *keys)
    if m == "coin" or s == "close" or s == "ma": return [r for r in src if isinstance(r, dict)]
    return [r for r in src if isinstance(r, dict) and belongs(r, m, s)]
def is_trend_row(r):
    mode = str(r.get("entry_mode") or "").upper(); status = str(r.get("status") or "").upper(); id_ = str(r.get("id") or ""); reason = str(r.get("reason") or "").upper()
    return str(r.get("strategy") or "").lower() == "trend" or "MARKET_TREND" in mode or "마켓트렌드" in mode or status.startswith("TREND_") or id_.startswith("MT43:") or id_.startswith("MT54:") or reason.startswith("MARKET_TREND_")
def side_of(r): return str(r.get("side", r.get("type", ""))).upper()
def is_sell(r): s = side_of(r); return "SELL" in s or "매도" in s
def is_buy(r): s = side_of(r); return "BUY" in s or "매수" in s
def sell_pnl(r): return num(r, "net_profit", "net_realized", "net_pnl", "pnl", "profit")
def _sum(rows_, sells_only):
    t, known = 0.0, False
    for r in rows_:
        if sells_only:
            if not is_sell(r): continue
            v = num(r, "net_profit", "net_realized", "net_pnl", "pnl", "profit")
        else: v = num(r, "net_pnl", "unrealized_pnl", "pnl", "paper_pnl")
        if finite(v): t += v; known = True
    return t if known else NAN

# ---- DashboardCountPolicyV0980 / V0570
def _position_key(r, i):
    key = str(r.get("position_uid") or "").strip()
    if not key:
        try: pid = int(float(r.get("position_id") or r.get("source_position_id") or 0))
        except (TypeError, ValueError): pid = 0
        if pid > 0: key = f"p{pid}"
    if not key:
        code = str(r.get("code") or r.get("symbol") or ""); entry = str(r.get("entry_at") or r.get("entry_date") or "")
        key = f"row{i}" if not code or not entry else f"c{code}|{entry}"
    return key
def position_win_rate(executions):
    by = {}
    for i, r in enumerate(executions or []):
        if not isinstance(r, dict) or not is_sell(r): continue
        v = num(r, "net_profit", "net_realized", "net_pnl", "pnl", "profit")
        if not finite(v): continue
        k = _position_key(r, i); by[k] = by.get(k, 0.0) + v
    return (100.0 * sum(1 for t in by.values() if t > 0) / len(by)) if by else NAN
def frame_win_rate(perf):
    if not isinstance(perf, dict): return NAN
    w = n = 0.0
    for k, q in perf.items():
        if k == "all" or not isinstance(q, dict): continue
        rate, cnt = num(q, "win_rate"), num(q, "win_rate_n")
        if finite(rate) and finite(cnt) and cnt > 0: w += rate * cnt; n += cnt
    return w / n if n > 0 else NAN
def gmo_buy_sell(executions):
    positions, orders, buy, sell = set(), set(), 0, 0
    for r in executions or []:
        if is_buy(r):
            who = str(r.get("position_uid") or "").strip() or f"{r.get('code', '')}|{r.get('entry_date', '')}"
            if who not in positions: positions.add(who); buy += 1
        if is_sell(r):
            o = str(r.get("order_id") or "").strip()
            if not o or o not in orders: orders.add(o) if o else None; sell += 1
    return buy, sell

# ------------------------------------------------------------------ valuation (tradePnL / positionMark / stock quote overlay)
def stock_quote_current(r, now_ms=None):
    if not r.get("stock_quote_checked_v066"): return False
    if r.get("stock_quote_status") != "FRESH": return False
    exp = int(num(r, "stock_quote_expires_ms") or 0) if finite(num(r, "stock_quote_expires_ms")) else 0
    now = now_ms if now_ms is not None else int(dt.datetime.now().timestamp() * 1000)
    return exp > 0 and now <= exp and now >= exp - 12000
def position_mark(r):
    if M.is_stock_code(r):
        if r.get("stock_quote_checked_v066"):
            v = num(r, "stock_quote_display_price")
            if finite(v) and v > 0: return v
        return num(r, "last_price", "mark", "current_price", "market_price")
    return num(r, "last_price", "mark", "current_price", "market_price")
def position_entry(r): return num(r, "entry_price", "entry", "avg_buy_price", "buy_price")
def position_qty(r): return num(r, "qty", "quantity", "holding_qty")
def trade_pnl(r):
    """tradePnL(r,"positions")"""
    if M.is_stock_code(r):
        mark = position_mark(r)
        if not finite(mark) or mark <= 0: return num(r, "net_pnl", "unrealized_pnl", "paper_pnl", "pnl")
        if str(r.get("strategy") or "").lower() == "news": return M.pos_pnl(r)
        return M.stock_net_pnl(r, mark)                       # one valuation for card, dashboard and list (sell fee, tax and buy fee included)
    v = num(r, "net_pnl", "unrealized_pnl", "paper_pnl", "pnl")
    if finite(v): return v
    return M.coin_net_pnl(r, position_mark(r))
def trade_return_pct(r, profit):
    up = num(r, "unrealized_pct")
    if finite(up) and (not M.is_stock_code(r) or str(r.get("strategy") or "").lower() == "news"): return up
    entry, mark = position_entry(r), position_mark(r)
    paid = M.pos_cost(r)
    if finite(profit) and finite(paid) and paid > 0: return profit / paid * 100.0
    if finite(up): return up
    return (mark / entry - 1.0) * 100.0 if finite(entry) and entry > 0 and finite(mark) and mark > 0 else NAN
def overlay_live_stock_quotes(snapshot, positions):
    """Only quote evidence from the 2.5 s heartbeat, never an executable depth or a fill (overlayLiveStockQuotes)."""
    live = ((snapshot or {}).get("stock_quote_live_v086") or ((snapshot or {}).get("strategy_runtime") or {}).get("stock_quote_live_v086") or {}); quotes = live.get("quotes") if isinstance(live, dict) else None
    if not isinstance(quotes, dict): return
    for h in positions:
        if not M.is_stock_code(h): continue
        code = str(h.get("code") or h.get("symbol") or "").strip()
        if code.startswith("A") and len(code) == 7: code = code[1:]
        if code.endswith("_NX"): code = code[:-3]
        q = quotes.get(code)
        if not isinstance(q, dict): continue
        price = num(q, "price")
        if not finite(price) or price <= 0: continue
        h.update(stock_quote_checked_v066=True, stock_quote_status=q.get("status", "NOT_RECEIVED"), stock_quote_source=q.get("source", ""), stock_quote_venue=q.get("venue", ""),
                 stock_quote_exchange_at=q.get("exchange_at", ""), stock_quote_received_at=q.get("received_at", ""), stock_quote_expires_ms=int(q.get("expires_ms", 0) or 0), stock_quote_display_price=price)

# ------------------------------------------------------------------ Stats
@dataclass
class ExtStats(M.Stats):
    flow_pending: int = 0; flow_bought: int = 0; flow_holding: int = 0; flow_sold: int = 0; flow_known: bool = False; research: list = field(default_factory=list)

def _reconcile_stock_holding(st, m):
    if m != "stock" or not st.positions: return
    total, any_known = 0.0, False
    for h in st.positions:
        v = trade_pnl(h)
        if finite(v): total += v; any_known = True
    if any_known:
        st.unrealized = total
        if finite(st.realized): st.total = st.realized + total
def _normalize_fresh_zero(st):
    if not st.source_ready: return
    if st.flow_sold == 0 and not st.executions and not finite(st.realized): st.realized = 0.0
    if not st.positions and not finite(st.unrealized): st.unrealized = 0.0
    if finite(st.realized) and finite(st.unrealized): st.total = st.realized + st.unrealized

def calc_ext(rec, m, s, snapshot=None):
    """calculateStats (trend and non-trend branches). `snapshot` = the engine snapshot (strategy_runtime) used by the live stock quote overlay."""
    l = M.ledger(rec, m, s); st = ExtStats(); st.source_ready = M._source_ready(l)
    st.source_error = bool(re.search(r"ERROR|CORRUPT|FAIL", str((l.get("load_diagnostic") or {}).get("stage", "")).upper()))
    if s == "trend":
        allp = _array(l, "positions"); st.positions = [x for x in allp if isinstance(x, dict) and x.get("status") == "TREND_OPEN" and (num(x, "qty") or 0) > 0]
        if m == "stock": overlay_live_stock_quotes(snapshot, st.positions)
        watches = (rec.get("market_trend_watch") or {}).get(m) or []
        st.pending = [c for c in watches if isinstance(c, dict) and time_frame_of(c) != "5m"]
        st.executions = [x for x in _array(l, "executions") if isinstance(x, dict)]
        st.realized = num(l, "realized_pnl"); st.unrealized = num(l, "unrealized_pnl")
        if finite(st.realized) and finite(st.unrealized): st.total = st.realized + st.unrealized
        bought = sum(1 for x in st.executions if str(x.get("side", "")).upper() == "BUY"); sold = sum(1 for x in st.executions if str(x.get("side", "")).upper() == "SELL")
        st.win = position_win_rate(st.executions); st.bought, st.closed = bought, sold
        st.flow_pending, st.flow_holding, st.flow_bought, st.flow_sold, st.flow_known = len(st.pending), len(st.positions), bought, sold, True
        perf = l.get("performance_by_frame")
        if isinstance(perf, dict):
            fb = fh = fs = 0; any_ = False
            for k, q in perf.items():
                if k == "all" or not isinstance(q, dict) or "bought_count" not in q: continue
                any_ = True; fb += int(q.get("bought_count") or 0); fh += int(q.get("open_count") or 0); fs += int(q.get("closed_count") or 0)
            if any_:
                st.flow_bought, st.flow_holding, st.flow_sold, st.bought, st.closed = fb, fh, fs, fb, fs
                hub = frame_win_rate(perf)
                if finite(hub): st.win = hub
        st.held = len(st.positions); _reconcile_stock_holding(st, m); _normalize_fresh_zero(st); return st
    st.positions = rows(l, m, s, "positions", "holdings")
    if m == "stock": overlay_live_stock_quotes(snapshot, st.positions)
    st.pending = [c for c in rows(l, m, s, "pending", "pending_orders", "orders", "candidates") if not c.get("ledger_is_virtual_only") and not c.get("virtual_entered")]
    st.executions = rows(l, m, s, "executions", "fills", "transactions", "trades")
    if m == "stock" and s in ("at", "gmo"):
        rr = uu = 0.0; rk = uk = False
        for a in _array(l, "accounts"):
            if not isinstance(a, dict) or not belongs(a, m, s): continue
            x = num(a, "realized_pnl", "realized", "net_realized"); y = num(a, "unrealized_pnl", "holding", "holding_pnl")
            if finite(x): rr += x; rk = True
            if finite(y): uu += y; uk = True
        if rk: st.realized = rr
        if uk: st.unrealized = uu
    if not finite(st.realized): st.realized = num(l, "realized_pnl", "realized_profit", "net_realized", "realized")
    if not finite(st.unrealized): st.unrealized = num(l, "unrealized_pnl", "unrealized_profit", "holding_pnl", "holding")
    if not finite(st.realized): st.realized = _sum(st.executions, True)
    if not finite(st.unrealized): st.unrealized = _sum(st.positions, False)
    st.total = st.realized + st.unrealized if finite(st.realized) and finite(st.unrealized) else num(l, "total_pnl", "net_pnl", "profit", "total_profit")
    if m == "stock": _reconcile_stock_holding(st, m)
    buy_pids, sell_pids = set(), set()
    for idx, r in enumerate(st.executions):
        side = side_of(r); pk = M._exec_pos_key(r, idx)
        if "BUY" in side or "매수" in side: buy_pids.add(pk)
        if "SELL" in side or "매도" in side:
            sell_pids.add(pk)
    buy, sell = len(buy_pids), len(sell_pids - {M._exec_pos_key(p, -1 - i) for i, p in enumerate(st.positions)})
    st.closed = sell
    st.win = position_win_rate(M.finished(st.executions, st.positions))
    rw = num(l, "win_rate", "win_rate_pct")
    if finite(rw): st.win = rw
    st.flow_pending, st.flow_holding, st.flow_bought, st.flow_sold = len(st.pending), len(st.positions), buy, sell
    perf = l.get("performance_by_frame")
    if isinstance(perf, dict):
        fp = fb = fh = fs = 0; any_ = False
        for k, q in perf.items():
            if k == "all" or not isinstance(q, dict): continue
            any_ = True; fp += int(q.get("pending_count") or 0); fb += int(q["bought_count"]) if "bought_count" in q else int(q.get("total_trades") or 0); fh += int(q.get("open_count") or 0); fs += int(q.get("closed_count") or 0)
        if any_: st.flow_pending, st.flow_bought, st.flow_holding, st.flow_sold = fp, fb, fh, fs
    st.bought = 0; st.held = len(st.positions); _normalize_fresh_zero(st); return st

def _filter_tf(src, tf): return [r for r in src if isinstance(r, dict) and str(r.get("tf", r.get("frame", "")) or "") == tf]
def calc_ext_tf(rec, m, s, tf, allst):
    """calculateStatsTf"""
    st = ExtStats(); st.source_ready, st.source_error = allst.source_ready, allst.source_error
    st.positions, st.pending, st.executions = _filter_tf(allst.positions, tf), _filter_tf(allst.pending, tf), _filter_tf(allst.executions, tf)
    l = M.ledger(rec, m, s); pf = l.get("performance_by_frame"); p = pf.get(tf) if isinstance(pf, dict) and isinstance(pf.get(tf), dict) else None
    if p is not None:
        st.realized = num(p, "realized_won", "realized_pnl", "realized"); st.unrealized = num(p, "holding_won", "unrealized_pnl", "holding")
        st.flow_pending = int(p.get("pending_count", len(st.pending)) or 0); st.flow_bought = int(p["bought_count"]) if "bought_count" in p else int(p.get("total_trades") or 0)
        st.flow_holding = int(p.get("open_count", len(st.positions)) or 0); st.flow_sold = int(p.get("closed_count") or 0); st.flow_known = True
    if not finite(st.realized) or not finite(st.unrealized):
        for a in _array(l, "accounts"):
            if not isinstance(a, dict) or str(a.get("tf", "")) != tf: continue
            rr, uu = num(a, "realized_pnl", "realized", "net_realized"), num(a, "unrealized_pnl", "holding", "holding_pnl")
            if finite(rr): st.realized = rr
            if finite(uu): st.unrealized = uu
    if not finite(st.realized): st.realized = _sum(st.executions, True)
    if not finite(st.unrealized): st.unrealized = _sum(st.positions, False)
    if finite(st.realized) and finite(st.unrealized): st.total = st.realized + st.unrealized
    known = wins = sell = 0
    for r in st.executions:
        if is_sell(r):
            sell += 1; v = sell_pnl(r)
            if finite(v): known += 1; wins += v > 0
    st.closed = sell
    if known > 0: st.win = wins * 100.0 / known
    fw = position_win_rate(st.executions)
    if finite(fw): st.win = fw
    if p is not None:
        hub = num(p, "win_rate")
        if finite(hub): st.win = hub
    if not st.flow_known:
        st.flow_pending, st.flow_holding, st.flow_sold = len(st.pending), len(st.positions), st.closed; st.flow_bought = max(st.flow_holding + st.flow_sold, st.bought)
    st.held = len(st.positions); _reconcile_stock_holding(st, m); _normalize_fresh_zero(st); return st

# ------------------------------------------------------------------ RealizedTrend
@dataclass
class Series: timestamps: list; values: list
EMPTY = Series([], [])
def cumulative(events, max_points):
    ev = sorted(((a, v) for a, v in events if a > 0 and finite(v)), key=lambda e: e[0])
    if not ev: return Series([], [])
    keep = max(1, max_points); start = max(0, len(ev) - keep); ts, vals, s = [], [], 0.0
    for i, (a, v) in enumerate(ev):
        s += v
        if i >= start: ts.append(a); vals.append(s)
    return Series(ts, vals)
def anchored(series, current, now_ms):
    """The line ends at the CURRENT confirmed figure of the card (RealizedTrend.anchored)."""
    base = series or Series([], [])
    if not finite(current): return base
    n = len(base.values)
    if n == 0: return base if current == 0 or now_ms <= 0 else Series([now_ms], [current])
    shift = current - base.values[-1]; add = len(base.timestamps) == n and base.timestamps[-1] < now_ms
    ts = (list(base.timestamps) if len(base.timestamps) == n else [0] * n); vals = [v + shift for v in base.values]
    if add: ts.append(now_ms); vals.append(current)
    else: vals[-1] = current
    return Series(ts, vals)
def trend_key(m, s, frame): return f"{m}/{s}/{frame}"
def prepare_trends(totals, frames, now_ms):
    """prepareTrends: totals {(m,s): ExtStats}, frames {(m,s,tf): ExtStats} -> {'m/s/frame': Series, 'integrated/all': Series}."""
    ready, ievents, ireal, iknown = {}, [], 0.0, True
    for (m, s), st in totals.items():
        grouped = {"all": []}
        if show_frame_charts(s):
            for tf in frames_of(s): grouped[tf] = []
        for r in st.executions:
            if not is_sell(r): continue
            pnl, at = sell_pnl(r), M.row_ts(r)
            if at <= 0 or not finite(pnl): continue
            grouped["all"].append((at, pnl))
            if not is_short(s) and not is_discarded(m, s): ievents.append((at, pnl))
            f = time_frame_of(r)
            if f in grouped: grouped[f].append((at, pnl))
        if is_short(s) or is_discarded(m, s): pass
        elif finite(st.realized): ireal += st.realized
        else: iknown = False
        for k, ev in grouped.items():
            ref = st if k == "all" else frames.get((m, s, k))
            ready[trend_key(m, s, k)] = anchored(cumulative(ev, 100), ref.realized if ref else NAN, now_ms)
    ready["integrated/all"] = anchored(cumulative(ievents, 180), ireal if iknown else NAN, now_ms)
    return ready

def build_all(rec, snapshot=None, now_ms=None):
    """Everything the board screens need from one records tree: totals for every strategy of the table, frame stats, trends."""
    now_ms = now_ms or int(dt.datetime.now().timestamp() * 1000); totals, frames = {}, {}
    for m in ("stock", "coin"):
        for s, _ in strategy_table(m):
            totals[(m, s)] = calc_ext(rec, m, s, snapshot)
            if show_frame_charts(s):
                for tf in frames_of(s): frames[(m, s, tf)] = calc_ext_tf(rec, m, s, tf, totals[(m, s)])
    return totals, frames, prepare_trends(totals, frames, now_ms)

# ------------------------------------------------------------------ pause state (strategyStopped)
def pause_state():
    try:
        r = json.loads(json.loads((paths.state_dir() / "ma_wait_pause.json").read_text(encoding="utf-8"))["result"])
        return r["state"] if r.get("ok") else None
    except Exception: return None
def strategy_stopped(market, ui, frame, state=None):
    state = pause_state() if state is None else state
    if not state: return False
    sid = "reference" if ui == "general" else ui
    for row in (state.get("markets") or {}).get(market, []) or []:
        if row.get("id") != sid: continue
        if row.get("paused"): return True
        return bool(frame and frame in (row.get("paused_frames") or []))
    return False

# ------------------------------------------------------------------ HoldSessions
GMO_SELL_SESSION = 16
CLOSED = ["2026-10-09", "2026-12-25", "2026-12-31"]
def is_session(d): return d.weekday() < 5 and d.isoformat() not in CLOSED
def session_index(entry, today):
    if entry is None or today is None or today < entry: return 0
    n, d = 0, entry
    for _ in range(800):
        if d > today: break
        n += is_session(d); d += dt.timedelta(days=1)
    return n
def day_of(ms): return None if ms <= 0 else dt.datetime.fromtimestamp(ms / 1000, M.KST).date()
def elapsed(frm, to):
    if frm <= 0 or to < frm: return ""
    mins = (to - frm) // 60000; return f"{mins // 1440:02d}:{(mins % 1440) // 60:02d}:{mins % 60:02d}"
def stock_label(bought, now, gmo, limit):
    t = elapsed(bought, now)
    if not t: return ""
    n = session_index(day_of(bought), day_of(now)); sell = GMO_SELL_SESSION if gmo else limit
    return t if n < 1 else t + f" ({n}" + (f"/{sell}" if sell >= 1 else "") + ")"
def _days(d): r = round(d * 10.0) / 10.0; return str(int(r)) if r == int(r) else f"{r:.1f}"
def coin_label(bought, now, hold_until):
    t = elapsed(bought, now)
    if not t: return ""
    if hold_until <= bought: return t
    return t + f" ({_days((now - bought) / 86400000.0)}/{_days((hold_until - bought) / 86400000.0)})"
def parse_millis(text):
    t = (text or "").strip()
    if not t or t.lower() == "null": return 0
    try:
        d = dt.datetime.fromisoformat(t.replace(" ", "T").replace("Z", "+00:00"))
        if d.tzinfo is None: d = d.replace(tzinfo=M.KST)
        return int(d.timestamp() * 1000)
    except ValueError: return 0
def hold_duration(frm, to):
    if frm <= 0 or to <= frm: return ""
    mins = (to - frm) // 60000
    if mins < 60: return f"{max(1, mins)}분"
    hours = mins // 60
    return f"{hours}시간 {mins % 60}분" if hours < 48 else f"{hours // 24}일 {hours % 24}시간"

# ------------------------------------------------------------------ position texts
def first_profit_target_value(p, market, source):
    planned = num(p, "first_profit_target")
    if finite(planned) and planned > 0: return planned
    if market == "stock" and str(source).lower() in ("at", "기준봉"):
        t = num(p, "exit_first_target")
        if not finite(t) or t <= 0: t = num(p, "ref_bodytop")
        return t if finite(t) and t > 0 else NAN
    t = num(p, "first_target", "target", "target_price"); return t if finite(t) and t > 0 else NAN
def stock_at_first_target_display(p, market, source):
    if p is None: return "원장 확인 중"
    if market == "stock" and str(source).lower() in ("at", "기준봉"):
        t = num(p, "exit_first_target")
        if not finite(t) or t <= 0: t = num(p, "ref_bodytop")
        return M.price(t) if finite(t) and t > 0 else "기준봉 상단 미확인"
    v = num(p, "first_target", "target", "target_price"); return M.price(v) if finite(v) and v > 0 else "미기록"
def first_profit_target_text(p, market, source):
    planned = num(p, "first_profit_target")
    return M.price(planned) if finite(planned) and planned > 0 else stock_at_first_target_display(p, market, source)
def stop_loss_text(p):
    price = num(p, "stop_loss_price")
    if not finite(price) or price <= 0: return "미확인"
    pct = num(p, "stop_loss_pct")
    return M.price(price) + (f" ({pct:.1f}%)" if finite(pct) else "")
def position_buy_reason(r):
    basis = str(r.get("buy_basis") or "").strip()
    if basis: return basis
    actual = M.trade_reason(r, "매수"); recorded = str(r.get("buy_reason_source") or "")
    if not recorded and actual == "원장에 매수 사유가 기록되지 않음": actual = "매수체결 근거 미연결 · 원본 BUY 체결 확인 필요"
    elif recorded: actual = "매수체결 근거 · " + actual
    sig = str(r.get("buy_signal_reason") or "").strip()
    if sig:
        readable = M.short_reason(sig, "매수")
        if is_trend_row(r): readable = readable.replace("기준봉", "전환봉")
        if readable.startswith("원본 판단코드 확인 필요"): readable = "원본 신호코드 " + (sig if len(sig) <= 90 else sig[:87] + "…")
        actual += "\n신호선정 근거 · " + readable
    return actual
def holding_drawer_key(p, market, source):
    uid = str(p.get("position_uid") or "").strip()
    return "uid|" + uid if uid else f"{market}|{source}|{p.get('code', p.get('market', ''))}|{p.get('position_id', p.get('source_position_id', ''))}|{p.get('tf', '')}"
def btc_tag(r): t = str((r or {}).get("btc_follow") or "").strip(); return f"  ·  {t}" if t else ""
def usdt(v):
    if not finite(v) or v <= 0: return "—"
    return (f"{v:,.2f}" if v >= 1000 else f"{v:,.4f}" if v >= 1 else f"{v:.6f}")
def price_age(mark_at):
    if mark_at <= 0: return "대기"
    sec = max(0, int(dt.datetime.now().timestamp()) - mark_at // 1000)
    return f"{sec}초 전" if sec < 60 else f"{sec // 60}분 전" if sec < 3600 else f"{sec // 3600}시간 전"
def is_short_row(p): return p is not None and "rule" in p and "leg_side" in p
def symbol_url(row, market):
    raw = str(row.get("code") or row.get("market") or "").strip().upper()
    if market == "stock": return f"https://finance.naver.com/item/main.naver?code={raw}" if re.fullmatch(r"[0-9]{6}", raw) else None
    pair = raw[len("CRIX.UPBIT."):] if raw.startswith("CRIX.UPBIT.") else raw
    return f"https://upbit.com/exchange?code=CRIX.UPBIT.{pair}" if re.fullmatch(r"(KRW|BTC|USDT)-[A-Z0-9]{2,20}", pair) else None

# ------------------------------------------------------------------ integrated holdings
@dataclass
class Held: market: str; strategy: str; row: dict
def integrated_holdings(rec, snapshot=None, stats_by=None):
    out, seen = [], set()
    for m in ("stock", "coin"):
        for s, _ in strategy_list_held(rec, m, snapshot):
            st = (stats_by or {}).get((m, s)) or calc_ext(rec, m, s, snapshot)
            for i, r in enumerate(st.positions):
                status = str(r.get("status") or "").upper()
                if status in ("CLOSED", "SOLD", "RESET_B_V1"): continue
                q = num(r, "qty", "quantity", "holding_qty")
                if finite(q) and q <= 0: continue
                id_ = str(r.get("id", r.get("position_id", f"row_{i}"))); uid = str(r.get("position_uid") or "").strip(); who = uid or str(r.get("code", r.get("market", "")))
                key = f"{m}/{s}/{time_frame_of(r)}/{id_}/{who}"
                if key in seen: continue
                seen.add(key); out.append(Held(m, s, r))
    return out
def scope_title(rec, m, s, snapshot=None):
    for k, t in strategy_list_held(rec, m, snapshot):
        if k == s: return ("주식 " if m == "stock" else "코인 ") + t
    return ("주식 " if m == "stock" else "코인 ") + s

# ------------------------------------------------------------------ StrategyInsights / StrategyPattern
GOOD, RISK, WATCH, INFO = 0, 1, 2, 3
_PATTERN = "수익 나는 날의 공통 패턴"; _IMPROVE = "개선 조건 추천"
MIN_TRADES, MIN_BUCKET, CLUSTER_SIZE, CLUSTER_WIN, CLUSTER_GAP = 16, 6, 3, 70.0, 0.25
MIN_FOR_SUGGESTION = A.MIN_N * 2
_KINDS = ("FRAME", "HOUR", "WEEKDAY", "SCORE", "BTC")
def _pkey(kind, t):
    if kind == "FRAME": return t.frame or ""
    if kind == "SCORE": return A.score_band(t.buy_score)
    if kind == "BTC": return t.btc or ""
    if kind == "HOUR": return A._hour_bucket(t.entry_at) if t.entry_at > 0 else ""
    return A._weekday(t.entry_at) if t.entry_at > 0 else ""
def _frame_label(f): return {"5m": "5분봉", "30m": "30분봉", "60m": "60분봉", "day": "일봉"}.get(f, f)
def describe(kind, bucket):
    return _frame_label(bucket) if kind == "FRAME" else bucket + " 매수" if kind == "HOUR" else bucket + "요일 매수" if kind == "WEEKDAY" else "시점수 " + bucket if kind == "SCORE" else bucket
def _day(ms): return dt.datetime.fromtimestamp(ms / 1000, M.KST).date().toordinal()
def pattern(trades):
    n = len(trades or [])
    if n < MIN_TRADES: return (False, f"체결 {n}건 · {MIN_TRADES}건부터 표시")
    by_day = {}
    for t in trades:
        if t.exit_at > 0: by_day.setdefault(_day(t.exit_at), []).append(t)
    pd_trades, other, profit_days = [], [], 0
    for d in by_day.values():
        wins = sum(1 for t in d if t.win())
        if len(d) >= CLUSTER_SIZE and wins * 100.0 / len(d) >= CLUSTER_WIN: profit_days += 1; pd_trades += d
        else: other += d
    if profit_days >= 2 and len(pd_trades) >= MIN_BUCKET and len(other) >= MIN_BUCKET:
        best_kind = best_bucket = None; best_diff, bp, bq = CLUSTER_GAP, 0.0, 0.0
        for kind in _KINDS:
            p, q = {}, {}
            for t in pd_trades:
                k = _pkey(kind, t)
                if k: p[k] = p.get(k, 0) + 1
            for t in other:
                k = _pkey(kind, t)
                if k: q[k] = q.get(k, 0) + 1
            for k, v in p.items():
                if v < 3: continue
                sp = v / len(pd_trades); sq = q.get(k, 0) / len(other)
                if sp - sq > best_diff: best_diff, best_kind, best_bucket, bp, bq = sp - sq, kind, k, sp, sq
        if best_kind: return (True, f"수익 몰린 날 공통: {describe(best_kind, best_bucket)} ({round(bp * 100)}% vs {round(bq * 100)}%)")
    total_wins = sum(1 for t in trades if t.win()); best_kind = best_bucket = None; best_gap, best_rate, best_wins, best_n = A.GAP_PP, 0.0, 0, 0
    for kind in _KINDS:
        groups = {}
        for t in trades:
            k = _pkey(kind, t)
            if k: groups.setdefault(k, []).append(t)
        for k, g in groups.items():
            if len(g) < MIN_BUCKET or len(g) >= n: continue
            wins = sum(1 for t in g if t.win()); s = sum(t.pnl for t in g)
            if s <= 0: continue
            rate = wins * 100.0 / len(g); rest = (total_wins - wins) * 100.0 / (n - len(g))
            if rate - rest > best_gap: best_gap, best_kind, best_bucket, best_rate, best_wins, best_n = rate - rest, kind, k, rate, wins, len(g)
    if best_kind: return (True, f"{describe(best_kind, best_bucket)} 승률 {round(best_rate)}% ({best_wins}/{best_n}건)")
    return (False, f"뚜렷한 공통점 없음 ({n}건 검토)")
def improvement(trades):
    n = len(trades or [])
    if n < MIN_FOR_SUGGESTION: return (False, f"체결 {n}건 · {MIN_FOR_SUGGESTION}건부터 추천")
    best = next((s for s in A.suggestions(trades) if s.consistent or s.kind == "STOP"), None)
    if best is None: return (False, f"추천할 조건 없음 ({n}건 검토)")
    won = f"{best.gain:,}"
    return (True, f"{best.bucket} 손절 시 최대 +{won}원 ({best.n}건)") if best.kind == "STOP" else (True, f"{describe(best.kind, best.bucket)} 제외 시 +{won}원 ({best.n}건)")
def insights_of(market, strategy, trades):
    """What the strategy's own fills show, computed on every drawing; a line with nothing to say is not shown (owner 2027-01-02: no footnotes)."""
    p, i = pattern(trades), improvement(trades)
    return [(GOOD, _PATTERN, p[1])] * p[0] + [(INFO, _IMPROVE, i[1])] * i[0]

# ------------------------------------------------------------------ recovery caption / feed / diagnostics
RECOVERY_CAPTIONS = {"LIVE_VERIFIED": "정상 실시간 평가", "RESTART_CATCH_UP": "연결 복구 · 원본 매도단계 재평가", "CANDLE_GAP_EXIT_FIRST": "기준봉/1분봉 복구 · 보유종목 매도 우선", "BROKER_FEED_DOWN": "실시간 연결 복구 대기",
                     "HELD_NOT_SUBSCRIBED": "보유종목 재구독 필요", "NO_FRESH_EXIT_EVIDENCE": "유효한 매도 체결근거 대기", "MARKET_CLOSED": "장외 · 다음 실시간 시세 대기", "UNRESOLVED_EXECUTION": "미확정 체결 원장 대조",
                     "POLICY_MISSING": "원본 매매 정책 확인 필요", "WAIT_ENTRY_SOURCE": "신규매수 실시간 근거 대기"}
def recovery_caption(snapshot, market, strategy):
    d = (((snapshot or {}).get("recovery_scenarios_v092") or {}).get("scenario_by_strategy") or {}).get(f"{market}/{strategy}")
    return None if not isinstance(d, dict) else RECOVERY_CAPTIONS.get(str(d.get("scenario", "")), "매매복구 상태 확인 중")
def cw_error_note(rec, market, strategy):
    if (market, strategy) != ("stock", "close"): return ""
    diag = M.ledger(rec, market, strategy).get("cw_runtime_diagnostic_v087")
    reason = str((diag or {}).get("last_error") or "").strip() if isinstance(diag, dict) else ""
    return f"종가베팅 오류 · {reason}" if reason else ""
def gmo_status(rec, st, market, strategy):
    """(text, is_error) for an empty supply-demand ledger, or None. A verified empty wallet is normal and needs no warning."""
    if (market, strategy) != ("stock", "gmo") or len(st.positions) + len(st.executions) + len(st.research) != 0: return None
    stage = str((M.ledger(rec, market, strategy).get("load_diagnostic") or {}).get("stage", "")); up = stage.upper()
    failed = st.source_error or any(x in up for x in ("ERROR", "CORRUPT", "FAILED", "UNREADABLE"))
    if failed or not st.source_ready: return ((f"수급매매 원장 조회 오류 · {stage or 'SOURCE_ERROR'}" if failed else "수급매매 엔진 시작 대기 · 원장 조회 중"), failed)
    return None
def feed_info(snapshot, market, now_ms=None, link=None):
    """feedCard: realtime state derived from the engine snapshot (what UnifiedTradingService wrote into RealtimeState) + the independent link monitor.
    Returns dict(on, text, color_key, badge, offhours)."""
    snap = snapshot or {}; now = now_ms or int(dt.datetime.now().timestamp() * 1000); st = snap.get(market) if isinstance(snap.get(market), dict) else None
    connected = bool(st and st.get("connected")); feed = snap.get("stock_feed") if isinstance(snap.get("stock_feed"), dict) else None
    sub, detail = 0, "연결 확인 중"
    if market == "stock":
        sub = int((feed or {}).get("subscribed", 0) or 0); detail = (st or {}).get("status", "전략엔진 준비") if st is not None else "전략엔진 준비"
        if not connected and feed and feed.get("stage"): detail += f" · {feed.get('stage')} · {feed.get('detail', '')}"
    else: detail = (st or {}).get("status", "전략엔진 준비") if st is not None else "전략엔진 준비"
    on = connected; stale = ""
    link_state = ""; link_at = 0
    if link:
        link_at = int(link.get("_at", 0) or 0); link_state = str(link.get("kiwoom" if market == "stock" else "upbit", ""))
    rt_updated = now if st is not None else 0   # the PC reads the snapshot just taken: its age is the age of the last poll
    if on and link_at > rt_updated + 5000 and link_state in ("down", "bad"): on = False; stale = f"연결 끊김 확인 (링크 점검 {(now - link_at) // 1000}초 전)"
    text = detail if not stale else stale
    if market == "stock" and not on and feed and not stale:
        stage, reason = str(feed.get("stage") or ""), str(feed.get("detail") or "")
        if stage: text = stage + (f" · {reason}" if reason else "")
    line = ("실시간 수신" if on else "시세 대기") + (f" · 등록 {sub}종목" if sub > 0 else "") + (f" · {text}" if text else "")
    semantic_bad = bool(re.search(r"오류|실패|끊김|ERROR|FAIL|DOWN", text, re.I))
    color = "profit" if on else "loss" if semantic_bad else "wait"
    off = (feed or {}).get("offhours") if market == "stock" and feed else None
    off_line = (off or {}).get("label", "") if isinstance(off, dict) else ""
    return {"on": on, "line": line, "color": color, "badge": "LIVE" if on else "WAIT", "offhours": off_line, "offhours_paused": isinstance(off, dict) and off.get("phase") == "paused"}
def feed_title(market, strategy): return "키움 · KOSPI/KOSDAQ" if market == "stock" else ("업비트 · KRW TOP50" if strategy == "trend" else "업비트 KRW TOP100 · USDT 선물" if strategy == "unified" else "업비트 · KRW TOP35")

# ------------------------------------------------------------------ 유니파이드 전략: one card per strategy inside it
def unif_cards(st):
    """[{rule, title, side, pnl, trades, held, win}] in the fixed order of UNIF_RULES. One trade = one position id, however many parts it was bought or sold in; its win or loss is the sum of its sales, known when nothing of it is left."""
    out = {k: {"rule": k, "title": t, "side": "숏" if k in M.UNIF_SHORTS else "롱", "pnl": 0.0, "ids": set(), "open": set(), "sold": {}} for k, t in M.UNIF_RULES.items()}
    for i, r in enumerate(st.executions):
        c = out.get(str(r.get("rule") or ""))
        if c is None: continue
        key = M._exec_pos_key(r, i); c["ids"].add(key)
        v = M.exec_profit(r)
        if is_sell(r) and finite(v): c["pnl"] += v; c["sold"][key] = c["sold"].get(key, 0.0) + v
    for i, p in enumerate(st.positions):
        c = out.get(str(p.get("rule") or ""))
        if c is not None: key = M._exec_pos_key(p, i); c["ids"].add(key); c["open"].add(key)
    for c in out.values(): c["sold"] = {k: v for k, v in c["sold"].items() if k not in c["open"]}
    return [{"rule": c["rule"], "title": c["title"], "side": c["side"], "pnl": c["pnl"], "trades": len(c["ids"]), "held": len(c["open"]),
             "win": 100.0 * sum(1 for v in c["sold"].values() if v > 0) / len(c["sold"]) if c["sold"] else NAN} for c in out.values()]

# ------------------------------------------------------------------ board scopes
@dataclass
class Scope:
    key: str = "all"; label: str = "전체"; total: float = NAN; realized: float = NAN; unrealized: float = NAN; win: float = NAN
    holding: int = 0; pending: int = 0; bought: int = 0; sold: int = 0; series: list = field(default_factory=list)
def board_scope(key, label, q, frame, trends, market, strategy):
    sc = Scope(key=key, label=label, total=q.total, realized=q.realized, unrealized=q.unrealized, win=q.win)
    sc.holding = q.flow_holding if (q.flow_known or frame is not None) else len(q.positions); sc.pending = q.flow_pending if frame is not None else len(q.pending)
    sc.bought, sc.sold = q.flow_bought, q.flow_sold
    if frame is None: sc.holding = len(q.positions)
    ser = trends.get(trend_key(market, strategy, "all" if frame is None else frame))
    if ser: sc.series = list(ser.values)
    return sc
def build_scopes(market, strategy, selected, frames, trends, pause=None):
    scopes = [board_scope("all", "전체", selected, None, trends, market, strategy)]
    if show_frame_charts(strategy):
        for tf in frames_of(strategy):
            if strategy_stopped(market, strategy, tf, pause): continue          # a time frame stopped in 전략 운영 is hidden, shown again when it runs again
            scopes.append(board_scope(tf, tf_label(tf), frames[(market, strategy, tf)], tf, trends, market, strategy))
    return scopes
