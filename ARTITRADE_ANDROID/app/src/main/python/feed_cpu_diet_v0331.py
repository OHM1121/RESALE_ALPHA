"""0.3.31: the stock feed threads are no longer starved by the rest of the program (root cause of "latest trade older than 3 s -> candidate skipped").

Evidence (0.3.30 running on the 6-core PC, 2026-12-18 13:3x, py-spy samples + thread CPU):
* The feed worker (`ARTITRADE_V071_WS_ORDERED_RECEIVER`) was found 26 of 60 samples waiting for `GMOService._lock` (`watchlist` / `priority_watchlist` /
  `active_buy_watchlist`, d_gmo_runtime.py:419/442/457) and 9 more inside `_index`. `_index` walks every calendar day of every candidate event and
  `_in_session` re-reads `krx_closed_dates.txt` from disk on EVERY day: one `watchlist()` pass cost 36 ms with only 8 events (real data), and the vendor calls it
  up to 3 times per KRX print while holding the lock, so the worker capacity was ~9 prints/s alone and far less with the other threads queueing on the same lock,
  against 8-20 arriving per second. The queue backed up, the vendor then drops every frame older than 3 s (queue lag), and the quiet / fresh checks of 수급매매 and
  종가베팅 saw "no recent trade". Measured result: ~60 frames served and ~2,800 dropped in 6 minutes.
* The Kiwoom receiving thread (`ARTITRADE_D_REALTIME_READONLY`) spent 20 of its 60 samples inside `spread_blackbox_v0104.stock_message` (bar bookkeeping for a
  research black box) which `publish` runs for EVERY message before the thread can read the next frame or answer the server's ping.
* 14 analysis / research threads each burn ~20 % of a core (5.2 of 6 cores in total). Same-priority threads share the GIL and the CPU with the feed threads
  (event-loop lag under 25 busy threads: p99 780 ms; with the busy ones one level lower and the loop one level higher: 64 ms, measured).

Root fix (overlay; vendor core, freshness rules, parsers and every strategy untouched - a frame is still dropped when it is older than 3 s):
1. `d_gmo_runtime._in_session` / `_index` are memoised (the closed-date file is looked at once every 5 s, a change clears the memo). Same answers, ~1000x cheaper.
2. `spread_blackbox_v0104.stock_message` runs on its own thread: the receiving thread only appends the message and its receive time to a bounded FIFO (order kept,
   the receive time is passed on, the oldest is dropped when it is full - this is a research record, not a trading input).
3. Windows only: research / audit / diagnostic threads one priority level below normal, the feed receiving / feed worker / tick lanes one level above.
Nothing here creates or changes a price, quote, order, fill, candle or ledger value.
"""
from __future__ import annotations

import collections
import os
import pathlib
import sys
import threading
import time

VERSION = "FEED_CPU_DIET_V0331"
RECHECK_SECONDS = 5.0           # how often the closed-date file is looked at
CACHE_MAX = 20000
TAP_MAX = 20000
SWEEP_SECONDS = 5.0
CLOSED_FILE = "krx_closed_dates.txt"

# name fragments (lower case) -> relative thread priority
LOWER = ("short_shadow", "postsale-research", "research-evidence", "ai-evidence", "ma-signal-audit", "mt_history_derive", "mt_history_preload",
         "candidate_research", "diagnostics_only", "all_venue_probe", "v0331_feed_tap", "spread-blackbox")
HIGHER = ("d_realtime_readonly", "v071_ws_ordered_receiver", "at_close_stock_shared", "upbit-public-ws", "upbit-ws-events", "gmo_priority_ticks",
          "d_fast_paper_ticks", "rpc-srv")          # 0.3.32: the PC screen -> engine RPC accept loop must not starve behind busy research threads
BELOW_NORMAL, ABOVE_NORMAL = -1, 1

_STATE = {"installed": False, "calendar": False, "tap": False, "priority": False, "memo_hits": 0, "memo_misses": 0, "tap_in": 0, "tap_done": 0,
          "tap_dropped": 0, "tap_errors": 0, "raised": 0, "lowered": 0, "prio_errors": 0, "boost_done": 0, "boost_restored": 0}
_CAL = {"root": None, "stat": None, "checked": 0.0, "version": 0, "in_session": {}, "index": {}}
_CAL_LOCK = threading.Lock()


# ------------------------------------------------------------------ 1. calendar memo
def _stat_key(root):
    try:
        st = (pathlib.Path(root) / CLOSED_FILE).stat()
        return (st.st_mtime_ns, st.st_size)
    except OSError:
        return None


def _refresh(root_key, root):
    """Look at the closed-date file at most every RECHECK_SECONDS; a changed file (or another root) starts a new memo generation."""
    now = time.monotonic()
    if _CAL["root"] == root_key and now - _CAL["checked"] < RECHECK_SECONDS:
        return _CAL["version"]
    key = _stat_key(root)
    with _CAL_LOCK:
        _CAL["checked"] = now
        if _CAL["root"] != root_key or _CAL["stat"] != key:
            _CAL["root"], _CAL["stat"] = root_key, key
            _CAL["in_session"] = {}
            _CAL["index"] = {}
            _CAL["version"] += 1
        return _CAL["version"]


def _memo(table, key, compute):
    cache = _CAL[table]
    try:
        hit = cache.get(key)
    except TypeError:                                           # unhashable argument: no memo, the original answers
        return compute()
    if hit is not None:
        _STATE["memo_hits"] += 1
        return hit[0]
    value = compute()
    _STATE["memo_misses"] += 1
    if len(cache) >= CACHE_MAX:
        cache.clear()
    cache[key] = (value,)
    return value


def patch_calendar(module):
    """Memoise `module._in_session(day, root)` and `module._index(entry_date, now_date, root)` (pure functions of the dates and the closed-date file)."""
    if getattr(module._in_session, "_v0331", False):
        return False
    native_in_session, native_index = module._in_session, module._index

    def in_session(day, root):
        version = _refresh(str(root), root)
        return _memo("in_session", (version, day), lambda: native_in_session(day, root))

    def index(entry_date, now_date, root):
        version = _refresh(str(root), root)
        return _memo("index", (version, entry_date, now_date), lambda: native_index(entry_date, now_date, root))

    in_session._v0331 = index._v0331 = True
    in_session._native, index._native = native_in_session, native_index
    module._in_session, module._index = in_session, index
    return True


# ------------------------------------------------------------------ 2. spread black box off the receiving thread
class TapQueue:
    """Single-consumer FIFO: append (never blocks, never raises) / worker drains. A full queue drops its OLDEST entry."""

    def __init__(self, handler, maxlen=TAP_MAX):
        self._items = collections.deque()
        self._event = threading.Event()
        self._handler, self._maxlen = handler, maxlen

    def put(self, item):
        items = self._items
        if len(items) >= self._maxlen:
            try:
                items.popleft()
                _STATE["tap_dropped"] += 1
            except IndexError:
                pass
        items.append(item)
        _STATE["tap_in"] += 1                     # 0.3.35: no Event.set() here - it takes the event's lock on the Kiwoom receiving thread

    def drain(self):
        """Handle everything waiting now (the worker loop and the tests call this)."""
        n = 0
        while True:
            try:
                item = self._items.popleft()
            except IndexError:
                return n
            try:
                self._handler(*item)
                _STATE["tap_done"] += 1
            except Exception:
                _STATE["tap_errors"] += 1
            n += 1

    def run(self, poll=0.05):
        while True:
            if not self.drain():
                time.sleep(poll)

    def __len__(self):
        return len(self._items)


def patch_spread_tap(module, start_worker=True):
    """`module.stock_message(msg)` becomes: queue (msg, receive time) and return. The original runs on `ARTITRADE_V0331_FEED_TAP`."""
    if getattr(module.stock_message, "_v0331", False):
        return None
    native = module.stock_message

    def handler(msg, at):
        native(msg, at)

    tap = TapQueue(handler)

    def stock_message(msg, now=None):
        if not isinstance(msg, dict) or msg.get("trnm") != "REAL":
            return
        tap.put((msg, time.time() if now is None else now))

    stock_message._v0331 = True
    stock_message._native = native
    module.stock_message = stock_message
    if start_worker:
        threading.Thread(target=tap.run, name="ARTITRADE_V0331_FEED_TAP", daemon=True).start()
    return tap


# ------------------------------------------------------------------ 3. thread priorities (Windows)
# 0.3.35 (GEM R-3): research / record threads are no longer put below normal. They share locks with the feed threads (the blackbox quote
# hand-over, the tap event); a low-priority holder that the busy CPU does not schedule made the feed thread wait behind it (priority inversion).
LOWER_ENABLED = False


def wanted_priority(name):
    low = str(name or "").lower()
    if LOWER_ENABLED and any(part in low for part in LOWER):
        return BELOW_NORMAL
    if any(part in low for part in HIGHER):
        return ABOVE_NORMAL
    return 0


def _set_native_priority(native_id, level):
    import ctypes
    from ctypes import wintypes
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.OpenThread.restype = wintypes.HANDLE
    k32.OpenThread.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    k32.SetThreadPriority.argtypes = [wintypes.HANDLE, ctypes.c_int]
    k32.CloseHandle.argtypes = [wintypes.HANDLE]
    handle = k32.OpenThread(0x0020 | 0x0400, False, int(native_id))      # SET_INFORMATION | QUERY_INFORMATION
    if not handle:
        return False
    try:
        return bool(k32.SetThreadPriority(handle, int(level)))
    finally:
        k32.CloseHandle(handle)


def sweep(done, threads=None, setter=None):
    """Classify every thread not seen yet (by native id + name). Returns the number of priorities changed."""
    setter = setter or _set_native_priority
    changed = 0
    for th in (threads if threads is not None else threading.enumerate()):
        nid = getattr(th, "native_id", None)
        key = (nid, th.name)
        if not nid or key in done:
            continue
        level = wanted_priority(th.name)
        done.add(key)
        if not level:
            continue
        try:
            if setter(nid, level):
                changed += 1
                _STATE["raised" if level > 0 else "lowered"] += 1
            else:
                _STATE["prio_errors"] += 1
        except Exception:
            _STATE["prio_errors"] += 1
    return changed


# 0.3.32: priority inheritance for the stock ledger gate. A background thread that holds the gate while the CPU is shared by dozens of busy threads is scheduled rarely, so the feed worker
# waits for it (gate holders of 10-76 s on 2026-12-18, `artitrade-fix14-higher-frame-rest`, `ARTITRADE_D_DIAGNOSTICS_ONLY`). While a holder keeps the gate for BOOST_AFTER seconds its thread runs one level above
# normal; when the gate changes hands or is free it goes back to the level its name asks for. Windows only; nothing is waited for or locked here.
BOOST_AFTER = 0.8
BOOST_POLL = 0.4
_BOOST = {"ident": None, "marker": 0.0, "native": None}


def boost_step(state, owner, held, marker, threads=None, setter=None, after=BOOST_AFTER):
    """One poll. owner = ident of the gate holder or None. Returns 'boosted' | 'restored' | 'kept' | 'idle'."""
    setter = setter or _set_native_priority
    threads = list(threads if threads is not None else threading.enumerate())
    by_ident = {t.ident: t for t in threads}
    result = "idle"
    prev = state.get("ident")
    if prev is not None and (owner != prev or marker != state.get("marker")):
        th = by_ident.get(prev)
        native = state.get("native")
        if native:
            try:
                setter(native, wanted_priority(th.name) if th is not None else 0)
                _STATE["boost_restored"] += 1
            except Exception:
                _STATE["prio_errors"] += 1
        state.update(ident=None, marker=0.0, native=None)
        result = "restored"
    if owner is None or held < after or state.get("ident") == owner:
        return "kept" if state.get("ident") == owner and owner is not None else result
    th = by_ident.get(owner)
    nid = getattr(th, "native_id", None) if th is not None else None
    if not nid or wanted_priority(th.name) >= ABOVE_NORMAL:
        return result
    try:
        if setter(nid, ABOVE_NORMAL):
            state.update(ident=owner, marker=marker, native=nid)
            _STATE["boost_done"] += 1
            return "boosted"
        _STATE["prio_errors"] += 1
    except Exception:
        _STATE["prio_errors"] += 1
    return result


def _boost_loop():
    while True:
        try:
            import runtime_diag_v104 as rd
            runner = rd._runner()
            if runner is not None:
                owner, held, _name, marker = rd.gate_holder(runner.engine.store.lock)
                boost_step(_BOOST, owner, held, marker)
        except Exception:
            _STATE["prio_errors"] += 1
        time.sleep(BOOST_POLL)


def _try_calendar():
    import d_gmo_runtime
    _STATE["calendar"] = patch_calendar(d_gmo_runtime) or _STATE["calendar"] or getattr(d_gmo_runtime._in_session, "_v0331", False)


def _try_tap():
    import spread_blackbox_v0104
    _STATE["tap"] = (patch_spread_tap(spread_blackbox_v0104) is not None) or _STATE["tap"] or getattr(spread_blackbox_v0104.stock_message, "_v0331", False)


def _background():
    """Retry the two patches until they are in (the core modules may not be importable yet at install time), then keep classifying new threads (Windows)."""
    done, started = set(), time.monotonic()
    while True:
        for flag, fn in (("calendar", _try_calendar), ("tap", _try_tap)):
            if not _STATE[flag] and time.monotonic() - started < 300:
                try:
                    fn()
                except Exception:
                    pass
        if sys.platform == "win32":
            try:
                sweep(done)
            except Exception:
                _STATE["prio_errors"] += 1
        time.sleep(SWEEP_SECONDS)


# ------------------------------------------------------------------ install
def stats():
    return dict(_STATE)


def install():
    """Called once from the runtime layer. Every part is optional: a missing module never stops the others."""
    if _STATE["installed"] or os.environ.get("ARTITRADE_DISABLE_FEED_DIET") == "1":
        return False
    _STATE["installed"] = True
    for fn in (_try_calendar, _try_tap):
        try:
            fn()
        except Exception:
            pass
    _STATE["priority"] = sys.platform == "win32"
    threading.Thread(target=_background, name="ARTITRADE_V0331_THREAD_PRIO", daemon=True).start()
    if sys.platform == "win32":
        threading.Thread(target=_boost_loop, name="ARTITRADE_V0332_GATE_BOOST", daemon=True).start()
    return True
