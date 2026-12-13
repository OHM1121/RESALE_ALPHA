"""1.5.8 coin MA bear gate (owner 2026-12-12): entry gate (BTC regime, BTC 24 h, coin hourly range, stop distance), 24 h time stop and +3 % protection line for gated positions only."""
import datetime as dt
import os
import sys
import unittest
from decimal import Decimal

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app", "src", "main", "python"))
import ma_bear_gate_v158 as g
import ma_v067_policy as policy

UTC = dt.timezone.utc
NOW = dt.datetime(2026, 12, 12, 5, 59, 55, tzinfo=dt.timezone(dt.timedelta(hours=9)))     # KST; UTC 2026-12-11 20:59:55


def feed(day_last_vs_mean=-0.12, b24=0.01, stale_day=False, stale_hour=False):
    n = NOW.astimezone(UTC)
    d0 = n.replace(hour=0, minute=0, second=0, microsecond=0) - dt.timedelta(days=(2 if stale_day else 1))
    closes = [100.0] * 49
    last = 4900.0 * (1 + day_last_vs_mean) / (49.0 - day_last_vs_mean)                    # so that last / mean50 - 1 == day_last_vs_mean
    g.set_feed("day", [(d0 - dt.timedelta(days=i), (last if i == 0 else 100.0)) for i in range(50)])
    h0 = n.replace(minute=0, second=0, microsecond=0) - dt.timedelta(hours=(2 if stale_hour else 1))
    g.set_feed("h60", [(h0 - dt.timedelta(hours=i), (100.0 * (1 + b24) if i == 0 else 100.0)) for i in range(26)])


def bars60(rng=0.012, n=30):
    t = NOW.astimezone(UTC).replace(minute=0, second=0, microsecond=0) - dt.timedelta(hours=n)
    return [{"start": t + dt.timedelta(hours=i), "open": 100, "high": 100 * (1 + rng / 2), "low": 100 * (1 - rng / 2), "close": 100} for i in range(n)]


def bars30(rng=0.012, n=60):
    t = NOW.astimezone(UTC).replace(minute=0, second=0, microsecond=0) - dt.timedelta(minutes=30 * n)
    out = []
    for i in range(n):
        up = i % 2 == 0                                              # first half hour reaches the high, second half the low: the hour spans `rng`
        out.append({"start": t + dt.timedelta(minutes=30 * i), "open": 100, "high": 100 * (1 + rng / 2) if up else 100, "low": 100 if up else 100 * (1 - rng / 2), "close": 100})
    return out


class GateTest(unittest.TestCase):
    def setUp(self):
        g.ENABLED = True

    def test_pass(self):
        feed()
        r = g.evaluate("KRW-X", "60m", 100.0, NOW, history=bars60(), lookback_low=95.0)
        self.assertTrue(r["ok"], r)
        self.assertEqual(r["reason"], "GATE_OK")
        self.assertLessEqual(r["breg"], g.BREG_MAX)

    def test_each_condition_blocks(self):
        feed(day_last_vs_mean=-0.05)
        self.assertEqual(g.evaluate("K", "60m", 100.0, NOW, history=bars60(), lookback_low=95.0)["reason"], "GATE_BTC_REGIME")
        feed(b24=-0.01)
        self.assertEqual(g.evaluate("K", "60m", 100.0, NOW, history=bars60(), lookback_low=95.0)["reason"], "GATE_BTC_24H")
        feed()
        self.assertEqual(g.evaluate("K", "60m", 100.0, NOW, history=bars60(rng=0.004), lookback_low=95.0)["reason"], "GATE_COIN_RANGE")
        self.assertEqual(g.evaluate("K", "60m", 100.0, NOW, history=bars60(), lookback_low=80.0)["reason"], "GATE_STOP_DISTANCE")
        self.assertEqual(g.evaluate("K", "60m", 100.0, NOW, history=bars60(n=10), lookback_low=95.0)["reason"], "GATE_DATA_COIN_RANGE_SHORT")

    def test_lookback_above_entry_counts_as_fifteen_percent(self):
        feed()
        r = g.evaluate("K", "60m", 100.0, NOW, history=bars60(), lookback_low=101.0)
        self.assertTrue(r["ok"])
        self.assertEqual(r["lbdist"], g.LB_MAX)

    def test_stale_or_missing_btc_data_blocks(self):
        feed(stale_day=True)
        self.assertEqual(g.evaluate("K", "60m", 100.0, NOW, history=bars60(), lookback_low=95.0)["reason"], "GATE_DATA_BTC_DAY_STALE")
        feed(stale_hour=True)
        self.assertEqual(g.evaluate("K", "60m", 100.0, NOW, history=bars60(), lookback_low=95.0)["reason"], "GATE_DATA_BTC_HOUR_STALE")
        g._FEED["day"] = None
        real_get = g._get
        g._get = lambda *a, **k: (_ for _ in ()).throw(OSError("down"))         # 1.8.2: the first evaluation refreshes once; with the network down it stays blocked
        try:
            self.assertEqual(g.evaluate("K", "60m", 100.0, NOW, history=bars60(), lookback_low=95.0)["reason"], "GATE_DATA_BTC_MISSING")
        finally:
            g._get = real_get

    def test_other_frames_and_switch_off_are_not_gated(self):
        g._FEED["day"] = None
        for fr in ("5m", "day"):
            r = g.evaluate("K", fr, 100.0, NOW)
            self.assertTrue(r["ok"]); self.assertEqual(r["reason"], "GATE_NOT_APPLIED")
        g.ENABLED = False
        self.assertTrue(g.evaluate("K", "30m", 100.0, NOW)["ok"])

    def test_thirty_minute_bars_are_paired_into_hours(self):
        self.assertAlmostEqual(g.hourly_range(bars30(rng=0.012, n=60), "30m"), 0.012, places=6)
        self.assertIsNone(g.hourly_range(bars30(n=20), "30m"))
        self.assertIsNone(g.hourly_range(bars60(), "day"))

    def test_btc_numbers(self):
        feed(day_last_vs_mean=-0.12, b24=0.02)
        breg, b24, why = g.btc_context(NOW)
        self.assertEqual(why, "")
        self.assertAlmostEqual(breg, -0.12, places=3)
        self.assertAlmostEqual(b24, 0.02, places=6)


def state(flag):
    s = policy.initial_up_exit_state("30m")
    s["entry_at"] = "2026-12-10T10:00:00+09:00"
    s["nl1120"] = True
    if flag:
        s["ma_v158"] = True
    return s


class ExitTest(unittest.TestCase):
    ENTRY = Decimal("100")

    def run_exit(self, st, bid, hours, avail="10"):
        now = dt.datetime.fromisoformat("2026-12-10T10:00:00+09:00") + dt.timedelta(hours=hours)
        return policy.up_exit(st, Decimal(str(bid)), self.ENTRY, Decimal(avail), Decimal("10"), now)

    def test_time_stop_only_for_gated_positions(self):
        _, qty, why = self.run_exit(state(True), 101, 25)
        self.assertEqual((qty, why), (Decimal("10"), "MA_V158_NO_FIRST_TARGET_24H"))
        _, qty, why = self.run_exit(state(True), 101, 23)
        self.assertEqual((qty, why), (Decimal(0), ""))
        _, qty, why = self.run_exit(state(False), 101, 25)
        self.assertEqual((qty, why), (Decimal(0), ""))

    def test_first_target_still_wins_over_the_time_stop(self):
        _, qty, why = self.run_exit(state(True), 103.5, 30)
        self.assertEqual(why, "MA_V1118_UP_FIRST_30PCT")

    def test_after_first_sale_protection_line(self):
        for flag, bid, why in ((True, 102.9, "MA_V158_UP_AFTER_FIRST_ENTRY_PLUS_3"), (True, 103.4, ""), (False, 102.9, ""), (False, 100.9, "MA_V065_UP_AFTER_FIRST_ENTRY_PLUS_1")):
            st = state(flag); st["first_sold"] = "3"
            _, qty, reason = self.run_exit(st, bid, 5, avail="7")
            self.assertEqual(reason, why, (flag, bid))

    def test_old_rules_unchanged_for_other_positions(self):
        st = state(False)
        _, qty, why = self.run_exit(st, 84, 2)
        self.assertEqual(why, "MA_V1118_STOP_MINUS_15")
        _, qty, why = self.run_exit(st, 101, 81)
        self.assertEqual(why, "MA_V1118_HOLD_EXPIRY")


class SourceTest(unittest.TestCase):
    def test_runtime_wiring(self):
        base = os.path.join(os.path.dirname(__file__), "..", "app", "src", "main", "python")
        src = open(os.path.join(base, "ma_v067_coin_runtime.py"), encoding="utf-8").read()
        for needle in ("ma_bear_gate_v158", "'ma_v158_gate'", "state['ma_v158']=True", "'MA_V158_NO_FIRST_TARGET_24H'", "'MA_V158_UP_AFTER_FIRST_ENTRY_PLUS_3'"):
            self.assertIn(needle, src)
        stock = open(os.path.join(base, "ma_v067_stock_runtime.py"), encoding="utf-8").read()
        self.assertNotIn("ma_v158", stock)                      # stock MA is untouched


if __name__ == "__main__":
    unittest.main()
