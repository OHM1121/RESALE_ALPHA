"""1.7.8 (owner 2026-12-13): the indicator numbers of the buy / sell bar of the coin MA trades (RSI, moving averages ...), kept in a store of their own.

The vendor engines keep only a reason code; the numbers the decision rested on were not written anywhere. This thread reads each NEW execution of the coin MA ledger, fetches the public Upbit candles of
that coin and time frame ending at the signal bar, computes the numbers from the CLOSED bars up to the signal bar and stores them (read-only on the ledgers; no order, rule or price reads them).
A fetch that fails leaves the row 'ok=0' and is tried again later (at most 3 times); a number that cannot be computed is not written.
"""
from __future__ import annotations
import datetime as dt
import json
import math
import os
import sqlite3
import threading
import time
import urllib.request
from contextlib import closing
from pathlib import Path

UTC = dt.timezone.utc
STORE = "coin/indicators/buy_indicators.sqlite3"
STATUS = "coin/indicators/buy_indicators_status.json"
SOURCES = (("ma", "coin/ma_epoch_v067/upbit_paper.sqlite3"),)   # 1.7.9: coin MA only - the coin MarketTrend is replaced by 마켓패닉 and is not recorded
UNIT = {"5m": 5, "30m": 30, "60m": 60}
FRAME_S = {"5m": 300, "30m": 1800, "60m": 3600, "day": 86400}
PER_PASS = 4
MAX_TRIES = 3
POLL_S = 120.0
_STATE = {"thread": None, "stop": False}


def _num(x):
    try:
        v = float(x)
        return v if math.isfinite(v) else None
    except (TypeError, ValueError):
        return None


def rsi(closes, n=14):
    """Wilder RSI of the last close (None when fewer than n+1 closes)."""
    if len(closes) < n + 1:
        return None
    gains = [max(0.0, closes[i] - closes[i - 1]) for i in range(1, len(closes))]
    losses = [max(0.0, closes[i - 1] - closes[i]) for i in range(1, len(closes))]
    ag, al = sum(gains[:n]) / n, sum(losses[:n]) / n
    for i in range(n, len(gains)):
        ag = (ag * (n - 1) + gains[i]) / n
        al = (al * (n - 1) + losses[i]) / n
    if al == 0:
        return 100.0
    return 100.0 - 100.0 / (1.0 + ag / al)


def sma(closes, n, back=0):
    end = len(closes) - back
    if end - n < 0:
        return None
    return sum(closes[end - n:end]) / n


def compute(bars):
    """bars: ascending [(start_epoch, o, h, l, c, v)] up to and including the signal bar -> dict of numbers (only what can be computed)."""
    if not bars:
        return {}
    closes = [b[4] for b in bars]
    last = bars[-1]
    out = {"signal_bar_start": int(last[0]), "open": last[1], "high": last[2], "low": last[3], "close": last[4], "volume": last[5], "bars": len(bars)}
    r = rsi(closes, 14)
    if r is not None:
        out["rsi14"] = round(r, 2)
    r2 = rsi(closes, 2)
    if r2 is not None:
        out["rsi2"] = round(r2, 2)
    for n in (5, 10, 20, 60, 120):
        m = sma(closes, n)
        if m is not None:
            out["ma%d" % n] = m
            prev = sma(closes, n, 1)
            if prev:
                out["ma%d_slope_pct" % n] = round(100.0 * (m / prev - 1.0), 4)
    m20 = out.get("ma20")
    if m20 is not None:
        win = closes[-20:]
        sd = (sum((x - m20) ** 2 for x in win) / 20.0) ** 0.5
        out["bb_lower_20_1.5"] = m20 - 1.5 * sd
        out["bb_upper_20_1.5"] = m20 + 1.5 * sd
    return out


def text(d):
    """One readable line of the numbers (Korean)."""
    if not d:
        return ""
    def f(v):
        return "%.8g" % v
    parts = ["신호 봉 종가 %s" % f(d["close"])]
    for k, label in (("rsi14", "RSI(14)"), ("rsi2", "RSI(2)")):
        if k in d:
            parts.append("%s %.1f" % (label, d[k]))
    mas = ["MA%d %s" % (n, f(d["ma%d" % n])) for n in (5, 10, 20, 60, 120) if "ma%d" % n in d]
    if mas:
        parts.append(" · ".join(mas))
    sl = ["MA%d %+.3f%%" % (n, d["ma%d_slope_pct" % n]) for n in (5, 10, 20, 60, 120) if "ma%d_slope_pct" % n in d]
    if sl:
        parts.append("직전 봉 대비 기울기 " + " / ".join(sl))
    if "bb_lower_20_1.5" in d:
        parts.append("볼린저(20,1.5) 하단 %s" % f(d["bb_lower_20_1.5"]))
    return "지표 수치 · " + " · ".join(parts)


def _get(url, timeout=12.0):
    req = urllib.request.Request(url, headers={"User-Agent": "ARTITRADE-paper/1.7.8", "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def fetch_bars(market, frame, signal_start, get=_get):
    """Ascending Upbit candles whose start is <= the signal bar start (200 at most)."""
    end = int(signal_start) + FRAME_S[frame]
    iso = dt.datetime.fromtimestamp(end, UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    if frame == "day":
        url = "https://api.upbit.com/v1/candles/days?market=%s&count=200&to=%s" % (market, iso)
    else:
        url = "https://api.upbit.com/v1/candles/minutes/%d?market=%s&count=200&to=%s" % (UNIT[frame], market, iso)
    rows = get(url) or []
    out = {}
    for r in rows:
        ts = int(dt.datetime.strptime(str(r["candle_date_time_utc"])[:19], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=UTC).timestamp())
        if ts <= int(signal_start):
            out[ts] = (ts, float(r["opening_price"]), float(r["high_price"]), float(r["low_price"]), float(r["trade_price"]), float(r.get("candle_acc_trade_volume") or 0))
    return [out[k] for k in sorted(out)]


def _epoch(v):
    try:
        s = str(v).strip().replace("Z", "+00:00")
        d = dt.datetime.fromisoformat(s)
        if d.tzinfo is None:
            d = d.replace(tzinfo=UTC)
        return int(d.timestamp())
    except (TypeError, ValueError):
        return None


def _open_store(root):
    p = Path(root) / STORE
    p.parent.mkdir(parents=True, exist_ok=True)
    cx = sqlite3.connect(str(p), timeout=5.0)
    cx.execute("""CREATE TABLE IF NOT EXISTS ind(strategy TEXT NOT NULL, exec_id INTEGER NOT NULL, position_id INTEGER, market TEXT, tf TEXT, side TEXT, at TEXT,
                  signal_start INTEGER, ok INTEGER NOT NULL DEFAULT 0, tries INTEGER NOT NULL DEFAULT 0, numbers TEXT, err TEXT, updated_at INTEGER, PRIMARY KEY(strategy, exec_id))""")
    return cx


def _pending(root, cx):
    """New executions of the coin MA ledger that have no finished row yet (oldest first)."""
    done = {(r[0], r[1]) for r in cx.execute("SELECT strategy, exec_id FROM ind WHERE ok=1 OR tries>=?", (MAX_TRIES,))}
    out = []
    for strategy, rel in SOURCES:
        path = Path(root) / rel
        if not path.is_file():
            continue
        try:
            with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=3)) as c:
                c.row_factory = sqlite3.Row
                pos = {r["id"]: dict(r) for r in c.execute("SELECT id, ref_at FROM positions")}
                for r in c.execute("SELECT id, position_id, tf, market, at, side FROM executions ORDER BY id DESC LIMIT 400"):
                    if (strategy, r["id"]) in done:
                        continue
                    ref = (pos.get(r["position_id"]) or {}).get("ref_at")
                    out.append({"strategy": strategy, "exec_id": r["id"], "position_id": r["position_id"], "market": r["market"], "tf": r["tf"], "side": r["side"], "at": r["at"], "ref_at": ref})
        except sqlite3.Error:
            continue
    out.sort(key=lambda x: (str(x["at"]), x["exec_id"]))
    return out


def step(root, get=_get, limit=PER_PASS):
    """One pass: compute the numbers of up to `limit` new executions. Returns the number of rows finished."""
    done = 0
    with closing(_open_store(root)) as cx:
        for e in _pending(root, cx)[:limit]:
            tf = str(e["tf"] or "")
            start = _epoch(e["ref_at"]) if e["side"] == "BUY" else None
            if start is None:
                # a SELL has no signal bar of its own: the bar the sale happened in
                at = _epoch(e["at"])
                start = (at // FRAME_S.get(tf, 1800) * FRAME_S.get(tf, 1800)) if at else None
            numbers, err = "", ""
            ok = 0
            try:
                if tf not in FRAME_S or start is None or not str(e["market"]).startswith("KRW-"):
                    err = "UNSUPPORTED_FRAME_OR_MARKET"
                else:
                    bars = fetch_bars(e["market"], tf, start, get)
                    d = compute(bars)
                    if d and d.get("signal_bar_start") == int(start):
                        numbers, ok = json.dumps(d, ensure_ascii=False), 1
                    else:
                        err = "SIGNAL_BAR_NOT_FOUND"
            except Exception as exc:
                err = type(exc).__name__ + ": " + str(exc)[:80]
            tries = (cx.execute("SELECT tries FROM ind WHERE strategy=? AND exec_id=?", (e["strategy"], e["exec_id"])).fetchone() or [0])[0] + 1
            if err == "UNSUPPORTED_FRAME_OR_MARKET":
                tries = MAX_TRIES
            cx.execute("INSERT OR REPLACE INTO ind(strategy,exec_id,position_id,market,tf,side,at,signal_start,ok,tries,numbers,err,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                       (e["strategy"], e["exec_id"], e["position_id"], e["market"], tf, e["side"], str(e["at"]), start, ok, tries, numbers, err, int(time.time())))
            cx.commit()
            done += 1
            time.sleep(0.2)
    return done


def basis_text(root, strategy, exec_id):
    """The stored numbers of one execution as one line ('' when not recorded)."""
    p = Path(root) / STORE
    if not p.is_file():
        return ""
    try:
        with closing(sqlite3.connect(p.resolve().as_uri() + "?mode=ro", uri=True, timeout=3)) as c:
            r = c.execute("SELECT numbers FROM ind WHERE strategy=? AND exec_id=? AND ok=1", (strategy, int(exec_id))).fetchone()
        return text(json.loads(r[0])) if r and r[0] else ""
    except (sqlite3.Error, ValueError, TypeError):
        return ""


def _status(root, **kw):
    try:
        p = Path(root) / STATUS
        p.parent.mkdir(parents=True, exist_ok=True)
        kw["at"] = int(time.time())
        tmp = str(p) + ".tmp"
        Path(tmp).write_text(json.dumps(kw, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, p)
    except OSError:
        pass


def _loop(root):
    last_err = ""
    while not _STATE["stop"]:
        try:
            n = step(root)
            last_err = ""
            _status(root, alive=True, last_pass_rows=n, error="")
        except Exception as exc:
            last_err = type(exc).__name__ + ": " + str(exc)[:100]
            _status(root, alive=True, error=last_err)
        for _ in range(int(POLL_S)):
            if _STATE["stop"]:
                return
            time.sleep(1.0)


def start(root):
    t = _STATE.get("thread")
    if t is not None and t.is_alive():
        return
    _STATE["stop"] = False
    t = threading.Thread(target=_loop, args=(root,), name="buy-indicators", daemon=True)
    _STATE["thread"] = t
    t.start()
