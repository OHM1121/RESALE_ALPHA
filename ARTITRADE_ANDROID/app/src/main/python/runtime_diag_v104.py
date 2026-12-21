"""1.0.4 (#228): measure WHAT starves the feed and WHAT fills the memory, so the next export names the thread / the object instead of a guess.

Why (error export 2026-12-04 11:03): 94-98 % of the Kiwoom frames are discarded in every regular session, the socket misses its ping (1011), the ledger gate is held
for up to 24 s by a thread the vendor names only `asyncio_N` (the default executor), the process holds ~1 GB (peak 1.35 GB; Android killed earlier runs with
`SIGNAL_OR_UNVERIFIED_LOW_MEMORY`, status 9, rss 648-1222 MB). The existing counters show THAT it happens, not who does it.

One low-priority daemon thread writes `stock/runtime_diag_v104.jsonl` (travels with every ledger export; 3,000 lines kept):
* `gate_hold`: when the ledger gate has been held >= 2 s (again at 10 s and 30 s) the Python stack of the holding thread (12 frames) and its name;
* `cpu`: once a minute the five busiest threads by CPU seconds (/proc/self/task, mapped to Python thread names) and the process CPU share, RSS split (anon / file);
* `screen` / `network` events are written by the Java side into the same file's sibling `link_events` - not here;
* `heap`: once per process after 10 minutes: the 15 most numerous Python object types and the allocated block count (one ~1 s census).
Nothing is changed in any trade, quote, candle or ledger value.
"""
from __future__ import annotations

import collections
import datetime as dt
import gc
import json
import os
import sys
import threading
import time
import traceback
from pathlib import Path

VERSION = "RUNTIME_DIAG_V104"
KST = dt.timezone(dt.timedelta(hours=9))
FILE = "runtime_diag_v104.jsonl"
MAX_LINES = 3000
GATE_THRESHOLDS = (2.0, 10.0, 30.0)
CPU_EVERY = 60.0
HEAP_AFTER = 600.0
HEAP_EVERY = 1200.0
HEAP_MAX_ROWS = 14
STACK_FRAMES = 12

_STATE = {"thread": None, "started": 0.0, "lines": 0, "heap_done": False, "last_cpu": None, "gate_logged": {}, "errors": 0}
_LOCK = threading.Lock()


def _runner():
    try:
        import android_live_bridge as bridge
        return getattr(getattr(bridge, "_RUNTIME", None), "stock_runner", None)
    except Exception:
        return None


def _path(root):
    return Path(root) / "stock" / FILE


def write(root, row):
    try:
        row = dict(row, at=dt.datetime.now(KST).isoformat(timespec="seconds"))
        path = _path(root)
        path.parent.mkdir(parents=True, exist_ok=True)
        with _LOCK:
            with path.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n")
            _STATE["lines"] += 1
            if _STATE["lines"] % 200 == 0:
                _trim(path)
    except Exception:
        _STATE["errors"] += 1


def _trim(path):
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
        if len(lines) > MAX_LINES:
            path.write_text("\n".join(lines[-MAX_LINES:]) + "\n", encoding="utf-8")
    except Exception:
        pass


def format_stack(frame, limit=STACK_FRAMES):
    out = []
    for item in traceback.extract_stack(frame)[-limit:]:
        out.append("%s:%d %s" % (os.path.basename(item.filename), item.lineno, item.name))
    return out


def gate_holder(lock):
    """(owner ident, held seconds, holder name, start marker) of the vendor ledger gate; (None, 0, '', 0) when free or unreadable."""
    try:
        owner = lock._owner
        started = lock._started
        if owner is None or not started:
            return None, 0.0, "", 0.0
        return owner, max(0.0, time.perf_counter() - started), str(lock._holder_name), float(started)
    except Exception:
        return None, 0.0, "", 0.0


def check_gate(root, lock, frames=None):
    """Log the holder's stack when the gate has been held past a threshold (2 s, 10 s, 30 s: once each per hold). Returns the row written or None."""
    owner, held, name, marker = gate_holder(lock)
    if owner is None:
        _STATE["gate_logged"].clear()
        return None
    level = max((i for i, limit in enumerate(GATE_THRESHOLDS) if held >= limit), default=-1)
    done = _STATE["gate_logged"].get(owner)
    logged = done[1] if done is not None and done[0] == marker else -1
    if level < 0 or level <= logged:
        return None
    frame = (frames if frames is not None else sys._current_frames()).get(owner)
    row = {"kind": "gate_hold", "holder": name[:90], "held_s": round(held, 1), "stack": format_stack(frame) if frame is not None else []}
    _STATE["gate_logged"][owner] = (marker, level)
    write(root, row)
    return row


def _ticks_per_second():
    try:
        return os.sysconf("SC_CLK_TCK")
    except Exception:
        return 100


def read_threads_cpu():
    """{tid: (name, utime+stime ticks)} from /proc/self/task; names from Python's own thread list where known."""
    names = {t.native_id: t.name for t in threading.enumerate() if getattr(t, "native_id", None)}
    out = {}
    try:
        for tid in os.listdir("/proc/self/task"):
            try:
                with open("/proc/self/task/%s/stat" % tid, "r") as fh:
                    raw = fh.read()
                rest = raw[raw.rindex(")") + 2:].split()
                ticks = int(rest[11]) + int(rest[12])                  # utime, stime (fields 14, 15)
                comm = raw[raw.index("(") + 1:raw.rindex(")")]
                out[int(tid)] = (names.get(int(tid)) or comm, ticks)
            except (OSError, ValueError, IndexError):
                continue
    except OSError:
        pass
    return out


def memory_split():
    out = {}
    try:
        with open("/proc/self/status", "r") as fh:
            for line in fh:
                for key in ("VmRSS", "RssAnon", "RssFile", "RssShmem", "Threads"):
                    if line.startswith(key + ":"):
                        out[key] = int(line.split()[1])
    except (OSError, ValueError):
        pass
    if not out and sys.platform == "win32":                    # 0.3.32: the PC engine measures its own memory too (working set / private bytes, kB)
        try:
            import ctypes
            from ctypes import wintypes

            class _Counters(ctypes.Structure):
                _fields_ = [("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD), ("PeakWorkingSetSize", ctypes.c_size_t), ("WorkingSetSize", ctypes.c_size_t),
                            ("QuotaPeakPagedPoolUsage", ctypes.c_size_t), ("QuotaPagedPoolUsage", ctypes.c_size_t), ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
                            ("QuotaNonPagedPoolUsage", ctypes.c_size_t), ("PagefileUsage", ctypes.c_size_t), ("PeakPagefileUsage", ctypes.c_size_t)]
            counters = _Counters()
            counters.cb = ctypes.sizeof(_Counters)
            kernel = ctypes.WinDLL("kernel32", use_last_error=True)
            kernel.GetCurrentProcess.restype = wintypes.HANDLE
            query = kernel.K32GetProcessMemoryInfo
            query.argtypes = [wintypes.HANDLE, ctypes.POINTER(_Counters), wintypes.DWORD]
            query.restype = wintypes.BOOL
            if query(kernel.GetCurrentProcess(), ctypes.byref(counters), counters.cb):
                out = {"WorkingSet": int(counters.WorkingSetSize // 1024), "PeakWorkingSet": int(counters.PeakWorkingSetSize // 1024),
                       "Private": int(counters.PagefileUsage // 1024), "Threads": threading.active_count()}
        except Exception:
            pass
    return out


def cpu_row(previous, current, seconds):
    """Five busiest threads (CPU seconds in the interval) and the process share of one core, percent."""
    hz = _ticks_per_second()
    per = collections.defaultdict(float)
    total = 0.0
    for tid, (name, ticks) in current.items():
        before = previous.get(tid)
        spent = (ticks - before[1]) / hz if before else ticks / hz
        if spent <= 0:
            continue
        per[name] += spent
        total += spent
    top = sorted(per.items(), key=lambda kv: -kv[1])[:5]
    row = {"kind": "cpu", "window_s": round(seconds, 1), "process_cpu_pct_of_one_core": round(100.0 * total / max(seconds, 1e-6), 1),
           "top": [{"thread": n[:60], "cpu_s": round(s, 2)} for n, s in top], "mem_kb": memory_split()}
    try:
        import feed_priority_v105 as _fp                      # 1.0.5: lane counters (served / dropped / stale) and the size of the HIGH set
        row["feed_priority"] = _fp.stats()
    except Exception:
        pass
    try:
        import feed_cpu_diet_v0331 as _fd                      # 0.3.31: memo hits / tap queue / thread priorities changed
        row["feed_cpu_diet"] = _fd.stats()
    except Exception:
        pass
    try:
        import gmo_stale_book_v0332 as _gs                      # 0.3.32: late prints checked against the book (late / rescued / refused)
        row["gmo_stale_book"] = _gs.stats()
    except Exception:
        pass
    try:
        import ma_clock_entry_v0790 as _mce                      # 0.3.33: coin MA clock scans - why a bar registered nothing
        row["ma_clock"] = _mce.stats()
    except Exception:
        pass
    try:
        import ma_v067_coin_runtime as _mlane                   # 0.3.37: coin MA live tick lane - queued / skipped / processed
        row["ma_tick_lane"] = _mlane.lane_stats()
    except Exception:
        pass
    try:
        import news_runner_v0333 as _nrn                         # 0.3.33: 뉴스매매 directive reads, inquiries, queue size
        row["news_runner"] = _nrn.stats()
    except Exception:
        pass
    row["python"] = sys.version.split()[0]   # 0.3.35: which interpreter the running EXE uses (3.11 -> 3.14 switch)
    try:
        import sqlite_autoclose_v0334 as _sac                    # 0.3.34: which stores close their connections now
        row["sqlite_autoclose"] = _sac.stats()
    except Exception:
        pass
    try:
        import feed_stability_v0333 as _fst                      # 0.3.33: garbage collection passes and Upbit pong deadline
        row["feed_stability"] = _fst.stats()
    except Exception:
        pass
    try:
        import ssl_context_cache_v0333 as _sc                    # 0.3.33: one shared HTTPS certificate setup (hits = builds avoided)
        row["ssl_context_cache"] = _sc.stats()
    except Exception:
        pass
    return row


def heap_row():
    counts = collections.Counter(type(o).__name__ for o in gc.get_objects())
    return {"kind": "heap", "objects": sum(counts.values()), "allocated_blocks": getattr(sys, "getallocatedblocks", lambda: None)(),
            "top_types": counts.most_common(15), "mem_kb": memory_split()}


def _loop(root):
    last_cpu_at = time.monotonic()
    previous = read_threads_cpu()
    while True:
        time.sleep(1.0)
        try:
            runner = _runner()
            if runner is not None:
                check_gate(root, runner.engine.store.lock)
            now = time.monotonic()
            if now - last_cpu_at >= CPU_EVERY:
                current = read_threads_cpu()
                write(root, cpu_row(previous, current, now - last_cpu_at))
                previous, last_cpu_at = current, now
            if not _STATE["heap_done"] and now - _STATE["started"] >= HEAP_AFTER:
                _STATE["heap_done"] = True
                _STATE["heap_at"] = now
                _STATE["heap_rows"] = 1
                write(root, heap_row())
            elif _STATE["heap_done"] and now - _STATE.get("heap_at", now) >= HEAP_EVERY and _STATE.get("heap_rows", 1) < HEAP_MAX_ROWS:
                _STATE["heap_at"] = now                        # 0.3.32: repeated census, to see WHAT grows when the engine reaches 2 GB
                _STATE["heap_rows"] = _STATE.get("heap_rows", 1) + 1
                write(root, heap_row())
        except Exception:
            _STATE["errors"] += 1


def start(root):
    with _LOCK:
        if _STATE["thread"] is not None:
            return False
        th = threading.Thread(target=_loop, args=(root,), name="ARTITRADE_V104_RUNTIME_DIAG", daemon=True)
        _STATE["thread"] = th
        _STATE["started"] = time.monotonic()
        th.start()
        return True
