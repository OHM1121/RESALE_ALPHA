"""0.9.1 (#212): the dashboard values the holding of EVERY stock strategy (strategy level and frame level) exactly like the holdings cards. Source-contract checks of the Java (the build compiles it)."""
from __future__ import annotations

import unittest
from pathlib import Path

JAVA = Path(__file__).resolve().parents[1] / "app" / "src" / "main" / "java" / "com" / "artitrade" / "mobile" / "UnifiedVisualActivity.java"


class Reconcile(unittest.TestCase):
    def setUp(self):
        self.src = JAVA.read_text(encoding="utf-8")

    def body(self, signature, size=1800):
        a = self.src.index(signature)
        return self.src[a:a + size]

    def test_the_helper_uses_the_holdings_card_valuation_and_never_a_partial_sum(self):
        body = self.body("private void reconcileStockHolding(Stats st,String m){")
        self.assertIn('tradePnL(held,"positions")', body)
        self.assertIn("complete=false", body)
        self.assertIn("st.unrealized=complete?reconciled:Double.NaN", body)
        self.assertIn('if(!"stock".equals(m)', body)                                   # coin is untouched

    def test_the_frame_cards_use_it(self):
        a = self.src.index("private Stats calculateStatsTf(")
        b = self.src.index("return st;", a)
        self.assertIn("reconcileStockHolding(st,m);", self.src[a:b])
        self.assertLess(self.src.index("reconcileStockHolding(st,m);", a), self.src.index("normalizeFreshZeroPnl(st);", a))

    def test_every_stock_strategy_is_reconciled_at_strategy_level(self):
        self.assertNotIn('if("stock".equals(m)&&"gmo".equals(s)){\n            // EXACT same per-position valuation', self.src)
        a = self.src.index('if("stock".equals(m)){                                       // 0.9.1')
        self.assertIn("tradePnL(held", self.src[a:a + 900])
        trend = self.body("if(\"trend\".equals(s)){\n            JSONArray all=array(l,\"positions\")", 6000)
        self.assertIn("reconcileStockHolding(st,m);", trend)                            # the MarketTrend branch returns early

    def test_the_valuation_matches_the_card_function(self):
        # one function decides a position's profit: the card and the dashboard cannot disagree again
        self.assertEqual(self.src.count("private double tradePnL(JSONObject r,String kind){"), 1)


if __name__ == "__main__":
    unittest.main()
