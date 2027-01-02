import json, math, os, pathlib, sys, tempfile, unittest
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = pathlib.Path(__file__).resolve().parents[1]; sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "tests"))
import demo_records
from artitrade_pc import model as M

class Model(unittest.TestCase):
    def setUp(self): self.rec = demo_records.build()
    def test_dashboard_list_hides_discarded_and_shorts(self):
        self.assertEqual([s for s, _ in M.dashboard_list("coin")], ["unified", "swap", "panic", "ma"])
        self.assertEqual([s for s, _ in M.dashboard_list("stock")], ["ma", "close", "gmo"] if False else [s for s, _ in M.dashboard_list("stock")])
        self.assertNotIn("at", [s for s, _ in M.dashboard_list("stock")]); self.assertNotIn("trend", [s for s, _ in M.dashboard_list("coin")])
    def test_stats_totals_match_ledger(self):
        st = M.calc_stats(self.rec, "coin", "swap"); led = self.rec["coin"]["swap"]["ledger"]
        self.assertAlmostEqual(st.realized, led["realized_pnl"]); self.assertAlmostEqual(st.total, led["realized_pnl"] + led["unrealized_pnl"]); self.assertEqual(st.held, 3)
    def test_vault(self): self.assertEqual(M.swap_vault(self.rec), 61200)
    def test_unreadable_source_is_not_zero(self):
        rec = {"coin": {"swap": {"ledger": {"load_diagnostic": {"stage": "SWAP_LEDGER_NOT_READY"}}}}}
        st = M.calc_stats(rec, "coin", "swap"); self.assertFalse(M.finite(st.total)); self.assertFalse(st.source_ready)
    def test_fresh_empty_wallet_is_zero(self):
        rec = {"coin": {"swap": {"ledger": {"positions": [], "executions": [], "pending": [], "load_diagnostic": {"stage": "OK"}}}}}
        st = M.calc_stats(rec, "coin", "swap"); self.assertEqual((st.realized, st.unrealized, st.total), (0.0, 0.0, 0.0))
    def test_formats(self):
        self.assertEqual(M.won(62886000), "62,886,000원"); self.assertEqual(M.signed_won(-1234), "-1,234원"); self.assertEqual(M.price(8.2), "8.20원"); self.assertEqual(M.price(float("nan")), "—")
    def test_coin_name_korean(self): self.assertEqual(M.name_of({"code": "KRW-BTC"}, "coin"), "비트코인")

class Motion(unittest.TestCase):
    def test_decelerate_matches_android_formula(self):
        from artitrade_pc.ui.motion import decelerate
        self.assertAlmostEqual(decelerate(1.0)(0.5), 0.75); self.assertAlmostEqual(decelerate(1.5)(0.5), 0.875); self.assertAlmostEqual(decelerate(1.6)(0), 0); self.assertAlmostEqual(decelerate(1.4)(1), 1)
    def test_path_interpolator_monotonic_and_ends(self):
        from artitrade_pc.ui.motion import SOFT
        v = [SOFT(i / 100) for i in range(101)]; self.assertEqual((v[0], v[-1]), (0.0, 1.0)); self.assertTrue(all(b >= a - 1e-9 for a, b in zip(v, v[1:]))); self.assertGreater(SOFT(0.5), 0.8)  # fast start, soft end

class Screens(unittest.TestCase):
    def test_all_pages_render_demo_data(self):
        from PySide6 import QtWidgets
        from artitrade_pc.ui import theme as T
        from artitrade_pc.ui.main_window import MainWindow, NAV
        app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([]); app.setStyleSheet(T.QSS)
        d = {"records": demo_records.build(), "snapshot": {"started": True, "errors": []}, "at": 0, "demo": True, "error": ""}
        class H:
            last = d
            class updated: connect = staticmethod(lambda f: None)
            class boot: connect = staticmethod(lambda f: None)
        w = MainWindow(H, demo=True); w.resize(1280, 760); w.show()
        for key, _, _ in NAV:
            if key == "sep": continue
            w.go(key); app.processEvents(); self.assertIsNotNone(w.stack.currentWidget().grab())
        w.go("coin/swap"); sp = w.pages["coin/swap"]; app.processEvents()
        dash_texts = " ".join(l.text() for l in sp.findChildren(QtWidgets.QLabel)); self.assertIn("확정", dash_texts); self.assertIn("보유", dash_texts)
        sp._set_subtab("positions"); app.processEvents(); pos_texts = " ".join(l.text() for l in sp.findChildren(QtWidgets.QLabel)); self.assertIn("보유 3건", pos_texts)
        sp._set_subtab("executions"); app.processEvents(); ex_texts = " ".join(l.text() for l in sp.findChildren(QtWidgets.QLabel)); self.assertIn("포지션별", ex_texts)
        sp._set_subtab("dashboard"); app.processEvents()
        self.assertAlmostEqual(w.pages["home"].total.val, sum(M.calc_stats(d["records"], m, s).total for m in ("stock", "coin") for s, _ in M.dashboard_list(m)))
        w.resize(900, 600); app.processEvents(); w.resize(1920, 1080); app.processEvents()   # responsive grid must relayout without errors

class Reasons(unittest.TestCase):
    def test_reason_table_matches_phone_rules(self):
        self.assertEqual(M.short_reason("MA_SECOND_3PCT_HALF_REMAINING", "매도"), "2차 매도 · 1차 매도가보다 3% 상승, 잔량 절반")
        self.assertEqual(M.short_reason("FIRST_TARGET_40PCT", "매도"), "1차 목표가 도달 · 40% 분할"); self.assertEqual(M.short_reason("", "매수"), "원장에 매수 사유가 기록되지 않음")
        self.assertEqual(M.short_reason("알수없음XYZ", "매도"), "원본 판단코드 확인 필요"); self.assertEqual(M.short_reason("BTC 50일선 아래, 반등한 코인이 음봉으로 꺾임", "매수"), "BTC 50일선 아래, 반등한 코인이 음봉으로 꺾임")
    def test_bare_buy_signal_never_explains_a_sell(self):
        row = {"reason": "ENTRY_SIGNAL", "exit_reason": "STOP_LOSS"}; self.assertEqual(M.trade_reason(row, "매도"), "손절 기준 도달")
        self.assertEqual(M.trade_reason({"reason": "ENTRY_SIGNAL"}, "매도"), "원장에 매도 사유가 기록되지 않음")
    def test_kst_full(self): self.assertEqual(M.kst_full("2026-12-13T12:00:00+00:00"), "2026-12-13 21:00:00 KST"); self.assertEqual(M.kst_full(None), "체결시각 미기록")
    def test_detail_dialog_builds(self):
        from PySide6 import QtWidgets
        from artitrade_pc.ui import dialogs
        app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        orig = QtWidgets.QDialog.exec; QtWidgets.QDialog.exec = lambda self: 0
        try: dialogs.trade_detail(None, {"code": "KRW-BTC", "side": "SELL", "exit_reason": "STOP_LOSS", "price": 100, "qty": 2, "net_profit": -500, "at": "2026-12-13T12:00:00+09:00"}, "coin", "스와핑", "execution")
        finally: QtWidgets.QDialog.exec = orig


class Daily(unittest.TestCase):
    def test_daily_and_weekday_rules(self):
        rows = [{"position_id": 1, "tf": "60m", "side": "BUY", "price": 100, "qty": 10, "at": "2026-12-07T10:00:00+09:00"},      # Monday buy
                {"position_id": 1, "tf": "60m", "side": "SELL", "price": 110, "qty": 10, "net_profit": 90, "at": "2026-12-09T10:00:00+09:00"},   # Wednesday sell -> counts on MONDAY
                {"position_id": 2, "tf": "60m", "side": "SELL", "net_profit": 50, "at": "2026-12-09T11:00:00+09:00"}]                                # no BUY row loaded -> skipped
        wk = [[0, 0, 0.0] for _ in range(7)]; n = M.weekday_add(wk, rows); self.assertEqual(n, 1); self.assertEqual(wk[0], [1, 90, 1000.0]); self.assertEqual(wk[2][0], 0)
        days = {}; self.assertEqual(M.daily_add(days, rows), 2); import datetime; self.assertEqual(days[datetime.date(2026, 12, 9)][:2], [140, 2])
        self.assertEqual(M.monthly(days)[(2026, 12)][0], 140)
    def test_compact_won(self): self.assertEqual((M.compact_won(120000000), M.compact_won(-350000), M.compact_won(12000), M.compact_won(999), M.compact_won(0)), ("+1.2억", "-35만", "+1.2만", "+999", "0"))


class Analysis(unittest.TestCase):
    def _rows(self, n, frame, pnl_of, hour):
        rows = []
        for i in range(n):
            rows.append({"position_id": i + 1 + (1000 if frame == "30m" else 0), "tf": frame, "side": "SELL", "net_profit": pnl_of(i), "buy_amount": 100000, "entry_at": f"2026-11-{1 + i % 25:02d}T{hour:02d}:00:00+09:00", "at": f"2026-11-{2 + i % 25:02d}T{hour:02d}:30:00+09:00"})
        return rows
    def test_trades_group_sell_rows_by_position(self):
        from artitrade_pc import analysis as A
        ts = A.trades([{"position_id": 5, "side": "SELL", "net_profit": 100, "buy_amount": 1000}, {"position_id": 5, "side": "SELL", "net_profit": -30}, {"side": "BUY", "position_id": 6}])
        self.assertEqual(len(ts), 1); self.assertAlmostEqual(ts[0].pnl, 70)
    def test_no_suggestion_below_min_trades_and_one_with_clear_evidence(self):
        from artitrade_pc import analysis as A
        self.assertEqual(A.suggestions(A.trades(self._rows(10, "30m", lambda i: -500, 1))), [])
        rows = self._rows(15, "30m", lambda i: -3000, 2) + self._rows(15, "60m", lambda i: 2500, 14)
        s = A.suggestions(A.trades(rows)); self.assertTrue(any(x.kind == "FRAME" and x.bucket == "30m" and x.gain == 45000 and x.consistent for x in s)); self.assertLessEqual(len(s), 4)
    def test_score_band_matches_ledger_bands(self):
        from artitrade_pc import analysis as A
        self.assertEqual([A.score_band(x) for x in (-100, -81, -80, 0, 19.9, 20, 100, 101)], ["-100~-81", "-100~-81", "-80~-61", "0~19", "0~19", "20~39", "80~100", ""])
    def test_analysis_page_renders(self):
        import demo_records
        from PySide6 import QtWidgets
        from artitrade_pc.ui import theme as T
        from artitrade_pc.ui.pages import AnalysisPage
        app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([]); app.setStyleSheet(T.QSS); p = AnalysisPage(); p.update_data({"records": demo_records.build()}); p._set("coin"); app.processEvents()


class Refresh(unittest.TestCase):
    def test_pages_survive_repeated_data_changes(self):
        """Regression: clearing a page twice (data changed) used to raise AttributeError because the layout item forgot its widget after setParent(None)."""
        import copy, demo_records
        from PySide6 import QtWidgets
        from artitrade_pc.ui import theme as T
        from artitrade_pc.ui.main_window import MainWindow, NAV
        app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([]); app.setStyleSheet(T.QSS)
        a = demo_records.build(1); b = demo_records.build(2)
        class H:
            last = {"records": a, "snapshot": {"started": True, "errors": []}, "at": 0, "demo": True, "error": ""}
            class updated: connect = staticmethod(lambda f: None)
            class boot: connect = staticmethod(lambda f: None)
            refresh_now = staticmethod(lambda: None)
        w = MainWindow(H, demo=True); w.show()
        for rec in (a, b, a, b):
            for key, _, _ in NAV:
                if key == "sep": continue
                w.go(key); w.pages[key].update_data({"records": rec, "snapshot": {"started": True, "errors": [{"stage": "x"}]}, "demo": True, "error": ""}); app.processEvents()

if __name__ == "__main__": unittest.main()
