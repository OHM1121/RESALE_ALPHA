"""0.9.4 (owner 2026-11-30): stock reference-bar (AT) BUY is refused when the symbol's ATR10 is 10 % or more.

ATR10 = mean of (high - low) / close over the 10 completed DAILY bars before the buy day (the bars table of the same SQLite file, frame 'day'; today's partial bar is
never used). Applies to every AT timeframe (5m / 30m / 60m / day) because it is evaluated at the native BUY, at the same two places as the 0.2.9 +20 % surge filter
(`reference_1118_runtime._surge_reason`: the D19 depth buy and the legacy PaperEngine buy).

Why: study 2026-11-30 (`docs/artitrade/research/STRATEGY_TUNING_20261130.md` section 5 and 24): 16 of the 34 AT positions had ATR10 >= 10 %: -48,338 KRW (-2.20 % each) vs
-14,084 KRW (-0.58 %) below, a fall of -10 % within 72 h in 59 % vs 6 %. In-sample, 9 days, the first / second half disagree on the average return: the owner decided
on 2026-11-30 to forbid the buy anyway (not a size cut). Coin reference bars are NOT covered (they did better at high ATR); MA and MarketTrend are not covered.

Fail open (like the surge filter): fewer than 10 prior daily bars or an unreadable table never blocks; the case is counted in UNVERIFIED_COUNT. Nothing is written, no order
is created, positions already held are untouched.
"""
from __future__ import annotations

import datetime as dt

THRESHOLD_PCT = 10.0
DAYS = 10
REASON = "AT_ATR10_10PCT_OR_MORE_NO_BUY_V0940"
UNVERIFIED_COUNT = {"stock": 0}
KST = dt.timezone(dt.timedelta(hours=9))


def atr10_pct(c, code, now=None):
    """ATR10 in percent from the 10 completed daily bars before today's date (KST), or None when they are not all there."""
    today = (now or dt.datetime.now(KST)).strftime("%Y%m%d")
    rows = c.execute("SELECT high,low,close FROM bars WHERE code=? AND frame='day' AND substr(ts,1,8)<? ORDER BY ts DESC LIMIT ?",
                     (str(code), today, DAYS)).fetchall()
    if len(rows) < DAYS:
        return None
    vals = []
    for high, low, close in rows:
        try:
            high, low, close = float(high), float(low), float(close)
        except (TypeError, ValueError):
            return None
        if close <= 0 or high < low:
            return None
        vals.append((high - low) / close * 100.0)
    return sum(vals) / len(vals)


def stock_check(c, code, now=None):
    """None when the BUY may continue, else a reason string (same contract as at_surge_filter_v0290.stock_check)."""
    try:
        value = atr10_pct(c, code, now)
    except Exception:
        value = None
    if value is None:
        UNVERIFIED_COUNT["stock"] += 1
        return None
    if value >= THRESHOLD_PCT:
        return "%s:%s:ATR10=%.1f%%" % (REASON, code, value)
    return None
