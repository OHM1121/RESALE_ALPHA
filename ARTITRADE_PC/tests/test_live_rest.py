"""실전 0.0.1: sale prices fixed at the purchase wait at the exchange; Kiwoom's own notices; 최선주문집행(SOR); warnings; the daily comparison (owner 2027-01-02)."""
import asyncio, datetime as dt, json, types, unittest
import os, sys; sys.path[:0] = [os.path.dirname(os.path.abspath(__file__)), os.path.dirname(os.path.dirname(os.path.abspath(__file__)))]

from artitrade_pc.live import brokers as B, notices as N, resting as R, signals as S, trader as T
from test_live_edition import Base, Fake, T0, KST

CODE = "005930"


class Kiwoom(Fake):
    """The fake account with waiting sales, as KRX treats them."""
    def __init__(self, *a):
        super().__init__(*a); self.facts, self.wait, self.nosor, self.book = {"warn": "", "nxt": False, "base": 70000.0}, {}, False, {}
    def info(self, code): return dict(self.facts)
    def diary(self, day): return self.book
    def resting(self): return {no: q for no, (_, q, _, _) in self.wait.items()}
    def account(self):
        cash, held = super().account(); return cash, {s: (q, q - sum(w[1] for w in self.wait.values() if w[0] == s), p) for s, (q, _, p) in held.items()}
    def sell(self, s, q, ident, limit, venue, **o):
        if venue == "SOR" and self.nosor: raise B.Refused("SOR 불가")
        if float(q) > self.account()[1].get(s, (0, 0))[1]: raise B.Refused("매도가능수량 부족")
        no = super().sell(s, q, ident, limit, venue, **o)
        if o.get("rest"): self.wait[no] = (s, float(q), float(limit), float(o["cond"]))
        return no
    def buy(self, s, q, limit, ident, venue, **o):
        if venue == "SOR" and self.nosor: raise B.Refused("SOR 불가")
        return super().buy(s, q, limit, ident, venue, **o)
    def cancel(self, s, no, venue=""):
        self.cancelled.append(no)
        if no not in self.wait: raise B.Refused("취소할 수량 없음")
        return self.wait.pop(no)[1]
    def sold(self, no, n=None, px=None):
        s, q, limit, _ = self.wait[no]; n = n or q; px = px or limit; done = self.orders[no][0]
        self.held[s] -= n; self.cash += n * px; self.orders[no] = (done + n, px); self.wait.pop(no)
        if n < q: self.wait[no] = (s, q - n, limit, 0.0)


class RestBase(Base):
    plan = dict(targets=[(72100.0, .7), (73500.0, .35)], stop=59500.0)
    def setUp(self):
        super().setUp(); self.x.cx.close(); self.k = Kiwoom(B.STOCK, 1); self.news = N.Notices(lambda: self.t); self.plans = {}
        old = S.exits; S.exits = lambda root: {k: dict(v, now=self.k.px.get(CODE, 0)) for k, v in self.plans.items()}; self.addCleanup(setattr, S, "exits", old)
        self.x = T.Trader(self.home, self.root, {"stock": self.k, "coin": self.u, "perp": self.p}, clock=lambda: self.t, notices=self.news); self.x.step()
    def bought(self, n=10, **plan):
        self.fill("BUY", n, 70000); self.plans["trend:1"] = {**self.plan, **plan}; self.go(20, 3)
    def standing(self): return sorted((o["kind"], o["cond"] or o["price"], o["qty"] - o["filled"]) for o in self.x.resting())
    def no(self, kind): return next(o["no"] for o in self.x.resting() if o["kind"] == kind)


class Rest(RestBase):
    def test_targets_and_stop_stand_from_the_purchase_on(self):
        self.bought(); self.assertEqual(self.standing(), [("S", 59500.0, 4), ("T1", 72100.0, 3), ("T2", 73500.0, 3)])
        self.assertEqual(sorted(w[1:] for w in self.k.wait.values()), [(3.0, 72100.0, 0.0), (3.0, 73500.0, 0.0), (4.0, 57700.0, 59500.0)])
    def test_a_target_met_at_the_exchange_is_not_sold_again_by_the_strategy(self):
        self.bought(); self.k.px[CODE] = 72100; self.k.sold(self.no("T1")); self.news.take("00", self.note(self.no("T1"), 3, 0, 216300)); self.go()
        self.assertEqual(self.held(), {"trend:1": 7.0}); self.fill("SELL", 3, 72100); self.go(2, 3)
        self.assertEqual((self.held(), [s for s in self.sent() if s[0] == "SELL" and s[2] == 3.0].__len__()), ({"trend:1": 7.0}, 2)); self.assertEqual(self.x.q("SELECT row FROM orders WHERE kind='T1'")[0][0], "2")
    def test_half_of_a_target_met_then_the_signal_sells_only_the_rest(self):
        self.bought(); self.k.px[CODE] = 72100; self.k.sold(self.no("T1"), 2); self.go(61, 2); self.assertEqual(self.held(), {"trend:1": 8.0})
        self.fill("SELL", 3, 72100); self.go(2, 6)
        self.assertEqual((self.held(), self.k.held[CODE]), ({"trend:1": 7.0}, 7))
    def note(self, no, qty, left, won, sell=True, state="체결", sor="N", of=""): return {"9203": no.zfill(7), "904": of, "9001": "A" + CODE, "913": state, "907": "1" if sell else "2", "900": str(qty), "902": str(left), "903": str(won), "2136": sor}
    def test_a_sale_by_signal_takes_the_waiting_orders_back_first(self):
        self.bought(); self.fill("SELL", 10, 69000); self.go(2, 6)
        self.assertEqual((self.held(), self.k.wait, self.k.held[CODE]), ({}, {}, 0)); self.assertEqual(self.sent()[-1], ("SELL", CODE, 10.0))
    def test_when_the_price_is_there_the_waiting_order_gets_four_seconds(self):
        self.bought(); self.fill("SELL", 3, 72100); self.go(2); self.assertEqual(self.k.cancelled, []); self.k.sold(self.no("T1")); self.go(2, 2)
        self.assertEqual((self.held(), self.k.cancelled), ({"trend:1": 7.0}, []))
    def test_one_target_for_all_the_stop_gives_way_near_the_target_and_comes_back(self):
        self.bought(targets=[(70840.0, 0.0)], stop=68600.0); self.assertEqual(self.standing(), [("S", 68600.0, 10)])
        self.k.px[CODE] = 70600; self.go(2, 3); self.assertEqual(self.standing(), [("T1", 70900.0, 10)])      # 70,840 is no price unit
        self.k.px[CODE] = 70300; self.go(2, 3); self.assertEqual(self.standing(), [("T1", 70900.0, 10)])
        self.k.px[CODE] = 70000; self.go(2, 3); self.assertEqual(self.standing(), [("S", 68600.0, 10)])
    def test_close_to_the_stop_every_share_is_protected(self):
        self.bought(); self.k.px[CODE] = 59700; self.go(2, 6); self.assertEqual(self.standing(), [("S", 59500.0, 10)])
    def test_a_moved_stop_replaces_the_old_one(self):
        self.bought(targets=[]); self.plans["trend:1"]["stop"] = 69000.0; self.go(2, 3); self.assertEqual(self.standing(), [("S", 69000.0, 10)])
    def test_next_morning_they_are_placed_again(self):
        self.bought(); self.k.wait.clear(); self.t = dt.datetime.fromtimestamp(self.t + 86400, KST).replace(hour=9, minute=5).timestamp(); self.go(2, 8); self.assertEqual(self.standing(), [("S", 59500.0, 4), ("T1", 72100.0, 3), ("T2", 73500.0, 3)]); self.assertEqual(len(self.k.wait), 3)
    def test_an_order_the_owner_cancelled_is_not_put_back_at_once(self):
        self.bought(targets=[]); self.k.wait.clear(); self.go(61, 2); self.go(2, 3); self.assertEqual(self.standing(), []); self.assertIn("밖에서 취소", self.x.q("SELECT text FROM log ORDER BY rowid DESC")[0][0])
        self.go(601, 2); self.assertEqual(self.standing(), [("S", 59500.0, 10)])
    def test_out_of_todays_range_nothing_is_sent(self):
        self.k.facts["base"] = 50000.0; self.bought(); self.assertEqual(self.standing(), [("S", 59500.0, 4)]); self.assertEqual(R.wanted(10, 10, dict(targets=[], stop=100.0), 200, 200, set()), [])
    def test_the_owners_shares_are_never_in_an_order(self):
        self.bought(); self.k.held[CODE] += 50; self.go(61, 2); self.assertEqual(sum(w[1] for w in self.k.wait.values()), 10); self.fill("SELL", 10, 69000); self.go(2, 6); self.assertEqual(self.k.held[CODE], 50)
    def test_sold_by_the_owner_himself_leaves_the_book_in_seconds(self):
        self.bought(targets=[], stop=0); self.k.held[CODE] = 0; self.news.take("00", self.note("999", 10, 0, 700000)); self.go(3, 8); self.assertEqual(self.held(), {})

    def test_a_notice_books_a_fill_before_the_list_shows_it(self):
        self.k.hidden = True; self.fill("BUY", 10, 70000); self.go(); self.assertEqual(self.held(), {}); self.news.take("00", self.note("1", 10, 0, 701000, False)); self.go(.1)
        self.assertEqual(self.held(), {"trend:1": 10.0}); self.assertEqual(self.x.q("SELECT avg,state FROM orders WHERE id=1")[0][:], (70100.0, "DONE"))
    def test_warned_and_halted_stocks_are_not_bought(self):
        self.k.facts["warn"] = "투자경고"; self.fill("BUY", 10, 70000); self.go(); self.assertEqual((self.sent(), self.verdicts()), ([], ["SKIP"]))
        self.k.facts["warn"] = ""; self.x.facts.clear(); self.news.take("1h", {"9001": CODE, "9068": "1", "1224": dt.datetime.fromtimestamp(self.t + 90, KST).strftime("%H%M%S")}); self.fill("BUY", 10, 70000, 2); self.go(); self.assertEqual(self.sent(), [])
        self.t += 120; self.fill("BUY", 10, 70000, 3); self.go(); self.assertEqual(len(self.sent()), 1)
    def test_the_exchange_says_when_it_is_open(self):
        v = self.x.venue; self.assertEqual(v("stock", "BUY"), "KRX"); self.news.take("0s", {"215": "0"}); self.assertEqual(v("stock", "SELL"), ""); self.news.take("0s", {"215": "3"}); self.assertEqual(v("stock", "BUY"), "KRX")
        self.news.take("0s", {"215": "2"}); self.assertEqual((v("stock", "BUY"), v("stock", "SELL")), ("", "KRX")); self.news.take("0s", {"215": "4"}); self.assertEqual(v("stock", "SELL"), ""); self.news.take("0s", {"215": "P"}); self.assertEqual(v("stock", "SELL"), "")
        self.t += 86400; self.assertEqual(v("stock", "BUY"), "KRX")                        # yesterday's word does not count
    def test_both_exchanges_for_what_nxt_takes_and_krx_when_that_is_refused(self):
        self.k.facts["nxt"] = True; self.bought(); self.assertEqual(sorted(self.k.venues), ["KRX", "SOR", "SOR", "SOR"]); self.fill("SELL", 10, 69000); self.go(2, 6); self.assertEqual((self.k.venues[-1], self.held()), ("SOR", {}))
        self.k.nosor = True; self.k.venues.clear(); self.fill("BUY", 10, 70000, 2); self.go(2, 2); self.assertEqual((self.k.venues, self.held()), (["KRX"], {"trend:2": 10.0})); self.assertEqual(self.x.route(CODE, "B"), "KRX"); self.assertEqual(self.x.route(CODE, "S"), "SOR")
    def test_the_day_is_compared_with_kiwooms_own_account(self):
        self.bought(targets=[], stop=0); self.fill("SELL", 10, 71000); self.go(2, 5); self.t = dt.datetime.fromtimestamp(self.t, KST).replace(hour=20, minute=12).timestamp()
        good = (10, 703000.0, 10, 710000.0, 1632, 5368); self.k.book = {CODE: good}; text = lambda: " ".join(r[0] for r in self.x.q("SELECT text FROM log"))
        self.x.step(); self.assertNotIn("키움", text()); self.x.put("audited", ""); self.x.try_at.clear(); self.k.book = {CODE: (10, 700000.0, 9, 639000.0, 1500, 0)}; self.x.step(); self.assertIn("기록(산 10주, 판 10주)보다 적음", text())


class Odd(RestBase):
    """Situations without an obvious right answer (owner 2027-01-02)."""
    def logs(self): return " / ".join(r[0] for r in self.x.q("SELECT text FROM log ORDER BY rowid"))
    def paid(self, won=700000.0): self.k.paid = {CODE: won}; self.go(61, 2)
    def next_day(self): self.k.wait.clear(); self.t += 86400 - 7200 + 600
    def test_a_split_keeps_every_share_in_the_book(self):
        self.bought(); self.paid(); self.next_day(); self.k.held[CODE], self.k.px[CODE] = 50, 14000; self.go(61, 2); self.assertEqual(self.held(), {"trend:1": 50.0}); self.assertIn("액면분할", self.logs())
        self.fill("SELL", 3, 14400); self.go(5, 8); self.assertEqual(self.held(), {"trend:1": 35.0}); self.fill("SELL", 7, 14000); self.go(5, 8); self.assertEqual((self.held(), self.k.held[CODE]), ({}, 0))
        self.assertAlmostEqual(self.x.q("SELECT SUM(cost) FROM positions")[0][0], 0, 3)
    def test_shares_put_together_are_still_sold(self):
        self.bought(targets=[]); self.paid(); self.next_day(); self.k.held[CODE], self.k.px[CODE] = 2, 350000; self.go(61, 2); self.assertEqual(self.held(), {"trend:1": 2.0}); self.fill("SELL", 10, 350000); self.go(5, 8); self.assertEqual((self.held(), self.k.held[CODE]), ({}, 0))
    def test_what_the_owner_buys_of_the_same_stock_stays_his(self):
        for more, won in ((1, 770000.0), (10, 1400000.0), (40, 1260000.0)):      # the last one at a fifth of the price
            with self.subTest(more):
                self.setUp() if more > 1 else None; self.bought(targets=[], stop=0); self.paid(); self.k.held[CODE] += more; self.k.paid = {CODE: won}; self.go(61, 3); self.assertEqual(self.held(), {"trend:1": 10.0})
                self.fill("SELL", 10, 71000); self.go(5, 8); self.assertEqual((self.held(), self.k.held[CODE]), ({}, more))
    def test_what_the_owner_sells_is_no_split(self):
        self.bought(targets=[], stop=0); self.paid(); self.k.held[CODE] = 5; self.k.paid = {CODE: 350000.0}; self.go(61, 8); self.assertEqual(self.held(), {"trend:1": 5.0}); self.assertNotIn("액면분할", self.logs()); self.assertEqual(self.x.q("SELECT cost,adj FROM positions")[0][1], 1.0)
    def test_a_clock_set_back_does_not_hold_a_sale_up(self):
        self.bought(targets=[], stop=0); self.k.mode = "REFUSE"; self.fill("SELL", 10, 69000); self.go(2, 2); self.k.mode = ""; self.t -= 3600; self.x.step(); self.go(5, 8); self.assertEqual(self.held(), {})
    def test_a_sale_that_cannot_be_made_is_said(self):
        self.bought(targets=[], stop=0); self.k.keys = False; self.fill("SELL", 10, 69000); self.go(30, 5); self.assertNotIn("API 키가 없어", self.logs()); self.go(30, 10); self.assertIn("API 키가 없어 팔지 못함", self.logs())
        self.k.keys, self.k.mode = True, "REFUSE"; self.go(20, 5); self.assertIn("다 팔지 못함", self.logs()); self.k.mode = ""; self.go(20, 5); self.assertEqual(self.held(), {})
    def test_a_stock_under_its_stop_without_a_signal_is_sold(self):
        """The price jumped over the limit of the waiting stop and the strategy says nothing (no feed)."""
        self.bought(targets=[]); self.k.px[CODE] = 60000; self.go(20, 6); self.assertEqual(self.held(), {"trend:1": 10.0}); self.k.px[CODE] = 52000; self.go(61); self.assertEqual(self.held(), {"trend:1": 10.0}); self.go(10, 8)
        self.assertEqual((self.held(), self.k.wait, self.k.held[CODE]), ({}, {}, 0)); self.assertIn("직접 시장가로 팖", self.logs()); self.assertEqual(self.x.q("SELECT why FROM tasks")[0][0], "STOP_NO_SIGNAL"); n = len(self.k.sent); self.go(20, 5); self.assertEqual(len(self.k.sent), n)
    def test_shares_just_bought_do_not_hide_a_stop_that_was_sold(self):
        """The stop sold 10 and its fill is listed late; another strategy buys 20 of the same stock at that moment."""
        self.bought(targets=[]); no = self.no("S"); self.k.held[CODE] -= 10; self.k.wait.pop(no); self.k.hidden = True; self.k.held[CODE] += 20
        self.x.q("INSERT INTO positions(id,strat,symbol,name,market,short,lev,entry,opened,qty,cost,realized) VALUES('close:9','close',?,'x','stock',0,1,70000,?,0,0,0)", CODE, self.t)
        self.x.q("INSERT INTO orders(id,ident,pos,row,market,venue,symbol,side,qty,price,rate,rest,engine_price,reason,sent,state,no,filled,avg,cost,gain,note,kind,cond) VALUES(900,'z','close:9','','stock','KRX',?,'BUY',20,70000,1,0,70000,'t',?,'SENT','900',0,0,0,0,'','',0)", CODE, self.t); self.k.orders["900"] = (20.0, 70000.0)
        self.go(20, 4); self.assertNotEqual(self.x.q("SELECT state FROM orders WHERE no=? AND rest=1", no)[0][0], "NO_FILL"); self.k.hidden = False; self.k.orders[no] = (10.0, 59000.0); self.go(20, 5)
        self.assertEqual(self.held(), {"close:9": 20.0}); self.assertEqual(self.x.q("SELECT filled FROM orders WHERE no=? AND rest=1", no)[0][0], 10)
    def buying(self, state, qty, filled=0):
        """Another strategy's buy of the same stock, on its way."""
        self.x.q("INSERT INTO positions(id,strat,symbol,name,market,short,lev,entry,opened,qty,cost,realized) VALUES('close:9','close',?,'x','stock',0,1,70000,?,?,?,0)", CODE, self.t, filled, filled * 70000.0)
        self.x.q("INSERT INTO orders(id,ident,pos,row,market,venue,symbol,side,qty,price,rate,rest,engine_price,reason,sent,state,no,filled,avg,cost,gain,note,kind,cond) VALUES(900,'z','close:9','','stock','KRX',?,'BUY',?,70000,1,0,70000,'t',?,?,?,?,70000,0,0,'','',0)", CODE, qty, self.t, state, "900" if state == "SENT" else "", filled)
    def test_a_stop_that_was_sold_does_not_hide_shares_just_bought(self):
        """The stop sold 10 a moment ago (not listed yet); of a buy of 20 only 12 are listed although all 20 came. Also with as many bought as sold, where the totals agree."""
        for asked, listed in ((20, 12), (10, 0)):
            with self.subTest(asked):
                self.setUp(); self.bought(targets=[]); no = self.no("S"); self.k.held[CODE] += asked - 10; self.k.wait.pop(no); self.buying("SENT", asked, listed); show = self.k.filled
                self.k.filled = lambda c, n, *a, **k: (listed, 70000.0 if listed else 0.0, False) if n == "900" else (0.0, 0.0, False); self.go(8, 5); self.assertEqual(self.x.q("SELECT state FROM orders WHERE id=900")[0][0], "SENT")
                self.k.filled = lambda c, n, *a, **k: (asked, 70000.0, False) if n == "900" else (10.0, 59000.0, False); self.go(8, 5); self.k.filled = show; self.assertEqual((self.held(), self.k.held[CODE]), ({"close:9": float(asked)}, asked))
    def test_nor_an_order_whose_answer_was_lost(self):
        self.bought(targets=[]); no = self.no("S"); self.k.wait.pop(no); self.buying("UNCLEAR", 10); find, show = self.k.find, self.k.filled; self.k.find = lambda *a, **k: ""; self.k.filled = lambda c, n, *a, **k: (0.0, 0.0, False)      # 10 sold, 10 bought, nothing listed
        self.go(10, 6); self.assertEqual(self.x.q("SELECT state FROM orders WHERE id=900")[0][0], "UNCLEAR"); self.k.find = lambda *a, **k: "900"; self.k.filled = lambda c, n, *a, **k: (10.0, 70000.0 if n == "900" else 59000.0, False); self.go(8, 6); self.assertEqual(self.held(), {"close:9": 10.0})
    def test_a_stop_outside_todays_prices_is_left_to_a_person(self):
        self.bought(targets=[]); self.k.facts["base"] = 40000.0; self.x.facts.clear(); self.k.px[CODE] = 41000; n = len([s for s in self.k.sent if s[0] == "SELL" and not s[3]]); self.go(20, 12); self.assertEqual(self.held(), {"trend:1": 10.0}); self.assertIn("자동으로 팔지 않음", self.logs())
    def test_a_trailing_stop_is_raised_in_steps(self):
        self.bought(targets=[], stop=68000.0, trail=True); self.assertEqual(self.standing(), [("S", 68000.0, 10)]); n = len(self.k.cancelled); self.plans["trend:1"]["stop"] = 68200.0; self.go(5, 4); self.assertEqual(len(self.k.cancelled), n)
        self.plans["trend:1"]["stop"] = 68600.0; self.go(5, 4); self.assertEqual((self.standing(), len(self.k.cancelled)), ([("S", 68600.0, 10)], n + 1))
    def test_a_key_of_another_account_neither_trades_nor_forgets(self):
        self.k.who = lambda: self.k.me; self.k.me, self.k.key = "A", "k1"; self.go(61); self.bought(targets=[], stop=0); mine = dict(self.k.held); self.k.me, self.k.key, self.k.held = "B", "k2", {}; self.go(61, 60); n = len(self.sent())
        self.fill("BUY", 5, 70000, 2); self.fill("SELL", 10, 69000); self.go(5, 8); self.assertEqual((self.held(), len(self.sent())), ({"trend:1": 10.0}, n)); self.assertIn("다른 계좌", self.logs())
        self.k.me, self.k.key, self.k.held = "A", "k3", mine; self.go(61, 2); self.assertEqual(self.held(), {}); self.assertEqual(self.x.bad["stock"], "")
    def test_an_account_that_does_not_tell_its_number_still_trades(self):
        def no(): raise B.Refused("권한 없음")
        self.k.who, self.k.key = no, "k1"; self.bought(targets=[], stop=0); self.assertEqual(self.held(), {"trend:1": 10.0}); self.k.held[CODE] = 0; self.go(61, 20); self.assertEqual(self.held(), {"trend:1": 10.0})
        self.k.who = lambda: "A"; self.go(61, 20); self.assertEqual(self.held(), {})
    def test_a_stop_near_the_lower_limit_is_not_put_under_it(self):
        self.bought(targets=[], stop=50000.0); self.assertEqual([w[2:] for w in self.k.wait.values()], [(49000.0, 50000.0)])      # 70,000 - 30 %; three percent under the stop would be 48,500
    def test_after_hours_a_sale_is_not_offered_under_the_lower_limit(self):
        self.bought(targets=[], stop=0); self.t = dt.datetime.fromtimestamp(self.t, KST).replace(hour=16, minute=5).timestamp(); self.k.px[CODE] = 49000; self.k.part = 0; self.fill("SELL", 10, 49000); self.go(61, 30); self.assertEqual({s[3] for s in self.k.sent if s[0] == "SELL"}, {49000.0})
    def test_a_purchase_near_the_upper_limit_does_not_ask_above_it(self):
        self.k.px[CODE] = 90900; self.fill("BUY", 5, 90900); self.go(2, 2); self.assertEqual(self.k.sent[0][3], 91000.0)
    def test_the_log_says_names(self):
        self.bought(targets=[], stop=0); self.k.mode = "REFUSE"; self.fill("SELL", 10, 69000); self.go(5, 3); self.assertIn("삼성전자 실매도 주문 거절", self.logs()); self.assertNotIn("005930", self.logs())
    def test_a_strategy_ledger_begun_again_is_followed(self):
        self.bought(targets=[], stop=0); self.fill("SELL", 10, 71000); self.go(5, 8); [self.led["trend"].execute("DELETE FROM " + t) for t in ("executions", "positions")]; self.go(20, 2); self.fill("BUY", 7, 70000); self.go(5, 4); self.assertEqual(self.held(), {"trend:1": 7.0}); self.fill("SELL", 7, 69000); self.go(5, 8); self.assertEqual(self.held(), {})


class Lost(Base):
    """Orders whose answer never came."""
    def test_a_list_that_misses_a_line_does_not_lose_the_shares(self):
        self.k.mode = "LOST_PLACED"; self.fill("BUY", 4, 70000); self.go(); self.k.mode = ""; (ident, no), = self.k.lost.items(); self.k.lost.clear()
        self.go(20, 4); self.assertEqual(self.x.q("SELECT state FROM orders")[0][0], "UNCLEAR")      # the account holds them: the list must be wrong
        self.k.lost[ident] = no; self.go(20, 2); self.assertEqual(self.held(), {"trend:1": 4.0})
    def test_a_waiting_sale_the_list_misses_is_not_forgotten(self):
        k = Kiwoom(B.STOCK, 1); self.x.cx.close(); self.k = k; old = S.exits; self.addCleanup(setattr, S, "exits", old); S.exits = lambda root: {"trend:1": dict(targets=[], stop=65000.0, now=70000)}
        self.x = T.Trader(self.home, self.root, {"stock": k, "coin": self.u, "perp": self.p}, clock=lambda: self.t); self.x.step(); real = k.sell
        def cut(*a, **o): real(*a, **o); raise B.Unclear("Timeout")
        self.fill("BUY", 10, 70000); k.sell = cut; self.go(20, 2); k.sell = real; (no, w), = k.wait.items(); ident = self.x.q("SELECT ident FROM orders WHERE rest=1")[0][0]
        self.go(20, 4); self.assertEqual(self.x.q("SELECT state FROM orders WHERE rest=1")[0][0], "UNCLEAR"); self.assertEqual(len(k.wait), 1)
        k.lost[ident] = no; self.go(20, 2); self.assertEqual([(o["no"], o["state"]) for o in self.x.resting()], [(no, "SENT")]); self.fill("SELL", 10, 69000); self.go(2, 6); self.assertEqual((self.held(), k.wait, k.held[CODE]), ({}, {}, 0))
    def test_two_of_the_same_size_are_told_apart_by_price(self):
        row = lambda no, p, c: {"ord_no": no, "ord_qty": "1", "io_tp_nm": "현금매도", "ord_uv": p, "cond_uv": c}
        k = B.Kiwoom("K", "S", object()); k._orders = lambda code, at: [row("0000013", "0000200500", "0000207000"), row("0000014", "0000225000", "0000000000")]
        self.assertEqual([k.find(CODE, "SELL", 1, "", [], 0, *w) for w in ((200500.0, 207000.0), (225000.0, 0.0), (230000.0, 0.0))], ["13", "14", None]); self.assertEqual(k.find(CODE, "SELL", 2, "", [], 0, 225000.0, 0.0), "")


class Plans(Base):
    """The prices read from the ledgers are the ones the engine itself uses."""
    def sql(self, k, *q): [self.led[k].execute(x) for x in q]
    def test_trend_and_ma_stages(self):
        r = "CREATE TABLE nl1118_resting_sells(position_id,stage,market,limit_price,original_qty,order_qty,status)"
        self.sql("trend", "DROP TABLE positions", "CREATE TABLE positions(id,entry,mark,status)", r, "INSERT INTO positions VALUES(1,10000,10100,'TREND_OPEN'),(2,10000,10100,'TREND_OPEN'),(3,10000,10100,'TREND_OPEN'),(4,10000,1,'CLOSED')")
        for i, a, b in ((1, "RESTING", "RESTING"), (2, "FILLED", "RESTING"), (3, "FILLED", "FILLED"), (4, "FILLED", "FILLED")): self.sql("trend", f"INSERT INTO nl1118_resting_sells VALUES({i},1,'stock','10300','10','3','PAPER_{a}'),({i},2,'stock','10506','10','4','PAPER_{b}')")
        e = S.exits(self.root); self.assertEqual({k: (v["targets"], round(v["stop"])) for k, v in e.items()}, {"trend:1": ([(10300.0, .7), (10506.0, .3)], 8500), "trend:2": ([(10506.0, .3)], 10100), "trend:3": ([], 10300)})
    def test_close_and_news(self):
        self.sql("close", "CREATE TABLE positions(id,entry_price,last_price,first_sold,break_even_armed,status)", "INSERT INTO positions VALUES(1,10000,10050,0,0,'OPEN'),(2,10000,10050,0,1,'OPEN')")
        self.sql("news", "CREATE TABLE news_positions(id,entry_price,scen_json,qty,qty_open,tp1_price,tp_pct,partial_done,tp1_reached,stop_price,mark,status,peak,trail_pct)", "INSERT INTO news_positions VALUES(1,10000,'{}',10,10,0,14.0,0,0,9500,10000,'OPEN',10900,3.0),(2,10000,'{}',10,5,0,14.0,1,1,9500,10000,'OPEN',10200,3.0),(3,10000,'{}',10,5,0,14.0,1,1,9500,11000,'OPEN',12000,3.0)")
        e = {k: (v["targets"], v["stop"]) for k, v in S.exits(self.root).items()}; self.assertEqual(e, {"close:1": ([(10120.0, 0.0)], 9800.0), "close:2": ([(10120.0, 0.0)], 10000.0), "news:1": ([(11400, .5)], 9500.0), "news:2": ([], 10000.0), "news:3": ([], 11640.0)})
    def test_supply_demand(self):
        for stage, peak, want in (("NORMAL", 0, ([(10400.0, .8), (10712.0, .4)], 0)), ("PROTECTED", 10450, ([(10712.0, .4)], 10200.0)), ("PROTECTED", 10700, ([(10712.0, .4)], 10379.0)), ("TRAILING_FINAL", 10800, ([], 10400.0)), ("TRAILING_FINAL", 12000, ([], 11400.0))):
            self.gmo.update(buy_fills=[{"time": self.iso(), "code": "039030", "qty": 10, "price": 10000}], positions={"039030": {"qty": 10, "total_qty": 10, "entry_price": 10000.0, "first_profit_target": .04, "stage": stage, "protected_peak": peak}}); self.save_gmo()
            (k, v), = S.exits(self.root).items(); self.assertEqual((k, [(round(a, 6), round(b, 6)) for a, b in v["targets"]], v["stop"]), ("gmo:039030@" + self.iso(), *want))
    def test_the_same_numbers_as_the_engine(self):
        from artitrade_pc import core; c = str(core.prepare_core()); sys.path[:0] = [c] if c not in sys.path else []      # the engine's own files, unpacked
        import at_close_engine as C, new_legacy_1118_policy as P; from projectgmo.engine import Settings
        p, c = C.POLICY["CLOSE"], Settings(); self.assertEqual((p["first"], p["stop"], p["sessions"]), (1.2, 2.0, 2)); self.assertEqual((c.first_sell_fraction, c.second_sell_fraction, c.second_target_up, c.entry_profit_floor, c.peak_trail, c.third_trail), (.2, .4, .03, .02, .03, .05)); self.assertEqual((P.FIRST_SHARE, P.SECOND_SHARE), (.30, .35))


class CoinTarget(Base):
    """FILL: its +3 % sale waits at Upbit from the purchase on."""
    C = "KRW-XRP"
    def setUp(self):
        super().setUp(); self.u.open_sale = {}; self.led["unified"].execute("DELETE FROM u_positions"); u = self.u
        def sell(s, q, ident, limit, venue, **o):
            if o.get("rest"): no = "R%d" % len(u.open_sale); u.open_sale[no] = (s, float(q), float(limit)); u.orders[no] = (0.0, 0.0); return no
            self.assertFalse(u.open_sale); return Fake.sell(u, s, q, ident, limit, venue, **o)
        def cancel(s, no, venue=""): u.open_sale.pop(no); u.cancelled.append(no)
        u.sell, u.cancel, u.px[self.C] = sell, cancel, 1000.0
        self.led["unified"].execute("INSERT INTO u_positions(id,sleeve,market,entry_at,entry,size,perp,side,lev,limit_price) VALUES(1,'FILL',?,?,1000,300000,0,'LONG',1,1030)", (self.C, self.t)); self.go(2, 4)
    def sells(self): return [s for s in self.u.sent if s[0] == "SELL"]
    def test_it_waits_and_when_met_nothing_is_sold_twice(self):
        (no, (s, q, px)), = self.u.open_sale.items(); self.assertEqual((s, px, q), (self.C, 1030.0, self.held()["unified:1"])); self.u.open_sale.clear(); self.u.cancelled.append(no)
        self.u.held[s] -= q; self.u.orders[no] = (q, px); self.go(); self.assertEqual(self.held(), {}); self.led["unified"].execute("UPDATE u_positions SET exit_at=?,exit_price=1030,exit_kind='TP'", (self.t,)); self.go(2, 4); self.assertEqual(self.sells(), [])
    def test_after_24_hours_it_is_taken_back_and_sold(self):
        self.led["unified"].execute("UPDATE u_positions SET exit_at=?,exit_price=990,exit_kind='TIME_24H'", (self.t,)); self.go(2, 5); self.assertEqual((self.held(), self.u.open_sale, len(self.sells())), ({}, {}, 1))
    def test_cancelled_by_the_owner_it_is_left_alone_for_ten_minutes(self):
        no = next(iter(self.u.open_sale)); self.u.cancel(self.C, no); self.go(2, 5); self.assertEqual(self.u.open_sale, {}); self.go(601, 2); self.assertEqual(len(self.u.open_sale), 1)
    def test_the_engines_own_target(self):
        import unified_strategy_config_v040 as C; self.led["unified"].execute("UPDATE u_positions SET limit_price=NULL"); self.assertAlmostEqual(S.coin_exits(self.root)["unified:1"]["targets"][0][0], 1000 * (1 + C.FILL_TARGET_PCT))


class Socket:
    """The engine's connection: answers every registration in order, without the group (as Kiwoom may)."""
    def __init__(self, bad=()): self.sent, self.inbox, self.bad = [], [], bad
    async def send(self, s):
        d = json.loads(s); self.sent.append(d)
        if d["trnm"] == "REG": self.inbox.append(json.dumps({"trnm": "REG", "return_code": 1 if d["grp_no"] in self.bad else 0, "return_msg": ""}))
    async def recv(self): return self.inbox.pop(0)


class Line(unittest.TestCase):
    def run_line(self, bad=()):
        class Runner:
            async def _register_subscriptions(self, ws, replace=False): await ws.send(json.dumps({"trnm": "REG", "grp_no": "1"}))
        news, ws = N.Notices(lambda: T0), Socket(bad); N.share(Runner, news); got = []
        async def go():
            await Runner()._register_subscriptions(ws); await Runner()._register_subscriptions(ws, True)
            ws.inbox += ['{"trnm":"REAL","data":[{"type":"00","item":"005930","values":{"9203":"0000018","9001":"A005930","913":"체결","900":"1","902":"0","903":"70000","907":"1"}}]}', '{"trnm":"REAL","data":[{"type":"00","values":7}]}', '{"trnm":"REAL","data":[{"type":"0B","item":"005930"}]}', "not json \"type\":\"00\""]
            while ws.inbox: got.append(await ws.recv())
        asyncio.run(go()); return news, ws, got
    def test_our_request_is_made_once_and_its_answer_never_reaches_the_engine(self):
        for bad in ((), ("5",)):
            news, ws, got = self.run_line(bad); self.assertEqual([d["grp_no"] for d in ws.sent], ["1", "5", "1"]); self.assertEqual(len([g for g in got if '"REG"' in g]), 2); self.assertTrue(all('"return_code": 0' in g for g in got if '"REG"' in g)); self.assertEqual((news.heard, len(got)), (not bad, 6)); self.assertEqual(news.drain()[0][0]["no"], "18")
    def test_a_refused_price_feed_still_reaches_the_engine(self):
        _, _, got = self.run_line(("1",)); self.assertEqual(sum('"return_code": 1' in g for g in got), 2)


if __name__ == "__main__": unittest.main()
