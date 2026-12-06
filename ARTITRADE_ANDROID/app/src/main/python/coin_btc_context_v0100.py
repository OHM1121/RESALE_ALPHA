"""0.10.0 (#223): BTC context for the coin reference-bar strategy.

(1) Owner rule: a coin reference bar is NOT accepted when BTC (same time frame) is overbought in the bar BEFORE, AT or AFTER the reference bar
    (-1 .. +1 bars). "Overbought" is NOT defined by the owner; ASSUMPTION (recorded in Issue #223): Wilder RSI(20) >= 70 on completed BTC bars
    (the same RSI(20) the app uses for MarketTrend). The bar +1 can only be judged once it has completed: at registration (reference bar just closed)
    it does not exist yet, so -1 and 0 are checked then, and the pending order is checked AGAIN at its fill when bar +1 has completed.
    Unknown BTC data never blocks (counted).
(2) BTC relation label shown next to the coin name in holdings and fills.
    1.3.1 (#257): the label is the CORRELATION of the coin's bar-to-bar returns with BTC's over the bars both have (FOLLOW >= 0.40, OPPOSITE <= -0.20, else UNRELATED),
    stored per coin and frame in coin_btc_follow_v0100.sqlite3 (table btc_corr), the label of a coin uses its longest frame with >= 30 shared returns (day, 60m, 30m, 5m).
    The 0.10.0 rule (a coin had to move >= 3 x BTC inside a single BTC bar of >= 2 %) labelled all 58 coins of a 2-year study UNRELATED (1,606 UNRELATED, 14 FOLLOW, 1 OPPOSITE
    observations) although 92 % of the coin-hours moved in BTC's direction when BTC moved >= 1 %; `classify` / `record` / `majority` / `labels` stay as the legacy record and no longer decide the label.
No order is created or changed except the cancellation of a still-unfilled reference-bar PAPER order that fails rule (1).
"""
from __future__ import annotations

import sqlite3
import threading
from contextlib import closing
import time
from datetime import timedelta
from decimal import Decimal
from pathlib import Path

BTC = "KRW-BTC"
RSI_OVERBOUGHT = 70.0
SURGE_PCT = 2.0
FOLLOW_MULTIPLE = 3.0
MIN_OBS = 3
CORR_FOLLOW = 0.40
CORR_OPPOSITE = -0.20
MIN_SHARED = 30
FRAME_PREFERENCE = ("day", "60m", "30m", "5m")
FRAME_TEXT = {"day": "일", "60m": "60분", "30m": "30분", "5m": "5분"}
DB_NAME = "coin_btc_follow_v0100.sqlite3"
REASON = "BTC_OVERBOUGHT_NEAR_REFERENCE_NO_BUY_V0100"
LABELS = {"FOLLOW": "BTC추종", "OPPOSITE": "BTC반대", "UNRELATED": "BTC무관"}
_INSTALLED = False
_STATE = {"runner": None, "btc": {}, "seen": set(), "db_root": None, "unknown": 0, "blocked": 0, "observed": 0}
_LOCK = threading.RLock()


# ---------------------------------------------------------------- pure rules
def rsi20(closes):
    import market_trend_v043 as mt
    return mt.rsi20(closes)


def overbought_near(btc_bars, ref_start, threshold=RSI_OVERBOUGHT):
    """(True|False|None, detail). btc_bars: ascending completed bars with 'start' and 'close'. None = cannot be judged (reference bar not found / no RSI)."""
    index = next((i for i, b in enumerate(btc_bars) if b["start"] == ref_start), None)
    if index is None:
        return None, "REFERENCE_BAR_NOT_IN_BTC_WINDOW"
    judged = 0
    for offset in (-1, 0, 1):
        j = index + offset
        if j < 0 or j >= len(btc_bars):
            continue                                   # bar +1 not completed yet: judged later
        value = rsi20([float(b["close"]) for b in btc_bars[:j + 1]])
        if value is None:
            continue
        judged += 1
        if value >= threshold:
            return True, "BTC RSI20 %.1f >= %.0f at bar %+d" % (value, threshold, offset)
    return (False, "NOT_OVERBOUGHT") if judged else (None, "NO_RSI_AVAILABLE")


def classify(btc_change_pct, coin_change_pct):
    """None when BTC did not surge / plunge in this bar, else FOLLOW | OPPOSITE | UNRELATED."""
    if btc_change_pct is None or coin_change_pct is None or abs(btc_change_pct) < SURGE_PCT:
        return None
    if abs(coin_change_pct) < FOLLOW_MULTIPLE * abs(btc_change_pct):
        return "UNRELATED"
    return "FOLLOW" if (coin_change_pct > 0) == (btc_change_pct > 0) else "OPPOSITE"


def changes(bars):
    """{start: change_pct} close-to-close for ascending completed bars."""
    out = {}
    for prev, cur in zip(bars, bars[1:]):
        p = Decimal(str(prev["close"]))
        if p > 0:
            out[cur["start"]] = float((Decimal(str(cur["close"])) / p - 1) * 100)
    return out


def majority(counts):
    """counts: {'FOLLOW': n, 'OPPOSITE': n, 'UNRELATED': n} -> (label|None, n). A tie or fewer than MIN_OBS observations has no label."""
    total = sum(counts.get(k, 0) for k in LABELS)
    if total < MIN_OBS:
        return None, total
    ranked = sorted(((counts.get(k, 0), k) for k in LABELS), reverse=True)
    if ranked[0][0] == ranked[1][0]:
        return None, total
    return ranked[0][1], total


def corr_stats(btc_changes, coin_changes):
    """(n, correlation, beta) of the coin's bar returns against BTC's over the bars both have; None when fewer than MIN_SHARED or a flat series."""
    xs, ys = [], []
    for start, b in btc_changes.items():
        c = coin_changes.get(start)
        if c is not None and b is not None:
            xs.append(float(b)); ys.append(float(c))
    n = len(xs)
    if n < MIN_SHARED:
        return None
    mx, my = sum(xs) / n, sum(ys) / n
    sxx = sum((x - mx) ** 2 for x in xs)
    syy = sum((y - my) ** 2 for y in ys)
    if sxx <= 0 or syy <= 0:
        return None
    sxy = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    return n, sxy / (sxx * syy) ** 0.5, sxy / sxx


def corr_label(corr):
    """FOLLOW | OPPOSITE | UNRELATED for a correlation; None without one."""
    if corr is None:
        return None
    if corr >= CORR_FOLLOW:
        return "FOLLOW"
    if corr <= CORR_OPPOSITE:
        return "OPPOSITE"
    return "UNRELATED"


# ---------------------------------------------------------------- store
def store_dir(any_coin_ledger_path):
    """The record lives next to the reference ledger (coin/base), whichever coin ledger asks (reference, MA, MarketTrend)."""
    return Path(any_coin_ledger_path).parent.parent / "base"


def _db(root):
    path = Path(root) / DB_NAME
    c = sqlite3.connect(path, timeout=4)
    c.execute("PRAGMA journal_mode=WAL")
    c.execute("""CREATE TABLE IF NOT EXISTS btc_follow(
        market TEXT NOT NULL, frame TEXT NOT NULL, bar_start TEXT NOT NULL,
        btc_change_pct REAL NOT NULL, coin_change_pct REAL NOT NULL, verdict TEXT NOT NULL,
        recorded_at REAL NOT NULL, PRIMARY KEY(market,frame,bar_start))""")
    return c


def record(root, market, frame, btc_changes, coin_changes):
    """Insert every surge bar of the shared window (idempotent). Returns the number of NEW rows."""
    rows = []
    for start, btc_pct in btc_changes.items():
        coin_pct = coin_changes.get(start)
        verdict = classify(btc_pct, coin_pct)
        if verdict:
            rows.append((market, frame, start.isoformat(), btc_pct, coin_pct, verdict, time.time()))
    if not rows:
        return 0
    with _LOCK, closing(_db(root)) as c:
        before = c.total_changes
        c.executemany("INSERT OR IGNORE INTO btc_follow VALUES(?,?,?,?,?,?,?)", rows)
        c.commit()
        return c.total_changes - before


def _db_corr(c):
    c.execute("""CREATE TABLE IF NOT EXISTS btc_corr(
        market TEXT NOT NULL, frame TEXT NOT NULL, n INTEGER NOT NULL, corr REAL NOT NULL, beta REAL NOT NULL,
        updated_at REAL NOT NULL, PRIMARY KEY(market,frame))""")


def record_corr(root, market, frame, btc_changes, coin_changes):
    """Store the newest correlation of this coin on this frame (replaces the previous row). Returns 1 when a row was written."""
    stats = corr_stats(btc_changes, coin_changes)
    if stats is None:
        return 0
    n, corr, beta = stats
    with _LOCK, closing(_db(root)) as c:
        _db_corr(c)
        c.execute("INSERT OR REPLACE INTO btc_corr VALUES(?,?,?,?,?,?)", (market, frame, n, corr, beta, time.time()))
        c.commit()
    return 1


def corr_labels(root):
    """{market: (label, n, corr, beta, frame)} using, per coin, the longest frame (FRAME_PREFERENCE) that has a stored correlation."""
    path = Path(root) / DB_NAME
    if not path.is_file():
        return {}
    rows = {}
    try:
        with closing(sqlite3.connect("file:%s?mode=ro" % path, uri=True, timeout=3)) as c:
            for market, frame, n, corr, beta in c.execute("SELECT market,frame,n,corr,beta FROM btc_corr"):
                rows.setdefault(market, {})[frame] = (int(n), float(corr), float(beta))
    except sqlite3.Error:
        return {}
    out = {}
    for market, frames in rows.items():
        for frame in FRAME_PREFERENCE:
            if frame in frames:
                n, corr, beta = frames[frame]
                out[market] = (corr_label(corr), n, corr, beta, frame)
                break
    return out


def labels(root):
    """LEGACY (0.10.0 surge-bar record): {market: (label|None, n, counts)}; since 1.3.1 the screen uses corr_labels."""
    path = Path(root) / DB_NAME
    if not path.is_file():
        return {}
    out = {}
    try:
        with closing(sqlite3.connect("file:%s?mode=ro" % path, uri=True, timeout=3)) as c:
            for market, verdict, n in c.execute("SELECT market,verdict,COUNT(*) FROM btc_follow GROUP BY market,verdict"):
                out.setdefault(market, {})[verdict] = int(n)
    except sqlite3.Error:
        return {}
    return {m: majority(counts) + (counts,) for m, counts in out.items()}


def tag(label_info):
    """'BTC추종 0.71 (60분)' for the screen: the label word first (the Java screens read it), then the correlation and its frame. '' when there is no label."""
    if not label_info:
        return ""
    label, n, corr, beta, frame = label_info
    if not label:
        return ""
    return "%s %.2f (%s)" % (LABELS[label], corr, FRAME_TEXT.get(frame, frame))


def attach(rows, root):
    """Add `btc_follow` (and its n) to coin rows that have a market code. Display only."""
    info = corr_labels(root)
    if not info:
        return rows
    for row in rows or []:
        code = str(row.get("code") or row.get("market") or row.get("symbol") or "")
        text = tag(info.get(code))
        if text:
            row["btc_follow"] = text
    return rows


# ---------------------------------------------------------------- BTC window (cached per frame and bar bucket)
def btc_bars(frame, now):
    runner = _STATE["runner"]
    if runner is None:
        return []
    import d_upbit
    bucket = int(now.timestamp()) // d_upbit.SECONDS[frame]
    key = (frame, bucket)
    with _LOCK:
        cached = _STATE["btc"].get(frame)
        if cached and cached[0] == bucket:
            return cached[1]
    try:
        client = runner.scan_client
        data = (client.reference_window_candles(BTC, frame, now) if hasattr(client, "reference_window_candles")
                else client.candles(BTC, frame, 200))
        from datetime import timezone
        bars = d_upbit.point_in_time_bars(data, frame, now.astimezone(timezone.utc))
    except Exception:
        return cached[1] if cached else []
    with _LOCK:
        _STATE["btc"][frame] = (bucket, bars)
    return bars


def cached_btc_bars(frame):
    with _LOCK:
        cached = _STATE["btc"].get(frame)
    return cached[1] if cached else []


# ---------------------------------------------------------------- install
def install():
    global _INSTALLED
    if _INSTALLED:
        return
    import d_upbit
    native_scan = d_upbit.UpbitPaperRunner._scan_current
    native_ref = d_upbit.ref_features
    native_buy = d_upbit.CoinLedger._buy

    def scan_current(self, now):
        _STATE["runner"] = self
        ledger_path = getattr(getattr(self, "ledger", None), "path", None)
        if ledger_path:
            _STATE["db_root"] = store_dir(ledger_path)
        return native_scan(self, now)

    def ref_features(closed_bars, frame, market, tick, at=None, accumulate_top=None, allow_strong_bear=False):
        record_ = native_ref(closed_bars, frame, market, tick, at, accumulate_top=accumulate_top,
                             allow_strong_bear=allow_strong_bear)
        try:
            if market != BTC and at is not None and closed_bars:
                observe(closed_bars, frame, market, at)
            if record_ is None or allow_strong_bear or market == BTC:
                return record_
            ref_start = _ref_start(record_)
            bars = btc_bars(frame, at) if at is not None else []
            verdict, detail = overbought_near(bars, ref_start) if bars and ref_start else (None, "NO_BTC_BARS")
            if verdict is True:
                _STATE["blocked"] += 1
                return None
            if verdict is None:
                _STATE["unknown"] += 1
        except Exception:
            _STATE["unknown"] += 1
        return record_

    def buy(self, c, order, book, seen, amount_available):
        try:
            frame, market = order["tf"], order["market"]
            if market != BTC:
                bars = cached_btc_bars(frame)
                from datetime import datetime
                ref_start = datetime.fromisoformat(str(order["ref_at"]))
                if bars and overbought_near(bars, ref_start)[0] is True:
                    changed = c.execute("UPDATE orders SET status='CANCELLED' WHERE id=? AND status='PENDING'", (order["id"],))
                    if changed.rowcount:
                        cid = c.execute("SELECT id FROM candidates WHERE tf=? AND market=? AND ref_at=?",
                                        (frame, market, order["ref_at"])).fetchone()
                        if cid:
                            self._decision(c, cid["id"], frame, market, datetime.fromisoformat(seen), "BTC_OVERBOUGHT", REASON)
                    _STATE["blocked"] += 1
                    return 0
        except Exception:
            pass
        return native_buy(self, c, order, book, seen, amount_available)

    scan_current._v0100 = ref_features._v0100 = buy._v0100 = True
    d_upbit.UpbitPaperRunner._scan_current = scan_current
    d_upbit.ref_features = ref_features
    d_upbit.CoinLedger._buy = buy
    _INSTALLED = True


def _ref_start(record_):
    from datetime import datetime
    try:
        return datetime.fromisoformat(str(record_["ref_at"]))
    except (KeyError, TypeError, ValueError):
        return None


def observe(closed_bars, frame, market, now):
    """Store the BTC correlation of this coin on this frame from the window shared by BTC and the coin (once per coin / frame / newest bar)."""
    key = (market, frame, closed_bars[-1]["start"])
    if key in _STATE["seen"]:
        return 0
    if len(_STATE["seen"]) > 20000:
        _STATE["seen"].clear()
    _STATE["seen"].add(key)
    bars = btc_bars(frame, now)
    root = _STATE["db_root"]
    if not bars or root is None:
        return 0
    added = record_corr(root, market, frame, changes(bars), changes(closed_bars))
    _STATE["observed"] += added
    return added
