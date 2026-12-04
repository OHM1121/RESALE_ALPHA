"""1.0.4 (#228): the market score at the BUY and at the SELL of every trade, recorded in the ledger (owner 12-04).

Until 1.0.3 only stock BUYs carried a score (`entry_ctx.market_score`, "last recorded before the buy"); no SELL carried one, coin BUYs only after a
backfill, and the market-score table averaged how far HELD positions moved while a band was active - not how a trade that was BOUGHT in a band ended.

The market score is journalled permanently in `market_research_v033.sqlite3` (`score_events`: stock since 11-18, coin since 11-17; never deleted). This module
joins that journal to every trade row the app shows:
* `buy_score`  = the last score at or before the position's BUY time,
* `sell_score` = the last score at or before the SELL fill (SELL rows only),
* `*_score_age_s` = how old that score was (a value older than 1 h is not used: after-hours gaps stay empty, never guessed).
Every stamped row is also written once into `trade_scores_v104` (same database), so the record survives any later change of the display code.
The by-band statistics (market tab, analysis tab) are computed from these rows: a trade bought at -100 that ended +3 % counts +3 % for the -100~-81 band.
The old per-band holding cohort (`cohort_segments` / `cohort_positions`) is deleted once (owner: "지금까지 축적된 기존 자료는 폐기").
"""
from __future__ import annotations

import bisect
import datetime as dt
import sqlite3
import threading
import time
from pathlib import Path

VERSION = "TRADE_SCORE_V104"
KST = dt.timezone(dt.timedelta(hours=9))
DB_NAME = "market_research_v033.sqlite3"
MAX_AGE_S = 3600
RELOAD_S = 120.0
PURGE_MARK = "COHORT_DISCARDED_V104"

_LOCK = threading.Lock()
_CACHE = {}          # (root, market) -> (loaded_at, [ts], [score])
_SEEN = {}           # root -> set of stored keys
_STATE = {"stamped": 0, "stored": 0, "errors": 0, "purged": False, "last_flush": 0.0}
_PENDING = []
PENDING_MAX = 30000


def market_of(row):
    code = str((row or {}).get("code") or (row or {}).get("market") or "").upper()
    return "coin" if code.startswith(("KRW-", "BTC-", "USDT-")) else "stock"


def to_epoch(value):
    """KST 'YYYYmmddHHMMSS', ISO text (naive = KST), epoch seconds or milliseconds -> epoch seconds, else None."""
    try:
        if value is None or value == "":
            return None
        if isinstance(value, (int, float)):
            v = float(value)
            return v / 1000.0 if v > 1e11 else v
        s = str(value).strip()
        if s.isdigit() and len(s) == 14:
            return dt.datetime.strptime(s, "%Y%m%d%H%M%S").replace(tzinfo=KST).timestamp()
        if s.isdigit():
            v = float(s)
            return v / 1000.0 if v > 1e11 else v
        t = dt.datetime.fromisoformat(s.replace("Z", "+00:00"))
        return (t if t.tzinfo is not None else t.replace(tzinfo=KST)).timestamp()
    except (ValueError, TypeError, OverflowError):
        return None


def _conn(root):
    c = sqlite3.connect(str(Path(root) / DB_NAME), timeout=3)
    c.execute("PRAGMA busy_timeout=3000")
    return c


def _load(root, market, now=None):
    now = time.time() if now is None else now
    key = (str(root), market)
    hit = _CACHE.get(key)
    if hit is not None and now - hit[0] < RELOAD_S:
        return hit
    try:
        with _conn(root) as c:
            rows = c.execute("SELECT ts,score FROM score_events WHERE market=? ORDER BY ts", (market,)).fetchall()
    except sqlite3.Error:
        rows = []
    hit = (now, [int(r[0]) for r in rows], [float(r[1]) for r in rows])
    _CACHE[key] = hit
    return hit


def score_at(root, market, epoch, max_age=MAX_AGE_S, now=None):
    """(score, age_seconds) of the last journal entry at or before `epoch`; (None, None) when there is none or it is older than `max_age`."""
    if epoch is None:
        return None, None
    _, ts, score = _load(root, market, now)
    i = bisect.bisect_right(ts, int(epoch)) - 1
    if i < 0:
        return None, None
    age = int(epoch) - ts[i]
    if age > max_age:
        return None, age
    return score[i], age


def stamp(root, row, now=None):
    """Add buy_score / sell_score (+ ages) to one execution row. Never raises; leaves existing values alone."""
    try:
        if not isinstance(row, dict) or root is None:
            return row
        market = market_of(row)
        side = str(row.get("side") or "").upper()
        if row.get("buy_score") in (None, ""):
            s, age = score_at(root, market, to_epoch(row.get("entry_at")), now=now) if side != "BUY" else score_at(root, market, to_epoch(row.get("at") or row.get("ts")), now=now)
            if s is not None:
                row["buy_score"] = round(s, 2)
                row["buy_score_age_s"] = age
        if side == "SELL" and row.get("sell_score") in (None, ""):
            s, age = score_at(root, market, to_epoch(row.get("at") or row.get("ts") or row.get("time")), now=now)
            if s is not None:
                row["sell_score"] = round(s, 2)
                row["sell_score_age_s"] = age
        _STATE["stamped"] += 1
        if len(_PENDING) < PENDING_MAX and (row.get("buy_score") not in (None, "") or row.get("sell_score") not in (None, "")):
            _PENDING.append(row)
    except Exception:
        _STATE["errors"] += 1
    return row


def stamp_position(root, row, now=None):
    """Holding card: the market score at the moment the position was bought (`entry_ts` stock / `entry_at` coin). Never raises."""
    try:
        if isinstance(row, dict) and root is not None and row.get("buy_score") in (None, ""):
            s, age = score_at(root, market_of(row), to_epoch(row.get("entry_ts") or row.get("entry_at") or row.get("buy_at")), now=now)
            if s is not None:
                row["buy_score"] = round(s, 2)
                row["buy_score_age_s"] = age
    except Exception:
        _STATE["errors"] += 1
    return row


def flush(root, every=30.0, now=None):
    """Called from the UI refresh path: purge the old cohort once, then store the rows stamped since the last call (at most every `every` seconds)."""
    now = time.time() if now is None else now
    if root is None or now - _STATE["last_flush"] < every:
        return 0
    _STATE["last_flush"] = now
    purge_old_cohorts(root)
    rows = _PENDING[:]
    del _PENDING[:len(rows)]
    return record(root, rows)


def ensure_table(c):
    c.execute("""CREATE TABLE IF NOT EXISTS trade_scores_v104(
        row_key TEXT PRIMARY KEY, market TEXT NOT NULL, code TEXT, strategy TEXT, frame TEXT, position_id TEXT, side TEXT,
        entry_at TEXT, buy_score REAL, buy_score_age_s INTEGER, exit_at TEXT, sell_score REAL, sell_score_age_s INTEGER,
        price REAL, qty REAL, net_profit REAL, recorded_at TEXT NOT NULL)""")
    c.execute("CREATE TABLE IF NOT EXISTS schema_marks_v104(name TEXT PRIMARY KEY, at TEXT NOT NULL)")


def purge_old_cohorts(root):
    """Once: the old holding-cohort statistics are discarded. The score journal (`score_events`) and the observation clock are untouched."""
    if _STATE["purged"]:
        return False
    try:
        with _conn(root) as c:
            ensure_table(c)
            if c.execute("SELECT 1 FROM schema_marks_v104 WHERE name=?", (PURGE_MARK,)).fetchone():
                _STATE["purged"] = True
                return False
            for table in ("cohort_positions", "cohort_segments"):
                try:
                    c.execute("DELETE FROM " + table)
                except sqlite3.Error:
                    pass
            c.execute("INSERT OR IGNORE INTO schema_marks_v104 VALUES(?,?)", (PURGE_MARK, dt.datetime.now(KST).isoformat(timespec="seconds")))
        _STATE["purged"] = True
        return True
    except sqlite3.Error:
        _STATE["errors"] += 1
        return False


def record(root, rows, now=None):
    """Store every stamped row once (SELL rows with a score; BUY rows with a buy score). Returns how many were new."""
    if root is None:
        return 0
    seen = _SEEN.setdefault(str(root), set())
    fresh = []
    for r in rows or ():
        try:
            if not isinstance(r, dict):
                continue
            if r.get("buy_score") in (None, "") and r.get("sell_score") in (None, ""):
                continue
            market = market_of(r)
            key = "|".join(str(x) for x in (market, r.get("strategy") or r.get("tf") or "", r.get("position_uid") or r.get("position_id") or "", r.get("id") or r.get("ts") or r.get("at") or "", r.get("side") or ""))
            if key in seen:
                continue
            seen.add(key)
            fresh.append((key, market, str(r.get("code") or r.get("market") or ""), str(r.get("strategy") or ""), str(r.get("tf") or ""),
                          str(r.get("position_uid") or r.get("position_id") or ""), str(r.get("side") or "").upper(), str(r.get("entry_at") or ""),
                          r.get("buy_score"), r.get("buy_score_age_s"), str(r.get("at") or r.get("ts") or ""), r.get("sell_score"), r.get("sell_score_age_s"),
                          _num(r.get("price")), _num(r.get("qty")), _num(r.get("net_profit")), dt.datetime.now(KST).isoformat(timespec="seconds")))
        except Exception:
            _STATE["errors"] += 1
    if not fresh:
        return 0
    try:
        with _conn(root) as c:
            ensure_table(c)
            c.executemany("INSERT OR IGNORE INTO trade_scores_v104 VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", fresh)
        _STATE["stored"] += len(fresh)
    except sqlite3.Error:
        _STATE["errors"] += 1
        for item in fresh:
            seen.discard(item[0])
        return 0
    return len(fresh)


def _num(v):
    try:
        x = float(v)
        return x if x == x and abs(x) != float("inf") else None
    except (TypeError, ValueError):
        return None
