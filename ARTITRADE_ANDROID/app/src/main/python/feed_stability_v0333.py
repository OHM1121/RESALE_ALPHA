"""0.3.33: keep the engine from drifting into the 2 GB / 100 % CPU state that stalls the quote feeds after a few hours; stop false Upbit keepalive disconnects.

Evidence (engine census 2026-12-18, 0.3.32): objects 85,093 (18:21) -> 655,510 (20:43); live `sqlite3.Connection` objects 15,033, `Statement` 59,828, `_lru_cache_wrapper` 15,063 (one per connection); working set
216 MB (18:11) -> 2.5 GB (19:31) with a saw tooth (a full collection at ~20:14 gave 2.5 GB -> 1.0 GB). The vendor and the overlays open about 100 SQLite connections a minute and leave them to the garbage collector
(`with store.connect() as db:` commits but never closes). A connection is a reference cycle (it wraps its own statement cache), so reference counting never frees it: only the cyclic collector does, and
the oldest generation is collected only after the heap has grown by a quarter, i.e. less and less often. Each such pass then walks a heap of hundreds of thousands of objects while holding the GIL, on a PC that
has only ~500 MB free and swaps. The quote threads wait for the GIL, Upbit pings are answered late (`1011 keepalive ping timeout`, 55 reconnects today, `UPBIT_WS_BOOK_BACKLOG` "waited 47-57 s").
Measured here: 200 unclosed connections, 91 alive right after the loop, 0 after `gc.collect()`.

What this module does (nothing of the vendor is modified, nothing is closed by hand):
* a daemon thread runs a FULL `gc.collect()` every GC_EVERY seconds (the heap is then small, a pass takes milliseconds). When a pass takes longer than SLOW_MS the next wait is doubled (up to MAX_EVERY),
  when it is quick again it returns to GC_EVERY.
* `websockets.sync.client.connect` is wrapped for Upbit URLs only: ping_timeout is raised to UPBIT_PING_TIMEOUT (the vendor still rebuilds the session itself after 45 s without a frame, `WS_STALE_45S`),
  so a late pong from a busy PC no longer kills a healthy session.
It creates no order, price, quote or ledger row. Kill switches: ARTITRADE_DISABLE_GC_JANITOR=1, ARTITRADE_DISABLE_UPBIT_PING_WIDEN=1.
"""
import gc
import os
import threading
import time

GC_EVERY = 30.0
MAX_EVERY = 120.0
SLOW_MS = 400.0
UPBIT_PING_TIMEOUT = 90.0
_STATE = {"thread": None, "installed": False, "runs": 0, "collected": 0, "max_ms": 0.0, "last_ms": 0.0, "sum_ms": 0.0, "every": GC_EVERY, "errors": 0,
          "ws_widened": 0, "ws_seen": 0, "ws_installed": False, "skipped": ""}
_STOP = threading.Event()


def run_once(clock=time.perf_counter):
    """One full collection; returns (milliseconds, unreachable objects found)."""
    started = clock()
    found = gc.collect()
    ms = (clock() - started) * 1000.0
    _STATE["runs"] += 1
    _STATE["collected"] += int(found or 0)
    _STATE["last_ms"] = round(ms, 1)
    _STATE["sum_ms"] += ms
    if ms > _STATE["max_ms"]:
        _STATE["max_ms"] = round(ms, 1)
    if ms > SLOW_MS:
        _STATE["every"] = min(MAX_EVERY, _STATE["every"] * 2.0)
    else:
        _STATE["every"] = max(GC_EVERY, _STATE["every"] / 2.0)
    return ms, found


def _loop():
    while not _STOP.wait(_STATE["every"]):
        try:
            run_once()
        except Exception:
            _STATE["errors"] += 1


def widen_connect(real_connect):
    """Wrapper for websockets.sync.client.connect: Upbit sessions get a longer pong deadline, everything else is untouched."""

    def connect(uri, *args, **kwargs):
        try:
            if "upbit" in str(uri or "").lower():
                _STATE["ws_seen"] += 1
                current = kwargs.get("ping_timeout")
                if current is not None and float(current) < UPBIT_PING_TIMEOUT:
                    kwargs["ping_timeout"] = UPBIT_PING_TIMEOUT
                    _STATE["ws_widened"] += 1
        except Exception:
            pass
        return real_connect(uri, *args, **kwargs)

    connect._v0333_widened = True
    connect.__wrapped__ = real_connect
    return connect


def install(start_thread=True, client_module=None):
    if _STATE["installed"]:
        return True
    if str(os.environ.get("ARTITRADE_DISABLE_GC_JANITOR", "")).strip() != "1" and start_thread:
        thread = threading.Thread(target=_loop, name="ARTITRADE_V0333_GC_JANITOR", daemon=True)
        _STATE["thread"] = thread
        thread.start()
    elif start_thread:
        _STATE["skipped"] = "GC_KILL_SWITCH"
    if str(os.environ.get("ARTITRADE_DISABLE_UPBIT_PING_WIDEN", "")).strip() != "1":
        try:
            if client_module is None:
                import websockets.sync.client as client_module
            current = getattr(client_module, "connect", None)
            if current is not None and not getattr(current, "_v0333_widened", False):
                client_module.connect = widen_connect(current)
                _STATE["ws_installed"] = True
        except Exception:
            _STATE["errors"] += 1
    _STATE["installed"] = True
    return True


def stats():
    runs = _STATE["runs"]
    return {"runs": runs, "collected": _STATE["collected"], "last_ms": _STATE["last_ms"], "max_ms": _STATE["max_ms"],
            "avg_ms": round(_STATE["sum_ms"] / runs, 1) if runs else 0.0, "every": _STATE["every"], "errors": _STATE["errors"],
            "ws_installed": _STATE["ws_installed"], "ws_seen": _STATE["ws_seen"], "ws_widened": _STATE["ws_widened"], "skipped": _STATE["skipped"]}
