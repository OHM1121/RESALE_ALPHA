"""GEM #001 five-axis price plan (news_five_axis_pricer): pure calculations on synthetic bars."""
import unittest

import news_five_axis_pricer as P


def bars(closes, volume=100_000, spread=0.01, heavy_below=0):
    return [(f"2026{1 + i // 28:02d}{1 + i % 28:02d}", c, c * (1 + spread), c * (1 - spread), c, volume * (4 if c <= heavy_below else 1)) for i, c in enumerate(closes)]


def range_bars():
    """A 10,000 - 12,000 won range with the heavy trading at its bottom, last close 11,000."""
    return bars(ranging() + [11_000], heavy_below=10_200)


def ranging(n=150, low=10_000, high=12_000, period=20):
    half = period // 2
    return [low + (high - low) * ((half - abs(i % period - half)) / half) for i in range(n)]


class Axes(unittest.TestCase):
    def test_atr_is_the_mean_true_range(self):
        self.assertAlmostEqual(P.atr(bars([10_000] * 30)), 200.0)
        self.assertIsNone(P.atr(bars([10_000] * 10)))

    def test_flow_average_uses_net_buy_days_only(self):
        b = bars([10_000, 11_000] * 15)
        flows = {r[0]: (100 if r[4] == 10_000 else -10) for r in b}
        self.assertEqual(P.flow_average(b, flows), (10_000.0, "OK"))

    def test_flow_average_is_none_when_net_selling_or_missing(self):
        b = bars([10_000] * 30)
        self.assertEqual(P.flow_average(b, {r[0]: -5 for r in b}), (None, "NET_SELLING"))
        self.assertEqual(P.flow_average(b, {}), (None, "NO_FLOW_DATA"))

    def test_anchor_is_the_big_up_candle(self):
        b = bars([10_000] * 40)
        b[30] = (b[30][0], 10_000, 11_200, 9_900, 11_000, 500_000)
        a = P.anchor_candle(b)
        self.assertEqual((a["date"], a["open"], a["mid"], a["close"]), (b[30][0], 10_000, 10_500.0, 11_000))

    def test_range_bottom_and_top_become_zones(self):
        b = range_bars()
        zones = P.core_zones(b, P.atr(b))
        self.assertTrue(zones)
        self.assertTrue(all(z["score"] >= 3 and z["zone_low"] < z["center"] < z["zone_high"] for z in zones))
        self.assertTrue(any(z["role"] == "support" for z in zones))


class Plan(unittest.TestCase):
    good = {"grade": "A", "score": 75, "anti_thesis_checked": True, "fair_upside_pct": 25}

    def test_gate_refuses_low_score_unchecked_and_priced_in(self):
        self.assertEqual(P.catalyst_gate(None, 10_000), ["CATALYST_SCORE_BELOW_60", "ANTI_THESIS_NOT_CHECKED"])
        self.assertEqual(P.catalyst_gate(dict(self.good, score=59), 10_000), ["CATALYST_SCORE_BELOW_60"])
        self.assertEqual(P.catalyst_gate(self.good, 10_000, current=11_400), ["ALREADY_PRICED_IN"])       # +14 % >= 25 % x 0.55
        self.assertEqual(P.catalyst_gate(self.good, 10_000, current=11_300), [])

    def test_plan_orders_the_prices_and_states_every_basis(self):
        b = range_bars()
        flows = {r[0]: (1000 if r[4] <= 10_000 else 1) for r in b}
        p = P.price_plan(b, flows, self.good)
        self.assertIn("limit_price", p, p["reasons"])
        self.assertTrue(p["stop_loss_price"] < p["limit_price"] <= p["prev_close"] < p["tp1_price"])
        self.assertGreaterEqual(p["limit_price"] - p["stop_loss_price"], p["atr_14"] - 50)
        self.assertTrue(p["stop_loss_basis"] and p["limit_price_basis"] and p["tp1_price_basis"])
        self.assertEqual(p["status"] == "OK", p["rr"] >= 1.5)

    def test_missing_catalyst_is_refused_in_live_use(self):
        p = P.price_plan(range_bars())
        self.assertEqual(p["status"], "REJECTED")
        self.assertIn("ANTI_THESIS_NOT_CHECKED", p["reasons"])

    def test_short_history(self):
        self.assertEqual(P.price_plan(bars([10_000] * 30))["reasons"], ["HISTORY_TOO_SHORT"])

    def test_warnings(self):
        self.assertEqual(P.mechanical_stop_warning(10_000, 9_500, ""), "MECHANICAL_STOP_SUSPECTED")
        self.assertIsNone(P.mechanical_stop_warning(10_000, 9_500, "지지대 하단"))
        self.assertIsNone(P.stop_gap_warning(10_000, 9_000, 9_900))
        self.assertIn("STOP_ROOM_SHRUNK", P.stop_gap_warning(10_000, 9_000, 9_500))
        self.assertIn("STOP_ROOM_SHRUNK", P.stop_gap_warning(10_000, 9_000, 9_900, atr_value=950))


if __name__ == "__main__":
    unittest.main()
