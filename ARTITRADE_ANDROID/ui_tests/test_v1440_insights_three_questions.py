#!/usr/bin/env python3
"""1.4.4 / 1.4.5 (#272 / #273, owner 2026-12-07): the card is called "패턴"; its three lines are three fixed questions, each ONE short line:
1 BTC trend (long term down, short term up) vs the strategy (static, dated), 2 pattern of the profitable days, 3 recommended condition to improve.
Lines 2 and 3 are COMPUTED from the strategy's own fills (StrategyPattern) every time the dashboard is drawn, so they follow the fill history."""
import re
import unittest
from pathlib import Path

JAVA = Path(__file__).resolve().parents[1] / "app/src/main/java/com/artitrade/mobile"


class ThreeQuestions(unittest.TestCase):
    def setUp(self):
        self.si = (JAVA / "StrategyInsights.java").read_text("utf8")
        self.sp = (JAVA / "StrategyPattern.java").read_text("utf8")
        self.sb = (JAVA / "StrategyBoardUi.java").read_text("utf8")
        self.act = (JAVA / "UnifiedVisualActivity.java").read_text("utf8")

    def test_card_name_and_fixed_questions_in_the_owner_order(self):
        self.assertIn('tv("패턴", 13, PremiumUi.TEXT, true)', self.sb)
        self.assertNotIn("꼭 알아야 할 3가지", self.sb)
        self.assertIn('BTC = "BTC 장기 ▼ · 단기 ▲ 와의 관계 (12-07)"', self.si)
        self.assertIn('PATTERN = "수익 나는 날의 공통 패턴"', self.si)
        self.assertIn('IMPROVE = "개선 조건 추천"', self.si)
        of = self.si[self.si.index("static List<Item> of("):self.si.index("/** One small shape per kind")]
        adds = re.findall(r"out\.add\((.*)\);", of)
        self.assertEqual(len(adds), 3)
        self.assertIn("BTC_STOCK", adds[0])
        self.assertIn("PATTERN, pattern.text", adds[1])
        self.assertIn("IMPROVE, improve.text", adds[2])

    def test_lines_two_and_three_follow_the_fill_history(self):
        # no stored text: StrategyPattern computes from the trades handed in, and the activity hands in the strategy's current executions on every drawing
        self.assertIn("StrategyPattern.pattern(trades)", self.si)
        self.assertIn("StrategyPattern.improvement(trades)", self.si)
        self.assertIn("AnalysisV0990.trades(selected.executions)", self.act)
        self.assertIn("},StrategyInsights.of(market,strategy,insightTrades));", self.act)
        self.assertNotIn("SharedPreferences", self.sp)
        self.assertNotIn("FileOutputStream", self.sp)                                      # nothing is stored: pure function of the fills
        self.assertIn("체결 이력으로 자동 갱신", self.si)

    def test_the_rules_of_the_computation(self):
        self.assertIn("MIN_TRADES = 16", self.sp)                                          # fewer closed trades: nothing is claimed
        self.assertIn("MIN_FOR_SUGGESTION = AnalysisV0990.MIN_N * 2", self.sp)             # 24
        self.assertIn("CLUSTER_SIZE = 3", self.sp)
        self.assertIn("CLUSTER_WIN = 70.0", self.sp)
        self.assertIn("s.consistent || \"STOP\".equals(s.kind)", self.sp)                  # R26: only a change that loses in BOTH halves (or the stop)
        self.assertIn("AnalysisV0990.suggestions(trades)", self.sp)                        # largest net effect in won first
        self.assertIn('"체결 " + n + "건 · "', self.sp)                                     # says how many trades there are when too few

    def test_the_btc_line_is_one_short_dated_line(self):
        body = self.si[self.si.index("private static String btcLine("):self.si.index("static List<Item> of(")]
        for line in re.findall(r'return "([^"]*)";', body):
            self.assertLessEqual(len(line), 32, line)
        self.assertIn("1%↑ 땐 승률 85%, 1%↓ 땐 15%", self.si)                              # research C37 (326 positions, all coin strategies)


if __name__ == "__main__":
    unittest.main()
