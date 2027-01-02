"""Numbers on the real-account screens worked out by hand, and things that must be said aloud: defects planted there had slipped through (2027-01-02)."""
import os
import tempfile
import unittest

from artitrade_pc.live import brokers as B, overlay as O, trader as T
from tests.test_live_edition import Base, Coin, T0
from tests.test_live_rest import CODE, Odd, RestBase

Odd_ = {k: v for k, v in Odd.__dict__.items() if not k.startswith("test") and k not in ("__dict__", "__weakref__", "__doc__", "__module__")}

Coin_ = {k: v for k, v in Coin.__dict__.items() if not k.startswith("test") and k not in ("__dict__", "__weakref__", "__doc__", "__module__")}


class Numbers(Base):
    def led_of(self, k="trend", m="stock", positions=(), **more):
        names = {"trend": "executions"}
        ex = [dict(id=r[0], position_id=r[1], tf="30m", code=r[2], symbol=r[2], at=r[3], side=r[4], qty=r[5], price=r[6]) for r in self.led[k].execute("SELECT * FROM " + names[k])]
        r = O.apply({m: {k: {"ledger": {"positions": list(positions), "executions": ex, "accounts": [{"tf": "30m", "seed": 2000000, "cash": 1}], "performance_by_frame": {"30m": {}}, **more}}}, "coin" if m == "stock" else "stock": {}}, self.x)
        return r[m][k]["ledger"]
    def test_one_gain_and_one_loss(self):
        """Bought 20 at 60,300 and 10 at 50,200 (half a percent above the signal); sold at 66,000 and 45,000. Fee 0.015 % each way, tax 0.2 % on sales."""
        self.fill("BUY", 20, 60000); self.fill("BUY", 10, 50000, pos=2, code="000660"); self.go(2, 2); self.k.px.update({"005930": 66000, "000660": 45000}); self.fill("SELL", 20, 66000); self.fill("SELL", 10, 45000, pos=2, code="000660"); self.go(25, 3)
        led = self.led_of(); rows = {(e["code"], e["side"]): e for e in led["executions"]}; cost = 20 * 60300 * 1.00015, 10 * 50200 * 1.00015; net = 20 * 66000 * (1 - .00215) - cost[0], 10 * 45000 * (1 - .00215) - cost[1]
        a, b, c = rows["005930", "SELL"], rows["000660", "SELL"], rows["005930", "BUY"]
        for r, n, px, g, paid in ((a, 20, 66000, net[0], cost[0]), (b, 10, 45000, net[1], cost[1])):
            self.assertEqual((r["qty"], r["sell_qty"], r["price"], r["fees"], r["fee"], r["tax"]), (n, n, px, round(n * px * .00015), round(n * px * .00015), round(n * px * .002)))
            self.assertEqual((r["net_profit"], r["net_pnl"], r["net_realized"]), (round(g),) * 3); self.assertAlmostEqual(r["realized_pct"], g / paid * 100, places=6); self.assertAlmostEqual(r["buy_price"], paid / n, places=6)
        self.assertEqual((c["qty"], c["buy_qty"], c["buy_price"], c["fees"], c["tax"]), (20, 20, 60300, round(20 * 60300 * .00015), 0))
        (p,) = led["performance_by_frame"].values(); self.assertEqual((led["realized_pnl"], led["win_rate"], led["positions_count"], p["win_rate"], p["closed_count"], p["bought_count"], p["realized_won"]), (round(sum(net)), 50.0, 0, 50.0, 2, 2, round(sum(net))))
        self.assertEqual(led["accounts"][0]["cash"], 2000000 + round(sum(net)))
    def test_a_trade_that_earned_nothing_is_no_win(self):
        self.fill("BUY", 1, 50000); self.go(2, 2); self.k.px["005930"] = 50000; self.fill("SELL", 1, 50000); self.go(25, 2); self.x.cx.execute("UPDATE orders SET gain=0 WHERE side='SELL'"); self.go(); led = self.led_of(); self.assertEqual((led["win_rate"], next(iter(led["performance_by_frame"].values()))["win_rate"]), (0.0, 0.0))
    def test_what_is_held_and_its_entry_quantity(self):
        self.fill("BUY", 20, 60000); self.go(2, 2); self.k.px["005930"] = 63000; self.go(61, 2); p = self.led_of(positions=[dict(id=1, tf="30m", code="005930", name="x", qty=33, entry_qty=33)])["positions"][0]
        net = 20 * 63000 * (1 - .00215) - 20 * 60300 * 1.00015; self.assertEqual((p["qty"], p["entry_qty"], p["engine_qty"], p["last_price"], p["unrealized_pnl"]), (20, 20, 33, 63000, round(net))); self.assertAlmostEqual(p["unrealized_pct"], net / (20 * 60300 * 1.00015) * 100, places=6)
    def test_without_an_account_part_nothing_is_changed(self): self.assertEqual((O.apply({"stock": {}, "coin": {}}, None), O.apply(None, self.x)), ({"stock": {}, "coin": {}}, None))


class Said(Base):
    def text(self): return " | ".join(r["text"] for r in self.x.q("SELECT text FROM log ORDER BY rowid"))
    def test_a_filled_order_is_never_called_unfilled(self):
        self.fill("BUY", 20, 60000); self.go(20, 3); self.assertEqual(self.held(), {"trend:1": 20.0}); self.assertNotIn("체결 없음", self.text()); self.k.part = 0; self.fill("BUY", 2, 60000, pos=2, code="000660"); self.go(20, 3); self.assertEqual(self.text().count("실매수 체결 없음"), 1)
    def test_a_lost_answer_and_a_sale_by_hand(self):
        self.k.mode = "LOST_PLACED"; self.fill("BUY", 20, 60000); self.go(); self.k.mode = "OK"; self.assertIn("답을 받지 못해", self.text()); self.go(3, 3); self.k.held["005930"] = 5; self.go(61, 8); self.assertEqual(self.held(), {"trend:1": 5.0}); self.assertIn("직접 파셨거나", self.text())
        self.assertAlmostEqual(self.x.q("SELECT cost FROM positions")[0][0], 5 * 60300 * 1.00015, places=2)
    def test_two_strategies_share_what_was_sold_by_hand(self):
        self.fill("BUY", 10, 60000); self.fill("BUY", 10, 60000, pos=2); self.go(2, 3); self.go(20, 2); self.k.held["005930"] = 6; self.go(61, 8); self.assertEqual(list(self.held().values()), [6.0]); self.assertAlmostEqual(self.x.q("SELECT SUM(cost) c FROM positions")[0][0], 6 * 60300 * 1.00015, places=2)
    def test_an_unreadable_ledger(self): self.led["trend"].execute("DROP TABLE executions"); self.led["trend"].commit() if hasattr(self.led["trend"], "commit") else None; self.go(); self.assertIn("원장을 못 읽음", self.text())
    def test_after_the_close_each_try_goes_one_percent_lower(self):
        self.fill("BUY", 20, 60000); self.go(2, 2); self.k.px["005930"] = 60000; self.t = T0 + 7 * 3600; self.k.part = 0; self.fill("SELL", 20, 60000); self.go(1); self.go(25, 6)
        px = [s[3] for s in self.k.sent if s[0] == "SELL"]; self.assertEqual(px[:3], [59400.0, 58800.0, 58200.0])


class Opposite(Coin_ and type("C", (Base,), Coin_)):
    def test_the_other_direction_of_the_same_contract_is_not_bought(self):
        self.p.px["XRPUSDT"] = .7; self.up(1, "LOW20", "KRW-XRP", .7, 700000, 1, "SHORT"); self.go(2, 2); n = len(self.p.sent); self.up(2, "PERP_FLUSH", "KRW-XRP", .7, 700000, 1, "LONG"); self.go(2, 3); self.assertEqual((len(self.p.sent), list(self.held())), (n, ["unified:1"]))
        self.assertIn("반대 방향", self.x.q("SELECT note FROM seen WHERE verdict='SKIP'")[0][0])



class Hidden(Odd_ and type("R", (RestBase,), Odd_)):
    def test_the_owners_own_sale_does_not_hide_shares_just_bought(self):
        """He sells 10 by hand while 20 are being bought, of which only 12 are listed so far."""
        self.bought(targets=[], stop=0); self.buying("SENT", 20, 12); self.k.held[CODE] = 20; show = self.k.filled; self.k.filled = lambda c, n, *a, **k: (12.0, 70000.0, False) if n == "900" else show(c, n, *a, **k)
        self.go(8, 5); self.assertEqual(self.x.q("SELECT state FROM orders WHERE id=900")[0][0], "SENT"); self.k.filled = lambda c, n, *a, **k: (20.0, 70000.0, False) if n == "900" else show(c, n, *a, **k); self.go(8, 3); self.go(61, 8); self.assertEqual(self.held(), {"close:9": 20.0})
    def test_a_sale_on_its_way_does_not_hide_a_buy_whose_answer_was_lost(self):
        self.bought(targets=[], stop=0); self.buying("UNCLEAR", 10); self.k.find = lambda *a, **k: ""
        self.x.q("INSERT INTO orders(id,ident,pos,row,market,venue,symbol,side,qty,price,rate,rest,engine_price,reason,sent,state,no,filled,avg,cost,gain,note,kind,cond) VALUES(901,'y','trend:1','','stock','KRX',?,'SELL',10,0,1,0,70000,'t',?,'SENT','901',0,0,0,0,'','',0)", CODE, self.t); show = self.k.filled
        self.k.filled = lambda c, n, *a, **k: (0.0, 0.0, False) if n == "901" else show(c, n, *a, **k); self.t += 24; self.go(2, 3); self.x.q("UPDATE orders SET sent=? WHERE id=901", self.t); self.t += 8; self.go(2, 2); self.assertEqual(self.x.q("SELECT state FROM orders WHERE id=900")[0][0], "UNCLEAR")

    def test_a_waiting_sale_nobody_could_read_is_not_taken_for_the_owners(self):
        """The stop of one strategy sold 10; for a quarter of an hour the order lists cannot be read. The other strategy's 20 of the same stock stay in the book and the profit is the true one."""
        self.buying("SENT", 20); self.k.held[CODE] = 20; self.k.orders["900"] = (20.0, 70000.0); self.go(8, 3); self.x.q("UPDATE positions SET opened=opened-999 WHERE id='close:9'"); self.bought(targets=[]); no = self.no("S"); self.assertEqual(self.held(), {"close:9": 20.0, "trend:1": 10.0})
        self.k.held[CODE] -= 10; self.k.wait.pop(no); show, still = self.k.filled, self.k.resting
        def dead(*a, **k): raise OSError("down")
        self.k.filled = self.k.resting = dead; self.go(20, 45); self.assertEqual(self.held(), {"close:9": 20.0, "trend:1": 10.0}); self.assertIn("실계좌 수량이 기록보다 적음", self.x.held_back("stock"))
        self.k.filled, self.k.resting = show, still; self.k.orders[no] = (10.0, 59000.0); self.go(20, 5); self.assertEqual(self.held(), {"close:9": 20.0}); self.assertLess(self.x.q("SELECT realized FROM positions WHERE id='trend:1'")[0][0], 0); self.assertEqual(self.x.held_back("stock"), "")
    def test_the_owners_sale_beside_a_waiting_sale_is_still_seen(self):
        self.bought(targets=[]); self.x.q("UPDATE positions SET qty=15 WHERE id='trend:1'"); self.k.held[CODE] = 15; self.go(20, 2); self.k.held[CODE] = 12; self.go(20, 20); self.assertEqual(self.held(), {"trend:1": 12.0}); self.assertEqual(self.x.held_back("stock"), "")


class Wires(unittest.TestCase):
    def net(self, *answers):
        from tests.test_live_wire import Net
        return Net(*answers)
    def test_a_waiting_sale_without_a_trigger_is_a_plain_limit_order(self):
        """Left out, the trigger is none: an order meant to wait at the target must never become a stop order."""
        n = self.net((200, {"ord_no": "0000007"})); k = B.Kiwoom("a", "b", n); k.GAP, k.token, k.until = {}, "t", 9e12; self.assertEqual(k.sell("005930", 3, "I", 70000, rest=True), "7"); b = n.calls[0][1]["json"]; self.assertEqual((b["trde_tp"], b["ord_uv"], b["cond_uv"], b["ord_qty"]), ("0", "70000", "", "3"))
        n = self.net((200, {"ord_no": "0000008"})); k = B.Kiwoom("a", "b", n); k.GAP, k.token, k.until = {}, "t", 9e12; k.sell("005930", 3, "I"); b = n.calls[0][1]["json"]; self.assertEqual((b["trde_tp"], b["ord_uv"]), ("3", ""))
    def test_a_futures_order_answered_without_its_number_is_known_by_ours(self):
        b = B.Bybit("a", "b"); b._call = lambda *a, **k: {}; self.assertEqual(b._order("XRPUSDT", "Buy", 1, "MINE"), "MINE")
    def test_one_odd_quote_does_not_hide_the_others(self):
        u = B.Upbit("a", "b", self.net((200, [{"error": 1}, {"market": "KRW-BTC", "trade_price": 5}]))); self.assertEqual(u.prices(["KRW-BTC"]), {"KRW-BTC": 5.0})


class Shares(Base):
    """Who keeps what when the account and the book differ, and that a half sale of a coin comes to an end."""
    def have(self, *rows, market="coin", symbol="XRP"):
        for i, (qty, cost) in enumerate(rows, 1): self.x.position("unified:%d" % i, "unified", symbol, symbol, market, False, 1.0); self.x.q("UPDATE positions SET qty=?,cost=?,entry=?,opened=? WHERE id=?", qty, cost, cost / qty, self.t + i, "unified:%d" % i)
    def test_what_is_missing_is_taken_from_the_oldest_and_then_the_next(self):
        self.have((10, 1000), (10, 3000)); self.x.settle("coin", "XRP", 6.0); self.assertEqual(self.held(), {"unified:2": 6.0}); self.assertEqual([r["cost"] for r in self.x.q("SELECT cost FROM positions ORDER BY id")], [0, 1800])
        self.x.settle("coin", "XRP", 5.0); self.assertEqual(self.held(), {"unified:2": 5.0})
    def test_a_report_of_more_than_was_ordered_is_not_booked(self):
        self.x.position("unified:1", "unified", "XRP", "XRP", "coin", False, 1.0); self.x.send("unified:1", None, "2", "coin", "ALWAYS", "XRP", "BUY", 10.0, 700.0, 700.0, "")
        self.x.fill(self.x.q("SELECT * FROM orders")[0], 12.0, 700.0); self.assertEqual(self.held(), {"unified:1": 10.0})
    def test_half_of_an_odd_coin_amount_is_sold_once_and_done(self):
        self.have((0.12345679, 9000)); self.u.held["XRP"], self.u.px["XRP"] = 0.12345679, 200000.0; self.assertTrue(self.x.force("unified", "1", "XRP", 50)); self.go(30, 6)
        self.assertEqual(([s[:3] for s in self.u.sent], [r["state"] for r in self.x.q("SELECT state FROM tasks")]), ([("SELL", "XRP", 0.06172839)], ["DONE"]))
    def test_a_good_book_is_never_replaced_by_its_older_copy(self):
        self.x.keep_copy(); self.have((10, 1000)); self.x.cx.close(); self.x = self.make(); self.assertEqual(self.held(), {"unified:1": 10.0}); self.assertEqual(list(self.home.glob("**/broken_*")), [])
    def test_coins_gone_from_the_account_are_given_up_after_three_minutes_not_before(self):
        self.have((10, 7000)); self.u.held["XRP"], self.u.px["XRP"] = 10.0, 700.0; self.go(30, 3); self.u.held["XRP"] = 4.0; self.go(10, 16); self.assertEqual(self.held(), {"unified:1": 10.0}); self.go(10, 12); self.assertEqual(self.held(), {"unified:1": 4.0})


class StockOff(unittest.TestCase):
    """Owner 2027-01-02: 실전 trades coins only for now. Even with Kiwoom keys saved nothing of it may reach Kiwoom."""
    def started(self, live, stock):
        import json
        from unittest import mock
        from artitrade_pc import edition, host as H, live as L
        seen = {}; eng = mock.Mock(); eng.start.side_effect = lambda root, *k: seen.update(engine=k) or json.dumps({"ok": True, "started": True, "live_enabled": {"stock": False, "coin": False}})
        keys = {"kiwoom_key": "K", "kiwoom_secret": "KS", "upbit_access": "U", "upbit_secret": "US", "bybit_key": "B", "bybit_secret": "BS"}; h = H.EngineHost(mock.Mock(get=lambda: dict(keys)))
        with tempfile.TemporaryDirectory() as d, mock.patch.dict("os.environ", {"ARTITRADE_PC_HOME": d}), mock.patch.dict("sys.modules", {"at_close_store": mock.Mock()}), mock.patch.object(edition, "LIVE", live), mock.patch.object(edition, "LIVE_STOCK", stock), mock.patch.object(H.core, "prepare_core", lambda: d), mock.patch.object(H.shims, "install"), \
                mock.patch.object(H.guard, "verify"), mock.patch.object(H.guard, "mandatory_fresh_start_pending", lambda: False), mock.patch("importlib.import_module", lambda n: eng), mock.patch("artitrade_pc.importer.apply_pending"), mock.patch.object(L, "prepare"), mock.patch.object(L, "start", lambda a, b, k: seen.update(orders=dict(k))):
            os.environ.pop("ARTITRADE_DISABLE_NEWS_RUNNER", None); h.start(); seen["news"] = os.environ.get("ARTITRADE_DISABLE_NEWS_RUNNER") != "1"
        return seen
    def test_no_kiwoom_key_reaches_the_engine_or_the_orders(self):
        s = self.started(True, False); self.assertEqual(s["engine"][:4], ("", "", "U", "US")); self.assertEqual([s["orders"][k] for k in ("kiwoom_key", "kiwoom_secret", "upbit_access", "bybit_key")], ["", "", "U", "B"]); self.assertFalse(s["news"]); self.assertFalse(B.Kiwoom("", "", session=1).ready())
    def test_switched_on_it_is_all_there(self): s = self.started(True, True); self.assertEqual((s["engine"][:2], s["orders"]["kiwoom_key"]), (("K", "KS"), "K")); self.assertTrue(s["news"])
    def test_the_paper_program_keeps_its_stocks(self): s = self.started(False, False); self.assertEqual(s["engine"][:4], ("K", "KS", "U", "US")); self.assertNotIn("orders", s)
    def test_off_by_default_and_said_so(self):
        from artitrade_pc import edition, system_probe as PR
        self.assertFalse(edition.LIVE_STOCK); t = PR.live_links_text({"live_links": {"키움": {"key": False}, "업비트": {"key": False}}}); self.assertEqual(t, "키움 · 꺼 둠\n업비트 · 키 미저장")


if __name__ == "__main__": unittest.main()
