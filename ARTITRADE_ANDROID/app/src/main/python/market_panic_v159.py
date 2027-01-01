"""1.5.9 (owner 2026-12-12): 마켓패닉 as a formal PAPER strategy of the coin market (it takes the place of the coin MarketTrend entries; stock strategies are untouched).
Rules: market_panic_engine_v159; ledger and screen record: market_panic_ledger_v159.

One low-priority daemon thread, started once with the runtime (`start(root)`), no key, no order endpoint, no lock of any other strategy (the same construction as swap_v133):
* once per closed UTC day (09:00 KST + 3 minutes) it reads the daily candles of the 100 KRW markets with the highest 24 h trading value (Upbit public API; the BTC market always inside; stable coins never) - the first time 800 days per
  coin, afterwards only the missing days (cached in the ledger file) - runs `market_panic_engine_v159.scan` for every closed day it has not processed yet and writes the events and the new engine state in ONE transaction;
* new orders / entries are created only for the LATEST closed day and only when the scan runs within 2 hours of the close; a missed day is still processed for the exits and the fills of resting orders (from the candles);
* a stopped strategy (strategy_pause_v0730 'coin/panic') or an unreadable delisting-warning list creates no new order; held positions keep their exits;
* every 60 s the latest price of the open positions is stored for the screen (display only, never part of a decision).
The strategy opens NO real order: real broker orders stay disabled (PAPER only). Failures are counted and swallowed: a fetch problem delays the scan (retry every 60 s, longer after repeated failures) and never reaches another strategy.
"""
from __future__ import annotations

import datetime as dt
import json
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

import market_panic_engine_v159 as E
import market_panic_ledger_v159 as LG

VERSION = "MARKET_PANIC_V159"
UTC = dt.timezone.utc
UPBIT = "https://api.upbit.com"
UNIVERSE_N = 100
SCAN_DELAY_S = 180
ORDER_WINDOW_S = 7200
LATE_MAX_S = 20 * 3600                                                          # 1.7.0: a scan up to 20 h after the close still places the PANIC orders (valid the whole next day)
POLL_S = 30.0
MARK_EVERY_S = 60.0
REQUEST_GAP = 0.165
NOT_TRADED_BASES = ("USDT", "USDC", "USDE", "DAI", "TUSD", "FDUSD", "USDGO", "USD1", "PYUSD", "USDG", "RLUSD", "USDS")   # 0.4.3: every dollar coin listed on 2027-01-01
_STATE = {"thread": None, "stop": False, "root": None}
_LIVE = {}


class FetchError(RuntimeError):
    pass


def _get(url, timeout=12.0):
    req = urllib.request.Request(url, headers={"User-Agent": "ARTITRADE-paper-panic/1.5.9", "Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except (urllib.error.URLError, OSError, ValueError) as exc:
        raise FetchError(type(exc).__name__ + ": " + str(exc)[:100]) from exc


def _f(x, default=None):
    try:
        v = float(x)
        return v if v == v and abs(v) != float("inf") else default
    except (TypeError, ValueError):
        return default


def parse_days(rows, today):
    """Upbit daily candles (newest first) -> [(day, o, h, l, c, volume, value)] ascending, CLOSED days (< today) only."""
    out = []
    for r in rows or []:
        try:
            d = dt.datetime.strptime(str(r["candle_date_time_utc"])[:19], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=UTC)
            day = int(d.timestamp() // 86400)
            o, h, l, c = (_f(r[k]) for k in ("opening_price", "high_price", "low_price", "trade_price"))
            vol, val = _f(r.get("candle_acc_trade_volume"), 0.0), _f(r.get("candle_acc_trade_price"), 0.0)
        except (KeyError, ValueError, TypeError):
            continue
        if day >= today or None in (o, h, l, c) or min(o, h, l, c) <= 0 or h < l:
            continue
        out.append((day, o, h, l, c, vol, val))
    out.sort()
    return out


def parse_universe(markets, tickers, n=UNIVERSE_N):
    krw = {m["market"] for m in markets if str(m.get("market", "")).startswith("KRW-") and str(m.get("market"))[4:] not in NOT_TRADED_BASES}
    rows = [(float(t.get("acc_trade_price_24h") or 0.0), t["market"]) for t in tickers if t.get("market") in krw]
    rows.sort(reverse=True)
    return [m for _v, m in rows[:n]]


class Source:
    """The network side, replaceable in tests."""

    def universe(self, n=UNIVERSE_N):
        markets = _get(UPBIT + "/v1/market/all?isDetails=false")
        names = [m["market"] for m in markets if str(m.get("market", "")).startswith("KRW-")]
        tickers = []
        for i in range(0, len(names), 100):
            time.sleep(REQUEST_GAP)
            tickers += _get(UPBIT + "/v1/ticker?markets=" + ",".join(names[i:i + 100]))
        return parse_universe(markets, tickers, n)

    def days(self, market, today, missing):
        """The closed daily candles of `market`: `missing` = number of days to read (<= HISTORY_DAYS), newest first from today-1, paged by 200."""
        out, to = [], None
        while len(out) < missing:
            q = {"market": market, "count": min(200, missing - len(out) + 1)}
            if to:
                q["to"] = to
            time.sleep(REQUEST_GAP)
            page = _get(UPBIT + "/v1/candles/days?" + urllib.parse.urlencode(q))
            if not page:
                break
            out += page
            to = page[-1]["candle_date_time_utc"] + "Z"
            if len(page) < q["count"]:
                break
        return parse_days(out, today)

    def live_opens(self, markets):
        import upbit_dead_market_v162 as _dead                          # 1.6.3: one delisted market must not blind the whole batch
        out = {}
        for t in _dead.fetch_batched(_get, UPBIT + "/v1/ticker", list(markets), 100):
            v = _f(t.get("opening_price"))
            if v:
                out[t["market"]] = v
        return out

    def warned_markets(self):
        import coin_warning_v141 as W
        time.sleep(REQUEST_GAP)
        rows = _get(UPBIT + "/v1/market/all?isDetails=true")
        if not isinstance(rows, list):
            raise FetchError("market list is not a list")
        return W.parse_warned(rows)

    def marks(self, markets):
        import upbit_dead_market_v162 as _dead
        out = {}
        if markets:
            for t in _dead.fetch_batched(_get, UPBIT + "/v1/ticker", list(markets), 100):
                out[t["market"]] = _f(t.get("trade_price"))
        return out


def gather(src, ledger, today, keep):
    """Daily candles of the universe (+ every market that holds a position / waits with an order), from the ledger cache plus the missing days. Returns {market: ascending rows}."""
    uni = src.universe()
    markets = list(dict.fromkeys(["KRW-BTC"] + uni + [m for m in keep if m.startswith("KRW-")]))
    out = {}
    for m in markets:
        have = ledger.bars(m)
        last = have[-1][0] if have else None
        missing = E.HISTORY_DAYS if (last is None or len(have) < E.MIN_ROWS_PANIC or today - 1 - last > 190) else max(0, today - 1 - last)
        rows = have
        if missing > 0:
            try:
                new = src.days(m, today, missing)
            except FetchError:
                new = []
            if new:
                ledger.save_bars(m, new)
                by = {r[0]: r for r in have}
                by.update({r[0]: r for r in new})
                rows = [by[d] for d in sorted(by)][-E.HISTORY_DAYS:]
        if rows:
            out[m] = rows
    if "KRW-BTC" not in out or len(out["KRW-BTC"]) < E.MIN_ROWS_REL:
        raise FetchError("BTC daily history too short")
    if len(out) < 0.8 * len(markets):
        raise FetchError("only %d of %d markets answered" % (len(out), len(markets)))
    return out


def run_days(root, ledger, state, src, now=None, krw=None, live=None):
    """Process every closed day not processed yet. Returns the number of days processed."""
    now = now or dt.datetime.now(UTC)
    today = int(now.timestamp() // 86400)
    last_closed = today - 1
    first = last_closed if state.get("last_day") is None else state["last_day"] + 1
    if first > last_closed:
        return 0
    keep = {p["market"] for p in state["open"]} | {o["market"] for o in state["pending"]}
    try:                                                                        # 1.6.5: the trend sleeve's open positions and profit belong to this account (cap, cash, equity)
        import panic_account_v164 as _pa
        state["trend"] = _pa.trend_summary(root)
        keep |= {p["market"] for p in state["trend"]["open"]}
    except Exception:
        state.setdefault("trend", {"open": [], "realized": 0})
    if krw is None:
        krw = gather(src, ledger, today, keep)
        try:
            live = src.live_opens(list(krw))
        except Exception:
            live = {}
    try:
        import strategy_pause_v0730 as SP
        paused = SP.is_paused("coin", "panic")
    except Exception:
        paused = False
    try:
        warned = set(src.warned_markets())
        warn_ok = True
    except Exception:
        warned, warn_ok = set(), False                                          # an unreadable list blocks the new orders (fail closed)
    age = now.timestamp() - today * 86400
    in_window = age <= LATE_MAX_S
    late = age > ORDER_WINDOW_S
    import panic_filler_v167 as PF
    fill_marks = {}
    try:                                                                        # 1.6.7: the market price a yielding FILL position is sold at
        fill_mk = [p["market"] for p in state["open"] if p.get("sleeve") == "FILL"]
        fill_marks = {m: v for m, v in src.marks(fill_mk).items() if v} if fill_mk else {}
    except Exception:
        fill_marks = {}
    n = 0
    with PF.LOCK:                                                               # the FILL thread writes the same account state: re-read it inside the lock, then scan and write
        fresh = ledger.load_state()
        if fresh:
            state.clear()
            state.update(fresh)
        try:
            import panic_account_v164 as _pa2
            state["trend"] = _pa2.trend_summary(root)
        except Exception:
            state.setdefault("trend", {"open": [], "realized": 0})
        n = _scan_days(root, ledger, state, krw, live, first, last_closed, in_window, warn_ok, paused, warned, fill_marks, late)
    return n


def _scan_days(root, ledger, state, krw, live, first, last_closed, in_window, warn_ok, paused, warned, fill_marks, late):
    n = 0
    for day in range(first, last_closed + 1):
        bars, opens = {}, {}
        for m, rows in krw.items():
            cut = [r for r in rows if r[0] <= day]
            if cut:
                bars[m] = cut[-E.HISTORY_DAYS:]
            nxt = [r for r in rows if r[0] == day + 1]
            if nxt:
                opens[m] = nxt[0][1]
        real_open = dict(opens)
        if day == last_closed:
            opens.update(live or {})
        create = (day == last_closed) and in_window and warn_ok and not paused
        ev = E.scan(state, day, bars, opens, create_orders=create, entries=not paused, blocked=warned, marks=fill_marks, late=(late and day == last_closed), limit_open=real_open)
        if not ledger.apply(state, ev):
            raise FetchError("ledger write failed: " + ledger.last_error)
        _record_times(ledger, ev)
        n += 1
    return n


def _record_times(ledger, ev):
    """1.7.6: the real instant of every entry / exit (5-minute candles; evidence only). PANIC fills = first 5-minute bar through the limit; REL = the moment of the market buy (the scan);
    a 14 / 30-day exit is exact (the close); a trailing exit is the first 5-minute bar of the day that reached the trail level."""
    import real_times_v176 as RT
    for e in ev:
        try:
            if e.get("type") == "ENTRY" and e.get("side") == "PANIC":
                ts = RT.first_touch(RT.upbit_5m(_get, e["market"], e["day"]), "PANIC", float(e["limit"]), int(e["day"]))
                if ts:
                    ledger.set_times(e["id"], entry_at=ts)
            elif e.get("type") == "ENTRY" and e.get("side") == "REL":
                ledger.set_times(e["id"], entry_at=int(time.time()))
            elif e.get("type") == "EXIT":
                kind = e.get("kind")
                t = RT.exit_time(kind, e["day"])
                if t is None and kind in ("TRAIL", "STOP_20"):
                    level = float(e["price"]) / (1.0 - E.PANIC_SLIP)
                    t = RT.first_low_at_or_below(RT.upbit_5m(_get, e["market"], e["day"]), level, int(e["day"]))
                if t:
                    ledger.set_times(e["id"], exit_at=t)
        except Exception:
            continue


def _status(root, **kw):
    _LIVE.update(kw)
    kw = dict(_LIVE)
    kw.setdefault("version", VERSION)
    try:
        p = Path(root) / "coin" / "panic" / LG.STATUS_FILE
        p.parent.mkdir(parents=True, exist_ok=True)
        kw["at"] = int(time.time())
        tmp = str(p) + ".tmp"
        Path(tmp).write_text(json.dumps(kw, ensure_ascii=False), encoding="utf-8")
        Path(tmp).replace(p)
    except OSError:
        pass


def _loop(root):
    """The ledger and the source are created INSIDE the guarded loop; every pass writes panic_status.json (the thread is alive, the last scan, the last error)."""
    ledger = None
    src = None
    fails = 0
    last_mark = 0.0
    last_alive = 0.0
    while not _STATE["stop"]:
        try:
            if ledger is None:
                ledger = LG.Ledger(root)
            if src is None:
                src = Source()
            now = dt.datetime.now(UTC)
            state = ledger.load_state() or E.new_state()
            today = int(now.timestamp() // 86400)
            due = (now.timestamp() - today * 86400) >= SCAN_DELAY_S and (state.get("last_day") is None or state["last_day"] < today - 1)
            if due:
                _status(root, last_attempt_at=int(time.time()))
                n = run_days(root, ledger, state, src, now)
                fails = 0
                _status(root, ok=True, error="", fails=0, last_day=state.get("last_day"), days=n, errors=ledger.errors, last_scan_at=int(time.time()))
            if time.time() - last_mark >= MARK_EVERY_S:
                last_mark = time.time()
                state = ledger.load_state()
                if state and state.get("open"):
                    px = src.marks([p["market"] for p in state["open"]])
                    marks = {p["id"]: (px[p["market"]], time.time()) for p in state["open"] if px.get(p["market"])}
                    ledger.update_marks(marks)
            if time.time() - last_alive >= MARK_EVERY_S:
                last_alive = time.time()
                _status(root, alive=True, thread="market_panic_v159", version=VERSION, pending=len(state.get("pending") or []) if state else 0,
                        open=len(state.get("open") or []) if state else 0, last_day=(state or {}).get("last_day"))
            time.sleep(POLL_S)
        except Exception as exc:                                                # nothing may leave this thread
            fails += 1
            _status(root, ok=False, error=type(exc).__name__ + ": " + str(exc)[:120], fails=fails, alive=True)
            time.sleep(min(60.0 * (2 ** min(fails, 4)), 900.0))


def start(root):
    """Idempotent: one daemon thread per process; a thread that has died is started again by the next call."""
    if root is None or (_STATE["thread"] is not None and _STATE["thread"].is_alive()):
        return False
    _STATE["stop"] = False
    _STATE["root"] = str(root)
    t = threading.Thread(target=_loop, args=(root,), name="market_panic_v159", daemon=True)
    _STATE["thread"] = t
    t.start()
    return True
