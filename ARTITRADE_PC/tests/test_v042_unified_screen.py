"""0.4.2: 통합전략 on the PC screens: the account card, USDT prices, the savings, the sell-only badge of the three older coin strategies and the live price overlay."""
import copy, os, pathlib, sys, unittest
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = pathlib.Path(__file__).resolve().parents[1]; sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "tests"))
import demo_records
from artitrade_pc import model as M, strategy_board_model as B, system_price as SP

class Numbers(unittest.TestCase):
    def setUp(self): self.rec = demo_records.build()
    def test_prices_follow_the_currency_of_the_row(self):
        rows = {p["perp"]: p for p in self.rec["coin"]["unified"]["ledger"]["positions"]}
        self.assertEqual(M.price_of(rows[True], 182.4), "182.4000 USDT"); self.assertTrue(M.price_of(rows[False], 182.4).endswith("원"))
        self.assertTrue(M.price_of({"rule": "BLEED", "leg_side": "SHORT", "code": "KRW-SOL"}, 2.0).endswith("USDT")); self.assertTrue(M.price_of({"code": "KRW-SOL"}, 2.0).endswith("원"))
    def test_wallet_adds_up_and_savings_are_not_counted_twice(self):
        st = M.calc_stats(self.rec, "coin", "unified"); w = M.wallet_summary(self.rec, "coin", "unified", st)
        self.assertAlmostEqual(w["equity"] + w["vault"], w["seed"] + st.total, delta=3); self.assertAlmostEqual(w["roi"], st.total / w["seed"] * 100, places=3)
        self.assertEqual(M.vault_total(self.rec), 90000 + 61200); self.assertFalse(M.finite(M.vault_of(self.rec, "coin", "ma")))
    def test_before_the_first_scan_nothing_is_invented(self):
        rec = {"coin": {"unified": {"ledger": {"unified": {"ready": False, "seed": 8000000}, "load_diagnostic": {"stage": "UNIFIED_LEDGER_NOT_READY"}}}}}
        st = M.calc_stats(rec, "coin", "unified"); w = M.wallet_summary(rec, "coin", "unified", st)
        self.assertFalse(M.finite(st.total)); self.assertFalse(M.finite(w["equity"])); self.assertFalse(M.finite(w["roi"]))
    def test_old_coin_strategies_are_marked_sell_only(self):
        self.assertEqual([t for _, t in B.dashboard_list("coin")], [t for _, t in M.dashboard_list("coin")])
        titles = dict(M.dashboard_list("coin")); self.assertEqual(titles["unified"], "통합전략")
        for s in ("swap", "panic", "ma"): self.assertTrue(titles[s].endswith("청산 전용"))
    def test_a_won_price_never_lands_on_a_perpetual(self):
        rec = copy.deepcopy(self.rec); before = [dict(p) for p in rec["coin"]["unified"]["ledger"]["positions"] if p["perp"]]
        quotes = {p["code"]: {"price": 999999.0, "at": 10 ** 13, "ts": 10 ** 13, "received_at": 10 ** 13} for p in rec["coin"]["unified"]["ledger"]["positions"]}
        out = SP.apply_price_overlay(rec, {}, {"ready": True, "coin": {"quotes": quotes}}, 10 ** 13)
        self.assertTrue(any(p["last_price"] == 999999.0 for p in out["coin"]["unified"]["ledger"]["positions"] if not p["perp"]))       # the spot rows do move
        after = [p for p in out["coin"]["unified"]["ledger"]["positions"] if p["perp"]]
        self.assertEqual([(p["last_price"], p["net_pnl"]) for p in before], [(p["last_price"], p["net_pnl"]) for p in after])

class Screen(unittest.TestCase):
    def test_board_shows_accounts_and_badge(self):
        from PySide6 import QtWidgets
        from artitrade_pc.ui import theme as T
        from artitrade_pc.ui.main_window import MainWindow
        app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([]); app.setStyleSheet(T.QSS)
        d = {"records": demo_records.build(), "snapshot": {"started": True, "errors": []}, "at": 0, "demo": True, "error": ""}
        class H:
            last = d
            class updated: connect = staticmethod(lambda f: None)
            class boot: connect = staticmethod(lambda f: None)
        w = MainWindow(H, demo=True); w.resize(1280, 800); w.show(); w.go("coin/unified"); app.processEvents()
        text = lambda key: " | ".join(x.text() for x in w.pages[key].findChildren(QtWidgets.QLabel))
        t = text("coin/unified")
        for x in ("통합 계좌 현황", "전환기", "계좌 A", "계좌 B", "저축금고", "쿨다운 D-12", "저평가 적립", "꺼짐"): self.assertIn(x, t)
        self.assertNotIn("보유분 청산 전용", t)
        w.pages["coin/unified"]._set_subtab("positions"); app.processEvents(); self.assertIn("176.9000 USDT", text("coin/unified"))
        w.go("coin/swap"); app.processEvents(); self.assertIn("보유분 청산 전용", text("coin/swap"))
        empty = {"records": {"coin": {"unified": {"ledger": {"unified": {"ready": False}, "load_diagnostic": {"stage": "UNIFIED_LEDGER_NOT_READY"}}}}, "stock": {}}, "snapshot": {}, "at": 1, "error": ""}
        w.pages["coin/unified"].update_data(empty); app.processEvents()

if __name__ == "__main__": unittest.main()
