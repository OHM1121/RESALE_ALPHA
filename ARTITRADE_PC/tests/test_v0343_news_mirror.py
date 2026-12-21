"""0.3.43 (GEM news v2 P1-1): ledger_summary.json carries stock/news. Synthetic values only. Run: QT_QPA_PLATFORM=offscreen python test_v0343_news_mirror.py"""
import json
import os
import pathlib
import sys
import tempfile
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = pathlib.Path(__file__).resolve().parents[1]
ENGINE = ROOT.parent / "ARTITRADE_ANDROID" / "app" / "src" / "main" / "python"
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "tests")); sys.path.insert(0, str(ENGINE))
HOME = tempfile.TemporaryDirectory()
os.environ["ARTITRADE_PC_HOME"] = HOME.name
import demo_records  # noqa: E402
import test_v0333_news_tiers as T  # noqa: E402
from artitrade_pc.live_mirror import LiveMirror, _news_summary  # noqa: E402


class NewsMirror(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = pathlib.Path(self.tmp.name)
        hub = T.build_news_root(self.base / "ledger")
        self.rec = demo_records.build()
        self.rec.setdefault("stock", {})["news"] = hub["stock"]["news"]

    def tearDown(self):
        self.tmp.cleanup()

    def test_holdings_and_fills_are_in_the_summary(self):
        LiveMirror()._sync_live_ledger(self.base / "out", self.rec, {})
        news = json.loads((self.base / "out" / "ledger_summary.json").read_text(encoding="utf-8"))["strategies"]["stock/news"]
        self.assertEqual((news["held"], news["pending"]), (1, 2))
        pos = news["positions"][0]
        self.assertEqual((pos["code"], pos["qty"], pos["avg_entry_price"], pos["tp1_price"], pos["stop_loss_price"], pos["tp1_reached"]), ("000660", 3, 200000, 210000, 196000, False))
        self.assertIn("trailing_pct", pos["scenarios"])
        sell = [e for e in news["executions"] if e["side"] == "SELL"][0]
        self.assertEqual((sell["code"], sell["price"], sell["reason"]), ("005930", 68500, "STOP_LOSS"))
        self.assertTrue(sell["at"])

    def test_no_news_ledger_adds_nothing(self):
        self.assertIsNone(_news_summary({"stock": {}}))
        self.assertIsNone(_news_summary({}))


if __name__ == "__main__":
    unittest.main(verbosity=1)
