"""0.6.9 (owner 2026-11-28 "코인 다른 전략 및 프로그램 오류 수정"): the coin order-book path did a SQLite write transaction per book message for symbols nobody holds.

Evidence (device export 2026-11-28, `UPBIT_WS_BOOK_BACKLOG` 4,088 rows, `UPBIT_WS_BOOK_PROFILE_V0370`): about 2.3 million book messages received, 132,000 processed, a book waits 3-4 seconds before it is processed (`proc_avg_ms` 140, `proc_max_ms` 10,994).
The profile of 25 books: `coin_partial_entry_v094.book` 6.7 s, `reference_1118_runtime.book_coin` 3.1 s, vendor `process_book` 2.7 s, `ma_v067_coin_runtime.book` 0.9 s. Three overlay layers open a connection and `BEGIN IMMEDIATE` (a WRITE lock on a 500 MB database) for EVERY book
of EVERY market, although they only act on a market that has an open position (top-up of a just-bought position, the NL1118 take-profit / stop of a held position, the MA exits).
Fix: those three layers first ask a tiny cache - the markets that have an OPEN position of this ledger, re-read at most every 0.5 s - and skip the write transaction when the book is of a market nobody holds. A position opened a moment ago is seen within 0.5 s
(its first exit decision and the 15 s / 30 s top-up window are far longer; and every book that filled something clears the cache, so a position opened by a fill is seen at the very next book); when the cache cannot be read the layers work exactly as before. No order, fill, price or rule changes.
"""
from __future__ import annotations

import collections
import threading
import time

VERSION = "COIN_BOOK_GATE_V0690"
TTL_SECONDS = 5.0
_LOCK = threading.Lock()
_CLOSED_ORDER_STATUSES = ("BOUGHT", "EXPIRED", "CANCELED", "CANCELLED", "REJECTED", "FILLED")


def _parse_entry_ts(raw):
    if not raw:
        return 0.0
    try:
        import datetime as _dt
        d = _dt.datetime.fromisoformat(str(raw))
        return d.timestamp()
    except Exception:
        return 0.0


def _refresh_state(ledger, stamp, clock=time.monotonic):
    try:
        with ledger.connect() as c:
            pos_rows = c.execute("SELECT market, entry_at FROM positions WHERE status='OPEN' AND qty!='0'").fetchall()
            open_set = set()
            recent_map = {}
            for r in pos_rows:
                mkt = str(r[0])
                open_set.add(mkt)
                ts = _parse_entry_ts(r[1])
                if ts > recent_map.get(mkt, 0.0):
                    recent_map[mkt] = ts
            pend_set = set()
            try:
                ph = ",".join("?" for _ in _CLOSED_ORDER_STATUSES)
                ord_rows = c.execute(f"SELECT DISTINCT market FROM orders WHERE status IS NULL OR UPPER(status) NOT IN ({ph})", _CLOSED_ORDER_STATUSES).fetchall()
                pend_set = {str(r[0]) for r in ord_rows}
            except Exception:
                pend_set = None
        open_fs = frozenset(open_set)
        active_fs = frozenset(open_set | pend_set) if pend_set is not None else None
    except Exception:
        return None
    # Stamp at completion so slow G:/network SQLite opens do not immediately expire TTL on the next frame.
    done = clock()
    state = (done, open_fs, active_fs, recent_map)
    try:
        with _LOCK:
            ledger._v0690_open_symbols = (done, open_fs)
            ledger._v0690_state = state
    except Exception:
        pass
    return state


# 0.3.35 (GEM R-2): the Upbit book thread no longer reads the ledger. On 2026-12-19 09:37 25 books took 2,874 ms inside this read.
# A refresh is asked for and done by ARTITRADE_V0335_BOOK_GATE_REFRESH; meanwhile the book thread uses
#   - the previous lists when they only aged past the TTL (every fill / candidate record invalidates, so the lists are still exact), or
#   - None when they were invalidated (callers then do the full work - fail open, exactly the behaviour before 0.6.9: nothing is skipped).
# Tests and replays that pass `now` keep the direct read.
ASYNC_REFRESH = True
_REQ = collections.deque()
_PENDING = set()
_WORKER = {"thread": None, "done": 0, "errors": 0}


def _refresh_loop(poll=0.05):
    while True:
        try:
            ledger = _REQ.popleft()
        except IndexError:
            time.sleep(poll)
            continue
        _PENDING.discard(id(ledger))
        try:
            _refresh_state(ledger, time.monotonic())
            _WORKER["done"] += 1
        except Exception:
            _WORKER["errors"] += 1


def _ask_refresh(ledger):
    if id(ledger) in _PENDING:
        return
    _PENDING.add(id(ledger))
    _REQ.append(ledger)
    if _WORKER["thread"] is None:
        with _LOCK:
            if _WORKER["thread"] is None:
                t = threading.Thread(target=_refresh_loop, name="ARTITRADE_V0335_BOOK_GATE_REFRESH", daemon=True)
                _WORKER["thread"] = t
                t.start()


def stats():
    return {"async": ASYNC_REFRESH, "refreshed": _WORKER["done"], "errors": _WORKER["errors"], "waiting": len(_REQ)}


def _get_state(ledger, now=None):
    clock = time.monotonic if now is None else now
    stamp = clock()
    st = getattr(ledger, "_v0690_state", None)
    if st is not None and 0.0 <= stamp - st[0] < TTL_SECONDS:
        return st
    if ASYNC_REFRESH and now is None:
        _ask_refresh(ledger)
        return st                                   # aged lists, or None after invalidate()
    return _refresh_state(ledger, stamp, clock=clock)


def open_symbols(ledger, now=None):
    """frozenset of markets with an OPEN position in this ledger, or None when it cannot be told (callers then do the full work)."""
    clock = time.monotonic if now is None else now
    stamp = clock()
    cache = getattr(ledger, "_v0690_open_symbols", None)
    if cache is not None and 0.0 <= stamp - cache[0] < TTL_SECONDS:
        return cache[1]
    st = _get_state(ledger, now)
    return None if st is None else st[1]


def active_symbols(ledger, now=None):
    """frozenset of markets with an OPEN position OR active pending order in this ledger, or None if unknown."""
    st = _get_state(ledger, now)
    return None if st is None else st[2]


def invalidate(ledger):
    """A book was processed or an order was recorded: read the active lists again at the next book."""
    try:
        ledger._v0690_open_symbols = None
        ledger._v0690_state = None
    except Exception:
        pass


def nobody_holds(ledger, symbol):
    """True only when it is certain that this ledger has no open position in `symbol`."""
    symbols = open_symbols(ledger)
    return symbols is not None and str(symbol) not in symbols


def nobody_active(ledger, symbol):
    """True only when it is certain that this ledger has NEITHER an open position NOR a pending order in `symbol`."""
    symbols = active_symbols(ledger)
    return symbols is not None and str(symbol) not in symbols


def has_recent_open(ledger, symbol, now_ts, window=35.0):
    """True when `symbol` has an OPEN position opened within `window` seconds (or when state cannot be read — fail open)."""
    st = _get_state(ledger)
    if st is None:
        return True
    ts = st[3].get(str(symbol))
    if ts is None:
        return False
    if ts <= 0.0:
        return True
    return 0.0 <= (float(now_ts) - ts) <= float(window)
