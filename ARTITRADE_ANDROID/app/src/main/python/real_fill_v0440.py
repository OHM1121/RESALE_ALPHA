"""실전 (ARTITRADE_EDITION=LIVE) only: the engine decides, the exchange fills (owner 2027-01-02).

A paper fill has to be proved: it takes no more than the shares shown at the best price and waits for a fresh order book. With real orders the
exchange answers both questions, so here those proofs only made the real order too small, late, or not sent at all:
* BUY   the whole budget of the strategy, not the size shown at the best ask (the real order is a limit order, its own depth check).
* SELL  the whole quantity the strategy wants to sell, not the size shown at the best bid; a missing or old book does not hold a stop back:
        the last trade of the stock is the price then.
* 종가베팅  its exits are judged on the last trade too, and its end-of-day sale does not wait for one more trade of that very stock.
* release() ends a holding the real account does not have (nothing was bought, or the owner sold it), so it does not keep a place and money.
The paper program never calls install(): its fill rules stay as they are."""
import dataclasses
import datetime as dt
import os
import threading
import time
import uuid

VERSION = "REAL_FILL_V0440"
LIVE = os.environ.get("ARTITRADE_EDITION") == "LIVE"
ALL = 10 ** 9
KST = dt.timezone(dt.timedelta(hours=9))
OLD_BOOK_S = 3.0
SWEEP_S = 5.0


def last_trade(book, tick):
    """A book that is missing or old is replaced by the trade that just happened."""
    if len(tick) < 8 or tick[7] != "KRX" or not int(tick[4]) > 0:
        return
    at, price, key = dt.datetime.fromisoformat(str(tick[6])), int(tick[4]), (str(tick[0]), "KRX")
    with book._lock:
        rec = book._items.get(key)
        if rec is None or (at - rec[3]).total_seconds() > OLD_BOOK_S:
            book._items[key], book._bid_depth[key] = (price, price, 1, at), (price, 1, at)


def _book():
    import d_v19_portfolio as m
    from fresh_rule_v0680 import book_ok

    def available(self, code, venue, now, limit, desired_qty):
        with self._lock:
            rec = self._items.get((code, venue))
        if not rec:
            return None, "NO_LIVE_ORDERBOOK"
        ask, bid, qty, when = rec
        age = (now - when).total_seconds()
        if not book_ok(age, "stock", m.BOOK_MAX_AGE_SEC):
            return None, "STALE_ORDERBOOK"
        if ask > int(limit):
            return None, "BEST_ASK_ABOVE_LIMIT"
        if ask < bid or int(desired_qty) < 1:
            return None, "INVALID_BEST_ASK"
        return (ask, int(desired_qty), qty, age), "REAL_ORDER_DECIDES"
    m.Book.available = available
    m.Book.reserve = lambda self, code, venue, when, ask, qty: int(qty) > 0
    m.Book.available_sell = lambda self, code, venue, now, bid, desired_qty: max(0, int(desired_qty)) if int(bid) > 0 else 0
    m.Book.reserve_sell = lambda self, code, venue, now, bid, qty: int(qty) > 0


def _forced_sale():
    from stock_manual_v086 import VerifiedDepth as V
    V.available_sell = lambda self, code, venue, now, bid, desired: max(0, int(desired)) if str(code) == self.code and int(bid) == self.bid else 0
    V.reserve_sell = lambda self, code, venue, now, bid, quantity: int(quantity) > 0


def _ma():
    import stock_ma_engine as m
    native = m.StockMAService.on_tick

    def on_tick(self, tick, shared_book):
        last_trade(shared_book, tick)
        return native(self, tick, shared_book)
    m.StockMAService.on_tick = on_tick


def _trend():
    import market_trend_runtime_v043 as r
    from market_trend_wallet_v054 import TrendWalletV054 as W
    seen, buy = r.Coordinator.observe_stock_tick, W.buy

    def observe_stock_tick(self, tick):
        try:
            last_trade(self.rt.stock_runner.engine.book, tick)
        except (AttributeError, TypeError, ValueError):
            pass
        return seen(self, tick)

    def whole(self, market, frame, symbol, name, ask, ask_size, at, bar_key, rsi20_live):
        return buy(self, market, frame, symbol, name, ask, ALL if market == "stock" else ask_size, at, bar_key, rsi20_live)
    r.Coordinator.observe_stock_tick, W.buy = observe_stock_tick, whole


def _gmo():
    import gmo_d1_preplan_v097 as g
    from projectgmo.engine import Engine as E
    match, proxy, step = E.paper_match, E.paper_match_krx_print_proxy, g.Preplanner._ladder_step

    def paper_match(self, q):
        return match(self, dataclasses.replace(q, ask_size=ALL if q.ask_size > 0 else 0, bid_size=ALL if q.bid_size > 0 else 0))

    def paper_match_krx_print_proxy(self, q, trade_volume, **kw):
        return proxy(self, q, 10 * ALL if trade_volume > 0 else 0, **kw)

    def _ladder_step(self, plan, at, last, ask, depth, venue, q, tick, *a, **kw):
        if tick is not None and len(tick) > 5 and int(tick[5]) > 0:
            tick = tuple(tick[:5]) + (ALL,) + tuple(tick[6:])
        return step(self, plan, at, last, ask, ALL if int(depth) > 0 else 0, venue, q, tick, *a, **kw)
    E.paper_match, E.paper_match_krx_print_proxy, g.Preplanner._ladder_step = paper_match, paper_match_krx_print_proxy, _ladder_step


def _close():
    import at_close_runner as m
    from at_close_engine import PaperEngine as P
    open_, real = P.open, m.AtCloseRunner._on_real

    def whole(self, strategy, rank, signal_id, ask, ask_qty, feature):
        return open_(self, strategy, rank, signal_id, ask, ALL if ask_qty > 0 else 0, feature)

    def judge(self, code, price, now):
        for ev in self.engine.on_tick(code, int(price), now):
            self.store.event("POSITION_EXIT_EVENT", {"strategy": ev[0], "code": ev[1], "reason": ev[2]})
        if code not in {p["code"] for p in self.store.open_positions()}:
            self.held_codes.discard(code)

    def _on_real(self, msg):
        now, mono = m.now_kst(), time.monotonic()
        hm = now.strftime("%H%M%S")
        late = "160000" <= hm < "200000"
        if not ("090000" <= hm < "152000" or late):
            return real(self, msg)
        for code in list(self.held_codes):                   # before the native pass: its own "no fresh bid" branch then has nothing left to hold back
            if self.books.snapshot(code)["age"] <= 2:
                continue
            trades = [r.get("values") or {} for r in msg.get("data") or [] if str(r.get("type")) == "0B" and self._norm_code(r, r.get("values") or {}) == code
                      and "NXT" not in str((r.get("values") or {}).get("9081") or "").upper() and "_NX" not in str(r.get("item") or "")]
            price = m._num(trades[-1].get("10")) if trades else 0
            if price > 0 and (not late or m_after(self, code, now)):
                judge(self, code, price, now)
        out = real(self, msg)
        if ("151915" <= hm < "152000" or "195915" <= hm) and mono - getattr(self, "_v0440_sweep", -99.0) > SWEEP_S:
            self._v0440_sweep = mono
            for p in self.store.open_positions():            # the day to sell has come and this stock does not trade: the last price will do
                if now.date().isoformat() >= str(p["deadline_date"]) and (not late or m_after(self, p["code"], now)):
                    judge(self, p["code"], (self.latest.get(p["code"]) or {}).get("price") or p["last_price"] or p["entry_price"], now)
        return out

    def m_after(self, code, now):
        from at_hold_deadline import after_market_entitlement
        return after_market_entitlement(self.store.root, code, now.strftime("%Y%m%d%H%M%S"))[0]
    P.open, m.AtCloseRunner._on_real, m.AtCloseRunner.judge = whole, _on_real, judge


PARTS = (_book, _forced_sale, _ma, _trend, _gmo, _close)
FAULTS = {}
_LOCK = threading.Lock()
_DONE = False


def install():
    """Every part on its own: one that cannot be fitted is reported (runtime error list), the others still work."""
    global _DONE
    with _LOCK:
        if _DONE or not LIVE:
            return False
        _DONE = True
        for part in PARTS:
            try:
                part()
            except Exception as exc:
                FAULTS[part.__name__] = type(exc).__name__ + ": " + str(exc)[:160]
        return True


def _runtime():
    import android_live_bridge as b
    rt = getattr(b, "_RUNTIME", None)
    return rt if rt is not None and rt.started else None


def quiet(codes, seconds):
    """Those of `codes` without a KRX trade from the feed for this long."""
    runner, now, out = getattr(_runtime(), "stock_runner", None), dt.datetime.now(KST), set()
    seen = dict(getattr(runner, "_latest_krx_trades", None) or {})
    for c in codes:
        try:
            old = (now - dt.datetime.fromisoformat(str(seen[c][6]))).total_seconds()
        except (KeyError, IndexError, TypeError, ValueError):
            old = seconds + 1
        if old > seconds:
            out.add(c)
    return out


def give(prices):
    """A price asked for at Kiwoom goes to every strategy that holds the stock, so that its own sale rules are judged. Candles, rankings and searches for new purchases do not see it. {code: (last, ask, bid)}"""
    rt = _runtime()
    if rt is None:
        return []
    import news_runner_v0333 as news
    from at_close_bridge import close_runner
    runner, out = getattr(rt, "stock_runner", None), []

    def to(name, code, f):
        try:
            f(); out.append((name, code))
        except Exception as exc:
            FAULTS["give:" + name] = type(exc).__name__ + ": " + str(exc)[:160]
    for code, (last, ask, bid) in prices.items():
        now = dt.datetime.now(KST)
        ask, bid = (int(ask), int(bid)) if ask >= bid > 0 else (int(last), int(last))
        if runner is not None:
            tick = (code, "", "", now.strftime("%Y%m%d%H%M%S"), int(last), 0, now.isoformat(), "KRX", now.isoformat(), ask, bid)
            with runner.engine.book._lock:
                runner.engine.book._items[(code, "KRX")], runner.engine.book._bid_depth[(code, "KRX")] = (ask, bid, 1, now), (bid, 1, now)
            trend = getattr(rt, "market_trend", None)
            if trend is not None and any(p.market == "stock" and p.symbol == code and p.qty > 0 for p in list(trend._positions.values())):
                to("trend", code, lambda: trend.observe_stock_tick(tick))
            if _held(runner.ma.db, "SELECT 1 FROM positions WHERE status='OPEN' AND code=?", code):
                to("ma", code, lambda: runner.ma.on_tick(tick, runner.engine.book))
            if code in runner.gmo.holding_codes():
                with runner.gmo._lock:
                    runner.gmo.last_book[code] = (ask, bid, 1, 1, now)      # its fill needs a size at the bid; the real size is the exchange's affair
                to("gmo", code, lambda: runner.gmo.on_live_tick(tick))
        close = close_runner()
        if close is not None and code in {p["code"] for p in close.store.open_positions()}:
            to("close", code, lambda: close.judge(code, bid, now))
        bridge = news._STATE.get("bridge")
        if bridge is not None and any(p["code"] == code for p in list(bridge.positions.values())):
            to("news", code, lambda: bridge.on_tick(code, int(last), now, bid))
    return out


def _held(db, sql, code):
    import sqlite3
    with sqlite3.connect(str(db), timeout=3) as c:
        return c.execute(sql, (code,)).fetchone() is not None


def release(strat, pos, code, qty):
    """End one engine holding at the price of now, through the strategy's own sale by hand. True when it is gone."""
    if strat == "news":
        import news_runner_v0333 as n
        bridge = n._STATE.get("bridge")
        if bridge is None:
            return False
        with bridge._lock:
            p = bridge.positions.get(int(pos))
            return p is None or bridge._sell(p, p["qty_open"], int(bridge.last.get(p["code"]) or p["mark"] or p["entry_price"]), "LIVE_NOT_HELD", dt.datetime.now(n.KST)) is not None
    import json
    from android_manual_paper_sell_v085 import perform
    ans = json.loads(perform({"market": "coin" if strat == "unified" else "stock", "strategy": strat, "code": code, "percent": 100, "position_id": -1 if strat == "gmo" else int(pos),
                              "expected_qty": qty, "request_id": str(uuid.uuid4()), "user_confirmed": True}))
    return bool(ans.get("ok")) or "NOT_OPEN" in str(ans.get("error"))
