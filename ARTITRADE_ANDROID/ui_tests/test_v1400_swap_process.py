"""1.4.0 (owner 2026-12-06: 'is there a case like the stock one where an order waits but never becomes a buy, or where not even an order is placed? find and fix the trading-process errors').
Found in the swap process: (1) a scan after the 2-hour order window (an Upbit outage, an app restart) placed NO order and marked the day done: the signals of that day vanished silently; (2) the scan thread was started inside one try block
together with seven other recorders (an exception of any of them skipped it silently) and its ledger / source were created outside the guarded loop (a damaged SQLite header killed it before its first pass); (3) a dead thread was never
started again and nothing said whether the thread was alive. Fixes: late orders are placed, marked and judged ONLY on the hourly candles after the placement; the start has its own guarded block; the loop creates its resources inside the guard
and writes swap_status.json (alive, last scan, last error, pending) every pass; a dead thread is restarted; the hub carries the status."""
import json
import pathlib
import tempfile
import threading
import time
import unittest
import unittest.mock as mock

import swap_engine_v133 as E
import swap_hub_v133 as H
import swap_ledger_v133 as LG
import swap_v133 as S

PY = pathlib.Path(__file__).resolve().parents[1] / "app" / "src" / "main" / "python"
DAY = 10
BAR = (DAY, 100.0, 101.0, 90.0, 95.0)            # the whole day traded through a limit of 92.0 (low 90 <= 92 x 0.996)


def state_with_late_order():
    st = E.new_state()
    st["pending"].append({"id": 1, "side": "LONG", "market": "KRW-A", "signal_day": DAY - 1, "valid_day": DAY, "limit": 92.0, "rsi": 5.0, "spread": 0.3, "late_at": DAY * 86400 + 5 * 3600})
    st["next_id"] = 2
    st["last_day"] = DAY - 1
    return st


class LateOrderEngine(unittest.TestCase):
    def run_scan(self, partial):
        st = state_with_late_order()
        krw = {"KRW-A": [BAR], "KRW-BTC": [BAR]}
        return E.scan(st, DAY, krw, {}, create_orders=False, partial=partial)

    def test_a_late_order_is_judged_on_the_hours_after_the_placement_only(self):
        ev = self.run_scan({1: (100.0, 101.0, 93.0, 95.0)})                       # the later hours never reached the limit (low 93 > 91.6)
        self.assertEqual([e["type"] for e in ev if e["type"] in ("ENTRY", "EXPIRED")], ["EXPIRED"])
        self.assertIn("not traded through", [e for e in ev if e["type"] == "EXPIRED"][0]["reason"])      # the whole-day low of 90 would have filled it: that is the look-ahead the window avoided
        ev = self.run_scan({1: (99.0, 100.0, 91.0, 95.0)})                        # a later hour traded through the limit
        entry = [e for e in ev if e["type"] == "ENTRY"]
        self.assertEqual(len(entry), 1)
        self.assertEqual(entry[0]["price"], 92.0)

    def test_a_late_order_without_hourly_candles_expires_and_is_never_judged_on_the_whole_day(self):
        ev = self.run_scan({})
        ex = [e for e in ev if e["type"] == "EXPIRED"]
        self.assertEqual(len(ex), 1)
        self.assertIn("late order", ex[0]["reason"])
        self.assertFalse([e for e in ev if e["type"] == "ENTRY"])

    def test_an_on_time_order_is_still_judged_on_the_whole_day(self):
        st = state_with_late_order()
        del st["pending"][0]["late_at"]
        ev = E.scan(st, DAY, {"KRW-A": [BAR], "KRW-BTC": [BAR]}, {}, create_orders=False)
        self.assertEqual(len([e for e in ev if e["type"] == "ENTRY"]), 1)


class LateOrderRuntime(unittest.TestCase):
    def test_hour_parsing_and_the_partial_bar(self):
        rows = [{"candle_date_time_utc": "2026-12-05T%02d:00:00" % h, "opening_price": 100 + h, "high_price": 110 + h, "low_price": 90 + h, "trade_price": 105 + h} for h in (3, 2, 1, 0)]
        hours = S.parse_upbit_hours(rows)
        self.assertEqual([x[0] for x in hours], sorted(x[0] for x in hours))
        day = hours[0][0] // 86400
        late = day * 86400 + 1 * 3600 + 600                                    # placed 01:10 UTC: the hour 01:00 is left out, 02:00 and 03:00 count
        o, h, l, c = S.partial_bar(hours, day, late)
        self.assertEqual((o, h, l, c), (102.0, 113.0, 92.0, 108.0))
        self.assertIsNone(S.partial_bar(hours, day, day * 86400 + 3 * 3600 + 5))    # nothing after the placement
        self.assertIsNone(S.partial_bar(hours, day + 1, late))

    def test_run_days_judges_a_late_order_on_the_hours_after_its_placement(self):
        import old_entry_v042
        old_entry_v042.lift(self)                            # 0.4.2: this test is about the old entry rule itself
        class Src:
            def __init__(self, hours):
                self.hours = hours

            def hour_candles(self, market, count=72):
                return self.hours

            def warned_markets(self):
                return set()

        for hours_low, expect in ((93.0, "EXPIRED"), (91.0, "ENTRY")):
            with tempfile.TemporaryDirectory() as root:
                led = LG.Ledger(root)
                st = state_with_late_order()
                order = dict(st["pending"][0], type="ORDER", limit=st["pending"][0]["limit"])
                self.assertTrue(led.apply(st, [order]), led.last_error)
                krw = {"KRW-A": [BAR], "KRW-BTC": [BAR]}
                start = DAY * 86400
                hours = [(start + h * 3600, 100.0, 101.0, 95.0, 96.0) for h in range(0, 5)] + [(start + 6 * 3600, 99.0, 100.0, hours_low, 95.0)]
                now = __import__("datetime").datetime.fromtimestamp((DAY + 1) * 86400 + 600, __import__("datetime").timezone.utc)
                S.run_days(root, led, st, Src(hours), now, krw=krw, perp={}, order={}, spreads={})
                kinds = [r[0] for r in led._connect().execute("SELECT status FROM swap_orders")]
                self.assertEqual(kinds, ["FILLED" if expect == "ENTRY" else "EXPIRED"], (hours_low, kinds))
                led.close()


class ThreadSafety(unittest.TestCase):
    def test_the_loop_creates_its_resources_inside_the_guard_retries_and_reports_alive(self):
        with tempfile.TemporaryDirectory() as root:
            real_sleep = time.sleep
            calls = {"n": 0}
            real_ledger = LG.Ledger

            def flaky(root_):
                calls["n"] += 1
                if calls["n"] == 1:
                    raise RuntimeError("database disk image is malformed")      # a damaged header at the first pass
                return real_ledger(root_)

            class DummySource:
                def marks(self, longs, shorts):
                    return {}

            S._STATE["stop"] = False
            S._LIVE.clear()
            with mock.patch.object(LG, "Ledger", flaky), mock.patch.object(S, "Source", DummySource), mock.patch.object(S, "POLL_S", 0.01), mock.patch.object(S, "MARK_EVERY_S", 0.01), \
                    mock.patch.object(S.time, "sleep", lambda s: real_sleep(0.01)):
                th = threading.Thread(target=S._loop, args=(root,), daemon=True)
                th.start()
                status = pathlib.Path(root) / "coin" / "swap" / S.STATUS_FILE
                deadline = time.time() + 10
                got = {}
                while time.time() < deadline:
                    try:
                        got = json.loads(status.read_text("utf-8"))
                    except Exception:
                        got = {}
                    if got.get("version") and calls["n"] >= 2:
                        break
                    real_sleep(0.02)
                S._STATE["stop"] = True
                th.join(5)
            self.assertGreaterEqual(calls["n"], 2)                               # the failed first pass was retried
            self.assertTrue(got.get("alive"), got)
            self.assertEqual(got.get("version"), S.VERSION)
            self.assertIn("at", got)

    def test_a_dead_thread_is_started_again(self):
        dead = threading.Thread(target=lambda: None)
        dead.start()
        dead.join()
        S._STATE["thread"] = dead
        started = []
        with mock.patch.object(S, "_loop", lambda root: started.append(root)):
            self.assertTrue(S.start("/tmp/swap-test-root"))
            S._STATE["thread"].join(2)
        self.assertEqual(started, ["/tmp/swap-test-root"])
        S._STATE["thread"] = None

    def test_the_runtime_starts_the_scan_in_its_own_guarded_block_before_the_other_recorders(self):
        s = (PY / "android_runtime_v078.py").read_text("utf8")
        i = s.index("_swap.start(root)")
        j = s.index("import runtime_breadcrumb_v097 as _bc")
        self.assertLess(i, j)                                                     # not behind the breadcrumb / black box / diag / score / shadow starts any more
        block = s[s.rfind("    try:", 0, i):i]
        self.assertNotIn("_bb.start", block)
        self.assertNotIn("_rdg.start", block)
        self.assertNotIn("_sshadow.start", block)
        self.assertIn("START_FAILED", s)


class HubStatus(unittest.TestCase):
    def test_the_hub_carries_the_scan_status_and_marks_a_late_order(self):
        with tempfile.TemporaryDirectory() as root:
            led = LG.Ledger(root)
            st = state_with_late_order()
            ev = [{"type": "ORDER", "id": 1, "side": "LONG", "market": "KRW-A", "signal_day": DAY - 1, "valid_day": DAY, "limit": 92.0, "rsi": 5.0, "spread": 0.3, "late_at": 12345}]
            self.assertTrue(led.apply(st, ev), led.last_error)
            led.close()
            S._LIVE.clear()
            S._status(root, alive=True, version=S.VERSION, last_day=DAY - 1)
            rec = H.ledger_record(root)
            self.assertTrue(rec["swap"]["status"]["alive"])
            self.assertEqual(len(rec["pending"]), 1)
            self.assertIn("늦게 접수", rec["pending"][0]["reason"])


if __name__ == "__main__":
    unittest.main()


class StuckAndStopped(unittest.TestCase):
    def test_a_position_of_a_coin_that_stopped_trading_is_closed_at_its_last_close_and_frees_its_slot(self):
        st = E.new_state()
        b = E.Book(state=st["book"])
        b.enter("1", {"id": 7, "market": "KRW-GONE", "side": "LONG", "entry": 100.0, "entry_day": 20, "signal_day": 19, "limit": 100.0, "rsi": 5.0, "spread": 0.3, "last_seen_day": 22, "last_close": 90.0})
        st["book"] = b.to_dict()
        btc = [(d, 100.0, 101.0, 99.0, 100.0) for d in range(1, 40)]
        krw = {"KRW-BTC": btc, "KRW-GONE": [(d, 100.0, 101.0, 89.0, 90.0) for d in range(15, 23)]}       # the candles stop on day 22
        ev = E.scan(st, 25, krw, {}, create_orders=False)
        self.assertFalse([e for e in ev if e["type"] == "EXIT"])                  # day 25: 3 days without a bar, hold 10 + 2: still waiting
        ev = E.scan(st, 40, {"KRW-BTC": btc, "KRW-GONE": krw["KRW-GONE"]}, {}, create_orders=False)
        ex = [e for e in ev if e["type"] == "EXIT"]
        self.assertEqual(len(ex), 1)
        self.assertEqual((ex[0]["kind"], ex[0]["price"]), ("NO_DATA", 90.0))
        self.assertEqual(E.Book(state=st["book"]).open, [])                       # the slot is free again

    def test_a_stopped_strategy_fills_no_resting_order(self):
        st = state_with_late_order()
        del st["pending"][0]["late_at"]
        ev = E.scan(st, DAY, {"KRW-A": [BAR], "KRW-BTC": [BAR]}, {}, create_orders=False, entries=False)
        self.assertFalse([e for e in ev if e["type"] == "ENTRY"])
        self.assertEqual([e["reason"] for e in ev if e["type"] == "EXPIRED"], ["strategy stopped"])

    def test_an_entry_below_the_minimum_order_amount_is_not_made(self):
        b = E.Book(state={"seed": 2000000, "cash": 3000.0, "base": 2000000, "pool": 0.0, "month": None, "month_pnl": 0.0, "invested": 1997000.0, "open": [], "per_day": {}, "months": []})
        self.assertEqual(b.enter("1", {"id": 1, "market": "KRW-A", "side": "LONG"}), 0.0)
        self.assertEqual(b.open, [])

    def test_one_market_with_an_error_does_not_stop_the_whole_scan(self):
        rows = [(d, 100.0, 101.0, 99.0, 100.0) for d in range(1, 120)]

        class Src:
            def universe(self, n=60):
                return ["KRW-ETH"] + ["KRW-C%d" % i for i in range(10)] + ["KRW-DEAD"]

            def upbit_days(self, market, today, count=200):
                if market == "KRW-DEAD":
                    raise S.FetchError("HTTPError: 404")
                return rows

            def perp_symbols(self):
                return set()

            def spreads(self, markets):
                return {}

        krw, perp, order, spreads = S.gather(Src(), 200, {"KRW-DEAD"}, set())
        self.assertIn("KRW-BTC", krw)
        self.assertIn("KRW-ETH", krw)
        self.assertNotIn("KRW-DEAD", krw)

    def test_the_live_open_is_asked_for_the_coins_of_the_resting_orders_too(self):
        asked = []

        class Src:
            def live_opens(self, held):
                asked.append(set(held))
                return {}

        with tempfile.TemporaryDirectory() as root:
            led = LG.Ledger(root)
            st = state_with_late_order()
            st["last_day"] = DAY - 2
            btc = [(d, 100.0, 101.0, 99.0, 100.0) for d in range(1, 80)]
            import datetime as dt
            now = dt.datetime.fromtimestamp((DAY + 1) * 86400 + 600, dt.timezone.utc)
            with mock.patch.object(S, "gather", lambda src, today, held, pend: ({"KRW-BTC": btc, "KRW-A": [BAR]}, {}, {}, {})):
                try:
                    S.run_days(root, led, st, Src(), now)
                except Exception:
                    pass
            led.close()
        self.assertTrue(asked and "KRW-A" in asked[0], asked)


class LiveDailyEqualsBatch(unittest.TestCase):
    """The program as it runs (one scan per day at 00:03 UTC through run_days, live open of the day from the ticker, ledger in SQLite) gives the same account as the research replay of the engine: no order waits for ever, none is lost."""

    def test_a_daily_run_through_the_runtime_equals_the_batch_replay(self):
        import old_entry_v042
        old_entry_v042.lift(self)                            # 0.4.2: this test is about the old entry rule itself
        import datetime as dt
        from test_v1330_swap_engine import ROWS, DAY0, LAST

        class Src:
            def __init__(self):
                self.rows = {"KRW-" + k: v for k, v in ROWS.items()}
                self.today = None

            def universe(self, n=60):
                return list(self.rows)

            def upbit_days(self, market, today, count=200):
                return [r for r in self.rows[market] if r[0] < today]

            def perp_symbols(self):
                return {m[4:] + "USDT" for m in self.rows}

            def bybit_days(self, symbol, today, count=200):
                return [r for r in self.rows["KRW-" + symbol[:-4]] if r[0] < today]

            def spreads(self, markets):
                return {m: 0.30 for m in markets}

            def funding_history(self, symbol, t_in, t_out):
                return []


            def warned_markets(self):

                return set()

            def live_opens(self, held):
                out = {}
                for m in held:
                    for r in self.rows[m]:
                        if r[0] == self.today:
                            out[("LONG", m)] = out[("SHORT", m)] = r[1]
                return out

        with tempfile.TemporaryDirectory() as root:
            led = LG.Ledger(root)
            src = Src()
            for day in range(DAY0 + 56, LAST + 2):
                src.today = day
                S.run_days(root, led, led.load_state() or E.new_state(), src, dt.datetime.fromtimestamp(day * 86400 + 180, dt.timezone.utc))
            st = led.load_state()
            live_total = E.Book(state=st["book"]).total()
            cx = led._connect()
            statuses = dict(cx.execute("SELECT status, COUNT(*) FROM swap_orders GROUP BY status").fetchall())
            closed = cx.execute("SELECT COUNT(*) FROM swap_positions WHERE status='CLOSED'").fetchone()[0]
            led.close()
        self.assertEqual(st["pending"], [])                                       # every order of the last scan is resolved by the next one: none waits for ever
        self.assertNotIn("PENDING", statuses)
        batch = E.new_state()
        krw = {"KRW-" + k: v for k, v in ROWS.items()}
        order = {m: i for i, m in enumerate(krw)}
        ev = []
        for day in range(DAY0, LAST + 1):
            k = {m: [r for r in rows if r[0] <= day] for m, rows in krw.items()}
            opens = {(side, m): next(r[1] for r in rows if r[0] == day + 1) for m, rows in krw.items() for side in ("LONG", "SHORT") if any(r[0] == day + 1 for r in rows)}
            ev += E.scan(batch, day, k, k, order=order, opens=opens)
        self.assertAlmostEqual(live_total, E.Book(state=batch["book"]).total(), delta=1.0)
        self.assertEqual(closed, sum(1 for e in ev if e["type"] == "EXIT"))
        self.assertEqual(statuses.get("FILLED", 0), sum(1 for e in ev if e["type"] == "ENTRY"))


class DelistingWarning(unittest.TestCase):
    """1.4.1 (owner 2026-12-06: 'a coin with a delisting warning must not be bought')."""

    def test_the_warning_list_reads_the_investment_warning_not_the_ordinary_caution_flags(self):
        import coin_warning_v141 as W
        rows = [{"market": "KRW-AAA", "market_event": {"warning": True, "caution": {}}}, {"market": "KRW-BBB", "market_event": {"warning": False, "caution": {"PRICE_FLUCTUATIONS": True}}},
                {"market": "KRW-CCC", "market_warning": "CAUTION"}, {"market": "KRW-DDD", "market_warning": "NONE"}, {"market": "BTC-EEE", "market_event": {"warning": True}}, {"market": "KRW-FFF"}]
        self.assertEqual(W.parse_warned(rows), {"KRW-AAA", "KRW-CCC"})

    def test_the_shared_gate_blocks_a_warned_coin_for_every_coin_strategy_and_fails_closed(self):
        import coin_warning_v141 as W
        import buy_record_v0430 as record
        W.reset()
        rows = [{"market": "KRW-AAA", "market_event": {"warning": True}}, {"market": "KRW-BBB", "market_event": {"warning": False}}]
        self.assertTrue(W.coin_warning_block("KRW-AAA", now=1000.0, fetch=lambda url: rows).startswith("COIN_DELISTING_WARNING_V141"))
        self.assertIsNone(W.coin_warning_block("KRW-BBB", now=1001.0, fetch=lambda url: rows))
        # the cache is used for 10 minutes, a failed read afterwards uses the last list for up to 6 hours, then the buy is refused
        def boom(url):
            raise OSError("down")
        self.assertTrue(W.coin_warning_block("KRW-AAA", now=1000.0 + 700, fetch=boom).startswith("COIN_DELISTING_WARNING_V141"))
        self.assertTrue(W.coin_warning_block("KRW-BBB", now=1000.0 + 7 * 3600, fetch=boom).startswith("COIN_WARNING_LIST_UNVERIFIED_V141"))
        W.reset()
        self.assertTrue(W.coin_warning_block("KRW-BBB", now=5.0, fetch=boom).startswith("COIN_WARNING_LIST_UNVERIFIED_V141"))
        # the one gate every coin strategy calls (MA, MarketTrend, reference bar): a warned coin is blocked BEFORE the listing-age check
        W.reset()
        with mock.patch.object(W, "warned_set", lambda now=None, fetch=None: {"KRW-AAA"}), mock.patch.object(record, "listing_age_days", lambda s, n=None: (500, None)):
            self.assertTrue(record.coin_listing_block("KRW-AAA").startswith("COIN_DELISTING_WARNING_V141"))
            self.assertIsNone(record.coin_listing_block("KRW-BBB"))
        W.reset()

    def test_the_swap_engine_makes_no_order_and_no_fill_for_a_warned_coin_but_keeps_the_short_and_the_exits(self):
        st = state_with_late_order()
        del st["pending"][0]["late_at"]
        ev = E.scan(st, DAY, {"KRW-A": [BAR], "KRW-BTC": [BAR]}, {}, create_orders=False, long_blocked={"KRW-A"})
        self.assertFalse([e for e in ev if e["type"] == "ENTRY"])
        self.assertIn("delisting warning", [e for e in ev if e["type"] == "EXPIRED"][0]["reason"])
        st = state_with_late_order()
        del st["pending"][0]["late_at"]
        ev = E.scan(st, DAY, {"KRW-A": [BAR], "KRW-BTC": [BAR]}, {}, create_orders=False, long_blocked=E.BLOCK_ALL)        # the list is unknown: nothing is bought
        self.assertFalse([e for e in ev if e["type"] == "ENTRY"])
        st = state_with_late_order()
        del st["pending"][0]["late_at"]
        st["pending"][0]["side"] = "SHORT"                                                                              # a short order is not a purchase of the coin
        ev = E.scan(st, DAY, {"KRW-A": [BAR], "KRW-BTC": [BAR]}, {"KRW-A": [(DAY, 100.0, 101.0, 90.0, 95.0)]}, create_orders=False, long_blocked=E.BLOCK_ALL)
        self.assertNotIn("delisting", " ".join(str(e.get("reason", "")) for e in ev))

    def test_run_days_passes_the_warned_markets_and_blocks_everything_when_the_list_cannot_be_read(self):
        import datetime as dt
        seen = []
        real_scan = E.scan

        def spy(*a, **k):
            seen.append(k.get("long_blocked"))
            return real_scan(*a, **k)

        class Src:
            def __init__(self, warned):
                self.warned = warned

            def warned_markets(self):
                if self.warned is None:
                    raise S.FetchError("down")
                return self.warned

        btc = [(d, 100.0, 101.0, 99.0, 100.0) for d in range(1, 80)]
        for warned, want in (({"KRW-A"}, {"KRW-A"}), (None, E.BLOCK_ALL)):
            with tempfile.TemporaryDirectory() as root, mock.patch.object(E, "scan", spy):
                led = LG.Ledger(root)
                st = E.new_state()
                st["last_day"] = 77
                now = dt.datetime.fromtimestamp(79 * 86400 + 600, dt.timezone.utc)
                S.run_days(root, led, st, Src(warned), now, krw={"KRW-BTC": btc}, perp={}, order={}, spreads={})
                led.close()
            self.assertTrue(seen)
            self.assertEqual(seen[-1], want)
