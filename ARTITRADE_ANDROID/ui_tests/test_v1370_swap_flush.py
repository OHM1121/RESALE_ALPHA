"""1.3.7 (owner 2026-12-06): candidate 6 = the long in a bear panic inside the 스와핑 account (ENTRY_EDGE section 63 / 64).
Rules: regime NOT up, RSI(2) < 10, >= 6 coins down >= 5 %, buy limit 8 % below the close (0.4 % through), exit close > MA5 at the next open or the close of the 3rd day, long costs, no coin listed < 90 days.
The synthetic fixture swap_golden_v133.json also holds the candidate-6 trades and the account of the RESEARCH (tools/artitrade/analysis/capswapgolden.py: capproof.engine hold = 3, a capwdtrade.sim copy with the program's
'one position per coin'); the program engine must give the same trades and the same account."""
import tempfile
import unittest

import swap_engine_v133 as E
import swap_hub_v133 as H
import swap_ledger_v133 as LG
from test_v1330_swap_engine import GOLD, LAST, DAY0, replay, trades_of


class FlushRules(unittest.TestCase):
    def rows(self, closes, day0=100):
        return [(day0 + i, c, c * 1.01, c * 0.99, c) for i, c in enumerate(closes)]

    def test_signal_needs_the_regime_down_the_breadth_and_a_low_rsi(self):
        rows = self.rows([100, 99, 97, 94, 90, 85, 80, 74])                      # a steady fall: RSI(2) near 0
        i = len(rows) - 1
        s = E.flush_signal(rows, i, False, 6)
        self.assertIsNotNone(s)
        self.assertAlmostEqual(s[0], 74 * 0.92)                                  # the limit is 8 % below the signal close
        self.assertLess(s[1], 10.0)
        self.assertIsNone(E.flush_signal(rows, i, True, 6))                      # the regime is up: candidate 4's world
        self.assertIsNone(E.flush_signal(rows, i, None, 6))                      # unknown regime: no order
        self.assertIsNone(E.flush_signal(rows, i, False, 5))                     # fewer than 6 coins down >= 5 %
        calm = self.rows([100, 101, 100, 101, 100, 101, 102, 101])
        self.assertIsNone(E.flush_signal(calm, len(calm) - 1, False, 9))         # RSI(2) not below 10

    def test_the_fill_is_the_long_rule_with_the_wider_limit(self):
        bar = (200, 100.0, 101.0, 91.0, 95.0)                                    # the limit 92 is traded through by 0.4 %: low 91 <= 92 * 0.996
        self.assertEqual(E.fill_price("FLUSH", 92.0, bar), 92.0)
        self.assertIsNone(E.fill_price("FLUSH", 92.0, (200, 100.0, 101.0, 91.8, 95.0)))      # touched, not through
        self.assertEqual(E.fill_price("FLUSH", 92.0, (200, 90.0, 95.0, 85.0, 93.0)), 90.0)  # a gap below the limit fills at the open

    def test_the_exit_is_the_third_day_or_the_close_above_the_five_day_average(self):
        rows = self.rows([100, 100, 100, 100, 100, 90, 88, 86, 84, 82])
        j0 = 6                                                                   # filled on the 7th bar (day 1)
        self.assertIsNone(E.exit_rule("FLUSH", rows, 6, j0))
        self.assertIsNone(E.exit_rule("FLUSH", rows, 7, j0))
        self.assertEqual(E.exit_rule("FLUSH", rows, 8, j0), ("TIME", 84))        # day 3 close
        self.assertIsNone(E.exit_rule("LONG", rows, 8, j0))                      # candidate 4 still holds (10 days)
        up = self.rows([100, 100, 100, 100, 100, 90, 85, 99])
        self.assertEqual(E.exit_rule("FLUSH", up, 7, 6), ("NEXT_OPEN", None))    # the close is above the 5-day average
        self.assertEqual(E.hold_of("FLUSH"), 3)
        self.assertEqual(E.hold_of("LONG"), 10)

    def test_net_percent_is_the_long_formula(self):
        self.assertAlmostEqual(E.net_percent("FLUSH", 100.0, 110.0, 0.3), E.net_percent("LONG", 100.0, 110.0, 0.3))
        self.assertTrue(E.is_long("FLUSH") and E.is_long("LONG") and not E.is_long("SHORT"))


class FlushParity(unittest.TestCase):
    def setUp(self):
        self._flush = E.ENABLE_FLUSH
        self._long_rsi = E.LONG_RSI
        self._flush_d5 = E.FLUSH_D5_MIN
        E.LONG_RSI = 20.0                                                   # 1.6.8 moved candidate 4 to <= 10; the golden replays of the 1.3.x research use the old rule
        E.FLUSH_D5_MIN = None                                               # 0.3.46 added the -30 % 5-day floor; the 1.3.x golden fixture predates it
        E.ENABLE_FLUSH = True

    def tearDown(self):
        E.ENABLE_FLUSH = self._flush
        E.LONG_RSI = self._long_rsi
        E.FLUSH_D5_MIN = self._flush_d5

    def test_the_uncapped_flush_trades_equal_the_research_trades(self):
        st, ev = replay(caps=False)
        cut = (LAST - E.FLUSH_HOLD) * 86400
        mine = [t for t in trades_of(ev) if t["side"] == "FLUSH" and t["t0"] <= cut]
        want = sorted([{"side": "FLUSH", "m": x["m"][4:] if x["m"].startswith("KRW-") else x["m"], "t0": x["t0"], "t1": x["t1"], "r": x["r"]} for x in GOLD["flush"]], key=lambda x: (x["t0"], x["m"]))
        want = [t for t in want if t["t0"] <= cut]
        self.assertGreaterEqual(len(want), 8)
        self.assertEqual(len(mine), len(want), (len(mine), len(want)))
        for a, b in zip(mine, want):
            self.assertEqual((a["m"], a["t0"], a["t1"]), (b["m"], b["t0"], b["t1"]))
            self.assertAlmostEqual(a["r"], b["r"], places=3)

    def test_the_account_with_candidate_6_equals_the_research_account(self):
        st, ev = replay(caps=True)
        book = E.Book(state=st["book"])
        acc = GOLD["account_a"]
        self.assertEqual(sum(1 for e in ev if e["type"] == "ENTRY"), acc["taken"])
        self.assertEqual(sum(1 for e in ev if e["type"] == "ENTRY" and e["side"] == "FLUSH"), acc["taken_flush"])
        self.assertGreaterEqual(acc["taken_flush"], 3)
        mine = {tuple(m["key"]): m for m in book.months}
        compared = 0
        for m in acc["months"]:
            key = (m[0], m[1])
            if key not in mine or key >= (2025, 3):
                continue
            self.assertAlmostEqual(mine[key]["pnl"], m[2], delta=1.0, msg=str(key))
            self.assertAlmostEqual(mine[key]["base"], m[3], delta=1.0, msg=str(key))
            self.assertAlmostEqual(mine[key]["pool"], m[4], delta=1.0, msg=str(key))
            compared += 1
        self.assertGreaterEqual(compared, 12)

    def test_the_daily_entry_limit_is_lifted_and_only_the_slots_cap_the_entries_v139(self):
        self.assertEqual(E.PER_DAY, 5)
        self.assertGreaterEqual(E.PER_DAY, E.SLOTS)
        st, ev = replay(caps=True)
        per_day = {}
        for e in ev:
            if e["type"] == "ENTRY":
                per_day[e["day"]] = per_day.get(e["day"], 0) + 1
        self.assertGreaterEqual(max(per_day.values()), 3, per_day)            # the 2-a-day limit of 1.3.3 .. 1.3.8 would have skipped the third
        self.assertLessEqual(max(per_day.values()), E.SLOTS)

    def test_a_flush_position_blocks_nothing_of_the_other_sleeves_and_obeys_the_slots(self):
        st, ev = replay(caps=True)
        book = E.Book(state=st["book"])
        self.assertLessEqual(len(book.open), E.SLOTS)
        for e in ev:
            if e["type"] == "ENTRY" and e["side"] == "FLUSH":
                self.assertGreater(e["size"], 0)


class FlushInTheLedgerAndTheScreens(unittest.TestCase):
    def test_flush_rows_are_titled_as_candidate_6_bought_and_sold_with_the_3_day_text(self):
        E_flush = E.ENABLE_FLUSH
        E.ENABLE_FLUSH = True
        try:
            with tempfile.TemporaryDirectory() as root:
                led = LG.Ledger(root)
                st = E.new_state()
                krw = {"KRW-" + k: v for k, v in __import__("test_v1330_swap_engine").ROWS.items()}
                order = {m: i for i, m in enumerate(krw)}
                events = []
                for day in range(DAY0, LAST + 1):
                    k = {m: [r for r in rows if r[0] <= day] for m, rows in krw.items()}
                    opens = {(side, m): next(r[1] for r in rows if r[0] == day + 1) for m, rows in krw.items() for side in ("LONG", "SHORT") if any(r[0] == day + 1 for r in rows)}
                    ev = E.scan(st, day, k, k, order=order, opens=opens)
                    self.assertTrue(led.apply(st, ev))
                    events += ev
                rec = H.ledger_record(root)
                led.close()
            self.assertNotIn("load_diagnostic", rec)
            fl_ids = {e["id"] for e in events if e["type"] == "ENTRY" and e["side"] == "FLUSH"}
            self.assertGreaterEqual(len(fl_ids), 3)
            rows = [r for r in rec["executions"] if r.get("position_id") in fl_ids]
            self.assertTrue(rows and all(r["rule_title"] == "스와핑(롱)" and r["leg_side"] == "FLUSH" for r in rows))
            self.assertTrue(all(r["side_real"] == ("BUY" if r["side"] == "BUY" else "SELL") for r in rows))      # a long: the entry is a real BUY, the exit a real SELL
            time_rows = [r for r in rows if r["side"] == "SELL" and r["reason"].endswith("일째 종가")]
            self.assertTrue(all(r["reason"] == "3일째 종가" for r in time_rows))
        finally:
            E.ENABLE_FLUSH = E_flush


if __name__ == "__main__":
    unittest.main()
