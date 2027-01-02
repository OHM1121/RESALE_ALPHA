"""실전 (owner 2027-01-02): 계좌 내 모든 시드 활용, and MA / 마켓트렌드 as ONE strategy each without time frames. The real wallets of the engine, no network."""
import json, os, pathlib, sqlite3, sys, tempfile, threading, types, unittest
os.environ["ARTITRADE_EDITION"] = "LIVE"      # read when the engine modules load; runall gives every test file a process of its own
from dataclasses import dataclass
SRC = pathlib.Path(__file__).resolve().parents[1] / "app/src/main/python"; sys.path.insert(0, str(SRC))
import news_risk_guard as G, strategy_pause_v0730 as PS, unified_book_v042 as B, unified_ledger_v042 as LG
from market_trend_wallet_v054 import TrendWalletV054
from stock_ma_engine import StockMAService
from at_close_store import AtCloseStore
import android_operation_bridge as O
import market_score_size_v0200 as SZ


@dataclass(frozen=True)
class Cfg: seed: float = 2e6; max_positions: int = 4; fraction_per_position: float = .25


class AllCash(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.TemporaryDirectory(ignore_cleanup_errors=True); self.root = r = pathlib.Path(self.d.name); self.keep = (O.core, G.SEED_KRW, G.MAX_SLOTS, PS.is_paused); self.size = SZ.decision; SZ.decision = lambda *a, **k: {"factor": SZ.FULL, "block": None, "score": None}      # the market filter is not what is tested here
        eng = types.SimpleNamespace(cash=2e6, realized=0.0, cfg=Cfg()); gmo = types.SimpleNamespace(engine=eng, _lock=threading.RLock(), _persist=lambda x: None); ma = StockMAService(r / "ma", types.SimpleNamespace())
        self.rt = types.SimpleNamespace(root=r, close_store=AtCloseStore(r / "close"), stock_runner=types.SimpleNamespace(ma=ma, gmo=gmo), market_trend=types.SimpleNamespace(standalone_wallet=TrendWalletV054(types.SimpleNamespace(root=r))))
        O.core = types.SimpleNamespace(_RUNTIME=self.rt); PS.is_paused = lambda *a: False; self.path = O._path(self.rt)
    def tearDown(self): O.core, G.SEED_KRW, G.MAX_SLOTS, PS.is_paused = self.keep; SZ.decision = self.size; self.d.cleanup()
    JOBS = {"stock.ma", "stock.trend", "stock.close", "stock.gmo", "stock.news", "coin.unified"}
    def save(self, *marked, **seeds):
        """The owner presses 계좌 설정 저장."""
        d = O._defaults()
        for k in O.CASH_KEYS:
            n = d[O.CASH_KEYS[k]][k]
            if k in marked: n["all_cash"] = True
            if k in seeds: n["seed"] = seeds[k]
        run = O._apply_runtime; O._apply_runtime = lambda rt, data, only=None: run(rt, data, (only or self.JOBS) & self.JOBS)
        try: return json.loads(O.apply(json.dumps(d)))
        finally: O._apply_runtime = run
    def seed(self, k): return O._wallet(self.rt, k)[0]
    def idle(self, k): return O._wallet(self.rt, k)[1]
    def test_a_mark_is_saved_and_the_typed_seed_survives(self):
        self.assertTrue(self.save("gmo", "ma", gmo=3_000_000)["ok"]); saved = O._load(self.rt); self.assertEqual((saved["stock"]["gmo"], saved["stock"]["ma"]["all_cash"]), ({"seed": 3_000_000, "max_positions": 4, "all_cash": True}, True)); self.assertNotIn("all_cash", saved["stock"]["close"])
    def test_every_strategy_runs_with_the_account_cash_and_returns_to_its_seed(self):
        self.save(*O.CASH_KEYS); got = O.follow_cash({k: 30_000_000 for k in O.CASH_KEYS}); self.assertEqual(set(got), set(O.CASH_KEYS)); self.assertEqual({k: v["won"] for k, v in got.items()}, dict.fromkeys(O.CASH_KEYS, 30_000_000))
        self.assertEqual([self.seed(k) for k in ("ma", "trend", "close", "gmo")] + [G.SEED_KRW], [30_000_000] * 5); self.assertEqual([self.idle(k) for k in ("ma", "trend", "close", "gmo")], [30_000_000] * 4)
        self.assertEqual(self.rt.close_store.settings()["CLOSE"]["max_symbol_won"], 7_500_000); self.assertEqual(O._load(self.rt)["stock"]["close"]["seed"], 2_000_000)
        self.save(); self.assertEqual([self.seed(k) for k in ("ma", "trend", "close", "gmo")] + [G.SEED_KRW], [2_000_000, 6_000_000] + [2_000_000] * 3); self.assertEqual(O.follow_cash({}), {}); self.assertEqual(O._cash_won(self.rt), {})
    def test_a_restart_goes_on_with_the_last_cash(self):
        self.save("close"); O.follow_cash({"close": 12_000_000}); O._apply_close(self.rt, {"seed": 2_000_000, "max_positions": 4}); O._apply_runtime(self.rt, O._with_cash(self.rt, O._load(self.rt), O._cash_won(self.rt))[0], self.JOBS); self.assertEqual(self.idle("close"), 12_000_000)
    def test_small_changes_are_left_alone_and_money_taken_out_is_followed(self):
        self.save("close"); O.follow_cash({"close": 10_000_000}); O.follow_cash({"close": 10_050_000}); self.assertEqual(self.idle("close"), 10_000_000); O.follow_cash({"close": 4_000_000}); self.assertEqual(self.idle("close"), 4_000_000); O.follow_cash({"close": 0}); self.assertEqual(self.idle("close"), 10_000)
    def test_losses_and_profits_are_not_counted_twice(self):
        for booked in (-2_000_000, 3_000_000):
            for k, f, sql in (("ma", self.rt.stock_runner.ma.db, "UPDATE accounts SET cash=cash+?,realized=realized+? WHERE tf='30m'"), ("close", None, "UPDATE wallets SET cash=cash+?,realized=realized+? WHERE strategy='CLOSE'")):
                with self.subTest(k=k, booked=booked):
                    self.save(); self.save(k); O.follow_cash({k: 20_000_000}); self.assertIn(k, O._cash_won(self.rt))
                    if f: cx = sqlite3.connect(str(f)); cx.execute(sql, (booked, booked)); cx.commit(); cx.close()
                    else:
                        with self.rt.close_store.connect() as c: c.execute(sql, (booked, booked))
                    won = 20_000_000 + booked; got = O.follow_cash({k: won})[k]["won"]; idle = self.idle(k); self.assertGreaterEqual(idle, won - 10); self.assertGreaterEqual(got, won - 10); self.assertLessEqual(idle, won + max(0, booked) + max(0, -booked) + 3_000_000)
    def test_the_settings_know_no_time_frames(self):
        d = O._defaults()["stock"]; self.assertEqual((d["ma"], d["trend"]), ({"seed": 2_000_000, "max_positions": 10}, {"seed": 6_000_000, "max_positions": 19})); self.assertTrue(self.save("trend", trend=5_000_000)["ok"])
        self.assertEqual(O._load(self.rt)["stock"]["trend"], {"seed": 5_000_000, "max_positions": 19, "all_cash": True}); self.assertTrue(all(not r["frames"] for m in PS.snapshot()["markets"].values() for r in m))
    def test_only_the_signals_of_the_paper_program_buy(self):
        PS.is_paused = self.keep[3]; self.assertEqual({(s, f): PS.is_paused("stock", s, f) for s in ("ma", "trend") for f in O.FRAMES if f != "5m" or s == "ma"}, {("ma", "5m"): True, ("ma", "30m"): False, ("ma", "60m"): True, ("ma", "day"): True, ("trend", "30m"): False, ("trend", "60m"): False, ("trend", "day"): False})
        PS.set_paused("stock", "ma", "60m", False); PS.set_paused("stock", "ma", "*", False); self.assertTrue(PS.is_paused("stock", "ma", "60m")); PS.reset_for_test()
    def trend(self, n, tf, price=10_000, size=10 ** 6):
        self.rt.stock_runner.market_map = {"%06d" % n: ("KOSPI", "N")}; self.rt.live_enabled = lambda m: False; self.rt.market_trend.standalone_wallet.rt = self.rt
        import datetime as dt; return self.rt.market_trend.standalone_wallet.buy("stock", tf, "%06d" % n, "N", price, size, dt.datetime(2027, 1, 4, 10, n % 60, tzinfo=dt.timezone(dt.timedelta(hours=9))), "bar%d" % n, 15.0)
    def test_three_signals_spend_one_wallet(self):
        self.save(trend=1_000_000); w = self.rt.market_trend.standalone_wallet; w.apply_settings("stock", {f: {"seed": 1_000_000, "max_positions": 4} for f in O.FRAMES}); held = []
        for n, tf in enumerate(("30m", "60m", "day", "60m", "30m", "day"), 1):
            p, why = self.trend(n, tf); held.append(p is not None); a = [w.allocation("stock", f) for f in PS.SIGNALS["trend"]]; self.assertEqual(len({(x["seed"], x["cash"], x["max_positions"], x["positions"]) for x in a}), 1); self.assertGreaterEqual(a[0]["cash"], 0)
        self.assertEqual(held, [True] * 4 + [False] * 2); self.assertEqual(why, "FRAME_MAX_POSITIONS"); self.assertEqual(a[0]["positions"], 4)
        with w._connect("stock") as c: spent = sum(r[0] for r in c.execute("SELECT entry*qty+entry_fee FROM positions")); five = tuple(c.execute("SELECT seed,cash FROM accounts WHERE tf='5m'").fetchone())
        self.assertAlmostEqual(a[0]["cash"], 1_000_000 - spent, delta=4); self.assertEqual(five, (1_000_000, 1_000_000)); self.assertEqual(self.idle("trend"), a[0]["cash"])
    def test_one_stock_is_bought_once_whatever_signal_comes_next(self):
        self.save(); self.assertIsNotNone(self.trend(1, "30m")[0]); self.assertEqual(self.trend(1, "day")[1], "ALREADY_OWNED_OR_PENDING"); self.assertEqual(self.trend(1, "60m")[1], "ALREADY_OWNED_OR_PENDING")
    def test_what_a_sale_brings_is_there_for_every_signal(self):
        self.save(trend=1_000_000); w = self.rt.market_trend.standalone_wallet
        with w._connect("stock") as c: c.execute("UPDATE accounts SET cash=cash+300000,realized=realized+50000 WHERE tf='day'"); c.commit()
        self.assertEqual({f: w.allocation("stock", f)["cash"] for f in PS.SIGNALS["trend"]}, dict.fromkeys(PS.SIGNALS["trend"], 1_300_000)); self.assertEqual(O._wallet(self.rt, "trend"), (1_000_000, 1_300_000, 50_000))
    def test_taking_the_mark_off_while_invested_returns_step_by_step(self):
        self.save("close"); O.follow_cash({"close": 20_000_000}); buy = lambda n: self.rt.close_store.connect().__enter__()
        with self.rt.close_store.connect() as c: c.execute("UPDATE wallets SET cash=cash-15000000")
        self.assertTrue(self.save()["ok"]); self.assertEqual((self.seed("close"), self.idle("close")), (15_000_000, 0)); self.assertNotIn("all_cash", O._load(self.rt)["stock"]["close"])
        with self.rt.close_store.connect() as c: c.execute("UPDATE wallets SET cash=cash+15000000")
        O.follow_cash({}); self.assertEqual((self.seed("close"), O._cash_won(self.rt)), (2_000_000, {}))
    def test_the_mark_goes_off_even_when_another_wallet_refuses(self):
        self.save("close")
        with self.rt.close_store.connect() as c: pass
        cx = sqlite3.connect(str(self.rt.stock_runner.ma.db)); cx.execute("UPDATE accounts SET cash=0"); cx.commit(); cx.close(); d = O._defaults(); d["stock"]["ma"]["seed"] = 1_000_000; out = json.loads(O.apply(json.dumps(d))); self.assertFalse(out["ok"]); self.assertNotIn("all_cash", O._load(self.rt)["stock"]["close"]); self.assertEqual(O._load(self.rt)["stock"]["ma"]["seed"], 2_000_000)
    def book(self, st=None):
        l = LG.Ledger(self.root)
        try:
            if st: l.apply(st, [])
            return l.load_state()
        finally: l.close()
    def test_the_coin_book_follows_both_accounts_and_keeps_its_holdings(self):
        self.save("unified"); st = B.new_state(.4); B.open_position(st, [], B.LONG, "BULL", "KRW-BTC", 1e8, 1_000_000, 1, 86400, 1); st["realized"] = -500_000; st["accounts"]["LONG"]["cash"] -= 500_000; self.book(st)
        self.assertEqual(O.follow_cash({"unified": 25_000_000})["unified"]["won"], 25_000_000); a = self.book(); self.assertAlmostEqual(sum(x["cash"] for x in a["accounts"].values()) + a["positions"][0]["size"], 25_000_000, delta=2); self.assertEqual(a["positions"][0]["size"], 1_000_000)
        O.follow_cash({"unified": 300_000}); a = self.book(); self.assertEqual(a["positions"][0]["size"], 1_000_000); self.assertLess(sum(x["cash"] for x in a["accounts"].values()), 3); self.assertGreaterEqual(min(x["cash"] for x in a["accounts"].values()), 0)
        self.save("unified"); O.follow_cash({"unified": 9_000_000}); self.assertTrue(self.save()["ok"]); self.assertEqual(self.book()["seed"], 8_000_000); self.assertEqual(O._cash_won(self.rt), {"unified": 9_000_000}); O.follow_cash({}); self.assertEqual(O._cash_won(self.rt), {})


if __name__ == "__main__": unittest.main()
