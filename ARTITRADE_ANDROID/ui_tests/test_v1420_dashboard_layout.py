#!/usr/bin/env python3
"""1.4.2 (#270, owner 2026-12-06, five screenshots): dashboard layout.

- win-rate bar half as long, 확정 / 보유 bars about twice as long (integrated rows + strategy hero)
- the line chart sits directly under the result card (integrated and every strategy dashboard)
- the coin shorts (기준봉(S), MA(S), group "코인 숏 · Bybit 가상") are not on the dashboard
- a folded group of the integrated home still shows its 확정 / 보유 bars
- the discarded reference-bar strategies (stock 기준봉, coin 기준봉) are not on the dashboard, no exception for open positions there
- a time frame stopped in 전략 운영 is hidden from the dashboard and shown again when it runs again
- count tiles (보유 / 대기 / 매수 / 매도) are a slim strip, different in shape from, and smaller than, the result tiles below them
- holding-period text is not cut off
"""
import re
import unittest
from pathlib import Path

JAVA = Path(__file__).resolve().parents[1] / "app/src/main/java/com/artitrade/mobile"


def home_body(act):
    return act[act.index("private void renderIntegratedHome()"):act.index("// ---- collapsible sections")]


class DashboardLayout(unittest.TestCase):
    def setUp(self):
        self.act = (JAVA / "UnifiedVisualActivity.java").read_text("utf8")
        self.sb = (JAVA / "StrategyBoardUi.java").read_text("utf8")
        self.ib = (JAVA / "IntegratedBoardUi.java").read_text("utf8")

    # --- bars
    def test_win_bar_is_half_and_result_bars_are_about_double(self):
        # before 1.4.2: integrated left 0.9 / right 1.1, win bar full width of the left column, result bar = rest of the right column minus 26 + 82 dp
        self.assertIn("new LinearLayout.LayoutParams(0, -2, 0.31f)", self.ib)
        self.assertIn("new LinearLayout.LayoutParams(0, -2, 0.69f)", self.ib)
        self.assertIn("new LinearLayout.LayoutParams(dp(WIN_BAR_DP), dp(4))", self.ib)
        self.assertIn("WIN_BAR_DP = 64", self.ib)
        self.assertIn("new LinearLayout.LayoutParams(0, -2, 0.36f)", self.sb)
        self.assertIn("new LinearLayout.LayoutParams(0, -2, 0.64f)", self.sb)
        self.assertIn("new LinearLayout.LayoutParams(dp(WIN_BAR_DP), dp(4))", self.sb)
        self.assertIn("WIN_BAR_DP = 72", self.sb)

    # --- curve directly under the result card
    def test_the_line_chart_is_directly_under_the_result_card(self):
        self.assertIn("View underHero", self.ib)
        self.assertLess(self.ib.index("hero(total, realized, unrealized, vault, complete, incompleteText);"), self.ib.index("root.addView(underHero, ul);"))
        self.assertLess(self.ib.index("root.addView(underHero, ul);"), self.ib.index("for (Group g : groups) group(g, scaleMax);"))
        body = home_body(self.act)
        self.assertIn('integratedTrend(uiSnapshot.trends.get("integrated/all")', body)
        self.assertIn("},allGraph);", body)
        self.assertNotIn("allTrend", body)                                              # no chart at the bottom any more
        build = self.sb[self.sb.index("private void build()"):self.sb.index("private View divider()")]
        self.assertLess(build.index("root.addView(hero, hl);"), build.index("root.addView(detail, dl);"))
        self.assertLess(build.index("root.addView(detail, dl);"), build.index("root.addView(strip, cl);"))
        self.assertLess(build.index("root.addView(strip, cl);"), build.index("root.addView(row, rl);"))

    # --- no coin short on the dashboard
    def test_no_coin_short_on_the_dashboard(self):
        body = home_body(self.act)
        self.assertIn('{"주식","코인 · 업비트"}', body)
        self.assertNotIn("Bybit", body)
        self.assertIn("for(String[] def:dashboardList(m))", body)
        fn = self.act[self.act.index("private String[][] dashboardList(String m)"):self.act.index("private String[][] strategyListHeld(String m)")]
        self.assertIn("if(!isShortStrategy(d[0]))out.add(d);", fn)
        # the strategy tabs, the swipe order and the valid-strategy check use the dashboard list
        self.assertIn("String[][] list=dashboardList(market);", self.act)
        self.assertIn("String[][] visible=dashboardList(market);", self.act)
        self.assertIn("for(String[] item:dashboardList(market))if(item[0].equals(strategy))validStrategy=true;", self.act)

    # --- folded group
    def test_a_folded_group_still_shows_its_two_bars(self):
        grp = self.ib[self.ib.index("private void group(Group g, double scaleMax)"):self.ib.index("private LinearLayout shell(final Tile t)")]
        self.assertIn("if (folded) {", grp)
        fold_block = grp[grp.index("if (folded) {"):grp.index("for (Tile a : g.tiles)")]
        self.assertIn('amountLine("확정"', fold_block)
        self.assertIn('amountLine("보유"', fold_block)
        self.assertIn("return;", fold_block)

    # --- discarded strategies
    def test_discarded_strategies_have_no_dashboard_tab_and_no_exception(self):
        fn = self.act[self.act.index("private String[][] strategyList(String m)"):self.act.index("private String[][] dashboardList(String m)")]
        self.assertIn("if(!isDiscardedStrategy(m,d[0]))out.add(d);", fn)
        self.assertNotIn("discardedStillHeld", fn)
        dash = self.act[self.act.index("private String[][] dashboardList(String m)"):self.act.index("private String[][] strategyListHeld(String m)")]
        self.assertNotIn("discardedStillHeld", dash)
        # only the holdings lists keep an open position of a discarded strategy visible
        held = self.act[self.act.index("private String[][] strategyListHeld(String m)"):self.act.index("private static boolean isDiscardedStrategy")]
        self.assertIn("discardedStillHeld(m,d[0])", held)
        pos = self.act[self.act.index("private void renderIntegratedPositions()"):self.act.index("private void renderHome()")]
        self.assertIn("for(String[] def:strategyListHeld(m))", pos)

    # --- stopped time frames
    def test_a_stopped_time_frame_is_hidden_and_the_dashboard_follows_the_switch(self):
        self.assertIn("if(strategyStopped(strategy,tf))continue;", self.act)
        self.assertIn("main.postDelayed(()->{syncStrategyPauseDialog();render();},1100);", self.act)
        fn = self.act[self.act.index("private boolean strategyStopped(String ui,String frame)"):self.act.index("private void renderTrendWatchPending()")]
        self.assertIn('if(row.optBoolean("paused",false))return true;', fn)            # whole strategy stopped: every frame hidden
        self.assertIn('paused_frames', fn)

    # --- different shape for different content
    def test_counts_are_a_slim_strip_and_results_are_the_big_tiles(self):
        self.assertNotIn("private View countChip(", self.sb)
        self.assertIn("private View countCell(", self.sb)
        self.assertIn("new LinearLayout.LayoutParams(-1, dp(30))", self.sb)               # strip height
        self.assertIn("PremiumUi.rounded(c, Color.rgb(11, 15, 21), PremiumUi.LINE, 15)", self.sb)   # one pill-shaped strip, not four cards
        tile = self.sb[self.sb.index("private View frameChip("):self.sb.index("private View splitBar(")]
        self.assertIn("tv(amountText, 18,", tile)                                          # the result is the largest number of the row (1.4.3: 18 sp)
        self.assertIn('splitBar("확", s.realized', tile)                                   # 확정 / 보유 are bars, not text (1.4.3)
        self.assertIn('splitBar("보", s.unrealized', tile)
        cell = self.sb[self.sb.index("private View countCell("):self.sb.index("private View frameChip(")]
        self.assertIn('tv("0", 13,', cell)                                                 # count number smaller than the result number
        self.assertNotIn("dp(42)", self.sb)

    # --- motion
    def test_premium_motion_and_the_animation_off_switch(self):
        for src in (self.sb, self.ib):
            self.assertIn("new PathInterpolator(0.2f, 0.8f, 0.2f, 1f)", src)
            self.assertIn("setScaleX(0.975f)", src)
            self.assertIn("if (!animate || !entrance) return;", src)
            self.assertIn("this.animate = scale > 0f;", src)

    # --- holding period not cut
    def test_the_holding_period_text_is_not_cut_off(self):
        fn = self.act[self.act.index("private void panelRow(LinearLayout panel,String key,String value,int color)"):self.act.index("/** One exit level")]
        self.assertIn("new LinearLayout.LayoutParams(0,dp(22),.7f)", fn)
        self.assertIn("new LinearLayout.LayoutParams(0,dp(22),1.6f)", fn)
        self.assertIn("autoSingle(v,8,13);", fn)


if __name__ == "__main__":
    unittest.main()
