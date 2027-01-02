"""실전 0.0.1: what 500 planted defects showed the other tests did not look at (owner 2027-01-02)."""
import datetime as dt, unittest
import os, sys; sys.path[:0] = [os.path.dirname(os.path.abspath(__file__)), os.path.dirname(os.path.dirname(os.path.abspath(__file__)))]

from artitrade_pc.live import notices as N, prices as P, resting as R, signals as S, trader as T
from test_live_rest import B, CODE, KST, RestBase, T0


class Gaps(RestBase):
    def text(self): return " / ".join(r["text"] for r in self.x.view["log"])
    def test_under_the_stop_nothing_new_stands_in_the_way_of_the_sale(self):
        for price, n in ((59500, 0), (59000, 0), (70000, 3)): self.assertEqual(len(R.wanted(10, 10, self.plan, price, 70000, set())), n)
    def test_near_the_stop_the_targets_give_way_and_come_back_only_further_up(self):
        near = 59500 * (1 + R.NEAR); up = lambda now, p: [k for k, _, _ in R.wanted(10, 10, self.plan, p, 70000, now)]
        self.assertEqual((up({"T1", "T2", "S"}, near - 1), up({"T1", "T2", "S"}, near + 50), up({"S"}, near + 50), up({"S"}, 59500 * (1 + 2 * R.NEAR) + 50)), (["S"], ["T1", "T2", "S"], ["S"], ["T1", "T2", "S"]))
    def test_nothing_is_hung_out_while_the_exchange_is_closed_or_without_a_key(self):
        self.fill("BUY", 10, 70000); self.go(); self.plans["trend:1"] = self.plan; self.k.wait.clear(); n = len(self.k.sent); self.t = T0 + 8 * 3600; self.go(20, 5); self.assertEqual(len(self.k.sent), n); self.k.keys = False; self.t = T0 + 24 * 3600; self.go(20, 5); self.assertEqual(len(self.k.sent), n)
    def test_a_refused_waiting_sale_is_offered_again_after_a_minute_not_at_every_look(self):
        keep, tried = self.k.sell, []; self.k.sell = lambda *a, **k: tried.append(self.t) or (_ for _ in ()).throw(B.Refused("429")); self.fill("BUY", 10, 70000); self.go(); self.plans["trend:1"] = self.plan; self.go(2, 12); first = len(tried); self.assertLessEqual(first, 3); self.go(2, 24)
        self.assertGreater(len(tried), first); self.assertLessEqual(len(tried), 2 * first + 3); self.k.sell = keep; self.go(31, 3); self.assertEqual(len(self.standing()), 3)
    def test_a_cancellation_is_not_sent_at_every_look(self):
        self.bought(); self.k.cancel = lambda s, no, v="": self.k.cancelled.append(no) or 0; self.plans["trend:1"] = {**self.plan, "stop": 60000.0}; self.go(1, 4); self.assertEqual(len(self.k.cancelled), 1); self.go(6, 2); self.assertGreater(len(self.k.cancelled), 1)
    def test_a_list_that_cannot_be_read_is_said(self):
        self.bought(); self.k.resting = lambda: (_ for _ in ()).throw(B.Unclear("끊김")); self.go(20, 2); self.assertIn("걸어 둔 매도를 확인하지 못함", self.text()); self.assertEqual(len(self.x.resting()), 3)
    def test_a_sale_whose_shares_are_still_missing_is_said_and_kept(self):
        self.bought(); no = self.no("T1"); self.k.wait.pop(no); self.k.held[CODE] -= 3; self.go(20, 6); self.assertIn("체결 내역을 기다리는 중", self.text()); self.assertEqual(self.held(), {"trend:1": 10.0}); self.assertIn(no, [o["no"] for o in self.x.resting()])
    def test_silence_of_the_notices_is_noticed(self):
        n = self.news; n.heard = True; n.alive_at = self.t; self.assertTrue(n.alive()); self.t += 89; self.assertTrue(n.alive()); self.t += 2; self.assertFalse(n.alive())
    def test_open_says_only_a_living_line(self):
        self.t = T0 + 5 * 3600 + 32 * 60; n = self.news; n.heard, n.alive_at, n.hours = True, self.t, (dt.datetime.fromtimestamp(self.t, KST).date().isoformat(), "3"); self.assertEqual(self.x.venue("stock", "SELL"), "KRX"); self.t += 91; self.assertEqual(self.x.venue("stock", "SELL"), "")
    def test_two_broken_books_are_both_kept(self):
        self.bought(); self.x.keep_copy(); self.x.cx.close(); [f.write_bytes(b"x" * 4000) for f in (self.x.file, self.x.copy_file)]; [p.unlink() for p in self.home.glob("live_orders.sqlite3-*")]
        x = T.Trader.__new__(T.Trader); x.file, x.copy_file = self.x.file, self.x.copy_file; self.assertFalse(x.rescue()); self.assertEqual(x.file.read_bytes()[:3], b"xxx"); [f.unlink() for f in (x.file, x.copy_file)]; self.x = self.make()
    def test_the_daily_comparison_waits_says_so_and_leaves_old_days(self):
        self.bought(); asked = []; self.k.diary = lambda d: asked.append(d) or (_ for _ in ()).throw(B.Unclear("끊김")); self.t = T0 + 11 * 3600; self.go(2, 5); self.assertEqual(len(asked), 1); self.assertIn("손익 대조를 미룸", self.text()); self.go(601); self.assertEqual(len(asked), 2)
        self.k.diary = lambda d: asked.append(d) or {}; self.t = T0 + 70 * 86400; self.go(601); self.assertEqual(len(asked), 2); self.assertGreater(self.x.get("audited"), "2027-03-01")
    def test_rows_of_the_futures_and_coins_point_at_the_same_rows_of_the_screen(self):
        u = self.led["unified"]; add = "INSERT INTO u_positions(id,part_of,sleeve,market,entry_at,entry,size,exit_at,exit_price,exit_kind,perp,side,lev,limit_price) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)"
        u.execute(add, (5, None, "FLUSH", "KRW-XRP", self.t, 800.0, 300000, None, None, None, 0, "LONG", 1, 800.0)); u.execute(add, (9, 5, "FLUSH", "KRW-XRP", self.t, 800.0, 100000, self.t + 5, 850, "TP", 0, "LONG", 1, 800.0))
        u.execute(add, (6, None, "FILL", "KRW-SOL", self.t, 90.0, 200000, self.t + 9, 95, "TP", 0, "LONG", 1, 92.7)); ev = {e.key.split(":")[1] + e.side: e for e in S.unified_events(self.root, {}, True, self.t)}
        self.assertEqual({k: (e.row, e.at_limit, e.won) for k, e in ev.items()}, {"5BUY": ("10", True, 400000), "5SELL": ("19", False, 0.0), "6BUY": ("12", False, 200000), "6SELL": ("13", False, 0.0)}); self.assertAlmostEqual(ev["5SELL"].frac, .25)
        self.assertEqual(S.coin_exits(self.root), {})

    def test_a_price_far_from_yesterdays_close_is_not_bent_to_yesterdays_limits(self):
        self.k.facts["base"] = 100000.0; a = lambda limit, price: float(self.x.allowed(CODE, B.D(str(limit)), price)); self.assertEqual(a(49000, 50000), 49000.0); self.assertEqual(a(190000, 200000), 190000.0)
        self.assertEqual(a(60000, 71000), 70000.0); self.assertEqual(a(140000, 129000), 130000.0)
    def test_without_a_price_the_days_limits_still_hold(self):
        self.k.facts["base"] = 100000.0; self.assertEqual(float(self.x.allowed(CODE, B.D("60000"), 0)), 70000.0)
    def test_both_exchanges_are_used_from_forty_seconds_after_the_opening(self):
        self.k.facts["nxt"] = True; nine = dt.datetime.fromtimestamp(T0, KST).replace(hour=9, minute=0, second=0).timestamp(); got = []
        for s in (20, 39, 41, 1800): self.t = nine + s; got.append(self.x.route(CODE, "B"))
        self.assertEqual(got, ["KRX", "KRX", "SOR", "SOR"])

    def test_a_stop_signal_does_not_wait_when_the_price_is_at_no_waiting_order(self):
        self.bought(); self.k.px[CODE] = 66000; n = len(self.sent()); self.fill("SELL", 10, 66000); self.go(1); self.assertEqual(len(self.k.cancelled), 3); self.go(1, 2); self.assertEqual(self.sent()[-1], ("SELL", CODE, 10.0)); self.assertEqual(len(self.sent()), n + 1)
    def test_shares_that_are_missing_get_no_new_waiting_order_and_are_called_by_name(self):
        self.fill("BUY", 10, 70000); self.go(); self.k.held[CODE] = 4; self.x.q("UPDATE positions SET name='삼성전자'"); self.go(20, 4); self.assertEqual(self.x.missing["stock"], {CODE}); n = len(self.k.sent); self.plans["trend:1"] = self.plan; self.go(20, 3)
        self.assertEqual(len(self.k.sent), n); self.assertIn("실계좌 수량이 기록보다 적음: 삼성전자", self.text()); self.assertNotIn(CODE, self.text())
    def test_a_connection_that_is_ended_stays_ended(self):
        import asyncio
        class Ws:
            async def recv(self): return '{"trnm":"REAL","data":[]}'
            async def send(self, d): pass
        ws = Ws(); N.tap(ws, self.news); self.news.frame = lambda s: (_ for _ in ()).throw(asyncio.CancelledError())
        with self.assertRaises(asyncio.CancelledError): asyncio.run(ws.recv())

    def test_a_field_without_a_number_is_nothing(self):
        self.assertEqual([N.num(v) for v in ("", None, " ", "+", "장중", "-61,200", "+0000012", 0)], [0, 0, 0, 0, 0, 61200, 12, 0])

    def test_a_split_of_a_stock_two_strategies_hold_gives_each_its_own(self):
        self.bought(); self.fill("BUY", 4, 70000, pos=2); self.go(20, 3); self.assertEqual(self.held(), {"trend:1": 10.0, "trend:2": 4.0}); self.k.paid = {CODE: 980000.0}; self.go(61, 2)
        self.k.wait.clear(); self.t += 86400 - 7200 + 600; self.k.held[CODE], self.k.px[CODE] = 70, 14000; self.go(61, 2); self.assertEqual(self.held(), {"trend:1": 50.0, "trend:2": 20.0})



class Asked(RestBase):
    """Prices by question while the feed is silent."""
    def setUp(self):
        super().setUp(); self.silent, self.given, self.asked, self.down, self.open = {CODE}, [], [], False, "KRX"
        S0 = S.still_open; S.still_open = lambda root: {"trend:1": ("trend", "1", CODE, "10", "stock"), "unified:1": ("unified", "1", "KRW-BTC", "1", "coin")}; self.addCleanup(setattr, S, "still_open", S0)
        self.k.prices = lambda codes, v="KRX": self.asked.append(list(codes)) or ((_ for _ in ()).throw(B.Unclear("끊김")) if self.down else {c: (58000.0, 58100.0, 57900.0) for c in codes})
        self.pr = P.Prices(self.k, self.root, lambda codes, s: set(codes) & self.silent, self.given.append, lambda: self.open, lambda: self.t, lambda c: self.late); self.late = False; self.x.prices = self.pr
    def test_only_silent_held_stocks_are_asked_for_and_only_while_open(self):
        self.assertEqual(self.pr.look(), 1); self.assertEqual((self.asked, self.given), ([[CODE]], [{CODE: (58000.0, 58100.0, 57900.0)}])); self.silent = set(); self.pr.look(); self.open, self.silent = "", {CODE}; self.pr.look(); self.assertEqual(len(self.asked), 1)
    def test_an_old_answer_is_no_price(self):
        self.pr.look(); self.assertEqual(self.pr.price(CODE), (58000.0, self.t)); self.t += 21; self.assertEqual(self.pr.price(CODE), (0, 0))
    def test_no_feed_and_no_answer_is_said(self):
        self.bought(targets=[], stop=0); self.down = True
        for _ in range(8): self.pr.look(); self.go(10)
        self.assertIn("실시간 시세가 끊겼고", " ".join(r["text"] for r in self.x.view["log"])); self.down = False; self.pr.look(); self.assertEqual(self.pr.trouble(), "")
    def test_the_asked_price_finds_a_stop_before_the_account_is_read(self):
        self.bought(targets=[]); self.k.account = (lambda f: lambda: (lambda c, h: (c, {s: (*v[:2], 70000) for s, v in h.items()}))(*f()))(self.k.account); self.k.px[CODE] = 52000
        for _ in range(9): self.pr.look(); self.go(5)
        self.assertEqual(self.held(), {})
    def test_after_the_close_only_stocks_traded_there(self):
        self.open = "NXT"; self.pr.look(); self.assertEqual(self.asked, []); self.late = True; self.pr.look(); self.assertEqual(self.asked, [[CODE]])
    def test_one_unknown_stock_does_not_cost_the_others(self):
        S.still_open = lambda root: {c: ("trend", c, c, "1", "stock") for c in ("A", "B")}; self.silent = {"A", "B"}; f = self.k.prices
        def ask(codes, v="KRX"):
            if "B" in codes: raise B.Refused("없는 종목")
            return f(codes)
        self.k.prices = ask; self.pr.look(); self.assertEqual([list(g) for g in self.given], [["A"]]); self.assertEqual(self.pr.trouble(), "")
    def test_a_target_sold_by_the_exchange_is_told_to_the_strategy(self):
        self.silent = set(); self.bought(); self.pr.look(); self.assertEqual(self.given, []); self.k.px[CODE] = 72100; self.k.sold(self.no("T1")); self.go(20, 4); self.pr.look()
        self.assertEqual(self.given, [{CODE: (72100.0,) * 3}]); self.pr.look(); self.assertEqual(len(self.given), 1)
    def test_a_stop_raised_over_an_older_price_sells_nothing(self):
        self.bought(targets=[], trail=True); self.x.prices = None; self.k.px[CODE] = 90000; self.x.accounts["stock"][1][CODE] = (10.0, 10.0, 70000); self.plans["trend:1"]["stop"] = 80000.0
        look, self.x.look = self.x.look, lambda m: False; self.go(5, 10); self.assertEqual(self.held(), {"trend:1": 10.0}); self.assertEqual(self.x.q("SELECT count(*) FROM tasks")[0][0], 0); self.x.look = look; self.go(20, 6); self.assertEqual(self.held(), {"trend:1": 10.0})
    def test_kiwooms_answer_is_read_as_documented(self):
        day = dt.datetime.now(KST).strftime("%Y%m%d"); row = lambda c, p, q, d: {"stk_cd": c, "cur_prc": p, "sel_bid": "+70100", "buy_bid": "-69900", "trde_qty": q, "dt": d}; k = B.Kiwoom("K", "S"); seen = []
        k._call = lambda tr, path, body: seen.append((tr, path, body)) or {"atn_stk_infr": [row("005930", "-70000", "118636", day), row("000660", "-1", "0", day), row("000270", "100", "5", "20200101"), row("035720", "0", "5", day)]}
        self.assertEqual(k.prices(["005930", "000660"]), {"005930": (70000.0, 70100.0, 69900.0)}); self.assertEqual(seen, [("ka10095", "/api/dostk/stkinfo", {"stk_cd": "005930|000660"})]); k.prices(["005930"], "NXT"); self.assertEqual(seen[1][2], {"stk_cd": "005930_NX"})


if __name__ == "__main__": unittest.main()
