"""0.3.44 (GEM 20261223_001 P0): close-betting (종가베팅) evaluates its whole candidate list inside the entry window.

Evidence (owner ledger 2026-12-16..24, read only): one 12-stock batch took about 14 minutes. The two chart inquiries of a stock answered in under 1 s, but 20-34 s (median by day,
max 515 s) passed between the answer of the first and the start of the second. The only code between them is `AtCloseCache.save()`: `AtCloseRunner._cached` rewrote the WHOLE bar cache
(60+60 stocks, 7.7 MB of JSON, pure-Python streaming encoder + gzip) after EVERY inquiry, i.e. twice per stock, while all other engine threads compete for the interpreter.
So 2 stocks were judged in 15:15-15:20 and the rest of the batch after 15:20, when the runner no longer accepts books (`_on_real` stops at 15:20:00) = NO_FRESH_ORDERBOOK for all of them.

What changes (no rule, threshold, list, wallet or order path changes):
1. The cache file is written by one background writer, never between 14:50 and 15:21, with the C encoder one stock at a time. The bars in memory are what the scan uses; the file only seeds a restart.
2. Bars already stored with the same values are not written to the research table again (600 + 900 rows per stock and scan before).
3. 14:50-15:00: the daily bars and market cap of the candidates are read ahead (same inquiries, same shared pace). The daily bars stay valid to 15:20: the scan rebuilds today's bar from the live
   price and the 3-minute bars anyway.
4. When the scan reaches a stock whose book is older than 3 s, ONE official book inquiry is made there. It uses the close-betting market-data client: the stock runner's client refuses ka10004, so the
   0.3.30 check answered "NOT_VERIFIED" every single time.
"""
from __future__ import annotations

import datetime as dt
import gzip
import json
import os
import tempfile
import threading
import time

VERSION = "CLOSE_SCAN_SPEED_V0344"
KST = dt.timezone(dt.timedelta(hours=9))
QUIET_FROM, QUIET_TO = "1450", "1521"        # no cache file write in [from, to)
WARM_FROM, WARM_TO = "1450", "1500"
SAVE_GAP_SECONDS = 30.0
DAILY_TTL_SECONDS = 2700.0                   # 14:50 + 45 min covers the window
BOOK_FRESH_SECONDS = 3.0
_INSTALLED = False
_LOCK = threading.Lock()
_STATS = {"saves": 0, "save_requests": 0, "bars_skipped": 0, "bars_written": 0, "warmed": 0, "book_asked": 0, "book_ok": 0}


def _clock():
    return dt.datetime.now(KST).strftime("%H%M")


# ---------------------------------------------------------------- 1. cache file
def write_cache(cache):
    """Same file format as the vendor save(); encoded stock by stock so no other thread waits for the whole file."""
    tmp = None
    try:
        cache.root.mkdir(parents=True, exist_ok=True)
        obj = dict(cache.obj)
        obj["saved_at"] = time.time()
        fd, tmp = tempfile.mkstemp(prefix="at_close_preload_", suffix=".json.gz", dir=str(cache.root))
        os.close(fd)

        def dumps(value):
            return json.dumps(value, ensure_ascii=False, separators=(",", ":"))
        with gzip.open(tmp, "wt", encoding="utf-8", compresslevel=6) as out:
            out.write("{")
            for i, (key, value) in enumerate(obj.items()):
                out.write(("," if i else "") + dumps(str(key)) + ":")
                if key in ("daily", "m3") and isinstance(value, dict):
                    out.write("{")
                    for j, (code, record) in enumerate(list(value.items())):
                        out.write(("," if j else "") + dumps(str(code)) + ":" + dumps(record))
                        time.sleep(0)
                    out.write("}")
                else:
                    out.write(dumps(value))
            out.write("}")
        for attempt in range(5):
            try:
                os.replace(tmp, cache.path)
                break
            except PermissionError:
                if attempt == 4:
                    raise
                time.sleep(0.05 * 2 ** attempt)
        cache.stats["saved"] = cache.stats.get("saved", 0) + 1
        _STATS["saves"] += 1
        return True
    except Exception:
        try:
            if tmp and os.path.exists(tmp):
                os.unlink(tmp)
        except OSError:
            pass
        return False


def _writer(cache, event):
    while True:
        event.wait()
        while QUIET_FROM <= _clock() < QUIET_TO:
            time.sleep(5.0)
        event.clear()
        write_cache(cache)
        time.sleep(SAVE_GAP_SECONDS)


def deferred_save(self):
    _STATS["save_requests"] += 1
    with _LOCK:
        event = getattr(self, "_v0344_dirty", None)
        if event is None:
            event = self._v0344_dirty = threading.Event()
            threading.Thread(target=_writer, args=(self, event), name="close-cache-writer-v0344", daemon=True).start()
    event.set()
    return True


# ---------------------------------------------------------------- 2. research bars
def _bar_key(bar):
    return (bar.get("open"), bar.get("high"), bar.get("low"), bar.get("close"), bar.get("volume"))


def make_persist(native):
    def persist_research_bars(self, code, frame, bars, source="KIWOOM_REST"):
        day = dt.datetime.now(KST).date()
        with _LOCK:
            if getattr(self, "_v0344_bars_day", None) != day:
                self._v0344_bars_day, self._v0344_bars = day, {}
            known = self._v0344_bars.setdefault((frame, str(code)), {})
        changed = []
        for bar in bars or ():
            try:
                if known.get(str(bar["ts"])) != hash((_bar_key(bar), source)):
                    changed.append(bar)
            except (KeyError, TypeError, AttributeError):
                changed.append(bar)                              # the vendor decides about a malformed row
        _STATS["bars_skipped"] += len(bars or ()) - len(changed)
        if not changed:
            return None
        result = native(self, code, frame, changed, source)
        _STATS["bars_written"] += len(changed)
        for bar in changed:                                      # remembered only after the write succeeded
            try:
                known[str(bar["ts"])] = hash((_bar_key(bar), source))
            except (KeyError, TypeError, AttributeError):
                pass
        return result
    return persist_research_bars


# ---------------------------------------------------------------- 3. read ahead
def warm_up(runner, clock=_clock):
    import at_close_runner
    done = 0
    for row in at_close_runner.close_top_by_market(runner.universe, 40):
        if runner.stop_event.is_set() or not WARM_FROM <= clock() < WARM_TO:
            break
        code = row["code"]
        try:
            daily = runner._cached(runner.daily_cache, code, DAILY_TTL_SECONDS, runner.api.daily_bars)
            runner.store.persist_research_bars(code, "day", daily)
            cap = runner._cached(runner.fund_cache, code, 21600, lambda c: runner.api.fundamentals(c).get("market_cap_krw", 0))
            if not cap:
                runner.fund_cache.pop(code, None)                # an empty answer is asked again by the scan
            done += 1
        except Exception:
            continue                                             # the scan asks for this stock itself, as before
    _STATS["warmed"] = done
    runner._safe_event("CW_WARM_UP_V0344", {"stocks": done}, "INFO")
    return done


# ---------------------------------------------------------------- 4. book at the moment of evaluation
class QuoteSource:
    """What `rest_book_confirm_v0580.confirm` needs: an object whose `.api` may read ka10004 (a public quote inquiry the close-betting client allows)."""

    def __init__(self, close_runner, stock_runner):
        self._close, self._stock = close_runner, stock_runner

    @property
    def api(self):
        return getattr(self._close, "api", None) or getattr(self._stock, "api", None)


def ensure_book_check(runner, source, confirm=None):
    if getattr(runner, "_v0344_book_check", False):
        return False
    if confirm is None:
        import rest_book_confirm_v0580
        confirm = rest_book_confirm_v0580.confirm
    native = runner.books.snapshot

    def snapshot(code):
        book = native(code)
        latest = runner.latest
        if book["age"] <= BOOK_FRESH_SECONDS or getattr(latest, "tid", None) != threading.get_ident():
            return book
        live = dict.get(latest, code) or {}
        if not live.get("price"):
            return book
        try:
            _STATS["book_asked"] += 1
            snap = confirm(source, code, live["price"], ("CLOSE_BOOK_JIT", code, latest.scan_id), None)
            if snap is None:
                return book                                      # not proven: the 3 s rule refuses it as before
            runner.books.update(code, snap["ask"], snap["bid"], snap["ask_qty"], snap["bid_qty"], snap["at"])
            _STATS["book_ok"] += 1
            return native(code)
        except Exception:
            return book

    runner.books.snapshot = snapshot
    runner._v0344_book_check = True
    return True


def stats():
    return dict(_STATS)


def install():
    global _INSTALLED
    if _INSTALLED:
        return
    import at_close_cache
    import at_close_runner
    import at_close_store
    store = next(v for v in vars(at_close_store).values() if isinstance(v, type) and "persist_research_bars" in vars(v))
    cls = at_close_runner.AtCloseRunner
    native_cached, native_refresh = cls._cached, cls._refresh_universe

    def _cached(self, cache, code, ttl, loader):
        if cache is self.daily_cache and QUIET_FROM <= _clock() < QUIET_TO:
            ttl = max(ttl, DAILY_TTL_SECONDS)
        return native_cached(self, cache, code, ttl, loader)

    def _refresh_universe(self):
        result = native_refresh(self)
        if WARM_FROM <= _clock() < WARM_TO:
            warm_up(self)
        return result

    at_close_cache.AtCloseCache.save = deferred_save
    store.persist_research_bars = make_persist(store.persist_research_bars)
    cls._cached, cls._refresh_universe = _cached, _refresh_universe
    _INSTALLED = True
