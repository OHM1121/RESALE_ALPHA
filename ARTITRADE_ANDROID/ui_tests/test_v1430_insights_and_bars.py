#!/usr/bin/env python3
"""1.4.3 (#271, owner 2026-12-07, screenshot of the coin MA dashboard):
- the 확정 / 보유 of each time-frame tile are bars (shapes), the result in won is bigger; the exact figures of the chosen scope stay on the curve card
- the empty bottom of a strategy dashboard carries "꼭 알아야 할 3가지": exactly three items per dashboard strategy, each with a shape, numbers with units
"""
import re
import unittest
from pathlib import Path

JAVA = Path(__file__).resolve().parents[1] / "app/src/main/java/com/artitrade/mobile"
DASHBOARD = {"coin": ["swap", "ma", "trend"], "stock": ["ma", "close", "gmo", "trend"]}


class InsightsAndBars(unittest.TestCase):
    def setUp(self):
        self.sb = (JAVA / "StrategyBoardUi.java").read_text("utf8")
        self.si = (JAVA / "StrategyInsights.java").read_text("utf8")
        self.act = (JAVA / "UnifiedVisualActivity.java").read_text("utf8")

    def first_lines(self):
        body = self.si[self.si.index("private static String btcLine("):self.si.index("static List<Item> of(")]
        return {m.group(1): True for m in re.finditer(r'case "([a-z]+/[a-z]+)":', body)}

    def test_exactly_three_items_for_every_dashboard_strategy(self):
        keys = self.first_lines()
        for market, strategies in DASHBOARD.items():
            for s in strategies:
                self.assertIn(market + "/" + s, keys)
        for dead in ("coin/general", "stock/at", "coin/sref", "coin/sma"):
            self.assertNotIn(dead, keys)                                                  # scrapped strategies / shorts are not on the dashboard
        of = self.si[self.si.index("static List<Item> of("):self.si.index("/** One small shape per kind")]
        self.assertEqual(len(re.findall(r"out\.add\(", of)), 3)                            # BTC line, pattern, improvement

    def test_no_item_is_a_wall_of_text(self):
        # 1.4.4: the owner's three lines, one short line each (see test_v1440_insights_three_questions.py for the content rule)
        self.assertNotRegex(self.si, r"\d\s?M\b")                                         # R24: prices written in full

    def test_each_item_has_a_shape_and_the_card_is_the_last_block(self):
        for kind in ("GOOD", "RISK", "WATCH"):
            self.assertIn("case %s:" % kind, self.si)
        self.assertIn("default:", self.si)                                                   # INFO = ring with a dot
        self.assertIn("class Glyph extends View", self.si)
        self.assertIn("new StrategyInsights.Glyph(c, it.kind)", self.sb)
        build = self.sb[self.sb.index("private void build()"):self.sb.index("private void addInsights()")]
        self.assertLess(build.index("root.addView(row, rl);"), build.index("if (!insights.isEmpty()) addInsights();"))
        self.assertIn('tv("패턴", 13,', self.sb)
        self.assertIn("},StrategyInsights.of(market,strategy,insightTrades));", self.act)

    def test_time_frame_tiles_are_bars_and_the_figures_stay_reachable(self):
        tile = self.sb[self.sb.index("private View frameChip("):self.sb.index("private View splitBar(")]
        self.assertNotIn("miniLine", self.sb)
        self.assertIn("tv(amountText, 18,", tile)
        self.assertIn("IntegratedBoardUi.Bar bar = new IntegratedBoardUi.Bar(c);", self.sb[self.sb.index("private View splitBar("):])
        self.assertIn("new LinearLayout.LayoutParams(0, dp(9), 1f)", self.sb)               # thick bar
        self.assertIn("setContentDescription(s.label + \" 누적 \"", tile)                   # amounts are spoken
        detail = self.sb[self.sb.index("private void fillDetail("):self.sb.index("private View pnlPill(")]
        self.assertIn('pnlPill("확정", s.realized)', detail)                              # exact figures of the chosen scope on the curve card
        self.assertIn('pnlPill("보유", s.unrealized)', detail)
        self.assertIn('signed(v) + "원"', self.sb[self.sb.index("private View pnlPill("):])


if __name__ == "__main__":
    unittest.main()
