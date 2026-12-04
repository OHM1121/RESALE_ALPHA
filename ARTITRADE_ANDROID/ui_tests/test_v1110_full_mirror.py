#!/usr/bin/env python3
"""1.1.1 (#235): the full mirror - the REAL long exit function on a reflected price path - is an exact pair of the long leg."""
import random
import unittest

import short_full_mirror_v111 as M

FAR = 10 ** 13


def leg(short, kind="reference", frame="5m", entry=100.0, lookback=None):
    return M.init_leg(kind, frame, entry, short, 100.0, 103.3, lookback, FAR)


def run(L, path, half=0.0, fs=300):
    sales = []
    for i, (o, h, l, c) in enumerate(path):
        sales += M.step(L, (i * 60000, o, h, l, c, 1.0), half, fs)
        if not L["open"]:
            break
    return sales


def reflect_path(path, e=100.0):
    return [(2 * e - o, 2 * e - l, 2 * e - h, 2 * e - c) for (o, h, l, c) in path]


class Pair(unittest.TestCase):
    def test_a_short_on_the_reflected_path_equals_the_long_on_the_real_path(self):
        rnd = random.Random(5)
        for kind in ("reference", "ma"):
            for frame, fs in (("5m", 300), ("30m", 1800), ("60m", 3600)):
                for _ in range(120):
                    price, path = 100.0, []
                    for _ in range(rnd.randint(5, 160)):
                        o = price
                        c = o * (1 + rnd.gauss(0, 0.004))
                        h = max(o, c) * (1 + abs(rnd.gauss(0, 0.002)))
                        l = min(o, c) * (1 - abs(rnd.gauss(0, 0.002)))
                        path.append((o, h, l, c))
                        price = c
                    a = leg(False, kind, frame, lookback=4.0)
                    b = leg(True, kind, frame, lookback=4.0)
                    sa = run(a, path, fs=fs)
                    sb = run(b, reflect_path(path), fs=fs)
                    self.assertEqual([x["reason"] for x in sa], [x["reason"] for x in sb])
                    self.assertAlmostEqual(M.net_pct(a), M.net_pct(b), places=7)
                    self.assertEqual(a["open"], b["open"])

    def test_the_staged_process_is_the_long_process_partial_sales_protection_second_target_trailing(self):
        L = leg(False)
        up = [(100, 100.5, 99.9, 100.2), (100.2, 102.2, 100.1, 102.0)]
        sales = run(L, up)
        self.assertEqual([(x["reason"], round(x["frac"], 3)) for x in sales], [("NL1118_TP1", 0.3)])
        self.assertTrue(sales[0]["maker"])
        self.assertAlmostEqual(sales[0]["price"], 102.0)                          # the limit level: first target of the 5m frame = +2 %
        sales2 = run(L, [(102.0, 104.2, 102.0, 104.1), (104.1, 107.0, 104.0, 106.0), (106.0, 106.1, 102.0, 103.0)])
        reasons = [x["reason"] for x in sales2]
        self.assertEqual(reasons[0], "NL1118_TP2")                                # +2 % x 1.02 = 104.04
        self.assertIn(reasons[-1], ("NL1118_AFTER_SECOND_TRAIL", "NL1118_AFTER_SECOND_FIRST_FLOOR"))
        self.assertFalse(L["open"])

    def test_the_short_does_the_same_turned_round(self):
        L = leg(True)
        down = reflect_path([(100, 100.5, 99.9, 100.2), (100.2, 102.2, 100.1, 102.0)])
        sales = run(L, down)
        self.assertEqual([x["reason"] for x in sales], ["NL1118_TP1"])
        self.assertLess(down[-1][3], 100)                                         # the price really went DOWN
        # protection after the first sale: back to entry -1 % (the mirror of entry +1 %) sells the rest
        rest = run(L, reflect_path([(102.0, 102.1, 100.8, 100.9)]))
        self.assertEqual([x["reason"] for x in rest], ["NL1118_AFTER_FIRST_PLUS_1_STOP"])
        self.assertFalse(L["open"])
        self.assertGreater(M.net_pct(L), 0.9)

    def test_loss_side_hard_stop_of_the_reference_bar_range_long_below_short_above(self):
        a, b = leg(False), leg(True)
        sa = run(a, [(100, 100.1, 96.0, 96.2)])
        sb = run(b, [(100, 104.0, 99.9, 103.8)])                                   # 4 % UP hurts the short exactly like 4 % down hurts the long
        self.assertEqual(sa[0]["reason"], "NL1118_REFERENCE_HARD_STOP")
        self.assertEqual(sb[0]["reason"], "NL1118_REFERENCE_HARD_STOP")
        self.assertLess(M.net_pct(a), -3.0)
        self.assertLess(M.net_pct(b), -3.0)

    def test_ma_hard_stop_15_percent_and_the_lookback_low_close_stop(self):
        a = leg(False, "ma", lookback=2.0)                                         # lookback low = entry - 2 = 98
        run(a, [(100, 100.2, 97.5, 98.2)], fs=300)                                 # touches below 98 but the bar has not closed yet: no exit
        self.assertTrue(a["open"])
        sales = run(a, [(98.2, 98.3, 97.0, 97.4), (97.4, 97.5, 97.1, 97.3)], fs=300)  # the next bucket opens: the previous bar's CLOSE (98.2) is not below 98 ... the second completed one is
        b = leg(True, "ma", lookback=2.0)
        mirror = reflect_path([(100, 100.2, 97.5, 98.2), (98.2, 98.3, 97.0, 97.4), (97.4, 97.5, 97.1, 97.3)])
        sb = run(b, mirror, fs=300)
        self.assertEqual([x["reason"] for x in sales], [x["reason"] for x in sb])

    def test_holding_expiry_closes_what_is_left_for_both_directions(self):
        for short in (False, True):
            L = M.init_leg("reference", "5m", 100.0, short, 100.0, 103.3, None, 5 * 60000)   # expires after 5 minutes
            path = [(100, 100.2, 99.9, 100.1)] * 8
            if short:
                path = reflect_path(path)
            sales = run(L, path)
            self.assertEqual(sales[-1]["reason"], "NL1118_REFERENCE_HOLD_EXPIRY")
            self.assertFalse(L["open"])

    def test_half_the_spread_works_against_both_directions_on_taker_exits(self):
        half = 0.001
        a, b = leg(False), leg(True)
        run(a, [(100, 100.1, 96.0, 96.2)], half)
        run(b, reflect_path([(100, 100.1, 96.0, 96.2)]), half)
        c, d = leg(False), leg(True)
        run(c, [(100, 100.1, 96.0, 96.2)], 0.0)
        run(d, reflect_path([(100, 100.1, 96.0, 96.2)]), 0.0)
        self.assertLess(M.net_pct(a), M.net_pct(c))
        self.assertLess(M.net_pct(b), M.net_pct(d))

    def test_a_reflected_price_never_reaches_zero_and_force_close_is_taker(self):
        self.assertGreater(M.reflect(250.0, 100.0), 0)
        L = leg(True)
        sale = M.force_close(L, 100.0, 0.0, "DATA_GAP")
        self.assertEqual(sale["reason"], "DATA_GAP")
        self.assertFalse(L["open"])
        self.assertAlmostEqual(M.net_pct(L), -2 * M.TAKER, places=6)


if __name__ == "__main__":
    unittest.main()
