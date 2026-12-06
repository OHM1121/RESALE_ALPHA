"""1.4.1 (owner 2026-12-06: "a coin with a delisting warning must not be bought"): ONE shared check for every coin strategy of the app (MA, MarketTrend, the reference bar and the swap strategy).

Source: the public Upbit market list with details (`/v1/market/all?isDetails=true`). A market is WARNED when `market_event.warning` is true (Upbit's 유의 종목 designation, the step before a delisting) or the older field
`market_warning` is "CAUTION". The ordinary price / volume / deposit 'caution' flags (`market_event.caution`) are NOT a delisting warning and do not block.
The list is cached for 10 minutes; if Upbit cannot be read the last good list is used for up to 6 hours; with no list at all a NEW buy is refused (UNVERIFIED), the same fail-closed rule as the listing-age check.
Only NEW buys are blocked: a position that is already held keeps its exits. The short leg on Bybit is not a purchase of the coin and is not blocked.
"""
from __future__ import annotations

import threading
import time

VERSION = "COIN_WARNING_V141"
URL = "https://api.upbit.com/v1/market/all?isDetails=true"
TTL_S = 600.0
STALE_MAX_S = 6 * 3600.0
_LOCK = threading.Lock()
_CACHE = {"at": 0.0, "set": None}


def parse_warned(rows):
    """The KRW markets under a delisting warning in the `market/all?isDetails=true` rows."""
    out = set()
    for r in rows or []:
        try:
            market = str(r.get("market") or "")
            if not market.startswith("KRW-"):
                continue
            event = r.get("market_event") or {}
            if event.get("warning") is True or str(r.get("market_warning") or "").upper() == "CAUTION":
                out.add(market)
        except AttributeError:
            continue
    return out


def _default_fetch(url):
    import os
    if os.environ.get("ARTITRADE_DISABLE_CANDLE_REST") == "1":      # the regression runs of the CI have no network: no coin of a test is under a warning (the same switch as the candle REST of the 0.4.3 gates)
        return []
    import buy_record_v0430 as record
    return record._fetch(url)


def warned_set(now=None, fetch=None):
    """The set of warned KRW markets, or None when it cannot be known (no list read and none cached within 6 hours)."""
    t = time.time() if now is None else now
    with _LOCK:
        if _CACHE["set"] is not None and t - _CACHE["at"] < TTL_S:
            return set(_CACHE["set"])
    try:
        rows = (fetch or _default_fetch)(URL)
        if not isinstance(rows, list):
            raise ValueError("market list is not a list")
        got = parse_warned(rows)
        with _LOCK:
            _CACHE["at"], _CACHE["set"] = t, got
        return set(got)
    except Exception:
        with _LOCK:
            if _CACHE["set"] is not None and t - _CACHE["at"] < STALE_MAX_S:
                return set(_CACHE["set"])
        return None


def coin_warning_block(symbol, now=None, fetch=None):
    """Reason when a NEW buy of `symbol` must not be made because of a delisting warning (or because the warning list is unknown), else None. Never raises."""
    try:
        warned = warned_set(now, fetch)
    except Exception:
        warned = None
    if warned is None:
        return "COIN_WARNING_LIST_UNVERIFIED_V141:%s" % symbol
    if str(symbol) in warned:
        return "COIN_DELISTING_WARNING_V141:%s" % symbol
    return None


def reset():
    with _LOCK:
        _CACHE["at"], _CACHE["set"] = 0.0, None
