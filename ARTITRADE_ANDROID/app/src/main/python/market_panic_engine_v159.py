"""1.5.9 (owner 2026-12-12): the engine of 마켓패닉 (coin, PAPER) - the pure rules, no network, no file. It replaces the coin MarketTrend entries; research: docs/artitrade/research/CHEAP_STUDY_20261211.md (sections 9-17), COIN_MT_EXIT_20261212.md.

마켓패닉 = two sleeves of ONE account (daily candles of Upbit KRW markets, a day = 09:00 KST .. 09:00 KST):
* 패닉 (PANIC): at a daily close, a coin that is "extremely cheap" in at least K=3 of 5 ways (>= 98 % of the last 90 days' volume traded above the close; close <= 0.65 x the 365-day volume-weighted price;
  close <= 0.70 x the 200-day mean; its price zone is in the top 10 % of the 750-day volume profile; volume >= 4 x the 20-day mean AND RSI14 <= 30), whose 5-day return is <= -20 %, with a day value >= 1,000,000,000 won,
  gets a resting BUY limit 5 % under the NEXT day's open. Filled only when that day's low trades 0.4 % through the limit (fill = the limit price itself: a resting limit order has no slippage, R35 / 1.6.6; the exits keep 0.5 % slippage). The 10 deepest 5-day falls of a day get an order.
  Exit (checked on the daily bars AFTER the entry day): +20 % touch -> trail 2 % from the peak (no check on the touch day itself); 14 days without a touch -> the close.  No fixed stop.
* 상대 저평가 (REL): the coin/BTC close ratio's 60-day z-score <= -2, a green day (close > open), close > its 50-day mean, day value >= 1,000,000,000 won -> MARKET buy at the next day's open (+0.3 % slippage); the 5 lowest z per day;
  exit: the close 30 days later (-0.3 % slippage). No stop.
Account: seed 2,000,000 won, every trade = 10 % (PANIC) / 15 % (REL) of the equity (seed + realized profit = compounding on realized profit), at most 12 open, one position per coin, no leverage (open cost <= equity).
Costs: Upbit fee 0.05 % per side. Nothing here opens a real order (PAPER). A fill is the research rule on the finished daily candle.
Events (shape of the swap ledger): ORDER / EXPIRED / ENTRY / EXIT.
"""
from __future__ import annotations

import math

VERSION = "MARKET_PANIC_V159"
SEED = 2_000_000
SIZE = {"PANIC": 0.10, "REL": 0.15, "TREND": 0.10, "FILL": 0.10}      # TREND = sleeve 3 (the gated coin MarketTrend, panic_account_v164): its positions live in the MarketTrend wallet but count in THIS account
CAP = 12
FEE = 0.0005
LIQ = 1_000_000_000.0
# PANIC
K_NEED = 3
D5_MAX = -0.20
D5_MIN = -0.30                    # 0.3.46 (4y net-of-cost backtest 2023-2026): skip vertical freefall (5-day return < -30 %)
T3 = 0.70
F1_MIN, F2_MAX, F4_MAX, F5V_MIN, F5R_MAX = 0.98, 0.65, 0.10, 4.0, 30.0
LIMIT_BELOW = 0.05
THRU = 0.004
PANIC_SLIP = 0.005
T1 = 0.20
TRAIL = 0.02
PANIC_STOP = 0.20                 # 0.3.46: -20 % hard stop on PANIC sleeve to cap 14-day tail risk
PANIC_DAYS = 14
PANIC_NEWD = 10
MIN_ROWS_PANIC = 400
PROFILE_DAYS = 750
# REL
Z_MAX = -2.0
REL_SLIP = 0.003
REL_DAYS = 30
REL_NEWD = 5
MIN_ROWS_REL = 70
# FILL (채움, 1.6.7): the idle-seed filler. BTC 1 h return <= FILL_BTC and the coins that fell at least as much as BTC (3 deepest) are bought at the market (+FILL_SLIP) at the close of a 5-minute bar; the
# +FILL_TARGET sale is a resting LIMIT order (no slippage, R35); no stop; FILL_HOURS later the position is sold at the market (-FILL_SLIP). A FILL position yields its room to a 패닉 / 상대 저평가 /
# trend entry that finds no room (cap, cash or the same coin): it is sold at the market mark (-FILL_SLIP), the worst-marked one first.
FILL_BTC = -0.02
FILL_BARS = 12
FILL_N = 3
FILL_TARGET = 0.03
FILL_HOURS = 24
FILL_SLIP = 0.001
FILL_BTC_RSI_PERIOD = 14
FILL_BTC_RSI_MAX = 65.0           # 0.3.46 (4y net-of-cost backtest 2023-2026): skip FILL when pre-crash completed BTC 60m Wilder RSI(14) > 65
HISTORY_DAYS = 800                        # the daily candles the program keeps per coin (>= 750 for the volume profile)


def new_state():
    return {"v": 1, "last_day": None, "seed": SEED, "realized": 0, "next_id": 1, "pending": [], "open": []}


def equity(state):
    """seed + realized profit of the account: the 패닉 / 상대 저평가 trades and (1.6.5) the trend sleeve's closed trades (state['trend'] = {'open': [{'market','cost'}], 'realized': won}, put in by panic_account_v164)."""
    return state["seed"] + state["realized"] + int((state.get("trend") or {}).get("realized", 0))


def _trend_open(state):
    return list((state.get("trend") or {}).get("open") or [])


def _bar(rows, day):
    for r in reversed(rows):
        if r[0] == day:
            return r
        if r[0] < day:
            break
    return None


# ------------------------------------------------------------------ signals (pure)
def panic_features(rows):
    """The five measures of the LAST row of `rows` (ascending [(day,o,h,l,c,vol,value)]); None when there are fewer than MIN_ROWS_PANIC rows or the volume is empty."""
    n = len(rows)
    if n < MIN_ROWS_PANIC:
        return None
    i = n - 1
    c = rows[i][4]
    if c <= 0:
        return None
    vol = [r[5] for r in rows]
    val = [r[6] for r in rows]
    close = [r[4] for r in rows]
    vw = [(val[k] / vol[k]) if vol[k] > 0 else close[k] for k in range(n)]
    v90 = sum(vol[i - 89:i + 1])
    f1 = sum(vol[k] for k in range(i - 89, i + 1) if vw[k] > c) / v90 if v90 > 0 else 0.0
    v365 = sum(vol[i - 364:i + 1])
    f2 = c / (sum(val[i - 364:i + 1]) / v365) if v365 > 0 else 1.0
    f3 = c / (sum(close[i - 199:i + 1]) / 200.0)
    step = math.log(1.02)
    lb = [int(math.floor(math.log(max(x, 1e-12)) / step)) for x in vw[max(0, i - PROFILE_DAYS + 1):]]
    prof = {}
    base = max(0, i - PROFILE_DAYS + 1)
    for k, b in enumerate(lb):
        prof[b] = prof.get(b, 0.0) + val[base + k]
    mine = lb[-1]
    f4 = (sorted(prof.values(), reverse=True).index(prof[mine]) + 1) / len(prof)
    pv = sum(vol[i - 20:i]) / 20.0
    f5v = vol[i] / pv if pv > 0 else 0.0
    g = sum(max(close[k] - close[k - 1], 0.0) for k in range(i - 13, i + 1))
    l = sum(max(close[k - 1] - close[k], 0.0) for k in range(i - 13, i + 1))
    f5r = 100.0 if l == 0 else 100.0 - 100.0 / (1.0 + g / l)
    d5 = c / close[i - 5] - 1.0
    return {"f1": f1, "f2": f2, "f3": f3, "f4": f4, "f5v": f5v, "f5r": f5r, "d5": d5, "val": val[i]}


def panic_score(f):
    return int(f["f1"] >= F1_MIN) + int(f["f2"] <= F2_MAX) + int(f["f3"] <= T3) + int(f["f4"] <= F4_MAX) + int(f["f5v"] >= F5V_MIN and f["f5r"] <= F5R_MAX)


def panic_signal(rows):
    """(True, features) when the last closed day of `rows` is a 패닉 signal."""
    f = panic_features(rows)
    if f is None:
        return False, None
    return (panic_score(f) >= K_NEED and (D5_MIN is None or f["d5"] >= D5_MIN - 1e-12) and f["d5"] <= D5_MAX and f["val"] >= LIQ), f


def rel_features(rows, btc):
    """z-score of the coin/BTC close ratio (60 days), green day, close > 50-day mean, day value - of the last row (rows and btc both end on the same day)."""
    n = len(rows)
    if n < MIN_ROWS_REL or not btc or btc[-1][0] != rows[-1][0]:
        return None
    bmap = {r[0]: r[4] for r in btc}
    ratio = []
    for r in rows[-60:]:
        b = bmap.get(r[0])
        if not b or b <= 0:
            return None
        ratio.append(r[4] / b)
    if len(ratio) < 60:
        return None
    mean = sum(ratio) / 60.0
    var = sum((x - mean) ** 2 for x in ratio) / 59.0               # sample standard deviation (pandas default)
    sd = math.sqrt(var)
    if sd <= 0:
        return None
    last = rows[-1]
    ma50 = sum(r[4] for r in rows[-50:]) / 50.0
    return {"z": (ratio[-1] - mean) / sd, "green": last[4] > last[1], "above_ma50": last[4] > ma50, "val": last[6]}


def rel_signal(rows, btc):
    f = rel_features(rows, btc)
    if f is None:
        return False, None
    return (f["z"] <= Z_MAX and f["green"] and f["above_ma50"] and f["val"] >= LIQ), f


# ------------------------------------------------------------------ account rules
def room(state, sleeve, market, price_cost=None):
    """(True, cost) when a new position of this sleeve fits: fewer than CAP open, the coin not held, open cost + cost <= equity."""
    trend = _trend_open(state)
    if len(state["open"]) + len(trend) >= CAP:
        return False, "CAP"
    if any(p["market"] == market for p in state["open"]) or any(p.get("market") == market for p in trend):
        return False, "HELD"
    eq = equity(state)
    cost = int(round(SIZE[sleeve] * eq))
    if cost < 5000:
        return False, "TOO_SMALL"
    if sum(p["cost"] for p in state["open"]) + sum(float(p.get("cost") or 0) for p in trend) + cost > eq + 1e-6:
        return False, "CASH"
    return True, cost


def _open_position(state, sleeve, market, day, entry, cost, order_id, limit, ev, d5=None):
    qty = cost * (1.0 - FEE) / entry
    pos = {"id": order_id, "sleeve": sleeve, "market": market, "entry_day": day, "entry": entry, "qty": qty, "cost": cost, "peak": None, "days": 0, "limit": limit}
    state["open"].append(pos)
    ev.append({"type": "ENTRY", "id": order_id, "side": sleeve, "market": market, "day": day, "price": entry, "size": cost, "limit": limit, "rsi": d5})
    return pos


def rsi_wilder(closes, period=FILL_BTC_RSI_PERIOD):
    """Wilder's RSI(period) of the last value in ascending `closes`, or None when there are fewer than period + 1 closes."""
    n = len(closes)
    if n < period + 1:
        return None
    g = [max(closes[i] - closes[i - 1], 0.0) for i in range(1, n)]
    l = [max(closes[i - 1] - closes[i], 0.0) for i in range(1, n)]
    ag = sum(g[:period]) / period
    al = sum(l[:period]) / period
    for i in range(period, len(g)):
        ag = (ag * (period - 1) + g[i]) / period
        al = (al * (period - 1) + l[i]) / period
    return 100.0 if al == 0 else 100.0 - 100.0 / (1.0 + ag / al)


def fill_signals(closes, btc_60m_rsi=None):
    """closes: {market: {bar_start_ts: close}} of the CLOSED 5-minute bars; 'KRW-BTC' must be inside.
    btc_60m_rsi: optional Wilder RSI(14) of the completed BTC 60m bar strictly before the 1-hour drop window; when > FILL_BTC_RSI_MAX, returns no picks (overheated blowoff guard, 0.3.46).
    Returns (btc_ret, [(ret, market)] the FILL_N deepest, bar_ts) for the newest closed BTC bar, or (None, [], ...)."""
    btc = closes.get("KRW-BTC") or {}
    if not btc:
        return None, [], None
    t = max(btc)
    t0 = t - FILL_BARS * 300
    if t0 not in btc or btc[t0] <= 0:
        return None, [], t
    bret = btc[t] / btc[t0] - 1.0
    if bret > FILL_BTC:
        return bret, [], t
    if btc_60m_rsi is not None and FILL_BTC_RSI_MAX is not None and btc_60m_rsi > FILL_BTC_RSI_MAX:
        return bret, [], t
    out = []
    for m, rows in closes.items():
        if m == "KRW-BTC" or t not in rows or t0 not in rows or rows[t0] <= 0:
            continue
        r = rows[t] / rows[t0] - 1.0
        if r <= bret:
            out.append((r, m))
    out.sort()
    return bret, out[:FILL_N], t


def fill_exit(pos, highs, now_ts, mark):
    """One open FILL position. highs: [(bar_start_ts, high)] of the CLOSED 5-minute bars (any order). Returns (price, kind) or None.
    The target is a resting limit sell (fills AT the target, no slippage, R35); bars that started at or before the entry bar are not counted (the order of events inside the bar is unknown)."""
    target = pos["entry"] * (1.0 + FILL_TARGET)
    first = (int(pos["entry_at"]) // 300 + 1) * 300
    for ts, h in sorted(highs):
        if ts >= first and h >= target:
            return target, "TP"
    if now_ts - int(pos["entry_at"]) >= FILL_HOURS * 3600 and mark:
        return mark * (1.0 - FILL_SLIP), "TIME_24H"
    return None


def preempt(state, sleeve, market, day, marks, ev):
    """(ok, cost) of room(state, sleeve, market) after FILL positions have yielded when that is what blocks the entry (cap / cash / the same coin held by a FILL position)."""
    marks = marks or {}
    while True:
        ok, cost = room(state, sleeve, market)
        if ok or cost not in ("CAP", "CASH", "HELD"):
            return ok, cost
        fills = [p for p in state["open"] if p.get("sleeve") == "FILL"]
        if cost == "HELD":
            fills = [p for p in fills if p["market"] == market]
        if not fills:
            return ok, cost
        victim = min(fills, key=lambda p: (marks.get(p["market"]) or p["entry"]) / p["entry"])
        px = (marks.get(victim["market"]) or victim["entry"]) * (1.0 - FILL_SLIP)
        _close(state, victim, day, px, "YIELD", ev)


def _close(state, pos, day, price, kind, ev):
    gross = pos["qty"] * price
    net = gross * (1.0 - FEE)
    pnl = net - pos["cost"]
    state["open"] = [p for p in state["open"] if p["id"] != pos["id"]]
    state["realized"] = int(state["realized"] + round(pnl))
    ev.append({"type": "EXIT", "id": pos["id"], "market": pos["market"], "day": day, "price": price, "kind": kind, "net_pct": 100.0 * (net / pos["cost"] - 1.0), "pnl": int(round(pnl))})


def exit_bar(pos, bar):
    """The research exit on ONE daily bar after the entry day. Returns (price, kind) or None. Mutates pos (days, peak)."""
    _d, o, h, l, c = bar[0], bar[1], bar[2], bar[3], bar[4]
    pos["days"] += 1
    if pos["sleeve"] == "PANIC":
        if pos["peak"] is not None:
            lvl = pos["peak"] * (1.0 - TRAIL)
            if l <= lvl:
                return min(o, lvl) * (1.0 - PANIC_SLIP), "TRAIL"
            pos["peak"] = max(pos["peak"], h)
        else:
            if PANIC_STOP is not None and PANIC_STOP > 0:
                stop_lvl = pos["entry"] * (1.0 - PANIC_STOP)
                if l <= stop_lvl:
                    return min(o, stop_lvl) * (1.0 - PANIC_SLIP), "STOP_20"
            if h >= pos["entry"] * (1.0 + T1):
                pos["peak"] = h
            elif pos["days"] >= PANIC_DAYS:
                return c * (1.0 - PANIC_SLIP), "TIME_14D"
        return None
    if pos["days"] >= REL_DAYS:
        return c * (1.0 - REL_SLIP), "TIME_30D"
    return None


# ------------------------------------------------------------------ the scan of ONE closed day
def scan(state, day, bars, opens, create_orders=True, entries=True, blocked=(), marks=None, late=False, limit_open=None):
    """Process the closed day `day`: exits of the open positions, the fill of the resting PANIC orders of this day, then the new signals. Mutates state, returns the events.
    bars: {market: ascending rows up to and including `day`}; opens: {market: the open of day+1 (live ticker)}; blocked: markets that must not be bought (delisting warning).
    1.7.0 `late`: the scan ran after the 2-hour window; a PANIC limit order is then valid for the WHOLE NEXT day (valid_day = day+2, no fill from hours before it existed) and its limit is
    5 % under `limit_open` (the real open of day+1) instead of the live price; REL is a market buy at the live price and is unchanged."""
    ev = []
    for pos in list(state["open"]):
        if pos["entry_day"] >= day or pos.get("sleeve") == "FILL":
            continue
        b = _bar(bars.get(pos["market"], []), day)
        if b is None:
            continue
        hit = exit_bar(pos, b)
        if hit:
            _close(state, pos, day, hit[0], hit[1], ev)
    for o in list(state["pending"]):
        if o["valid_day"] > day:
            continue
        state["pending"].remove(o)
        b = _bar(bars.get(o["market"], []), day) if o["valid_day"] == day else None
        if b is None:
            ev.append({"type": "EXPIRED", "id": o["id"], "reason": "NO_BAR_OR_MISSED"})
            continue
        if b[3] > o["limit"] * (1.0 - THRU):
            ev.append({"type": "EXPIRED", "id": o["id"], "reason": "NOT_FILLED"})
            continue
        if not entries:
            ev.append({"type": "EXPIRED", "id": o["id"], "reason": "STRATEGY_STOPPED"})
            continue
        ok, cost = preempt(state, "PANIC", o["market"], day, marks, ev)
        if not ok:
            ev.append({"type": "EXPIRED", "id": o["id"], "reason": cost})
            continue
        _open_position(state, "PANIC", o["market"], day, o["limit"], cost, o["id"], o["limit"], ev, o.get("d5"))
    state["last_day"] = day
    if not (create_orders and entries):
        return ev
    cands = []
    for m, rows in bars.items():
        if m == "KRW-BTC" or not rows or rows[-1][0] != day or m in blocked or m not in opens:
            continue
        ok, f = panic_signal(rows)
        if ok:
            cands.append((f["d5"], m, f))
    cands.sort()
    for d5, m, f in cands[:PANIC_NEWD]:
        oid = state["next_id"]
        state["next_id"] += 1
        base = (limit_open or {}).get(m) if late else None
        limit = (base or opens[m]) * (1.0 - LIMIT_BELOW)
        vday = day + 2 if late else day + 1
        order = {"id": oid, "sleeve": "PANIC", "market": m, "signal_day": day, "valid_day": vday, "limit": limit, "d5": d5}
        if late:
            order["late"] = True
        state["pending"].append(order)
        ev.append({"type": "ORDER", "id": oid, "side": "PANIC", "market": m, "signal_day": day, "valid_day": vday, "limit": limit, "rsi": d5})
    btc = bars.get("KRW-BTC")
    rel = []
    if btc and btc[-1][0] == day:
        for m, rows in bars.items():
            if m == "KRW-BTC" or not rows or rows[-1][0] != day or m in blocked or m not in opens:
                continue
            ok, f = rel_signal(rows, btc)
            if ok:
                rel.append((f["z"], m, f))
    rel.sort()
    for z, m, f in rel[:REL_NEWD]:
        ok, cost = preempt(state, "REL", m, day, marks, ev)
        if not ok:
            continue
        oid = state["next_id"]
        state["next_id"] += 1
        entry = opens[m] * (1.0 + REL_SLIP)
        ev.append({"type": "ORDER", "id": oid, "side": "REL", "market": m, "signal_day": day, "valid_day": day + 1, "limit": opens[m], "rsi": z})
        _open_position(state, "REL", m, day + 1, entry, cost, oid, opens[m], ev, z)
    return ev
