"""1.0.5 (#229): the stock feed worker serves the frames that can still matter - held / ordered symbols first, newest frames only.

Evidence (error export 2026-12-04, `feed_health_v0450.jsonl`): in every regular session 94-98 % of the Kiwoom frames are discarded
(12-03 10:00-11:00: 2,011 processed, 69,309 discarded; feed queue 2,500-3,800 deep; 1011 ping time-outs; `V071_STOCK_WS_QUEUE_BACKPRESSURE` reconnects).
The same worker handled 8 frames/s without a queue in the 08:00 NXT hour and ~3/s in the evening: its capacity under the CPU load of ~95 Python threads
is a few frames per second, arrivals are ~21/s. The vendor queue is ONE FIFO of 4,096 frames and every frame is dropped when it is older than 3 s at the
moment the worker reaches it (a safety rule that stays). Behind a backlog of 2,500 frames EVERY frame is that old, so the worker mostly throws frames away and
the few it processes are chosen by luck: a held stock's exit price, a pending order's book, an MA / MarketTrend / supply-demand holding tick - all of them wait in
the same line as 190 stocks nobody holds.

Root fix (overlay; vendor worker, freshness rules, parsers and every strategy untouched):
1. `PriorityFeedQueue` replaces the runner's `_feed_message_queue` (same put_nowait / get / qsize / task_done): two lanes. HIGH = control frames, flush, and every frame of a
   symbol somebody HOLDS or has an order on (AT / MA / MarketTrend / supply-demand / closing bet); LOW = everything else. HIGH is served first; one LOW frame after every
   four HIGH ones (candidate / minute-bar building keeps its share, no starvation). Each lane keeps only the NEWEST frames (at least LOW 4 / HIGH 12; deeper only as far as the measured service rate can serve inside the 3 s window: rate x 2.5 / x 0.5); the oldest is dropped at once instead of waiting to be dropped by the worker; an entry older than 2.8 s is skipped at the head; a waiting order-book (0D) frame of a symbol is replaced by the newer one (prints are never merged). The queue never raises
   `queue.Full`, so the "queue back-pressure -> reconnect" path of the vendor is gone.
2. `sys.setswitchinterval(0.0005)`: with a dozen CPU-bound threads every blocking call of the worker (SQLite, locks) waits one 5 ms GIL slice per contender; 0.5 ms makes
   that wait ten times shorter (the same lever lets the socket thread answer the server's ping in time).
3. The HIGH set is refreshed every 2 s from what the runner already knows (`_paper_interest_held` / `_paper_interest_limits`, supply-demand holdings and active buys,
   stock MA pins, closing-bet pins) plus the open positions of the stock MarketTrend wallet (one read-only query every 6 s). Unknown set (start-up) = everything HIGH (old behaviour).
Counters (`stats()`) are written into the `cpu` rows of `runtime_diag_v104.jsonl`.
No price, quote, order, fill, candle or ledger value is created or changed; a dropped frame is a frame the worker would have dropped for age anyway.
"""
from __future__ import annotations

import collections
import contextlib
import queue
import sqlite3
import sys
import threading
import time
from pathlib import Path

VERSION = "FEED_PRIORITY_V105"
HIGH_MAX = 12
LOW_MAX = 4
LOW_EVERY = 4                 # one LOW frame after this many HIGH frames
STALE_SECONDS = 2.8           # the vendor drops at 3.0 s
RATE_WINDOW = 5.0
SWITCH_INTERVAL = 0.0005
INTEREST_EVERY = 2.0
MT_EVERY = 6.0

_INTEREST = None              # frozenset of 6-digit codes, None = unknown (everything HIGH)
_STATE = {"installed": False, "thread": None, "coalesced_books": 0, "dropped_low": 0, "dropped_high": 0, "skipped_stale": 0, "served_high": 0, "served_low": 0,
          "interest": 0, "errors": 0}
_LOCK = threading.Lock()
_MT = {"at": 0.0, "codes": frozenset()}


def code_of(item):
    item = str(item or "")
    return item[:6] if item[:6].isdigit() else "".join(ch for ch in item if ch.isdigit())[-6:]


def is_high(entry, interest=None):
    """entry = (generation, kind, payload, monotonic, epoch). HIGH for control / flush / unknown set / a frame of an interesting symbol."""
    interest = _INTEREST if interest is None else interest
    try:
        kind, payload = entry[1], entry[2]
        if kind != "raw" or interest is None:
            return True
        if not isinstance(payload, dict) or payload.get("trnm") != "REAL":
            return True
        rows = payload.get("data") or ()
        if not rows:
            return True
        for row in rows:
            if code_of(row.get("item")) in interest:
                return True
        return False
    except Exception:
        return True


def book_key(entry):
    """Symbol of a frame that carries exactly one 0D (order book) row, else None."""
    try:
        payload = entry[2]
        if entry[1] != "raw" or not isinstance(payload, dict) or payload.get("trnm") != "REAL":
            return None
        rows = payload.get("data") or ()
        if len(rows) == 1 and rows[0].get("type") == "0D":
            return code_of(rows[0].get("item"))
    except Exception:
        return None
    return None


class PriorityFeedQueue:
    """Drop-in for `queue.Queue` as the runner's feed queue (put_nowait / get(timeout) / qsize / task_done / empty). Never raises Full."""

    def __init__(self, maxsize=0, high_max=HIGH_MAX, low_max=LOW_MAX, clock=time.monotonic):
        self.maxsize = maxsize
        self._cv = threading.Condition(threading.Lock())
        self._high = collections.deque()
        self._low = collections.deque()
        self._high_max, self._low_max, self._clock = high_max, low_max, clock
        self._since_low = 0
        self._served = collections.deque()          # monotonic times of the frames served in the last RATE_WINDOW seconds
        self._books = {}                            # symbol -> the book frame of it currently waiting (coalescing)
        self._shed = collections.deque()            # monotonic times of the frames dropped for depth / age in the last RATE_WINDOW seconds

    def _limits(self):
        """Depth a lane may reach: what the CURRENT service rate can serve inside the freshness window (never below the minimum)."""
        rate = len(self._served) / RATE_WINDOW
        return max(self._high_max, int(rate * 2.5)), max(self._low_max, int(rate * 0.5))

    def put_nowait(self, entry):
        lane = self._high if is_high(entry) else self._low
        book = book_key(entry)
        with self._cv:
            if book is not None:
                # only the NEWEST book of a symbol is worth serving: the older one waiting in the lane is replaced (a print is never coalesced)
                old = self._books.pop(book, None)
                if old is not None:
                    for other in (self._high, self._low):
                        try:
                            other.remove(old)
                            _STATE["coalesced_books"] += 1
                            break
                        except ValueError:
                            continue
                self._books[book] = entry
            limit = self._limits()[0 if lane is self._high else 1]
            while len(lane) >= limit:
                lane.popleft()
                self._shed.append(self._clock())
                _STATE["dropped_high" if lane is self._high else "dropped_low"] += 1
            lane.append(entry)
            self._cv.notify()

    put = put_nowait

    def _pop(self):
        now = self._clock()
        while self._high or self._low:
            take_low = bool(self._low) and (not self._high or self._since_low >= LOW_EVERY)
            if take_low:
                entry, self._since_low = self._low.popleft(), 0
            else:
                entry, self._since_low = self._high.popleft(), self._since_low + 1
            try:
                if entry[1] == "raw" and now - float(entry[3]) > STALE_SECONDS:
                    _STATE["skipped_stale"] += 1
                    self._shed.append(now)
                    continue
            except (IndexError, TypeError, ValueError):
                pass
            _STATE["served_low" if take_low else "served_high"] += 1
            self._served.append(now)
            while self._served and now - self._served[0] > RATE_WINDOW:
                self._served.popleft()
            return entry
        return None

    def get(self, block=True, timeout=None):
        deadline = None if timeout is None else self._clock() + timeout
        with self._cv:
            while True:
                entry = self._pop()
                if entry is not None:
                    return entry
                if not block:
                    raise queue.Empty
                remaining = None if deadline is None else deadline - self._clock()
                if remaining is not None and remaining <= 0:
                    raise queue.Empty
                self._cv.wait(remaining)

    def get_nowait(self):
        return self.get(block=False)

    def qsize(self):
        """Frames waiting PLUS the frames shed in the last RATE_WINDOW seconds: the old FIFO showed overload as a deep queue, and the feed-health line and the
        background yield of stock_feed_resilience_v0450 (pressure >= 120) read exactly that number; shedding must not make the overload invisible."""
        with self._cv:
            now = self._clock()
            while self._shed and now - self._shed[0] > RATE_WINDOW:
                self._shed.popleft()
            return len(self._high) + len(self._low) + len(self._shed)

    def waiting(self):
        with self._cv:
            return len(self._high) + len(self._low)

    def empty(self):
        return self.waiting() == 0

    def task_done(self):
        return None

    def join(self):
        return None


# ---------------------------------------------------------------------------------- the HIGH set
def _safe(fn, default=()):
    try:
        return fn()
    except Exception:
        _STATE["errors"] += 1
        return default


def mt_open_codes(root, now=None):
    """Open positions of the stock MarketTrend wallet (read-only, cached MT_EVERY seconds)."""
    now = time.monotonic() if now is None else now
    if now - _MT["at"] < MT_EVERY:
        return _MT["codes"]
    _MT["at"] = now
    codes = frozenset()
    try:
        path = Path(root) / "stock" / "trend" / "market_trend_wallet_v054.sqlite3"
        if path.is_file():
            with contextlib.closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=1.0)) as c:
                codes = frozenset(code_of(r[0]) for r in c.execute("SELECT DISTINCT symbol FROM positions WHERE status='OPEN' AND qty>0"))
    except sqlite3.Error:
        codes = _MT["codes"]
    _MT["codes"] = codes
    return codes


def compute_interest(runner, now=None):
    """Symbols somebody holds or has an order on, from what the runner already tracks. None when nothing is known yet."""
    if runner is None or not getattr(runner, "_paper_interest_ready", False):
        return None
    codes = set(getattr(runner, "_paper_interest_held", ()) or ())
    codes |= {code for code, _venue in (getattr(runner, "_paper_interest_limits", {}) or {})}
    gmo = getattr(runner, "gmo", None)
    if gmo is not None:
        codes |= set(_safe(lambda: gmo.holding_codes()))
        codes |= set(_safe(lambda: gmo.active_buy_watchlist(_now_kst())))
    ma = getattr(runner, "ma", None)
    if ma is not None:
        codes |= set(_safe(lambda: ma.pinned_stocks().keys()))
    codes |= set(_safe(lambda: __import__("at_close_bridge").close_pinned()))
    root = getattr(getattr(runner, "store", None), "root", None)
    if root:
        codes |= set(mt_open_codes(root, now))
    return frozenset(code_of(c) for c in codes if c)


def _now_kst():
    import datetime as dt
    return dt.datetime.now(dt.timezone(dt.timedelta(hours=9)))


def _runner():
    try:
        import android_live_bridge as bridge
        return getattr(getattr(bridge, "_RUNTIME", None), "stock_runner", None)
    except Exception:
        return None


def _loop():
    global _INTEREST
    while True:
        time.sleep(INTEREST_EVERY)
        try:
            runner = _runner()
            if runner is None:
                continue
            _INTEREST = compute_interest(runner)
            _STATE["interest"] = len(_INTEREST) if _INTEREST is not None else -1
        except Exception:
            _STATE["errors"] += 1


def stats():
    return dict(_STATE, thread=None)


def install():
    """Wrap LivePaperRunner.__init__ (the new runner gets the two-lane queue), lower the GIL switch interval, start the HIGH-set refresher."""
    if _STATE["installed"]:
        return False
    import d_live
    native_init = d_live.LivePaperRunner.__init__

    def init(self, *args, **kwargs):
        native_init(self, *args, **kwargs)
        try:
            self._feed_message_queue = PriorityFeedQueue(getattr(self._feed_message_queue, "maxsize", 4096))
        except Exception:
            _STATE["errors"] += 1

    init._v105 = True
    d_live.LivePaperRunner.__init__ = init
    try:
        sys.setswitchinterval(SWITCH_INTERVAL)
    except (ValueError, TypeError):
        pass
    _STATE["installed"] = True
    with _LOCK:
        if _STATE["thread"] is None:
            import os
            if os.environ.get("ARTITRADE_DISABLE_BREADCRUMB") != "1":
                th = threading.Thread(target=_loop, name="ARTITRADE_V105_FEED_PRIORITY", daemon=True)
                _STATE["thread"] = th
                th.start()
    return True
