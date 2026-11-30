"""0.9.3 (owner 2026-11-30): the buy-limit reduction by reward/risk and by market score / regime is removed from the policy.

Study 2026-11-30 (coin, 11-10..11-30): the rule saved money only by investing less (return on invested -0.40 % vs -0.42 %); the owner removed it.
The ratio and the would-be factor are still measured and stored; the NEW-entry blocks (high score, AT score gate) are different rules and stay."""
import sys
import unittest
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch

PY = Path(__file__).resolve().parents[1] / "app/src/main/python"
sys.path.insert(0, str(PY))
import market_regime_v0290 as regime
import market_score_size_v0200 as size
import rr_size_v0340 as rr


class RewardRiskNoLongerSizes(unittest.TestCase):
    def test_default_is_off(self):
        self.assertFalse(rr.SIZING_ENABLED)
        self.assertFalse(regime.SIZING_ENABLED)

    def test_wide_stop_keeps_the_fixed_amount_but_the_ratio_is_recorded(self):
        out = rr.evaluate(100.0, 101.0, 90.0)          # gain 1 %, loss 10 % -> ratio 0.1
        self.assertEqual(out["factor"], 1.0)
        self.assertFalse(out["applied"])
        self.assertAlmostEqual(out["ratio"], 0.1)
        self.assertAlmostEqual(out["would_be_factor"], 0.2)
        self.assertEqual(out["reason"], "RR_SIZING_REMOVED_OWNER_20261130")
        self.assertEqual(rr.capped(1_000_000, out["factor"]), 1_000_000)

    def test_ratio_above_the_limit_and_unverified_are_unchanged(self):
        self.assertEqual(rr.evaluate(100.0, 105.0, 95.0)["reason"], "RR_ABOVE_1_TO_0_5_FIXED_AMOUNT")
        self.assertEqual(rr.evaluate(None, None, None)["factor"], 1.0)

    def test_the_old_rule_is_still_there_when_switched_on(self):
        with patch.object(rr, "SIZING_ENABLED", True):
            out = rr.evaluate(100.0, 101.0, 90.0)
        self.assertEqual((out["factor"], out["applied"]), (0.2, True))


class MarketScoreNoLongerSizes(unittest.TestCase):
    def decision(self, regime_name, score):
        with patch.object(regime, "symbol_regime", return_value=(regime_name, {"bars": 200})):
            return regime.ma_trend_decision("/x", "coin", score=score, score_known=True, symbol="KRW-X", frame="30m")

    def test_every_table_row_gives_the_full_limit(self):
        for name, score in (("DOWN", -15.0), ("DOWN", 0.0), ("DOWN", -35.0), ("SIDEWAYS", -5.0), ("SIDEWAYS", -25.0), ("UP", -30.0)):
            d = self.decision(name, score)
            self.assertEqual(d["factor"], Decimal(1), (name, score))
            self.assertEqual(size.limit_krw(1_000_000, d["factor"]), 1_000_000)

    def test_the_factor_the_table_would_have_given_is_kept_for_the_record(self):
        self.assertEqual(self.decision("DOWN", -5.0)["factor_would_be"], Decimal("0.5"))

    def test_new_entry_blocks_are_not_part_of_this_removal(self):
        d = self.decision("DOWN", 6.0)                   # DOWN market, score >= +5: no NEW buy (0.2.9 table)
        self.assertTrue(d["block"])
        self.assertEqual(d["factor"], Decimal(1))

    def test_the_old_table_is_still_there_when_switched_on(self):
        with patch.object(regime, "SIZING_ENABLED", True):
            self.assertEqual(self.decision("DOWN", -5.0)["factor"], Decimal("0.5"))



class OlderPositionsAreNotStayCapped(unittest.TestCase):
    def test_a_factor_stored_before_0_9_3_no_longer_caps_a_top_up(self):
        self.assertEqual(rr.topup_factor("0.2"), 1.0)
        with patch.object(rr, "SIZING_ENABLED", True):
            self.assertEqual(rr.topup_factor("0.2"), 0.2)
            self.assertEqual(rr.topup_factor(None), 1.0)

    def test_stored_coin_factor_is_one_while_removed(self):
        import sqlite3
        c = sqlite3.connect(":memory:")
        c.execute("CREATE TABLE ma_v067_positions(position_id INTEGER, state_json TEXT)")
        c.execute("INSERT INTO ma_v067_positions VALUES(1,'{\"rr_size_factor\":\"0.3\"}')")
        self.assertEqual(rr.stored_coin_factor(c, 1, "ma"), 1.0)
        with patch.object(rr, "SIZING_ENABLED", True):
            self.assertEqual(rr.stored_coin_factor(c, 1, "ma"), 0.3)


if __name__ == "__main__":
    unittest.main()
