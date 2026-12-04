#!/usr/bin/env python3
"""1.1.8 (#243): the integrated dashboard per strategy (three groups), the short strategies with six rule columns."""
import unittest
from pathlib import Path

JAVA = Path(__file__).resolve().parents[1] / "app/src/main/java/com/artitrade/mobile"


class Board(unittest.TestCase):
    def setUp(self):
        self.ui = (JAVA / "IntegratedBoardUi.java").read_text("utf8")
        self.act = (JAVA / "UnifiedVisualActivity.java").read_text("utf8")

    def test_three_groups_separate_stock_upbit_coin_and_the_virtual_short(self):
        self.assertIn('{"주식","코인 · 업비트","코인 숏 · Bybit 가상"}', self.act)
        self.assertIn("(g==2)!=isShort", self.act)
        self.assertIn("tile.ruleSummary=summary==null?new JSONObject():summary;", self.act)

    def test_the_old_strategy_list_is_gone_and_every_tile_opens_its_strategy(self):
        body = self.act[self.act.index("private void renderIntegratedHome()"):self.act.index("// ---- collapsible sections")]
        self.assertNotIn("HorizontalStrategyBarsView", body)
        self.assertNotIn("PnlSplitView", body)
        self.assertIn("integratedMode=false;market=m;strategy=s;", body)

    def test_short_tile_has_six_columns_in_the_owner_order_and_numbers_are_whole_won(self):
        self.assertIn('{"LONG", "SHORT_SAME", "SHORT_MIRROR", "LONG_FULL", "SHORT_FULL", "SHORT_FULL_MIRROR"}', self.ui)
        self.assertIn('{"전매", "전매", "전매", "분할", "분할", "분할"}', self.ui)
        self.assertIn('{"롱", "기존", "거울", "롱", "기존", "거울"}', self.ui)
        self.assertIn("class RuleColumns", self.ui)
        self.assertIn("class Ring", self.ui)
        self.assertIn("ShortBoardUi.MIN_SAMPLE", self.ui)                         # the best column is only marked from the sample size on

    def test_no_footnote_text_on_the_board(self):
        for word in ("※", "참고만", "표본이", "주석"):
            self.assertNotIn(word, self.ui)

    def test_motion_is_skipped_when_the_system_animation_scale_is_zero(self):
        self.assertIn("ANIMATOR_DURATION_SCALE", self.ui)
        self.assertIn("this.animate = scale > 0f;", self.ui)


if __name__ == "__main__":
    unittest.main()
