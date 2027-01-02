"""1.5.9: 마켓패닉 (coin, paper): the signals, the fills and exits, the account rules, the ledger / hub record, the daily scan and the retirement of the coin MarketTrend entries."""
import datetime as dt
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app" / "src" / "main" / "python"))
import market_panic_engine_v159 as E  # noqa: E402
import market_panic_ledger_v159 as LG  # noqa: E402
import market_panic_v159 as RT  # noqa: E402
import strategy_pause_v0730 as SP  # noqa: E402

DAY = 20000
MARK = 777.0


def crash_rows(n=460, last_day=DAY):
    """300 days at 300, a slide to 120, then -25 % in 5 days: 98 % of the last 90 days' volume traded above the close, far under the 365-day price and the 200-day mean (3 of the 5 measures)."""
    px = [300.0] * 300
    px += [300.0 - (180.0 * k / 144.0) for k in range(145)]
    px += [120.0, 112.0, 104.0, 97.0, 90.0]
    px = px[-n:]
    rows = []
    for i, c in enumerate(px):
        vol = 20_000_000.0
        rows.append((last_day - (len(px) - 1 - i), c, c * 1.01, c * 0.99, c, vol, vol * c))
    return rows


def flat_rows(n=460, last_day=DAY, price=100.0, vol=50_000_000.0):
    return [(last_day - (n - 1 - i), price, price * 1.01, price * 0.99, price, vol, vol * price) for i in range(n)]


def bar(day, o, h, l, c):
    return (day, o, h, l, c, 1.0, 1e10)


class Signals(unittest.TestCase):
    def test_panic_signal_true_on_a_crash_false_on_flat(self):
        ok, f = E.panic_signal(crash_rows())
        self.assertTrue(ok, f)
        self.assertGreaterEqual(E.panic_score(f), 3)
        self.assertLessEqual(f["d5"], -0.20)
        self.assertFalse(E.panic_signal(flat_rows())[0])
        self.assertFalse(E.panic_signal(crash_rows()[-300:])[0])          # fewer than 400 days: no signal

    def test_rel_signal(self):
        btc = flat_rows(price=100.0)
        btc[-1] = (DAY, 100.0, 131.0, 99.0, 130.0, 1.0, 1e12)           # BTC +30 % on the last day
        coin = [(r[0], 50.0, 50.5, 49.5, 50.0, 1.0, 5e9) for r in btc]
        coin[-1] = (DAY, 50.0, 52.5, 49.8, 52.0, 1.0, 5e9)               # the coin +4 %: green, above its 50-day mean, far behind BTC
        ok, f = E.rel_signal(coin, btc)
        self.assertTrue(ok, f)
        self.assertLess(f["z"], -2.0)
        coin[-1] = (DAY, 52.0, 52.5, 49.8, 50.0, 1.0, 5e9)               # a red day: no signal
        self.assertFalse(E.rel_signal(coin, btc)[0])
        self.assertIsNone(E.rel_features(coin[-30:], btc[-30:]))

    def test_exit_rules(self):
        p = {"sleeve": "PANIC", "entry": 100.0, "peak": None, "days": 0}
        self.assertIsNone(E.exit_bar(p, bar(1, 100, 119, 95, 110)))       # no +20 % touch
        self.assertIsNone(E.exit_bar(p, bar(2, 110, 121, 105, 115)))      # touch: the peak starts, no exit on the touch day
        self.assertEqual(p["peak"], 121)
        px, kind = E.exit_bar(p, bar(3, 118, 119, 117, 118))              # 117 <= 121 * 0.98 = 118.58
        self.assertEqual(kind, "TRAIL")
        self.assertAlmostEqual(px, 118 * (1 - E.PANIC_SLIP), places=6)
        q = {"sleeve": "PANIC", "entry": 100.0, "peak": None, "days": E.PANIC_DAYS - 1}
        self.assertEqual(E.exit_bar(q, bar(4, 100, 101, 99, 100))[1], "TIME_14D")
        r = {"sleeve": "REL", "entry": 100.0, "peak": None, "days": E.REL_DAYS - 1}
        self.assertEqual(E.exit_bar(r, bar(5, 100, 101, 99, 100))[1], "TIME_30D")


class Account(unittest.TestCase):
    def setUp(self):
        self._p, self._r = E.panic_signal, E.rel_signal
        E.panic_signal = lambda rows: ((rows[-1][4] == MARK), {"d5": -0.25 if rows[-1][4] == MARK else 0.0})
        E.rel_signal = lambda rows, btc: ((rows[-1][4] == MARK + 1), {"z": -2.5})

    def tearDown(self):
        E.panic_signal, E.rel_signal = self._p, self._r

    def bars_for(self, day, special=MARK, name="KRW-AAA"):
        rows = [(day - 2, 800.0, 810.0, 790.0, 800.0, 1.0, 1e10), (day - 1, 800.0, 810.0, 790.0, 800.0, 1.0, 1e10), (day, 800.0, 810.0, 770.0, special, 1.0, 1e10)]
        return {name: rows, "KRW-BTC": flat_rows(price=100.0, last_day=day)}

    def test_panic_order_fill_trail_and_compounding(self):
        st = E.new_state()
        ev = E.scan(st, DAY, self.bars_for(DAY), {"KRW-AAA": 800.0})
        self.assertEqual([e["type"] for e in ev], ["ORDER"])
        self.assertAlmostEqual(ev[0]["limit"], 760.0)
        self.assertEqual(st["pending"][0]["valid_day"], DAY + 1)
        fill = {"KRW-AAA": [bar(DAY + 1, 800, 805, 750, 780)], "KRW-BTC": flat_rows(last_day=DAY + 1)}
        ev = E.scan(st, DAY + 1, fill, {}, create_orders=False)
        self.assertEqual([e["type"] for e in ev], ["ENTRY"])
        self.assertEqual(ev[0]["size"], 200_000)
        self.assertAlmostEqual(ev[0]["price"], 760.0, places=6)    # R35 (1.6.6): a resting limit buy fills AT the limit, no slippage
        entry = ev[0]["price"]
        touch = {"KRW-AAA": [bar(DAY + 2, 780, entry * 1.21, 770, entry * 1.1)]}
        self.assertEqual(E.scan(st, DAY + 2, touch, {}, create_orders=False), [])
        drop = {"KRW-AAA": [bar(DAY + 3, entry * 1.15, entry * 1.16, entry * 1.1, entry * 1.12)]}
        ev = E.scan(st, DAY + 3, drop, {}, create_orders=False)
        self.assertEqual(ev[0]["kind"], "TRAIL")
        self.assertGreater(ev[0]["pnl"], 0)
        self.assertEqual(st["realized"], ev[0]["pnl"])
        self.assertEqual(st["open"], [])
        ok, cost = E.room(st, "PANIC", "KRW-BBB")
        self.assertTrue(ok)
        self.assertGreater(cost, 200_000)                                # 10 % of a bigger equity

    def test_unfilled_order_expires_and_stopped_strategy_creates_nothing(self):
        st = E.new_state()
        E.scan(st, DAY, self.bars_for(DAY), {"KRW-AAA": 800.0})
        ev = E.scan(st, DAY + 1, {"KRW-AAA": [bar(DAY + 1, 800, 805, 780, 790)]}, {}, create_orders=False)
        self.assertEqual(ev[0]["type"], "EXPIRED")
        self.assertEqual(ev[0]["reason"], "NOT_FILLED")
        st2 = E.new_state()
        self.assertEqual(E.scan(st2, DAY, self.bars_for(DAY), {"KRW-AAA": 800.0}, create_orders=True, entries=False), [])
        self.assertEqual(E.scan(st2, DAY + 1, self.bars_for(DAY + 1), {"KRW-AAA": 800.0}, blocked={"KRW-AAA"}), [])

    def test_rel_market_buy_and_time_exit_one_coin_one_position(self):
        st = E.new_state()
        ev = E.scan(st, DAY, self.bars_for(DAY, special=MARK + 1), {"KRW-AAA": 800.0})
        self.assertEqual([e["type"] for e in ev], ["ORDER", "ENTRY"])
        self.assertEqual(ev[1]["size"], 300_000)
        self.assertAlmostEqual(ev[1]["price"], 800.0 * 1.003)
        self.assertEqual(st["open"][0]["entry_day"], DAY + 1)
        self.assertEqual(E.scan(st, DAY + 1, {"KRW-AAA": [bar(DAY + 1, 800, 801, 799, 800)]}, {}, create_orders=False), [])   # the entry day bar is not an exit day
        again = E.scan(st, DAY + 1, self.bars_for(DAY + 1, special=MARK + 1), {"KRW-AAA": 800.0})
        self.assertEqual([e["type"] for e in again], [])                 # held: no second position
        out = None
        for k in range(2, 2 + E.REL_DAYS):
            ev = E.scan(st, DAY + k, {"KRW-AAA": [bar(DAY + k, 800, 805, 795, 810)]}, {}, create_orders=False)
            if ev:
                out = (k, ev[0])
        self.assertEqual(out[1]["kind"], "TIME_30D")
        self.assertEqual(out[0], 1 + E.REL_DAYS)

    def test_cap_and_cash(self):
        st = E.new_state()
        for i in range(E.CAP):
            st["open"].append({"id": i + 1, "sleeve": "REL", "market": "KRW-C%d" % i, "entry_day": 1, "entry": 1.0, "qty": 1.0, "cost": 100_000, "peak": None, "days": 0, "limit": 1.0})
        self.assertEqual(E.room(st, "PANIC", "KRW-NEW"), (False, "CAP"))
        st["open"] = st["open"][:3]
        self.assertEqual(E.room(st, "PANIC", "KRW-C1"), (False, "HELD"))
        st["open"][0]["cost"] = 1_900_000
        self.assertEqual(E.room(st, "REL", "KRW-NEW"), (False, "CASH"))


class LedgerAndScan(unittest.TestCase):
    def test_ledger_round_trip_and_record(self):
        with tempfile.TemporaryDirectory() as td:
            lg = LG.Ledger(td)
            st = E.new_state()
            ev = [{"type": "ORDER", "id": 1, "side": "PANIC", "market": "KRW-AAA", "signal_day": DAY, "valid_day": DAY + 1, "limit": 760.0, "rsi": -0.25}]
            st["next_id"] = 2
            self.assertTrue(lg.apply(st, ev))
            rec = LG.ledger_record(td)
            self.assertEqual(rec["pending_count"], 1)
            self.assertEqual(rec["pending"][0]["market"], "KRW-AAA")
            ev = [{"type": "ENTRY", "id": 1, "side": "PANIC", "market": "KRW-AAA", "day": DAY + 1, "price": 763.8, "size": 200_000, "limit": 760.0, "rsi": -0.25}]
            self.assertTrue(lg.apply(st, ev, marks={1: (800.0, 1_800_000_000)}))
            rec = LG.ledger_record(td)
            self.assertEqual(rec["positions_count"], 1)
            self.assertEqual(rec["accounts"][0]["cash"], 1_800_000)
            ev = [{"type": "EXIT", "id": 1, "day": DAY + 3, "price": 900.0, "kind": "TRAIL", "net_pct": 17.0, "pnl": 33_000}]
            self.assertTrue(lg.apply(st, ev))
            rec = LG.ledger_record(td)
            self.assertEqual(rec["realized_pnl"], 33_000)
            self.assertEqual(rec["win_rate"], 100.0)
            lg.save_bars("KRW-AAA", [(DAY - 1, 1, 2, 1, 2, 3.0, 4.0), (DAY, 2, 3, 2, 3, 3.0, 4.0)])
            self.assertEqual(len(lg.bars("KRW-AAA")), 2)
            self.assertEqual(LG.ledger_record(tempfile.gettempdir() + "/nothing-here-159")["load_diagnostic"]["stage"], "PANIC_LEDGER_NOT_READY")
            lg.close()

    def test_run_days_with_a_fake_source(self):
        import old_entry_v042
        old_entry_v042.lift(self)                            # 0.4.2: this test is about the old entry rule itself
        now = dt.datetime.fromtimestamp((DAY + 1) * 86400 + 600, RT.UTC)

        class Fake:
            def universe(self, n=100):
                return ["KRW-AAA"]

            def days(self, market, today, missing):
                rows = crash_rows(last_day=today - 1) if market == "KRW-AAA" else flat_rows(last_day=today - 1, price=100.0)
                return rows[-missing:] if missing < len(rows) else rows

            def live_opens(self, markets):
                return {m: 100.0 for m in markets}

            def warned_markets(self):
                return []

        with tempfile.TemporaryDirectory() as td:
            lg = LG.Ledger(td)
            st = E.new_state()
            n = RT.run_days(td, lg, st, Fake(), now)
            self.assertEqual(n, 1)
            self.assertEqual(st["last_day"], DAY)
            self.assertEqual(len(st["pending"]), 1)                       # the crash coin got its resting limit order
            self.assertAlmostEqual(st["pending"][0]["limit"], 95.0)
            self.assertEqual(lg.load_state()["last_day"], DAY)
            self.assertEqual(RT.run_days(td, lg, st, Fake(), now), 0)     # the same day is not processed twice
            lg.close()


class Retirement(unittest.TestCase):
    def test_coin_trend_stops_with_the_panic_account_it_pays_from_stock_trend_is_untouched(self):
        # 0.4.2: 유니파이드 전략 replaces 마켓패닉; the coin MarketTrend bought with that account's money, so both take no new entry
        self.assertTrue(SP.is_paused("coin", "trend"))
        self.assertFalse(SP.is_paused("stock", "trend"))
        self.assertTrue(SP.is_paused("coin", "reference"))
        self.assertTrue(SP.valid_scope("coin", "panic"))
        self.assertTrue(SP.is_paused("coin", "panic"))


class Wiring(unittest.TestCase):
    def test_runtime_starts_the_threads_hub_carries_the_record_and_screens_list_the_strategy(self):
        py = Path(__file__).resolve().parents[1] / "app" / "src" / "main" / "python"
        java = Path(__file__).resolve().parents[1] / "app" / "src" / "main" / "java" / "com" / "artitrade" / "mobile"
        rt = (py / "android_runtime_v078.py").read_text("utf8")
        self.assertIn("_mpanic.start(root)", rt)
        self.assertNotIn("_bottom.start(root)", rt)      # 0.4.4 (owner 2027-01-02): the record-only log is not collected any more
        self.assertIn("market_panic_ledger_v159", rt)
        ui = (java / "UnifiedVisualActivity.java").read_text("utf8")
        self.assertIn('{"panic","마켓패닉"}', ui)
        self.assertIn('("coin".equals(m)&&"trend".equals(s))', ui)            # 1.6.5: the coin MarketTrend is the third sleeve INSIDE 마켓패닉: its own list entry stays hidden
        self.assertIn('"swap","panic","general"', ui)
        self.assertIn('"panic".equals(strategy)', (java / "StrategyDashboardScope.java").read_text("utf8"))
        self.assertIn("coin/bottom/bottom_record.sqlite3", (py / "android_research_bundle.py").read_text("utf8"))


class ScreenWiring(unittest.TestCase):
    def test_integrated_line_leaves_out_hidden_strategies_and_daily_tab_has_the_weekday_section(self):
        java = Path(__file__).resolve().parents[1] / "app" / "src" / "main" / "java" / "com" / "artitrade" / "mobile"
        ui = (java / "UnifiedVisualActivity.java").read_text("utf8")
        self.assertIn("if(isShortStrategy(strategyName)||isDiscardedStrategy(m,strategyName)){", ui)
        self.assertIn("if(!isShortStrategy(strategyName)&&!isDiscardedStrategy(m,strategyName))integratedEvents.add(event);", ui)
        self.assertIn("        addWeekdaySection();\n        TextView note=text(", ui)
        self.assertIn('weekdayTable("주식",stock)', ui)
        self.assertIn('weekdayTable("코인",coin)', ui)
        self.assertIn("WeekdayProfitV1590.add(", ui)
        self.assertTrue((java / "WeekdayProfitV1590.java").exists())


if __name__ == "__main__":
    unittest.main()
