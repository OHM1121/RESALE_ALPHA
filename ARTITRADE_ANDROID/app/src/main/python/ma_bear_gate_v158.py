"""1.5.8 (owner 2026-12-12): entry gate + exit change for the COIN MA upward-reversal strategy (30m / 60m frames), from the replay research
(docs/artitrade/research/COIN_MT_EXIT_20261212.md Part 5-7, UNVERIFIED on a device).

GATE - a coin MA BUY candidate is registered only when ALL of these hold at the moment of the 10..2 s entry window:
  1. BTC regime: the last COMPLETED daily close of KRW-BTC is at least BREG_MAX (10.255 %) BELOW its 50-day mean (UTC day = Upbit 09:00 KST day).
  2. BTC 24 h: the last completed 60-minute close of KRW-BTC is >= B24_MIN (0 %) above the close 24 hours earlier (BTC no longer falling).
  3. Coin range: the mean of (high - low) / close over the coin's last 24 HOURLY bars is >= RNG24_MIN (0.814 %) (hourly bars come from the frame's own verified history; 30m bars are paired into hours).
  4. Stop distance: the lookback-low stop of the frame (the app's own NL1120 stop: lowest low of the last 50 completed bars) is at most LB_MAX (15 %) below the entry (a lookback low above the entry counts as 15 %).
Missing / stale data BLOCKS the entry (fail closed) and says why. Frames other than 30m / 60m (5m, day) are NOT gated.
EXIT (only positions bought through this gate carry state['ma_v158'] = True; every other position keeps the old rules):
  * no first sale within 24 h of the BUY -> the whole position is sold (MA_V158_NO_FIRST_TARGET_24H);
  * after the first sale the whole remainder is sold at <= entry +3 % (was +1 %) (MA_V158_UP_AFTER_FIRST_ENTRY_PLUS_3).
No order is created here; the original wallet / native paths do every buy and sell. BTC data: two small public Upbit candle requests refreshed in ONE daemon thread (daily every 30 min, hourly every 5 min).
"""
from __future__ import annotations

import datetime as dt
import json
import os
import threading
import time
import urllib.parse
import urllib.request

VERSION = "MA_BEAR_GATE_V158"
ENABLED = os.environ.get("ARTITRADE_MA_BEAR_GATE", "1") != "0"
GATE_FRAMES = ("30m", "60m")
BREG_MAX = -0.10255
B24_MIN = 0.0
RNG24_MIN = 0.00814
LB_MAX = 0.15
TIME_STOP_HOURS = 24
AFTER_FIRST_STOP = "0.03"
UPBIT = "https://api.upbit.com"
UTC = dt.timezone.utc
_FEED = {"day": None, "h60": None}
_LOCK = threading.Lock()
_STATE = {"thread": None, "stop": threading.Event()}


def _get(path, params, timeout=6):
    req = urllib.request.Request(UPBIT + path + "?" + urllib.parse.urlencode(params), headers={"Accept": "application/json", "User-Agent": "ARTITRADE"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _clock(text):
    try:
        return dt.datetime.fromisoformat(str(text)).replace(tzinfo=UTC)
    except (TypeError, ValueError):
        return None


def parse_completed(rows, seconds, now):
    """Upbit candle rows (newest first) -> [(start, close)] newest first, COMPLETED bars only."""
    out = []
    for r in rows if isinstance(rows, list) else ():
        try:
            start = _clock(r["candle_date_time_utc"]); close = float(r["trade_price"])
        except (KeyError, TypeError, ValueError):
            continue
        if start is None or close <= 0 or start + dt.timedelta(seconds=seconds) > now:
            continue
        out.append((start, close))
    out.sort(key=lambda x: x[0], reverse=True)
    return out


def set_feed(kind, bars, fetched_at=None):
    with _LOCK:
        _FEED[kind] = (fetched_at if fetched_at is not None else time.time(), list(bars))


def refresh(now=None):
    """One refresh round (called by the daemon thread; also usable from tests). Failures keep the old data (the freshness check then blocks)."""
    now = now or dt.datetime.now(UTC)
    ts = time.time()
    day = _FEED["day"]; h60 = _FEED["h60"]
    day_stale = day is None or not day[1] or day[1][0][0].date() != (now.astimezone(UTC).date() - dt.timedelta(days=1))
    hour_stale = h60 is None or not h60[1] or h60[1][0][0] != now.astimezone(UTC).replace(minute=0, second=0, microsecond=0) - dt.timedelta(hours=1)
    try:
        if day_stale or ts - day[0] > 1800:
            set_feed("day", parse_completed(_get("/v1/candles/days", {"market": "KRW-BTC", "count": 60}), 86400, now), ts)
        if hour_stale or ts - h60[0] > 300:
            set_feed("h60", parse_completed(_get("/v1/candles/minutes/60", {"market": "KRW-BTC", "count": 30}), 3600, now), ts)
    except Exception:  # network / parse problems must never reach the entry path
        pass


def _loop():
    while not _STATE["stop"].is_set():
        refresh()
        _STATE["stop"].wait(60.0)


def ensure_started():
    if _STATE["thread"] is not None and _STATE["thread"].is_alive():
        return
    t = threading.Thread(target=_loop, name="ma-bear-gate-feed", daemon=True)
    _STATE["thread"] = t
    t.start()


def btc_context(now):
    """(breg, b24h, reason): reason '' when both numbers are fresh and complete."""
    with _LOCK:
        day = _FEED["day"]; h60 = _FEED["h60"]
    if not day or not h60:
        return None, None, "GATE_DATA_BTC_MISSING"
    days = day[1]; hours = h60[1]
    now_utc = now.astimezone(UTC)
    if len(days) < 50 or days[0][0].date() != (now_utc.date() - dt.timedelta(days=1)):
        return None, None, "GATE_DATA_BTC_DAY_STALE"
    if len(hours) < 25 or hours[0][0] != now_utc.replace(minute=0, second=0, microsecond=0) - dt.timedelta(hours=1):
        return None, None, "GATE_DATA_BTC_HOUR_STALE"
    mean50 = sum(c for _, c in days[:50]) / 50.0
    return days[0][1] / mean50 - 1.0, hours[0][1] / hours[24][1] - 1.0, ""


def hourly_range(bars, frame):
    """Mean of (high-low)/close over the last 24 completed HOURLY bars built from the frame's own history; None when fewer."""
    rows = []
    for b in bars:
        try:
            s = b["start"]; rows.append((s, float(b["high"]), float(b["low"]), float(b["close"])))
        except (KeyError, TypeError, ValueError):
            return None
    rows.sort(key=lambda x: x[0])
    if frame == "60m":
        hours = rows
    elif frame == "30m":
        agg = {}
        for s, h, l, c in rows:
            k = s.replace(minute=0, second=0, microsecond=0)
            a = agg.setdefault(k, []); a.append((s, h, l, c))
        hours = []
        for k in sorted(agg):
            a = agg[k]
            if len(a) == 2:
                hours.append((k, max(x[1] for x in a), min(x[2] for x in a), a[-1][3]))
    else:
        return None
    if len(hours) < 24:
        return None
    last = hours[-24:]
    return sum((h - l) / c for _, h, l, c in last if c > 0) / 24.0


def evaluate(symbol, frame, entry, now, history=None, lookback_low=None):
    """-> dict(ok, reason, breg, b24h, rng24h, lbdist). `history` / `lookback_low` are injected by tests; the runtime reads the MA scanner cache."""
    out = {"ok": False, "reason": "", "breg": None, "b24h": None, "rng24h": None, "lbdist": None}
    if not ENABLED or frame not in GATE_FRAMES:
        out.update(ok=True, reason="GATE_NOT_APPLIED"); return out
    breg, b24, why = btc_context(now)
    if why == "GATE_DATA_BTC_MISSING":                 # 1.8.2: the feed has not delivered yet (first call after the start): one bounded refresh instead of losing the signal
        ensure_started()
        refresh(now)
        breg, b24, why = btc_context(now)
    if why:
        out["reason"] = why; return out
    out.update(breg=breg, b24h=b24)
    if not breg <= BREG_MAX:
        out["reason"] = "GATE_BTC_REGIME"; return out
    if not b24 >= B24_MIN:
        out["reason"] = "GATE_BTC_24H"; return out
    bars = history
    if bars is None:
        import ma_v061_coin_runtime as native
        with native._HISTORY_LOCK:
            row = native._HISTORY.get((frame, symbol))
        if not row:
            out["reason"] = "GATE_DATA_COIN_HISTORY_MISSING"; return out
        bars = row[1]
    rng = hourly_range(bars, frame)
    if rng is None:
        out["reason"] = "GATE_DATA_COIN_RANGE_SHORT"; return out
    out["rng24h"] = rng
    if not rng >= RNG24_MIN:
        out["reason"] = "GATE_COIN_RANGE"; return out
    low = lookback_low
    if low is None:
        import rr_size_v0340 as rr
        low, status, _ = rr._lookback_low("ma", frame, list(bars), now, "ORIGINAL_UPBIT_MA_VERIFIED")
        if status != "CANDIDATE":
            out["reason"] = "GATE_DATA_LOOKBACK_" + str(status); return out
    e = float(entry)
    lbdist = (e - float(low)) / e if low is not None and 0 < float(low) < e else LB_MAX
    out["lbdist"] = lbdist
    if not lbdist <= LB_MAX:
        out["reason"] = "GATE_STOP_DISTANCE"; return out
    out.update(ok=True, reason="GATE_OK"); return out
