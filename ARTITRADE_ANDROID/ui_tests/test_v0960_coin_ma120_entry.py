"""0.9.6 (owner 2026-11-30): the coin MA entry no longer requires the MA120 slope to be down.

KRW-EUL 30m, 2026-11-30 09:29:54: `UP_RULE_NO_SIMULTANEOUS_SHORT4_UP_120_DOWN`, ma_120_delta +0.725: the four short lines (5/10/20/60) were all rising and all below MA120, only the MA120 slope
was up because the spike candle itself lifted it. Closes below are the public Upbit candles of KRW-EUL (130 closes, then the 09:00 bar and the 09:30 bar)."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

PY = Path(__file__).resolve().parents[1] / "app/src/main/python"
sys.path.insert(0, str(PY))
import ma_v067_policy as policy
import ma_wait_v0770 as wait

# 30m closes of KRW-EUL: indexes 0..129 prior bars up to 08:30, 130 = the 09:00 bar (close 1,082), 131 = the 09:30 bar (close 1,210)
C30 = [
    1021, 1017, 1006, 1009, 1020, 1019, 1013, 1009, 1005, 997, 998, 1007, 1010, 1010, 1023, 1025, 1024, 1024, 1021, 1019, 1024, 1027, 1027, 1020,
    1022, 1022, 1023, 1018, 1018, 1020, 1019, 1020, 1019, 1014, 1017, 1019, 1008, 976, 968, 980, 982, 989, 990, 992, 997, 997, 998, 996, 1001, 998,
    1005, 1005, 999, 997, 1010, 1014, 1004, 989, 971, 969, 978, 984, 976, 975, 971, 968, 969, 965, 966, 964, 964, 956, 958, 956, 960, 952, 947, 948,
    945, 929, 936, 920, 923, 926, 923, 917, 925, 923, 916, 911, 915, 911, 911, 919, 920, 920, 913, 912, 908, 905, 903, 904, 902, 894, 899, 895, 891,
    888, 887, 886, 897, 891, 885, 918, 912, 907, 906, 918, 918, 916, 929, 924, 939, 941, 930, 925, 918, 915, 913, 929, 1082, 1210
]

# 5m closes of KRW-EUL: 130 = the 22:20 bar of 11-29 (close 912), 131 = 22:25 (918), 132 = 22:30 (917), 133 = 22:35 (912)
C5 = [
    956, 956, 960, 954, 952, 950, 948, 946, 947, 946, 948, 947, 945, 938, 929, 929, 936, 923, 922, 920, 917, 922, 925, 923, 923, 919, 926, 923, 920,
    919, 922, 922, 917, 922, 923, 921, 920, 925, 925, 922, 921, 922, 923, 921, 921, 921, 918, 916, 915, 912, 911, 911, 913, 915, 915, 912, 911, 911,
    910, 913, 911, 917, 925, 922, 919, 920, 920, 920, 920, 917, 914, 913, 915, 916, 912, 908, 908, 906, 905, 905, 908, 903, 906, 904, 909, 906, 905,
    902, 901, 900, 903, 893, 894, 900, 900, 899, 903, 897, 895, 895, 890, 890, 889, 891, 891, 887, 888, 888, 885, 887, 887, 884, 886, 886, 886, 888,
    889, 897, 899, 899, 890, 891, 886, 887, 888, 885, 892, 892, 894, 894, 912, 918, 917, 912
]


class EulSpikeBar(unittest.TestCase):
    def test_the_09_00_bar_was_refused_only_because_of_the_ma120_slope(self):
        old = policy.prewatch_upward_alignment(C30[:130], C30[130])
        self.assertEqual(old["reason"], "NO_SIMULTANEOUS_SHORT4_UP_120_DOWN")
        self.assertTrue(old["short4_below120"])
        self.assertGreater(float(old["ma_120_delta"]), 0)

    def test_without_the_ma120_slope_condition_the_same_bar_is_a_reversal_up(self):
        new = policy.prewatch_upward_alignment(C30[:130], C30[130], ma120_down=False)
        self.assertEqual((new["kind"], new["ma120_down_required"]), ("REVERSAL_UP", False))
        again = policy.upward_transition_on_forming(C30[:130], C30[130], 5, ma120_down=policy.ma120_down_required("coin"))
        self.assertEqual(again["kind"], "REVERSAL_UP")

    def test_the_other_conditions_are_kept(self):
        # the next bar: the short lines jumped above MA120 -> still refused, with or without the slope condition
        for flag in (True, False):
            self.assertEqual(policy.prewatch_upward_alignment(C30[:131], C30[131], ma120_down=flag)["reason"], "SHORT4_NOT_BELOW_120")
        # 5m 22:20: MA60 still falling -> not all four lines rise -> refused although MA120 is down
        out = policy.prewatch_upward_alignment(C5[:130], C5[130], ma120_down=False)
        self.assertEqual(out["reason"], "NO_SIMULTANEOUS_SHORT4_UP")
        self.assertLess(float(out["ma_60_delta"]), 0)
        # the next 5m bar qualifies (first forming), the one after is "already existed"
        self.assertEqual(policy.prewatch_upward_alignment(C5[:131], C5[131], ma120_down=False)["kind"], "REVERSAL_UP")
        self.assertEqual(policy.prewatch_upward_alignment(C5[:132], C5[132], ma120_down=False)["reason"], "UPWARD_ALIGNMENT_ALREADY_EXISTED")

    def test_the_entry_window_is_still_required(self):
        out = policy.upward_transition_on_forming(C30[:130], C30[130], 30, ma120_down=False)
        self.assertEqual(out["reason"], "NOT_CLOSE_MINUS_TEN_TO_TWO_SECONDS")


class OnlyCoinChanged(unittest.TestCase):
    def test_the_switch(self):
        self.assertFalse(policy.ma120_down_required("coin"))
        self.assertTrue(policy.ma120_down_required("stock"))
        self.assertTrue(policy.ma120_down_required("unknown"))

    def test_defaults_keep_the_old_rule_for_every_caller_that_does_not_pass_the_flag(self):
        self.assertEqual(policy.prewatch_upward_alignment(C30[:130], C30[130])["reason"], "NO_SIMULTANEOUS_SHORT4_UP_120_DOWN")
        self.assertEqual(policy.upward_transition_on_forming(C30[:130], C30[130], 5)["reason"], "NO_SIMULTANEOUS_SHORT4_UP_120_DOWN")

    def test_every_coin_entry_call_passes_the_coin_setting_and_the_stock_calls_do_not(self):
        for name, count in (("ma_v067_coin_runtime.py", 3), ("ma_clock_entry_v0790.py", 1)):
            text = (PY / name).read_text(encoding="utf-8")
            self.assertEqual(text.count("ma120_down=policy.ma120_down_required('coin')"), count, name)
        stock = (PY / "ma_v067_stock_runtime.py").read_text(encoding="utf-8")
        self.assertNotIn("ma120_down=", stock)

    def test_the_forced_sell_rule_is_untouched(self):
        text = (PY / "ma_v067_policy.py").read_text(encoding="utf-8")
        self.assertIn("def bear_setup", text)
        self.assertIn("return (ma120_down_for_entry(m) and all(", text)


class WaitingList(unittest.TestCase):
    def test_a_coin_with_a_rising_ma120_is_listed_a_stock_is_not(self):
        prior, price = C30[:130], C30[130]
        self.assertIsNone(wait.evaluate(prior, price))
        self.assertIsNotNone(wait.evaluate(prior, price, ma120_down=False))
        rows_coin = wait.collect("coin", ["KRW-EUL"], {}, lambda c, f: prior if f == "30m" else [], lambda c: price, lambda m, s, f: False, 10)
        rows_stock = wait.collect("stock", ["000000"], {}, lambda c, f: prior if f == "30m" else [], lambda c: price, lambda m, s, f: False, 10)
        self.assertEqual([r["tf"] for r in rows_coin], ["30m"])
        self.assertEqual(rows_stock, [])


if __name__ == "__main__":
    unittest.main()
