"""0.3.33: news trading Risk Guard - every hard limit proven. Run: python test_v0333_news_risk_guard.py"""
import datetime as dt
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "app" / "src" / "main" / "python"))
import news_risk_guard as G  # noqa: E402

KST = dt.timezone(dt.timedelta(hours=9))
D = dt.date(2026, 12, 18)


def at(h, m, s=0):
    return dt.datetime(D.year, D.month, D.day, h, m, s, tzinfo=KST)


CLEAN = {"halted": False, "administrative": False, "warning": "", "etf": False}


def ctx(now=None, ask1=70000, prev=69000, held=(), pending=(), status=CLEAN, ask_qty=None, price=None, stamp=None, loss_pct=2.0):
    now = now or at(10, 0)
    q = {"ask1": ask1, "bid1": ask1 - 100, "prev_close": prev, "ask1_qty": ask_qty, "stamp": stamp or now, "trading_value": 10**12}
    if price is not None:
        q["price"] = price
    return {"now": now, "held": list(held), "pending": list(pending), "status": {"005930": status}, "quote": q, "loss_pct": loss_pct}


def order(**kw):
    o = {"code": "005930", "tier": "DAILY", "side": "BUY", "limit_price": 70000, "qty": 10, "stop_loss_pct": 2.0}
    o.update(kw)
    return o


class Happy(unittest.TestCase):
    def test_allowed(self):
        r = G.evaluate(order(), ctx())
        self.assertTrue(r.allowed, r.reasons)
        self.assertEqual((r.price, r.qty, r.amount, r.stop_price), (70000, 10, 700000, 68600))
        self.assertGreater(r.est_max_loss, 0)

    def test_buy_price_is_first_ask_when_below_limit(self):
        r = G.evaluate(order(limit_price=70000), ctx(ask1=69900))
        self.assertTrue(r.allowed)
        self.assertEqual(r.price, 69900)

    def test_ask_above_limit_waits(self):
        r = G.evaluate(order(limit_price=70000), ctx(ask1=70100))
        self.assertIn(G.R_ASK_ABOVE, r.reasons)
        self.assertTrue(r.transient)


class Seed(unittest.TestCase):
    def test_exactly_2_000_000_is_allowed_one_won_more_is_not(self):
        # 20,000원 x 100주 = 2,000,000원 (stop 2 % keeps the loss in the cap: 100 x 400 = 40,000 + costs -> use a tight stop)
        o = order(limit_price=20000, qty=100, stop_loss_price=19800)
        r = G.evaluate(o, ctx(ask1=20000, prev=19900))
        self.assertEqual(r.amount, 2_000_000)
        self.assertNotIn(G.R_SEED, r.reasons)
        held = [{"code": "000660", "cost": 1}]
        r2 = G.evaluate(o, ctx(ask1=20000, prev=19900, held=held))
        self.assertIn(G.R_SEED, r2.reasons)

    def test_held_plus_waiting_count_against_the_seed(self):
        held = [{"code": "000660", "cost": 900_000}]
        pend = [{"code": "035420", "reserved": 600_000}]
        r = G.evaluate(order(limit_price=10000, qty=50, stop_loss_pct=2.0), ctx(ask1=10000, prev=9900, held=held, pending=pend))
        self.assertNotIn(G.R_SEED, r.reasons)             # 900k + 600k + 500k = 2.0M
        r = G.evaluate(order(limit_price=10000, qty=51, stop_loss_pct=2.0), ctx(ask1=10000, prev=9900, held=held, pending=pend))
        self.assertIn(G.R_SEED, r.reasons)

    def test_constants_cannot_be_raised_by_the_context(self):
        r = G.evaluate(order(limit_price=70000, qty=40, stop_loss_pct=0.5), {**ctx(), "seed": 99_999_999, "max_slots": 99})
        self.assertIn(G.R_SEED, r.reasons)                # 2,800,000원 > 2,000,000원


class Slots(unittest.TestCase):
    def codes(self, n):
        return [f"00000{i}" for i in range(n)]

    def test_five_slots_across_tiers_then_the_sixth_is_blocked(self):
        held = [{"code": c, "cost": 100_000} for c in self.codes(3)]
        pend = [{"code": c, "reserved": 100_000} for c in ["000100", "000101"]]
        r = G.evaluate(order(code="005930"), ctx(held=held, pending=pend))
        self.assertIn(G.R_SLOTS, r.reasons)
        self.assertTrue(r.transient)                      # a slot may free up

    def test_fourth_stock_with_four_used_is_allowed(self):
        held = [{"code": c, "cost": 100_000} for c in self.codes(4)]
        self.assertTrue(G.evaluate(order(), ctx(held=held)).allowed)

    def test_one_stock_never_takes_two_slots(self):
        held = [{"code": "005930", "cost": 100_000}]
        r = G.evaluate(order(code="005930", tier="WEEKLY"), ctx(held=held))
        self.assertIn(G.R_DUP, r.reasons)
        self.assertFalse(r.transient)

    def test_slot_count_is_distinct_codes(self):
        self.assertEqual(len(G.slots_used([{"code": "A"}, {"code": "A"}], [{"code": "B"}])), 2)


class CodeAndStatus(unittest.TestCase):
    def test_invalid_codes(self):
        for bad in ("", "12345", "1234567", "ABCDEF", "KRW-BTC", "00593"):
            r = G.evaluate(order(code=bad), ctx())
            self.assertIn(G.R_CODE, r.reasons, bad)

    def test_alphanumeric_code_ok(self):
        c = ctx()
        c["status"] = {"0001A0": CLEAN}
        self.assertTrue(G.evaluate(order(code="0001A0"), c).allowed)

    def test_halted(self):
        r = G.evaluate(order(), ctx(status={**CLEAN, "halted": True}))
        self.assertIn(G.R_HALT, r.reasons)
        self.assertFalse(r.transient)

    def test_administrative_issue(self):
        r = G.evaluate(order(), ctx(status={**CLEAN, "administrative": True}))
        self.assertIn(G.R_ADMIN, r.reasons)

    def test_warning_and_risk(self):
        for lv in ("WARNING", "RISK", "투자경고", "투자위험"):
            self.assertIn(G.R_WARN, G.evaluate(order(), ctx(status={**CLEAN, "warning": lv})).reasons)

    def test_unknown_status_fails_closed(self):
        c = ctx()
        c["status"] = {}
        r = G.evaluate(order(), c)
        self.assertFalse(r.allowed)
        self.assertIn(G.R_STATUS_UNKNOWN, r.reasons)

    def test_missing_flag_is_not_assumed_clean(self):
        r = G.evaluate(order(), ctx(status={"warning": ""}))
        self.assertFalse(r.allowed)


class Tick(unittest.TestCase):
    def test_krx_table(self):
        cases = [(1999, 1), (2000, 5), (4999, 5), (5000, 10), (19990, 10), (20000, 50), (49950, 50), (50000, 100), (199900, 100), (200000, 500), (499500, 500), (500000, 1000), (1_000_000, 1000)]
        for p, t in cases:
            self.assertEqual(G.tick_size(p), t, p)
        self.assertEqual(G.tick_size(100000, etf=True), 5)

    def test_round_down_never_pays_more(self):
        self.assertEqual(G.round_down_to_tick(70_050), 70_000)
        self.assertEqual(G.round_down_to_tick(70_099), 70_000)
        self.assertEqual(G.round_down_to_tick(19_995), 19_990)
        self.assertEqual(G.round_down_to_tick(5_003), 5_000)
        self.assertEqual(G.round_down_to_tick(1_999), 1_999)
        self.assertEqual(G.round_down_to_tick(500_999), 500_000)
        for p in range(1000, 600000, 137):
            r = G.round_down_to_tick(p)
            self.assertTrue(G.is_valid_tick(r), p)
            self.assertLessEqual(r, p)

    def test_round_up(self):
        self.assertEqual(G.round_up_to_tick(68_601), 68_700)
        self.assertEqual(G.round_up_to_tick(68_600), 68_600)

    def test_order_limit_is_corrected_to_a_valid_tick(self):
        r = G.evaluate(order(limit_price=70_050, stop_loss_pct=2.0), ctx(ask1=70_050))
        self.assertTrue(r.allowed, r.reasons)
        self.assertEqual(r.price, 70_000)
        self.assertTrue(G.is_valid_tick(r.price))

    def test_stop_from_pct_is_on_a_valid_tick(self):
        self.assertTrue(G.is_valid_tick(G.evaluate(order(limit_price=70_000, stop_loss_pct=1.7), ctx()).stop_price))

    def test_etf_tick(self):
        c = ctx(ask1=12_343, prev=12_000, status={**CLEAN, "etf": True})
        r = G.evaluate(order(limit_price=12_343, stop_loss_pct=2.0), c)
        self.assertEqual(r.price % 5, 0)


class Opening(unittest.TestCase):
    def test_before_0910_blocked(self):
        for t in (at(9, 0), at(9, 5), at(9, 9, 59)):
            r = G.evaluate(order(), ctx(now=t))
            self.assertIn(G.R_EARLY, r.reasons, t)
            self.assertTrue(r.transient)

    def test_0910_sharp_allowed(self):
        self.assertTrue(G.evaluate(order(), ctx(now=at(9, 10, 0))).allowed)

    def test_quote_stamped_before_0910_is_refused_even_after_0910(self):
        r = G.evaluate(order(), ctx(now=at(9, 11), stamp=at(9, 8, 30)))
        self.assertIn(G.R_QUOTE_EARLY, r.reasons)

    def test_yesterdays_quote_refused(self):
        r = G.evaluate(order(), ctx(now=at(10, 0), stamp=at(10, 0) - dt.timedelta(days=1)))
        self.assertIn(G.R_QUOTE_EARLY, r.reasons)

    def test_closing_auction_blocked(self):
        self.assertIn(G.R_LATE, G.evaluate(order(), ctx(now=at(15, 20))).reasons)
        self.assertTrue(G.evaluate(order(), ctx(now=at(15, 19, 59))).allowed)

    def test_naive_clock_is_not_trusted(self):
        c = ctx()
        c["now"] = dt.datetime(2026, 12, 18, 10, 0)
        self.assertFalse(G.evaluate(order(), c).allowed)

    def test_thin_ask_quantity_waits(self):
        r = G.evaluate(order(qty=10), ctx(ask_qty=9))
        self.assertIn(G.R_ASK_QTY, r.reasons)
        self.assertTrue(G.evaluate(order(qty=10), ctx(ask_qty=10)).allowed)


class Gap(unittest.TestCase):
    def _r(self, price, prev=10_000, tier="DAILY", **kw):
        return G.evaluate(order(limit_price=price, qty=10, tier=tier, **kw), ctx(ask1=price, prev=prev))

    def test_daily_default_12_percent(self):
        self.assertNotIn(G.R_GAP, self._r(11_200).reasons)
        r = self._r(11_210)
        self.assertIn(G.R_GAP, r.reasons)
        self.assertTrue(r.transient)                      # a pullback order waits until the price is under the line

    def test_weekly_default_15_and_monthly_12(self):
        self.assertNotIn(G.R_GAP, self._r(11_500, tier="WEEKLY").reasons)
        self.assertIn(G.R_GAP, self._r(11_510, tier="WEEKLY").reasons)
        self.assertIn(G.R_GAP, self._r(11_210, tier="MONTHLY").reasons)

    def test_order_value_first_but_never_above_20(self):
        self.assertNotIn(G.R_GAP, self._r(11_800, max_entry_gap_pct=18.0).reasons)
        self.assertIn(G.R_GAP, self._r(10_400, max_entry_gap_pct=3.0).reasons)
        self.assertNotIn(G.R_GAP, self._r(12_000, max_entry_gap_pct=30.0).reasons)
        self.assertIn(G.R_GAP, self._r(12_010, max_entry_gap_pct=30.0).reasons)

    def test_trading_value_default_and_order_line(self):
        for o, need in ((order(qty=10), 30_000_000_000), (order(qty=10, min_trading_value_krw=50_000_000_000), 50_000_000_000)):
            c = ctx()
            del c["quote"]["trading_value"]
            self.assertIn(G.R_VALUE_UNKNOWN, G.evaluate(o, c).reasons)          # unknown = wait
            c["quote"]["trading_value"] = need - 1
            r = G.evaluate(o, c)
            self.assertEqual(r.reasons, [G.R_VALUE_LOW])
            self.assertTrue(r.transient)
            c["quote"]["trading_value"] = need
            self.assertTrue(G.evaluate(o, c).allowed)

    def test_cheap_limit_does_not_hide_a_market_already_over_the_line(self):
        r = G.evaluate(order(limit_price=10_500, qty=10), ctx(ask1=10_500, prev=10_000, price=11_300))
        self.assertIn(G.R_GAP, r.reasons)

    def test_unknown_previous_close_waits(self):
        r = G.evaluate(order(), ctx(prev=0))
        self.assertIn(G.R_NO_PREV, r.reasons)

    def test_gap_down_is_fine(self):
        self.assertTrue(G.evaluate(order(limit_price=9_500, qty=10), ctx(ask1=9_500, prev=10_000)).allowed)


class Loss(unittest.TestCase):
    def test_cap_values(self):
        self.assertEqual(G.loss_cap_krw(2.0), 40_000)
        self.assertEqual(G.loss_cap_krw(1.5), 30_000)
        self.assertEqual(G.loss_cap_krw(5.0), 40_000)     # cannot be raised
        self.assertEqual(G.loss_cap_krw(0.1), 30_000)     # clamped into the band
        self.assertEqual(G.loss_cap_krw("x"), 40_000)

    def test_boundary_quantity(self):
        n = G.max_qty_for_loss(70_000, 68_600, 2.0)
        self.assertGreater(n, 0)
        ok = G.evaluate(order(qty=n, stop_loss_price=68_600, stop_loss_pct=0), ctx())
        self.assertNotIn(G.R_LOSS, ok.reasons)
        self.assertLessEqual(ok.est_max_loss, 40_000)
        over = G.evaluate(order(qty=n + 1, stop_loss_price=68_600, stop_loss_pct=0), ctx())
        self.assertIn(G.R_LOSS, over.reasons)
        self.assertGreater(over.est_max_loss, 40_000)
        self.assertFalse(over.allowed)

    def test_1_5_percent_band_is_tighter(self):
        n20 = G.max_qty_for_loss(70_000, 68_600, 2.0)
        n15 = G.max_qty_for_loss(70_000, 68_600, 1.5)
        self.assertLess(n15, n20)
        r = G.evaluate(order(qty=n20, stop_loss_price=68_600, stop_loss_pct=0), ctx(loss_pct=1.5))
        self.assertIn(G.R_LOSS, r.reasons)

    def test_a_huge_loss_percent_in_the_context_cannot_open_the_cap(self):
        n = G.max_qty_for_loss(70_000, 68_600, 2.0)
        r = G.evaluate(order(qty=n + 5, stop_loss_price=68_600, stop_loss_pct=0), ctx(loss_pct=50))
        self.assertIn(G.R_LOSS, r.reasons)

    def test_no_stop_is_blocked(self):
        r = G.evaluate(order(stop_loss_pct=0, stop_loss_price=0), ctx())
        self.assertIn(G.R_NO_STOP, r.reasons)

    def test_wide_stop_blocks_even_a_small_order(self):
        r = G.evaluate(order(qty=10, stop_loss_pct=10.0), ctx())          # 10 x 7,000 = 70,000원 > 40,000원
        self.assertIn(G.R_LOSS, r.reasons)

    def test_costs_are_part_of_the_loss(self):
        self.assertGreater(G.estimated_loss_krw(70_000, 68_600, 10), 14_000)


class Static(unittest.TestCase):
    def test_static_check_ignores_clock_and_book(self):
        r = G.static_check(order(), [], [])
        self.assertTrue(r.allowed, r.reasons)

    def test_static_check_blocks_the_sixth_stock(self):
        held = [{"code": f"00010{i}", "cost": 100_000} for i in range(5)]
        self.assertIn(G.R_SLOTS, G.static_check(order(), held, []).reasons)

    def test_static_check_blocks_a_loss_over_the_cap(self):
        self.assertIn(G.R_LOSS, G.static_check(order(qty=200), [], []).reasons)

    def test_every_reason_is_reported_not_only_the_first(self):
        r = G.evaluate(order(code="BAD", qty=0), ctx(now=at(9, 1), prev=0))
        for k in (G.R_CODE, G.R_EARLY, G.R_NO_PREV, G.R_QTY):
            self.assertIn(k, r.reasons)


if __name__ == "__main__":
    unittest.main(verbosity=1)
