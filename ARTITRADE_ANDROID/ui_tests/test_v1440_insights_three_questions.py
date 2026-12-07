#!/usr/bin/env python3
"""1.4.4 (#272, owner 2026-12-07): the three lines of the bottom card are NOT free text but three fixed questions, each answered in ONE short line:
1 BTC trend (long term down, short term up) vs the strategy, 2 pattern of the profitable days / trades, 3 recommended condition to improve the strategy."""
import re
import unittest
from pathlib import Path

JAVA = Path(__file__).resolve().parents[1] / "app/src/main/java/com/artitrade/mobile"
KEYS = ["coin/swap", "coin/ma", "coin/trend", "stock/ma", "stock/close", "stock/gmo", "stock/trend"]


class ThreeQuestions(unittest.TestCase):
    def setUp(self):
        self.si = (JAVA / "StrategyInsights.java").read_text("utf8")
        self.sb = (JAVA / "StrategyBoardUi.java").read_text("utf8")

    def cases(self):
        body = self.si[self.si.index("static List<Item> of("):self.si.index("/** One small shape per kind")]
        return {m.group(1): m.group(2) for m in re.finditer(r'case "([a-z]+/[a-z]+)":(.*?)break;', body, re.S)}

    def test_three_fixed_questions_in_the_owner_order(self):
        self.assertIn('BTC = "BTC 장기 ▼ · 단기 ▲ 와의 관계 (12-07)"', self.si)            # long term down, short term up, dated
        self.assertIn('PATTERN = "수익 나는 날의 공통 패턴"', self.si)
        self.assertIn('IMPROVE = "개선 조건 추천"', self.si)
        for key, body in self.cases().items():
            adds = re.findall(r"out\.add\((.*)\);", body)
            self.assertEqual(len(adds), 3, key)
            self.assertTrue(adds[0].startswith(("btc(", "new Item(INFO, BTC_STOCK")), key)
            self.assertTrue(adds[1].startswith(("pattern(", "new Item(INFO, PATTERN")), key)
            self.assertTrue(adds[2].startswith(("improve(", "new Item(INFO, IMPROVE")), key)

    def test_every_answer_is_one_short_line(self):
        for key, body in self.cases().items():
            for line in re.findall(r'(?:btc|pattern|improve)\("([^"]*)"\)|new Item\(INFO, \w+, "([^"]*)"\)', body):
                text = line[0] or line[1]
                self.assertLessEqual(len(text), 32, (key, text))
                self.assertNotIn("\n", text)
        for key in KEYS:
            self.assertIn(key, self.cases())

    def test_the_card_draws_a_small_title_and_a_single_line(self):
        add = self.sb[self.sb.index("private void addInsights()"):]
        add = add[:add.index("rise(box);")]
        self.assertIn("tv(it.head, 10, PremiumUi.MUTED, false)", add)
        self.assertIn("tv(it.detail, 13, PremiumUi.TEXT, true)", add)
        self.assertIn("d.setSingleLine(true);", add)

    def test_numbers_carry_their_unit_and_the_source_numbers_are_the_research_ones(self):
        # C37: result vs BTC move over the hold, 326 positions: BTC rose > 1 % win 85 %, fell > 1 % win 15 %; C20: ATR10 < 9 % 15 of 15; C77: >= 4 signals; C90: 3 x 1/3 for small seeds
        self.assertIn("1%↑ 땐 승률 85%, 1%↓ 땐 15%", self.si)
        self.assertIn("ATR10 9% 미만 코인 (15건 전승)", self.si)
        self.assertIn("신호 4개 이상 동시일 때만 매수", self.si)
        self.assertIn("5,000,000~50,000,000원: 3종목 분할", self.si)


if __name__ == "__main__":
    unittest.main()
