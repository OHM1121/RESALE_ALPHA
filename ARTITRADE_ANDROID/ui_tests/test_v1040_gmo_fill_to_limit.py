"""1.0.4 / 1.0.5 (#228 / #229): supply-demand D+1 buy geometry set by the owner (12-04, PJ전자 12-03).

12-03: condition 4,930, ladder 4,930 / 4,880 / 4,780 (each drop from the PREVIOUS rung). The stock traded at 4,885 (ask 4,885, size 83) all day: rung 1 (30 %) bought 24 shares
at the current price, rungs 2 / 3 (limits 4,880 / 4,780) were never touched - 117,257 won of the 400,000 won limit.
1.0.4 put every rung on the condition price; the owner then set: rung 2 = 0.5 %, rung 3 = 2 % BELOW THE CONDITION PRICE. With those prices 4,905 >= 4,885: rungs 1 and 2 are
bought at once at the current price (65 % of the limit); rung 3 (4,831) rests and fills when a trade comes down to it.
"""
import tempfile
import unittest

import gmo_d1_preplan_v097 as pre
from sim_gmo_d1_v0470 import Sim, at

CLOSE = 5000                                  # condition 4,995 in the harness


class Geometry(unittest.TestCase):
    def test_the_live_geometry_is_half_a_percent_and_two_percent_below_the_condition(self):
        self.assertEqual(pre.Preplanner.LADDER_DROPS_ACTIVE, (0.0, 0.005, 0.02))
        self.assertTrue(pre.Preplanner.LADDER_FROM_CONDITION)
        rungs = pre.compute_ladder(4930, 400000, 0.00015, pre.LADDER_DROPS_OWNER_V105, True)
        self.assertEqual([r["price"] for r in rungs], [4930, 4905, 4830])       # 4930 x 0.995 = 4905.35 -> 4,905 ; 4930 x 0.98 = 4831.4 -> 4,830 (tick 5, floored)
        self.assertEqual([round(r["budget_fraction"], 2) for r in rungs], [0.60, 0.25, 0.15])   # 1.4.7 (owner 12-08): 60 / 25 / 15 %
        # the 0.5.1 geometry is still what compute_ladder returns without arguments (the pinned tests)
        self.assertEqual([r["price"] for r in pre.compute_ladder(4930, 400000, 0.00015)], [4930, 4880, 4780])
        # chained and from-the-condition differ only below rung 2
        self.assertNotEqual(pre.compute_ladder(4930, 400000, 0.00015, (0, .01, .02), True)[2]["price"], pre.compute_ladder(4930, 400000, 0.00015, (0, .01, .02), False)[2]["price"])


class Live(unittest.TestCase):
    def sim(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        s = Sim(tmp.name, close=CLOSE, open_=CLOSE, ladder=True, legacy_geometry=False)
        self.addCleanup(s.close)
        return s

    def rungs(self, s):
        return {o.purpose.rsplit("_", 1)[-1]: o for o in s.orders}

    def test_the_plan_records_the_rungs_from_the_condition_price(self):
        s = self.sim()
        s.book(at(9, 0, 18), 5200, 5150, 50)
        ladder = s.plan["ladder"]
        self.assertTrue(ladder["drops_from_condition"])
        prices = [r["price"] for r in ladder["rungs"]]
        self.assertEqual(prices[0], 4995)
        self.assertLess(abs(prices[1] - 4995 * 0.995), 5)
        self.assertLess(abs(prices[2] - 4995 * 0.98), 6)

    def test_pj_case_start_below_rung_two_buys_rungs_one_and_two_now_and_rung_three_rests(self):
        s = self.sim()
        s.book(at(9, 0, 18), 4950, 4900, 500)                    # ask 4,950: below 4,995 and at/below rung 2 (~4,970); rung 3 (~4,895) rests
        got = self.rungs(s)
        self.assertEqual(sorted(got), ["L1", "L2", "L3"])
        self.assertEqual((got["L1"].limit, got["L2"].limit), (4950, 4950))     # bought at the current price
        self.assertLess(got["L3"].limit, 4950)                                  # resting below the market
        s.print_(at(9, 0, 19), 4950, 400, ask=4950, bid=4900)
        self.assertEqual((got["L1"].state, got["L2"].state), ("FILLED", "FILLED"))
        self.assertEqual(got["L3"].filled, 0)
        self.assertGreaterEqual(s.spent, 0.82 * s.budget)       # 1.4.7: rungs 1 + 2 = 60 + 25 % of the limit
        self.assertLessEqual(s.spent, 0.88 * s.budget)

    def test_the_cheaper_rung_fills_when_a_trade_comes_down_to_it(self):
        s = self.sim()
        s.book(at(9, 0, 18), 4950, 4900, 500)
        got = self.rungs(s)
        s.print_(at(9, 0, 19), 4950, 400, ask=4950, bid=4900)
        low = got["L3"].limit
        s.print_(at(9, 30, 0), low, 400, ask=low + 5, bid=low)
        self.assertEqual(got["L3"].state, "FILLED")
        self.assertGreaterEqual(s.spent, 0.95 * s.budget)
        self.assertLessEqual(s.spent, s.budget)

    def test_above_the_condition_every_rung_rests_at_its_own_price(self):
        s = self.sim()
        s.book(at(9, 0, 18), 5200, 5150, 500)
        s.print_(at(9, 0, 19), 5200, 100, ask=5200, bid=5150)
        self.assertEqual(s.filled, 0)
        limits = sorted(o.limit for o in s.orders)
        self.assertEqual(len(limits), 3)
        self.assertEqual(limits[-1], 4995)

    def test_a_gap_below_every_rung_still_buys_everything_at_the_current_price(self):
        s = self.sim()
        s.book(at(9, 0, 18), 4700, 4650, 500)
        self.assertEqual(sorted(self.rungs(s)), ["GAP"])
        s.print_(at(9, 0, 19), 4700, 400, ask=4700, bid=4650)
        self.assertGreaterEqual(s.spent, 0.97 * s.budget)

    def test_no_buy_after_d_plus_1_is_unchanged(self):
        s = self.sim()
        s.book(at(9, 0, 18), 5200, 5150, 500)
        from sim_gmo_d1_v0470 import dt, KST
        later = dt.datetime(2026, 11, 27, 9, 30, tzinfo=KST)
        s.book(later, 4900, 4850, 500)
        s.print_(later.replace(second=1), 4900, 500, ask=4900, bid=4850)
        self.assertEqual(s.filled, 0)


if __name__ == "__main__":
    unittest.main()
