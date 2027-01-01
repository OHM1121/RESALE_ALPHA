"""1.3.3 (owner 2026-12-06): the 스와핑 strategy inside the program - data parsers, ledger, hub record, retirement of the reference-bar strategy, wiring."""
import datetime as dt
import json
import pathlib
import tempfile
import unittest

import strategy_pause_v0730 as SP
import swap_engine_v133 as E
import swap_hub_v133 as H
import swap_ledger_v133 as LG
import swap_v133 as S

HERE = pathlib.Path(__file__).parent
JAVA = HERE.parent / "app" / "src" / "main" / "java" / "com" / "artitrade" / "mobile"
PY = HERE.parent / "app" / "src" / "main" / "python"
GOLD = json.loads((HERE / "swap_golden_v133.json").read_text("utf8"))
ROWS = {k: [tuple(r) for r in v] for k, v in GOLD["rows"].items()}
DAY0 = GOLD["day0"]
LAST = max(r[0] for r in ROWS["BTC"])


class Parsers(unittest.TestCase):
    def test_universe_is_the_top_by_value_without_stable_coins(self):
        markets = [{"market": m} for m in ("KRW-BTC", "KRW-ETH", "KRW-USDT", "KRW-XRP", "BTC-ETH")]
        tickers = [{"market": "KRW-BTC", "acc_trade_price_24h": 5e11}, {"market": "KRW-ETH", "acc_trade_price_24h": 2e11}, {"market": "KRW-USDT", "acc_trade_price_24h": 9e11},
                   {"market": "KRW-XRP", "acc_trade_price_24h": 1e11}, {"market": "BTC-ETH", "acc_trade_price_24h": 9e12}]
        self.assertEqual(S.parse_universe(markets, tickers, 2), ["KRW-BTC", "KRW-ETH"])

    def test_the_candle_of_today_is_never_used(self):
        d = lambda day, o: {"candle_date_time_utc": dt.datetime.fromtimestamp(day * 86400, dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S"), "opening_price": o, "high_price": o * 1.1, "low_price": o * 0.9, "trade_price": o * 1.01}
        rows = S.parse_upbit_days([d(20001, 3), d(20000, 2), d(19999, 1)], 20001)
        self.assertEqual([r[0] for r in rows], [19999, 20000])
        self.assertEqual(rows[0][4], 1.01)

    def test_funding_sum_is_the_research_window(self):
        hist = [{"ts": 100, "rate": 0.0001}, {"ts": 200, "rate": 0.0002}, {"ts": 300, "rate": -0.0001}]
        self.assertAlmostEqual(S.funding_pct(hist, 100, 300), 0.01)                  # (100, 300] : 0.0002 - 0.0001

    def test_spread(self):
        self.assertAlmostEqual(S.spread_pct({"orderbook_units": [{"bid_price": 99.0, "ask_price": 101.0}]}), 2.0)


class LedgerAndHub(unittest.TestCase):
    def run_all(self, root):
        led = LG.Ledger(root)
        st = E.new_state()
        krw = {"KRW-" + k: v for k, v in ROWS.items()}
        order = {"KRW-" + k: i for i, k in enumerate(ROWS)}
        events = []
        for day in range(DAY0, LAST + 1):
            k = {m: [r for r in rows if r[0] <= day] for m, rows in krw.items()}
            opens = {(side, m): next(r[1] for r in rows if r[0] == day + 1) for m, rows in krw.items() for side in ("LONG", "SHORT") if any(r[0] == day + 1 for r in rows)}
            ev = E.scan(st, day, k, k, order=order, opens=opens)
            self.assertTrue(led.apply(st, ev))
            events += ev
        return led, st, events

    def test_ledger_hub_numbers_equal_the_engine(self):
        with tempfile.TemporaryDirectory() as root:
            led, st, ev = self.run_all(root)
            self.assertEqual(led.load_state()["last_day"], LAST)
            rec = H.ledger_record(root)
            self.assertNotIn("load_diagnostic", rec)
            exits = [e for e in ev if e["type"] == "EXIT"]
            self.assertEqual(rec["realized_pnl"], sum(e["pnl"] for e in exits))
            book = E.Book(state=st["book"])
            self.assertEqual(rec["positions_count"], len(book.open))
            self.assertEqual(rec["swap"]["equity"], round(book.cash + book.invested))
            self.assertEqual(rec["swap"]["withdrawn"], round(book.pool))                    # 1.3.8: the savings = withdrawn - refilled
            self.assertEqual(rec["swap"]["withdrawn_total"] - rec["swap"]["refilled_total"], round(book.pool), (rec["swap"],))
            self.assertEqual(rec["performance_by_frame"]["day"]["closed_count"], len(exits))
            entries = [e for e in ev if e["type"] == "ENTRY"]
            buys = [r for r in rec["executions"] if r["side"] == "BUY"]
            self.assertEqual(len(buys), len(entries))
            self.assertEqual(sum(1 for r in rec["executions"] if r["side"] == "SELL"), len(exits))
            self.assertTrue(all(r["tf"] == "day" for r in rec["positions"]))
            led.close()

    def test_the_wallet_never_goes_negative_and_the_withdrawn_money_is_kept_apart(self):
        with tempfile.TemporaryDirectory() as root:
            led, st, ev = self.run_all(root)
            book = E.Book(state=st["book"])
            self.assertGreaterEqual(book.cash, 0)
            self.assertAlmostEqual(book.total(), book.cash + book.invested + book.pool)
            self.assertLessEqual(len(book.open), E.SLOTS)
            led.close()

    def test_a_missing_ledger_gives_an_empty_record_not_an_error(self):
        with tempfile.TemporaryDirectory() as root:
            rec = H.ledger_record(root)
            self.assertEqual(rec["positions"], [])
            self.assertIn("load_diagnostic", rec)


class FakeSource:
    def __init__(self):
        self.rows = {"KRW-" + k: [r for r in v] for k, v in ROWS.items()}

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


class DailyRun(unittest.TestCase):
    def test_late_days_are_settled_but_new_orders_exist_only_for_the_latest_closed_day(self):
        with tempfile.TemporaryDirectory() as root:
            led = LG.Ledger(root)
            # start the state a few days before the end: the engine must catch up day by day
            state = E.new_state()
            state["last_day"] = LAST - 4
            now = dt.datetime.fromtimestamp((LAST + 1) * 86400 + 600, dt.timezone.utc)
            n = S.run_days(root, led, state, FakeSource(), now)
            self.assertEqual(n, 4)
            self.assertEqual(led.load_state()["last_day"], LAST)
            for o in led.load_state()["pending"]:
                self.assertEqual(o["signal_day"], LAST)
            self.assertEqual(S.run_days(root, led, led.load_state(), FakeSource(), now), 0)        # nothing to do twice
            led.close()

    def test_a_scan_started_late_in_the_day_still_places_the_orders_marked_late_v1310(self):
        """1.4.0: a scan after the order window (an Upbit outage, an app restart) used to drop the signals of that day silently; the orders are placed now, marked, judged only on the hours after the placement."""
        with tempfile.TemporaryDirectory() as root:
            led = LG.Ledger(root)
            state = E.new_state()
            state["last_day"] = LAST - 2
            now = dt.datetime.fromtimestamp((LAST + 1) * 86400 + 5 * 3600, dt.timezone.utc)      # 5 hours after the close
            S.run_days(root, led, state, FakeSource(), now)
            st = led.load_state()
            self.assertEqual(st["last_day"], LAST)
            for o in st["pending"]:
                self.assertEqual(o["late_at"], int(now.timestamp()))
            self.assertTrue(all(o["signal_day"] == LAST for o in st["pending"]))
            led.close()

    def test_an_on_time_scan_marks_no_order_late(self):
        with tempfile.TemporaryDirectory() as root:
            led = LG.Ledger(root)
            state = E.new_state()
            state["last_day"] = LAST - 2
            now = dt.datetime.fromtimestamp((LAST + 1) * 86400 + 600, dt.timezone.utc)
            S.run_days(root, led, state, FakeSource(), now)
            self.assertTrue(all(not o.get("late_at") for o in led.load_state()["pending"]))
            led.close()

    def test_a_stopped_swap_strategy_creates_no_order(self):
        import unittest.mock as mock
        with tempfile.TemporaryDirectory() as root, mock.patch.object(SP, "is_paused", lambda m, s, f=None: (m, s) == ("coin", "swap")):
            led = LG.Ledger(root)
            state = E.new_state()
            state["last_day"] = LAST - 2
            now = dt.datetime.fromtimestamp((LAST + 1) * 86400 + 600, dt.timezone.utc)
            S.run_days(root, led, state, FakeSource(), now)
            self.assertEqual(led.load_state()["pending"], [])
            led.close()


class Retirement(unittest.TestCase):
    def test_reference_bar_of_coins_and_stocks_takes_no_entry_and_cannot_be_resumed(self):
        for market, sid in (("coin", "reference"), ("stock", "at")):
            self.assertTrue(SP.is_paused(market, sid))
            self.assertTrue(SP.is_paused(market, sid, "30m"))
            SP.set_paused(market, sid, "*", False)
            self.assertTrue(SP.is_paused(market, sid))
        self.assertTrue(SP.is_paused("coin", "ma"))           # 0.4.2: the old coin strategies take no new entry, their holdings are still sold
        self.assertFalse(SP.is_paused("coin", "unified"))
        self.assertFalse(SP.is_paused("stock", "ma"))

    def test_swap_is_a_stoppable_strategy(self):
        self.assertTrue(SP.valid_scope("coin", "swap"))


class Wiring(unittest.TestCase):
    def test_runtime_starts_the_scan_and_the_hub_carries_the_record(self):
        s = (PY / "android_runtime_v078.py").read_text("utf8")
        self.assertIn("_swap.start(root)", s)
        self.assertIn("_sp133.retire_discarded()", s)
        self.assertIn("swap_hub_v133", s)

    def test_screens_list_the_swap_strategy_first_and_the_discarded_reference_bar_is_not_a_strategy_of_the_screens(self):
        a = (JAVA / "UnifiedVisualActivity.java").read_text("utf8")
        self.assertIn('{"swap","스와핑"},{"panic","마켓패닉"},{"general","기준봉"},{"sref","기준봉(S)"}', a)   # 1.5.9: 마켓패닉 is listed right after 스와핑
        # 1.4.2 (owner: \"폐기하라고\"): strategyList / dashboardList never carry the discarded strategy; only the HOLDINGS list (strategyListHeld) keeps one that still has an open position
        self.assertIn('for(String[] d:strategyTable(m))if(!isDiscardedStrategy(m,d[0]))out.add(d);', a)
        self.assertIn('for(String[] d:strategyTable(m))if(!isDiscardedStrategy(m,d[0])||discardedStillHeld(m,d[0]))out.add(d);', a)
        self.assertNotIn("기준봉(폐기)", a)                                    # owner 2026-12-06: no '(폐기)' label anywhere, the strategy is gone from the screens
        self.assertNotIn('addFrameOperationSection("기준봉", "coin","general",settings);', a)
        self.assertNotIn('addFrameOperationSection("기준봉", "stock","at",settings);', a)
        self.assertIn('if(!validStrategy)strategy="stock".equals(market)?"ma":"swap";', a)
        self.assertIn('"coin/swap"', (JAVA / "IntegratedVisualViews.java").read_text("utf8"))
        self.assertIn('!"swap".equals(strategy)', (JAVA / "StrategyDashboardScope.java").read_text("utf8"))

    def test_an_open_position_of_the_discarded_strategy_stays_visible_until_it_is_closed(self):
        a = (JAVA / "UnifiedVisualActivity.java").read_text("utf8")
        self.assertIn("st.positions.length()>0", a)
        self.assertIn("st.pending.length()>0", a)

    def test_the_pause_dialog_has_no_row_of_a_discarded_strategy(self):
        rows = {r["id"] for r in SP.snapshot()["markets"]["coin"]}
        self.assertNotIn("reference", rows)
        self.assertNotIn("swap", rows)                        # 0.4.2: wound down for good, so there is nothing to switch
        self.assertIn("unified", rows)
        self.assertNotIn("at", {r["id"] for r in SP.snapshot()["markets"]["stock"]})
        self.assertTrue(SP.is_paused("coin", "reference"))

    def test_the_swap_strategy_is_not_a_short_strategy_so_it_counts_in_the_profit(self):
        a = (JAVA / "UnifiedVisualActivity.java").read_text("utf8")
        self.assertIn('private static boolean isShortStrategy(String s){return "sref".equals(s)||"sma".equals(s);}', a)


if __name__ == "__main__":
    unittest.main()
