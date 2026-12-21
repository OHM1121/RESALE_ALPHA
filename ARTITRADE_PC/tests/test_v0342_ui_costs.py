"""0.3.42 (owner 12-21): holding results after fees and tax on every screen; rolling numbers; bar amounts beside the bar; collapse-all; holdings side by side;
the day's sales under the calendar. Run: QT_QPA_PLATFORM=offscreen python test_v0342_ui_costs.py"""
import datetime as dt
import os
import pathlib
import sys
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = pathlib.Path(__file__).resolve().parents[1]
ENGINE = ROOT.parent / "ARTITRADE_ANDROID" / "app" / "src" / "main" / "python"
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "tests")); sys.path.insert(0, str(ENGINE))
import demo_records  # noqa: E402
from artitrade_pc import model as M, strategy_board_model as B, system_price as SP  # noqa: E402
from artitrade_pc.ui import history_core as H  # noqa: E402

# synthetic holdings (no real account data)
STOCK = {"code": "005930", "strategy": "ma", "entry_price": 10000, "qty": 10, "buy_amount": 100000, "stock_quote_checked_v066": True, "stock_quote_status": "FRESH",
         "stock_quote_display_price": 11000, "stock_quote_expires_ms": 4102444800000, "unrealized_pct": 12.34, "unrealized_pnl": 10000}
NET = 11000 * 10 * (1 - 0.00015 - 0.002) - (10000 * 10 + 10000 * 10 * 0.00015)


class HoldingCosts(unittest.TestCase):
    def test_rates_are_the_engines(self):
        src = (ENGINE / "market_trend_wallet_v043.py").read_text(encoding="utf-8")
        self.assertIn("STOCK_FEE=.00015", src.replace(" ", ""))
        self.assertIn("STOCK_SELL_TAX=.002", src.replace(" ", ""))
        self.assertEqual((M.STOCK_FEE_RATE, M.STOCK_SELL_TAX_RATE), (0.00015, 0.002))

    def test_stock_holding_pays_buy_fee_sell_fee_and_tax(self):
        self.assertAlmostEqual(M.pos_pnl(STOCK), NET, places=6)
        self.assertLess(M.pos_pnl(STOCK), 10000)                                   # the price difference alone was shown before
        self.assertAlmostEqual(M.pos_rate(STOCK), NET / 100000 * 100, places=6)    # not the stored price change
        self.assertAlmostEqual(B.trade_pnl(STOCK), NET, places=6)
        self.assertAlmostEqual(B.trade_return_pct(STOCK, B.trade_pnl(STOCK)), NET / 100000 * 100, places=6)
        self.assertAlmostEqual(H.trade_pnl(STOCK, "positions"), NET, places=6)
        self.assertAlmostEqual(H.trade_return_pct(STOCK, "positions", NET), NET / 100000 * 100, places=6)

    def test_ledger_buy_fee_is_prorated_after_a_partial_sale(self):
        r = dict(STOCK, qty=5, qty0=10, entry_fee=30, buy_amount=None)
        self.assertAlmostEqual(M.buy_fee(r, 10000, 5), 15.0)

    def test_live_coin_price_moves_the_engine_net_instead_of_replacing_it(self):
        row = {"code": "KRW-AAA", "market": "KRW-AAA", "rule": "PANIC", "entry_price": 100, "qty": 10, "buy_amount": 1000, "mark": 100, "unrealized_pnl": -12.0, "unrealized_pct": -1.2}
        self.assertAlmostEqual(SP.coin_live_net({**row, "ledger_unrealized_pnl": -12.0}, 101, 10), -12.0 + 1 * 10 * (1 - 0.0055))
        records = {"coin": {"panic": {"ledger": {"positions": [row]}}}}
        quote = {"ready": True, "coin": {"quotes": {SP.norm_code("KRW-AAA", "coin"): {"price": 101}}}}
        SP.apply_price_overlay(records, {}, quote, 1_800_000_000_000)
        self.assertAlmostEqual(row["unrealized_pnl"], -12.0 + 10 * (1 - 0.0055))         # not (101 - 100) x 10 = +10
        self.assertAlmostEqual(M.pos_pnl(row), row["unrealized_pnl"])
        self.assertAlmostEqual(row["unrealized_pct"], row["unrealized_pnl"] / 1000 * 100)
        SP.apply_price_overlay(records, {}, {"ready": True, "coin": {"quotes": {}}}, 1_800_000_000_000)
        self.assertEqual((row["unrealized_pnl"], row["unrealized_pct"]), (-12.0, -1.2))     # no quote: the ledger's own result again


class Widgets(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6 import QtWidgets
        from artitrade_pc.ui import theme as T
        cls.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        cls.app.setStyleSheet(T.QSS)
        cls.QtWidgets = QtWidgets

    def test_digits_step_through_and_skip_on_a_wide_jump(self):
        from artitrade_pc.ui.rolling import digit_path, plan_roll
        self.assertEqual(digit_path(1, 3, True), [1, 2, 3])
        self.assertEqual(digit_path(1, 9, True), [1, 3, 7, 9])
        self.assertEqual(digit_path(3, 1, False), [3, 2, 1])
        self.assertEqual(digit_path(9, 1, True), [9, 0, 1])
        cells = plan_roll("+1,199원", "+1,203원", True)
        self.assertEqual(cells[-1], ["원"])
        self.assertEqual((cells[-2][0], cells[-2][-1], cells[2]), ("9", "3", [","]))

    def test_text_is_the_new_value_while_rolling(self):
        from artitrade_pc.ui.rolling import RollLabel
        w = RollLabel("100원"); w.roll_to("190원", True)
        self.assertEqual(w.text(), "190원"); self.assertTrue(w.rolling()); self.assertEqual(w.shown_text(), "100원")
        w.setText("—"); self.assertFalse(w.rolling())

    def test_bar_amount_is_beside_the_bar_and_not_in_its_colour(self):
        from artitrade_pc.ui.widgets import PnlSplit
        from artitrade_pc.ui import theme as T
        w = PnlSplit(); w.resize(300, 52); w.show(); w.set([65753.0, -81603.0], 81603.0, animate=False); self.app.processEvents()
        for a in w.amounts:
            self.assertGreaterEqual(a.x(), 300 - PnlSplit.VALUE_W)
            self.assertIn(T.TEXT, a.styleSheet())
        self.assertEqual([a.text() for a in w.amounts], ["+65,753원", "-81,603원"])

    def test_strategies_share_rows(self):
        from artitrade_pc.ui.group_board import pack
        self.assertEqual(pack([1, 1, 2, 1, 3, 6], 3), [(0, 0, 1), (0, 1, 1), (1, 0, 2), (0, 2, 1), (2, 0, 3), (3, 0, 3)])
        self.assertEqual(pack([1, 1, 1, 1], 3), [(0, 0, 1), (0, 1, 1), (0, 2, 1), (1, 0, 1)])

    def test_day_sales_add_up_partial_fills(self):
        from artitrade_pc.ui.pages import sales_add, day_sales_lines
        at = int(dt.datetime(2026, 12, 21, 12, 0, tzinfo=M.KST).timestamp() * 1000)
        rows = [{"side": "SELL", "name": "가", "code": "005930", "position_id": 1, "net_profit": 100, "buy_amount": 1000, "realized_pct": 10.0, "filled_at": at},
                {"side": "SELL", "name": "가", "code": "005930", "position_id": 1, "net_profit": -40, "buy_amount": 2000, "realized_pct": -2.0, "filled_at": at + 60000},
                {"side": "BUY", "name": "나", "net_profit": 5, "filled_at": at}]
        sales = {}; sales_add(sales, "stock", "MA", rows)
        lines = day_sales_lines(sales[dt.date(2026, 12, 21)])
        self.assertEqual(len(lines), 1)
        self.assertEqual((lines[0]["pnl"], lines[0]["fills"], lines[0]["time"]), (60.0, 2, "12:01"))
        self.assertAlmostEqual(lines[0]["pct"], 60 / 3000 * 100)

    def test_collapse_all_on_home_and_holdings_and_day_panel(self):
        from artitrade_pc.ui import pages as P
        rec = demo_records.build()
        data = {"records": rec, "snapshot": {}}
        home = P.HomePage(); home.resize(1200, 800); home.show(); home.update_data(data)
        home.all_btn.click(); self.assertTrue(all(home._folded.values())); self.assertIn("펼치기", home.all_btn.text())
        home.all_btn.click(); self.assertFalse(any(home._folded.values()))
        hold = P.HoldingsPage(); hold.resize(1100, 800); hold.show(); hold.update_data(data); self.app.processEvents()
        self.assertTrue(hold._sec_widgets)
        hold.all_btn.click(); self.assertTrue(all(block.folded for _, block, _ in hold._sec_widgets.values()))
        hold.all_btn.click(); self.assertFalse(any(block.folded for _, block, _ in hold._sec_widgets.values()))
        day = P.DailyPage(); day.resize(1100, 900); day.show(); day.update_data(data); self.app.processEvents()
        self.assertTrue(day.sales)
        d = sorted(day.sales)[-1]
        day._on_day_click(d); self.app.processEvents()
        text = " ".join(l.text() for l in day.drawer.findChildren(self.QtWidgets.QLabel))
        self.assertIn("거래이력", text); self.assertIn(day.sales[d][0]["name"], text)
        day._on_day_click(d); self.assertFalse(day.drawer.opened)


if __name__ == "__main__":
    unittest.main()
