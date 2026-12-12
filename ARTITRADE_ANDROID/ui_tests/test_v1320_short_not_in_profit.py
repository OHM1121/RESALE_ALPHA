#!/usr/bin/env python3
"""1.3.2 (#258): 기준봉(S) / MA(S) are only viewable. Every combined view leaves them out of the profit, counts and curves.
Regression guard for the family SHORT_IN_PROFIT_TOTALS (1.2.2, 1.2.3, 1.3.2): every loop over the strategy list that sums or counts must carry the short guard."""
import re
import unittest
from pathlib import Path

JAVA = Path(__file__).resolve().parents[1] / "app/src/main/java/com/artitrade/mobile"


def body(src, start, end):
    i = src.index(start)
    return src[i:src.index(end, i)]


class ShortNotInProfit(unittest.TestCase):
    def setUp(self):
        self.act = (JAVA / "UnifiedVisualActivity.java").read_text("utf8")

    def test_in_scope_is_the_single_gate_of_the_daily_profit_and_the_analysis_tab(self):
        gate = body(self.act, "private boolean inScope(", "private void renderDailyProfit()")
        self.assertIn("if(isShortStrategy(s))return \"coin\".equals(m)&&scope.equals(m)&&s.equals(strategyKey);", gate)
        daily = body(self.act, "private void renderDailyProfit()", "TextView title=text(\"일별 수익현황\"")
        self.assertIn("inScope(dailyScope,dailyStrategy,m,def[0])", daily)
        analysis = body(self.act, "for(String m:new String[]{\"stock\",\"coin\"})\n            for(String[] def:strategyList(m)){\n                if(!inScope(analysisScope", "AnalysisV0990.Result total=")
        self.assertIn("inScope(analysisScope,analysisStrategy,m,def[0])", analysis)

    def test_a_short_value_is_only_reachable_by_picking_the_short_chip_itself(self):
        # simulate inScope in python: (scope, strategyKey, market, strategy) -> bool
        def short(s): return s in ("sref", "sma")

        def in_scope(scope, key, m, s):
            if short(s):
                return m == "coin" and scope == m and s == key
            if scope != "all" and scope != m:
                return False
            return scope == "all" or key == "all" or key == s
        for scope, key in (("all", "all"), ("coin", "all"), ("all", "sref"), ("stock", "sref")):
            self.assertFalse(in_scope(scope, key, "coin", "sref"), (scope, key))
            self.assertFalse(in_scope(scope, key, "coin", "sma"), (scope, key))
        self.assertTrue(in_scope("coin", "sref", "coin", "sref"))
        self.assertTrue(in_scope("coin", "sma", "coin", "sma"))
        self.assertFalse(in_scope("coin", "sref", "coin", "sma"))
        for s in ("general", "ma", "trend"):
            self.assertTrue(in_scope("all", "all", "coin", s))
            self.assertTrue(in_scope("coin", "all", "coin", s))
        for s in ("at", "ma", "close", "gmo", "trend"):
            self.assertTrue(in_scope("all", "all", "stock", s))

    def test_market_research_and_the_holdings_total_skip_the_shorts(self):
        mt = body(self.act, "private java.util.List<AnalysisV0990.Trade> marketTrades(", "private LinearLayout marketResearchPanel(")
        self.assertIn("if(isShortStrategy(def[0]))continue;", mt)
        pos = body(self.act, "private void renderIntegratedPositions()", "private void renderHome()")
        self.assertIn("if(isShortStrategy(all.get(i).scopeStrategy))continue;", pos)        # sum / profit / loss / unknown counters
        self.assertIn("|| isShortStrategy(d[1])".replace(" ", ""), pos.replace(" ", ""))   # not in the donut
        self.assertIn("count-shortHeld", pos)
        self.assertIn("합계 제외", pos)
        self.assertIn("보유 손익 (합계 제외)", pos)

    def test_every_loop_over_the_strategy_list_that_sums_is_listed_and_guarded(self):
        # strategyList( call sites: the allowed list. A new site fails this test until it is reviewed (family SHORT_IN_PROFIT_TOTALS).
        # 1.4.2: strategyList( = declaration + dashboardList body + marketTrades + history filter + daily + analysis (6); the dashboard sites use dashboardList( (no shorts at all),
        # the holdings sites use strategyListHeld( (shorts stay listed, never summed)
        # 1.5.9: + the weekday section of the daily tab (7), guarded by inScope(...) exactly like the daily calendar: a short strategy is only shown when its own chip is picked
        sites = [m.start() for m in re.finditer(r"strategyList\(", self.act)]
        self.assertEqual(len(sites), 7, "a new strategyList( loop was added: decide whether it sums / counts and guard it with isShortStrategy / inScope")
        self.assertEqual(len(re.findall(r"dashboardList\(", self.act)), 6)
        self.assertEqual(len(re.findall(r"strategyListHeld\(", self.act)), 4)


if __name__ == "__main__":
    unittest.main()
