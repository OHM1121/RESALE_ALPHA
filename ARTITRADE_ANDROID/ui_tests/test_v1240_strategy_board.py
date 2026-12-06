#!/usr/bin/env python3
"""1.2.4 (#249): the strategy home as one compact board (result, count chips, time-frame chips, curve) instead of the stack of foldable cards."""
import unittest
from pathlib import Path

JAVA = Path(__file__).resolve().parents[1] / "app/src/main/java/com/artitrade/mobile"


class StrategyBoard(unittest.TestCase):
    def setUp(self):
        self.ui = (JAVA / "StrategyBoardUi.java").read_text("utf8")
        self.act = (JAVA / "UnifiedVisualActivity.java").read_text("utf8")
        s = self.act.index("private void renderHome()")
        self.home = self.act[s:self.act.index("private final java.util.Map<String,java.util.Map<String,Float>> strategyBoardMemory")]

    def test_home_hands_its_numbers_to_the_board_and_no_longer_stacks_the_frame_cards(self):
        self.assertIn("new StrategyBoardUi(this,boardId", self.home)
        self.assertNotIn("addFrameCard(", self.home)
        self.assertNotIn("시간봉 모두 접기", self.home)

    def test_every_time_frame_of_the_old_cards_is_a_scope(self):
        self.assertIn('new String[]{"30m","60m","day"}:new String[]{"5m","30m","60m","day"}', self.home)
        self.assertIn("StrategyDashboardScope.showFrameCharts(strategy)", self.home)       # close-betting / supply-demand have no frame scopes
        self.assertIn("statsTf(market,strategy,tf)", self.home)

    def test_the_four_counts_still_open_their_lists(self):
        for page in ('"positions"', '"pending"', '"executions"'):
            self.assertIn("host.go(page)", self.ui)
        self.assertIn('countChip("보유", all.holding, "positions"', self.ui)
        self.assertIn('countChip("대기", all.pending, "pending"', self.ui)
        self.assertIn('countChip("매수", all.bought, "executions"', self.ui)
        self.assertIn('countChip("매도", all.sold, "executions"', self.ui)

    def test_shapes_over_text_ring_bars_curve_glyphs(self):
        for token in ("IntegratedBoardUi.WinBar", "IntegratedBoardUi.Bar", "ShortBoardUi.SparkView", "class Glyph"):
            self.assertIn(token, self.ui)

    def test_motion_once_per_visit_and_off_at_animation_scale_zero(self):
        self.assertIn("ANIMATOR_DURATION_SCALE", self.ui)
        self.assertIn('this.entrance = !memory.containsKey("entered");', self.ui)
        self.assertIn("entrance = false;", self.ui)                                         # a tap does not replay the entrance

    def test_the_old_strategy_specific_blocks_before_the_board_are_kept(self):
        for token in ("recovery_scenarios_v092", "cw_runtime_diagnostic_v087", "feedCard(market,feedName)", "if(isShortStrategy(strategy)){renderShortBoard();return;}"):
            self.assertIn(token, self.home)


class HoldingsOverview(unittest.TestCase):
    def setUp(self):
        self.ui = (JAVA / "HoldingsOverviewUi.java").read_text("utf8")
        self.act = (JAVA / "UnifiedVisualActivity.java").read_text("utf8")
        s = self.act.index("private void renderIntegratedPositions()")
        self.body = self.act[s:self.act.index("private void renderHome()")]

    def test_the_top_of_the_holdings_page_is_a_donut_and_shape_counters(self):
        self.assertIn("new HoldingsOverviewUi(this,slices,count-shortHeld,sumPnl,knownN>0,profitN,lossN,unknownN,holdingsBoardMemory)", self.body)
        self.assertNotIn("SegmentBarView share=", self.body)
        self.assertNotIn("전략 모두 접기", self.body)
        self.assertIn("class Donut", self.ui)

    def test_every_strategy_with_holdings_is_a_slice_and_the_sections_below_are_unchanged(self):
        self.assertIn("if(groups.get(key).isEmpty()||isShortStrategy(d[1]))continue;", self.body)
        self.assertIn("buildHoldingCard(p,holding.scopeMarket,holding.scopeStrategy", self.body)
        self.assertIn('final String foldKey="pos/"+key;', self.body)                 # per-section fold stays (header tap)

    def test_the_sweep_plays_once_per_visit(self):
        self.assertIn('!memory.containsKey("holdings|donut")', self.ui)
        self.assertIn("animate && firstVisit", self.ui)


if __name__ == "__main__":
    unittest.main()
