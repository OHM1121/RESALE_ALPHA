"""1.0.8 (#232): read-only access to the PUBLIC Bybit v5 market data (no key, no account, no order endpoint).

Formats verified against samples the owner copied from the live endpoints on 2026-12-04:
* GET /v5/market/tickers?category=linear  -> result.list[]: symbol, lastPrice, bid1Price, ask1Price, turnover24h (USDT), fundingRate (per interval),
  fundingIntervalHour, nextFundingTime (ms), price24hPcnt (fraction), markPrice - every value is a STRING.
* GET /v5/market/kline?category=linear&symbol=..&interval=5  -> result.list[] = [startMs, open, high, low, close, volume, turnover], NEWEST FIRST, the newest row is the
  candle that is still forming.
Nothing here places an order. A network failure raises `BybitError`; the caller counts it and backs off.
"""
from __future__ import annotations

import datetime as dt
import json
import urllib.error
import urllib.parse
import urllib.request
from decimal import Decimal, InvalidOperation

VERSION = "BYBIT_PUBLIC_V108"
BASE = "https://api.bybit.com"
UTC = dt.timezone.utc
INTERVAL = {"1m": "1", "5m": "5", "30m": "30", "60m": "60", "day": "D"}
STEP_SECONDS = {"1m": 60, "5m": 300, "30m": 1800, "60m": 3600, "day": 86400}
STABLE_BASES = ("USDC", "USDE", "FDUSD", "TUSD", "DAI", "USDD", "PYUSD")


class BybitError(RuntimeError):
    pass


_LAST = {"ok_ms": 0}


def last_ok_ms():
    """1.2.6: wall-clock ms of the latest request Bybit answered (any request), so the link state does not wait for a whole scan cycle to end."""
    return _LAST["ok_ms"]


def get_json(path, params=None, timeout=10.0, opener=None):
    url = BASE + path + ("?" + urllib.parse.urlencode(params) if params else "")
    request = urllib.request.Request(url, headers={"User-Agent": "ARTITRADE-paper-shadow/1.0.8", "Accept": "application/json"})
    try:
        with (opener or urllib.request.urlopen)(request, timeout=timeout) as response:
            obj = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        raise BybitError("HTTP %s" % exc.code) from exc
    except (urllib.error.URLError, OSError, ValueError) as exc:
        raise BybitError(type(exc).__name__ + ": " + str(exc)[:120]) from exc
    if not isinstance(obj, dict) or obj.get("retCode") != 0:
        raise BybitError("retCode %s %s" % (obj.get("retCode") if isinstance(obj, dict) else "?", str(obj.get("retMsg") if isinstance(obj, dict) else "")[:80]))
    _LAST["ok_ms"] = int(dt.datetime.now(UTC).timestamp() * 1000)
    return obj


def _num(value):
    try:
        x = Decimal(str(value))
        return x if x.is_finite() else None
    except (InvalidOperation, ValueError, TypeError):
        return None


def parse_tickers(obj):
    """[{symbol, last, bid, ask, turnover, funding, funding_hours, next_funding_ms, change24h}] for rows with a usable book."""
    out = []
    for row in ((obj or {}).get("result") or {}).get("list") or []:
        symbol = str(row.get("symbol") or "")
        last, bid, ask, turnover = (_num(row.get(k)) for k in ("lastPrice", "bid1Price", "ask1Price", "turnover24h"))
        if not symbol.endswith("USDT") or None in (last, bid, ask, turnover) or last <= 0 or bid <= 0 or ask <= 0 or ask < bid:
            continue
        funding = _num(row.get("fundingRate"))
        hours = _num(row.get("fundingIntervalHour"))
        try:
            nxt = int(row.get("nextFundingTime") or 0)
        except (TypeError, ValueError):
            nxt = 0
        out.append({"symbol": symbol, "last": last, "bid": bid, "ask": ask, "turnover": turnover,
                    "funding": funding if funding is not None else Decimal(0), "funding_hours": int(hours) if hours else 8,
                    "next_funding_ms": nxt, "change24h": _num(row.get("price24hPcnt"))})
    return out


def top_by_turnover(rows, n=50):
    """The n most traded USDT perpetuals by 24 h turnover (stablecoin bases excluded)."""
    usable = [r for r in rows if not r["symbol"][:-4].upper() in STABLE_BASES]
    usable.sort(key=lambda r: r["turnover"], reverse=True)
    return usable[:n]


def parse_klines(obj, frame, now=None):
    """Closed candles, OLDEST first, as the dicts the strategy functions expect: start (aware UTC datetime), open, high, low, close, volume (Decimal).
    The candle that is still forming (start + step > now) is dropped."""
    step = STEP_SECONDS[frame]
    now = now or dt.datetime.now(UTC)
    bars = {}
    for row in ((obj or {}).get("result") or {}).get("list") or []:
        try:
            start = dt.datetime.fromtimestamp(int(row[0]) / 1000.0, UTC)
            o, h, l, c, v = (_num(x) for x in row[1:6])
        except (IndexError, TypeError, ValueError):
            continue
        if None in (o, h, l, c, v) or min(o, h, l, c) <= 0 or h < l:
            continue
        if start + dt.timedelta(seconds=step) > now:
            continue
        bars[start] = {"start": start, "open": o, "high": h, "low": l, "close": c, "volume": v}
    return [bars[k] for k in sorted(bars)]


def infer_tick(bars):
    """Price step from the decimals the exchange itself prints (instrument info is not needed for a paper shadow)."""
    places = 0
    for bar in bars[-200:]:
        for key in ("open", "high", "low", "close"):
            exp = bar[key].normalize().as_tuple().exponent
            if isinstance(exp, int) and exp < 0:
                places = max(places, -exp)
    return Decimal(1).scaleb(-places)


def fetch_tickers(**kw):
    return parse_tickers(get_json("/v5/market/tickers", {"category": "linear"}, timeout=15.0, **kw))


def parse_launch_times(obj):
    """1.2.7 (#253): {symbol: launchTime ms} of the linear USDT perpetuals (instruments-info)."""
    out = {}
    for row in ((obj or {}).get("result") or {}).get("list") or []:
        try:
            out[str(row["symbol"])] = int(row.get("launchTime") or 0)
        except (KeyError, TypeError, ValueError):
            continue
    return out


def fetch_launch_times(**kw):
    return parse_launch_times(get_json("/v5/market/instruments-info", {"category": "linear", "limit": 1000}, timeout=15.0, **kw))


def fetch_ticker(symbol, **kw):
    rows = parse_tickers(get_json("/v5/market/tickers", {"category": "linear", "symbol": symbol}, **kw))
    return rows[0] if rows else None


def fetch_klines(symbol, frame, limit, **kw):
    return parse_klines(get_json("/v5/market/kline", {"category": "linear", "symbol": symbol, "interval": INTERVAL[frame], "limit": int(limit)}, **kw), frame)
