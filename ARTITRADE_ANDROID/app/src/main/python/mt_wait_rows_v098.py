"""0.9.8 (#221): the stock MarketTrend wait window lists only REAL buy candidates.

Until now the window listed every stock whose live RSI20 was <= 35 (45 s time-to-live, `WatchBook`), most of which never touched 30 and
will never become a buy. A real candidate of the 11.20 rule is a stock with an ARMED watch (RSI20 <= 30 touched, not expired) that is
waiting for the first COMPLETED bar to close above the Bollinger(20,1.5) MIDDLE. For a forming bar the middle is
(sum of the previous 19 closes + close) / 20, so "close above the middle" is exactly "close above the mean of the previous 19 closes":
that mean is shown as the buy price line. Read-only: nothing here arms, disarms, orders or changes a watch.
"""
from __future__ import annotations
import datetime as dt
import time


def armed_rows(coordinator, market, now=None):
    if market != "stock":
        raise RuntimeError("stock only")
    import market_trend_1118_runtime as m
    now = now or dt.datetime.now(m.mt.KST)
    watches = getattr(coordinator, "_nl1118_watches", None)
    if watches is None:
        # the coordinator creates its store at the first in-session cycle; armed watches live 24 h or longer, so read the saved ones
        watches = m.RsiWatch(coordinator.rt.root).load()
    with coordinator.lock:
        history = {k: list(v) for k, v in coordinator._history.items() if k[0] == market and k[2] in m.TREND_FRAMES}
        quotes = dict(coordinator._quotes[market])
    names = {}
    try:
        names = {str(c): str(v[1]) for c, v in coordinator.rt.stock_runner.market_map.items()}
    except Exception:
        names = {}
    rows = []
    for key, watch in list(watches.items()):
        if key[0] != market or not isinstance(watch, dict) or watch.get("status") != "WATCHING":
            continue
        _, code, frame = key
        try:
            started = dt.datetime.fromisoformat(watch["observed_at"])
            expires = dt.datetime.fromisoformat(watch["expires_at"])
        except (KeyError, TypeError, ValueError):
            continue
        if now >= expires:
            continue
        closed = m._confirmed_recent(history.get(key, ()), now, market, frame)
        line = None
        if len(closed) >= 19:
            line = sum(float(r["close"]) for r in closed[-19:]) / 19.0
        quote = quotes.get(code)
        price = None
        age = None
        if isinstance(quote, tuple) and len(quote) >= 2:
            try:
                price = float(quote[0])
                age = round(time.monotonic() - float(quote[1]), 1)
            except (TypeError, ValueError):
                price = None
        rows.append({
            "market": market, "code": code, "name": names.get(code, code), "frame": frame,
            "bar_end": closed[-1]["end"].isoformat() if closed else "",
            "status": "WATCH_PENDING", "status_label": "중심선 상향 마감 대기",
            "rsi20_live": watch.get("rsi20"), "armed": True, "touched_30": True,
            "observed_at": started.timestamp(), "entered_at": started.timestamp(),
            "expires_at": expires.isoformat(),
            "price": price, "price_age_sec": age,
            "limit_price": round(line, 4) if line is not None else None,
            "reason": ("RSI20 %.1f로 30 이하 감시 중 · %s봉이 마감할 때 종가가 직전 19봉 평균%s 위면 매수"
                       % (float(watch.get("rsi20") or 0), {"30m": "30분", "60m": "60분", "day": "일"}.get(frame, frame), (" " + format(line, ",.0f") + "원") if line else "")),
            "ledger_is_virtual_only": False, "external_order_pending": False,
        })
    rows.sort(key=lambda r: (float(r["rsi20_live"] or 99), r["code"], r["frame"]))
    return rows
