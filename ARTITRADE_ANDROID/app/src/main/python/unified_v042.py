"""0.4.2 (owner 2027-01-01, AG directive #137): the runtime of 유니파이드 전략 (UNIFIED, coin, PAPER only: it reads public Upbit / Bybit prices and sends no order anywhere).

ONE low-priority daemon thread, ONE writer of `coin/unified/unified_paper.sqlite3`:
 * 180 s after 00:00 UTC (09:03 KST): every closed day not processed yet (unified_book_v042.run_day). A day missed while the program was off gets its exits only; a market entry needs a scan within 2 hours of the open;
   limits may be placed later and are judged only on the 5-minute candles that start after they were placed;
 * every 5 minutes: the resting limits, the +3 % sales of FILL and the +60 % circuit breaker of the shorts on closed 5-minute candles; exits whose open price was missing;
 * every hour (8 s after the close): the BTC crash rule of FILL, acted on only while the signal is at most 2 minutes old;
 * every minute: the last prices for the screen.
An open price older than 10 minutes is not a price anybody can still get: a later scan uses the live price instead.
The list of delisting warnings could not be read -> no new entry that day (fail closed), exits go on. Stop switch `coin/unified` -> no new entry, exits go on.
A failure is written to `unified_status.json` and retried; nothing may leave this thread or reach another strategy.
"""
from __future__ import annotations

import datetime as dt
import json
import threading
import time
import urllib.parse
from pathlib import Path

import market_panic_v159 as MP
import swap_v133 as SW
import unified_book_v042 as B
import unified_ledger_v042 as LG
import unified_regime_allocator_v040 as UA
import unified_strategy_config_v040 as C

VERSION = "UNIFIED_RUNTIME_V042"
UTC = dt.timezone.utc
UPBIT = "https://api.upbit.com"
BTC = "KRW-BTC"
UNIVERSE_N = 100
SPOT_DAYS, PERP_DAYS = 400, 200
SCAN_DELAY_S = 180
OPEN_PRICE_MAX_AGE_S = 600
ENTRY_WINDOW_S = 7200
POLL_S = 10.0
HOUR_DELAY_S = 8
MAX_SIGNAL_AGE_S = 120
MAX_BASIS = 0.05
STATUS_FILE = "unified_status.json"
LOCK = threading.RLock()                    # the thread and the forced sale: one writer at a time
_STATE = {"thread": None, "stop": False}
_LIVE = {}
FetchError = SW.FetchError
BUSY_TRIES, BUSY_WAIT_S = 5, 1.2


def _ask(fn, *args):
    """One public price question. The borrowed modules each raise an error class of their own under the same name: here it becomes ONE class. "Too many requests" (the other coin engines ask from the same
    address at 09:00) is waited out instead of ending the scan."""
    for n in range(1, BUSY_TRIES + 1):
        try:
            return fn(*args)
        except FetchError as exc:
            err = exc
        except (MP.FetchError, OSError, ValueError, KeyError) as exc:
            err = FetchError(str(exc)[:160] or type(exc).__name__)
        if "429" not in str(err) and "418" not in str(err):
            break
        if n < BUSY_TRIES:
            time.sleep(BUSY_WAIT_S * n)
    raise err


class Source:
    """The network side, replaceable in tests. Every question goes through `_ask`."""

    def __init__(self):
        self.spot, self.sw = MP.Source(), SW.Source()
        self.B = self.sw.B

    def universe(self):
        return _ask(self.spot.universe, UNIVERSE_N)

    def spot_days(self, market, today, missing):
        return _ask(self.spot.days, market, today, missing)

    def spot_opens(self, markets):
        return _ask(self.spot.live_opens, markets)

    def spot_marks(self, markets):
        return {m: p for m, p in _ask(self.spot.marks, markets).items() if p}

    def spot_lows(self, markets):
        """{market: lowest price since 00:00 UTC}: one batched question instead of one candle question per resting order."""
        import upbit_dead_market_v162 as dead
        rows = _ask(dead.fetch_batched, MP._get, UPBIT + "/v1/ticker", list(markets), 100)
        return {t["market"]: float(t["low_price"]) for t in rows if t.get("low_price")}

    def warned(self):
        return set(_ask(self.spot.warned_markets))

    def perp_markets(self):
        """{KRW market: last price} of the tradable USDT perpetuals."""
        return {"KRW-" + r["symbol"][:-4]: float(r["last"]) for r in _ask(self.B.fetch_tickers)}

    def perp_days(self, market, today):
        """(closed days ascending, the open of the forming day or None) of the contract."""
        time.sleep(0.12)
        obj = _ask(self.B.get_json, "/v5/market/kline", {"category": "linear", "symbol": SW.perp_symbol(market), "interval": "D", "limit": PERP_DAYS})
        rows, now_open = [], None
        for r in ((obj.get("result") or {}).get("list")) or []:
            day = int(r[0]) // 86400000
            o, h, l, c, v, t = (float(x) for x in r[1:7])
            if day == today:
                now_open = o
            elif day < today and min(o, h, l, c) > 0:
                rows.append((day, o, h, l, c, v, t))
        return sorted(rows), now_open

    def funding(self, market, t_in, t_out):
        return SW.funding_pct(_ask(self.sw.funding_history, SW.perp_symbol(market), t_in, t_out), t_in, t_out)

    def five_min(self, market, perp, day):
        import real_times_v176 as RT
        return _ask(RT.bybit_5m, self.B, SW.perp_symbol(market), day) if perp else _ask(RT.upbit_5m, MP._get, market, day)

    def hours(self, market, count):
        """Ascending CLOSED 60-minute candles (start, o, h, l, c)."""
        time.sleep(MP.REQUEST_GAP)
        rows = SW.parse_upbit_hours(_ask(MP._get, UPBIT + "/v1/candles/minutes/60?" + urllib.parse.urlencode({"market": market, "count": count + 1})))
        now = time.time()
        return [r for r in rows if r[0] + 3600 <= now]


def _status(root, **kw):
    _LIVE.update(kw)
    try:
        p = LG.path_for(root).with_name(STATUS_FILE)
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_suffix(".tmp")
        tmp.write_text(json.dumps(dict(_LIVE, version=VERSION, at=int(time.time())), ensure_ascii=False, default=str), encoding="utf-8")
        tmp.replace(p)
    except OSError:
        pass


def _paused():
    try:
        import strategy_pause_v0730 as SP
        return SP.is_paused("coin", "unified")
    except Exception:
        return False


# ------------------------------------------------------------------ data
def gather(src, ledger, today, positions, orders):
    """(spot rows, perp rows, perp opens of today). Rows come from the ledger cache plus the missing days. A market whose candles cannot be read keeps its cached rows."""
    uni = src.universe()
    keep = [p["market"] for p in positions] + [o["market"] for o in orders]
    markets = list(dict.fromkeys([BTC, *C.BEAR_CORE_ASSETS, *uni, *keep]))
    spot, perp, perp_open = {}, {}, {}
    for m in markets:
        have = ledger.bars(m)
        gap = today - 1 - have[-1][0] if have else None
        missing = SPOT_DAYS if gap is None or gap > 190 else gap
        if missing > 0:
            new = []
            for _ in (0, 1):
                try:
                    new = src.spot_days(m, today, missing)
                    break
                except FetchError:
                    continue
            if new:
                ledger.save_bars(m, new)
                have = ledger.bars(m)
        if have:
            spot[m] = have
    if BTC not in spot or spot[BTC][-1][0] != today - 1 or len(spot[BTC]) < C.MA_SLOW + 1:
        raise FetchError("BTC daily history not complete")
    fresh = sum(1 for m in markets if m in spot and spot[m][-1][0] == today - 1)
    if fresh < 0.8 * len(markets):
        raise FetchError("only %d of %d markets have yesterday's candle" % (fresh, len(markets)))
    try:
        listed = src.perp_markets()
    except Exception as exc:
        raise FetchError("perpetual list: " + str(exc)[:80]) from exc
    asked = failed = 0
    for m in list(spot):
        if m not in listed and not any(p["perp"] and p["market"] == m for p in positions):
            continue
        asked += 1
        try:
            rows, now_open = src.perp_days(m, today)
        except Exception:
            rows, now_open, failed = [], None, failed + 1
        if rows:
            ledger.save_bars("PERP:" + m, rows)
        else:
            rows = ledger.bars("PERP:" + m)
        if rows:
            perp[m] = rows
        if now_open:
            perp_open[m] = now_open
    if failed > 0.2 * max(1, asked):
        raise FetchError("only %d of %d perpetuals answered" % (asked - failed, asked))
    return spot, perp, perp_open


def strangers(spot, perp, day):
    """Markets whose perpetual of the same name does not follow the spot coin (0.4.4, owner 2027-01-02). The signals of the shorts come from the spot candles and the order goes to the contract:
    KRW-ON is a coin and ONUSDT a share of ON Semiconductor, KRW-EDGE another token; a coin whose deposits are closed (WAVES) trades far away from the world price.
    The won-per-USDT rate is the median over all markets; on nine days of 2026 all true pairs lay within 5 % of it, except one day at 6 %."""
    r = {}
    for m, rows in perp.items():
        i, j = C.find_day_index(rows, day), C.find_day_index(spot.get(m) or [], day)
        if i is not None and j is not None and i >= 0 and j >= 0 and rows[i][4] > 0:
            r[m] = spot[m][j][4] / rows[i][4]
    if len(r) < 5:
        return set()
    rate = sorted(r.values())[len(r) // 2]
    return {m for m, v in r.items() if abs(v / rate - 1.0) > MAX_BASIS}


# ------------------------------------------------------------------ steps (each one: network first, then read-modify-write of the state under LOCK)
def settle(ledger, src, now_ts):
    """Resting limits, FILL sales and the +60 % stop of the shorts on the closed 5-minute candles since the last look. Returns the number of events.
    0.4.3 (AG #140) asks fewer candles, with the same fills: a spot limit that could not be taken anyway (no slot or no money, and no FILL holding to give way) is not read,
    and of today's spot limits only those whose low of the day went through the limit are read."""
    st = ledger.load_state()
    if st is None:
        return 0
    now_ts = int(now_ts)
    end = now_ts // 300 * 300                                    # candles that start before `end` are closed
    bars = {}

    def read(market, perp, start, stop):
        out = []
        for day in range(start // 86400, (stop - 1) // 86400 + 1):
            k = (market, perp, day)
            if k not in bars:
                bars[k] = src.five_min(market, perp, day)
            out += [b for b in bars[k] if start <= b[0] < stop]
        return out

    hits, seen, highs = [], {}, {}
    fills = [p for p in st["positions"] if p["sleeve"] == "FILL"]
    full = not fills and (len(B.tactical(st)) >= C.LONG_SLOTS or st["accounts"][B.LONG]["cash"] < C.MIN_ORDER_KRW)
    today = now_ts // 86400
    ask = [] if full else sorted({o["market"] for o in st["orders"] if not o["perp"] and int(o["checked_to"]) >= today * 86400})
    try:
        lows = src.spot_lows(ask) if ask else {}
    except Exception:
        lows = {}                                                # unknown: the candles are read as before
    for o in st["orders"]:
        stop = min(end, (o["valid_day"] + 1) * 86400)
        start = -(-int(o["checked_to"]) // 300) * 300            # only candles that START after the order was placed
        if start >= stop:
            continue
        if not o["perp"] and (full or (start >= today * 86400 and lows.get(o["market"], 0.0) > o["through"])):
            seen[o["id"]] = stop
            continue
        try:
            rows = read(o["market"], o["perp"], start, stop)
        except Exception:
            continue                                             # not looked at: `checked_to` stays, the next round reads the same candles
        seen[o["id"]] = stop
        hit = next((b for b in rows if b[3] <= o["through"]), None)
        if hit:
            hits.append((hit[0], o["id"]))
    for p in fills:
        start = -(-int(p["entry_at"]) // 300) * 300
        stop = min(end, p["entry_at"] + C.FILL_HOLD_HOURS * 3600)
        try:
            highs[p["id"]] = max((b[2] for b in read(p["market"], False, max(start, p.get("seen_to") or 0), stop)), default=0.0)
        except Exception:
            continue
    stops, looked = [], {}
    for p in st["positions"]:
        if p["sleeve"] not in B.CORE_SHORTS or p.get("exit_next_open"):
            continue
        start = max(-(-int(p["entry_at"]) // 300) * 300, p.get("seen_to") or 0)
        stop = min(end, (st["last_day"] + 2) * 86400)            # a later day first needs the daily exits of the day before it
        if start >= stop:
            continue
        line = p["entry"] * C.SHORT_EMERGENCY_STOP_MULT
        try:
            hit = next((b for b in read(p["market"], True, start, stop) if b[2] >= line), None)
        except Exception:
            continue                                             # `seen_to` stays; the daily candle is the second net
        looked[p["id"]] = stop
        if hit:
            try:
                fund = src.funding(p["market"], p["funding_from"], hit[0])
            except Exception:
                fund = None
            stops.append((hit[0], p["id"], max(line, hit[1]), fund or 0.0))      # a candle that opens above the line is bought back at its open
    waiting = [p for p in st["positions"] if p.get("exit_next_open")]
    spot = src.spot_marks(sorted({p["market"] for p in fills} | {p["market"] for p in waiting if not p["perp"]})) if fills or waiting else {}
    perp = src.perp_markets() if any(p["perp"] for p in waiting) else {}
    if not (seen or highs or waiting or fills or looked):
        return 0
    with LOCK:
        st = ledger.load_state()
        ev = []
        for ts, xid, price, fund in sorted(stops + [(t, i, None, 0.0) for t, i in hits], key=lambda x: x[:2]):      # in the order of time: a stop gives its money back to the account
            if price is not None:
                p = next((p for p in st["positions"] if p["id"] == xid), None)
                if p:
                    p["funding"] += fund
                    B.close_position(st, ev, p, price, ts // 86400, ts, "SHORT_EMERGENCY_STOP_60")
                continue
            o = next((o for o in st["orders"] if o["id"] == xid), None)
            if o:
                B.fill_order(st, ev, o, o["limit"], o["valid_day"], ts, marks=spot)
        for o in st["orders"]:
            if o["id"] in seen:
                o["checked_to"] = seen[o["id"]]
        B.fill_exits(st, ev, highs, spot, now_ts)
        for p in st["positions"]:
            if p["id"] in highs or p["id"] in looked:
                p["seen_to"] = looked.get(p["id"], end)
        B.retry_open_exits(st, ev, spot, perp, now_ts)
        ledger.apply(st, ev)
    return len(ev)


def run_daily(ledger, src, now_ts, paused=False):
    """Processes every closed day that is not processed yet. Returns the number of days."""
    now_ts = int(now_ts)
    today = now_ts // 86400
    st = ledger.load_state()
    last = st["last_day"] if st else None
    first = today - 1 if last is None else last + 1
    if first > today - 1:
        return 0
    settle(ledger, src, now_ts)                                  # yesterday's limits are decided before yesterday is closed
    st = ledger.load_state()
    if st and any(o["valid_day"] < today and o["checked_to"] < (o["valid_day"] + 1) * 86400 for o in st["orders"]):
        raise FetchError("5-minute candles of a resting order not readable yet")
    spot, perp, perp_open = gather(src, ledger, today, st["positions"] if st else [], st["orders"] if st else [])
    age = now_ts - today * 86400
    live = src.spot_opens(list(spot)) if age <= OPEN_PRICE_MAX_AGE_S else src.spot_marks(list(spot))
    if age > OPEN_PRICE_MAX_AGE_S:
        perp_open = {m: p for m, p in src.perp_markets().items() if m in perp}
    marks = src.spot_marks([p["market"] for p in st["positions"] if p["sleeve"] == "FILL"]) if st else {}
    try:
        warned, warn_ok = src.warned(), True
    except Exception:
        warned, warn_ok = set(), False

    def funding(market, t_in, t_out):
        try:
            return src.funding(market, t_in, t_out)
        except Exception:
            return None                                          # `funding_from` stays: the next day asks for the whole period again

    n = 0
    with LOCK:
        st = ledger.load_state()
        if st is None:
            r = UA.evaluate_macro_regime(spot[BTC], today - 1)
            if r is None:
                raise FetchError("regime not computable")
            st = B.new_state(r["target_long_weight"], ledger.seed(B.SEED))
        for dk in range(first, today):
            newest = dk == today - 1
            k = {m: [r for r in rows if r[0] <= dk] for m, rows in spot.items()}
            q = {m: [r for r in rows if r[0] <= dk] for m, rows in perp.items()}
            if newest:
                opens, popens, at = live, perp_open, now_ts
            else:
                opens = {m: r[1] for m, rows in spot.items() for r in rows if r[0] == dk + 1}
                popens = {m: r[1] for m, rows in perp.items() for r in rows if r[0] == dk + 1}
                at = (dk + 1) * 86400
            ok = newest and warn_ok and not paused
            ev, log = B.run_day(st, dk, {m: r for m, r in k.items() if r}, {m: r for m, r in q.items() if r}, opens, popens, market_entries=ok and age <= ENTRY_WINDOW_S, limit_entries=ok, blocked=warned,
                                marks=marks if newest else {}, funding=funding, at=at, placed_at=now_ts, strangers=strangers(spot, perp, dk) if newest else ())
            B.expire_orders(st, ev, dk)
            log.update(paused=paused, warning_list=warn_ok, scan_at=now_ts, markets=len(k), perps=len(q), equity={a: round(B.equity(st, a)) for a in (B.LONG, B.SHORT)}, total=round(B.total_equity(st)))
            ledger.apply(st, ev, log)
            n += 1
    return n


def run_hour(ledger, src, now_ts, paused=False, warned=()):
    """The FILL rule on the hour that just closed. Returns AG's answer or None when there was nothing to look at."""
    now_ts = int(now_ts)
    hour = now_ts // 3600 * 3600
    st = ledger.load_state()
    if st is None or now_ts - hour < HOUR_DELAY_S or st.get("fill_hour", 0) >= hour:
        return None
    fresh = now_ts - hour <= MAX_SIGNAL_AGE_S
    r = {"triggered": False, "reason": "PAUSED" if paused else "STALE"}
    alts, vals, prices, btc = {}, {}, {}, []
    if fresh and not paused:
        btc = src.hours(BTC, 80)
        if not btc or btc[-1][0] != hour - 3600:
            raise FetchError("BTC hourly candle not ready")
        if len(btc) > 1 and btc[-1][4] / btc[-2][4] - 1.0 <= C.FILL_BTC_1H_MAX:
            day = hour // 86400
            for m, in ledger.cx.execute("SELECT DISTINCT market FROM u_bars WHERE market LIKE 'KRW-%' AND day>=? AND val>=?", (day - 2, C.TACTICAL_MIN_VALUE_KRW)).fetchall():
                rows = [b for b in ledger.bars(m) if b[0] < day]
                if m == BTC or not rows or rows[-1][6] < C.TACTICAL_MIN_VALUE_KRW:
                    continue
                try:
                    h = src.hours(m, 2)
                except FetchError:
                    continue
                if len(h) >= 2 and h[-1][0] == hour - 3600 and h[-2][0] == hour - 7200:
                    alts[m], vals[m] = h[-1][4] / h[-2][4] - 1.0, rows[-1][6]
            prices = {m: p * (1.0 + C.FILL_SLIP_PCT) for m, p in src.spot_marks(list(alts)).items()}
    with LOCK:
        st = ledger.load_state()
        st["fill_hour"] = hour
        ev = []
        if btc:
            r = B.fill_event(st, ev, [b[4] for b in btc], alts, vals, prices, now_ts, warned)
        ledger.apply(st, ev)
    return {k: r.get(k) for k in ("triggered", "btc_1h_ret", "btc_rsi14_pre", "reason")} | {"hour": hour, "bought": [e["market"] for e in ev if e["type"] == "ENTRY"]}


def refresh_marks(ledger, src, now_ts):
    st = ledger.load_state()
    if not st or not st["positions"]:
        return 0
    spot = src.spot_marks(sorted({p["market"] for p in st["positions"] if not p["perp"]}))
    perp = src.perp_markets() if any(p["perp"] for p in st["positions"]) else {}
    marks = {p["id"]: (perp if p["perp"] else spot).get(p["market"]) for p in st["positions"]}
    marks = {k: v for k, v in marks.items() if v}
    ledger.update_marks(marks, now_ts)
    return len(marks)


def _least(st):
    """The lowest seed the book can take now: what is invested cannot be taken back."""
    return int(st.get("seed", B.SEED) - sum(max(0.0, a["cash"]) for a in st["accounts"].values())) + 1


def least_seed(root):
    if not LG.path_for(root).exists():
        return 0
    ledger = LG.Ledger(root)
    try:
        st = ledger.load_state()
        return 0 if st is None else _least(st)
    finally:
        ledger.close()


def set_seed(root, won, whole=False):
    """계좌 설정 → the book (0.4.4). Returns the seed and how much idle cash moved. `whole`: `won` is all the money the two accounts should work with now (idle cash + what was paid for the holdings), not the seed."""
    if int(won) == B.SEED and not whole and not LG.path_for(root).exists():
        return {"seed": B.SEED, "moved": 0}
    ledger = LG.Ledger(root)
    try:
        with LOCK:
            st = ledger.load_state()
            if st is None:
                return {"seed": ledger.seed(B.SEED, won), "moved": 0}
            moved = 0.0
            if whole:
                now = sum(a["cash"] for a in st["accounts"].values()) + sum(p["size"] for p in st["positions"]) + sum(t["net"] for t in st["in_transit"])
                won = max(_least(st), round(st.get("seed", B.SEED) + won - now))
            if int(st.get("seed", B.SEED)) != int(won):
                moved = B.change_seed(st, int(won))
                ledger.apply(st, [])
        return {"seed": int(won), "moved": round(moved)}
    finally:
        ledger.close()


def manual_sell(root, position_id, bid_of, now=None, src=None):
    """The user-confirmed PAPER sale of one whole holding at the real current price (spot: best bid; perpetual: last price)."""
    now = int(now or time.time())
    ledger = LG.Ledger(root)
    try:
        st = ledger.load_state()
        pos = next((p for p in (st or {}).get("positions", []) if p["id"] == int(position_id)), None)
        if pos is None:
            raise ValueError("UNIFIED_POSITION_NOT_OPEN")
        fund = None
        if pos["perp"]:
            src = src or Source()
            price = src.perp_markets().get(pos["market"])
            if not price:
                raise ValueError("FRESH_PERP_PRICE_MISSING")
            try:
                fund = src.funding(pos["market"], pos["funding_from"], now)
            except Exception:
                fund = None
        else:
            price = bid_of(pos["market"])
        with LOCK:
            st = ledger.load_state()
            pos = next((p for p in st["positions"] if p["id"] == int(position_id)), None)
            if pos is None:
                raise ValueError("UNIFIED_POSITION_NOT_OPEN")
            pos["funding"] += fund or 0.0
            size, ev = pos["size"], []
            B.close_position(st, ev, pos, price, now // 86400, now, "MANUAL")
            ledger.apply(st, ev)
        return {"status": "FILLED", "price": price, "qty": size / pos["entry"], "net_pct": round(ev[0]["net_pct"], 4), "funding_pct": round(ev[0]["funding"], 4), "pnl": round(ev[0]["pnl"]), "kind": "MANUAL"}
    finally:
        ledger.close()


# ------------------------------------------------------------------ the thread
class _Steps:
    """Every step fails and retries on its own (30 s .. 5 min): an unreadable price list must not hold back the exits."""

    def __init__(self, root):
        self.root, self.bad = root, {}

    def run(self, name, fn):
        fails, until = self.bad.get(name, (0, 0.0))
        if time.time() < until:
            return None
        try:
            out = fn()
        except Exception as exc:                                 # nothing may leave this thread
            self.bad[name] = (fails + 1, time.time() + min(30.0 * 2 ** fails, 300.0))
            _status(self.root, ok=False, alive=True, error="%s: %s: %s" % (name, type(exc).__name__, str(exc)[:160]), fails=fails + 1)
            return None
        if self.bad.pop(name, None):
            _status(self.root, ok=not self.bad, error="" if not self.bad else _LIVE.get("error", ""), fails=0)
        return out


def _loop(root):
    ledger = src = None
    step = _Steps(root)
    five = 0
    mark = warn_at = 0.0
    warned = None                                                # None = never read: no FILL buy until the list is known
    while not _STATE["stop"]:
        if ledger is None:
            ledger = step.run("open", lambda: LG.Ledger(root))
        if src is None:
            src = step.run("source", Source)
        if ledger is None or src is None:
            time.sleep(POLL_S)
            continue
        now = time.time()
        today = int(now // 86400)
        paused = _paused()
        if now - warn_at >= 3600:
            w = step.run("warning_list", src.warned)
            if w is not None:
                warned, warn_at = w, now
        r = step.run("hour", lambda: run_hour(ledger, src, now, paused or warned is None, warned or ()))
        if r:
            _status(root, last_hour=r)
        if int(now // 300) > five and now % 300 >= 5 and step.run("five", lambda: settle(ledger, src, now)) is not None:
            five = int(now // 300)
        st = step.run("state", ledger.load_state)
        if "state" not in step.bad and now - today * 86400 >= SCAN_DELAY_S and (st is None or st["last_day"] is None or st["last_day"] < today - 1):
            n = step.run("daily", lambda: run_daily(ledger, src, time.time(), paused))
            if n:
                _status(root, last_scan_at=int(time.time()), days=n)
        if now - mark >= 60:
            mark = now
            step.run("marks", lambda: refresh_marks(ledger, src, now))
            st = step.run("state", ledger.load_state) or {}
            _status(root, ok=not step.bad, alive=True, thread="unified_v042", open=len(st.get("positions", [])), pending=len(st.get("orders", [])), last_day=st.get("last_day"), paused=paused, errors=ledger.errors)
        time.sleep(POLL_S)


def start(root):
    """Idempotent: one daemon thread per process; a thread that has died is started again by the next call."""
    if root is None or (_STATE["thread"] is not None and _STATE["thread"].is_alive()):
        return False
    _STATE["stop"] = False
    t = threading.Thread(target=_loop, args=(root,), name="unified_v042", daemon=True)
    _STATE["thread"] = t
    t.start()
    return True
