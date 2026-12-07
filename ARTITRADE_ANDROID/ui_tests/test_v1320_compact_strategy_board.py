#!/usr/bin/env python3
"""1.3.2 (R25, owner 2026-12-06: integrated + per-strategy dashboards only, holdings untouched): the strategy board hero uses the sketch layout
(total + win-rate bar on the left, 확정 / 보유 bars with won amounts on the right), shorter count chips, won / 건 units, smaller empty spaces."""
import unittest
from pathlib import Path

JAVA = Path(__file__).resolve().parents[1] / "app/src/main/java/com/artitrade/mobile"


class CompactStrategyBoard(unittest.TestCase):
    def setUp(self):
        self.ui = (JAVA / "StrategyBoardUi.java").read_text("utf8")
        self.act = (JAVA / "UnifiedVisualActivity.java").read_text("utf8")

    def test_hero_is_total_plus_win_bar_and_two_bar_lines(self):
        self.assertIn("new IntegratedBoardUi.WinBar(c)", self.ui)
        self.assertIn('"승률 " + Math.round(all.win) + "%"', self.ui)
        self.assertIn('" · " + all.sold + "건"', self.ui)
        self.assertIn('amountLine("확정", all.realized', self.ui)
        self.assertIn('amountLine("보유", all.unrealized', self.ui)
        self.assertIn('glide(total, id + "|total", all.total, "원", false)', self.ui)
        self.assertNotIn("private View pill(", self.ui)                                    # the two pills are the two bar lines now

    def test_every_amount_and_count_carries_its_unit(self):
        self.assertIn('glide(amount, key, v, "원", false)', self.ui)                       # hero amounts
        self.assertIn('signed(s.total) + "원"', self.ui)                                   # time-frame chips
        self.assertIn('signed(s.realized) + "원"', self.ui)                                # time-frame tile: 확정 in won (1.4.2)
        self.assertIn('cell.setContentDescription(label + " " + value + "건")', self.ui)  # count strip: the number is spoken with its unit

    def test_empty_space_is_smaller_and_no_core_figure_is_dropped(self):
        self.assertIn("new LinearLayout.LayoutParams(-1, dp(30))", self.ui)                # count strip (was 52 chips)
        self.assertIn("new LinearLayout.LayoutParams(-1, dp(64))", self.ui)                # curve (was 96)
        self.assertIn("new LinearLayout.LayoutParams(-1, dp(34))", self.ui)                # empty-curve text (was 70)
        for token in ('countCell("보유", cur.holding', 'countCell("대기", cur.pending', 'countCell("매수", cur.bought', 'countCell("매도", cur.sold',
                      "frameChip(s, barMax)", "ShortBoardUi.SparkView", "host.go(page)", "host.remember(key)"):
            self.assertIn(token, self.ui)

    def test_holdings_and_other_pages_are_not_touched_by_this_change(self):
        # the holdings page keeps its own builder (owner: nothing to change there)
        self.assertIn("private void renderIntegratedPositions()", self.act)
        self.assertIn('renderList("보유 종목",stats(market,strategy).positions,"positions")', self.act)


if __name__ == "__main__":
    unittest.main()
