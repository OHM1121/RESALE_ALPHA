"""0.7.3: stop / resume a strategy or one time frame (coin and stock): no new entry, no waiting order, no blocking of other frames; exits untouched."""
from __future__ import annotations

import datetime as dt
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import ma_v067_coin_runtime as hc
import ma_v067_stock_runtime as hs
import market_trend_1118_runtime as nt
import reference_1118_runtime as ref
import strategy_pause_hooks_v0730 as hooks
import strategy_pause_v0730 as pause
from d_storage import DStore, KST
from d_upbit import CoinLedger
from d_v19_portfolio import D19PaperEngine

ref.install(); hs.install(); hc.install(); nt.install()
hooks.install()
SRC = Path(__file__).resolve().parents[1] / "app/src/main/python"
CT = dt.datetime(2026, 11, 18, 9, 29, 55, tzinfo=KST)
ST = dt.datetime(2026, 11, 18, 13, 28, 5, tzinfo=KST)


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="artitrade-v0730-")
        self.root = Path(self.tmp.name)
        self._retired = pause.RETIRED
        self._retired_frames = pause.RETIRED_FRAMES
        pause.RETIRED = ()                                   # 1.3.3: coin reference / stock at are discarded (always stopped); these tests check the GENERIC stop mechanism on them
        pause.RETIRED_FRAMES = ()                            # 0.3.46: coin/ma/day is discarded; generic pause tests verify all frames
        pause.reset_for_test()
        pause.configure(self.root)
        pause.add_pause_listener(hooks._on_stop)

    def tearDown(self):
        pause.RETIRED = self._retired
        pause.RETIRED_FRAMES = self._retired_frames
        pause.reset_for_test()
        self.tmp.cleanup()


class Store(Base):
    def test_scopes_persist_resume_and_validate(self):
        pause.set_paused("coin", "reference", "5m", True)
        self.assertTrue(pause.is_paused("coin", "reference", "5m"))
        self.assertFalse(pause.is_paused("coin", "reference", "60m"))
        self.assertFalse(pause.is_paused("stock", "at", "5m"))
        pause.set_paused("stock", "gmo", None, True)
        self.assertTrue(pause.is_paused("stock", "gmo", None))
        saved = json.loads((self.root / pause.FILE_NAME).read_text())
        self.assertEqual(sorted(saved["paused"]), ["coin/reference/5m", "stock/gmo/*"])
        pause.reset_for_test(); pause.configure(self.root)       # restart
        self.assertTrue(pause.is_paused("coin", "reference", "5m"))
        pause.set_paused("coin", "reference", "5m", False)
        self.assertFalse(pause.is_paused("coin", "reference", "5m"))
        with self.assertRaises(ValueError):
            pause.set_paused("coin", "trend", "5m", True)         # retired frame is not a scope
        with self.assertRaises(ValueError):
            pause.set_paused("stock", "nope", None, True)

    def test_whole_strategy_covers_every_frame_and_resume_clears_frames(self):
        pause.set_paused("coin", "ma", "30m", True)
        pause.set_paused("coin", "ma", None, True)
        for f in ("5m", "30m", "60m", "day"):
            self.assertTrue(pause.is_paused("coin", "ma", f))
        pause.set_paused("coin", "ma", None, False)
        self.assertFalse(any(pause.is_paused("coin", "ma", f) for f in ("5m", "30m", "60m", "day")))
        self.assertEqual(pause.active_frames("coin", "ma", ("5m", "30m")), ("5m", "30m"))

    def test_request_entry_point_and_corrupt_file_fail_open(self):
        out = json.loads(pause.request(json.dumps({"op": "set", "market": "coin", "strategy": "trend", "frame": "60m", "paused": True})))
        self.assertTrue(out["ok"])
        row = [r for r in out["state"]["markets"]["coin"] if r["id"] == "trend"][0]
        self.assertEqual(row["paused_frames"], ["60m"])
        self.assertFalse(json.loads(pause.request("{bad"))["ok"])
        (self.root / pause.FILE_NAME).write_text("not json")
        pause.reset_for_test(); pause.configure(self.root)
        self.assertFalse(pause.is_paused("coin", "trend", "60m"))   # unreadable state never blocks trading
        self.assertEqual(pause.snapshot()["read_errors"], 1)


class CoinReference(Base):
    CAND = dict(market="KRW-SIMAT", ref_end="2026-11-18T09:30:00+09:00", score=80, limit="115", target="119",
                features=dict(low=105, high=120, bodytop=115, open=118, close=114, v24_first_fraction=".30"))

    ENDS = {"5m": 300, "30m": 1800, "60m": 3600}

    def cand(self, frame, ref_at):
        end = (dt.datetime.fromisoformat(ref_at) + dt.timedelta(seconds=self.ENDS[frame])).isoformat()
        return dict(self.CAND, frame=frame, ref_at=ref_at, ref_end=end)

    def book(self, now, bid=114, ask=115):
        return dict(market="KRW-SIMAT", bid=str(bid), ask=str(ask), bid_size="10000000", ask_size="10000000",
                    timestamp=int(now.timestamp() * 1000), sr_tick_size="0.01")

    def test_stopped_frame_creates_no_waiting_order_and_resume_restores_it(self):
        led = CoinLedger(self.root / "coin" / "base")
        pause.set_paused("coin", "reference", "30m", True)
        self.assertFalse(led.record_candidate(self.cand("30m", "2026-11-18T09:00:00+09:00"), "SIM", CT))
        with led.connect() as c:
            self.assertEqual(c.execute("SELECT COUNT(*) FROM orders").fetchone()[0], 0)
        pause.set_paused("coin", "reference", "30m", False)
        self.assertTrue(led.record_candidate(self.cand("30m", "2026-11-18T09:00:00+09:00"), "SIM", CT))
        with led.connect() as c:
            self.assertEqual(c.execute("SELECT status FROM orders").fetchone()["status"], "PENDING")

    def test_waiting_order_of_a_stopped_frame_is_cancelled_and_never_fills(self):
        led = CoinLedger(self.root / "coin" / "base")
        self.assertTrue(led.record_candidate(self.cand("30m", "2026-11-18T09:00:00+09:00"), "SIM", CT))
        pause.set_paused("coin", "reference", "30m", True)
        now = CT + dt.timedelta(seconds=1)
        with patch.object(ref, "_market_score", return_value=10.):
            led.process_book(self.book(now), now)
        with led.connect() as c:
            self.assertEqual(c.execute("SELECT status FROM orders").fetchone()["status"], "CANCELLED")
            self.assertEqual(c.execute("SELECT COUNT(*) FROM positions").fetchone()[0], 0)
            self.assertEqual(c.execute("SELECT COUNT(*) FROM executions").fetchone()[0], 0)
            last = c.execute("SELECT decision FROM candidate_decisions ORDER BY id DESC LIMIT 1").fetchone()[0]
            self.assertEqual(last, hooks.REASON)

    def test_owner_example_5m_waits_1h_signals_5m_stopped_then_1h_buys(self):
        led = CoinLedger(self.root / "coin" / "base")
        self.assertTrue(led.record_candidate(self.cand("5m", "2026-11-18T09:20:00+09:00"), "SIM", CT))
        self.assertTrue(led.record_candidate(self.cand("60m", "2026-11-18T08:30:00+09:00"), "SIM", CT))
        pause.set_paused("coin", "reference", "5m", True)
        now = CT + dt.timedelta(seconds=1)
        with patch.object(ref, "_market_score", return_value=10.):
            led.process_book(self.book(now), now)
        with led.connect() as c:
            frames = [r["tf"] for r in c.execute("SELECT tf FROM positions WHERE market='KRW-SIMAT'")]
            status = {r["tf"]: r["status"] for r in c.execute("SELECT tf,status FROM orders")}
        self.assertEqual(frames, ["60m"])
        self.assertEqual(status["5m"], "CANCELLED")
        self.assertEqual(status["60m"], "BOUGHT")

    def test_held_position_is_not_touched_by_a_stop(self):
        led = CoinLedger(self.root / "coin" / "base")
        self.assertTrue(led.record_candidate(self.cand("30m", "2026-11-18T09:00:00+09:00"), "SIM", CT))
        now = CT + dt.timedelta(seconds=1)
        with patch.object(ref, "_market_score", return_value=10.):
            led.process_book(self.book(now), now)
        pause.set_paused("coin", "reference", None, True)           # whole strategy
        with led.connect() as c:
            self.assertEqual(c.execute("SELECT status FROM positions").fetchone()["status"], "OPEN")
        later = now + dt.timedelta(seconds=2)
        with patch.object(ref, "_market_score", return_value=10.):
            led.process_book(self.book(later, bid=131, ask=132), later)   # exit rules still run
        with led.connect() as c:
            sells = c.execute("SELECT COUNT(*) FROM executions WHERE side='SELL'").fetchone()[0]
        self.assertGreaterEqual(sells, 1)


class StockAt(Base):
    def test_waiting_rows_of_a_stopped_frame_are_cancelled_and_the_other_frame_buys(self):
        store = DStore(self.root / "stock")
        e = D19PaperEngine(store)
        code = "990001"
        with store.lock, store.connect() as c:
            for tf, sid_key in (("5m", "A"), ("60m", "B")):
                c.execute("INSERT INTO bars(code,market,frame,ts,open,high,low,close,volume,source) VALUES(?,?,?,?,?,?,?,?,?,?)",
                          (code, "KOSDAQ", tf, "20261117133000", 2600, 3200, 2500, 2800, 15000, "SYNTHETIC_0B"))
                c.execute("INSERT INTO signals(event_key,ts,tf,code,name,market,ref_ts,buy_price,target,score,features,decision) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                          ("SIM_" + sid_key, "20261117140000", tf, code, "SIM", "KOSDAQ", "20261117133000", 2500, 2800, 69., '{"ranking_engine":"AT_DIVERSE_1_1_ACTIVE"}', "PENDING"))
                sid = c.execute("SELECT last_insert_rowid()").fetchone()[0]
                c.execute("INSERT INTO v19_orders(signal_id,code,tf,venue,score,limit_won,since_ts,status) VALUES(?,?,?,?,?,?,?,?)",
                          (sid, code, tf, "KRX", 70. if tf == "5m" else 60., 2600, "20261117140000", "PENDING"))
            pause.set_paused("stock", "at", "5m", True)
            rows = e._choose_orders(c, code, "20261118132805", "KRX")
            self.assertEqual({r["tf"] for r in rows}, {"60m"})        # the stopped frame (higher score) does not shadow the 60m frame
            hooks.cancel_v19_waiting(e, c, "20261118132805")
            st = {r["tf"]: r["status"] for r in c.execute("SELECT tf,status FROM v19_orders")}
            self.assertEqual(st, {"5m": "CANCELLED_STRATEGY_PAUSED_V0730", "60m": "PENDING"})
            order5 = c.execute("SELECT * FROM v19_orders WHERE tf='5m'").fetchone()
            self.assertEqual(e._buy_limit_depth(c, order5, ST, "KRX", 2600, 1000), (False, hooks.REASON))


class OtherEntries(Base):
    def test_trend_wallet_close_and_gmo_gates(self):
        from market_trend_wallet_v054 import TrendWalletV054
        pause.set_paused("coin", "trend", "60m", True)
        pause.set_paused("stock", "close", None, True)
        pause.set_paused("stock", "gmo", None, True)
        self.assertEqual(TrendWalletV054.buy(object(), "coin", "60m", "KRW-X", "X", 1, 1, None, "k", 20.), (None, hooks.REASON))
        import at_close_engine
        self.assertEqual(at_close_engine.PaperEngine.open(object(), "s", {}, 1, 1, 1, {}), (False, hooks.REASON))
        import gmo_d1_preplan_v097 as gmo
        self.assertFalse(gmo.Preplanner._entry_authorized(object()))

    def test_frame_loops_filter_stopped_frames_before_choosing(self):
        trend = (SRC / "market_trend_1118_runtime.py").read_text(encoding="utf-8")
        i = trend.index("for frame in TREND_FRAMES:\n            k=(market,code,frame)")
        self.assertIn('is_paused(market,"trend",frame):continue', trend[i:i + 400])
        self.assertLess(trend.index('is_paused(market,"trend",frame)'), trend.index("choices.append((frame,rsi,condition,old))"))
        coin = (SRC / "ma_v067_coin_runtime.py").read_text(encoding="utf-8")
        self.assertIn("active_frames('coin','ma',('5m','30m','60m','day'))", coin)
        self.assertIn("is_paused('coin','ma',order['tf'])", coin)
        stock = (SRC / "ma_v067_stock_runtime.py").read_text(encoding="utf-8")
        self.assertIn("is_paused('stock','ma',frame):continue", stock)

    def test_runtime_installs_hooks_and_exposes_the_service_entry(self):
        rt = (SRC / "android_runtime_v078.py").read_text(encoding="utf-8")
        self.assertIn("_strategy_pause_hooks_v0730.install()", rt)
        self.assertIn("def strategy_pause_v0730(request):", rt)
        self.assertEqual(pause._STATE.get("install_failed", []), [])


if __name__ == "__main__":
    unittest.main()


class StoppedMeansNoSetupV078(Base):
    """0.7.8: a stopped scope does no entry-side work at all (watchdog rows, watches, candle prefetch, near-signal pins, signals), not just hides it."""

    def test_new_signal_of_a_stopped_stock_frame_never_becomes_a_waiting_order(self):
        store = DStore(self.root / "stock")
        e = D19PaperEngine(store)
        with store.lock, store.connect() as c:
            c.execute("INSERT INTO bars(code,market,frame,ts,open,high,low,close,volume,source) VALUES(?,?,?,?,?,?,?,?,?,?)",
                      ("990001", "KOSDAQ", "5m", "20261117133000", 2600, 3200, 2500, 2800, 15000, "SYNTHETIC_0B"))
            c.execute("INSERT INTO signals(event_key,ts,tf,code,name,market,ref_ts,buy_price,target,score,features,decision) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                      ("SIM_P", "20261118132000", "5m", "990001", "SIM", "KOSDAQ", "20261117133000", 2500, 2800, 69., '{"ranking_engine":"AT_DIVERSE_1_1_ACTIVE"}', "NEW"))
            pause.set_paused("stock", "at", "5m", True)
            e._enqueue_signals(c, "20261118132805")
            self.assertEqual(c.execute("SELECT COUNT(*) FROM v19_orders").fetchone()[0], 0)
            self.assertEqual(c.execute("SELECT decision FROM signals").fetchone()[0], "EXCLUDED_STRATEGY_PAUSED_V0730")

    def test_every_entry_side_worker_consults_the_stop_state(self):
        def text(name):
            return (SRC / name).read_text(encoding="utf-8")
        wd = text("market_trend_runtime_v043.py")
        self.assertEqual(wd.count("is_paused(market,'ma',frame)]   # 0.7.8: a stopped MA frame is not audited"), 2)      # MA watchdog: stock and coin
        self.assertIn("pairs=[p for p in pairs if p in held_set or not _paused(market,'trend',p[1])]", wd)              # candle prefetch
        self.assertIn("active_frames('coin','ma',('5m','30m','60m','day'))", text("ma_v067_coin_runtime.py"))
        self.assertIn("a stopped MA frame is neither watched nor recorded", text("ma_v067_coin_runtime.py"))             # coin tick lane
        near = text("stock_ma_trend_coverage_v0260.py")
        self.assertIn('is_paused("stock", "ma", frame)', near)
        self.assertIn('is_paused("stock", "trend", frame)', near)
        self.assertIn("active_frames('stock','ma',tuple(frames))", text("ma_v061_stock_runtime.py"))
