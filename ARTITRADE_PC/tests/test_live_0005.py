"""실전 0.0.5 (owner 2027-01-02: "check again that the real trading process has no fault, in detail"): what a replay of 196 real days and a second reading found."""
import unittest
from artitrade_pc.live import brokers as B, overlay as O
from tests.test_live_0004 import Money as Before


class Money(Before):
    def refuse(self, why, times=99):
        real, left = self.u.buy, [times]
        def buy(*a, **k):
            if left[0] > 0: left[0] -= 1; raise B.Refused(why)
            return real(*a, **k)
        self.u.buy = buy; self.u.px["KRW-BTC"] = 1e8; self.up(1, "BULL", "KRW-BTC", 1e8, 320000)
    def test_too_many_requests_do_not_cost_the_day(self):
        for why in ("too_many_requests x", "HTTP 429", "10006 Too many visits!", "바이비트 접속 안 됨: ConnectTimeout", "격리·배율 설정 실패: ReadTimeout"):
            with self.subTest(why): self.setUp(); self.refuse(why, 2); self.go(3, 20); self.go(2, 20); self.assertEqual(len(self.u.sent), 1); self.assertEqual(list(self.held()), ["unified:1"]); self.go(5, 20); self.assertEqual(len(self.u.sent), 1)
    def test_a_real_no_is_final(self):
        self.refuse("insufficient_funds_bid no money", 1); self.go(6, 20); self.assertEqual(self.u.sent, []); self.assertEqual(self.verdicts().count("ORDER"), 1)
    def test_an_unreadable_exchange_rate_does_not_lose_the_purchase(self):
        real, left = self.x.rate, [3]
        def rate(m):
            if m == "perp" and left[0] > 0: left[0] -= 1; raise B.Unclear("HTTP 502")
            return real(m)
        self.p.px["XRPUSDT"] = .7; self.x.rate = rate; self.up(1, "REJ", "KRW-XRP", .7, 300000, 1, "SHORT"); self.go(8, 20); self.assertEqual(list(self.held()), ["unified:1"]); self.assertEqual(len(self.p.sent), 1)
        left[0] = 10 ** 6; self.up(2, "REJ", "KRW-SOL", 100.0, 300000, 1, "SHORT"); self.p.px["SOLUSDT"] = 100.0; self.go(60, 20); self.assertEqual(len(self.p.sent), 1); self.assertEqual(len(self.x.q("SELECT 1 FROM seen WHERE key LIKE 'unified:2:B:%'")), 1)
    def test_closed_between_reading_and_buying(self):
        self.u.px["KRW-BTC"] = 1e8; self.go(); self.up(1, "BULL", "KRW-BTC", 1e8, 320000); self.assertEqual(len(self.x.events()), 1); self.x.cx.close(); self.x = self.make(); self.go(2, 5); self.assertEqual(list(self.held()), ["unified:1"]); self.go(5, 20); self.assertEqual(len(self.u.sent), 1)
    def test_it_ends_after_the_opening(self):
        self.refuse("HTTP 429"); self.go(60, 20); n = len(self.x.q("SELECT id FROM orders")); self.assertLess(n, 62); self.go(20, 20); self.assertEqual(len(self.x.q("SELECT id FROM orders")), n); self.assertEqual(self.verdicts().count("SKIP") + self.verdicts().count("ORDER"), 1)
    def line(self, oid=7):
        self.x.view = self.x.snapshot(); rec = {"coin": {"unified": {"ledger": {"pending": [{"id": oid, "status_label": "지정가 대기", "reason": "급락 뒤 반등"}], "executions": [], "positions": []}}}, "stock": {}}
        rec = O.apply(rec, self.x); return rec["coin"]["unified"]["ledger"]["pending"][0], rec["coin"]["shared"]["errors"]["items"]
    def test_an_account_without_money_is_no_error(self):
        asked = []; price = self.u.price; self.u.price = lambda *a, **k: asked.append(1) or price(*a, **k); self.u.px["KRW-XRP"] = 900; self.u.cash = 20; self.waiting((7, "KRW-XRP", 0, 800.0)); self.go(40, 61)
        self.assertEqual((self.logs(), asked, self.u.sent), ("", [], [])); row, errors = self.line(); self.assertEqual((row["status_label"], errors), ("업비트 잔액 부족", [])); self.assertIn("쓸 수 있는 돈이 모자람(20원)", row["reason"])
        self.u.cash = 1e6; self.go(3, 61); self.assertEqual(len(self.u.sent), 1); row, errors = self.line(); self.assertEqual((row["status_label"], row["reason"], errors), ("거래소에 걸림", "급락 뒤 반등", []))
    def test_nor_is_a_market_purchase_without_money(self):
        self.u.cash = 20; self.u.px["KRW-BTC"] = 1e8; self.up(1, "BULL", "KRW-BTC", 1e8, 320000); self.go(); self.assertEqual((self.u.sent, self.logs(), self.verdicts().count("SKIP")), ([], "", 1))
    def test_lines_written_before_are_not_shown_either(self):
        for t in ("유니파이드 전략 XRP 지정가를 걸지 못함: 실계좌의 돈이나 시드가 모자라거나 같은 종목이 이미 있음", "유니파이드 전략 BTC 실매수 안 함: 실계좌에 돈이 모자람", "유니파이드 전략 O 지정가를 걸지 못함: 바이비트 API 키가 없음", "XRP: 매도 신호가 났지만 API 키가 없어 팔지 못함"): self.x.say("perp", t)
        self.assertEqual([x["message"] for x in self.line()[1]], ["XRP: 매도 신호가 났지만 API 키가 없어 팔지 못함"])
    def test_a_refused_waiting_order_is_an_error_and_the_line_says_so(self):
        def no(*a, **k): raise B.Refused("invalid_price x")
        self.u.px["KRW-XRP"] = 900; self.u.buy = no; self.waiting((7, "KRW-XRP", 0, 800.0)); self.go(); row, errors = self.line(); self.assertEqual(row["status_label"], "주문 못 검"); self.assertIn("invalid_price", row["reason"]); self.assertEqual(len(errors), 1)
    def split(self, stays, goes, price=1000.0):
        """The strategy sells a part: the sold part becomes a closed row of its own."""
        self.led["unified"].execute("UPDATE u_positions SET size=? WHERE id=1", (stays,)); self.up(2, "BULL", "KRW-ETH", price, goes, part=1); self.led["unified"].execute("UPDATE u_positions SET exit_at=?,exit_price=?,exit_kind='BULL_TRIM' WHERE id=2", (self.t, price)); self.go(3, 8)
    def own(self, won): self.u.px["KRW-ETH"] = 1000.0; self.up(1, "BULL", "KRW-ETH", 1000.0, won); self.go(3, 8); self.assertEqual(len(self.u.sent), 1); return self.held()["unified:1"]
    def test_small_purchases_are_made(self): self.assertAlmostEqual(self.own(6000), 6.0, delta=.1)
    def test_a_part_sale_never_leaves_what_cannot_be_sold(self):
        """(bought, the strategy sells, what stays in the account), won at a price of 1,000"""
        for have, goes, stays in ((8000, 4000, 0), (11900, 5500, 0), (12600, 5500, 7.1), (30000, 10000, 20), (30000, 2000, 24.95), (11000, 1000, 0)):
            with self.subTest((have, goes)): self.setUp(); n = self.own(have); self.split(have - goes, goes); left = self.held().get("unified:1", 0); self.assertAlmostEqual(left, stays, delta=.3); self.assertTrue(left == 0 or left * 1000 >= 6990); self.assertGreaterEqual((n - left) * 1000, 5000); self.assertEqual(len(self.u.sent), 2); self.assertNotIn("못함", self.logs())
    def test_a_fall_below_the_minimum_waits_for_the_price(self):
        self.own(6000); self.u.px["KRW-ETH"] = 700.0; self.go(3, 31); self.led["unified"].execute("UPDATE u_positions SET exit_at=?,exit_price=700,exit_kind='STOP'", (self.t,)); self.go(40, 20); self.assertEqual(len(self.u.sent), 1); self.assertEqual(self.logs().count("다시 넘으면 바로 팖"), 1); self.assertNotIn("5분이 넘도록", self.logs())
        self.u.px["KRW-ETH"] = 900.0; self.go(4, 31); self.assertEqual(self.held(), {}); self.assertEqual(len(self.u.sent), 2)


del Before
if __name__ == "__main__": unittest.main()
