"""News trading v2 (GEM schema_version 2): the numbers behind exit scenarios B / C / E. Pure functions (no clock, file, network or order).

`info` is what the runner read from the daily chart (ka10081) for one stock:
  {"day": "YYYYMMDD", "prev_close": won, "high": today's high, "value": today's traded won, "volume": today's shares,
   "bars": [{"date": "YYYYMMDD", "high", "low", "close", "volume"}, ...]}   # days BEFORE today, newest first
Every function answers None / False when the input it needs is missing: nothing is estimated."""
from __future__ import annotations

ATR_DAYS = 14
MA_DAYS = 5
PRIOR_HIGH_DAYS = 5              # "직전 고점": the highest high of the 5 trading days before the entry day
VOLUME_DAYS = 5
WICK_NEAR_PCT = 1.5              # a high within -1.5 % of a resistance level counts as touching it
CLIMAX_CHANGE_PCT = 15.0
UPPER_LIMIT_PCT = 29.5           # the day high at or above this = the upper limit was touched
UPPER_LIMIT_LEFT_PCT = 29.0


def ma5(info, price):
    """5-day average with today's price as today's close."""
    bars = (info or {}).get("bars") or []
    closes = [b["close"] for b in bars[: MA_DAYS - 1] if b.get("close")]
    if len(closes) < MA_DAYS - 1 or not price:
        return None
    return (sum(closes) + price) / MA_DAYS


def atr14(info):
    """Simple average true range of the last 14 finished days."""
    bars = (info or {}).get("bars") or []
    if len(bars) < ATR_DAYS + 1:
        return None
    total = 0.0
    for i in range(ATR_DAYS):
        b, prev = bars[i], bars[i + 1].get("close")
        if not (b.get("high") and b.get("low") and prev):
            return None
        total += max(b["high"] - b["low"], abs(b["high"] - prev), abs(b["low"] - prev))
    return total / ATR_DAYS


def resistance_wick(levels, day_high, price, drop_pct):
    """The high came within 1.5 % of (or through) a resistance level and the price is now `drop_pct` below that high."""
    if not levels or not day_high or not price:
        return None
    if price * 10000 > day_high * (10000 - int(round(drop_pct * 100))):
        return None
    touched = [r for r in levels if r > 0 and day_high * 1000 >= r * (1000 - int(WICK_NEAR_PCT * 10))]
    return max(touched) if touched else None


def climax_reached(info, shares, price, ratio):
    """Traded value of the day / market cap >= ratio AND the price is +15 % or more over the previous close."""
    value, prev = (info or {}).get("value"), (info or {}).get("prev_close")
    if not (value and prev and shares and price):
        return False
    return value >= ratio * shares * price and (price - prev) * 100.0 >= CLIMAX_CHANGE_PCT * prev


def upper_limit_left(info, day_high, price):
    prev = (info or {}).get("prev_close")
    if not (prev and day_high and price):
        return False
    return (day_high - prev) * 100.0 >= UPPER_LIMIT_PCT * prev and (price - prev) * 100.0 < UPPER_LIMIT_LEFT_PCT * prev


def dead_momentum(info, entry_day, high_since_entry, days, vol_ratio):
    """`days` trading days after the entry day: no new high above the pre-entry high AND today's volume below vol_ratio x the 5-day average."""
    bars = (info or {}).get("bars") or []
    after = [b for b in bars if b.get("date", "") > entry_day]
    if len(after) + 1 < days:                        # +1 = today
        return False
    before = [b for b in bars if b.get("date", "") < entry_day][:PRIOR_HIGH_DAYS]
    recent = [b["volume"] for b in bars[:VOLUME_DAYS] if b.get("volume")]
    volume = (info or {}).get("volume")
    if len(before) < PRIOR_HIGH_DAYS or len(recent) < VOLUME_DAYS or volume is None:
        return False
    prior_high = max(b.get("high") or 0 for b in before)
    high = max([high_since_entry or 0, (info or {}).get("high") or 0] + [b.get("high") or 0 for b in after])
    return prior_high > 0 and high <= prior_high and volume < vol_ratio * (sum(recent) / VOLUME_DAYS)
