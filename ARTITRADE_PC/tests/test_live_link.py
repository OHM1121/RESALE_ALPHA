"""실전 0.0.1: what joins the strategies and the real account (owner 2027-01-02): a signal is seen at once, a holding that was never bought leaves the strategy, the owner's sell button always reaches the account."""
import json, threading, time, unittest
import os, sys; sys.path[:0] = [os.path.dirname(os.path.abspath(__file__)), os.path.dirname(os.path.dirname(os.path.abspath(__file__)))]
from unittest import mock

from test_live_edition import Base, S, T, T0, B
from artitrade_pc import bridge as BR, edition, live


class Link(Base):
    def setUp(self):
        super().setUp(); self.dropped = []; self.x.drop = lambda *a: self.dropped.append(a)
        self.led["trend"].executescript("DROP TABLE positions;CREATE TABLE positions(id INTEGER PRIMARY KEY,symbol,name,qty,status)")
    def believe(self, pos=1, qty=20, code="005930", status="TREND_OPEN"): self.led["trend"].execute("INSERT OR REPLACE INTO positions VALUES(?,?,'삼성전자',?,?)", (pos, code, qty, status))
    def fill(self, side, qty, price, pos=1, code="005930", at=None):
        self.led["trend"].execute("INSERT INTO executions(position_id,symbol,at,side,qty,price,reason) VALUES(?,?,?,?,?,?,'R')", (pos, code, self.iso(at), side, qty, price))

    def test_a_buy_the_account_could_not_make_leaves_the_strategy(self):
        self.k.cash = 0; self.believe(); self.fill("BUY", 20, 60000); self.go(); self.assertEqual(self.verdicts(), ["SKIP"]); self.go(10, 5); self.assertEqual(self.dropped, [])
        self.go(10, 3); self.assertEqual(self.dropped, [("trend", "1", "005930", "20")]); self.go(10, 3); self.assertEqual(len(self.dropped), 1); self.go(10, 5); self.assertEqual(len(self.dropped), 2)
        self.believe(status="CLOSED"); self.go(10, 20); self.assertEqual(len(self.dropped), 2)
    def test_a_real_holding_is_never_dropped(self):
        self.believe(); self.fill("BUY", 20, 60000); self.go(10, 30); self.assertEqual((self.held(), self.dropped), ({"trend:1": 20.0}, []))
    def test_half_a_buy_is_a_holding_too(self):
        self.k.part = .5; self.believe(); self.fill("BUY", 20, 60000); self.go(10, 30); self.assertEqual((self.held(), self.dropped), ({"trend:1": 10.0}, []))
    def test_an_order_without_an_answer_is_waited_for(self):
        self.k.mode = "LOST_PLACED"; self.k.find = lambda *a, **k: None; self.believe(); self.fill("BUY", 20, 60000); self.go(10, 30); self.assertEqual(self.dropped, [])
    def test_what_the_owner_sold_himself_leaves_the_strategy_later(self):
        self.believe(); self.fill("BUY", 20, 60000); self.go(); self.go(); self.k.held.clear(); self.k.held["000660"] = 3; self.go(20, 30); self.assertEqual((self.held(), self.dropped[0][:3]), ({}, ("trend", "1", "005930")))
    def test_nothing_is_dropped_while_the_account_cannot_be_judged(self):
        self.k.cash = 0; self.believe(); self.fill("BUY", 20, 60000); self.go(); self.k.keys = False; self.go(10, 20); self.assertEqual(self.dropped, []); self.k.keys = True
        self.t = T0 + 12 * 3600; self.go(10, 20); self.assertEqual(self.dropped, [])
    def test_holdings_of_an_older_ledger_are_neither_bought_nor_kept_and_the_owners_own_stay(self):
        self.x.cx.close(); [f.unlink() for f in self.home.glob("live_orders*")]; self.k.held["005930"] = 30; self.believe(); self.fill("BUY", 20, 60000); self.x = self.make(); self.x.drop = lambda *a: self.dropped.append(a); self.go(2, 2)
        self.assertEqual((self.verdicts(), self.k.sent), (["OLD"], [])); self.go(10, 9); self.assertEqual(self.dropped[0], ("trend", "1", "005930", "20")); self.believe(status="CLOSED"); self.fill("SELL", 20, 60000); self.go(10, 9); self.assertEqual((self.k.sent, self.k.held["005930"]), ([], 30))
    def test_every_ledger_is_read(self):
        self.led["ma"].execute("CREATE TABLE positions(id,code,qty,status)"); self.led["ma"].execute("INSERT INTO positions VALUES(4,'000001',7,'OPEN')"); self.led["close"].execute("CREATE TABLE positions(id,code,qty,status)")
        self.led["close"].execute("INSERT INTO positions VALUES(5,'000002',8,'OPEN')"); self.led["news"].execute("CREATE TABLE news_positions(id,code,qty_open,status)"); self.led["news"].execute("INSERT INTO news_positions VALUES(6,'000003',9,'OPEN')")
        self.led["unified"].execute("INSERT INTO u_positions(id,sleeve,market,entry_at,entry,size,perp) VALUES(7,'BULL','KRW-BTC',1,1e8,320000,0),(8,'LOW20','KRW-XRP',1,.7,7e5,1)"); self.believe(3, 2)
        self.gmo["buy_fills"].append({"code": "039030", "price": 294000, "qty": 2, "time": self.iso(), "purpose": "L1"}); self.gmo["positions"] = {"039030": {"qty": 2}, "1": {"qty": 0}}; self.save_gmo()
        self.assertEqual({k: v[2:] for k, v in S.still_open(self.root).items()}, {"trend:3": ("005930", "2", "stock"), "ma:4": ("000001", "7", "stock"), "close:5": ("000002", "8", "stock"), "news:6": ("000003", "9", "stock"),
                         "unified:7": ("KRW-BTC", "320000", "coin"), "unified:8": ("KRW-XRP", "700000.0", "perp"), "gmo:039030@" + self.iso(): ("039030", "2", "stock")})

    def test_the_sell_button_sells_what_is_really_held(self):
        self.believe(); self.fill("BUY", 20, 60000); self.go(); self.go(); self.assertTrue(self.x.force("trend", 1, "005930", 50)); self.assertTrue(self.x.force("trend", 1, "005930", 50)); self.go(); self.go()
        self.assertEqual((self.sent()[1:], self.held()), ([("SELL", "005930", 10.0)], {"trend:1": 10.0})); self.x.force("trend", 1, "005930", 100); self.go(); self.go(); self.assertEqual(self.held(), {})
        self.assertFalse(self.x.force("trend", 1, "005930", 100)); self.assertFalse(self.x.force("trend", 2, "000660", 100)); self.fill("SELL", 20, 60000); self.go(30, 3); self.assertEqual(len(self.k.sent), 3)
    def test_the_sell_button_at_night_sells_when_the_market_opens(self):
        self.believe(); self.fill("BUY", 20, 60000); self.go(); self.go(); self.t = T0 + 13 * 3600; self.x.force("trend", 1, "005930", 100); self.go(); self.assertEqual(len(self.k.sent), 1); self.t = T0 + 23 * 3600; self.go(25, 3); self.assertEqual((self.held(), self.x.view["log"]), ({}, []))
    def test_a_supply_demand_holding_is_found_by_its_stock(self):
        self.gmo["buy_fills"].append({"code": "039030", "price": 294000, "qty": 2, "time": self.iso(), "purpose": "L1"}); self.save_gmo(); self.go(); self.go(); self.assertTrue(self.x.force("gmo", -1, "039030", 100)); self.go(); self.go(); self.assertEqual(self.held(), {})
    def test_the_button_reaches_the_account_when_the_strategy_refuses(self):
        b = BR.Bridge.__new__(BR.Bridge); b.sell_outstanding, b.results, b._mod = 0, {}, lambda: object(); b._fresh_qty = lambda *a: ""; asked = []
        req = {"market": "stock", "strategy": "trend", "code": "005930", "position_id": 1, "percent": 100, "request_id": "r", "user_confirmed": True}
        for answer, real, ok, calls in (({"ok": False, "error": "FRESH_BID_MISSING"}, True, True, 1), ({"ok": False, "error": "X"}, False, False, 1), ({"ok": True, "status": "FILLED"}, True, True, 0)):
            asked.clear(); b._call = lambda *a, **k: dict(answer)
            with mock.patch.object(edition, "LIVE", True), mock.patch.object(live, "force", lambda r: asked.append(r) or real): res = b.manual_paper_sell(req)
            self.assertEqual((res["ok"], len(asked)), (ok, calls))

    def test_a_signal_is_seen_at_once(self):
        m = S.Marks(self.root); self.assertFalse(m.changed()); self.assertFalse(m.changed()); self.fill("BUY", 20, 60000); self.assertTrue(m.changed()); self.assertFalse(m.changed())
        self.gmo["fills"].append({}); self.save_gmo(); self.assertTrue(m.changed()); self.led["unified"].execute("INSERT INTO u_positions(id,size) VALUES(1,5)"); self.assertTrue(m.changed())
        self.led["unified"].execute("UPDATE u_positions SET size=9"); self.assertTrue(m.changed()); self.led["unified"].execute("UPDATE u_positions SET exit_at=9"); self.assertTrue(m.changed()); self.believe(); self.assertFalse(m.changed()); m.close()
    def test_the_order_leaves_within_half_a_second(self):
        import datetime as dt
        self.x.cx.close(); day = T0 - time.monotonic(); self.x = T.Trader(self.home, self.root, {"stock": self.k, "coin": self.u, "perp": self.p}, clock=lambda: day + time.monotonic()); self.x.start(); time.sleep(1.1)
        at = time.monotonic(); self.fill("BUY", 20, 60000, at=day + at)
        while not self.k.sent and time.monotonic() - at < 3: time.sleep(.01)
        took = time.monotonic() - at; self.x.halt.set(); self.x.thread.join(5); self.assertEqual(self.x.marks.cx, {}); self.assertEqual(self.sent(), [("BUY", "005930", 20.0)]); self.assertLess(took, .9)


if __name__ == "__main__": unittest.main()
