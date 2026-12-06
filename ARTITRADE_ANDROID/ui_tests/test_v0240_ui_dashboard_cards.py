"""0.2.4: sign-coloured line chart, collapsible dashboard/holdings sections, confirmed-vs-holding profit, categorised holding card."""
import re
import unittest
from pathlib import Path

JAVA = Path(__file__).resolve().parents[1] / 'app/src/main/java/com/artitrade/mobile'


def read(name):
    return (JAVA / name).read_text(encoding='utf-8')


def strip_comments(src):
    return re.sub(r'/\*.*?\*/|//[^\n]*', '', src, flags=re.S)


class LineChart(unittest.TestCase):
    def test_line_colour_follows_the_sign_with_zero_green(self):
        v = read('ArtitradeVisualViews.java')
        spark = v[v.index('final class PnlSparklineView'):v.index('final class MetricProgressView')]
        self.assertIn('last<0?ChartStyle.DOWN:ChartStyle.UP', spark)       # zero and positive: green
        # one curve drawn twice, clipped at the zero line: green above, red below
        self.assertEqual(len(re.findall(r'c\.clipRect\(', spark)), 2)
        self.assertIn('ChartStyle.areaPaintDown', spark)
        self.assertIn('boolean upper=side==0;', spark)
        self.assertIn('int col=upper?ChartStyle.UP:ChartStyle.DOWN;', spark)

    def test_every_line_chart_in_the_program_is_this_view(self):
        # PnlSparklineView is the only time-series line chart; all dashboards build it.
        for name in ('AiEvidenceVisualV046.java', 'AiAnalysisVisualV040.java', 'TradeGeometryView.java',
                     'TradeRangeView.java', 'MarketRegimeGraphicView.java'):
            self.assertNotIn('drawPath', read(name), name)


class Views(unittest.TestCase):
    def test_new_views_exist_and_are_presentation_only(self):
        v = read('IntegratedVisualViews.java')
        for cls in ('final class PnlSplitView', 'final class PriceLadderView'):
            self.assertIn(cls, v)
        code = strip_comments(v)
        for bad in ('SQLite', 'placeOrder', 'ledger', 'Runtime.', 'SharedPreferences', 'LAYER_TYPE_SOFTWARE'):
            self.assertNotIn(bad, code)

    def test_confirmed_and_holding_look_different_without_colour(self):
        v = read('IntegratedVisualViews.java')
        split = v[v.index('final class PnlSplitView'):v.index('final class PriceLadderView')]
        self.assertIn('DashPathEffect', split)            # holding = dashed outline
        self.assertIn('"확정"', split)
        self.assertIn('"보유"', split)

    def test_price_ladder_marks_stop_entry_target_and_current(self):
        v = read('IntegratedVisualViews.java')
        ladder = v[v.index('final class PriceLadderView'):]
        for token in ('"손절"', '"매수"', '"목표"', '"현재 "', 'openEnd('):
            self.assertIn(token, ladder)


class Dashboard(unittest.TestCase):
    ui = read('UnifiedVisualActivity.java')

    def test_profit_kinds_are_named_in_words(self):
        # 1.1.8: the hero of IntegratedBoardUi names the two kinds (확정 / 보유) with a dot and a figure each; no explanatory captions
        board = (Path(__file__).resolve().parents[1] / "app/src/main/java/com/artitrade/mobile/IntegratedBoardUi.java").read_text("utf8")
        self.assertIn('pill("확정", realized, "hero|realized")', board)
        self.assertIn('pill("보유", unrealized, "hero|unrealized")', board)
        for text in ('매도 완료 · 금액 확정', '보유 중 · 시세 따라 변동', '"실현 ("'):
            self.assertNotIn(text, board)

    def test_markets_are_three_groups_not_folding_lists(self):
        home = self.ui[self.ui.index('private void renderIntegratedHome()'):self.ui.index('private TextView quoteDot()')]
        self.assertIn('{"주식","코인 · 업비트"}', home)                                    # 1.4.2 (owner): no coin-short group on the dashboard
        self.assertNotIn("Bybit", home)

    def test_fold_state_is_saved_and_survives_refresh(self):
        self.assertIn('"collapsed_groups_v1"', self.ui)
        self.assertNotRegex(self.ui, r'collapsedGroups\.clear\(\)')

    def test_holdings_fold_per_strategy_with_bar_still_visible(self):
        body = self.ui[self.ui.index('private void renderIntegratedPositions()'):self.ui.index('private void renderHome()')]
        self.assertIn('final String foldKey="pos/"+key;', body)
        bar = body.index('content.addView(subBar')
        skip = body.index('if(folded)continue;')
        self.assertLess(bar, skip)                      # the profit bar is added BEFORE the fold decision
        self.assertIn('보유 손익 합계', body)             # 1.2.4: the two fold-all buttons are gone (the donut replaces them); each section folds by its header
