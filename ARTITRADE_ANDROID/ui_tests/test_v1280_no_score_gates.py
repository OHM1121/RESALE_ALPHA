#!/usr/bin/env python3
"""1.2.8 (#254, owner 2026-12-05 "시장점수 조건 없애 모든 전략에 대해서"): the market score no longer blocks a NEW buy in any strategy.
Reference bar (stock legacy AT, stock D19 AT, coin): no positive-score rule, no coin +40 / negative block, a stale or missing score does not block.
MA / MarketTrend (stock + coin): no regime no-buy table (DOWN >= +5, SIDEWAYS >= +10), no coin +40 block.
Kept: the 1.2.7 coin listing rule (not a score rule), the score RECORD at the buy, the reference-bar -10 EXIT, and the old gates behind one switch."""
import unittest
from pathlib import Path
from unittest import mock

import at_market_score_gate_v107 as gate
import buy_record_v0430 as record
import market_regime_v0290 as regime

DOWN_CLOSES = [200.0 - i for i in range(90)]


class Base(unittest.TestCase):
    def setUp(self):
        record._LISTING.clear()
        self.addCleanup(record._LISTING.clear)
        record._LISTING["KRW-OLD"] = ("19700101", 3650)

    def evidence(self, score, stale=False):
        if score is None or stale:
            return {"negative": False, "positive": False, "score": None, "basis": "STALE_SCORE_NO_DECISION"}
        return {"negative": score < 0, "positive": score > 0, "score": score, "basis": "SIGNED_MARKET_SCORE_V033"}


class Default(Base):
    def test_switch_is_off(self):
        self.assertFalse(gate.ENTRY_SCORE_GATES)

    def test_reference_bar_buys_whatever_the_score(self):
        for market, symbol in (("coin", "KRW-OLD"), ("stock", "005930")):
            for score in (-30.0, -0.1, 0.0, 12.0, 40.0, 85.0, None):
                with mock.patch.object(gate, "score_evidence", return_value=self.evidence(score)), \
                     mock.patch.object(regime, "closes_for", return_value=DOWN_CLOSES):
                    self.assertTrue(gate.buy_allowed("/x", market, symbol, "5m"), (market, score))

    def test_stale_score_does_not_block(self):
        with mock.patch.object(gate, "score_evidence", return_value=self.evidence(5.0, stale=True)):
            self.assertTrue(gate.buy_allowed("/x", "stock", "005930", "30m"))

    def test_listing_rule_stays_for_coin(self):
        record._LISTING["KRW-NEW"] = ("20991231", 3)
        with mock.patch.object(gate, "score_evidence", return_value=self.evidence(12.0)):
            self.assertFalse(gate.buy_allowed("/x", "coin", "KRW-NEW", "5m"))

    def test_ma_and_trend_no_score_block(self):
        for market, symbol in (("coin", "KRW-OLD"), ("stock", "005930")):
            for score in (5.0, 10.0, 41.0, 90.0, -25.0):
                d = regime.ma_trend_decision("/x", market, score=score, score_known=True, symbol=symbol, frame="30m", closes=DOWN_CLOSES)
                self.assertIsNone(d["block"], (market, score, d))
                self.assertEqual(d["score"], score)                     # the score is still reported (recorded at the buy)

    def test_listing_block_still_reaches_ma_and_trend(self):
        record._LISTING["KRW-NEW"] = ("20991231", 3)
        d = regime.ma_trend_decision("/x", "coin", score=1.0, score_known=True, symbol="KRW-NEW", frame="30m", closes=DOWN_CLOSES)
        self.assertTrue(d["block"].startswith("COIN_LIST"), d["block"])          # listed < 3 months (or age unknown): blocked

    def test_reference_exit_at_minus_10_is_kept(self):
        src = (Path(gate.__file__).with_name("new_legacy_1118_policy.py")).read_text(encoding="utf-8")
        self.assertIn('return "NL1118_MARKET_SCORE_MINUS_10",1.0', src)

    def test_stock_d19_path_uses_the_switch(self):
        src = (Path(gate.__file__).with_name("reference_1118_runtime.py")).read_text(encoding="utf-8")
        self.assertIn("if _gate.ENTRY_SCORE_GATES and not positive and not _up_market(", src)


class SwitchBackOn(Base):
    def test_old_gates_return_unchanged(self):
        with mock.patch.object(gate, "ENTRY_SCORE_GATES", True):
            with mock.patch.object(gate, "score_evidence", return_value=self.evidence(-5.0)), \
                 mock.patch.object(regime, "closes_for", return_value=DOWN_CLOSES):
                self.assertFalse(gate.buy_allowed("/x", "coin", "KRW-OLD", "5m"))
                self.assertFalse(gate.buy_allowed("/x", "stock", "005930", "5m"))
            d = regime.ma_trend_decision("/x", "coin", score=41.0, score_known=True, symbol="KRW-OLD", frame="30m", closes=DOWN_CLOSES)
            self.assertIn("COIN_SCORE_AT_OR_ABOVE_40", d["block"])
            d = regime.ma_trend_decision("/x", "stock", score=12.0, score_known=True, symbol="005930", frame="30m", closes=DOWN_CLOSES)
            self.assertIn("SYMBOL_REGIME_SCORE_NO_NEW_BUY_V0290", d["block"])


if __name__ == "__main__":
    unittest.main()
