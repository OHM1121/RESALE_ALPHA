"""시장 점수: freshness of the score plane, the signed scale, the result by the score at the buy, and the screen itself."""
import json, os, pathlib, sys, tempfile, time, unittest
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen"); os.environ.setdefault("ARTITRADE_DISABLE_BREADCRUMB", "1")
ROOT = pathlib.Path(__file__).resolve().parents[1]; sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "tests"))
import demo_records
from artitrade_pc import model as M
from artitrade_pc.ui import feature_market as R
def texts(widget):
    from PySide6 import QtWidgets
    return [l.text() for l in widget.findChildren(QtWidgets.QLabel)]

class Scores(unittest.TestCase):
    def test_market_score_plane_freshness(self):
        plane = {"schema": "ARTITRADE_MARKET_SCORE_PLANE_V005", "stock": {"score": 10, "status": "S"}, "coin": {"score": 20, "status": "C"}}; fall = {"stock": {"status": "records stock"}, "coin": {"status": "records coin"}}; now = 1_000_000_000
        st, co = R.choose_scores(plane, now - 1000, now, fall); self.assertEqual((st["status"], co["status"]), ("S", "C"))                           # fresh
        st, co = R.choose_scores(plane, now - 25000, now, fall); self.assertEqual(st["status"], "S")                                          # edge: <= 25 s is still fresh
        st, co = R.choose_scores(plane, now + 2999, now, fall); self.assertEqual(co["status"], "C")                                              # clock skew up to 3 s
        st, co = R.choose_scores(plane, now - 30000, now, fall); self.assertEqual(st["status"], "주식 시장점수 전달 지연 · 30초 전 값 · S"); self.assertEqual(co["status"], "코인 시장점수 전달 지연 · 30초 전 값 · C")
        st, co = R.choose_scores(plane, now - 700000, now, fall); self.assertEqual((st["status"], st["stale"]), ("주식 시장점수 전달 지연 · 상태 확인 중", True))
        st, co = R.choose_scores(plane, now + 3001, now, fall); self.assertTrue(st["stale"])                                                    # future beyond the skew = not trusted
        st, co = R.choose_scores(plane, 0, now, fall); self.assertTrue(st["stale"])                                                             # never written
        st, co = R.choose_scores(None, 0, now, fall); self.assertEqual((st["status"], co["status"]), ("records stock", "records coin"))        # no plane -> the records
        self.assertEqual(R.choose_scores({"schema": "OTHER"}, now, now, None), ({}, {}))
    def test_signed_score_scale(self):
        self.assertTrue(R.score_valid(-100) and R.score_valid(100) and not R.score_valid(100.1) and not R.score_valid(float("nan")))
        self.assertEqual((R.score_position(-100), R.score_position(0), R.score_position(100)), (0.0, 0.5, 1.0))
    def test_market_band_rows_use_score_at_the_buy_and_hours(self):
        trades = [{"position_id": i, "side": "SELL", "net_profit": p, "buy_amount": 1000, "buy_score": sc, "at": "2026-12-10T10:00:00+09:00"} for i, (p, sc) in enumerate(((50, 25), (-20, 25), (30, 85)))]
        import artitrade_pc.analysis as A
        rows = R.market_band_rows({"active_band": "20~39", "bands": [{"band": "20~39", "observed_seconds": 5400}, {"band": "0~19", "observed_seconds": 120}]}, A.trades(trades)); by = {r[0]: r for r in rows}
        self.assertEqual(len(rows), 10); self.assertEqual(by["20~39"][1:], (True, "+1.50% (2건)", True, "1.5시간")); self.assertEqual(by["80~100"][2:4], ("+3.00% (1건)", True)); self.assertEqual(by["0~19"][4], "0.03시간")
        self.assertEqual(by["-100~-81"][2:5], ("—", None, "0.0시간"))
    def test_market_trades_skip_virtual_shorts(self):
        rec = {"coin": {"ma": {"ledger": {"executions": [{"position_id": 1, "side": "SELL", "net_profit": 5}]}}, "sref": {"ledger": {"executions": [{"position_id": 2, "side": "SELL", "net_profit": 9}]}}}}
        self.assertEqual(len(R.market_trades(rec, "coin")), 1)

class Screens(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6 import QtWidgets
        from artitrade_pc.ui import theme as T
        cls.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([]); cls.app.setStyleSheet(T.QSS)
    def _datas(self):
        empty = {}
        return {"demo": demo_records.build(), "empty-ledger": {"coin": {"ma": {"ledger": {"positions": [], "executions": [], "load_diagnostic": {"stage": "OK"}}, "research": {}}}, "stock": {}, "market_research": {}}, "nothing": empty}
    def test_market_page_fresh_late_and_delayed_plane(self):
        from artitrade_pc.ui import feature_market as F
        plane = {"schema": "ARTITRADE_MARKET_SCORE_PLANE_V005", "stock": {"score": 12.5, "status": "주식 정상", "asof": 1797172795}, "coin": {"score": -33.0, "status": "코인 정상", "asof": 1797172795, "active_band": "-40~-21", "bands": [{"band": "-40~-21", "observed_seconds": 7200}], "factors": [{"name": "BTC 추세", "value": 30.9, "weight": .15, "impact": -38.2}]}}
        p = F.MarketFullPage(None); p.plane = plane
        p.plane_at = int(time.time() * 1000) - 1000; p._sig = None; p.refresh(); t = texts(p); self.assertIn("주식 정상", t); self.assertIn("코인 정상", t); self.assertIn("-38.2 / ±100", t); self.assertIn("기초지표 +30.90", t); self.assertIn("2.0시간", t)
        self.assertIn("시장 점수", t); self.assertIn("매수 시점 점수 구간별 평균 손익률", t)
        p.plane_at = int(time.time() * 1000) - 60000; p._sig = None; p.refresh(); self.assertTrue(any(x.startswith("주식 시장점수 전달 지연 · 6") and "초 전 값 · 주식 정상" in x for x in texts(p)))
        p.plane_at = int(time.time() * 1000) - 3_600_000; p._sig = None; p.refresh(); self.assertIn("주식 시장점수 전달 지연 · 상태 확인 중", texts(p)); self.assertIn("코인 시장점수 전달 지연 · 상태 확인 중", texts(p))
    def test_market_page_band_average_by_buy_score(self):
        from artitrade_pc.ui import feature_market as F
        rec = {"coin": {"ma": {"ledger": {"executions": [{"position_id": 1, "side": "SELL", "net_profit": 50, "buy_amount": 1000, "buy_score": 25}, {"position_id": 2, "side": "SELL", "net_profit": -20, "buy_amount": 1000, "buy_score": 25}]}}}, "market_research": {"coin": {"score": 25, "status": "관측", "active_band": "20~39"}}}
        p = F.MarketFullPage(None); p.update_data({"records": rec}); self.assertIn("+1.50% (2건)", texts(p)); self.assertIn("관측", texts(p))
    def test_install_registers_every_page_and_replaces_market(self):
        from artitrade_pc.ui.main_window import MainWindow
        from artitrade_pc.ui import features
        d = {"records": demo_records.build(), "snapshot": {"started": True, "errors": []}, "at": 0, "demo": True, "error": ""}
        class Hub:
            last = d; overlays = []
            class updated: connect = staticmethod(lambda f: None)
            class boot: connect = staticmethod(lambda f: None)
            refresh_now = staticmethod(lambda: None)
        w = MainWindow(Hub, demo=True); w.show(); self.assertNotIn("market", features.FAILED, features.FAILED.get("market"))
        w.go("market"); self.app.processEvents()
        for k in ("research", "scores", "ai"): self.assertNotIn(k, w.pages); self.assertNotIn(k, w.btns)          # owner 2027-01-02: the program collects that data, it no longer analyses it
        from artitrade_pc.ui import feature_market as F; self.assertIsInstance(w.pages["market"], F.MarketFullPage)

if __name__ == "__main__": unittest.main()
