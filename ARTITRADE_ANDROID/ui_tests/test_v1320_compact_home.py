#!/usr/bin/env python3
"""1.3.2 (R25, owner sketch 2026-12-06): the integrated home is compact: group header = name + total in won + 접기 / 펼치기,
one row per strategy (name + win-rate bar on the left, 확정 / 보유 bars with won amounts on the right), an idle strategy is one line.
No core figure is removed: realised, unrealised, win rate, closed count, holdings count and the error state are all still drawn."""
import unittest
from pathlib import Path

JAVA = Path(__file__).resolve().parents[1] / "app/src/main/java/com/artitrade/mobile"


class CompactHome(unittest.TestCase):
    def setUp(self):
        self.ui = (JAVA / "IntegratedBoardUi.java").read_text("utf8")
        self.act = (JAVA / "UnifiedVisualActivity.java").read_text("utf8")

    def test_group_header_has_total_fold_button_and_a_rule(self):
        self.assertIn('"펼치기 ▾" : "접기 ▴"', self.ui)
        self.assertIn("host.fold(foldKey, !folded)", self.ui)
        self.assertIn("if (folded) {", self.ui)                                              # 1.4.2: a folded group still shows its 확정 / 보유 bars
        self.assertIn('amountLine("확정", kr ? sr : Double.NaN, "frbar|" + g.title, foldMax, 100)', self.ui)
        self.assertIn('amountLine("보유", ku ? su : Double.NaN, "fhbar|" + g.title, foldMax, 100)', self.ui)
        self.assertIn('glide(total, "group|" + g.title, sum, "원")', self.ui)
        self.assertIn("default boolean folded(String groupKey)", self.ui)
        self.assertIn('isGroupCollapsed("home/"+groupKey)', self.act)                       # state kept with the other folded groups
        self.assertIn('setGroupsCollapsed(java.util.Collections.singletonList("home/"+groupKey),folded)', self.act)

    def test_one_row_per_strategy_replaces_the_two_column_tiles(self):
        self.assertIn("private View strategyRow(Tile t, int accent, double groupMax)", self.ui)
        self.assertNotIn("private View tile(Tile t, int accent, double scaleMax)", self.ui)
        self.assertNotIn("Tile b = i + 1 < g.tiles.size()", self.ui)                       # no more pairs of big cards
        self.assertIn('amountLine("확정", t.realized,', self.ui)
        self.assertIn('amountLine("보유", t.unrealized,', self.ui)
        self.assertIn("class WinBar", self.ui)

    def test_an_idle_strategy_is_one_line_and_no_core_figure_is_dropped(self):
        self.assertIn("boolean idle = !t.error && t.closed == 0 && t.held == 0", self.ui)
        self.assertIn('"거래 없음"', self.ui)
        self.assertIn('"승률 " + Math.round(t.win) + "%"', self.ui)                        # win rate
        self.assertIn('" · " + t.closed + "건"', self.ui)                                  # closed count
        self.assertIn("String.valueOf(t.held)", self.ui)                                   # holdings count badge
        self.assertIn('"조회 오류"', self.ui)                                              # error state
        self.assertIn("host.open(t.market, t.strategy)", self.ui)                          # still opens the strategy

    def test_every_amount_of_the_home_carries_the_won_unit(self):
        self.assertIn('glide(n, key, v, "원")', self.ui)                                   # hero pills
        self.assertIn('glide(amount, key + "|v", v, "원")', self.ui)                       # strategy rows
        self.assertIn('glide(value, "tile|" + t.market + "|" + t.strategy, t.total, "원")', self.ui)   # short tile
        self.assertIn('signed(v) + "원"', self.ui)                                         # short rule columns
        self.assertNotIn('glide(value, "tile|" + t.market + "|" + t.strategy, t.total, "")', self.ui)

    def test_short_group_keeps_its_six_columns_and_is_not_counted(self):
        self.assertIn("class RuleColumns", self.ui)
        self.assertIn("a.ruleSummary != null ? shortTile(a, g.accent, scaleMax) : strategyRow(a, g.accent, groupMax)", self.ui)
        self.assertIn("if (t.ruleSummary != null) continue;", self.ui)                     # group scale ignores the short rule columns


if __name__ == "__main__":
    unittest.main()
