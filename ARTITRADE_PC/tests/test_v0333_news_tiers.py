"""0.3.33: 뉴스매매 > 데일리 / 주간 / 월간 on the four screens (dashboard, holdings, buy-wait, fill history). Run: QT_QPA_PLATFORM=offscreen python test_v0333_news_tiers.py"""
import datetime as dt
import os
import pathlib
import sys
import tempfile
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = pathlib.Path(__file__).resolve().parents[1]
ENGINE = ROOT.parent / "ARTITRADE_ANDROID" / "app" / "src" / "main" / "python"
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "tests")); sys.path.insert(0, str(ENGINE))
import demo_records  # noqa: E402
import news_directive_loader as L  # noqa: E402
import news_execution_bridge as B  # noqa: E402
from artitrade_pc import model as M  # noqa: E402
from artitrade_pc import news_view as NV  # noqa: E402

KST = dt.timezone(dt.timedelta(hours=9))
CLEAN = {"halted": False, "administrative": False, "warning": "", "etf": False}


def at(h, m, s=0):
    return dt.datetime(2026, 12, 18, h, m, s, tzinfo=KST)


def build_news_root(root):
    """3 tiers: DAILY 005930 bought and stopped out (closed), WEEKLY 000660 held, MONTHLY 035420 waiting (09:05 -> 09:10 rule), DAILY 051910 waiting."""
    br = B.NewsBridge(root)

    def d(tier, seq, orders):
        lab = {"DAILY": "데일리", "WEEKLY": "주간", "MONTHLY": "월간"}[tier]
        return L.validate({"date": "2026-12-18", "tier": tier, "decision": "TRADE", "orders": orders}, f"20261218_{seq:03d}_FROM-GEM_TO-AG_PENDING_{lab}_뉴스매매_지시서.json")

    def o(code, name, lp, qty=10):
        return {"code": code, "name": name, "limit_price": lp, "qty": qty, "stop_loss_pct": 2.0, "prev_close": lp - 1000}
    br.enqueue(d("DAILY", 1, [o("005930", "삼성전자", 70000)]), at(8, 30))
    br.enqueue(d("WEEKLY", 2, [o("000660", "SK하이닉스", 200000, 3)]), at(8, 30))
    quotes = {"005930": {"ask1": 70000, "ask1_qty": 999, "prev_close": 69000, "stamp": at(10, 0), "trading_value": 10**12}, "000660": {"ask1": 200000, "ask1_qty": 999, "prev_close": 199000, "stamp": at(10, 0), "trading_value": 10**12}}
    br.process_queue(at(10, 0), quotes, {"005930": CLEAN, "000660": CLEAN})
    br.on_tick("005930", 68500, at(10, 30), bid1=68500)                      # stop loss: DAILY closed
    br.on_tick("000660", 203000, at(10, 31))                                  # WEEKLY marked up
    br.enqueue(d("MONTHLY", 3, [o("035420", "NAVER", 100000)]), at(10, 32))
    br.enqueue(d("DAILY", 4, [o("051910", "LG화학", 50000, 5)]), at(10, 32))
    br.process_queue(at(10, 33), {}, {})                                      # no book -> both keep waiting with a reason
    br.close()
    return B.add_to_hub({}, root)


class Pure(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.hub = build_news_root(pathlib.Path(self.tmp.name))
        self.rec = demo_records.build()
        self.rec.setdefault("stock", {})["news"] = self.hub["stock"]["news"]

    def tearDown(self):
        self.tmp.cleanup()

    def test_present_only_with_a_readable_ledger(self):
        self.assertTrue(NV.news_present(self.rec))
        self.assertFalse(NV.news_present(demo_records.build()))
        self.assertFalse(NV.news_present({"stock": {"news": {"ledger": {"load_diagnostic": {"stage": "NEWS_LEDGER_ERROR"}}}}}))

    def test_dashboard_list_adds_news_only_with_rec(self):
        self.assertNotIn("news", [s for s, _ in M.dashboard_list("stock")])
        self.assertNotIn("news", [s for s, _ in M.dashboard_list("stock", demo_records.build())])
        self.assertIn(("news", "뉴스매매"), M.dashboard_list("stock", self.rec))
        self.assertNotIn("news", [s for s, _ in M.dashboard_list("coin", self.rec)])

    def test_stats_of_the_news_wallet(self):
        st = M.calc_stats(self.rec, "stock", "news")
        self.assertTrue(st.source_ready)
        self.assertEqual((st.held, st.closed, len(st.pending)), (1, 1, 2))
        self.assertLess(st.realized, 0)                                       # the stop loss
        self.assertGreater(st.unrealized, 0)                                  # WEEKLY marked up
        self.assertAlmostEqual(st.total, st.realized + st.unrealized)

    def test_tier_filter_on_rows(self):
        st = M.calc_stats(self.rec, "stock", "news")
        daily = M.news_filtered(st, "DAILY")
        weekly = M.news_filtered(st, "WEEKLY")
        monthly = M.news_filtered(st, "MONTHLY")
        self.assertEqual((daily.held, len(daily.pending), daily.closed), (0, 1, 1))
        self.assertEqual((weekly.held, len(weekly.pending), weekly.closed), (1, 0, 0))
        self.assertEqual((monthly.held, len(monthly.pending), monthly.closed), (0, 1, 0))
        self.assertTrue(all(r["news_tier"] == "DAILY" for r in daily.executions))
        self.assertAlmostEqual(daily.realized + weekly.realized + monthly.realized, st.realized)
        self.assertAlmostEqual(daily.unrealized + weekly.unrealized + monthly.unrealized, st.unrealized)
        self.assertIs(M.news_filtered(st, "all"), st)
        self.assertEqual(len(M.news_filtered(st, "news").executions), len(st.executions))

    def test_other_strategies_never_match_a_news_filter(self):
        row = {"code": "005930", "strategy": "gmo"}
        for f in ("news", "DAILY", "WEEKLY", "MONTHLY"):
            self.assertFalse(NV.matches(row, f))
        self.assertTrue(NV.matches(row, "all"))

    def test_summary_per_tier(self):
        s = NV.tier_summary(self.rec)
        by = {x["tier"]: x for x in s["tiers"]}
        self.assertEqual((by["DAILY"]["pending"], by["DAILY"]["closed"], by["WEEKLY"]["held"], by["MONTHLY"]["pending"]), (1, 1, 1, 1))
        self.assertEqual((s["slots_used"], s["slots_max"], s["seed"]), (3, 5, 2_000_000))
        w = NV.tier_summary(self.rec, "WEEKLY")
        self.assertEqual([x["tier"] for x in w["shown"]], ["WEEKLY"])
        self.assertAlmostEqual(w["total"]["unrealized"], by["WEEKLY"]["unrealized"])

    def test_texts_are_korean(self):
        self.assertIn("09:10", NV.explain_reason("BEFORE_0910_OPENING_NOISE"))
        self.assertEqual(NV.explain_reason("STOP_LOSS"), "손절")
        self.assertIn("갭상승", NV.explain_reason("GAP_UP_OVER_LIMIT"))
        self.assertEqual(NV.explain_reason("SOMETHING_NEW"), "SOMETHING_NEW")
        row = M.calc_stats(self.rec, "stock", "news").pending[0]
        self.assertNotIn("NO_QUOTE", M.wait_reason(row))
        sell = next(r for r in M.calc_stats(self.rec, "stock", "news").executions if r["side"] == "SELL")
        self.assertIn("매도 근거: 손절", M.trade_reason(sell, "매도"))

    def test_basis_and_post_sale_high_reach_the_screens(self):
        from artitrade_pc.ui import history_core as H
        rows = M.calc_stats(self.rec, "stock", "news").executions
        buy = next(r for r in rows if r["side"] == "BUY")
        sell = next(r for r in rows if r["side"] == "SELL")
        for text in ("매수 근거", "원"):
            self.assertIn(text, H.trade_reason_of(buy, "매수"))
            self.assertIn(text, M.trade_reason(buy, "매수"))
        self.assertIn("매도 근거: 손절", H.trade_reason_of(sell, "매도"))
        e = H.news_evidence({**sell, "post_sale_peak": 72000, "post_sale_state": "추적 중", "post_sale_peak_pct_from_buy": 2.857}, None)
        self.assertEqual((e["post_sale_peak"], e["post_sale_state"]), (72000, "추적 중"))
        self.assertEqual(H.news_evidence({"strategy": "gmo", "post_sale_peak": 1}, {"x": 1}), {"x": 1})

    def test_read_now_button_writes_the_request_the_engine_consumes(self):
        import os, tempfile
        from pathlib import Path
        from PySide6 import QtWidgets
        from artitrade_pc import paths, news_view as NV
        from artitrade_pc.ui.news_tier_bar import TierFilterBar
        app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        old = os.environ.get("ARTITRADE_PC_HOME")
        with tempfile.TemporaryDirectory() as d:
            os.environ["ARTITRADE_PC_HOME"] = d
            try:
                bar = TierFilterBar()
                bar.set_present(True, NV.last_read_text({"stock": {"news": {"ledger": {"news": {"last_read": {"at": "2026-12-21T12:05:00+09:00", "new": 1}}}}}}))
                self.assertEqual(bar.info.text(), "마지막 읽기 12:05 · 새 지시서 1건")
                bar.read_btn.click()
                self.assertTrue((paths.ledger_dir() / "stock" / "news" / "rescan.request").is_file())
                self.assertFalse(bar.read_btn.isEnabled())
                self.assertEqual(Path(paths.data_root()), Path(d))
                bar.deleteLater()
            finally:
                if old is None: os.environ.pop("ARTITRADE_PC_HOME", None)
                else: os.environ["ARTITRADE_PC_HOME"] = old

    def test_existing_strategies_unchanged(self):
        base = demo_records.build()
        for m in ("stock", "coin"):
            for s, _ in M.dashboard_list(m):
                a, b = M.calc_stats(base, m, s), M.calc_stats(self.rec, m, s)
                self.assertEqual((a.held, a.closed, len(a.pending)), (b.held, b.closed, len(b.pending)))


class Screens(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6 import QtWidgets
        from artitrade_pc.ui import theme as T
        from artitrade_pc.ui.main_window import MainWindow
        cls.QtWidgets = QtWidgets
        cls.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        cls.app.setStyleSheet(T.QSS)
        cls.tmp = tempfile.TemporaryDirectory()
        hub = build_news_root(pathlib.Path(cls.tmp.name))
        cls.rec = demo_records.build()
        cls.rec.setdefault("stock", {})["news"] = hub["stock"]["news"]
        cls.d = {"records": cls.rec, "snapshot": {"started": True, "errors": []}, "at": 0, "demo": True, "error": ""}

        class H:
            last = cls.d

            class updated:
                connect = staticmethod(lambda f: None)

            class boot:
                connect = staticmethod(lambda f: None)
        cls.w = MainWindow(H, demo=True)
        cls.w.resize(1400, 900)
        cls.w.show()

    @classmethod
    def tearDownClass(cls):
        cls.w.close()
        cls.tmp.cleanup()

    def texts(self, page):
        self.app.processEvents()
        return " ".join(l.text() for l in page.findChildren(self.QtWidgets.QLabel))

    def test_dashboard_shows_the_three_tiers_and_filters(self):
        pg = self.w.pages["home"]
        pg.update_data(self.d)
        t = self.texts(pg)
        for k in ("뉴스매매 > 데일리", "뉴스매매 > 주간", "뉴스매매 > 월간", "슬롯 3/5", "2,000,000원", "PAPER"):
            self.assertIn(k, t)
        self.assertTrue(pg.news_bar.isVisibleTo(pg))
        pg.news_bar.set_value("WEEKLY")
        t = self.texts(pg)
        self.assertIn("뉴스매매 > 주간", t)
        self.assertNotIn("뉴스매매 > 데일리  ", t)
        self.assertEqual(pg.news_rows.count(), 1)
        pg.news_bar.set_value("all")
        self.assertEqual(pg.news_rows.count(), 3)

    def test_dashboard_without_news_is_unchanged(self):
        pg = self.w.pages["home"]
        pg.update_data({**self.d, "records": demo_records.build()})
        self.assertFalse(pg.news_box.isVisibleTo(pg))
        self.assertFalse(pg.news_bar.isVisibleTo(pg))
        pg.update_data(self.d)

    def test_holdings_filter(self):
        pg = self.w.pages["holdings"]
        pg.bar.set_value("all", emit=False)
        pg._last_key = None
        pg.update_data(self.d)
        self.assertIn("뉴스매매 > 주간", self.texts(pg))
        pg.bar.set_value("DAILY")
        t = self.texts(pg)
        self.assertNotIn("뉴스매매 > 주간", t)
        self.assertIn("보유 중인 종목이 없습니다", t)                              # DAILY holds nothing (stopped out)
        pg.bar.set_value("WEEKLY")
        t = self.texts(pg)
        self.assertIn("뉴스매매 > 주간", t)
        self.assertIn("SK하이닉스", t)
        pg.bar.set_value("news")
        self.assertIn("SK하이닉스", self.texts(pg))
        pg.bar.set_value("all")

    def test_waiting_filter_and_reason(self):
        pg = self.w.pages["waiting"]
        pg.update_data(self.d)
        t = self.texts(pg)
        self.assertIn("뉴스매매 > 월간", t)
        self.assertIn("뉴스매매 > 데일리", t)
        self.assertIn("호가 수신 대기", t)                                         # R30: the reason is written in Korean
        pg.bar.set_value("MONTHLY")
        t = self.texts(pg)
        self.assertIn("NAVER", t)
        self.assertNotIn("LG화학", t)
        pg.bar.set_value("DAILY")
        t = self.texts(pg)
        self.assertIn("LG화학", t)
        self.assertNotIn("NAVER", t)
        pg.bar.set_value("all")

    def history(self, kind):
        pg = self.w.history_pages[kind]
        pg.mcombo.setCurrentIndex(1)                                          # stock (emits -> _market_changed)
        pg._last_rec_id = None
        pg.update_data(self.d)
        return pg

    def pick(self, pg, strategy, flt):
        pg.strategy = strategy
        pg._fill_strategies()
        pg.filters["stock"] = flt
        pg._reset()
        pg.render()
        self.app.processEvents()
        return " ".join(l.text() for l in pg.findChildren(self.QtWidgets.QLabel))

    def test_history_strategy_list_and_tier_filters(self):
        pg = self.history("pending")
        self.assertGreaterEqual(pg.scombo.findData("news"), 0)
        t = self.pick(pg, "news", "current")
        self.assertIn("NAVER", t)
        self.assertIn("뉴스매매 > 월간", t)
        self.assertIn("호가 수신 대기", t)
        t = self.pick(pg, "news", "MONTHLY")
        self.assertIn("NAVER", t)
        self.assertNotIn("LG화학", t)
        t = self.pick(pg, "news", "DAILY")
        self.assertIn("LG화학", t)
        self.assertNotIn("NAVER", t)
        t = self.pick(pg, "news", "WEEKLY")
        self.assertNotIn("NAVER", t)
        self.assertNotIn("LG화학", t)
        pg.filters["stock"] = "current"

    def test_history_positions_and_executions(self):
        pg = self.history("positions")
        t = self.pick(pg, "news", "WEEKLY")
        self.assertIn("SK하이닉스", t)
        self.assertIn("뉴스매매 > 주간", t)
        t = self.pick(pg, "news", "DAILY")
        self.assertNotIn("SK하이닉스", t)
        ex = self.history("executions")
        t = self.pick(ex, "news", "DAILY")
        self.assertIn("뉴스매매 > 데일리", t)
        self.assertIn("삼성전자", t)
        t = self.pick(ex, "news", "WEEKLY")
        self.assertNotIn("삼성전자", t)
        t = self.pick(ex, "stock_all_placeholder" if False else "news", "news")
        self.assertIn("삼성전자", t)
        ex.filters["stock"] = "current"

    def test_all_strategies_bucket_carries_the_tag(self):
        from artitrade_pc.ui import history_core as H
        b = H.prepare_histories(self.rec)
        keys = [k for k in b if k.startswith("stock/news/")]
        self.assertIn("stock/news/executions/DAILY", keys)
        self.assertIn("stock/news/pending/MONTHLY", keys)
        self.assertIn("stock/news/positions/WEEKLY", keys)
        allk = b["stock/all/executions/all"]
        self.assertTrue(any(x.source == "news" for x in allk))
        self.assertEqual(H.strategy_tag("news", "WEEKLY"), "뉴스매매 > 주간")
        self.assertEqual(H.history_key("stock", "news", "pending", "DAILY"), "stock/news/pending/DAILY")
        self.assertEqual(H.history_key("stock", "gmo", "pending", "news"), "stock/news/pending/all")

    def test_no_news_ledger_no_news_choice(self):
        pg = self.history("pending")
        pg._last_rec_id = None
        pg.update_data({**self.d, "records": demo_records.build()})
        self.assertLess(pg.scombo.findData("news"), 0)
        pg.filters["stock"] = "DAILY"
        self.assertEqual(pg.active_filter(), "current")
        pg.filters["stock"] = "current"
        pg._last_rec_id = None
        pg.update_data(self.d)

    def test_every_page_still_renders(self):
        from artitrade_pc.ui.main_window import NAV
        for key, _, _ in NAV:
            if key == "sep":
                continue
            self.w.go(key)
            self.app.processEvents()
            self.assertIsNotNone(self.w.stack.currentWidget().grab())


if __name__ == "__main__":
    unittest.main(verbosity=1)
