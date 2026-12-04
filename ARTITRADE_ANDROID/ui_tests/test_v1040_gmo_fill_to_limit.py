"""1.0.4 (#228): supply-demand D+1 buy - at or below the condition price the WHOLE per-stock limit is filled (owner 12-04, PJ전자 12-03).

12-03: condition 4,930, ladder 4,930 / 4,880 / 4,780. The stock traded at 4,885 all day (ask 4,885 size 83): rung 1 (30 %) bought 24 shares at the current
price, rungs 2 / 3 (limits 4,880 / 4,780) were never touched - 117,257 won of the 400,000 won limit. Now all rungs sit at the condition price.
"""
import tempfile
import unittest

import gmo_d1_preplan_v097 as pre
from sim_gmo_d1_v0470 import Sim, at

CLOSE = 5000


class FillToLimit(unittest.TestCase):
    def sim(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        s = Sim(tmp.name, close=CLOSE, open_=CLOSE, ladder=True, legacy_geometry=False)
        self.addCleanup(s.close)
        return s

    def test_the_live_geometry_is_flat(self):
        self.assertEqual(pre.Preplanner.LADDER_DROPS_ACTIVE, (0.0, 0.0, 0.0))
        rungs = pre.compute_ladder(4930, 400000, 0.00015, pre.LADDER_DROPS_OWNER_V104)
        self.assertEqual([r["price"] for r in rungs], [4930, 4930, 4930])
        self.assertEqual([round(r["budget_fraction"], 2) for r in rungs], [0.30, 0.35, 0.35])
        # the 0.5.1 geometry is still what compute_ladder returns without an argument (the pinned tests)
        self.assertEqual([r["price"] for r in pre.compute_ladder(4930, 400000, 0.00015)], [4930, 4880, 4780])

    def test_pj_case_a_start_below_the_condition_buys_the_whole_limit_at_the_current_price(self):
        s = self.sim()
        s.book(at(9, 0, 18), 4990, 4900, 500)                    # condition 4,995 (5,000 close); ask 4,990 is below it
        got = {o.purpose.rsplit("_", 1)[-1]: o for o in s.orders}
        self.assertEqual(sorted(got), ["GAP"])                    # below the (flat) rung = the "everything at the current price" order of 0.5.1
        self.assertTrue(all(o.limit == 4990 for o in s.orders))   # at the current price, nothing resting below the market
        self.assertGreaterEqual(got["GAP"].requested * 4990, 0.97 * s.budget)
        s.print_(at(9, 0, 19), 4990, 400, ask=4990, bid=4900)
        self.assertGreaterEqual(s.spent, 0.97 * s.budget)         # the whole per-stock limit, not 30 %
        self.assertLessEqual(s.spent, s.budget)                   # never above it
        self.assertEqual({f["price"] for f in s.svc.engine.buy_fills}, {4990})

    def test_the_thin_book_fills_part_now_and_the_rest_on_the_next_prints_at_or_below_the_condition(self):
        s = self.sim()
        s.book(at(9, 0, 18), 4990, 4900, 40)                     # only 40 shares displayed
        s.print_(at(9, 0, 19), 4990, 40, ask=4990, bid=4900)
        first = s.filled
        self.assertGreater(first, 0)
        self.assertLess(s.spent, 0.5 * s.budget)
        s.book(at(9, 5, 0), 4985, 4900, 500)                     # more supply later, still at or below the condition
        s.print_(at(9, 5, 1), 4985, 500, ask=4985, bid=4900)
        self.assertGreater(s.filled, first)
        self.assertGreaterEqual(s.spent, 0.9 * s.budget)

    def test_above_the_condition_nothing_is_bought_and_it_waits(self):
        s = self.sim()
        s.book(at(9, 0, 18), 5200, 5150, 500)
        s.print_(at(9, 0, 19), 5200, 100, ask=5200, bid=5150)
        self.assertEqual(s.filled, 0)
        self.assertTrue(all(o.limit <= 4995 for o in s.orders))
        s.book(at(9, 10, 0), 4995, 4950, 500)                    # the price comes down to the condition: the whole limit
        s.print_(at(9, 10, 1), 4995, 500, ask=4995, bid=4950)
        self.assertGreaterEqual(s.spent, 0.9 * s.budget)

    def test_no_buy_after_d_plus_1_is_unchanged(self):
        s = self.sim()
        s.book(at(9, 0, 18), 5200, 5150, 500)
        # the next day: the entry window is over
        from sim_gmo_d1_v0470 import dt, KST
        later = dt.datetime(2026, 11, 27, 9, 30, tzinfo=KST)
        s.book(later, 4900, 4850, 500)
        s.print_(later.replace(second=1), 4900, 500, ask=4900, bid=4850)
        self.assertEqual(s.filled, 0)


if __name__ == "__main__":
    unittest.main()
