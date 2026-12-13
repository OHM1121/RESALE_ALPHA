"""1.6.7 (#297): the idle-seed filler (채움) of 마켓패닉: signal, exits, yielding its room, the shared account lock, the ledger rows and the screen record."""
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app" / "src" / "main" / "python"))
import market_panic_engine_v159 as E  # noqa: E402
import market_panic_ledger_v159 as LG  # noqa: E402
import panic_filler_v167 as PF  # noqa: E402

T0 = 1_800_000_000 // 300 * 300     # a bar start


def closes(btc_then, btc_now, coins):
    out = {"KRW-BTC": {T0 - 12 * 300: btc_then, T0: btc_now}}
    for m, (a, b) in coins.items():
        out[m] = {T0 - 12 * 300: a, T0: b}
    return out


class Signal(unittest.TestCase):
    def test_btc_fall_picks_the_three_deepest_coins_that_fell_at_least_as_much(self):
        c = closes(100.0, 97.0, {"KRW-A": (100.0, 90.0), "KRW-B": (100.0, 94.0), "KRW-C": (100.0, 96.0), "KRW-D": (100.0, 99.0), "KRW-E": (100.0, 97.0)})
        bret, picks, t = E.fill_signals(c)
        self.assertAlmostEqual(bret, -0.03)
        self.assertEqual(t, T0)
        self.assertEqual([m for _r, m in picks], ["KRW-A", "KRW-B", "KRW-C"])         # D (-1 %) fell less than BTC; E equals BTC but is 4th
        self.assertEqual(len(picks), 3)

    def test_no_signal_when_btc_fell_less_than_two_percent_or_history_is_missing(self):
        self.assertEqual(E.fill_signals(closes(100.0, 98.5, {"KRW-A": (100.0, 90.0)}))[1], [])
        self.assertEqual(E.fill_signals({"KRW-BTC": {T0: 90.0}})[1], [])
        self.assertEqual(E.fill_signals({})[1], [])
        c = closes(100.0, 95.0, {"KRW-A": (100.0, 90.0)})
        del c["KRW-A"][T0 - 12 * 300]                                                    # a coin without the bar one hour ago is skipped
        self.assertEqual(E.fill_signals(c)[1], [])


class Exit(unittest.TestCase):
    def pos(self):
        return {"id": 1, "sleeve": "FILL", "market": "KRW-A", "entry": 100.0, "entry_at": T0 + 20}

    def test_target_is_a_limit_sale_after_the_entry_bar_only(self):
        p = self.pos()
        self.assertIsNone(E.fill_exit(p, [(T0, 110.0)], T0 + 100, 100.0))                # the entry bar does not count
        self.assertEqual(E.fill_exit(p, [(T0, 110.0), (T0 + 300, 103.0)], T0 + 700, 102.0), (103.0, "TP"))   # AT the target: no slippage
        self.assertIsNone(E.fill_exit(p, [(T0 + 300, 102.9)], T0 + 700, 102.0))

    def test_time_exit_after_24_hours_at_the_market_minus_slippage(self):
        p = self.pos()
        hit = E.fill_exit(p, [], T0 + 20 + 24 * 3600, 98.0)
        self.assertEqual(hit[1], "TIME_24H")
        self.assertAlmostEqual(hit[0], 98.0 * (1 - E.FILL_SLIP))
        self.assertIsNone(E.fill_exit(p, [], T0 + 20 + 24 * 3600 - 1, 98.0))
        self.assertIsNone(E.fill_exit(p, [], T0 + 20 + 24 * 3600, None))                # no price: nothing is sold blind


def fill(i, market, entry=100.0, cost=200_000, entry_at=T0):
    return {"id": i, "sleeve": "FILL", "market": market, "entry_day": 1, "entry": entry, "qty": cost * (1 - E.FEE) / entry, "cost": cost, "peak": None, "days": 0, "limit": entry * 1.03, "entry_at": entry_at}


class Yield(unittest.TestCase):
    def test_full_account_a_panic_entry_sells_the_worst_marked_fill_first(self):
        st = E.new_state()
        st["open"] = [fill(i, "KRW-F%d" % i, cost=100_000) for i in range(1, 13)]
        marks = {"KRW-F%d" % i: 100.0 for i in range(1, 13)}
        marks["KRW-F7"] = 90.0
        ev = []
        ok, cost = E.preempt(st, "PANIC", "KRW-NEW", 20000, marks, ev)
        self.assertTrue(ok)
        self.assertEqual([e["kind"] for e in ev], ["YIELD"])
        self.assertEqual(ev[0]["id"], 7)
        self.assertAlmostEqual(ev[0]["price"], 90.0 * (1 - E.FILL_SLIP))
        self.assertEqual(len(st["open"]), 11)

    def test_same_coin_held_by_a_fill_yields_but_a_non_fill_holder_does_not(self):
        st = E.new_state()
        st["open"] = [fill(1, "KRW-X")]
        ok, _c = E.preempt(st, "REL", "KRW-X", 20000, {"KRW-X": 100.0}, [])
        self.assertTrue(ok)
        st = E.new_state()
        st["open"] = [{"id": 1, "sleeve": "PANIC", "market": "KRW-X", "entry_day": 1, "entry": 1.0, "qty": 1.0, "cost": 100_000, "peak": None, "days": 0, "limit": 1.0}]
        ev = []
        self.assertEqual(E.preempt(st, "REL", "KRW-X", 20000, {}, ev), (False, "HELD"))
        self.assertEqual(ev, [])

    def test_cash_shortage_yields_just_enough(self):
        st = E.new_state()
        st["open"] = [fill(i, "KRW-F%d" % i, cost=450_000) for i in range(1, 5)]     # 1,800,000 invested of 2,000,000: a 15 % REL buy (300,000) needs 100,000 more
        ev = []
        ok, cost = E.preempt(st, "REL", "KRW-NEW", 20000, {}, ev)
        self.assertTrue(ok)
        self.assertEqual(len(ev), 1)
        self.assertAlmostEqual(cost, 300_000, delta=500)                              # the equity fell by the slippage of the yielded sale

    def test_daily_scan_never_closes_a_fill_position_on_a_daily_bar(self):
        st = E.new_state()
        st["open"] = [fill(1, "KRW-F1")]
        st["open"][0]["entry_day"] = 1
        bars = {"KRW-F1": [(20000, 100.0, 105.0, 99.0, 104.0, 1.0, 1e10)]}
        self.assertEqual(E.scan(st, 20000, bars, {}, create_orders=False), [])
        self.assertEqual(len(st["open"]), 1)


class FakeSource:
    def __init__(self, now, btc_then, btc_now, coin_ret, highs=None, price=100.0):
        self.now, self.price, self.highs = now, price, highs or {}
        self.bar = (now - 8) // 300 * 300 - 300
        self.data = {"KRW-BTC": (btc_then, btc_now)}
        for m in PF.COINS:
            self.data[m] = (100.0, 100.0 * (1 + coin_ret.get(m, 0.0)))

    def candles(self, market, count, now_ts):
        a, b = self.data.get(market, (100.0, 100.0))
        out = {self.bar - 12 * 300: (a, a, a, a), self.bar: (b, b, b, b)}
        for ts, h in self.highs.get(market, {}).items():
            out[ts] = (b, h, b, b)
        return out

    def prices(self, markets):
        return {m: self.price for m in markets}


class Cycle(unittest.TestCase):
    NOW = 1_800_000_000 // 300 * 300 + 300 + 10        # 10 s after a bar close

    def test_signal_buys_three_coins_once_per_bar_and_the_rows_carry_the_second(self):
        with tempfile.TemporaryDirectory() as td:
            lg = LG.Ledger(td)
            src = FakeSource(self.NOW, 100.0, 97.0, {"KRW-ETH": -0.08, "KRW-SOL": -0.06, "KRW-XRP": -0.05, "KRW-ADA": -0.2})
            r = PF.step(td, lg, src, self.NOW)
            self.assertEqual(r["entries"], 3)
            st = lg.load_state()
            self.assertEqual(sorted(p["market"] for p in st["open"]), ["KRW-ETH", "KRW-SOL", "KRW-XRP"])    # ADA is not in the coin list
            self.assertTrue(all(p["sleeve"] == "FILL" and p["cost"] == 200_000 for p in st["open"]))
            self.assertAlmostEqual(st["open"][0]["entry"], 100.0 * (1 + E.FILL_SLIP))
            self.assertEqual(PF.step(td, lg, src, self.NOW + 20)["entries"], 0)                                # the same bar is never processed twice
            rec = LG.ledger_record(td)
            self.assertEqual(len(rec["positions"]), 3)
            self.assertTrue(all(p["rule"] == "FILL" and p["entry_at"].endswith("+09:00") and p["hold_until"] > p["entry_at"] for p in rec["positions"]))
            self.assertEqual(rec["positions"][0]["name"].split(" · ")[1], "채움(마켓패닉)")
            lg.close()

    def test_old_signal_paused_strategy_and_warned_coin_buy_nothing(self):
        with tempfile.TemporaryDirectory() as td:
            lg = LG.Ledger(td)
            src = FakeSource(self.NOW, 100.0, 97.0, {"KRW-ETH": -0.08})
            self.assertEqual(PF.step(td, lg, src, self.NOW + 200)["entries"], 0)          # the bar closed more than 2 minutes ago
            src2 = FakeSource(self.NOW + 300, 100.0, 97.0, {"KRW-ETH": -0.08})
            self.assertEqual(PF.step(td, lg, src2, self.NOW + 300, paused=True)["entries"], 0)
            src3 = FakeSource(self.NOW + 600, 100.0, 97.0, {"KRW-ETH": -0.08})
            self.assertEqual(PF.step(td, lg, src3, self.NOW + 600, warned={"KRW-ETH"})["entries"], 0)
            lg.close()

    def test_target_hit_closes_at_the_target_and_books_the_profit(self):
        with tempfile.TemporaryDirectory() as td:
            lg = LG.Ledger(td)
            src = FakeSource(self.NOW, 100.0, 97.0, {"KRW-ETH": -0.08})
            PF.step(td, lg, src, self.NOW)
            entry = lg.load_state()["open"][0]["entry"]
            later = self.NOW + 900
            src2 = FakeSource(later, 100.0, 99.5, {}, highs={"KRW-ETH": {src.bar + 600: entry * 1.031}})
            r = PF.step(td, lg, src2, later)
            self.assertEqual(r["exits"], 1)
            st = lg.load_state()
            self.assertEqual(st["open"], [])
            self.assertGreater(st["realized"], 0)
            rec = LG.ledger_record(td)
            sells = [e for e in rec["executions"] if e["side"] == "SELL"]
            self.assertEqual(len(sells), 1)
            self.assertIn("지정가", sells[0]["reason"])
            lg.close()

    def test_run_days_keeps_a_fill_position_written_after_the_loop_read_the_state(self):
        import market_panic_v159 as RT
        with tempfile.TemporaryDirectory() as td:
            lg = LG.Ledger(td)
            src = FakeSource(self.NOW, 100.0, 97.0, {"KRW-ETH": -0.08})
            PF.step(td, lg, src, self.NOW)                                                 # the FILL thread has written its position ...
            stale = E.new_state()                                                          # ... the daily scan loop still holds the state read BEFORE
            import datetime as dt
            day = self.NOW // 86400
            now = dt.datetime.fromtimestamp(day * 86400 + 600, RT.UTC)

            class Fake:
                def universe(self, n=100):
                    return ["KRW-AAA"]

                def days(self, market, today, missing):
                    return [(today - 1 - i, 100.0, 101.0, 99.0, 100.0, 5e7, 5e9) for i in range(min(missing, 460))][::-1]

                def live_opens(self, markets):
                    return {m: 100.0 for m in markets}

                def warned_markets(self):
                    return []

                def marks(self, markets):
                    return {m: 100.0 for m in markets}

            RT.run_days(td, lg, stale, Fake(), now)
            self.assertEqual(len(lg.load_state()["open"]), 1)
            self.assertEqual(lg.load_state()["open"][0]["sleeve"], "FILL")
            lg.close()


class Wiring(unittest.TestCase):
    def test_started_next_to_the_panic_thread_and_in_the_catalogue(self):
        root = Path(__file__).resolve().parents[1] / "app" / "src" / "main" / "python"
        text = (root / "android_runtime_v078.py").read_text()
        self.assertLess(text.index("_mpanic.start(root)"), text.index("_pfill.start(root)"))
        self.assertEqual(len(PF.COINS), 20)
        self.assertNotIn("KRW-BTC", PF.COINS)
        self.assertEqual(E.SIZE["FILL"], 0.10)


if __name__ == "__main__":
    unittest.main()
