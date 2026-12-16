"""1.3.3 (owner 2026-12-06): the 스와핑 (swapping) strategy as a formal PAPER strategy of the coin market. Rules: swap_engine_v133; ledger: swap_ledger_v133; screen record: swap_hub_v133.

One low-priority daemon thread, started once with the runtime (`start(root)`), no key, no order endpoint, no lock of any other strategy:
* once per closed UTC day (09:00 KST + 3 minutes) it reads the daily candles of the 60 KRW markets with the highest 24 h trading value (Upbit public API, the BTC market always inside) and of the Bybit USDT perpetual of
  the same coin (the short leg), runs `swap_engine_v133.scan` for every closed day it has not processed yet and writes the events and the new engine state in ONE transaction (swap_ledger_v133);
* new resting orders are created only for the LATEST closed day and only when the scan runs within 2 hours of the close (an app started at 14:00 places its first orders the next day): a day the app was not running is never filled in afterwards as a new signal (existing orders and positions are still settled, marked `late`);
* a stopped strategy (strategy_pause_v0730 'coin/swap') creates no new order; held positions keep their exits;
* every 60 s the latest price of the open positions is stored for the screen (display only, never part of a decision).
Costs are the research's (model costs, see swap_engine_v133): a paper fill is the research fill rule on the finished daily candle, not a live quote. The strategy opens NO real order: real broker orders stay disabled.
Failures are counted and swallowed: a fetch problem delays the scan (retry every 60 s, longer after repeated failures) and never reaches another strategy.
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

import swap_engine_v133 as E
import swap_ledger_v133 as LG

VERSION = "SWAP_V133"
HOUR_CANDLES = 72                       # 1.4.0: hourly candles read for a late order (the valid day is at most 3 days back)
UTC = dt.timezone.utc
UNIVERSE_N = 60                         # the research list had 60 coins; the program's top-50 limit stays for every OTHER strategy (owner 2026-12-06)
SCAN_DELAY_S = 180                      # the daily candle is final a little after 00:00 UTC
ORDER_WINDOW_S = 7200                   # a scan later than 2 h after the close creates no new order (an order placed at 14:00 must not be judged on the low of 03:00)
POLL_S = 30.0
MARK_EVERY_S = 60.0
REQUEST_GAP = 0.165                     # Upbit public quotation limit: well below 10 requests a second
UPBIT = "https://api.upbit.com"
NOT_TRADED_BASES = ("USDT", "USDC", "USDE", "DAI", "TUSD", "FDUSD")
STATUS_FILE = "swap_status.json"
_STATE = {"thread": None, "stop": False, "root": None}
_LIVE = {}                              # 1.4.0: what swap_status.json says (the thread is alive, the last scan, the last error)


class FetchError(RuntimeError):
    pass


def _get(url, timeout=12.0):
    req = urllib.request.Request(url, headers={"User-Agent": "ARTITRADE-paper-swap/1.3.3", "Accept": "application/json"})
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


# ------------------------------------------------------------------ data (pure parsers are tested, the network calls are thin)
def parse_universe(markets, tickers, n=UNIVERSE_N):
    """The n KRW markets with the highest 24 h trade value; stable coins never."""
    krw = {m["market"] for m in markets if str(m.get("market", "")).startswith("KRW-") and str(m.get("market"))[4:] not in NOT_TRADED_BASES}
    rows = [(float(t.get("acc_trade_price_24h") or 0.0), t["market"]) for t in tickers if t.get("market") in krw]
    rows.sort(reverse=True)
    return [m for _v, m in rows[:n]]


def parse_upbit_days(rows, today):
    """Upbit daily candles (newest first) -> [(utc_day, o, h, l, c)] ascending, only CLOSED days (< today)."""
    out = []
    for r in rows or []:
        try:
            d = dt.datetime.strptime(str(r["candle_date_time_utc"])[:19], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=UTC)
            day = int(d.timestamp() // 86400)
            o, h, l, c = (_f(r[k]) for k in ("opening_price", "high_price", "low_price", "trade_price"))
        except (KeyError, ValueError, TypeError):
            continue
        if day >= today or None in (o, h, l, c) or min(o, h, l, c) <= 0 or h < l:
            continue
        out.append((day, o, h, l, c))
    out.sort()
    return out


def parse_upbit_hours(rows):
    """Upbit 60-minute candles (newest first) -> [(start_epoch, o, h, l, c)] ascending."""
    out = []
    for r in rows or []:
        try:
            t = int(dt.datetime.strptime(str(r["candle_date_time_utc"])[:19], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=UTC).timestamp())
            o, h, l, c = (_f(r[k]) for k in ("opening_price", "high_price", "low_price", "trade_price"))
        except (KeyError, ValueError, TypeError):
            continue
        if None in (o, h, l, c) or min(o, h, l, c) <= 0 or h < l:
            continue
        out.append((t, o, h, l, c))
    out.sort()
    return out


def partial_bar(hours, day, late_at):
    """(o, h, l, c) of the valid day `day` made only of the hours that START after the placement of a late order (the hour of the placement itself is left out: conservative), or None."""
    first = max(day * 86400, (int(late_at) // 3600 + 1) * 3600)
    seq = [x for x in hours if first <= x[0] < (day + 1) * 86400]
    if not seq:
        return None
    return seq[0][1], max(x[2] for x in seq), min(x[3] for x in seq), seq[-1][4]


def parse_bybit_days(bars, today):
    out = []
    for b in bars or []:
        day = int(b["start"].timestamp() // 86400)
        if day >= today:
            continue
        out.append((day, float(b["open"]), float(b["high"]), float(b["low"]), float(b["close"])))
    out.sort()
    return out


def funding_pct(history, t_in, t_out):
    """Percent a SHORT receives over (t_in, t_out]: the sum of the funding rates paid in that period (research: capshort2.funding_sum)."""
    total = 0.0
    for r in history or []:
        ts = int(r["ts"])
        if t_in < ts <= t_out:
            total += float(r["rate"])
    return 100.0 * total


def spread_pct(book):
    try:
        u = book["orderbook_units"][0]
        bid, ask = float(u["bid_price"]), float(u["ask_price"])
        return 100.0 * (ask - bid) / ((ask + bid) / 2.0) if bid > 0 and ask >= bid else None
    except (KeyError, IndexError, TypeError, ValueError):
        return None


class Source:
    """The network side, replaceable in tests."""

    def __init__(self):
        import bybit_public_v108 as B
        self.B = B

    def live_opens(self, held):
        """The open of the current UTC day (= 09:00 KST) of every held market: Upbit ticker `opening_price`, Bybit daily kline of today."""
        out = {}
        longs = [m for m in held if m.startswith("KRW-")]
        import upbit_dead_market_v162 as _dead                          # 1.6.3: one delisted market must not blind the whole batch
        for t in _dead.fetch_batched(_get, UPBIT + "/v1/ticker", longs, 100):
            v = _f(t.get("opening_price"))
            if v:
                out[("LONG", t["market"])] = v
        for m in longs:
            try:
                time.sleep(0.12)
                obj = self.B.get_json("/v5/market/kline", {"category": "linear", "symbol": perp_symbol(m), "interval": "D", "limit": 1})
                row = ((obj.get("result") or {}).get("list") or [None])[0]
                if row:
                    out[("SHORT", m)] = float(row[1])                         # [startMs, open, ...] newest first: the forming day
            except Exception:
                pass
        return out

    def universe(self, n=UNIVERSE_N):
        markets = _get(UPBIT + "/v1/market/all?isDetails=false")
        names = [m["market"] for m in markets if str(m.get("market", "")).startswith("KRW-")]
        tickers = []
        for i in range(0, len(names), 100):
            time.sleep(REQUEST_GAP)
            tickers += _get(UPBIT + "/v1/ticker?markets=" + ",".join(names[i:i + 100]))
        return parse_universe(markets, tickers, n)

    def upbit_days(self, market, today, count=200):
        time.sleep(REQUEST_GAP)
        return parse_upbit_days(_get(UPBIT + "/v1/candles/days?" + urllib.parse.urlencode({"market": market, "count": count})), today)

    def perp_symbols(self):
        return {r["symbol"] for r in self.B.fetch_tickers()}

    def bybit_days(self, symbol, today, count=200):
        time.sleep(0.12)
        return parse_bybit_days(self.B.fetch_klines(symbol, "day", count), today)

    def hour_candles(self, market, count=HOUR_CANDLES):
        time.sleep(REQUEST_GAP)
        return parse_upbit_hours(_get(UPBIT + "/v1/candles/minutes/60?" + urllib.parse.urlencode({"market": market, "count": count})))

    def warned_markets(self):
        """The KRW markets under a delisting warning (Upbit `market/all?isDetails=true`); raises FetchError when the list cannot be read."""
        import coin_warning_v141 as W
        time.sleep(REQUEST_GAP)
        rows = _get(UPBIT + "/v1/market/all?isDetails=true")
        if not isinstance(rows, list):
            raise FetchError("market list is not a list")
        return W.parse_warned(rows)

    def spreads(self, markets):
        out = {}
        for i in range(0, len(markets), 30):
            time.sleep(REQUEST_GAP)
            try:
                for book in _get(UPBIT + "/v1/orderbook?markets=" + ",".join(markets[i:i + 30])):
                    s = spread_pct(book)
                    if s is not None:
                        out[book["market"]] = max(0.0, s)
            except FetchError:
                pass
        return out

    def funding_history(self, symbol, t_in, t_out):
        time.sleep(0.12)
        obj = self.B.get_json("/v5/market/funding/history", {"category": "linear", "symbol": symbol, "startTime": int(t_in * 1000), "endTime": int(t_out * 1000), "limit": 200})
        return [{"ts": int(r["fundingRateTimestamp"]) // 1000, "rate": float(r["fundingRate"])} for r in ((obj.get("result") or {}).get("list") or [])]

    def five_min(self, side, market, day):
        """1.7.6: the 5-minute candles of the UTC day of a LONG / FLUSH (Upbit) or SHORT (Bybit perpetual) leg."""
        import real_times_v176 as RT
        if str(side).upper() == "SHORT":
            return RT.bybit_5m(self.B, perp_symbol(market), day)
        return RT.upbit_5m(_get, market, day)

    def marks(self, longs, shorts):
        out = {}
        if longs:
            import upbit_dead_market_v162 as _dead
            for t in _dead.fetch_batched(_get, UPBIT + "/v1/ticker", longs, 100):
                out[t["market"]] = _f(t.get("trade_price"))
        for sym in shorts:
            try:
                row = self.B.fetch_ticker(sym)
                if row:
                    out["BYBIT:" + sym] = float(row["last"])
            except Exception:
                pass
        return out


def perp_symbol(market):
    return market[4:] + "USDT"


# ------------------------------------------------------------------ the daily run
def gather(src, today, held, pending_markets):
    """Daily candles of the universe (+ every market that holds a position / waits with an order) and of their perpetuals. Returns (krw, perp, order, spreads)."""
    uni = src.universe()
    markets = list(dict.fromkeys(["KRW-BTC"] + uni + [m for m in held | pending_markets if m.startswith("KRW-")]))
    krw, perp = {}, {}
    for m in markets:
        rows = None
        for attempt in (0, 1):                                              # 1.4.0: one market that answers with an error (a delisted held coin) no longer stops the whole scan
            try:
                rows = src.upbit_days(m, today)
                break
            except FetchError:
                rows = None
        if rows:
            krw[m] = rows
    if "KRW-BTC" not in krw or len(krw["KRW-BTC"]) < E.REGIME_DAYS + 1:
        raise FetchError("BTC daily history too short")
    if len(krw) < 0.8 * len(markets):
        raise FetchError("only %d of %d markets answered" % (len(krw), len(markets)))
    syms = src.perp_symbols()
    for m in markets:
        s = perp_symbol(m)
        if s in syms and m in krw:
            try:
                rows = src.bybit_days(s, today)
            except Exception:
                rows = []
            if rows:
                perp[m] = rows
    order = {m: i for i, m in enumerate(uni)}
    return krw, perp, order, src.spreads(uni)


def run_days(root, ledger, state, src, now=None, krw=None, perp=None, order=None, spreads=None, live_opens=None):
    """Process every closed day not processed yet. Returns the number of days processed."""
    now = now or dt.datetime.now(UTC)
    today = int(now.timestamp() // 86400)
    last_closed = today - 1
    first = last_closed if state.get("last_day") is None else state["last_day"] + 1
    if first > last_closed:
        return 0
    book = E.Book(state=state["book"])
    held = {p["market"] for p in book.open}
    pend = {o["market"] for o in state["pending"]}
    if krw is None:
        krw, perp, order, spreads = gather(src, today, held, pend)
        try:
            live_opens = src.live_opens(held | pend)                         # 1.4.0: also the coins of the resting orders (one can be filled and decided at the same close)
        except Exception:
            live_opens = {}
    try:
        import strategy_pause_v0730 as SP
        paused = SP.is_paused("coin", "swap")
    except Exception:
        paused = False
    try:                                                                    # 1.4.1: a coin under a delisting warning is not bought; an unreadable list blocks the new long orders (fail closed, exits untouched)
        warned = set(src.warned_markets())
    except Exception:
        warned = E.BLOCK_ALL
    in_window = (now.timestamp() - today * 86400) <= ORDER_WINDOW_S
    late_at = None if in_window else now.timestamp()                       # 1.4.0: a scan after the order window still places the orders; they are judged on the hours after the placement
    hours_cache = {}
    hist_cache = {}

    def funding(market, t_in, t_out):
        key = (market, t_in, t_out)
        if key not in hist_cache:
            try:
                hist_cache[key] = funding_pct(src.funding_history(perp_symbol(market), t_in, t_out), t_in, t_out)
            except Exception:
                hist_cache[key] = 0.0
        return hist_cache[key]

    import swap_filler_v168 as SF
    fill_marks = {}
    try:                                                                    # 1.6.8: the market price a yielding FILL position is sold at
        fill_mk = [p["market"] for p in book.open if p["side"] == E.FILL]
        fill_marks = {m: v for m, v in src.marks(fill_mk, []).items() if v} if fill_mk else {}
    except Exception:
        fill_marks = {}
    with SF.LOCK:                                                           # the FILL thread writes the same account state: re-read it inside the lock, then scan and write
        fresh = ledger.load_state()
        if fresh:
            state.clear()
            state.update(fresh)
        return _scan_days(ledger, state, krw, perp, first, last_closed, spreads, funding, order, live_opens, paused, warned, late_at, in_window, hours_cache, src, fill_marks)


def _scan_days(ledger, state, krw, perp, first, last_closed, spreads, funding, order, live_opens, paused, warned, late_at, in_window, hours_cache, src, fill_marks):
    n = 0
    for day in range(first, last_closed + 1):
        k = {m: [r for r in rows if r[0] <= day] for m, rows in krw.items()}
        p = {m: [r for r in rows if r[0] <= day] for m, rows in (perp or {}).items()}
        opens = {}
        for m, rows in krw.items():
            nxt = [r for r in rows if r[0] == day + 1]
            if nxt:
                opens[("LONG", m)] = nxt[0][1]                                 # a day the scan catches up: the open is in the candles
        for m, rows in (perp or {}).items():
            nxt = [r for r in rows if r[0] == day + 1]
            if nxt:
                opens[("SHORT", m)] = nxt[0][1]
        if day == last_closed:
            opens.update(live_opens or {})                                     # the open of TODAY, from the exchange tickers (the forming candle)
        partial = {}
        for o in state["pending"]:
            if o.get("late_at") and o["valid_day"] == day:                  # a late order of an earlier scan is judged now: the hourly candles after its placement
                try:
                    if o["market"] not in hours_cache:
                        hours_cache[o["market"]] = src.hour_candles(o["market"])
                    pb = partial_bar(hours_cache[o["market"]], day, o["late_at"])
                except Exception:
                    pb = None
                if pb:
                    partial[o["id"]] = pb
        ev = E.scan(state, day, k, p, spreads=spreads, funding=funding, create_orders=(day == last_closed and not paused), order=order, opens=opens,
                    late_at=(late_at if day == last_closed else None), partial=partial, entries=(not paused), long_blocked=warned, marks=fill_marks)
        if not ledger.apply(state, ev):
            raise FetchError("ledger write failed: " + ledger.last_error)
        _record_times(ledger, ev, src)
        n += 1
    return n


def _record_times(ledger, ev, src):
    """1.7.6: the real instant of every entry / exit of the daily-bar legs (5-minute candles; evidence only). A failed fetch leaves the time empty; the backfill tries again."""
    import real_times_v176 as RT
    for e in ev:
        try:
            if e.get("type") == "ENTRY" and e.get("side") != E.FILL:
                ts = RT.first_touch(src.five_min(e["side"], e["market"], e["day"]), e["side"], float(e["limit"]), int(e["day"]))
                if ts:
                    ledger.set_times(e["id"], entry_at=ts)
            elif e.get("type") == "EXIT" and e.get("side") != E.FILL:
                t = RT.exit_time(e.get("kind"), e["day"])
                if t:
                    ledger.set_times(e["id"], exit_at=t)
        except Exception:
            continue


def backfill_times(ledger, src, tried):
    """1.7.6: positions that were bought / sold before the real times were kept (at most 3 per call, each tried once per run)."""
    import real_times_v176 as RT
    for p in ledger.times_missing(12):
        if p["id"] in tried:
            continue
        tried.add(p["id"])
        try:
            if not p.get("entry_at"):
                ts = RT.first_touch(src.five_min(p["side"], p["market"], p["entry_day"]), p["side"], float(p["limit_price"]), int(p["entry_day"]))
                if ts:
                    ledger.set_times(p["id"], entry_at=ts)
            if p.get("status") == "CLOSED" and not p.get("exit_at"):
                t = RT.exit_time(p.get("exit_kind"), p["exit_day"])
                if t:
                    ledger.set_times(p["id"], exit_at=t)
        except Exception:
            pass
        if len(tried) % 3 == 0:
            break


def _status(root, **kw):
    _LIVE.update(kw)
    kw = dict(_LIVE)
    kw.setdefault("version", VERSION)
    try:
        p = Path(root) / "coin" / "swap" / STATUS_FILE
        p.parent.mkdir(parents=True, exist_ok=True)
        kw["at"] = int(time.time())
        tmp = str(p) + ".tmp"
        Path(tmp).write_text(json.dumps(kw, ensure_ascii=False), encoding="utf-8")
        Path(tmp).replace(p)
    except OSError:
        pass


def _loop(root):
    """1.4.0: the ledger and the source are created INSIDE the guarded loop (a damaged SQLite header or a missing module used to kill the thread silently before its first pass); every pass says
    in swap_status.json that the thread is alive."""
    ledger = None
    src = None
    fails = 0
    last_mark = 0.0
    last_fund = 0.0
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
                if state:
                    book = E.Book(state=state["book"])
                    longs = [p["market"] for p in book.open if E.is_upbit(p["side"])]
                    shorts = [perp_symbol(p["market"]) for p in book.open if p["side"] == "SHORT"]
                    if longs or shorts:
                        px = src.marks(longs, shorts)
                        marks = {}
                        for p in book.open:
                            v = px.get(p["market"]) if E.is_upbit(p["side"]) else px.get("BYBIT:" + perp_symbol(p["market"]))
                            if v:
                                marks[p["id"]] = (v, time.time())
                        ledger.update_marks(marks)
                    if shorts and time.time() - last_fund >= 600.0:
                        last_fund = time.time()
                        now_ts = int(time.time())
                        fmap = {}
                        for p in book.open:
                            if p["side"] != "SHORT":
                                continue
                            try:
                                t_in = int(p.get("entry_at") or E._ts(p["entry_day"], 43200))
                                fmap[p["id"]] = funding_pct(src.funding_history(perp_symbol(p["market"]), t_in, now_ts), t_in, now_ts)
                            except Exception:
                                pass
                        if fmap:
                            ledger.update_funding(fmap)
            if time.time() - _STATE.get("bf_at", 0.0) >= 120.0:                  # 1.7.6: the real instants of the older trades (3 per pass, each once per run)
                _STATE["bf_at"] = time.time()
                backfill_times(ledger, src, _STATE.setdefault("bf_tried", set()))
            if time.time() - last_alive >= MARK_EVERY_S:
                last_alive = time.time()
                _status(root, alive=True, thread="swap_v133", version=VERSION, pending=len(state.get("pending") or []) if state else 0, last_day=(state or {}).get("last_day"))
            time.sleep(POLL_S)
        except Exception as exc:                                           # nothing may leave this thread
            fails += 1
            _status(root, ok=False, error=type(exc).__name__ + ": " + str(exc)[:120], fails=fails, alive=True)
            time.sleep(min(60.0 * (2 ** min(fails, 4)), 900.0))


def start(root):
    """Idempotent: one daemon thread per process; a thread that has died (1.4.0) is started again by the next call."""
    if root is None or (_STATE["thread"] is not None and _STATE["thread"].is_alive()):
        return False
    _STATE["stop"] = False
    _STATE["root"] = str(root)
    t = threading.Thread(target=_loop, args=(root,), name="swap_v133", daemon=True)
    _STATE["thread"] = t
    t.start()
    return True
