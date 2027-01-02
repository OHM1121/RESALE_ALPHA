"""실전 edition (0.0.1): no network, no keys. A fake broker stands for the exchange; the engine ledgers are made here with the real column names."""
import datetime as dt, json, os, pathlib, sqlite3, subprocess, sys, tempfile, unittest
from decimal import Decimal as D
ROOT = pathlib.Path(__file__).resolve().parents[1]; sys.path[:0] = [str(ROOT), str(ROOT.parent / "ARTITRADE_ANDROID/app/src/main/python")]
from artitrade_pc import model as M
from artitrade_pc.live import brokers as B, overlay as O, signals as S, trader as T

KST = S.KST
T0 = dt.datetime(2027, 1, 5, 10, 0, tzinfo=KST).timestamp()      # an ordinary trading day
BUY1 = ("BUY", "005930", 20.0)


class Fake:
    FEE, TAX = 0.00015, 0.002
    def amount(self, s, q): return D(int(D(str(q)) + D("0.000001"))) if self.MIN == 1 else D(str(q)).quantize(D("0.00000001"), B.ROUND_FLOOR)
    def price(self, s, p, up=False): return B.tick(p, self.TABLE, up)
    def prices(self, ss): return {s: self.px.get(s, 1400.0 if s == "KRW-USDT" else 0) for s in ss}
    def __init__(self, table, minimum, cash=1e8):
        self.TABLE, self.MIN, self.cash, self.held, self.orders, self.sent, self.mode, self.keys, self.part, self.hidden, self.lost, self.cancelled, self.px, self.venues, self.opts, self.open = table, minimum, cash, {}, {}, [], "OK", True, 1.0, False, {}, [], {}, [], [], set()
    def ready(self): return self.keys
    def account(self):
        if self.mode == "DOWN": raise B.Unclear("down")
        return self.cash, {s: (q, q, self.px.get(s, 0)) for s, q in self.held.items() if q}
    def _go(self, side, s, q, px, ident, venue, **o):
        self.sent.append((side, s, float(q), float(px), ident)); self.venues.append(venue); self.opts.append(o)
        if o.get("rest"): no = str(len(self.sent)); self.open.add(no); self.orders[no] = (0.0, 0.0); return no
        if self.mode == "REFUSE": raise B.Refused("장종료")
        if self.mode == "LOST_NOT_PLACED": raise B.Unclear("Timeout")
        no, n, p = str(len(self.sent)), float(q) * self.part, float(px or self.px.get(s, 0))
        self.held[s] = self.held.get(s, 0) + (n if side == "BUY" else -n); self.cash += (-1 if side == "BUY" else 1) * n * p; self.orders[no] = (n, p)
        if self.mode == "LOST_PLACED": self.lost[ident] = no; raise B.Unclear("Timeout")
        return no
    def buy(self, s, q, limit, ident, venue, **o): return self._go("BUY", s, q, limit, ident, venue, **o)
    def sell(self, s, q, ident, limit, venue, **o): return self._go("SELL", s, q, limit, ident, venue, **o)
    def cancel(self, s, no, venue=""): self.cancelled.append(no); self.open.discard(no)
    def touch(self, no): _, s, q, p, _ = self.sent[int(no) - 1]; self.open.discard(no); self.orders[no] = (q, p); self.held[s] = self.held.get(s, 0) + q; self.cash -= q * p
    def filled(self, s, no, ident, at=0): return (0.0, 0.0, False) if self.hidden else (*self.orders[no], no in self.cancelled)
    def find(self, s, side, q, ident, known, at=0, price=0, cond=0): return self.lost.get(ident, "")


class Base(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.TemporaryDirectory(ignore_cleanup_errors=True); d = pathlib.Path(self.d.name); self.home, self.root = d / "home", d / "led"; self.led = {}
        for k, f in S.FILES.items():
            (self.root / f).parent.mkdir(parents=True, exist_ok=True)
            if k != "gmo": self.led[k] = sqlite3.connect(str(self.root / f), isolation_level=None)
        c = "position_id,code,name,side,qty,price"
        self.led["trend"].executescript("CREATE TABLE positions(id INTEGER PRIMARY KEY,name);CREATE TABLE executions(id INTEGER PRIMARY KEY,position_id,symbol,at,side,qty,price,reason)")
        self.led["ma"].execute(f"CREATE TABLE executions(id INTEGER PRIMARY KEY,{c},ts,reason)"); self.led["close"].execute(f"CREATE TABLE executions(id INTEGER PRIMARY KEY,{c},ts,reason)"); self.led["news"].execute(f"CREATE TABLE news_executions(id INTEGER PRIMARY KEY,{c},filled_at,reason)")
        self.led["unified"].execute("CREATE TABLE u_positions(id INTEGER PRIMARY KEY,part_of,sleeve,market,entry_at,entry,size,exit_at,exit_price,exit_kind,mark,perp,side,lev,limit_price);CREATE TABLE u_state(key,value)".split(";")[0]); self.led["unified"].execute("CREATE TABLE u_state(key TEXT PRIMARY KEY,value)")
        self.gmo = {"buy_fills": [], "fills": [], "signals": {"039030": {"name": "이오테크닉스"}}}; self.save_gmo()
        self.t = T0; self.k, self.u, self.p = Fake(B.STOCK, 1), Fake(B.COIN, 5000), Fake([(D(0), D("0.0001"))], 5, 10000.0); self.p.FEE, self.p.TAX = .00055, 0; self.x = self.make(); self.x.step()
    def save_gmo(self): (self.root / S.GMO).write_text(json.dumps(self.gmo), encoding="utf-8")
    def make(self): return T.Trader(self.home, self.root, {"stock": self.k, "coin": self.u, "perp": self.p}, clock=lambda: self.t)
    def tearDown(self): self.x.cx.close(); [c.close() for c in self.led.values()]; self.d.cleanup()
    def iso(self, at=None): return dt.datetime.fromtimestamp(at or self.t, KST).isoformat()
    def fill(self, side, qty, price, pos=1, code="005930", at=None):
        self.led["trend"].execute("INSERT OR IGNORE INTO positions VALUES(?,'삼성전자')", (pos,)); self.led["trend"].execute("INSERT INTO executions(position_id,symbol,at,side,qty,price,reason) VALUES(?,?,?,?,?,?,'R')", (pos, code, self.iso(at), side, qty, price)); self.k.px[code] = price
    def go(self, s=2, n=1):
        for _ in range(n): self.t += s; self.x.step()
    def verdicts(self): return [r["verdict"] for r in self.x.q("SELECT verdict FROM seen ORDER BY rowid")]
    def held(self): return {r["id"]: r["qty"] for r in self.x.q("SELECT id,qty FROM positions WHERE qty>0")}
    def sent(self): return [s[:3] for s in self.k.sent]


class Copy(Base):
    def test_trades_as_soon_as_it_runs_and_after_a_restart(self):
        self.fill("BUY", 20, 60000); self.go(); self.assertEqual(self.k.sent[0][:4], BUY1 + (60300.0,)); self.go(); self.x.cx.close(); self.x = self.make()
        self.fill("BUY", 3, 50000, pos=2, code="000660"); self.go(); self.assertEqual(self.sent()[1], ("BUY", "000660", 3.0)); self.fill("SELL", 20, 61000); self.go(); self.go(); self.assertEqual(self.held(), {"trend:2": 3.0})
    def test_without_keys_nothing_is_sent(self):
        self.k.keys = False; self.fill("BUY", 20, 60000); self.go(); self.assertEqual((self.k.sent, self.verdicts()), ([], ["SKIP"]))
    def test_history_of_an_imported_ledger_is_not_bought(self):
        self.x.cx.close(); self.home = self.home / "b"; self.fill("BUY", 20, 60000); self.x = self.make(); self.go(); self.assertEqual((self.k.sent, self.verdicts()), ([], ["OLD"]))
    def test_partial_then_full_sale_and_profit(self):
        self.fill("BUY", 50, 50000); self.go(); self.go(); self.fill("SELL", 25, 55000); self.go(); self.go(); self.assertEqual(self.held()["trend:1"], 25.0); self.fill("SELL", 25, 56000); self.go(25); self.go(); self.assertEqual(self.held(), {})
        self.assertAlmostEqual(self.x.q("SELECT realized FROM positions")[0][0], 25 * 111000 * (1 - .00215) - 50 * 50200 * 1.00015, places=2)
    def test_old_fills_and_the_owners_own_shares_are_left_alone_and_cash_shrinks_the_buy(self):
        self.fill("BUY", 20, 60000, at=self.t - 90); self.go(); self.k.held["005930"] = 3; self.fill("BUY", 20, 60000, pos=3); self.go(); self.assertEqual((self.k.sent, self.verdicts()), ([], ["SKIP"] * 2)); self.fill("SELL", 20, 60000, pos=3); self.go(); self.assertEqual(self.k.sent, [])
        self.k.cash = 310000; self.fill("BUY", 20, 60000, pos=4, code="000660"); self.go(); self.assertEqual(self.sent(), [("BUY", "000660", 5.0)])
    def test_every_stock_strategy_reaches_the_account(self):
        for k, t, at in (("ma", "executions", "ts"), ("close", "executions", "ts"), ("news", "news_executions", "filled_at")):
            self.led[k].execute(f"INSERT INTO {t}(position_id,code,name,side,qty,price,{at},reason) VALUES(1,?,'N','BUY',2,10000,?,'R')", ({"ma": "000001", "close": "000002", "news": "000003"}[k], self.iso()))
        self.gmo["buy_fills"].append({"code": "039030", "price": 294000, "qty": 2, "time": self.iso(), "purpose": "L1"}); self.save_gmo(); self.go(); self.go()
        self.assertEqual(sorted(x.split(":")[0] for x in self.held()), ["close", "gmo", "ma", "news"]); self.gmo["fills"].append({"code": "039030", "price": 300000, "qty": 1, "time": self.iso(), "purpose": "TP"}); self.save_gmo(); self.go(); self.go(); self.assertEqual(self.k.sent[-1][:3], ("SELL", "039030", 1.0))
    def test_before_nine_orders_rest_on_nxt_and_are_cancelled(self):
        self.t = T0 - 2 * 3600 + 20; self.k.part = .5; self.fill("BUY", 20, 60000); self.go(); self.assertEqual(self.k.venues, ["NXT"]); self.go(20); self.assertEqual(self.k.cancelled, ["1"]); self.go(8); self.assertEqual((self.x.q("SELECT state FROM orders")[0][0], self.held()["trend:1"]), ("DONE", 10.0))
        self.fill("SELL", 20, 60000); self.k.part = 1.0; self.go(); self.assertEqual((self.k.venues[-1], self.k.sent[-1][3]), ("NXT", 59400.0))
    def test_sale_waits_for_an_open_market(self):
        self.fill("BUY", 20, 60000); self.go(); self.go(); self.t = T0 + 13 * 3600; self.fill("SELL", 20, 60000); self.go(); self.assertEqual(len(self.k.sent), 1); self.t = T0 + 23 * 3600 + 5; self.go(); self.assertEqual(self.k.sent[1][0], "SELL")
    def test_an_empty_account_buys_nothing(self):
        self.k.cash = 0; self.fill("BUY", 20, 60000); self.go(); self.assertEqual((self.k.sent, self.verdicts()), ([], ["SKIP"])); self.assertIn("돈이 모자람", self.x.q("SELECT note FROM seen")[0][0]); self.assertEqual(self.x.view["log"], [])      # no error (owner 2027-01-02)


class Coin(Base):
    INS = "INSERT INTO u_positions VALUES(?,?,?,?,?,?,?,NULL,NULL,'',?,?,?,?,?)"
    def up(self, i, sleeve, market, entry, size, perp=0, side="LONG", lev=1, limit=0, part=None): self.led["unified"].execute(self.INS, (i, part, sleeve, market, self.t, entry, size, entry, perp, side, lev, limit))
    def waiting(self, *orders):
        st = {"accounts": {a: {"cash": 4e6, "vault": 0} for a in ("LONG", "SHORT")}, "positions": [], "orders": [dict(id=i, market=m, acct="SHORT" if p else "LONG", perp=p, limit=x, slot_frac=.15, value_krw=1e11, sleeve="PERP_FLUSH" if p else "FLUSH") for i, m, p, x in orders]}
        self.led["unified"].execute("INSERT OR REPLACE INTO u_state VALUES('account',?)", (json.dumps(st),))
    def test_spot_buy_top_up_and_trim(self):
        u = self.led["unified"]; self.u.px["KRW-BTC"] = 1e8; self.up(1, "BULL", "KRW-BTC", 1e8, 320000); self.go(); self.go()
        a = self.held()["unified:1"]; self.assertAlmostEqual(a * self.u.sent[0][3], 320000, delta=400); u.execute("UPDATE u_positions SET size=640000 WHERE id=1"); self.go(); self.go(); b = self.held()["unified:1"]; self.assertGreater(b, a * 1.9)
        u.execute("UPDATE u_positions SET size=320000 WHERE id=1"); self.up(3, "BULL", "KRW-BTC", 1e8, 320000, part=1); u.execute("UPDATE u_positions SET exit_at=?,exit_price=1.1e8,exit_kind='TP' WHERE id=3", (self.t,)); self.go(); self.go(); self.assertAlmostEqual(self.held()["unified:1"], b / 2, places=7)
    def test_short_on_the_futures_account_and_its_profit_in_won(self):
        self.p.px["XRPUSDT"] = 0.70; self.up(2, "LOW20", "KRW-XRP", 0.7, 700000, 1, "SHORT"); self.go(); self.go(); q = self.held()["unified:2"]
        self.assertEqual((self.u.sent, self.p.sent[0][1], self.p.opts[0]["short"], self.p.opts[0]["lev"]), ([], "XRPUSDT", True, 1)); self.assertLess(self.p.sent[0][3], 0.70); self.assertAlmostEqual(q * self.p.sent[0][3] * 1400, 700000, delta=5)
        entry = self.p.sent[0][3]; self.p.px["XRPUSDT"] = 0.63; self.led["unified"].execute("UPDATE u_positions SET exit_at=?,exit_price=0.63,exit_kind='TP'", (self.t,)); self.go(); self.go(); self.assertEqual((self.p.sent[1][0], self.p.opts[1]["short"], self.held()), ("SELL", True, {}))
        self.assertAlmostEqual(self.x.q("SELECT realized FROM positions")[0][0], q * ((entry - .63) - (entry + .63) * .00055) * 1400, places=3)
    def test_waiting_orders_rest_at_the_exchange_and_are_not_bought_twice(self):
        self.u.px["KRW-XRP"] = 900; self.waiting((7, "KRW-XRP", 0, 800.0), (8, "KRW-SOL", 1, 90.0)); self.go(); self.go(70); self.assertEqual([(s[1], s[3]) for s in self.u.sent + self.p.sent], [("KRW-XRP", 800.0), ("SOLUSDT", 90.0)]); self.assertTrue(self.u.opts[0]["rest"] and self.p.opts[0]["rest"]); self.assertFalse(self.p.opts[0]["short"])
        self.u.touch("1"); self.go(); self.assertEqual(list(self.held()), ["unified:7"]); self.waiting((8, "KRW-SOL", 1, 90.0)); self.up(7, "FLUSH", "KRW-XRP", 800.0, 600000, limit=800.0); self.go(); self.go(90); self.assertEqual((len(self.u.sent), len(self.held())), (1, 1))
        self.waiting(); self.go(); self.go(10); self.assertEqual(self.p.cancelled, ["1"]); self.go(); self.assertEqual(self.x.q("SELECT state FROM orders WHERE market='perp'")[0][0], "NO_FILL")
        self.led["unified"].execute("UPDATE u_positions SET exit_at=?,exit_price=850,exit_kind='TP' WHERE id=7", (self.t,)); self.go(); self.go(); self.assertEqual((self.u.sent[-1][0], self.held()), ("SELL", {}))
    def test_a_waiting_order_the_exchange_refused_is_offered_again(self):
        keep, self.u.buy = self.u.buy, lambda *a, **k: (_ for _ in ()).throw(B.Refused("429")); self.u.px["KRW-XRP"] = 900; self.waiting((7, "KRW-XRP", 0, 800.0)); self.go(); self.go(70, 2); self.u.buy = keep; self.assertEqual(self.u.sent, []); self.go(70, 3); self.assertEqual([(s[1], s[3]) for s in self.u.sent], [("KRW-XRP", 800.0)])
        self.u.touch("1"); self.go(); self.assertEqual(list(self.held()), ["unified:7"]); self.waiting(); self.go(); self.go(70, 3); self.assertEqual((self.held(), len(self.u.sent)), ({}, 2))
    def test_a_fill_the_engine_gave_up_is_sold(self):
        self.waiting((7, "KRW-XRP", 0, 800.0)); self.go(); self.u.px["KRW-XRP"] = 800; self.u.touch("1"); self.waiting(); self.go(); self.go(30); self.assertEqual(len(self.u.sent), 1); self.go(70); self.go(); self.go(); self.assertEqual((self.u.sent[-1][0], self.held()), ("SELL", {}))
    def test_without_a_futures_key_the_spot_half_still_trades(self):
        self.p.keys = False; self.u.px["KRW-BTC"] = 1e8; self.up(1, "BULL", "KRW-BTC", 1e8, 320000); self.up(2, "LOW20", "KRW-XRP", 0.7, 700000, 1, "SHORT"); self.go(); self.go(); self.assertEqual((list(self.held()), self.p.sent), (["unified:1"], []))
    def test_screen_shows_both_real_accounts(self):
        self.p.px["XRPUSDT"] = 0.70; self.up(2, "LOW20", "KRW-XRP", 0.7, 700000, 1, "SHORT"); self.go(); self.go(61); self.p.px["XRPUSDT"] = 0.63; self.go(61)
        led = {"positions": [dict(id=2, code="KRW-XRP", tf="day", perp=True, short=True, qty="1", funding_pct=.1)], "executions": [], "accounts": [{"tf": "day", "seed": 8000000, "cash": 0}], "performance_by_frame": {"day": {}}, "unified": {"ready": True, "seed": 8000000, "accounts": [{"id": "LONG", "cash": 3e6}, {"id": "SHORT", "cash": 1e6}]}}
        r = O.apply({"coin": {"unified": {"ledger": led}}, "stock": {}}, self.x); p = r["coin"]["unified"]["ledger"]["positions"][0]; q = self.held()["unified:2"]; self.assertAlmostEqual(p["entry_price"], self.p.sent[0][3]); self.assertAlmostEqual(p["unrealized_pnl"], q * ((p["entry_price"] - .63) - (p["entry_price"] + .63) * .00055) * 1400 + .1 * p["buy_amount"] / 100, delta=2)
        u = r["coin"]["unified"]["ledger"]["unified"]; a = u["accounts"]; free = 8e6 - p["buy_amount"]; self.assertAlmostEqual(a[0]["cash"], free * .75, delta=1); self.assertAlmostEqual(a[1]["cash"], free * .25, delta=1); self.assertAlmostEqual(u["active"], 8e6 + p["unrealized_pnl"], delta=2)
        self.assertEqual(u["real_cash"], {"coin": 100000000, "perp": round(self.p.cash * 1400)}); self.assertEqual(r["coin"]["unified"]["ledger"]["executions"][0]["currency"], "USDT"); w = M.wallet_summary(r, "coin", "unified", M.calc_stats(r, "coin", "unified")); self.assertAlmostEqual(w["roi"], p["unrealized_pnl"] / 8e6 * 100, delta=.01)
        from artitrade_pc import system_probe as PR; t = PR.live_links_text(r, self.t); self.assertIn("업비트 · 계좌 읽기 정상 · 주문 가능 100,000,000원", t); self.p.mode = "DOWN"; self.go(61); self.assertIn("바이비트 · 실패: down", PR.live_links_text(O.apply({"coin": {}, "stock": {}}, self.x), self.t))


class Trouble(Base):
    def test_lost_answer_is_looked_up_never_resent_and_holds_back_buys(self):
        self.k.mode = "LOST_PLACED"; self.fill("BUY", 20, 60000); self.go(); self.k.mode = "OK"; self.assertIn("답", self.x.held_back("stock")); self.go(3); self.go(3); self.assertEqual((len(self.k.sent), self.held(), self.x.held_back("stock")), (1, {"trend:1": 20.0}, ""))
    def test_order_that_never_arrived_is_closed_after_the_lookup(self):
        self.k.mode = "LOST_NOT_PLACED"; self.fill("BUY", 20, 60000); self.go(); self.go(40); self.assertEqual((len(self.k.sent), self.held(), self.x.q("SELECT state FROM orders")[0][0], self.x.held_back("stock")), (1, {}, "NOT_PLACED", ""))
    def test_crash_while_sending(self):
        self.fill("BUY", 20, 60000); self.go(); self.x.q("UPDATE orders SET state='SENDING',no='',filled=0"); self.x.q("UPDATE positions SET qty=0,cost=0"); self.k.lost[self.k.sent[0][4]] = "1"; self.x.cx.close(); self.x = self.make(); self.go(); self.go(); self.assertEqual((len(self.k.sent), list(self.held())), (1, ["trend:1"]))
    def test_late_fill_is_not_lost(self):
        self.k.part = .5; self.fill("BUY", 40, 50000); self.go(); self.k.hidden = True; self.go(20); self.assertEqual(self.x.q("SELECT state FROM orders")[0][0], "SENT"); self.k.hidden = False; self.go(); self.go(20); self.assertEqual((self.x.q("SELECT state FROM orders")[0][0], self.held()["trend:1"]), ("DONE", 20.0))
    def test_refused_sale_is_tried_again_slowly(self):
        self.fill("BUY", 20, 60000); self.go(); self.go(); self.k.mode = "REFUSE"; self.fill("SELL", 20, 60000); self.go(); self.go(5); self.assertEqual(len(self.k.sent), 2); self.go(31); self.assertEqual(len(self.k.sent), 3); self.k.mode = "OK"; self.go(31); self.go(); self.assertEqual(self.held(), {})
    def test_missing_shares_sell_the_rest_and_hold_back_buys(self):
        self.fill("BUY", 50, 50000); self.go(); self.go(); self.k.held["005930"] = 1; self.fill("SELL", 50, 50000); self.go(); self.assertEqual(self.sent()[-1], ("SELL", "005930", 1.0)); self.assertIn("적음", self.x.held_back("stock"))

    def test_a_strategy_never_uses_more_than_its_seed(self):
        (self.root / S.OPERATION).write_text(json.dumps({"stock": {"trend": {"seed": 1500000, "max_positions": 19}}}), encoding="utf-8"); self.k.cash = 1e7
        for i in range(1, 6): self.fill("BUY", 10, 60000, pos=i, code="00000%d" % i); self.go(); self.go()
        cost = self.x.q("SELECT SUM(cost) FROM positions")[0][0]; self.assertLessEqual(cost, 1500000); self.assertGreater(cost, 1400000); self.assertIn("시드", self.x.q("SELECT note FROM seen WHERE verdict='SKIP'")[0][0]); self.assertEqual(self.x.q("SELECT count(*) FROM positions WHERE qty>0")[0][0], 3)
        self.fill("SELL", 10, 30000, pos=1, code="000001"); self.go(); self.go(); self.assertAlmostEqual(self.x.budget("trend"), 1500000 + self.x.q("SELECT SUM(realized) FROM positions")[0][0] - self.x.q("SELECT SUM(cost) FROM positions")[0][0], places=2)
    def test_what_the_owner_sold_by_hand_leaves_the_book_and_buying_goes_on(self):
        self.fill("BUY", 20, 60000); self.go(); self.go(); self.k.held["005930"] = 5; self.go(61); self.assertIn("적음", self.x.held_back("stock")); self.assertEqual(self.held(), {"trend:1": 20.0}); self.go(61, 4); self.assertEqual((self.held(), self.x.held_back("stock")), ({"trend:1": 5.0}, ""))
    def test_a_futures_position_the_exchange_closed_counts_its_loss(self):
        u = self.led["unified"]; self.p.px["XRPUSDT"] = .7; u.execute(Coin.INS, (2, None, "LOW20", "KRW-XRP", self.t, .7, 700000, .7, 1, "SHORT", 1, 0)); self.go(); self.go(); self.p.held.clear(); self.p.held["ETHUSDT"] = 1; self.p.closed = lambda s, since, known: -300.0
        self.go(61, 5); self.assertEqual(self.held(), {}); self.assertAlmostEqual(self.x.q("SELECT realized FROM positions")[0][0], -420000); self.assertAlmostEqual(self.x.budget("unified"), 8e6 - 420000)
    def test_a_broken_or_lost_order_book_comes_back_from_its_copy(self):
        for i, harm in enumerate((lambda f: f.write_bytes(b"x" * 5000), lambda f: f.unlink())):
            c = "00001%d" % i; self.fill("BUY", 10, 50000, pos=i + 1, code=c); self.go(); self.go(); self.x.cx.close(); [p.unlink() for p in self.home.glob("live_orders.sqlite3-*")]; harm(self.home / "live_orders.sqlite3"); self.x = self.make(); self.go()
            self.assertEqual(self.held(), {"trend:%d" % (i + 1): 10.0}); self.assertTrue(any("사본" in r["text"] for r in self.x.view["log"])); self.fill("SELL", 10, 50000, pos=i + 1, code=c); self.go(); self.go(); self.assertEqual(self.held(), {}); self.go()
    def test_one_broken_event_does_not_stop_a_sale(self):
        self.fill("BUY", 20, 60000); self.go(); self.go(); self.x.buy = lambda e: 1 / 0; self.fill("BUY", 1, 60000, pos=2, code="000660"); self.fill("SELL", 20, 60000); self.go(); self.go(); self.assertEqual(self.held(), {}); self.assertTrue(any("ZeroDivision" in r["text"] for r in self.x.view["log"]))
    def test_a_refused_sale_goes_out_again_at_once_when_the_next_session_opens(self):
        self.t = T0 - 3600 - 1200; self.fill("BUY", 20, 60000); self.go(); self.go(20); self.go(8); self.k.mode = "REFUSE"; self.fill("SELL", 20, 60000); self.go(); self.go(40, 6); n = len(self.k.sent); self.k.mode = "OK"; self.t = T0 - 3600 + 1; self.go(); self.assertEqual((len(self.k.sent), self.k.venues[-1]), (n + 1, "KRX"))
    def test_coin_dust_waits_until_it_is_worth_enough(self):
        u = self.led["unified"]; self.u.px["KRW-BTC"] = 1e8; u.execute(Coin.INS, (1, None, "BULL", "KRW-BTC", self.t, 1e8, 320000, 1e8, 0, "LONG", 1, 0)); self.go(); self.go(); self.u.held["KRW-BTC"] = 0.00002; u.execute("UPDATE u_positions SET exit_at=?,exit_price=1e8,exit_kind='TP'", (self.t,)); self.go(); self.go(70, 3); self.assertEqual(len(self.u.sent), 1); self.u.px["KRW-BTC"] = 3e8; self.go(70, 3); self.assertEqual(len(self.u.sent), 2); self.assertEqual(self.held(), {})


class AllCash(Base):
    """계좌 내 모든 시드 활용 (owner 2027-01-02): all the cash, and under no circumstances what the owner already holds."""
    def mark(self, **on):
        """{strategy: seed}: marked with that typed seed; a negative seed = typed only."""
        d = {"stock": {}, "coin": {}}
        for k, v in on.items():
            n = {"all_cash": True} if v > 0 else {}
            d[S.MARKET[k]][k] = {**n, "seed": abs(v)}
        (self.root / S.OPERATION).write_text(json.dumps(d), encoding="utf-8")
    def engine(self):
        """Stands for the engine's follow_cash: it takes over what it is told."""
        self.told = []
        def tell(w): self.told.append(dict(w)); return {k: {"won": max(10000, v)} for k, v in w.items()}
        self.x.tell = tell
    def test_cash_is_the_limit_instead_of_the_seed_and_the_owners_shares_stay(self):
        self.k.held.update({"005930": 70, "035420": 11}); self.k.px.update({"005930": 60000, "035420": 200000}); mine = dict(self.k.held); self.k.cash = 1e7; self.mark(trend=100000); self.engine(); self.go(); self.assertEqual(self.told[-1], {"trend": 10000000})
        for i in range(1, 6): self.fill("BUY", 41, 60000, pos=i, code="00000%d" % i); self.go(); self.go()
        spent = self.x.q("SELECT SUM(cost) FROM positions")[0][0]; self.assertGreater(spent, 9.8e6); self.assertLessEqual(spent, 1e7); self.assertGreaterEqual(self.k.cash, 0)
        self.fill("BUY", 5, 60000, pos=8); self.go(); self.go(); self.assertNotIn("trend:8", self.held())      # a stock the owner holds is not added to
        for i in range(1, 6): self.fill("SELL", 41, 61000, pos=i, code="00000%d" % i)
        self.fill("SELL", 5, 60000, pos=8); self.go(21, 8); self.assertEqual(self.held(), {}); self.assertEqual({s: q for s, q in self.k.held.items() if q}, mine); self.assertTrue(all(s[1] not in mine for s in self.k.sent))
    def test_without_cash_nothing_is_bought_however_much_the_owner_holds(self):
        self.k.held["005930"] = 1000; self.k.px["005930"] = 60000; self.k.cash = 0; self.mark(trend=5000000); self.engine(); self.go(); self.fill("BUY", 10, 60000, pos=2, code="000660"); self.go(); self.assertEqual((self.told[-1], self.k.sent), ({"trend": 0}, []))
    def test_money_put_in_or_taken_out_changes_the_next_order(self):
        self.k.cash = 1e7; self.mark(trend=5000000); self.engine(); self.go(); self.k.cash = 2e7; self.fill("BUY", 50, 50000, pos=1, code="000001"); self.go(); self.assertEqual(self.k.sent[-1][2], 100.0); self.go(); self.k.cash = 2.5e6; self.go(61); self.assertEqual(self.told[-1]["trend"], round(2.5e6 + self.x.at_work("trend")[0]))
    def test_taking_the_mark_off_limits_the_next_order_at_once(self):
        self.k.cash = 1e8; self.mark(trend=1000000); self.engine(); self.go(); self.fill("BUY", 400, 50000, pos=1, code="000001"); self.go(); self.go(); self.mark(trend=-1000000); self.fill("BUY", 400, 50000, pos=2, code="000002"); self.go(); self.assertEqual(list(self.held()), ["trend:1"]); self.assertEqual(self.x.engine, {})
    def test_an_unmarked_strategy_keeps_its_own_limit_beside_a_marked_one(self):
        self.k.cash = 1e8; self.mark(trend=1000000, close=-500000); self.engine(); self.go(); self.led["close"].execute("INSERT INTO executions(position_id,code,name,side,qty,price,ts,reason) VALUES(1,'000002','N','BUY',100,50000,?,'R')", (self.iso(),)); self.go(); self.go(); self.assertLessEqual(self.x.at_work("close")[0], 500000); self.assertGreater(self.x.at_work("close")[0], 400000)
    def test_coins_use_each_account_for_itself_and_the_owners_coins_stay(self):
        self.u.cash, self.p.cash = 3e6, 1000.0; self.u.px.update({"KRW-BTC": 1e8, "KRW-ETH": 5e6}); self.p.px.update({"XRPUSDT": .7, "BTCUSDT": 7e4}); self.u.held["KRW-ETH"] = 2.0; self.p.held["BTCUSDT"] = .5; self.mark(unified=1000000); self.engine(); self.go(); self.assertEqual(self.told[-1], {"unified": 4400000})
        for i, m, px, w, perp in ((1, "KRW-BTC", 1e8, 9e6, 0), (2, "KRW-XRP", .7, 9e6, 1), (3, "KRW-ETH", 5e6, 1e6, 0), (4, "KRW-BTC", 7e4, 1e6, 1)): self.led["unified"].execute(Coin.INS, (i, None, "BULL", m, self.t, px, w, px, perp, "LONG", 1, 0))
        self.go(); self.go(); self.assertEqual(sorted(self.held()), ["unified:1", "unified:2"]); self.assertLess(sum(s[2] * s[3] for s in self.u.sent), 3e6); self.assertLess(sum(s[2] * s[3] for s in self.p.sent), 1000)
        self.led["unified"].execute("UPDATE u_positions SET exit_at=?,exit_price=1,exit_kind='TP'", (self.t,)); self.go(); self.go(21, 3); self.assertEqual(self.held(), {}); self.assertEqual((self.u.held["KRW-ETH"], self.p.held["BTCUSDT"]), (2.0, .5))
    def test_an_account_that_cannot_be_read_is_not_taken_for_an_empty_one(self):
        self.mark(trend=5000000); self.engine(); self.go(); n = len(self.told); self.k.mode = "DOWN"; self.go(61, 3); self.assertEqual(len(self.told), n); self.assertEqual(self.x.engine["trend"]["won"], 100000000)
    def test_a_purchase_on_its_way_is_not_counted_twice(self):
        self.k.cash = 1e7; self.mark(trend=5000000); self.engine(); self.go(); self.k.hidden = True; self.fill("BUY", 50, 50000, pos=1, code="000001"); self.go(); n = len(self.told); self.go(3, 3); self.t += 50; self.x.step(); self.assertEqual(len(self.told), n); self.k.hidden = False; self.go(); self.go(61); self.assertAlmostEqual(self.told[-1]["trend"], 1e7, delta=2000)
    def test_the_screen_shows_the_account_as_the_strategys_money(self):
        self.k.cash = 1e7; self.mark(trend=5000000); self.engine(); self.go(); self.fill("BUY", 20, 60000, code="000001"); self.go(); self.go(61); led = {"positions": [dict(id=1, tf="30m", code="000001", name="가", qty=20)], "executions": [dict(id=1, position_id=1, tf="30m", code="000001", side="BUY", qty=20, price=60000, at=self.iso())], "accounts": [{"tf": f, "seed": 2000000, "cash": 1} for f in ("5m", "30m", "60m", "day")], "performance_by_frame": {}}
        r = O.apply({"stock": {"trend": {"ledger": led}}, "coin": {}}, self.x); a = r["stock"]["trend"]["ledger"]["accounts"]; self.assertAlmostEqual(sum(x["cash"] for x in a), self.k.cash, delta=3); self.assertEqual(len(a), 1); self.assertAlmostEqual(sum(x["seed"] for x in a), 1e7, delta=300)
    def test_kiwoom_cash_is_never_credit_or_money_already_owed(self):
        for o, d, w in (("000000005000000", "000000003000000", 3e6), ("000000005000000", "-00000000100000", 0), ("-00000000000001", "000000003000000", 0), ("000000005000000", None, 0), ("000000000012550", "000000000017534", 12550)):
            k = B.Kiwoom("a", "b", Wire.Net((200, {"token": "t"}), (200, {"ord_alow_amt": "000000099999999", "100stk_ord_alow_amt": o, **({"d2_entra": d} if d else {})}), (200, {}))); k.GAP = {}; self.assertEqual(k.account()[0], w)
    def test_the_box_stands_beside_the_seed_and_is_saved(self):
        code = "import json,sys;from PySide6 import QtWidgets;a=QtWidgets.QApplication([]);from artitrade_pc.ui.pages import OperationPage as P;p=P();f={k:{'seed':2000000,'max_positions':4} for k in ('5m','30m','60m','day')};o={'seed':2000000,'max_positions':4};L=__import__('artitrade_pc.edition',fromlist=['x']).LIVE;s={'stock':{'ma':dict(o) if L else {'frames':f},'trend':dict(o) if L else {'frames':f},'close':o,'gmo':o,'news':o},'coin':{'unified':o}};p.bridge=type('B',(),{'operation_settings':lambda _:s})();p.update_data({});got=[];p.save_requested.connect(got.append);b=p.cash_boxes;n=len(b)\nif n: b[('stock','ma')].setChecked(True)\nen=[e[0].isEnabled() for k,e in p.edits.items() if k[1]=='ma'];p._save();g=got[0];print(json.dumps([n,en,[k for m in g.values() for k,v in m.items() if v.get('all_cash')],(g['stock']['ma'] if L else g['stock']['ma']['frames']['day'])['seed']]))"
        for ed, want in (("LIVE", [6, [False], ["ma"], 2000000]), ("", [0, [True] * 4, [], 2000000])):
            env = {**os.environ, "QT_QPA_PLATFORM": "offscreen", "ARTITRADE_EDITION": ed, "ARTITRADE_PC_HOME": self.d.name}; r = subprocess.run([sys.executable, "-X", "utf8", "-c", code.replace("\\n", "\n")], cwd=ROOT, env=env, capture_output=True, text=True, encoding="utf-8", timeout=60); self.assertEqual(json.loads((r.stdout.strip() or "null").splitlines()[-1]), want, r.stderr[-600:])


class Screen(Base):
    """The unchanged screens read these records: they must show the account, not the engine."""
    def rec(self, qty):
        ex = [dict(id=r[0], position_id=r[1], tf="30m", code=r[2], symbol=r[2], at=r[3], side=r[4], qty=r[5], price=r[6], reason="이유", net_profit=1, net_pnl=1) for r in self.led["trend"].execute("SELECT * FROM executions")]
        ps = [dict(id=1, tf="30m", code="005930", name="삼성전자", qty=qty, entry_price=60000, status="TREND_OPEN", buy_basis="B"), dict(id=9, tf="30m", code="000660", name="없음", qty=5, entry_price=1, status="TREND_OPEN")]
        return {"stock": {"trend": {"ledger": {"positions": ps, "executions": ex, "accounts": [{"tf": "30m", "seed": 2000000, "cash": 1}], "performance_by_frame": {"30m": {"realized_won": 7}}, "realized_pnl": 7, "unrealized_pnl": 7}}}, "coin": {}}
    def test_quantity_price_profit_and_wallet_are_the_real_ones(self):
        self.k.part = .5; self.fill("BUY", 20, 60000); self.go(); self.go(20); self.k.part = 1.0; self.fill("SELL", 10, 66000); self.go(); self.go(61); r = O.apply(self.rec(10), self.x); st = M.calc_stats(r, "stock", "trend")
        self.assertEqual([(p["code"], p["qty"], p["buy_basis"]) for p in st.positions], [("005930", 5, "B")]); self.assertEqual([(e["side"], e["qty"], e["price"]) for e in sorted(st.executions, key=lambda e: e["side"])], [("BUY", 10, 60300), ("SELL", 5, 66000)])
        gain = 5 * 66000 * (1 - .00215) - 5 * 60300 * 1.00015; self.assertAlmostEqual(st.realized, gain, delta=1); self.assertEqual((st.win, st.held), (100.0, 1)); w = M.wallet_summary(r, "stock", "trend", st); self.assertAlmostEqual(w["cash"], 2000000 + gain - 5 * 60300 * 1.00015, delta=2)
    def test_engine_only_fills_are_hidden_and_the_reason_is_in_the_error_page(self):
        self.k.mode = "REFUSE"; self.fill("BUY", 20, 60000); self.go(); r = O.apply(self.rec(20), self.x); st = M.calc_stats(r, "stock", "trend"); self.assertEqual((st.positions, st.executions, st.realized, st.total), ([], [], 0, 0))
        from artitrade_pc import system_errors as E; self.assertTrue(any("거절" in str(x) for x in E.market_errors(r, {}, "stock", [])))


class Calendar(Base):
    def test_days_with_other_hours_and_closed_days(self):
        at = lambda *a: S.dt.datetime(*a, tzinfo=S.KST).timestamp(); got = []
        for when in ((2027, 1, 4, 8, 10), (2027, 1, 4, 9, 30), (2027, 1, 4, 10, 1), (2027, 1, 4, 15, 15), (2027, 1, 4, 15, 45), (2027, 1, 5, 8, 10), (2027, 1, 5, 9, 1), (2027, 1, 5, 15, 25), (2027, 1, 1, 10, 0), (2027, 1, 2, 10, 0)):
            self.t = at(*when); got.append(self.x.venue("stock", "BUY"))
        self.assertEqual(got, ["", "", "KRX", "KRX", "NXT", "NXT", "KRX", "", "", ""]); self.t = at(2027, 1, 5, 15, 25); self.assertEqual(self.x.venue("stock", "SELL"), "KRX")


class OneStrategy(Base):
    """실전 knows strategies, no time frames (owner 2027-01-02). The three buy signals of 마켓트렌드 are one wallet."""
    def test_wallet_rows_become_one_and_no_row_names_a_frame(self):
        acc = [{"tf": "5m", "seed": 1, "cash": 1}] + [{"tf": f, "seed": 6000000, "cash": 4000000, "max_positions": 19} for f in S.SIGNALS["trend"]]; row = lambda f, c: {"tf": f, "timeframe": f, "code": c, "id": 1}
        led = {"accounts": acc, "positions": [row("30m", "1"), row("day", "2")], "executions": [row("60m", "1")], "pending": [row("30m", "3"), row("5m", "4")], "performance_by_frame": {"30m": {"closed_count": 17, "realized_won": 5, "win_rate": 80.0}, "60m": {"closed_count": 2, "realized_won": -1, "win_rate": 100.0}, "5m": {"closed_count": 9}}}; O._one_strategy("trend", led)
        self.assertEqual([(a["tf"], a["seed"], a["max_positions"]) for a in led["accounts"]], [("", 6000000, 19)]); self.assertEqual(led["performance_by_frame"], {"trend": {"closed_count": 19, "realized_won": 4}}); self.assertEqual([p["code"] for p in led["pending"]], ["3"]); self.assertFalse([r for k in ("positions", "executions", "pending") for r in led[k] if "tf" in r or "timeframe" in r])
    def test_a_stock_waits_once(self):
        w = O._watch([dict(code="1", frame="30m", armed=False, rsi20_live=40), dict(code="1", frame="day", armed=True, rsi20_live=55), dict(code="2", frame="5m"), dict(code="3", frame="60m")]); self.assertEqual([(r["code"], r.get("armed"), "frame" in r) for r in w], [("1", True, False), ("3", None, False)])
    def test_the_engine_and_the_screens_name_the_same_signals(self):
        code = "import strategy_pause_v0730 as P;from artitrade_pc.live import signals as S;from artitrade_pc import model as M,strategy_board_model as SB;from artitrade_pc.ui import history_core as H;r={'tf':'30m'};print(P.SIGNALS==S.SIGNALS,M.frame_badge(r,'trend'),[x.time_frame_of(r) for x in (SB,H)],H.strategy_tag('trend','30m'),SB.show_frame_charts('ma'),'30m' in H.FILTERS['stock'])"
        eng = str(ROOT.parent / "ARTITRADE_ANDROID" / "app" / "src" / "main" / "python"); env = {**os.environ, "ARTITRADE_EDITION": "LIVE", "ARTITRADE_PC_HOME": self.d.name, "PYTHONPATH": eng + os.pathsep + os.environ.get("PYTHONPATH", "")}
        r = subprocess.run([sys.executable, "-X", "utf8", "-c", code], cwd=ROOT, env=env, capture_output=True, text=True, encoding="utf-8", timeout=60); self.assertEqual(r.stdout.strip(), "True 트렌드 ['', ''] 마켓트렌드 False False", r.stderr[-600:])


class Wire(unittest.TestCase):
    """What really leaves for the exchange, against the official field names."""
    class Net:
        def __init__(self, *answers): self.a, self.calls = list(answers), []
        def _r(self, url, k): self.calls.append((url, k)); a = self.a.pop(0); return type("R", (), {"status_code": a[0], "json": lambda s: a[1], "headers": a[2] if len(a) > 2 else {}})()
        def post(self, url, **k): return self._r(url, k)
        def request(self, how, url, **k): return self._r(how + " " + url, k)
    def test_kiwoom(self):
        n = self.Net((200, {"token": "t"}), (200, {"ord_no": "0000139", "return_code": 0}), (200, {"ord_no": "0000140"}), (200, {"ord_no": "0000141"}), (200, {"return_code": 20, "return_msg": "장종료"}), (502, {})); k = B.Kiwoom("a", "b", n); k.GAP = {}
        self.assertEqual(k.buy("005930", 3, B.tick(60350, B.STOCK), "x", "KRX"), "139"); self.assertEqual(n.calls[1][1]["json"], {"dmst_stex_tp": "KRX", "stk_cd": "005930", "ord_qty": "3", "ord_uv": "60300", "trde_tp": "10", "cond_uv": ""})
        k.sell("005930", 3, "x", 0, "KRX"); self.assertEqual((n.calls[2][1]["headers"]["api-id"], n.calls[2][1]["json"]["trde_tp"], n.calls[2][1]["json"]["ord_uv"]), ("kt10001", "3", "")); k.sell("005930", 3, "x", D("59400.0"), "NXT"); j = n.calls[3][1]["json"]; self.assertEqual((j["dmst_stex_tp"], j["trde_tp"], j["ord_uv"]), ("NXT", "0", "59400"))
        with self.assertRaises(B.Refused): k.sell("005930", 3, "x")
        with self.assertRaises(B.Unclear): k.sell("005930", 3, "x")
    def test_kiwoom_reads(self):
        row = {"ord_no": "0000139", "cntr_no": "1", "cntr_qty": "0000000002", "cntr_uv": "000060000", "ord_qty": "3", "io_tp_nm": "현금매수"}
        n = self.Net((200, {"token": "t"}), (200, {"acnt_ord_cntr_prst_array": [row, dict(row), dict(row, cntr_no="2", cntr_qty="1", cntr_uv="60300")]}), (200, {"100stk_ord_alow_amt": "000000001234567", "d2_entra": "000000009999999"}), (200, {"acnt_evlt_remn_indv_tot": [{"stk_cd": "A005930", "rmnd_qty": "3", "trde_able_qty": "2", "cur_prc": "-60000"}]}), (200, {"acnt_ord_cntr_prst_array": [row]}))
        k = B.Kiwoom("a", "b", n); k.GAP = {}; q, p, _ = k.filled("005930", "139", "x"); self.assertEqual((q, round(p)), (3, 60100)); self.assertEqual(k.account(), (1234567.0, {"005930": (3.0, 2.0, 60000.0)})); self.assertEqual(k.find("005930", "BUY", 3, "x", []), "139")
    def test_kiwoom_reads_every_page_and_renews_a_dead_token_once(self):
        h = lambda c: {"stk_cd": "A" + c, "rmnd_qty": "1", "trde_able_qty": "1", "cur_prc": "1000"}; dead = (200, {"return_code": 3, "return_msg": "인증에 실패했습니다[8005:Token이 유효하지 않습니다]"}); made = []
        n = self.Net(dead, (200, {"100stk_ord_alow_amt": "5", "d2_entra": "5"}), (200, {"acnt_evlt_remn_indv_tot": [h("000001")]}, {"cont-yn": "Y", "next-key": "K2"}), (200, {"acnt_evlt_remn_indv_tot": [h("000002")]}, {"cont-yn": "N"}), dead, (200, {"ord_no": "7"}), (429, None), (200, {"ord_no": "8"}), dead, dead, dead)
        k = B.Kiwoom("a", "b", n, (lambda *a, **q: "T%d" % len(made), lambda t, why: made.append(t))); k.GAP = {}; B.time.sleep, keep = (lambda s: None), B.time.sleep
        try:
            self.assertEqual(sorted(k.account()[1]), ["000001", "000002"]); self.assertEqual((n.calls[3][1]["headers"]["next-key"], made), ("K2", ["T0"])); self.assertEqual((k.sell("000001", 1, "x"), k.sell("000001", 1, "y")), ("7", "8")); self.assertEqual(made, ["T0", "T1"])
            with self.assertRaises(B.Refused): k.sell("000001", 1, "z")
        finally: B.time.sleep = keep
    def test_bybit_leaves_the_owners_positions_alone(self):
        ok = lambda r=None: (200, {"retCode": 0, "retMsg": "", "result": r or {}, "time": 1}); n = self.Net(ok(), ok({"marginMode": "REGULAR_MARGIN"}), ok({"list": [{"coin": []}]}), ok({"list": [{"symbol": "BTCUSDT", "size": "1", "markPrice": "9", "side": "Buy"}]}))
        b = B.Bybit("K", "S", n)
        with self.assertRaises(B.Refused): b.buy("XRPUSDT", D("1"), D("0.7"), "I", short=True)
        self.assertNotIn("set-margin-mode", "".join(c[0] for c in n.calls))
    def test_upbit(self):
        n = self.Net((201, {"uuid": "U"}), (201, {"uuid": "V"}), (404, {"error": {"name": "order_not_found"}}), (200, {"uuid": "U", "state": "cancel", "executed_volume": "2", "trades": [{"funds": "10"}]})); u = B.Upbit("a", "b", n)
        u.buy("KRW-XRP", D("12.5"), B.tick("920.9", B.COIN), "I"); self.assertEqual(n.calls[0][1]["json"], {"market": "KRW-XRP", "side": "bid", "volume": "12.5", "price": "920", "ord_type": "limit", "time_in_force": "ioc", "identifier": "I"})
        u.sell("KRW-XRP", D("0.00009"), "J"); self.assertEqual(n.calls[1][1]["json"]["volume"], "0.00009"); self.assertEqual(u.find("KRW-XRP", "BUY", 1, "I", []), ""); self.assertEqual(u.filled("KRW-XRP", "U", "I"), (2.0, 5.0, True))
    def test_bybit(self):
        ok = lambda r=None, c=0: (200, {"retCode": c, "retMsg": "m", "result": r or {}, "time": 1})
        rule = ok({"list": [{"lotSizeFilter": {"qtyStep": "0.1", "minOrderQty": "0.1"}, "priceFilter": {"tickSize": "0.0001"}}]})
        n = self.Net(rule, ok(), ok({"marginMode": "REGULAR_MARGIN"}), ok({"list": [{"coin": []}]}), ok({"list": []}), ok(), ok(c=110043), ok({"orderId": "O1"}), ok({"orderId": "O2"}), ok({"list": []}), ok({"list": [{"orderId": "O1", "orderStatus": "Cancelled", "cumExecQty": "3", "avgPrice": "0.7"}]}), ok(c=110007), ok(c=10000))
        b = B.Bybit("K", "S", n); self.assertEqual((str(b.amount("XRPUSDT", 12.37)), str(b.price("XRPUSDT", 0.69657, True))), ("12.3", "0.6966"))
        self.assertEqual(b.buy("XRPUSDT", D("12.3"), D("0.6966"), "ID", short=True), "O1"); self.assertEqual([c[0].split("/v5/")[1].split("?")[0] for c in n.calls], ["market/instruments-info", "market/time", "account/info", "account/wallet-balance", "position/list", "account/set-margin-mode", "position/set-leverage", "order/create"])
        body = json.loads(n.calls[7][1]["data"]); self.assertEqual(body, {"category": "linear", "symbol": "XRPUSDT", "side": "Sell", "qty": "12.3", "positionIdx": 0, "orderLinkId": "ID", "orderType": "Limit", "price": "0.6966", "timeInForce": "IOC", "reduceOnly": False, "stopLoss": "1.1284", "slTriggerBy": "MarkPrice", "tpslMode": "Full", "slOrderType": "Market"})
        h = n.calls[7][1]["headers"]; import hashlib, hmac; self.assertEqual(h["X-BAPI-SIGN"], hmac.new(b"S", (h["X-BAPI-TIMESTAMP"] + "K5000" + n.calls[7][1]["data"]).encode(), hashlib.sha256).hexdigest())
        b.sell("XRPUSDT", D("12.3"), "ID2", short=True); body = json.loads(n.calls[8][1]["data"]); self.assertEqual((body["side"], body["orderType"], body["reduceOnly"]), ("Buy", "Market", True)); self.assertEqual(b.filled("XRPUSDT", "O1", "ID"), (3.0, 0.7, True))
        with self.assertRaises(B.Refused): b.sell("XRPUSDT", D("1"), "ID3")
        with self.assertRaises(B.Unclear): b.sell("XRPUSDT", D("1"), "ID4")
    def test_ticks(self):
        for p, w in ((1999, 1999), (2003, 2000), (7777, 7770), (20049, 20000), (60350, 60300), (200400, 200000), (512345, 512000)): self.assertEqual(B.tick(p, B.STOCK), w)


class Edition(unittest.TestCase):
    CODE = "from artitrade_pc import edition as e,paths as p,PC_HOST_VERSION as v,system_service as s,live_mirror as m;from artitrade_pc import model as M;print(e.LIVE,v,p.default_data_root().name,p.lock_file().parent.name,s.RUN_NAME,len(M.dashboard_list('coin')),(setattr(m,'google_drive',lambda:None),m.default_folder())[1].name)"
    def run_as(self, ed):
        env = {k: v for k, v in os.environ.items() if k not in ("ARTITRADE_PC_HOME", "ARTITRADE_EDITION")}; home = tempfile.TemporaryDirectory(); self.addCleanup(home.cleanup); pathlib.Path(home.name, "Desktop").mkdir()
        env.update(APPDATA=home.name, USERPROFILE=home.name, HOME=home.name, **({"ARTITRADE_EDITION": ed} if ed else {}))
        return subprocess.run([sys.executable, "-X", "utf8", "-c", self.CODE], cwd=ROOT, env=env, capture_output=True, text=True, timeout=60).stdout.split()
    def test_the_two_programs_share_no_folder_and_the_paper_one_is_unchanged(self):
        from artitrade_pc import PC_HOST_VERSION
        self.assertEqual(self.run_as(""), ["False", PC_HOST_VERSION, "ARTITRADE", "ARTITRADE", "ARTITRADE", "4", "ARTITRADE_LIVE"]); self.assertEqual(self.run_as("LIVE"), ["True", "0.0.4", "ARTITRADE_LIVE", "ARTITRADE_LIVE", "ARTITRADE_LIVE", "1", "live_share"])


if __name__ == "__main__": unittest.main()
