"""1.7.6 (owner 2026-12-13): the REAL time of every buy and sell of the daily-bar strategies (스와핑, 마켓패닉).

'Write the moment the position was bought; the hold is from the real buy to the real sell' - a daily bar only says WHICH DAY, so the moment is read from the 5-minute candles
of that day: the first 5-minute bar whose low (long) / high (short) traded THROUGH the resting limit by the same 0.4 % the paper fill rule uses.
Exits: an exit decided on a close is executed at the next open = the start of that day (exact); a close exit (TIME / NO_DATA / TIME_14D / TIME_30D) is booked at the close = the start of the next day (exact);
an intraday trailing stop is the first 5-minute bar whose low reaches the trail level.
Evidence only (display + hold hours): no rule, price or order reads these times. A failed fetch leaves the time empty (the screen then says so), never a guess.
"""
from __future__ import annotations
import datetime as dt
import time

THRU = 0.004
LONG_SIDES = ("LONG", "FLUSH", "PANIC", "REL")
UTC = dt.timezone.utc
CLOSE_EXITS = ("TIME", "NO_DATA", "TIME_14D", "TIME_30D")


def first_touch(bars, side, limit, day):
    """bars: ascending [(start_epoch, o, h, l, c)]; the first bar of UTC day `day` that traded through the limit, or None."""
    lo, hi = day * 86400, (day + 1) * 86400
    for b in bars:
        ts = int(b[0])
        if ts < lo or ts >= hi:
            continue
        if str(side).upper() in LONG_SIDES:
            if float(b[3]) <= limit * (1.0 - THRU):
                return ts
        elif float(b[2]) >= limit * (1.0 + THRU):
            return ts
    return None


def first_low_at_or_below(bars, level, day, after=0):
    lo, hi = max(day * 86400, int(after)), (day + 1) * 86400
    for b in bars:
        ts = int(b[0])
        if lo <= ts < hi and float(b[3]) <= level:
            return ts
    return None


def exit_time(kind, day_exit):
    """Exact exit instant of the kinds that happen at a day boundary; None for an intraday one."""
    if str(kind) in CLOSE_EXITS:
        return (int(day_exit) + 1) * 86400
    if str(kind) in ("MA5",):
        return int(day_exit) * 86400
    return None


def upbit_5m(get, market, day, gap=0.17):
    """Ascending 5-minute candles of the UTC day (Upbit answers 200 at most: two calls)."""
    end = (int(day) + 1) * 86400
    out = {}
    to = end
    for _ in range(2):
        iso = dt.datetime.fromtimestamp(to, UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
        time.sleep(gap)
        rows = get("https://api.upbit.com/v1/candles/minutes/5?market=%s&count=200&to=%s" % (market, iso)) or []
        if not rows:
            break
        for r in rows:
            ts = int(dt.datetime.strptime(str(r["candle_date_time_utc"])[:19], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=UTC).timestamp())
            out[ts] = (ts, float(r["opening_price"]), float(r["high_price"]), float(r["low_price"]), float(r["trade_price"]))
        to = min(out)
        if to <= day * 86400:
            break
    return [out[k] for k in sorted(out)]


def bybit_5m(B, symbol, day):
    """Ascending 5-minute linear-perpetual candles of the UTC day (Bybit answers up to 1000 per call)."""
    obj = B.get_json("/v5/market/kline", {"category": "linear", "symbol": symbol, "interval": 5, "start": int(day) * 86400000, "end": (int(day) + 1) * 86400000 - 1, "limit": 300})
    rows = ((obj.get("result") or {}).get("list")) or []
    out = {}
    for r in rows:
        ts = int(r[0]) // 1000
        out[ts] = (ts, float(r[1]), float(r[2]), float(r[3]), float(r[4]))
    return [out[k] for k in sorted(out)]


def hold_hours(entry_at, exit_at):
    try:
        e, x = int(entry_at or 0), int(exit_at or 0)
        return (x - e) / 3600.0 if e > 0 and x >= e else None
    except (TypeError, ValueError):
        return None
