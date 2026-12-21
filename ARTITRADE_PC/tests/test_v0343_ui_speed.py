"""0.3.43 (owner 12-21: the screens became very slow after the 0.3.42 animations). The motions stay; what they cost is fixed:
one frame clock for all of them, price ticks write into the cards that are already there, and price-only board rebuilds are spaced out.
Synthetic data only. Run: QT_QPA_PLATFORM=offscreen python test_v0343_ui_speed.py"""
import copy
import os
import pathlib
import sys
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = pathlib.Path(__file__).resolve().parents[1]
ENGINE = ROOT.parent / "ARTITRADE_ANDROID" / "app" / "src" / "main" / "python"
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "tests")); sys.path.insert(0, str(ENGINE))
from PySide6 import QtCore, QtWidgets  # noqa: E402
import demo_records  # noqa: E402
from artitrade_pc import model as M  # noqa: E402
from artitrade_pc.ui import theme as T, motion  # noqa: E402

app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
app.setStyleSheet(T.QSS)


def wait(ms):
    loop = QtCore.QEventLoop(); QtCore.QTimer.singleShot(ms, loop.quit); loop.exec()


def records():
    return demo_records.build()


def held(rec, m="stock", s="ma"):
    return M.calc_stats(rec, m, s).positions[0]


def set_price(rec, value):
    p = held(rec); p["stock_quote_display_price"] = value


def data(rec, rev):
    return {"records": rec, "snapshot": {"started": True}, "price_rev": rev}


class FrameClock(unittest.TestCase):
    def test_every_animation_shares_one_timer(self):
        motion.frame_clock().running.clear()                              # other tests leave page animations running
        owner = QtWidgets.QWidget(); a, b = motion.Tween(owner), motion.Tween(owner); seen = []
        a.start(60, motion.decelerate(1), lambda p: seen.append("a")); b.start(60, motion.decelerate(1), lambda p: seen.append("b"))
        clock = motion.frame_clock()
        self.assertTrue(a.active() and b.active()); self.assertEqual(len(clock.findChildren(QtCore.QTimer)), 1); self.assertEqual(owner.findChildren(QtCore.QTimer), [])
        wait(200)
        self.assertFalse(a.active() or b.active()); self.assertFalse(clock.timer.isActive())
        self.assertIn("a", seen); self.assertIn("b", seen)

    def test_a_deleted_widget_drops_its_animation(self):
        import shiboken6
        owner = QtWidgets.QWidget(); tw = motion.Tween(owner); seen = []
        tw.start(5000, motion.decelerate(1), lambda p: seen.append(p))
        shiboken6.delete(owner); wait(120)
        self.assertEqual(seen, []); self.assertNotIn(id(tw), motion.frame_clock().running)

    def test_the_done_callback_may_start_the_same_tween_again(self):
        owner = QtWidgets.QWidget(); tw = motion.Tween(owner); runs = []
        def again():
            runs.append(1)
            if len(runs) == 1: tw.start(30, motion.decelerate(1), lambda p: None, again)
        tw.start(30, motion.decelerate(1), lambda p: None, again); wait(250)
        self.assertEqual(len(runs), 2)


class CardsSurviveAPriceTick(unittest.TestCase):
    def test_holdings_cards_are_updated_not_rebuilt(self):
        from artitrade_pc.ui.pages import HoldingsPage
        page = HoldingsPage(); page.resize(1100, 700); page.show()
        rec = records(); set_price(rec, 90000); page.update_data(data(rec, "1")); app.processEvents()
        tile, total, split, counts, cards = page._live[("stock", "ma")]; before = total.text()
        set_price(rec, 40000); page.update_data(data(rec, "2")); app.processEvents()
        self.assertIs(page._live[("stock", "ma")][4][0], cards[0])
        self.assertNotEqual(total.text(), before); self.assertTrue(total.text().startswith("-"))
        texts = [l.text() for l in cards[0].findChildren(QtWidgets.QLabel)]
        self.assertIn(M.price(40000), texts)
        self.assertIn(T.LOSS, total.styleSheet())                                      # the colour follows the sign

    def test_a_changed_holding_still_rebuilds(self):
        from artitrade_pc.ui.pages import HoldingsPage
        page = HoldingsPage(); page.show(); rec = records(); page.update_data(data(rec, "1"))
        card = page._live[("stock", "ma")][4][0]
        rec2 = copy.deepcopy(rec); held(rec2)["qty"] += 1; page.update_data(data(rec2, "2"))
        self.assertIsNot(page._live[("stock", "ma")][4][0], card)

    def test_home_wallet_cards_are_updated_not_rebuilt(self):
        from artitrade_pc.ui.pages import HomePage
        page = HomePage(); page.resize(1100, 700); page.show()
        rec = records(); page.update_data(data(rec, "1")); app.processEvents()
        cards = list(page.wallet_flow.items); self.assertTrue(cards)
        set_price(rec, 250000); page.update_data(data(rec, "2")); app.processEvents()
        self.assertEqual([id(c) for c in page.wallet_flow.items], [id(c) for c in cards])

    def test_board_rebuild_waits_for_price_only_changes_but_not_for_a_tab_change(self):
        from artitrade_pc.ui import strategy_board_pages as SB
        page = SB.StrategyBoardPage("stock", "ma", "주식 MA"); page.resize(1100, 700); page.show()
        rec = records(); page.update_data(data(rec, "1")); app.processEvents()
        first = page.col.itemAt(0).widget()
        set_price(rec, 250000); page.update_data(data(rec, "2"))
        self.assertIs(page.col.itemAt(0).widget(), first)                              # only the price moved
        page._built_at -= SB.PRICE_REBUILD_S + 1; page.update_data(data(rec, "3"))
        self.assertIsNot(page.col.itemAt(0).widget(), first)                           # shown after the wait, even with no newer record
        second = page.col.itemAt(0).widget(); page._set_subtab("positions")
        self.assertIsNot(page.col.itemAt(0).widget(), second)                          # the owner's own click is never delayed


class ErrorScanIsSpaced(unittest.TestCase):
    def test_same_input_is_scanned_once(self):
        from artitrade_pc import live_mirror, system_errors
        m = live_mirror.LiveMirror.__new__(live_mirror.LiveMirror)
        m.get_config = lambda: {"enabled": True, "folder": str(ROOT / "tests")}
        calls = []
        real = system_errors.market_errors
        def fake(*a, **k):
            calls.append(1); raise RuntimeError("stop before any file is written")
        system_errors.market_errors = fake
        try:
            rec = records()
            m.on_hub_data(rec, {}); m.on_hub_data(rec, {}); self.assertEqual(len(calls), 1)
            m.on_hub_data(rec, {"errors": [{"message": "new"}]}); self.assertEqual(len(calls), 2)
        finally:
            system_errors.market_errors = real


if __name__ == "__main__":
    unittest.main()
