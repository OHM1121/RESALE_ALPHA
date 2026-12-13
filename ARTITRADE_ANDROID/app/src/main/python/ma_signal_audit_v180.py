"""1.8.1 (owner 2026-12-13: "make the coin MA buy-wait and then buy normally"): the audit that makes a missed MA signal visible within the hour.

Every 30 minutes the base MA entry rule (`ma_v067_policy.prewatch_upward_alignment`, the same function the engine uses) is replayed on the closed Upbit 30m / 60m candles of the 50 most traded coins
for the last 3 hours. Each signal bar is then looked up in the decision journal: EVALUATED (the engine wrote a rule / gate decision for that coin, frame and bar end) or NOT EVALUATED (no row, or only the
watchdog placeholder 'NOT_RECORDED' / 'NO_FRESH_OBSERVED_TICK'). Evidence only - nothing here orders; the coin MA screen shows the two numbers, the status file lists the missed bars.
"""
from __future__ import annotations
import datetime as dt
import json
import os
import sqlite3
import threading
import time
import urllib.request
from contextlib import closing
from pathlib import Path

UTC = dt.timezone.utc
STATUS = "coin/ma/ma_signal_audit.json"
FRAMES = (("30m", 30), ("60m", 60))
PLACEHOLDER = ("MA_10_TO_2_SECOND_DECISION_OUTCOME_NOT_RECORDED", "MA_NO_FRESH_OBSERVED_TICK_IN_10_TO_2_SECOND_WINDOW")
LOOKBACK_S = 3 * 3600
EVERY_S = 1800.0
_STATE = {"thread": None, "stop": False}


def _get(url, timeout=15.0):
    req = urllib.request.Request(url, headers={"User-Agent": "ARTITRADE-paper-audit/1.8.1", "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def signal_bars(closes, starts, policy):
    """Indices of the bars on which the base rule fires at the close (the engine decides in the last 10-2 s: price ~ the close)."""
    out = []
    for i in range(125, len(closes)):
        v = policy.prewatch_upward_alignment(closes[:i], closes[i], ma120_down=False)
        if v.get("kind") == "REVERSAL_UP":
            out.append(i)
    return out


def classify(decisions, symbol, frame, end_ts):
    """'EVALUATED' / 'NOT_EVALUATED' for one signal bar from the journal rows near the bar end."""
    rows = [r for r in decisions if r[0] == symbol and r[1] == frame and end_ts - 30 <= r[2] <= end_ts + 30]
    if any(r[3] not in PLACEHOLDER for r in rows):
        return "EVALUATED"
    return "NOT_EVALUATED"


def audit(root, now=None, get=_get, policy=None, universe=None):
    now = float(now or time.time())
    if policy is None:
        import ma_v067_policy as policy
    if universe is None:
        mk = [m["market"] for m in get("https://api.upbit.com/v1/market/all") if str(m.get("market", "")).startswith("KRW-")]
        tk = []
        for i in range(0, len(mk), 100):
            tk += get("https://api.upbit.com/v1/ticker?markets=" + ",".join(mk[i:i + 100]))
            time.sleep(0.17)
        universe = [t["market"] for t in sorted(tk, key=lambda t: -float(t.get("acc_trade_price_24h") or 0))[:50]]
    journal = []
    p = Path(root) / "execution_decisions_v074.sqlite3"
    if p.is_file():
        try:
            with closing(sqlite3.connect(p.resolve().as_uri() + "?mode=ro", uri=True, timeout=3)) as c:
                journal = [(r[0], r[1], float(r[2]), str(r[3])) for r in c.execute("SELECT symbol, frame, at, reason FROM decisions WHERE market='coin' AND strategy='ma' AND at>=?", (now - LOOKBACK_S - 600,))]
        except sqlite3.Error:
            journal = []
    seen, missed, evaluated = 0, [], 0
    for m in universe:
        for frame, unit in FRAMES:
            try:
                rows = get("https://api.upbit.com/v1/candles/minutes/%d?market=%s&count=200" % (unit, m))[::-1]
            except Exception:
                continue
            time.sleep(0.17)
            closes = [float(r["trade_price"]) for r in rows]
            starts = [int(dt.datetime.strptime(r["candle_date_time_utc"][:19], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=UTC).timestamp()) for r in rows]
            for i in signal_bars(closes, starts, policy):
                end = starts[i] + unit * 60
                if end > now - 20 or end < now - LOOKBACK_S:
                    continue
                seen += 1
                if classify(journal, m, frame, end) == "EVALUATED":
                    evaluated += 1
                else:
                    missed.append({"symbol": m, "frame": frame, "bar_end": end})
    return {"at": int(now), "lookback_h": LOOKBACK_S // 3600, "signals": seen, "evaluated": evaluated, "not_evaluated": len(missed), "missed": missed[:40]}


def text(a):
    if not a:
        return ""
    return "규칙상 MA 신호 봉 최근 %d시간 %d건 · 앱이 판정한 건 %d건 · 판정 못 한 건 %d건" % (a.get("lookback_h", 3), a.get("signals", 0), a.get("evaluated", 0), a.get("not_evaluated", 0))


def _write(root, a):
    try:
        p = Path(root) / STATUS
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = str(p) + ".tmp"
        Path(tmp).write_text(json.dumps(a, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, p)
    except OSError:
        pass


def last(root):
    try:
        return json.loads((Path(root) / STATUS).read_text("utf-8"))
    except (OSError, ValueError):
        return {}


def _loop(root):
    time.sleep(240.0)
    while not _STATE["stop"]:
        try:
            _write(root, audit(root))
        except Exception as exc:
            _write(root, {"at": int(time.time()), "error": type(exc).__name__ + ": " + str(exc)[:100]})
        for _ in range(int(EVERY_S)):
            if _STATE["stop"]:
                return
            time.sleep(1.0)


def start(root):
    t = _STATE.get("thread")
    if t is not None and t.is_alive():
        return
    _STATE["stop"] = False
    t = threading.Thread(target=_loop, args=(root,), name="ma-signal-audit", daemon=True)
    _STATE["thread"] = t
    t.start()
