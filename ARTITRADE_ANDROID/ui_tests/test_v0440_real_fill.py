"""실전 0.0.1 (owner 2027-01-02): with real orders the strategy's size is its whole budget and its sale the whole holding; the paper program keeps its own rules.

install() changes classes for good, so the cases run in a process of their own; the ordinary run checks that, and that the paper program is untouched."""
import datetime as dt, os, subprocess, sys, tempfile, types, unittest
from unittest import mock

KST = dt.timezone(dt.timedelta(hours=9))
NOW = dt.datetime(2026, 11, 26, 10, 0, 20, tzinfo=KST)

if os.environ.get("ARTITRADE_EDITION") != "LIVE":
    class Paper(unittest.TestCase):
        def test_the_paper_program_keeps_its_fill_rules(self):
            import real_fill_v0440 as R, d_v19_portfolio as P
            before = P.Book.available; self.assertFalse(R.install()); self.assertIs(P.Book.available, before)
        def test_the_real_edition(self):
            r = subprocess.run([sys.executable, "-X", "utf8", __file__], env={**os.environ, "ARTITRADE_EDITION": "LIVE"}, capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(r.returncode, 0, r.stderr[-3000:])
else:
    import real_parity_v0500 as parity, real_fill_v0440 as R
    parity.install_book_depth(); DONE = R.install()
    import at_close_runner as AR, d_v19_portfolio as P
    from at_close_store import AtCloseStore
    from sim_gmo_d1_v0470 import CODE, Sim, at

    def tick(price, when=NOW, code="005930", venue="KRX", vol=3): return (code, "KOSPI", "삼성전자", when.strftime("%Y%m%d%H%M%S"), price, vol, when.isoformat(), venue)

    class Book(unittest.TestCase):
        def test_every_part_fitted(self): self.assertEqual((DONE, R.FAULTS, R.install()), (True, {}, False))
        def test_the_whole_order_passes_and_the_price_limit_stays(self):
            b = P.Book(); b._items[("A", "KRX")] = (5000, 4990, 3, NOW); b._bid_depth[("A", "KRX")] = (4990, 2, NOW)
            self.assertEqual(b.available("A", "KRX", NOW, 5000, 400)[0][:2], (5000, 400)); self.assertTrue(b.reserve("A", "KRX", NOW, 5000, 400)); self.assertEqual(b.available_sell("A", "KRX", NOW, 4990, 400), 400)
            self.assertIsNone(b.available("A", "KRX", NOW, 4990, 400)[0]); self.assertIsNone(b.available("B", "KRX", NOW, 4990, 1)[0]); self.assertIsNone(b.available("A", "KRX", NOW + dt.timedelta(minutes=9), 5000, 1)[0]); self.assertIsNone(b.available("A", "KRX", NOW, 5000, 0)[0])
        def test_a_trade_replaces_only_a_missing_or_old_book(self):
            b = P.Book(); k = ("005930", "KRX"); R.last_trade(b, tick(70000)); self.assertEqual(b._items[k][:2], (70000, 70000)); later = NOW + dt.timedelta(seconds=2)
            b._items[k] = (70100, 70000, 9, NOW); R.last_trade(b, tick(69000, later)); self.assertEqual(b._items[k][:2], (70100, 70000)); R.last_trade(b, tick(69000, NOW + dt.timedelta(seconds=4))); self.assertEqual((b._items[k][1], b._bid_depth[k][0]), (69000, 69000))
            R.last_trade(b, tick(60000, NOW + dt.timedelta(seconds=40), venue="NXT")); self.assertEqual(b._items[k][1], 69000)
        def test_the_forced_sale_takes_everything(self):
            from stock_manual_v086 import VerifiedDepth
            d = VerifiedDepth("005930", 70000, 3, NOW); self.assertEqual((d.available_sell("005930", "KRX", NOW, 70000, 50), d.available_sell("000660", "KRX", NOW, 70000, 50)), (50, 0)); self.assertTrue(d.reserve_sell("005930", "KRX", NOW, 70000, 50))

    class Trend(unittest.TestCase):
        def test_the_budget_not_the_first_ask(self):
            from market_trend_wallet_v054 import TrendWalletV054
            with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
                book = P.Book(); book._items[("005930", "KRX")] = (10000, 9990, 2, NOW)
                rt = types.SimpleNamespace(root=__import__("pathlib").Path(d), _halted={}, upbit=None, kiwoom=None, live_enabled=lambda m: False, stock_runner=types.SimpleNamespace(market_map={"005930": ("KOSPI", "x")}, engine=types.SimpleNamespace(book=book)))
                w = TrendWalletV054(rt); row = w.allocation("stock", "30m"); pos, why = w.buy("stock", "30m", "005930", "x", 10000, 2, NOW, "b1", 29.5)
                self.assertEqual(why, "BOUGHT"); self.assertGreater(pos.qty, 2); self.assertLessEqual(pos.qty * 10000, row["seed"] / row["max_positions"])

    class Gmo(unittest.TestCase):
        def sim(self, **kw):
            t = tempfile.TemporaryDirectory(ignore_cleanup_errors=True); self.addCleanup(t.cleanup); s = Sim(t.name, close=5000, open_=5000, **kw); self.addCleanup(s.close); return s
        def test_one_share_on_the_ask_buys_the_whole_plan(self):
            s = self.sim(); s.book(at(9, 0, 5), 5000, 4990, 1); s.print_(at(9, 0, 6), 5000, 1); self.assertGreater(s.spent, s.budget * .9); self.assertLessEqual(s.spent, s.budget)
        def test_without_a_book_one_trade_is_enough(self):
            s = self.sim(); s.print_(at(9, 0, 6), 5000, 1, ask=5000, bid=4990); self.assertGreater(s.spent, s.budget * .9); self.assertLessEqual(s.spent, s.budget)
        def test_above_the_condition_price_nothing_is_bought(self):
            s = self.sim(); s.book(at(9, 0, 5), 5600, 5590, 900); s.print_(at(9, 0, 6), 5600, 900); self.assertEqual(s.filled, 0)

    class Close(unittest.TestCase):
        def setUp(self):
            d = tempfile.TemporaryDirectory(ignore_cleanup_errors=True); self.addCleanup(d.cleanup); self.store = AtCloseStore(d.name); self.r = AR.AtCloseRunner(self.store); self.now = NOW
            for m, n in ((AR, "now_kst"), (sys.modules["at_close_engine"], "now_kst")): p = mock.patch.object(m, n, lambda: self.now); p.start(); self.addCleanup(p.stop)
        def buy(self, shown=5): return self.r.engine.open("CLOSE", {"code": "005930", "name": "x", "rank": 1}, None, 10000, shown, {})
        def trade(self, price, code="005930", **v): self.r._on_real({"data": [{"type": "0B", "item": code, "values": {"10": str(price), "15": "3", **v}}]})
        def open(self): return [(p["code"], p["qty"]) for p in self.store.open_positions()]
        def test_the_budget_not_a_fifth_of_the_first_ask(self):
            ok, why = self.buy(); self.assertTrue(ok, why); self.assertGreater(self.open()[0][1], 20); self.assertFalse(self.r.engine.open("CLOSE", {"code": "1", "name": "x", "rank": 1}, None, 10000, 0, {})[0])
        def hold(self): self.buy(); self.r.held_codes.add("005930"); self.now += dt.timedelta(days=1)
        def test_a_stop_without_a_book_is_not_put_off(self):
            self.hold(); self.trade(9900); self.assertEqual(len(self.open()), 1); self.trade(9750, **{"9081": "NXT"}); self.assertEqual(len(self.open()), 1); self.trade(9750); self.assertEqual(self.open(), [])
            with self.store.connect() as c: self.assertEqual([tuple(x) for x in c.execute("SELECT side,price,reason FROM executions ORDER BY id").fetchall()][-1], ("SELL", 9750, "HARD_STOP"))
        def test_a_stock_nobody_trades_is_sold_at_the_end_of_its_last_day(self):
            self.hold(); self.trade(10050); ends = dt.date.fromisoformat(self.store.open_positions()[0]["deadline_date"]); self.now = dt.datetime(ends.year, ends.month, ends.day, 15, 19, 10, tzinfo=KST); self.trade(500, "000660"); self.assertEqual(len(self.open()), 1)
            self.now = self.now.replace(second=20); self.trade(500, "000660"); self.assertEqual(self.open(), [])

    class Release(unittest.TestCase):
        """A holding the real account does not have is ended in the strategy's own book, whatever its size, with two shares on the bid."""
        def setUp(self):
            import android_live_bridge as bridge, stock_manual_v086 as SM
            from market_trend_wallet_v054 import TrendWalletV054
            from stock_ma_engine import StockMAService
            d = tempfile.TemporaryDirectory(ignore_cleanup_errors=True); self.addCleanup(d.cleanup); root = __import__("pathlib").Path(d.name); self.now = dt.datetime.now(KST); self.book = P.Book()
            self.book._items[("005930", "KRX")] = (10000, 9990, 2, self.now); ma = StockMAService(root / "stock/MA_EPOCH_V067", types.SimpleNamespace(root=root))
            self.rt = types.SimpleNamespace(root=root, started=True, live_enabled=lambda m: False, _halted={}, upbit=None, kiwoom=None, close_store=AtCloseStore(root / "stock/close"),
                                            stock_runner=types.SimpleNamespace(ma=ma, market_map={"005930": ("KOSPI", "x")}, engine=types.SimpleNamespace(book=self.book)))
            self.w = TrendWalletV054(self.rt); self.rt.market_trend = types.SimpleNamespace(lock=__import__("threading").RLock(), _positions={}, standalone_wallet=self.w); self.rt.close_runner = AR.AtCloseRunner(self.rt.close_store)
            bid = lambda rt, code: {"bid": 9990, "bid_qty": 2, "at": dt.datetime.now(KST), "exchange_at": self.now, "source": "T", "depth": SM.VerifiedDepth(code, 9990, 2, dt.datetime.now(KST))}
            for o, n, v in ((bridge, "_RUNTIME", self.rt), (__import__("at_close_bridge"), "close_runner", lambda: self.rt.close_runner), (SM, "verified_stock_bid", bid)): p = mock.patch.object(o, n, v, create=True); p.start(); self.addCleanup(p.stop)
        def test_market_trend(self):
            pos, why = self.w.buy("stock", "30m", "005930", "x", 10000, 2, self.now, "b1", 29.5); self.assertEqual(why, "BOUGHT"); self.assertFalse(R.release("trend", str(pos.position_id), "005930", "1"))
            self.assertTrue(R.release("trend", str(pos.position_id), "005930", str(pos.qty))); self.assertEqual(self.w.open_positions("stock"), []); self.assertTrue(R.release("trend", str(pos.position_id), "005930", str(pos.qty)))
        def test_closing_bet(self):
            self.assertTrue(self.rt.close_runner.engine.open("CLOSE", {"code": "005930", "name": "x", "rank": 1}, None, 10000, 2, {})[0]); p = self.rt.close_store.open_positions()[0]
            self.assertTrue(R.release("close", str(p["id"]), "005930", str(p["qty"]))); self.assertEqual(self.rt.close_store.open_positions(), [])
        def test_news(self):
            import news_runner_v0333 as N
            sold = []; b = types.SimpleNamespace(_lock=__import__("threading").RLock(), positions={3: {"code": "005930", "qty_open": 7, "mark": 500, "entry_price": 400}}, last={}, _sell=lambda p, q, px, why, now: sold.append((q, px, why)) or {"closed": True})
            with mock.patch.dict(N._STATE, {"bridge": b}): self.assertTrue(R.release("news", "3", "005930", "7")); self.assertTrue(R.release("news", "4", "1", "1"))
            self.assertEqual(sold, [(7, 500, "LIVE_NOT_HELD")]); self.assertFalse(R.release("news", "3", "005930", "7"))
        def test_coin_and_perpetual(self):
            import hub_manual_sell_v179 as HM, unified_book_v042 as UB, unified_ledger_v042 as LG, unified_v042 as U
            led = LG.Ledger(self.rt.root); st, ev = UB.new_state(), []; now = int(dt.datetime.now().timestamp())
            a = UB.open_position(st, ev, UB.LONG, "REL", "KRW-XRP", 800.0, 300000, now // 86400, now, now // 86400); b = UB.open_position(st, ev, UB.SHORT, "REJ", "KRW-SOL", 90.0, 200000, now // 86400, now, now // 86400, side=UB.SHORT)
            led.apply(st, ev); led.close(); ids = [p["id"] for p in st["positions"]]; self.assertEqual(len(ids), 2)
            held = lambda: {p["id"] for p in (lambda l: (l.load_state()["positions"], l.close())[0])(LG.Ledger(self.rt.root))}
            with mock.patch.object(HM, "upbit_bid", lambda m: (_ for _ in ()).throw(ValueError("NO_BID"))): self.assertFalse(R.release("unified", str(ids[0]), "KRW-XRP", "1")); self.assertEqual(held(), set(ids))
            with mock.patch.object(HM, "upbit_bid", lambda m: 810.0), mock.patch.object(U, "Source", lambda: types.SimpleNamespace(perp_markets=lambda: {"KRW-SOL": 91.0}, funding=lambda *x: 0.0)):
                self.assertTrue(R.release("unified", str(ids[0]), "KRW-XRP", "300000")); self.assertEqual(held(), {ids[1]}); self.assertTrue(R.release("unified", str(ids[1]), "KRW-SOL", "200000")); self.assertEqual(held(), set()); self.assertTrue(R.release("unified", str(ids[1]), "KRW-SOL", "200000"))

    class Silent(Release):
        """The feed says nothing at all: the price asked for at Kiwoom alone must bring each strategy's own sale."""
        test_market_trend = test_closing_bet = test_news = test_coin_and_perpetual = None
        def setUp(self):
            super().setUp(); import d_gmo_runtime as G, d_minute_repair_fast as F, market_trend_runtime_v043 as MT, stock_ma_engine as M
            me = self; self.now = dt.datetime(2026, 11, 26, 10, 0, 0, tzinfo=KST)
            class Clock(dt.datetime):
                @classmethod
                def now(cls, tz=None): return me.now
            self.Clock = Clock; fake = types.SimpleNamespace(datetime=Clock, timedelta=dt.timedelta, timezone=dt.timezone, date=dt.date, time=dt.time); self.sr = self.rt.stock_runner; self.book._items[("005930", "KRX")] = (10000, 9990, 2, self.now); self.sr._latest_krx_trades = {}
            self.sr.gmo = types.SimpleNamespace(holding_codes=lambda: frozenset(), _lock=__import__("threading").RLock(), last_book={})
            for o, n, v in ((R, "dt", fake), (MT, "dt", fake), (M, "datetime", Clock), (M, "live_session", lambda *a: True), (F, "now_kst", lambda: self.now), (AR, "now_kst", lambda: self.now), (sys.modules["at_close_engine"], "now_kst", lambda: self.now)): p = mock.patch.object(o, n, v); p.start(); self.addCleanup(p.stop)
        def ask(self, price, sec=5, code="005930"): self.now += dt.timedelta(seconds=sec); return R.give({code: (price, price + 10, price)})
        def test_who_is_silent(self):
            t = lambda ago: tick(1, self.now - dt.timedelta(seconds=ago)); self.sr._latest_krx_trades = {"A": t(2), "B": t(9)}; self.assertEqual(R.quiet({"A", "B", "C"}, 5), {"B", "C"})
            self.rt.stock_runner = None; self.assertEqual(R.quiet({"A"}, 5), {"A"})
        def test_nobody_else_is_told(self): self.assertEqual(self.ask(8000), [])
        def test_market_trend_stop(self):
            import market_trend_runtime_v043 as MT
            co = MT.Coordinator(self.rt); self.rt.market_trend = co; pos, why = co.standalone_wallet.buy("stock", "30m", "005930", "x", 10000, 2, self.now, "b1", 29.5); self.assertEqual(why, "BOUGHT"); co._positions[("stock", "trend", "30m", "005930")] = pos
            held = lambda: [p.qty for p in co.standalone_wallet.open_positions("stock")]; co._process_holds("stock", self.now); self.assertEqual(held(), [pos.qty])
            self.assertEqual(self.ask(9900), [("trend", "005930")]); co._process_holds("stock", self.now); self.assertEqual(held(), [pos.qty]); self.ask(8400); co._process_holds("stock", self.now); self.assertEqual(held(), [])
        def test_ma_stop(self):
            ma = self.sr.ma; import stock_ma_engine as M; day = self.now
            with M._connect(ma.db) as c: c.execute("INSERT INTO positions(candidate_id,tf,code,name,entry_at,entry_date,entry,qty,qty0,first_qty,target,low,ref_close,bodytop,recovery1,peak,midpoint,last_price,hold_sessions) VALUES(1,'30m','005930','x',?,?,10000,50,50,10,11000,9000,9500,9800,9900,10000,9900,10000,9)", (day.isoformat(), day.date().isoformat()))
            ma._refresh_watched(); seen = []
            with mock.patch.object(M.StockMAService, "_exit", lambda s, c, p, bid, now, b: seen.append((bid, b.available_sell(p["code"], "KRX", now, bid, p["qty"])))): self.assertEqual(self.ask(8400), [("ma", "005930")])
            self.assertEqual(seen, [(8400, 50)])
        def test_closing_bet_break_even_after_the_high(self):
            r = self.rt.close_runner; self.assertTrue(r.engine.open("CLOSE", {"code": "005930", "name": "x", "rank": 1}, None, 10000, 2, {})[0]); held = lambda: len(r.store.open_positions()); self.now += dt.timedelta(days=1)
            self.assertEqual(self.ask(10060), [("close", "005930")]); self.assertEqual(held(), 1); self.ask(9990); self.assertEqual(held(), 0)
        def gmo(self):
            s = Sim(tempfile.mkdtemp(), close=5000, open_=5000); self.addCleanup(s.close); s.book(at(9, 0, 5), 5000, 4990, 9); s.print_(at(9, 0, 6), 5000, 9); self.sr.gmo = s.svc; return s
        def go(self, s, when, price): s.clock.set(when); self.now = when; return R.give({CODE: (price, price + 10, price)})
        def test_supply_demand_first_target_then_trail(self):
            s = self.gmo(); q = lambda: getattr(s.svc.engine.positions.get(CODE), "qty", 0); n = q(); self.assertGreater(n, 10); self.assertEqual(self.go(s, at(10, 0), 4000), [("gmo", CODE)]); self.assertEqual(q(), n)
            t = s.svc.engine.positions[CODE].entry_price * (1 + s.svc.engine.positions[CODE].first_profit_target); self.go(s, at(10, 1), int(t) + 20); self.assertLess(q(), n); self.assertGreater(q(), 0); self.go(s, at(10, 2), int(t * .96)); self.assertEqual(q(), 0)
        def test_supply_demand_last_day(self):
            s = self.gmo()
            with mock.patch.object(__import__("d_gmo_runtime"), "_index", lambda *a: 16): self.go(s, at(13, 0), 4900)
            self.assertNotIn(CODE, s.svc.engine.positions)
        def test_news_stop_and_trail(self):
            import test_v0333_news_execution_bridge as T, news_runner_v0333 as N
            for after, last in ((False, 68000), (True, 77000)):
                b = T.Base(); b.setUp(); self.addCleanup(b.tearDown); self.now = T.at(10, 0); p = b.open_position()
                with mock.patch.dict(N._STATE, {"bridge": b.br}):
                    self.assertEqual(self.ask(70100), [("news", "005930")]); self.assertIn(p["id"], b.br.positions)
                    if after: self.ask(80000); self.assertLess(b.br.positions[p["id"]]["qty_open"], 10)
                    self.ask(last); self.assertNotIn(p["id"], b.br.positions)
        def test_one_fault_does_not_stop_the_others(self):
            r = self.rt.close_runner; r.engine.open("CLOSE", {"code": "005930", "name": "x", "rank": 1}, None, 10000, 2, {}); self.now += dt.timedelta(days=1); self.rt.market_trend = types.SimpleNamespace(_positions={1: types.SimpleNamespace(market="stock", symbol="005930", qty=1)}, observe_stock_tick=lambda t: 1 / 0)
            self.assertEqual(self.ask(9700), [("close", "005930")]); self.assertEqual(r.store.open_positions(), []); self.assertIn("give:trend", R.FAULTS); R.FAULTS.clear()

    class Ma(unittest.TestCase):
        def test_a_trade_without_a_book_reaches_the_exit(self):
            import stock_ma_engine as M
            seen = []; book = P.Book()
            with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
                root = __import__("pathlib").Path(d); ma = M.StockMAService(root, types.SimpleNamespace(root=root)); day = dt.datetime.now(KST).replace(hour=10, minute=0)
                with M._connect(ma.db) as c: c.execute("INSERT INTO positions(candidate_id,tf,code,name,entry_at,entry_date,entry,qty,qty0,first_qty,target,low,ref_close,bodytop,recovery1,peak,midpoint,last_price,hold_sessions) VALUES(1,'30m','005930','x',?,?,10000,50,50,10,11000,9000,9500,9800,9900,10000,9900,10000,9)", (day.isoformat(), day.date().isoformat())); c.commit()
                ma._refresh_watched()
                class Clock(dt.datetime):
                    @classmethod
                    def now(cls, tz=None): return day
                with mock.patch.object(M, "datetime", Clock), mock.patch.object(M, "live_session", lambda *a: True), mock.patch.object(M.StockMAService, "_exit", lambda self, c, p, bid, now, b: seen.append((bid, b.available_sell(p["code"], "KRX", now, bid, p["qty"])))): ma.on_tick(tick(8400, day), book)
            self.assertEqual(seen, [(8400, 50)])

if __name__ == "__main__": unittest.main()
