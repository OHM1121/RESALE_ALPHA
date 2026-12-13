"""1.6.1 (owner 2026-12-12: "마켓패닉은 3조각"): the THIRD sleeve of 마켓패닉 - the coin MarketTrend entry, admitted only when the market is falling and the coin is deeply pulled back.

Research (docs/artitrade/research/COIN_MT_EXIT_20261212.md Part 2-3, CHEAP_STUDY section 15 / 17): the coin MarketTrend loses money as a whole, but its entries are positive when ALL hold
  * BTC 24-hour return <= -2.759 %          (the market is falling),
  * the lookback-low stop is >= 4.3 % under the entry (the coin is deeply pulled back: a shallow pull-back loses 64 % of the time),
  * the coin closed >= 13.7 % under its 72-hour high (it fell hard in the last three days),
  frames 30m and 60m only (the day frame has no sample),
and it exits ALL at the first target (+3.0 % 30m / the frame's first target) or after 48 hours (the stop rules of the MarketTrend - lookback-low close stop, -15 % - stay).
This module only DECIDES; the entry, the wallet and the exits stay those of market_trend_1118_runtime / TrendWalletV054. A position bought through this gate carries `mt_v161 = True` in its saved payload.
Fail closed: a missing / stale BTC feed, a missing history or an unreadable hourly record blocks the entry (observation reason `MT_V161_<reason>`). PAPER only (R28).
"""
from __future__ import annotations

import datetime as dt
import json
import os
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

VERSION = "MT_SLEEVE_GATE_V161"
ENABLED = os.environ.get("ARTITRADE_MT_SLEEVE_GATE", "1") != "0"
GATE_FRAMES = ("30m", "60m")
B24_MAX = -0.02759
LB_MIN = 0.043
DD72_MAX = -0.137
HOURS = 72
DEADLINE_HOURS = 48
UTC = dt.timezone.utc
UPBIT = "https://api.upbit.com"
_LOCK = threading.Lock()
_CACHE = {}                                # market -> (fetched_monotonic, [(start, high, close)] newest first)
PENDING = {}                               # (market, frame, symbol) -> True, set right before the wallet buy and consumed by it


def _f(x):
    try:
        v = float(x)
        return v if v == v and abs(v) != float("inf") else None
    except (TypeError, ValueError):
        return None


def parse_hours(rows, now):
    """Upbit 60-minute candles (newest first) -> [(start, high, close)] newest first, COMPLETED hours only."""
    out = []
    cut = now.astimezone(UTC).replace(minute=0, second=0, microsecond=0)
    for r in rows or []:
        try:
            start = dt.datetime.strptime(str(r["candle_date_time_utc"])[:19], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=UTC)
            high, close = _f(r["high_price"]), _f(r["trade_price"])
        except (KeyError, ValueError, TypeError):
            continue
        if start >= cut or high is None or close is None or high <= 0 or close <= 0:
            continue
        out.append((start, high, close))
    out.sort(reverse=True)
    return out


def drop_from_high(hours):
    """(close of the latest completed hour / highest high of the last 72 completed hours) - 1, or None when fewer than 72 hours are known or the hours are not consecutive."""
    if len(hours) < HOURS:
        return None
    last = hours[:HOURS]
    for i in range(1, len(last)):
        if (last[i - 1][0] - last[i][0]) != dt.timedelta(hours=1):
            return None
    return last[0][2] / max(h for _s, h, _c in last) - 1.0


def fetch_hours(market, now):
    with _LOCK:
        hit = _CACHE.get(market)
        if hit and time.monotonic() - hit[0] < 120.0:
            return hit[1]
    url = UPBIT + "/v1/candles/minutes/60?" + urllib.parse.urlencode({"market": market, "count": HOURS + 3})
    req = urllib.request.Request(url, headers={"User-Agent": "ARTITRADE-mt-sleeve/1.6.1", "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=6) as resp:
        rows = json.loads(resp.read().decode("utf-8"))
    hours = parse_hours(rows, now)
    with _LOCK:
        _CACHE[market] = (time.monotonic(), hours)
    return hours


def evaluate(frame, entry, lookback_low, b24h, dd72):
    """Pure decision. lookback_low = the lookback-low stop price (None when the history is too short). Returns {'ok': bool, 'reason': str, ...numbers}."""
    out = {"b24h": b24h, "lbdist": None, "dd72": dd72}
    if not ENABLED:
        return dict(out, ok=False, reason="DISABLED")
    if frame not in GATE_FRAMES:
        return dict(out, ok=False, reason="FRAME")
    if b24h is None:
        return dict(out, ok=False, reason="DATA_BTC")
    if entry is None or entry <= 0 or lookback_low is None or lookback_low <= 0:
        return dict(out, ok=False, reason="DATA_LOOKBACK")
    if dd72 is None:
        return dict(out, ok=False, reason="DATA_HOURLY")
    lb = (entry - lookback_low) / entry if lookback_low <= entry else 0.15      # research: a stop above the entry counts as 15 %
    out["lbdist"] = lb
    if b24h > B24_MAX:
        return dict(out, ok=False, reason="BTC_24H")
    if lb < LB_MIN:
        return dict(out, ok=False, reason="STOP_DISTANCE")
    if dd72 > DD72_MAX:
        return dict(out, ok=False, reason="DROP_72H")
    return dict(out, ok=True, reason="OK")


def evaluate_live(market, symbol, frame, entry, history_rows, now):
    """The gate for ONE entry of the running app. Never raises: any problem is a block."""
    try:
        if frame not in GATE_FRAMES:
            return evaluate(frame, entry, None, None, None)
        import ma_bear_gate_v158 as B
        B.ensure_started()
        _breg, b24h, why = B.btc_context(now)
        if why:
            b24h = None
        import new_legacy_1120_policy as p20
        bars = p20._completed(history_rows, frame, now)
        status, price, _used = p20.lookback_stop("trend", frame, bars, now)
        lookback = price if status == "CANDIDATE" else None
        try:
            dd72 = drop_from_high(fetch_hours(market, now))
        except (urllib.error.URLError, OSError, ValueError):
            dd72 = None
        return evaluate(frame, entry, lookback, b24h, dd72)
    except Exception as exc:                                          # a gate problem is a refused entry, never a crash of the loop
        return {"ok": False, "reason": "ERROR_" + type(exc).__name__, "b24h": None, "lbdist": None, "dd72": None}


def mark_next_buy(market, frame, symbol, budget=None):
    """budget = the won the 마켓패닉 account allows for this position (panic_account_v164.room_for_trend); the wallet buy takes exactly that."""
    PENDING[(market, frame, symbol)] = {"budget": int(budget) if budget else None}


def peek_budget(market, frame, symbol):
    row = PENDING.get((market, frame, symbol))
    return (row or {}).get("budget")


def take_flag(market, frame, symbol):
    return PENDING.pop((market, frame, symbol), None) is not None
