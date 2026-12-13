"""Display model: port of UnifiedVisualActivity.ledger()/calculateStats()/dashboardList()/swapVault() for the PC screens.
Input is the engine's hub_records_ui() tree (`local_records` on the phone). Missing / unreadable source stays NaN, never a fake 0 (same rule as the phone)."""
import math, re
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
COIN_STRATEGIES = [("swap", "스와핑"), ("panic", "마켓패닉"), ("general", "기준봉"), ("sref", "기준봉(S)"), ("ma", "MA"), ("sma", "MA(S)"), ("trend", "마켓트렌드")]
def _discarded(m, s): return (m == "coin" and s in ("general", "trend")) or (m == "stock" and s == "at")
def _short(s): return s in ("sref", "sma")
def dashboard_list(m):
    t = STOCK_STRATEGIES if m == "stock" else COIN_STRATEGIES
    return [d for d in t if not _discarded(m, d[0]) and not _short(d[0])]
def strategy_list(m):
    t = STOCK_STRATEGIES if m == "stock" else COIN_STRATEGIES
    return [d for d in t if not _discarded(m, d[0])]

def ledger(rec, m, s):
    if s == "trend" or (m == "coin" and (_short(s) or s in ("swap", "panic"))):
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
        else: v = num(r, "net_pnl", "unrealized_pnl", "pnl", "paper_pnl")
        if finite(v): t += v; known = True
    return t if known else NAN

def position_win_rate(executions):
    """Win rate per closed position (a SELL row is not a position); falls back to NaN when nothing is closed."""
    sells = [r for r in executions if isinstance(r, dict) and any(x in str(r.get("side", r.get("type", ""))).upper() for x in ("SELL", "매도"))]
    pos = {}
    for r in sells:
        key = r.get("position_id") or r.get("position_uid") or r.get("pid") or id(r)
        v = num(r, "net_profit", "net_realized", "net_pnl", "pnl", "profit")
        if finite(v): pos[key] = pos.get(key, 0.0) + v
    return (100.0 * sum(1 for v in pos.values() if v > 0) / len(pos)) if pos else NAN

@dataclass
class Stats:
    positions: list = field(default_factory=list); pending: list = field(default_factory=list); executions: list = field(default_factory=list)
    realized: float = NAN; unrealized: float = NAN; total: float = NAN; win: float = NAN
    bought: int = 0; closed: int = 0; held: int = 0; source_ready: bool = False; source_error: bool = False

def calc_stats(rec, m, s) -> Stats:
    l = ledger(rec, m, s); st = Stats(); st.source_ready = _source_ready(l)
    st.source_error = bool(re.search(r"ERROR|CORRUPT|FAIL", str((l.get("load_diagnostic") or {}).get("stage", "")).upper()))
    st.positions = [p for p in _first_list(l, "positions", "holdings") if isinstance(p, dict)]
    if s == "trend": st.positions = [p for p in st.positions if p.get("status") == "TREND_OPEN" and (num(p, "qty") or 0) > 0]
    st.pending = [c for c in _first_list(l, "pending", "pending_orders", "orders", "candidates") if isinstance(c, dict) and not c.get("ledger_is_virtual_only") and not c.get("virtual_entered")]
    st.executions = [r for r in _first_list(l, "executions", "fills", "transactions", "trades") if isinstance(r, dict)]
    st.realized = num(l, "realized_pnl", "realized_profit", "net_realized", "realized")
    st.unrealized = num(l, "unrealized_pnl", "unrealized_profit", "holding_pnl", "holding")
    if not finite(st.realized): st.realized = _sum(st.executions, True)
    if not finite(st.unrealized): st.unrealized = _sum(st.positions, False)
    st.total = st.realized + st.unrealized if finite(st.realized) and finite(st.unrealized) else num(l, "total_pnl", "net_pnl", "profit", "total_profit")
    buys = sells = 0
    for r in st.executions:
        side = str(r.get("side", r.get("type", ""))).upper()
        if "BUY" in side or "매수" in side: buys += 1
        if "SELL" in side or "매도" in side: sells += 1
    st.bought, st.closed, st.held = buys, sells, len(st.positions)
    w = position_win_rate(st.executions); st.win = w if finite(w) else NAN
    rw = num(l, "win_rate", "win_rate_pct")
    if finite(rw): st.win = rw
    # a verified empty wallet has zero P&L (normalizeFreshZeroPnl); an unreadable source stays unknown
    if st.source_ready:
        if st.closed == 0 and not st.executions and not finite(st.realized): st.realized = 0.0
        if not st.positions and not finite(st.unrealized): st.unrealized = 0.0
        if finite(st.realized) and finite(st.unrealized): st.total = st.realized + st.unrealized
    return st

def swap_vault(rec):
    sw = ledger(rec, "coin", "swap").get("swap") or {}
    v = sw.get("withdrawn")
    return float(v) if isinstance(v, (int, float)) and math.isfinite(v) else NAN

# ---- formatting (WonFormat / signed) ----
def won(v): return "—" if not finite(v) else f"{round(v):,}원"
def signed_won(v): return "—" if not finite(v) else (("+" if v > 0 else "") + f"{round(v):,}원")
def signed_n(v): return ("+" if round(v) > 0 else "") + f"{round(v):,}"
def price(v):
    if not finite(v): return "—"
    if 0 < v < 0.005: return "<0.01원"
    return (f"{v:,.0f}" if v == round(v) else f"{v:,.2f}") + "원"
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
    if is_stock_code(r): return num(r, "stock_quote_display_price") if r.get("stock_quote_checked_v066") else NAN
    return num(r, "last_price", "mark", "current_price", "market_price")
def pos_qty(r): return num(r, "qty", "quantity", "holding_qty")
def pos_pnl(r):
    if is_stock_code(r):
        mark, entry, q = pos_mark(r), pos_entry(r), pos_qty(r)
        return (mark - entry) * q if finite(mark) and mark > 0 and finite(entry) and entry > 0 and finite(q) and q > 0 else NAN
    v = num(r, "net_pnl", "unrealized_pnl", "paper_pnl", "pnl")
    if finite(v): return v
    e, m, q = pos_entry(r), pos_mark(r), pos_qty(r)
    return (m - e) * q if finite(e) and e > 0 and finite(m) and m > 0 and finite(q) and q > 0 else NAN
def pos_rate(r):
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
def frame_badge(r, strategy):
    f = str(next((r[k] for k in ("tf", "timeframe", "frame", "account_frame", "strategy_tf") if r.get(k)), "")).lower()
    return {"5m": "5분", "30m": "30분", "60m": "60분", "day": "일봉", "1d": "일봉"}.get(f) or {"gmo": "수급", "close": "종가"}.get(strategy, "—")
def trade_side(r):
    s = str(r.get("side", r.get("type", ""))).upper()
    return "매수" if ("BUY" in s or "매수" in s) else "매도" if ("SELL" in s or "매도" in s) else (s or "—")
def exec_profit(r): return num(r, "net_profit", "net_realized", "net_pnl", "profit") if trade_side(r) == "매도" else NAN

def cumulative_realized(rows):
    """Cumulative realized result over time (sell rows with a known profit), for the trend line."""
    pts = sorted(((row_ts(r), exec_profit(r)) for r in rows if trade_side(r) == "매도" and finite(exec_profit(r))), key=lambda x: x[0])
    out, acc = [], 0.0
    for _, v in pts: acc += v; out.append(acc)
    return out

def is_short(s): return s in ("sref", "sma")
def wait_reason(c):
    """R30: a waiting row always carries WHY it waits."""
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
