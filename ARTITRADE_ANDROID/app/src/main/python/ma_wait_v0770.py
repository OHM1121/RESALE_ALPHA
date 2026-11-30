"""0.7.7 (owner 2026-11-29): the MA "매수대기" tab lists, for coin and stock, every symbol that is close to an MA entry RIGHT NOW.

Owner rule: MA buys when the MA120 slope is down and the other four MA lines (5/10/20/60) all slope up. Whatever has the MA120 slope down and at least THREE of the four
lines sloping up at the moment the tab is read is shown as waiting (3 of 4 = one line still to turn). The "pre-watch 30-10 s", "10-2 s decision" and "not entered reason" lists are gone.

Slopes use the same definition as the buy rule (`ma_v067_policy.prewatch_upward_alignment`): the live price is the forming bar's close, delta = MA(now) - MA(previous bar),
and - as in the buy rule - the four short lines must be BELOW the MA120. Float arithmetic, no I/O; a stopped MA frame (strategy_pause_v0730) is never listed.
This is a display list. It creates no order, price or fill; the real buy path (10-2 s before the bar closes, fresh tick and book) is unchanged.
"""
from __future__ import annotations

import json
import threading
import time

VERSION = "MA_WAIT_V0770"
FRAMES = ("5m", "30m", "60m", "day")
FIRST_TARGET_PCT = {"5m": 2.0, "30m": 3.0, "60m": 3.5, "day": 4.0}
SHORT = (5, 10, 20, 60)
MIN_UP = 3
COIN_CAP = 60
STOCK_CAP = 400
REFRESH_SECONDS = 10.0
_STATE = {"thread": None}
PERIOD = {"5m": 300, "30m": 1800, "60m": 3600, "day": 86400}
DB_LOADS_PER_CYCLE = 120
_CACHE = {}


def cached_closes(prefix, code, frame, now, loader, budget):
    """Completed closes change only when a bar closes: load them once per bar (at most `budget[0]` database reads per cycle; an older copy is used while the budget is spent)."""
    bucket = int(now.timestamp()) // PERIOD[frame]
    key = (prefix, code, frame)
    hit = _CACHE.get(key)
    if hit and hit[0] == bucket:
        return hit[1]
    if budget[0] <= 0:
        return hit[1] if hit else None
    budget[0] -= 1
    closes = list(loader() or [])
    _CACHE[key] = (bucket, closes)
    return closes


def evaluate(closes, price, min_up=MIN_UP, ma120_down=True):
    """None unless MA120 slopes down and >= min_up of MA5/10/20/60 slope up (all four below MA120, as the buy rule requires)."""
    try:
        c = [float(x) for x in closes]
        p = float(price)
    except (TypeError, ValueError):
        return None
    n = len(c)
    if n < 121 or p <= 0 or any(x <= 0 for x in c):
        return None

    def cur(k):
        return (sum(c[n - k + 1:]) + p) / k

    def prev(k):
        return sum(c[n - k:]) / k

    d120 = cur(120) - prev(120)
    if ma120_down and not d120 < 0:
        return None
    m120 = cur(120)
    up = [k for k in SHORT if cur(k) - prev(k) > 0]
    if len(up) < min_up or not all(cur(k) < m120 for k in SHORT):
        return None
    return {"ma_up": len(up), "up": up, "ma120_delta": d120, "price": p}


def row(market, code, name, frame, hit):
    price = hit["price"]
    return {"code": code, "name": name or code, "tf": frame, "market": market, "source": "ma",
            "status": "MA %d/4 상승" % hit["ma_up"], "score": hit["ma_up"], "ma_up": hit["ma_up"], "ma_up_lines": hit["up"],
            "ma120_delta": hit["ma120_delta"], "limit_price": price, "price": price,
            "target": price * (1 + FIRST_TARGET_PCT[frame] / 100.0), "first_target": price * (1 + FIRST_TARGET_PCT[frame] / 100.0),
            "ma_wait_v0770": True}


def collect(market, symbols, names, closes_fn, price_fn, is_paused, cap):
    """Rows sorted 4/4 first, then by frame and symbol."""
    out = []
    for code in symbols[:cap]:
        price = price_fn(code)
        if price is None:
            continue
        for frame in FRAMES:
            if is_paused(market, "ma", frame):
                continue
            try:
                closes = closes_fn(code, frame)
            except Exception:
                continue
            hit = evaluate(closes, price, ma120_down=(market != "coin")) if closes else None
            if hit:
                out.append(row(market, str(code), names.get(code) if isinstance(names, dict) else None, frame, hit))
    out.sort(key=lambda r: (-r["ma_up"], r["tf"], r["code"]))
    return out


# ------------------------------------------------------------------ live sources (same inputs the real MA engines use)
def coin_rows(runner, now, is_paused):
    import ma_v067_coin_runtime as hc
    symbols = list(getattr(runner, "entry_markets", None) or getattr(runner, "tracked", None) or [])
    names = {}
    try:
        names = {k: (v.get("korean_name") if isinstance(v, dict) else str(v)) for k, v in dict(runner.markets).items()}
    except Exception:
        pass

    def price(code):
        value = hc._recent_trade(runner, code, now)
        return float(value) if value is not None else None

    return collect("coin", symbols, names, lambda code, f: hc._prior_verified_closes(f, code, now), price, is_paused, COIN_CAP)


def stock_rows(runner, trend, now, is_paused):
    from ma_v061_stock_runtime import _slope_closes
    import stock_ma_trend_coverage_v0260 as near
    market_map = getattr(runner, "krx_market_map", None) or getattr(runner, "market_map", None) or {}
    names = {k: (v[1] if isinstance(v, (tuple, list)) and len(v) > 1 else None) for k, v in dict(market_map).items()}
    budget = [DB_LOADS_PER_CYCLE]
    return collect("stock", list(market_map.keys()), names,
                   lambda code, f: cached_closes("stock", code, f, now, lambda: _slope_closes(runner.ma, code, f, now), budget),
                   lambda code: near._last_price(trend, code), is_paused, STOCK_CAP)


def snapshot_rows(now=None):
    """{"coin": [...], "stock": [...]} from the running engines; never raises."""
    import strategy_pause_v0730 as pause
    from datetime import datetime, timedelta, timezone
    now = now or datetime.now(timezone(timedelta(hours=9)))
    out = {"coin": [], "stock": []}
    try:
        import android_live_bridge as core
        rt = getattr(core, "_RUNTIME", None)
        if getattr(rt, "coin_runner", None) is not None:
            out["coin"] = coin_rows(rt.coin_runner, now, pause.is_paused)
        if getattr(rt, "stock_runner", None) is not None:
            out["stock"] = stock_rows(rt.stock_runner, getattr(rt, "market_trend", None), now, pause.is_paused)
    except Exception:
        pass
    return out


def _publish_java(json_text):
    from com.chaquo.python import Python
    from java import jclass
    jclass("com.artitrade.mobile.MaWaitBridgeV0770").publish(Python.getPlatform().getApplication(), json_text)


def _loop(stop_event, clock=time.monotonic, sleep=None, rows_fn=snapshot_rows, publish=_publish_java):
    wait = sleep or stop_event.wait
    while not stop_event.is_set():
        try:
            data = rows_fn()
            data["at"] = int(time.time() * 1000)
            publish(json.dumps(data, ensure_ascii=False, default=str))
        except Exception:
            pass
        if wait(REFRESH_SECONDS):
            break


def start(stop_event):
    thread = _STATE.get("thread")
    if thread is not None and thread.is_alive():
        return False
    thread = threading.Thread(target=_loop, args=(stop_event,), name="artitrade-ma-wait-v0770", daemon=True)
    _STATE["thread"] = thread
    thread.start()
    return True
