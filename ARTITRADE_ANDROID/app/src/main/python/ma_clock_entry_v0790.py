"""0.7.9 (#198): coin MA entry is evaluated by the CLOCK, not only when a tick or a book of that coin happens to arrive.

Evidence (device exports 2026-11-29, app 0.7.8; replay of the 30m/60m rule on public candles, docs R17):
* The MA entry check (`ma_v067_coin_runtime._new_up_candidate`) runs only inside `process_book` and inside the ticker worker, i.e. only when the exchange sends a
  message for that coin during the 10..2 s window before the bar closes. A top-ranked coin that simply has no trade and no book change in those 8 seconds is never
  evaluated, although its (unchanged) straight-line candle may satisfy the rule and its order book has quantity. 685 watchdog rows `MA_NO_FRESH_OBSERVED_TICK...`
  of 11-29 02:00-14:00 all had a last trade older than 115 s; 33 of 40 sampled really had no trade for two minutes, 6 of 40 did trade (feed side, separate issue).
* The vendor stream drops a ticker frame whose `trade_timestamp` is older than 10 s and a book frame older than 6 s when RECEIVED, so the snapshot a quiet coin
  gets after (re)subscribing never reaches the app and its last price / book are never refreshed until it trades again.
* A waiting order lives 15 s and is filled only by a later `process_book` call of its coin; one thread drains ~7 frames/s of ~140 received, so a registered order can
  expire before its coin's next book is processed.

What this module does (public market data only, no key, no account, no real order):
1. CLOCK SCAN: once per (frame, bar end), when the bar closes in `SCAN_FROM`..`SCAN_TO` seconds (inside the unchanged 10..2 s window), every symbol that has a verified
   history for that frame is checked against the unchanged rule `ma_v067_policy.upward_transition_on_forming` with its CURRENT PRICE (the exchange's price shown for the coin) from ONE public REST call
   (`/v1/ticker/all`, the exchange's last transaction price of every KRW market, whatever its age: a minute without a trade is a straight-line candle, not a stale price).
   Only while the connection is normal: the coin stream must be alive (`fresh_rule_v0680.alive`) AND the REST call must succeed; otherwise the scan is skipped and a row says why.
2. Only for a symbol that passes the rule: ONE public REST order book call for those symbols; the snapshot is stamped with the moment it was fetched. Then the UNCHANGED
   `_new_up_candidate` (re-check of window, price, book, rule) registers the candidate and the native `process_book` -> `_buy` fills it against the real displayed
   ask quantity (whole displayed size, no phantom depth, native fee/budget/one-position rules).
3. PRIORITY: every 0.5 s a market with a PENDING MA order gets its newest book (the received one if <= 6 s old, else one REST snapshot) pushed to `process_book`, so the
   15 s life of the order is not lost to the queue.
No threshold, target, stop or fill model changes. The event driven path stays as it is; the keys of `_ma_v067_up_keys` make a bar be registered at most once.
"""
from __future__ import annotations

import datetime as dt
import threading
import time

VERSION = "MA_CLOCK_ENTRY_V0790"
SCAN_FROM = 7.0
SCAN_TO = 3.0
LOOP_SECONDS = 0.5
BOOK_MAX_AGE_SECONDS = 6.0
_STATE = {"thread": None, "done": set(), "scans": 0, "registered": 0, "pushed": 0, "last_error": ""}
_LOCK = threading.Lock()
KST = dt.timezone(dt.timedelta(hours=9))


def scan_frames(now, frames, bar_close):
    """[(tf, end)] whose bar closes within SCAN_TO..SCAN_FROM seconds."""
    out = []
    for tf in frames:
        remain, end = bar_close(now, tf)
        if SCAN_TO <= remain <= SCAN_FROM:
            out.append((tf, end))
    return out


def last_trade_prices(rows, markets=None):
    """{market: Decimal price} from `/v1/ticker/all` rows (public last transaction price, any age)."""
    from decimal import Decimal, InvalidOperation
    out = {}
    for row in rows or ():
        try:
            code = str(row.get("market") or "")
            price = row.get("trade_price")
            if not code.startswith("KRW-") or price is None or (markets is not None and code not in markets):
                continue
            value = Decimal(str(price))
            if value > 0:
                out[code] = value
        except (AttributeError, InvalidOperation, TypeError, ValueError):
            continue
    return out


def with_tick(runner, book):
    """The vendor dispatcher adds the instrument tick size (`sr_tick_size`) before a book reaches a ledger; the same here."""
    book = dict(book)
    try:
        book.setdefault("sr_tick_size", None)
        if not book["sr_tick_size"]:
            book["sr_tick_size"] = (getattr(runner, "tick_sizes", {}) or {}).get(str(book.get("market", "")))
    except Exception:
        pass
    return book


def book_from_rest(data, now_ms):
    """Native book dict (same shape as the vendor `_rest_books`), stamped with the moment of the call."""
    from decimal import Decimal, InvalidOperation
    try:
        units = data.get("orderbook_units") or []
        if not units:
            return None

        def dec(x):
            return str(Decimal(str(x)))
        first = units[0]
        return {"market": str(data["market"]), "ask": dec(first["ask_price"]), "bid": dec(first["bid_price"]),
                "ask_size": dec(first["ask_size"]), "bid_size": dec(first["bid_size"]), "timestamp": int(now_ms),
                "bid_levels": [{"price": dec(u["bid_price"]), "size": dec(u["bid_size"])} for u in units[:15]]}
    except (AttributeError, InvalidOperation, KeyError, TypeError, ValueError):
        return None


def aligned_markets(history_of, symbols, prices, remain, policy, tf, now):
    """Symbols whose last-trade price satisfies the unchanged entry rule at `remain` seconds before the close."""
    hits = []
    for symbol in symbols:
        price = prices.get(symbol)
        if price is None:
            continue
        history = history_of(tf, symbol, now)
        if len(history) < 121:
            continue
        try:
            verdict = policy.upward_transition_on_forming(history, price, remain, ma120_down=policy.ma120_down_required('coin'))
        except Exception:
            continue
        if verdict.get("kind") == "REVERSAL_UP":
            hits.append((symbol, price))
    return hits


def stale_symbols(history_of, symbols, tf, now):
    """Symbols the rule cannot be checked on at this close: no closed-bar history newer than one frame (the same test `_prior_verified_closes` uses)."""
    out = []
    for symbol in symbols:
        try:
            if len(history_of(tf, symbol, now)) < 121:
                out.append(symbol)
        except Exception:
            out.append(symbol)
    return out


# ------------------------------------------------------------------ 0.3.37 closed-bar history refresh
# Evidence (PC 0.3.35/0.3.36, 12-19): the MA history (ma_v061_coin_runtime._HISTORY) is written only by the vendor candle scan. That scan pages up to 4 requests per coin
# for 50 coins x 4 frames (5m included although the owner stopped it), shares the IP-wide candle limiter with the preload supervisor / trend / research fetchers, and spent
# 74 % of its time waiting in the limiter: one pass took 40..66 minutes (scan_runs 11:29, 12:35, 13:14 ...). `_prior_verified_closes` accepts a history only up to one frame
# old, so the clock scan could check the rule at roughly one 30m close in three; the others were skipped silently and logged as 'NO_SYMBOL_MEETS_RULE'. The replay of the
# unchanged rule on public candles shows signals at exactly those closes (EGLD 04:00 / 06:30, TRUST 12:00 on 12-19). Fix: right after each close of an ACTIVE MA frame, ONE
# public candle request per coin of the vendor's own entry universe brings the just-closed bar; the bars are converted by the vendor's `point_in_time_bars` and stored the same
# way the vendor hook stores them, only when newer. No rule, threshold, order or fill changes.
REFRESH_EVERY = 3.0
REFRESH_FROM = 2.0          # seconds after a close
REFRESH_STOP_BEFORE = 40.0  # leave the last 40 s before the next close to the clock scan's own requests
HISTORY_KEEP = 125
_REFRESH = {"thread": None, "client": None, "fetched": 0, "stored": 0, "not_yet": 0, "short": 0, "failed": 0, "last_pass": {}, "last_error": ""}


def entry_universe(runner):
    """The vendor scan's own entry universe (entry_markets / tracked) without warning markets."""
    lock = getattr(runner, "_lock", None) or threading.Lock()
    with lock:
        allowed = getattr(getattr(runner, "ledger", None), "_allowed_new_markets", None)
        codes = list(getattr(runner, "entry_markets", ()) if allowed is not None else getattr(runner, "tracked", ()))
        warnings = set(getattr(runner, "market_warnings", ()) or ())
    return [c for c in codes if str(c).startswith("KRW-") and c not in warnings]


def refresh_due(now, tf, bar_close, seconds):
    """True while the newest close of `tf` is REFRESH_FROM..(frame - REFRESH_STOP_BEFORE) seconds old."""
    remain, _ = bar_close(now, tf)
    elapsed = seconds - remain
    return REFRESH_FROM <= elapsed <= seconds - REFRESH_STOP_BEFORE


_SHORT_SEEN = {}


def refresh_history(tf, now, codes, client, legacy, d_upbit):
    """For every code whose stored history does not end at the newest close of `tf`: one candle request, store when newer. Returns the number stored."""
    sec = d_upbit.SECONDS[tf]
    utc = now.astimezone(dt.timezone.utc)
    boundary = dt.datetime.fromtimestamp(int(utc.timestamp()) // sec * sec, dt.timezone.utc)
    stored = 0
    for code in codes:
        with legacy._HISTORY_LOCK:
            row = legacy._HISTORY.get((tf, code))
        if row and row[0] >= boundary:
            continue
        if _SHORT_SEEN.get((tf, code)) == boundary:
            continue                        # 0.3.37: a coin with too few bars (recent listing) is asked once per close, not every 3 s
        try:
            data = client.candles(code, tf, 200)
            _REFRESH["fetched"] += 1
        except Exception as exc:
            _REFRESH["failed"] += 1
            _REFRESH["last_error"] = type(exc).__name__
            continue
        bars = d_upbit.point_in_time_bars(data or [], tf, utc)
        if len(bars) < 122:
            _REFRESH["short"] += 1
            _SHORT_SEEN[(tf, code)] = boundary
            if len(_SHORT_SEEN) > 2000:
                _SHORT_SEEN.clear()
            continue
        stamp = bars[-1]["start"] + dt.timedelta(seconds=sec)
        if stamp < boundary:
            _REFRESH["not_yet"] += 1        # the exchange has not published the just-closed bar yet; the next pass asks again
            continue
        with legacy._HISTORY_LOCK:
            cur = legacy._HISTORY.get((tf, code))
            if cur is None or cur[0] < stamp:
                legacy._HISTORY[(tf, code)] = (stamp, tuple(dict(x) for x in bars[-HISTORY_KEEP:]))
                stored += 1
    _REFRESH["stored"] += stored
    return stored


def _refresh_loop(runner):
    import d_upbit
    import ma_v061_coin_runtime as legacy
    import ma_v067_coin_runtime as rt
    import strategy_pause_v0730 as pause
    while not runner.stop_event.is_set():
        try:
            if _REFRESH["client"] is None:
                _REFRESH["client"] = d_upbit.UpbitPublicClient()   # its own pacer lock; the IP-wide candle limiter is still shared (exchange rule)
            now = dt.datetime.now(KST)
            frames = pause.active_frames("coin", "ma", ("5m", "30m", "60m", "day"))
            codes = None
            for tf in frames:
                if not refresh_due(now, tf, rt._bar_close, d_upbit.SECONDS[tf]):
                    continue
                if codes is None:
                    codes = entry_universe(runner)
                started = time.monotonic()
                n = refresh_history(tf, now, codes, _REFRESH["client"], legacy, d_upbit)
                if n:
                    _REFRESH["last_pass"][tf] = {"at": now.isoformat(timespec="seconds"), "stored": n, "codes": len(codes), "seconds": round(time.monotonic() - started, 1)}
        except Exception as exc:
            _REFRESH["last_error"] = type(exc).__name__ + ":" + str(exc)[:80]
        runner.stop_event.wait(REFRESH_EVERY)


def ensure_refresh_started(runner):
    thread = _REFRESH.get("thread")
    if thread is not None and thread.is_alive():
        return False
    with _LOCK:
        thread = _REFRESH.get("thread")
        if thread is not None and thread.is_alive():
            return False
        thread = threading.Thread(target=_refresh_loop, args=(runner,), name="artitrade-ma-history-refresh-v0337", daemon=True)
        _REFRESH["thread"] = thread
    thread.start()
    return True


SCAN_LOG = []          # 0.3.33: the last scans with their outcome (frame, bar end, symbols, rule hits, registered, why nothing) for the diagnostics row
SCAN_LOG_MAX = 24


def _note_scan(tf, end, outcome, symbols=0, hits=0, registered=0, stale=0):
    row = {"tf": tf, "end": end.isoformat() if hasattr(end, "isoformat") else str(end), "outcome": outcome, "symbols": int(symbols), "hits": int(hits), "registered": int(registered),
           "stale": int(stale)}
    with _LOCK:
        SCAN_LOG.append(row)
        del SCAN_LOG[:-SCAN_LOG_MAX]
    return row


def clock_scan(runner, ledger, tf, end, now, rt, now_fn=None):
    """One frame, one bar end. `rt` = ma_v067_coin_runtime. Returns the number of candidates registered."""
    import ma_v061_coin_runtime as legacy
    policy = rt.policy
    remain, _ = rt._bar_close(now, tf)
    with legacy._HISTORY_LOCK:
        symbols = [s for (frame, s) in legacy._HISTORY.keys() if frame == tf and str(s).startswith("KRW-")]
    client = runner.client
    # Owner 2026-11-29: only while the connection is normal (network + exchange). A stream that is not alive means the cached values cannot be trusted.
    if not __import__("fresh_rule_v0680").alive("coin"):
        rt._record_v074_ma_observation("all", tf, end.isoformat(), "MA_CLOCK_SKIPPED_COIN_STREAM_NOT_ALIVE")
        _note_scan(tf, end, "SKIP_STREAM_NOT_ALIVE", len(symbols))
        return 0
    try:
        prices = last_trade_prices(client.tickers(), set(symbols))   # the exchange's CURRENT price of every KRW market, fetched now
    except Exception as exc:
        rt._record_v074_ma_observation("all", tf, end.isoformat(), "MA_CLOCK_SKIPPED_REST_TICKER_FAILED", {"error": type(exc).__name__})
        _note_scan(tf, end, "SKIP_REST_TICKER_FAILED", len(symbols))
        return 0
    if not prices:
        rt._record_v074_ma_observation("all", tf, end.isoformat(), "MA_CLOCK_SKIPPED_REST_TICKER_EMPTY")
        _note_scan(tf, end, "SKIP_REST_TICKER_EMPTY", len(symbols))
        return 0
    stale = stale_symbols(rt._prior_verified_closes, symbols, tf, now)
    if stale:
        # 0.3.37: a symbol whose closed bars are not up to date was skipped silently and the bar was reported as 'no symbol meets the rule'. Say it.
        rt._record_v074_ma_observation("all", tf, end.isoformat(), "MA_CLOCK_HISTORY_STALE",
                                       {"stale": len(stale), "symbols": len(symbols), "sample": stale[:5], "not_an_order": True})
    hits = aligned_markets(rt._prior_verified_closes, symbols, prices, remain, policy, tf, now)
    if not hits:
        outcome = ("NO_VERIFIED_HISTORY" if not symbols else "HISTORY_STALE" if len(stale) == len(symbols) else "NO_SYMBOL_MEETS_RULE")
        _note_scan(tf, end, outcome, len(symbols), 0, 0, len(stale))
        return 0
    codes = [s for s, _ in hits]
    try:
        raw = client.orderbooks(codes)
    except Exception as exc:
        rt._record_v074_ma_observation("all", tf, end.isoformat(), "MA_CLOCK_REST_BOOK_FAILED", {"error": type(exc).__name__})
        _note_scan(tf, end, "SKIP_REST_BOOK_FAILED", len(symbols), len(hits))
        return 0
    registered = 0
    clock = now_fn or (lambda: dt.datetime.now(KST))
    stamp_ms = int(clock().timestamp() * 1000)
    books = {}
    for data in raw or ():
        book = book_from_rest(data, stamp_ms)
        if book:
            books[book["market"]] = with_tick(runner, book)
    if not hasattr(ledger, "_ma_v067_live_ticks"):
        ledger._ma_v067_live_ticks = {}
    for symbol, price in hits:
        book = books.get(symbol)
        if book is None:
            continue
        ledger._ma_v067_live_ticks[symbol] = (price, time.monotonic())  # a public exchange price fetched just now
        before = len(getattr(ledger, "_ma_v067_up_keys", ()))
        try:
            rt._new_up_candidate(ledger, book, clock())
        except Exception as exc:
            rt._record_v074_ma_observation(symbol, tf, end.isoformat(), "OPERATIONAL_MA_CLOCK_" + type(exc).__name__)
            continue
        if len(getattr(ledger, "_ma_v067_up_keys", ())) > before:
            registered += 1
            _push(ledger, book)
    with _LOCK:
        _STATE["scans"] += 1
        _STATE["registered"] += registered
    _note_scan(tf, end, "REGISTERED" if registered else "HITS_NOT_REGISTERED", len(symbols), len(hits), registered)
    return registered


def _push(ledger, book):
    """Hand a book to the native process_book (fills a waiting order, runs exits)."""
    try:
        ledger.process_book(dict(book), dt.datetime.now(KST))
        with _LOCK:
            _STATE["pushed"] += 1
    except Exception as exc:  # the native path reports its own failures
        _STATE["last_error"] = type(exc).__name__ + ":" + str(exc)[:80]


def pending_markets(ledger):
    try:
        with ledger.lock, ledger.connect() as c:
            return [str(r[0]) for r in c.execute("SELECT DISTINCT market FROM orders WHERE status='PENDING'").fetchall()]
    except Exception:
        return []


def push_pending(runner, ledger, now_ts=None):
    """Newest book of every market with a PENDING MA order goes to process_book now (received <= 6 s old, else one REST snapshot)."""
    markets = pending_markets(ledger)
    if not markets:
        return 0
    now_ts = time.time() if now_ts is None else now_ts
    need = []
    sent = 0
    for market in markets:
        try:
            with runner._lock:
                book = (getattr(runner, "last_book", {}) or {}).get(market)
        except Exception:
            book = None
        stamp = book.get("timestamp") if isinstance(book, dict) else None
        if isinstance(stamp, (int, float)) and abs(now_ts - stamp / 1000.0) <= BOOK_MAX_AGE_SECONDS:
            _push(ledger, with_tick(runner, book))
            sent += 1
        else:
            need.append(market)
    if need:
        try:
            stamp_ms = int(time.time() * 1000)
            for data in runner.client.orderbooks(need):
                book = book_from_rest(data, stamp_ms)
                if book:
                    _push(ledger, with_tick(runner, book))
                    sent += 1
        except Exception as exc:
            _STATE["last_error"] = type(exc).__name__
    return sent


def bridge_stream_alive(runner, fresh=None):
    """0.3.30 (PC EXE): tell `fresh_rule_v0680` that the coin stream is alive, from the runner's own last-frame time.

    On the phone the build patches the vendor receiver to call `fresh_rule_v0680.touch('coin')`. The PC runs the unpatched bundled core, so nobody called it, `alive('coin')`
    stayed False for ever and every clock scan was skipped with MA_CLOCK_SKIPPED_COIN_STREAM_NOT_ALIVE (91 rows 12-16 23:00 .. 12-18 10:30, no coin MA entry since 12-16 15:59).
    The vendor already keeps `_ws_connected` and `_ws_last_frame` (monotonic time of the last frame) on the runner; this only forwards them. Nothing is invented: a closed or silent
    socket sets no heartbeat. Returns True when a heartbeat was forwarded."""
    try:
        last = getattr(runner, "_ws_last_frame", 0.0)
        if not getattr(runner, "_ws_connected", False) or not isinstance(last, (int, float)) or isinstance(last, bool) or last <= 0.0:
            return False
        if fresh is None:
            import fresh_rule_v0680 as fresh
        fresh.touch("coin", float(last))
        return True
    except Exception:
        return False


def _loop(runner):
    import ma_v067_coin_runtime as rt
    import strategy_pause_v0730 as pause
    while not runner.stop_event.is_set():
        try:
            bridge_stream_alive(runner)
            ledger = getattr(runner, "ma_ledger", None)
            if ledger is not None:
                now = dt.datetime.now(KST)
                frames = pause.active_frames("coin", "ma", ("5m", "30m", "60m", "day"))
                for tf, end in scan_frames(now, frames, rt._bar_close):
                    key = (tf, end.isoformat())
                    with _LOCK:
                        if key in _STATE["done"]:
                            continue
                        _STATE["done"].add(key)
                        if len(_STATE["done"]) > 400:
                            _STATE["done"] = set(sorted(_STATE["done"])[-100:])
                    clock_scan(runner, ledger, tf, end, now, rt)
                push_pending(runner, ledger)
        except Exception as exc:
            _STATE["last_error"] = type(exc).__name__ + ":" + str(exc)[:80]
        runner.stop_event.wait(LOOP_SECONDS)


def ensure_started(runner):
    """One thread per runner; safe to call on every tick."""
    thread = _STATE.get("thread")
    if thread is not None and thread.is_alive():
        return False
    with _LOCK:
        thread = _STATE.get("thread")
        if thread is not None and thread.is_alive():
            return False
        thread = threading.Thread(target=_loop, args=(runner,), name="artitrade-ma-clock-entry-v0790", daemon=True)
        _STATE["thread"] = thread
    thread.start()
    ensure_refresh_started(runner)
    return True


def stats():
    with _LOCK:
        out = {k: _STATE[k] for k in ("scans", "registered", "pushed", "last_error")}
        out["recent"] = list(SCAN_LOG[-8:])
        out["history_refresh"] = {k: _REFRESH[k] for k in ("fetched", "stored", "not_yet", "short", "failed", "last_error")}
        out["history_refresh"]["last_pass"] = dict(_REFRESH["last_pass"])
        return out
