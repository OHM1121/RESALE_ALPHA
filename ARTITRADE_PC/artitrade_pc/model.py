"""Display model: port of UnifiedVisualActivity.ledger()/calculateStats()/dashboardList()/swapVault() for the PC screens.
Input is the engine's hub_records_ui() tree (`local_records` on the phone). Missing / unreadable source stays NaN, never a fake 0 (same rule as the phone)."""
import math, re
from . import edition
from dataclasses import dataclass, field

NAN = float("nan")
def finite(v): return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)

def num(o, *keys):
    for k in keys:
        if isinstance(o, dict) and o.get(k) is not None:
            v = o[k]
            if isinstance(v, bool): continue
            if isinstance(v, (int, float)): return float(v)
            try: return float(str(v).replace(",", ""))
            except ValueError: pass
    return NAN

# strategyTable / dashboardList of the phone (discarded strategies and the coin shorts never appear)
STOCK_STRATEGIES = [("at", "기준봉"), ("ma", "MA"), ("close", "종가베팅"), ("gmo", "수급매매"), ("trend", "마켓트렌드")]
# 0.4.2 (owner 2027-01-01): 유니파이드 전략 took over the coin side; the three older ones only sell what they still hold (strategy_pause_v0730.WIND_DOWN)
WIND_DOWN = {("coin", "swap"), ("coin", "panic"), ("coin", "ma")}
def with_badge(m, s, title): return f"{title} · 청산 전용" if (m, s) in WIND_DOWN else title
COIN_STRATEGIES = [("unified", "유니파이드 전략"), ("swap", "스와핑"), ("panic", "마켓패닉"), ("general", "기준봉"), ("sref", "기준봉(S)"), ("ma", "MA"), ("sma", "MA(S)"), ("trend", "마켓트렌드")]
NEWS_STRATEGY = ("news", "뉴스매매")
def _discarded(m, s): return (m == "coin" and s in ("general", "trend")) or (m == "stock" and s == "at")
def _short(s): return s in ("sref", "sma")
def _gone(m, s): return edition.LIVE and (m, s) in WIND_DOWN      # 실전 never held them
def dashboard_list(m, rec=None):
    t = STOCK_STRATEGIES if m == "stock" else COIN_STRATEGIES
    out = [(s, with_badge(m, s, n)) for s, n in t if not _discarded(m, s) and not _short(s) and not _gone(m, s)]
    if m == "stock" and rec is not None:                              # 0.3.33: 뉴스매매 only once the engine delivered its ledger (the four screens pass rec)
        from . import news_view as NV
        if NV.news_present(rec): out.append(NEWS_STRATEGY)
    return out
def strategy_list(m):
    t = STOCK_STRATEGIES if m == "stock" else COIN_STRATEGIES
    return [d for d in t if not _discarded(m, d[0]) and not _short(d[0]) and not _gone(m, d[0])]

def ledger(rec, m, s):
    if m == "stock" and s == "news": return (((rec.get("stock") or {}).get("news") or {}).get("ledger")) or {}
    if s == "trend" or (m == "coin" and (_short(s) or s in ("swap", "panic", "unified"))):
        return (((rec.get(m) or {}).get(s) or {}).get("ledger")) or {}
    if m == "coin": return (((rec.get("coin") or {}).get("ma" if s == "ma" else "general") or {}).get("ledger")) or {}
    if s == "close": return (((rec.get("stock") or {}).get("cw") or {}).get("ledger")) or {}
    base = (((rec.get("stock") or {}).get("at") or {}).get("ledger")) or {}
    if s == "ma": return base.get("ma_subledger") or {}
    if s == "gmo": return base.get("gmo") or {}
    return base

def _source_ready(l):
    if not l: return False
    st = str((l.get("load_diagnostic") or {}).get("stage", "")).upper()
    if any(x in st for x in ("MISSING", "NOT_READY", "ERROR", "FAIL")): return False
    return any(k in l for k in ("positions", "holdings", "executions", "fills", "accounts", "performance_by_frame", "wallets", "realized_pnl", "unrealized_pnl", "cash", "total_pnl"))

def _first_list(l, *keys):
    for k in keys:
        if isinstance(l.get(k), list): return l[k]
    return []

def _sum(rows, sells_only):
    t, known = 0.0, False
    for r in rows:
        if not isinstance(r, dict): continue
        if sells_only:
            side = str(r.get("side", r.get("type", ""))).upper()
            if not ("SELL" in side or "매도" in side): continue
            v = num(r, "net_profit", "net_realized", "net_pnl", "pnl", "profit")
        else:
            v = pos_pnl(r) if is_stock_code(r) else num(r, "net_pnl", "unrealized_pnl", "pnl", "paper_pnl")
            if not finite(v): v = pos_pnl(r)
        if finite(v): t += v; known = True
    return t if known else NAN

def trade_key(r):
    """유니파이드 전략 keeps a part it sold as a row of its own (own position_id); the trade is the position it came from. "" for every other strategy."""
    uid = str(r.get("position_uid") or "")
    return uid if uid.startswith("UNIFIED:") else ""
def position_win_rate(executions):
    """Win rate per closed position (a SELL row is not a position); falls back to NaN when nothing is closed."""
    sells = [r for r in executions if isinstance(r, dict) and any(x in str(r.get("side", r.get("type", ""))).upper() for x in ("SELL", "매도"))]
    pos = {}
    for r in sells:
        key = trade_key(r) or r.get("position_id") or r.get("position_uid") or r.get("pid") or id(r)
        v = num(r, "net_profit", "net_realized", "net_pnl", "pnl", "profit")
        if finite(v): pos[key] = pos.get(key, 0.0) + v
    return (100.0 * sum(1 for v in pos.values() if v > 0) / len(pos)) if pos else NAN

@dataclass
class Stats:
    positions: list = field(default_factory=list); pending: list = field(default_factory=list); executions: list = field(default_factory=list)
    realized: float = NAN; unrealized: float = NAN; total: float = NAN; win: float = NAN
    bought: int = 0; closed: int = 0; held: int = 0; source_ready: bool = False; source_error: bool = False

def _overlay_stock_quotes_inline(snapshot, positions):
    if not isinstance(snapshot, dict) or not positions: return
    live = snapshot.get("stock_quote_live_v086") or (snapshot.get("strategy_runtime") or {}).get("stock_quote_live_v086") or {}
    quotes = live.get("quotes") if isinstance(live, dict) else None
    if not isinstance(quotes, dict) or not quotes: return
    for h in positions:
        if not isinstance(h, dict) or not is_stock_code(h): continue
        code = str(h.get("code") or h.get("symbol") or "").strip()
        if code.startswith("A") and len(code) == 7: code = code[1:]
        if code.endswith("_NX"): code = code[:-3]
        q = quotes.get(code)
        if not isinstance(q, dict): continue
        p = num(q, "price")
        if not finite(p) or p <= 0: continue
        h["stock_quote_checked_v066"] = True
        h["stock_quote_display_price"] = p
        if q.get("status"): h["stock_quote_status"] = str(q.get("status"))

_STATS_CACHE = {}
_STATS_CACHE_REC_ID = None

def _exec_pos_key(r, idx):
    uid = str(r.get("position_uid") or "").strip()
    if uid: return "u:" + uid
    pid = r.get("position_id") or r.get("source_position_id") or r.get("pid")
    code = str(r.get("code") or r.get("market") or r.get("symbol") or "").strip()
    tf = str(r.get("tf") or r.get("frame") or r.get("timeframe") or "").strip().lower()
    if pid not in (None, ""): return f"p:{tf}|{code}|{pid}"
    return f"r:{idx}"

def finished(executions, positions):
    """The fills of the trades that are over. One trade = one position id; a position sold in parts is over when nothing of it is left (owner 2027-01-02)."""
    held = {_exec_pos_key(p, -1 - i) for i, p in enumerate(positions or []) if isinstance(p, dict)}
    return [r for i, r in enumerate(executions or []) if isinstance(r, dict) and _exec_pos_key(r, i) not in held]

def calc_stats(rec, m, s, snapshot=None, price_rev="") -> Stats:
    global _STATS_CACHE_REC_ID
    rid = id(rec)
    live_rev = str(price_rev or "")
    if isinstance(snapshot, dict):
        lq = snapshot.get("stock_quote_live_v086") or (snapshot.get("strategy_runtime") or {}).get("stock_quote_live_v086")
        if isinstance(lq, dict) and lq.get("revision"): live_rev = f"{live_rev}|{lq.get('revision')}"
    if rid != _STATS_CACHE_REC_ID:
        _STATS_CACHE.clear(); _STATS_CACHE_REC_ID = rid
    l = ledger(rec, m, s)
    ck = (m, s, live_rev,
          len(_first_list(l, "positions", "holdings")),
          len(_first_list(l, "pending", "pending_orders", "orders", "candidates")),
          len(_first_list(l, "executions", "fills", "transactions", "trades")),
          l.get("realized_pnl"), l.get("unrealized_pnl"))
    cached = _STATS_CACHE.get(ck)
    if cached is not None: return cached
    st = Stats(); st.source_ready = _source_ready(l)
    st.source_error = bool(re.search(r"ERROR|CORRUPT|FAIL", str((l.get("load_diagnostic") or {}).get("stage", "")).upper()))
    st.positions = [p for p in _first_list(l, "positions", "holdings") if isinstance(p, dict)]
    if s == "trend": st.positions = [p for p in st.positions if p.get("status") == "TREND_OPEN" and (num(p, "qty") or 0) > 0]
    if m == "stock" and snapshot is not None: _overlay_stock_quotes_inline(snapshot, st.positions)
    st.pending = [c for c in _first_list(l, "pending", "pending_orders", "orders", "candidates") if isinstance(c, dict) and not c.get("ledger_is_virtual_only") and not c.get("virtual_entered")]
    st.executions = [r for r in _first_list(l, "executions", "fills", "transactions", "trades") if isinstance(r, dict)]
    st.realized = num(l, "realized_pnl", "realized_profit", "net_realized", "realized")
    st.unrealized = num(l, "unrealized_pnl", "unrealized_profit", "holding_pnl", "holding")
    if not finite(st.realized): st.realized = _sum(st.executions, True)
    pos_sum = _sum(st.positions, False) if st.positions else NAN
    if finite(pos_sum): st.unrealized = pos_sum
    elif not finite(st.unrealized): st.unrealized = _sum(st.positions, False)
    st.total = st.realized + st.unrealized if finite(st.realized) and finite(st.unrealized) else num(l, "total_pnl", "net_pnl", "profit", "total_profit")
    buy_pids, sell_pids, held = set(), set(), {_exec_pos_key(p, -1 - i) for i, p in enumerate(st.positions)}
    for idx, r in enumerate(st.executions):
        side = str(r.get("side", r.get("type", ""))).upper()
        pk = _exec_pos_key(r, idx)
        if "BUY" in side or "매수" in side: buy_pids.add(pk)
        if "SELL" in side or "매도" in side: sell_pids.add(pk)
    st.bought, st.closed, st.held = len(buy_pids), len(sell_pids - held), len(st.positions)
    w = position_win_rate(finished(st.executions, st.positions)); st.win = w if finite(w) else NAN
    rw = num(l, "win_rate", "win_rate_pct")
    if finite(rw): st.win = rw
    # a verified empty wallet has zero P&L (normalizeFreshZeroPnl); an unreadable source stays unknown
    if st.source_ready:
        if st.closed == 0 and not st.executions and not finite(st.realized): st.realized = 0.0
        if not st.positions and not finite(st.unrealized): st.unrealized = 0.0
        if finite(st.realized) and finite(st.unrealized): st.total = st.realized + st.unrealized
    if len(_STATS_CACHE) > 64: _STATS_CACHE.clear()
    _STATS_CACHE[ck] = st
    return st

def news_filtered(st, flt):
    """뉴스매매 rows of one tier (or all news rows) with the totals recomputed from the kept rows; the filter "all" returns the cached object untouched."""
    if flt in (None, "", "all"): return st
    import dataclasses
    from . import news_view as NV
    pos, pend, ex = NV.filter_rows(st.positions, flt), NV.filter_rows(st.pending, flt), NV.filter_rows(st.executions, flt)
    unreal = sum(v for v in (pos_pnl(p) for p in pos) if finite(v)) if pos else 0.0
    sells = [r for r in ex if trade_side(r) == "매도"]
    realized = sum(v for v in (exec_profit(r) for r in sells) if finite(v)) if sells else 0.0
    done = finished(ex, pos); closed = len({r.get("position_id") for r in done if trade_side(r) == "매도"})
    return dataclasses.replace(st, positions=pos, pending=pend, executions=ex, unrealized=unreal, realized=realized, total=realized + unreal, held=len(pos), closed=closed, win=position_win_rate(done))

def swap_vault(rec):
    sw = ledger(rec, "coin", "swap").get("swap") or {}
    v = sw.get("withdrawn")
    return float(v) if isinstance(v, (int, float)) and math.isfinite(v) else NAN

def unified_of(rec):
    """The account block of 유니파이드 전략 ({} before its first daily scan)."""
    u = ledger(rec, "coin", "unified").get("unified")
    return u if isinstance(u, dict) and u.get("ready") else {}

def vault_of(rec, m, s):
    """Savings of one strategy; NaN = it has none / not readable."""
    if (m, s) == ("coin", "swap"): return swap_vault(rec)
    if (m, s) == ("coin", "unified"): return num(unified_of(rec), "vault")
    return NAN

def vault_total(rec):
    v = [x for x in (vault_of(rec, "coin", "unified"), swap_vault(rec)) if finite(x)]
    return sum(v) if v else NAN

# ---- formatting (WonFormat / signed) ----
def won(v): return "—" if not finite(v) else f"{round(v):,}원"
def signed_won(v): return "—" if not finite(v) else (("+" if v > 0 else "") + f"{round(v):,}원")
def signed_n(v): return ("+" if round(v) > 0 else "") + f"{round(v):,}"
def price(v):
    if not finite(v): return "—"
    if 0 < v < 0.005: return "<0.01원"
    return (f"{v:,.0f}" if v == round(v) else f"{v:,.2f}") + "원"
def is_usdt_row(r):
    """A row priced on a USDT perpetual: the ledger says so (`currency`), else a virtual leg that is a short or has no Upbit code."""
    if r.get("currency"): return str(r["currency"]).upper() == "USDT"
    if not ("rule" in r and "leg_side" in r): return False
    return str(r.get("leg_side")).upper() == "SHORT" or not str(r.get("code") or r.get("market") or "").upper().startswith("KRW-")
def price_of(r, v):
    """Price text in the currency of the row."""
    if not (isinstance(r, dict) and is_usdt_row(r)): return price(v)
    if not finite(v): return "—"
    return (f"{v:,.2f}" if abs(v) >= 1000 else f"{v:,.4f}" if abs(v) >= 1 else f"{v:.6f}") + " USDT"
def signed_pct(v): return "—" if not finite(v) else f"{v:+.2f}%"

# ---- row helpers (nameOf / positionBuyPrice / positionMark / tradePnL / rowTimestamp / holdingFrameBadge) ----
import datetime as _dt, re as _re
KST = _dt.timezone(_dt.timedelta(hours=9))
COIN_NAMES = {"BTC": "비트코인", "ETH": "이더리움", "XRP": "리플", "SOL": "솔라나", "DOGE": "도지코인", "ADA": "에이다"}
def is_stock_code(r): return bool(_re.fullmatch(r"A?[0-9]{6}", str(r.get("code", r.get("symbol", ""))).strip()))
def name_of(r, market="coin"):
    for k in ("name", "korean_name", "symbol", "ticker", "code", "market"):
        x = str(r.get(k) or "").strip()
        if x: break
    else: return "종목 미기록"
    if market == "coin" and not _re.search(r"[가-힣]", x):
        s = x.replace("KRW-", "").replace("BTC-", "").replace("USDT-", "").upper(); return COIN_NAMES.get(s, s)
    return x
def pos_entry(r): return num(r, "entry_price", "entry", "avg_buy_price", "buy_price")
def pos_mark(r):
    if is_stock_code(r):
        if r.get("stock_quote_checked_v066"):
            v = num(r, "stock_quote_display_price")
            if finite(v) and v > 0: return v
        return num(r, "last_price", "mark", "current_price", "market_price")
    return num(r, "last_price", "mark", "current_price", "market_price")
def pos_qty(r): return num(r, "qty", "quantity", "holding_qty")
# ---- trading costs of an OPEN position (owner 12-21): every holding result on screen is what selling it now would leave ----
STOCK_FEE_RATE = 0.00015      # = market_trend_wallet_v043.STOCK_FEE (a test keeps them equal)
STOCK_SELL_TAX_RATE = 0.002   # = market_trend_wallet_v043.STOCK_SELL_TAX
COIN_FEE_RATE = 0.0005        # = d_upbit.FEE_RATE

def buy_fee(r, entry, qty):
    """Buy fee belonging to the open quantity: the ledger's own entry_fee (pro-rated after partial sales), else the model rate."""
    paid, q0 = num(r, "entry_fee"), num(r, "qty0")
    if finite(paid) and paid >= 0: return paid * (qty / q0) if finite(q0) and q0 > 0 and qty < q0 else paid
    return entry * qty * (STOCK_FEE_RATE if is_stock_code(r) else COIN_FEE_RATE)

def pos_cost(r):
    """Money really paid for the open quantity (buy fee included)."""
    for k in ("gmo_cost_basis", "buy_amount", "size"):
        v = num(r, k)
        if finite(v) and v > 0: return v
    e, q = pos_entry(r), pos_qty(r)
    return e * q + buy_fee(r, e, q) if finite(e) and e > 0 and finite(q) and q > 0 else NAN

def stock_net_pnl(r, mark):
    """Stock holding at `mark` after the sell fee, the sell tax and the buy fee already paid; NaN when a number is missing."""
    entry, qty = pos_entry(r), pos_qty(r)
    if not (finite(mark) and mark > 0 and finite(qty) and qty > 0): return NAN
    proceeds = mark * qty * (1 - STOCK_FEE_RATE - STOCK_SELL_TAX_RATE)
    if r.get("gmo") or str(r.get("strategy") or "").lower() == "gmo":
        acq, fee, tax = num(r, "gmo_cost_basis"), num(r, "gmo_sell_fee_rate"), num(r, "gmo_sell_tax_rate")
        if finite(acq) and acq > 0 and finite(fee) and finite(tax) and fee >= 0 and tax >= 0 and fee + tax < 1: return mark * qty * (1 - fee - tax) - acq
    if not (finite(entry) and entry > 0): return NAN
    return proceeds - (entry * qty + buy_fee(r, entry, qty))

def coin_net_pnl(r, mark):
    """Fallback for a coin holding the engine sent without its own net result."""
    qty = pos_qty(r); cost = pos_cost(r)
    return mark * qty * (1 - COIN_FEE_RATE) - cost if finite(mark) and mark > 0 and finite(qty) and qty > 0 and finite(cost) else NAN

def pos_pnl(r):
    if str(r.get("strategy") or "").lower() == "news":                # 뉴스매매: the engine already netted fees and tax
        v = num(r, "unrealized_pnl")
        if finite(v): return v
    if is_stock_code(r):
        net = stock_net_pnl(r, pos_mark(r))
        if finite(net): return net
        return num(r, "net_pnl", "unrealized_pnl", "paper_pnl", "pnl")
    v = num(r, "net_pnl", "unrealized_pnl", "paper_pnl", "pnl")
    if finite(v): return v
    return coin_net_pnl(r, pos_mark(r))
def pos_rate(r):
    # a stock's stored unrealized_pct is a price change at an older mark without costs (마켓트렌드 showed +1,600원 next to -1.36%): derive it from the shown amount
    stored_first = not is_stock_code(r) or str(r.get("strategy") or "").lower() == "news"
    up = num(r, "unrealized_pct")
    if stored_first and finite(up): return up
    pnl, bought = pos_pnl(r), pos_cost(r)
    if finite(pnl) and finite(bought) and bought > 0: return pnl / bought * 100
    if finite(up): return up
    e, m = pos_entry(r), pos_mark(r)
    return (m / e - 1) * 100 if finite(e) and e > 0 and finite(m) and m > 0 else NAN
def to_ms(raw):
    if raw is None: return 0
    s = str(raw).strip()
    if not s or s.lower() == "null": return 0
    try:
        if _re.fullmatch(r"\d{13}", s): return int(s)
        if _re.fullmatch(r"\d{10}", s): return int(s) * 1000
        if _re.fullmatch(r"\d{8}", s): return int(_dt.datetime.strptime(s, "%Y%m%d").replace(tzinfo=KST).timestamp() * 1000)
        d = _dt.datetime.fromisoformat(s.replace("Z", "+00:00").replace("/", "-"))
        if d.tzinfo is None: d = d.replace(tzinfo=KST)
        return int(d.timestamp() * 1000)
    except Exception: return 0
_TS_KEYS = ("filled_at", "executed_at", "fill_time", "trade_time", "exit_at", "sold_at", "closed_at", "ts", "time", "at", "timestamp", "created_at", "buy_at", "entry_at", "entry_ts")
def row_ts(r):
    for k in _TS_KEYS:
        if r.get(k) not in (None, ""):
            t = to_ms(r[k])
            if t: return t
    return 0
def kst_text(ms): return "미기록" if not ms else _dt.datetime.fromtimestamp(ms / 1000, KST).strftime("%m-%d %H:%M")
# 유니파이드 전략: what it bought with, short enough to stand beside a name (the long titles are RULES of unified_hub_v042)
UNIF_RULES = {"BULL": "주도주", "LONG": "눌림목", "FLUSH": "급락반등", "REL": "저평가", "FILL": "1시간급락", "VALUE_DCA": "적립", "LOW20": "신저가", "BLEED": "추세이탈", "REJ": "반등실패", "PERP_FLUSH": "선물급락반등", "BEAR_CORE_TOP4": "대형코인"}
UNIF_SHORTS = ("LOW20", "BLEED", "REJ", "BEAR_CORE_TOP4")
def unif_tag(r):
    """UNIF(반등실패,숏)"""
    rule = str(r.get("rule") or "")
    if not rule: return "UNIF"
    return f"UNIF({UNIF_RULES.get(rule, rule)},{'숏' if rule in UNIF_SHORTS or str(r.get('leg_side') or '').upper() == 'SHORT' else '롱'})"
def frame_badge(r, strategy):
    if strategy == "unified": return unif_tag(r)
    if r.get("rule_title"): return str(r["rule_title"])            # the rule that bought it says more than "일봉"
    if edition.LIVE: return {"ma": "MA", "trend": "트렌드", "gmo": "수급", "close": "종가"}.get(strategy, "—")      # 실전 knows strategies, no time frames (owner 2027-01-02)
    f = str(next((r[k] for k in ("tf", "timeframe", "frame", "account_frame", "strategy_tf") if r.get(k)), "")).lower()
    return {"5m": "5분", "30m": "30분", "60m": "60분", "day": "일봉", "1d": "일봉"}.get(f) or {"gmo": "수급", "close": "종가"}.get(strategy, "—")
def trade_side(r):
    s = str(r.get("side", r.get("type", ""))).upper()
    return "매수" if ("BUY" in s or "매수" in s) else "매도" if ("SELL" in s or "매도" in s) else (s or "—")
def exec_profit(r): return num(r, "net_profit", "net_realized", "net_pnl", "profit") if trade_side(r) == "매도" else NAN

def cumulative_realized_dated(rows):
    """Cumulative realized result over time with timestamps: returns (timestamps_ms, cumulative_values)."""
    pts = sorted(((row_ts(r), exec_profit(r)) for r in rows if trade_side(r) == "매도" and finite(exec_profit(r))), key=lambda x: x[0])
    tss, vals, acc = [], [], 0.0
    for ts, v in pts:
        acc += v; tss.append(ts); vals.append(acc)
    return tss, vals

def cumulative_realized(rows):
    """Cumulative realized result over time (sell rows with a known profit), for the trend line."""
    return cumulative_realized_dated(rows)[1]

def is_short(s): return s in ("sref", "sma")
def wait_reason(c):
    """R30: a waiting row always carries WHY it waits."""
    if str(c.get("strategy") or "").lower() == "news":
        from . import news_view as NV
        t = NV.explain_reason(c.get("wait_reason"))
        return t or "진입 조건 대기"
    for k in ("wait_reason", "reason", "status", "state", "block_reason", "gate_reason"):
        v = str(c.get(k) or "").strip()
        if v and v.lower() != "null": return v
    return "사유 미기록 (조건 대기)"

from .reasons import short_reason
_SELL_KEYS = ("sell_reason", "exit_reason", "sell_cause", "exit_cause", "fill_reason", "execution_reason", "order_reason", "reason", "purpose", "exit_signal", "decision", "cause")
_BUY_KEYS = ("buy_reason", "entry_reason", "buy_cause", "entry_cause", "fill_reason", "execution_reason", "order_reason", "reason", "purpose", "signal_reason", "decision", "cause")
_ANY_KEYS = ("reason", "decision", "cause", "signal_reason", "purpose")
def trade_reason(row, action):
    """tradeReasonOf: first non-empty reason field, explained in Korean; a bare BUY signal never explains a SELL."""
    if str(row.get("strategy") or "").lower() == "news" and str(row.get("basis") or "").strip():
        return str(row.get("basis"))                                  # the recorded buy / sell basis of the directive
    if str(row.get("strategy") or "").lower() == "news" and str(row.get("reason") or "").strip():
        from . import news_view as NV
        return NV.explain_reason(row.get("reason"))
    for k in (_SELL_KEYS if action == "매도" else _BUY_KEYS if action == "매수" else _ANY_KEYS):
        v = row.get(k)
        if v is None: continue
        raw = str(v).strip()
        if not raw or raw.lower() == "null": continue
        n = short_reason(raw, action)
        if action == "매도" and "매수 기준 충족" in n: continue
        return n
    return short_reason("", action)
def raw_reason(row, action):
    for k in (_SELL_KEYS if action == "매도" else _BUY_KEYS if action == "매수" else _ANY_KEYS):
        v = str(row.get(k) or "").strip()
        if v and v.lower() != "null": return f"{k} = {v}"
    return ""
def kst_full(raw):
    ms = to_ms(raw)
    return "체결시각 미기록" if not ms else _dt.datetime.fromtimestamp(ms / 1000, KST).strftime("%Y-%m-%d %H:%M:%S") + " KST"

# ---- DailyProfitV0990 / WeekdayProfitV1590 ----
_D_TS = ("filled_at", "executed_at", "fill_time", "trade_time", "exit_at", "sold_at", "closed_at", "ts", "time", "at", "timestamp", "created_at")
_D_PNL = ("net_profit", "net_realized", "net_pnl", "pnl", "profit")
def _first_num(r, keys):
    for k in keys:
        v = r.get(k)
        if v is None or isinstance(v, bool): continue
        try:
            f = float(str(v).replace(",", "")) if not isinstance(v, (int, float)) else float(v)
            if math.isfinite(f): return f
        except ValueError: pass
    return NAN
def _first_ts(r, keys):
    for k in keys:
        if r.get(k) not in (None, ""):
            t = to_ms(r[k])
            if t: return t
    return 0
def _is_sell(r): s = str(r.get("side", r.get("type", ""))).upper(); return "SELL" in s or "매도" in s
def kst_day(ms): return _dt.datetime.fromtimestamp(ms / 1000, KST).date()
def daily_add(days, executions):
    """days: {date: [sum, sells, wins, losses]}; a SELL counts on its fill day with the row's own net result (never recomputed)."""
    n = 0
    for r in executions:
        if not isinstance(r, dict) or not _is_sell(r): continue
        v, at = _first_num(r, _D_PNL), _first_ts(r, _D_TS)
        if not finite(v) or at <= 0: continue
        d = days.setdefault(kst_day(at), [0, 0, 0, 0]); d[0] += round(v); d[1] += 1; d[2] += v > 0; d[3] += v < 0; n += 1
    return n
def monthly(days):
    out = {}
    for d, (s, n, w, l) in days.items():
        m = out.setdefault((d.year, d.month), [0, 0, 0, 0]); m[0] += s; m[1] += n; m[2] += w; m[3] += l
    return dict(sorted(out.items()))
def compact_won(won):
    if won == 0: return "0"
    a = abs(won); sign = "+" if won > 0 else "-"
    def trim(v): t = f"{v:.0f}" if v >= 100 else f"{v:.1f}"; return t[:-2] if t.endswith(".0") else t
    if a >= 100_000_000: return sign + trim(a / 1e8) + "억"
    if a >= 10_000: return sign + trim(a / 1e4) + "만"
    return sign + str(a)
WEEKDAYS = ["월", "화", "수", "목", "금", "토", "일"]
def weekday_add(buckets, rows):
    """buckets: 7 x [trades, profit, cost]. A trade counts on the weekday (KST) of its FIRST BUY; positions without loaded BUY rows are skipped, not guessed."""
    pos = {}
    for r in rows:
        if not isinstance(r, dict): continue
        pid = next((str(r[k]) for k in ("position_uid", "position_id", "source_position_id", "pos_id") if r.get(k) not in (None, "", "null")), None)
        if pid is None: continue
        key = str(r.get("tf") or r.get("frame") or "") + "|" + pid; side = str(r.get("side", r.get("type", ""))).upper()
        sell = "SELL" in side or "매도" in side; buy = not sell and ("BUY" in side or "매수" in side)
        if not sell and not buy: continue
        p = pos.setdefault(key, {"first": None, "bq": 0.0, "bc": 0.0, "sq": 0.0, "profit": 0.0, "sold": False})
        if buy:
            at = _first_ts(r, ("filled_at", "executed_at", "fill_time", "trade_time", "ts", "time", "at", "timestamp", "created_at"))
            q, pr, am = _first_num(r, ("qty", "filled_qty", "quantity")), _first_num(r, ("price", "fill_price", "avg_price")), _first_num(r, ("buy_amount", "gross", "amount"))
            cost = am if finite(am) and str(r.get("currency") or "").upper() == "USDT" else q * pr if finite(q) and finite(pr) else am      # a perpetual is priced in USDT, its cost is in won
            if at > 0 and (p["first"] is None or at < p["first"]): p["first"] = at
            if finite(cost) and cost > 0:
                p["bc"] += cost
                if finite(q) and q > 0: p["bq"] += q
        else:
            v = _first_num(r, _D_PNL)
            if not finite(v): continue
            p["profit"] += v; p["sold"] = True; q = _first_num(r, ("qty", "filled_qty", "quantity"))
            if finite(q) and q > 0: p["sq"] += q
    n = 0
    for p in pos.values():
        if not p["sold"] or p["first"] is None or p["bc"] <= 0: continue
        basis = min(p["bc"], p["bc"] / p["bq"] * p["sq"]) if p["sq"] > 0 and p["bq"] > 0 else p["bc"]
        b = buckets[kst_day(p["first"]).weekday()]; b[0] += 1; b[1] += round(p["profit"]); b[2] += basis; n += 1
    return n

COMPOUND_STRATEGIES = {("stock", "gmo"), ("stock", "close"), ("coin", "swap"), ("coin", "ma"), ("coin", "unified")}

def _pause_state_safe():
    try:
        from . import strategy_board_model as B
        return B.pause_state()
    except Exception:
        return {}

def _is_paused_frame(ps, m, s, tf=""):
    if not isinstance(ps, dict): return False
    if isinstance(ps.get("markets"), dict):
        # 0.3.34: the format the engine writes (STRATEGY_PAUSE_V0730: markets -> [{id, paused, frames, paused_frames}]),
        # read the same way as the dashboard (strategy_board_model.strategy_stopped). The wallet read only an older
        # shape, so stopped time frames were never seen: coin MA showed 7,000,000 seed instead of 4,000,000 (30m + day).
        sid = "reference" if s == "general" else s
        for row in ps["markets"].get(m) or []:
            if not isinstance(row, dict) or row.get("id") != sid: continue
            if row.get("paused"): return True
            pf = {str(x) for x in (row.get("paused_frames") or [])}
            if tf: return str(tf) in pf
            fr = [str(x) for x in (row.get("frames") or [])]
            return bool(fr) and all(f in pf for f in fr)
        return False
    st = ps.get("state") if isinstance(ps.get("state"), dict) else ps
    mm = st.get(m) if isinstance(st.get(m), dict) else {}
    node = mm.get(s)
    if isinstance(node, bool): return node
    if isinstance(node, dict):
        if node.get("paused") is True: return True
        fr = node.get("frames") if isinstance(node.get("frames"), dict) else node
        if tf and isinstance(fr, dict) and fr.get(tf) is True: return True
        if not tf and isinstance(fr, dict) and fr:
            vals = [v for k, v in fr.items() if k in ("5m", "30m", "60m", "day") and isinstance(v, bool)]
            if vals and all(vals): return True
    return False

def wallet_summary(rec, m, s, st=None):
    """Per-strategy wallet snapshot (seed, cash, invested, equity, vault, compound, paused) excluding paused strategies/timeframes."""
    led = ledger(rec, m, s)
    if st is None: st = calc_stats(rec, m, s)
    ps = _pause_state_safe()
    strat_paused = _is_paused_frame(ps, m, s, "")
    seed = cash = invested = vault = 0.0; seed_known = cash_known = False; frame_unreal = 0.0; frame_cut = False
    sw = led.get("swap") if isinstance(led.get("swap"), dict) else None
    if (m, s) == ("coin", "unified"):
        u = unified_of(rec); seed, equity = num(u, "seed"), num(u, "active") + num(u, "in_transit"); vault = num(u, "vault"); acc = [a for a in u.get("accounts") or [] if isinstance(a, dict)]
        cash = sum(num(a, "cash") for a in acc) + num(u, "in_transit") if acc else NAN
        return {"seed": seed, "cash": cash, "invested": sum(num(a, "invested") for a in acc) if acc else 0.0, "equity": equity, "vault": vault if finite(vault) and vault > 0 else NAN,
                "roi": (equity + vault - seed) / seed * 100.0 if finite(equity) and finite(vault) and finite(seed) and seed > 0 else NAN, "compound": True, "paused": strat_paused, "wind_down": False, "held": len(st.positions)}
    if sw and (m, s) == ("coin", "swap"):
        if not strat_paused:
            sv = num(sw, "seed"); cv = num(sw, "cash"); iv = num(sw, "invested"); pv = num(sw, "pool", "withdrawn")
            if finite(sv): seed = sv; seed_known = True
            if finite(cv): cash = cv; cash_known = True
            if finite(iv): invested = iv
            if finite(pv): vault = pv
    else:
        accts = led.get("accounts") if isinstance(led.get("accounts"), list) else []
        active_accts = 0
        for a in accts:
            if not isinstance(a, dict): continue
            tf = str(a.get("tf") or "").lower()
            if s == "trend" and tf == "5m": continue
            if strat_paused or _is_paused_frame(ps, m, s, tf): continue
            active_accts += 1
            sv = num(a, "seed"); cv = num(a, "cash")
            if finite(sv) and sv > 0: seed += sv; seed_known = True
            if finite(cv): cash += cv; cash_known = True
        if accts and active_accts == 0:
            strat_paused = True
        frame_unreal = 0.0; frame_cut = False
        for p in st.positions:
            ptf = str(p.get("tf") or p.get("timeframe") or p.get("frame") or "").lower() if isinstance(p, dict) else ""
            if ptf and _is_paused_frame(ps, m, s, ptf):     # 0.3.34: a stopped frame's seed is left out, so its held position is left out too
                frame_cut = True; continue
            pu = _sum([p], False)
            if finite(pu): frame_unreal += pu
            paid = pos_cost(p)
            if finite(paid) and paid > 0: invested += paid
    if strat_paused:
        seed = 0.0; cash = 0.0; seed_known = True; cash_known = True
    unreal = frame_unreal if frame_cut else (st.unrealized if finite(st.unrealized) else 0.0)
    equity = (cash + invested + unreal) if cash_known else (seed + (st.total if finite(st.total) else 0.0) if seed_known else float("nan"))
    roi = ((equity + vault - seed) / seed * 100.0) if (not strat_paused and seed_known and seed > 0 and finite(equity)) else float("nan")
    return {
        "seed": seed if seed_known else float("nan"),
        "cash": cash if cash_known else float("nan"),
        "invested": invested,
        "equity": equity,
        "vault": vault if vault > 0 else float("nan"),
        "roi": roi,
        "compound": (m, s) in COMPOUND_STRATEGIES,
        "paused": strat_paused,
        "wind_down": (m, s) in WIND_DOWN,
        "held": len(st.positions),
    }

