"""실전 0.0.4 (owner 2027-01-02: "find where the strategy can go wrong and repair it; find out why the error log fills up")."""
import json, unittest
from unittest import mock
from artitrade_pc import system_errors as E
from artitrade_pc.live import brokers as B, overlay as O, signals as S
from tests.test_live_edition import Base, Coin
from tests.test_live_wire import NOW, Clocked, Net

ERR = lambda name: (403, {"error": {"name": name, "message": "m"}})


class Keys(Clocked):
    """A key that reads the balance but cannot order is found before the first signal."""
    def upbit(self, *a): n = Net(*a); return B.Upbit("k", "s", session=n), n
    def bybit(self, *a): n = Net((200, {"time": int(NOW * 1000)}), *[(200, {"retCode": c, "retMsg": m, "result": r}) for c, m, r in a]); return B.Bybit("k", "s", session=n), n
    def test_upbit(self):
        keys = (200, [{"access_key": "other", "expire_at": "2027-01-06T00:00:00+09:00"}, {"access_key": "k", "expire_at": "2028-01-01T00:00:00+09:00"}])
        u, n = self.upbit(ERR("out_of_scope"), keys); self.assertEqual(u.rights(), ("업비트 API 키에 주문 권한이 없음", "")); self.assertEqual(n.calls[0][0], "POST https://api.upbit.com/v1/orders/test"); self.assertEqual(n.calls[0][1]["json"], {"market": "KRW-BTC", "side": "bid", "price": "10000", "ord_type": "price"})
        for answer in ((201, {"uuid": "x"}), (400, {"error": {"name": "insufficient_funds_bid", "message": ""}})): self.assertEqual(self.upbit(answer, keys)[0].rights(), ("", ""))
        soon = B.dt.datetime.fromtimestamp(NOW + 5 * 86400 + 60, B.dt.timezone.utc).isoformat(); self.assertIn("5일 뒤 끝남", self.upbit((201, {}), (200, [{"access_key": "k", "expire_at": soon}]))[0].rights()[1])
    def test_bybit(self):
        ok = {"readOnly": 0, "permissions": {"ContractTrade": ["Order", "Position"], "Wallet": []}, "ips": ["1.2.3.4"], "expiredAt": "2027-01-06T00:00:00Z"}
        self.assertEqual(self.bybit((0, "", ok))[0].rights(), ("", "")); self.assertIn("읽기 전용", self.bybit((0, "", {**ok, "readOnly": 1}))[0].rights()[0])
        self.assertIn("권한이 보이지 않음", self.bybit((0, "", {**ok, "permissions": {"ContractTrade": ["Order"]}}))[0].rights()[1]); self.assertIn("출금 권한", self.bybit((0, "", {**ok, "permissions": {**ok["permissions"], "Wallet": ["AccountTransfer", "Withdraw"]}}))[0].rights()[1])
        self.assertEqual(self.bybit((0, "", {**ok, "permissions": {"Derivatives": ["DerivativesTrade"]}}))[0].rights(), ("", "")); near = B.dt.datetime.fromtimestamp(NOW + 3 * 86400 + 60, B.dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"); self.assertIn("3일 뒤", self.bybit((0, "", {**ok, "ips": ["*"], "expiredAt": near}))[0].rights()[1])
    def test_hedge_mode_is_repaired_once(self):
        ok = [(0, "", {"marginMode": "ISOLATED_MARGIN"}), (0, "", {})]; bad = (10001, "position idx not match position mode", {})
        b, n = self.bybit(*ok, bad, (0, "", {}), (0, "", {"orderId": "9"})); b.rules["XRPUSDT"] = (B.D("0.1"), B.D("0.1"), B.D("0.0001")); self.assertEqual(b.buy("XRPUSDT", B.D("10"), B.D("2"), "ID", short=True), "9")
        self.assertTrue(n.calls[-2][0].endswith("/v5/position/switch-mode")); self.assertEqual(json.loads(n.calls[-2][1]["data"]), {"category": "linear", "symbol": "XRPUSDT", "mode": 0}); self.assertEqual(n.calls[-1][1]["data"], n.calls[-3][1]["data"])
        for last in ([bad, (110024, "existing position", {})], [bad, (0, "", {}), bad], [(110007, "no money", {})]):
            b, n = self.bybit(*ok, *last); b.rules["XRPUSDT"] = (B.D("0.1"), B.D("0.1"), B.D("0.0001"))
            with self.assertRaises(B.Refused): b.buy("XRPUSDT", B.D("10"), B.D("2"), "ID")


class Money(Base):
    up, waiting, INS = Coin.up, Coin.waiting, Coin.INS
    def logs(self): return " / ".join(r["text"] for r in self.x.q("SELECT text FROM log"))
    def test_a_key_without_the_right_to_order_buys_nothing_and_is_told(self):
        asked = []; self.u.rights = lambda: asked.append(1) or ("업비트 API 키에 주문 권한이 없음", ""); self.u.key = "a"; self.u.px["KRW-BTC"] = 1e8; self.go(61); self.up(1, "BULL", "KRW-BTC", 1e8, 320000); self.go(); self.go(61, 3)
        self.assertEqual((self.u.sent, len(asked)), ([], 1)); self.assertIn("주문 권한이 없음", self.logs()); self.assertFalse(self.x.view["links"]["coin"][1]); self.assertIn("권한", self.x.view["links"]["coin"][2])
        self.u.rights = lambda: ("", "곧 끝남"); self.u.key = "b"; self.go(301); self.assertTrue(self.x.view["links"]["coin"][1]); self.assertIn("곧 끝남", self.logs())
    def test_an_unanswered_question_about_the_key_holds_nothing_back(self):
        def no(): raise B.Unclear("Timeout")
        self.u.rights = no; self.u.px["KRW-BTC"] = 1e8; self.up(1, "BULL", "KRW-BTC", 1e8, 320000); self.go(); self.assertEqual(len(self.u.sent), 1)
    def test_a_moment_without_an_answer_does_not_cost_the_day(self):
        self.u.px.update({"KRW-BTC": 1e8, "KRW-ETH": 5e6}); self.u.mode = "DOWN"; self.up(1, "BULL", "KRW-BTC", 1e8, 320000); self.go(2, 20); self.assertEqual(self.u.sent, []); self.u.mode = "OK"; self.go(2, 6); self.assertEqual(list(self.held()), ["unified:1"]); self.go(6, 10); self.assertEqual(len(self.u.sent), 1)
    def test_nor_an_order_of_the_same_minute_whose_answer_is_missing(self):
        self.u.px.update({"KRW-BTC": 1e8, "KRW-ETH": 5e6}); self.u.mode = "LOST_NOT_PLACED"; self.up(1, "BULL", "KRW-BTC", 1e8, 320000); self.go(); self.u.mode = "OK"; self.up(2, "BULL", "KRW-ETH", 5e6, 320000); self.go(); self.assertEqual(len(self.u.sent), 1); self.go(6, 10); self.assertEqual(list(self.held()), ["unified:2"])
    def test_but_not_for_ever(self):
        p = mock.patch.object(S, "still_open", lambda root: {"unified:1": ("unified", "1", "KRW-BTC", "1", "coin")}); p.start(); self.addCleanup(p.stop)      # the made-up stock ledgers here have no such list
        dropped = []; self.x.drop = lambda *a: dropped.append(a[:2]); self.u.px.update({"KRW-BTC": 1e8, "KRW-ETH": 5e6}); self.up(5, "BULL", "KRW-ETH", 5e6, 320000); self.go(); self.go(); self.u.mode = "DOWN"; self.up(1, "BULL", "KRW-BTC", 1e8, 320000); self.go(20, 40); self.assertEqual(dropped, []); self.go(20, 10); self.u.mode = "OK"; self.go(20, 10)
        self.assertEqual(len(self.u.sent), 1); self.assertIn("SKIP", self.verdicts()); self.assertEqual(dropped[0], ("unified", "1"))
    def test_what_the_strategy_sold_meanwhile_is_not_bought(self):
        self.u.mode = "DOWN"; self.u.px["KRW-BTC"] = 1e8; self.up(1, "BULL", "KRW-BTC", 1e8, 320000); self.go(); self.led["unified"].execute("UPDATE u_positions SET exit_at=?,exit_price=1e8,exit_kind='TP'", (self.t,)); self.go(); self.u.mode = "OK"; self.go(6, 5); self.assertEqual((self.u.sent, self.held()), ([], {}))
    def test_waiting_purchases_leave_with_the_program_and_come_back(self):
        self.u.px["KRW-XRP"] = 900; self.waiting((7, "KRW-XRP", 0, 800.0)); self.go(); self.assertEqual(len(self.u.sent), 1); self.x.withdraw_waiting(); self.assertEqual(self.u.cancelled, ["1"]); self.assertEqual(self.x.q("SELECT state FROM orders")[0][0], "NOT_PLACED")
        self.x.cx.close(); self.x = self.make(); self.go(); self.assertEqual(len(self.u.sent), 2); self.u.touch("2"); self.go(); self.assertEqual(list(self.held()), ["unified:7"])
    def test_one_that_was_filled_just_before_is_kept(self):
        self.u.px["KRW-XRP"] = 900; self.waiting((7, "KRW-XRP", 0, 800.0)); self.go(); self.u.touch("1"); self.x.withdraw_waiting(); self.assertEqual(list(self.held()), ["unified:7"])
    def test_cut_off_while_withdrawing(self):
        self.u.px["KRW-XRP"] = 900; self.waiting((7, "KRW-XRP", 0, 800.0)); self.go(); show = self.u.filled; self.u.filled = mock.Mock(side_effect=B.Unclear("x")); self.x.withdraw_waiting(); self.u.filled = show; self.x.cx.close(); self.x = self.make(); self.go(); self.go(61, 2); self.assertEqual(len(self.u.sent), 2)
    def test_what_bybit_answered_is_on_the_error_screen(self):
        self.x.say("perp", "바이비트 거절"); self.x.view = self.x.snapshot(); r = O.apply({"coin": {}, "stock": {}}, self.x); rows = E.market_errors(r, {}, "coin", []); self.assertEqual([x["message"] for x in rows], ["바이비트 거절"]); self.assertEqual(E.market_errors(r, {}, "stock", []), [])
    def test_routine_lines_are_no_errors(self):
        for s, t in (("UPBIT_TOP35_CHANGE", "진입"), ("LEDGER_REPAIR_PASS_V0850", "checked 0, repaired 0, skipped 0"), ("COIN_LEDGER_REPAIR_PASS_V0840", "repaired 0, x")): self.assertTrue(E.is_notice({"stage": s, "message": t}))
        for s, t in (("LEDGER_REPAIR_PASS_V0850", "checked 3, repaired 2"), ("LINK_STATE_V0760", "LINK_DOWN cause=upbit"), ("실주문", "거절")): self.assertFalse(E.is_notice({"stage": s, "message": t}))


if __name__ == "__main__": unittest.main()
