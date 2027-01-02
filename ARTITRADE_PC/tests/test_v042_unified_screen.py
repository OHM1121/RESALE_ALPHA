"""0.4.2: 유니파이드 전략 on the PC screens: the account card, USDT prices, the savings, the sell-only badge of the three older coin strategies and the live price overlay."""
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
        titles = dict(M.dashboard_list("coin")); self.assertEqual(titles["unified"], "유니파이드 전략")
        for s in ("swap", "panic", "ma"): self.assertTrue(titles[s].endswith("청산 전용"))
    def test_a_won_price_never_lands_on_a_perpetual(self):
        rec = copy.deepcopy(self.rec); before = [dict(p) for p in rec["coin"]["unified"]["ledger"]["positions"] if p["perp"]]
        quotes = {p["code"]: {"price": 999999.0, "at": 10 ** 13, "ts": 10 ** 13, "received_at": 10 ** 13} for p in rec["coin"]["unified"]["ledger"]["positions"]}
        out = SP.apply_price_overlay(rec, {}, {"ready": True, "coin": {"quotes": quotes}}, 10 ** 13)
        self.assertTrue(any(p["last_price"] == 999999.0 for p in out["coin"]["unified"]["ledger"]["positions"] if not p["perp"]))       # the spot rows do move
        after = [p for p in out["coin"]["unified"]["ledger"]["positions"] if p["perp"]]
        self.assertEqual([(p["last_price"], p["net_pnl"]) for p in before], [(p["last_price"], p["net_pnl"]) for p in after])

class Names(unittest.TestCase):
    """Owner 2027-01-02: which strategy inside 유니파이드 전략 bought it stands beside the name; one trade = one position id."""
    def test_every_rule_of_the_engine_has_a_short_name(self):
        sys.path.insert(0, str(ROOT.parent / "ARTITRADE_ANDROID" / "app" / "src" / "main" / "python"))
        import unified_hub_v042 as HB, unified_book_v042 as BK
        self.assertEqual(set(M.UNIF_RULES), set(HB.RULES)); self.assertEqual(set(M.UNIF_RULES), set(BK.SPOT_SLEEVES + BK.PERP_SLEEVES)); self.assertEqual(len(set(M.UNIF_RULES.values())), len(M.UNIF_RULES))
        self.assertEqual(set(M.UNIF_SHORTS), set(BK.CORE_SHORTS) | {"BEAR_CORE_TOP4"}); self.assertEqual(HB.NAME, "유니파이드 전략")
    def test_the_tag(self):
        self.assertEqual(M.unif_tag({"rule": "REJ", "leg_side": "SHORT"}), "UNIF(반등실패,숏)"); self.assertEqual(M.unif_tag({"rule": "PERP_FLUSH", "leg_side": "LONG"}), "UNIF(선물급락반등,롱)"); self.assertEqual(M.unif_tag({}), "UNIF")
        self.assertEqual(M.frame_badge({"rule": "SHORT", "rule_title": "스와핑(숏)"}, "swap"), "스와핑(숏)")
    def test_cards_count_positions_not_fills(self):
        def ex(uid, side, rule="REJ", pnl=0, **k): return {"position_uid": "UNIFIED:%d" % uid, "side": side, "rule": rule, "net_profit": pnl, "position_id": k.get("pid", uid), "at": "2027-01-02T09:03:00+09:00"}
        led = {"executions": [ex(1, "BUY"), ex(1, "BUY"), ex(1, "SELL", pnl=-300, pid=7), ex(1, "SELL", pnl=500), ex(2, "BUY"), ex(2, "SELL", pnl=-50), ex(3, "BUY"), ex(4, "BUY", "BULL"), ex(4, "SELL", "BULL", 900, pid=9)],
               "positions": [{"position_uid": "UNIFIED:3", "rule": "REJ", "id": 3}, {"position_uid": "UNIFIED:4", "rule": "BULL", "id": 4}], "realized_pnl": 1050, "unrealized_pnl": 0, "load_diagnostic": {"stage": "OK"}}
        st = M.calc_stats({"coin": {"unified": {"ledger": led}}}, "coin", "unified"); by = {c["rule"]: c for c in B.unif_cards(st)}
        self.assertEqual(list(by), list(M.UNIF_RULES)); self.assertEqual((by["REJ"]["pnl"], by["REJ"]["trades"], by["REJ"]["held"], by["REJ"]["win"]), (150, 3, 1, 50.0))
        self.assertEqual((by["BULL"]["pnl"], by["BULL"]["trades"], by["BULL"]["held"]), (900, 1, 1)); self.assertFalse(M.finite(by["BULL"]["win"])); self.assertFalse(M.finite(by["LOW20"]["win"]))
        self.assertEqual(sum(c["pnl"] for c in by.values()), 1050); self.assertEqual((st.bought, st.closed, st.win), (4, 2, 50.0)); x = B.calc_ext({"coin": {"unified": {"ledger": led}}}, "coin", "unified"); self.assertEqual((x.closed, x.win), (2, 50.0)); self.assertAlmostEqual(M.position_win_rate(led["executions"]), 200 / 3)
        self.assertAlmostEqual(M.position_win_rate([{**r, "position_uid": "", "position_id": r["position_uid"]} for r in led["executions"]]), 200 / 3)

    def test_a_futures_card_shows_the_usdt_price(self):
        from artitrade_pc.ui import history_core as H
        row = lambda q, p, a: {"side": "BUY", "position_uid": "UNIFIED:4", "position_id": 4, "currency": "USDT", "qty": str(q), "price": str(p), "buy_amount": a, "market": "KRW-ETH", "strategy": "unified", "at": "2027-01-02T09:03:00+09:00"}
        rows = [H.HistoryRow(row(0.1, 1500, 200000), "unified", "UNIFIED", 1, "coin"), H.HistoryRow(row(0.3, 1700, 600000), "unified", "UNIFIED", 2, "coin")]
        g = H.group_executions(rows, rows, "coin"); self.assertEqual(len(g), 1); x = H.summarize_group(g[0], 3); self.assertAlmostEqual(x["avg_buy"], 1650.0); self.assertEqual((x["buy_amount"], H.number(x["shown_qty"]), H.number(0.09492)), (800000, "0.4", "0.0949"))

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
        for x in ("유니전략 계좌 현황", "전환기", "계좌 A", "계좌 B", "저축금고", "쿨다운 D-12", "저평가 적립", "꺼짐"): self.assertIn(x, t)
        self.assertNotIn("보유분 청산 전용", t); self.assertNotIn("통합전략", t)
        for x in M.UNIF_RULES.values(): self.assertIn(x, t)
        self.assertFalse([b.text() for b in w.pages["stock/ma"].findChildren(QtWidgets.QPushButton) if b.text() == "종가베팅"])      # the left menu is the only way between strategies
        w.pages["coin/unified"]._set_subtab("positions"); app.processEvents(); self.assertIn("176.9000 USDT", text("coin/unified")); self.assertIn("UNIF(신저가,숏)", text("coin/unified")); w.go("holdings"); app.processEvents(); self.assertIn("UNIF(신저가,숏)", text("holdings"))
        w.go("coin/swap"); app.processEvents(); self.assertIn("보유분 청산 전용", text("coin/swap"))
        empty = {"records": {"coin": {"unified": {"ledger": {"unified": {"ready": False}, "load_diagnostic": {"stage": "UNIFIED_LEDGER_NOT_READY"}}}}, "stock": {}}, "snapshot": {}, "at": 1, "error": ""}
        w.pages["coin/unified"].update_data(empty); app.processEvents()

if __name__ == "__main__": unittest.main()
