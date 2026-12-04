#!/usr/bin/env python3
"""1.1.6 (#240): the stock ledger gate is split in two; the independent half no longer holds the gate the paper trades wait on."""
import os
import sqlite3
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import d_storage
import stock_gate_split_v116 as G


def make():
    return G.SplitGate(d_storage.TradePriorityRLock(), d_storage.TradePriorityRLock())


def run_in(name, fn):
    out = {}

    def work():
        out["v"] = fn()

    th = threading.Thread(target=work, name=name)
    th.start()
    return th, out


class Gate(unittest.TestCase):
    def test_a_research_worker_holding_the_gate_does_not_make_the_trade_wait(self):
        gate = make()
        started, release = threading.Event(), threading.Event()

        def research():
            with gate:
                started.set()
                release.wait(5)

        th = threading.Thread(target=research, name="ARTITRADE_D_CANDIDATE_RESEARCH_ONLY")
        th.start()
        started.wait(2)
        t0 = time.perf_counter()
        with gate.urgent():                                                      # the paper tick of the main thread
            pass
        waited = time.perf_counter() - t0
        release.set()
        th.join()
        self.assertLess(waited, 0.1)

    def test_two_trade_threads_still_exclude_each_other(self):
        gate = make()
        inside, order = threading.Event(), []

        def first():
            with gate:
                inside.set()
                time.sleep(0.4)
                order.append("first")

        a = threading.Thread(target=first, name="ARTITRADE_D_FAST_PAPER_TICKS")
        a.start()
        inside.wait(2)
        t0 = time.perf_counter()
        with gate:
            order.append("second")
        self.assertGreaterEqual(time.perf_counter() - t0, 0.3)
        a.join()
        self.assertEqual(order, ["first", "second"])

    def test_signal_enqueue_workers_stay_on_the_trading_gate(self):
        for name in ("artitrade-fix14-higher-frame-rest", "ARTITRADE_D_HISTORY_INDICATORS", "artitrade-fix12-5m-gap-repair", "ARTITRADE_D_FAST_PAPER_TICKS", "asyncio_3", "Dummy-4"):
            gate = make()
            picked = []
            th, _ = run_in(name, lambda: picked.append(gate._pick() is gate.trade))
            th.join()
            self.assertEqual(picked, [True], name)

    def test_research_preload_probe_and_after_hours_workers_use_the_data_gate(self):
        for name in ("ARTITRADE_D_CANDIDATE_RESEARCH_ONLY", "ARTITRADE_D_REALTIME_READONLY", "ARTITRADE_KRX_AFTERMARKET_POLICY_PROBE", "ARTITRADE_V0530_OFFHOURS"):
            gate = make()
            picked = []
            th, _ = run_in(name, lambda: picked.append(gate._pick() is gate.data))
            th.join()
            self.assertEqual(picked, [True], name)

    def test_data_domain_override_moves_a_screen_snapshot_to_the_data_gate(self):
        gate = make()
        hold, got = threading.Event(), threading.Event()
        with gate:                                                               # the main thread holds the trading gate
            def screen():
                with G.data_domain():
                    with gate:
                        got.set()
            th = threading.Thread(target=screen, name="Dummy-9")
            th.start()
            self.assertTrue(got.wait(1.0))                                       # the screen read was not blocked by the trade
            th.join()

    def test_reentrant_release_pairs_and_foreign_release_is_refused(self):
        gate = make()
        with gate:
            with gate:
                self.assertEqual(gate.trade._depth, 2)
            self.assertEqual(gate.trade._depth, 1)
        self.assertIsNone(gate.trade._owner)
        with self.assertRaises(RuntimeError):
            gate.release()
        self.assertTrue(gate.acquire(timeout=0.1))
        gate.release()

    def test_acquire_timeout_and_nonblocking_follow_the_real_gate(self):
        gate = make()
        held, done = threading.Event(), threading.Event()

        def holder():
            with gate:
                held.set()
                done.wait(3)

        th = threading.Thread(target=holder, name="ARTITRADE_D_FAST_PAPER_TICKS")
        th.start()
        held.wait(2)
        self.assertFalse(gate.acquire(blocking=False))
        self.assertFalse(gate.acquire(timeout=0.1))
        done.set()
        th.join()
        self.assertTrue(gate.acquire(timeout=0.5))
        gate.release()

    def test_nested_trade_then_data_gate_releases_in_order(self):
        gate = make()
        with gate:
            with G.data_domain():
                with gate:
                    self.assertIsNotNone(gate.data._owner)
            self.assertIsNone(gate.data._owner)
            self.assertIsNotNone(gate.trade._owner)
        self.assertIsNone(gate.trade._owner)

    def test_diagnostics_read_the_trading_gate_and_metrics_carry_both(self):
        gate = make()
        with gate:
            self.assertIsNotNone(gate._owner)                                    # runtime_diag reads lock._owner / _started / _holder_name
            self.assertTrue(hasattr(gate, "_holder_name"))
        m = gate.snapshot_metrics(reset=True)
        self.assertIn("normal_max_hold_ms", m)
        self.assertIn("data_gate", m)


class StoreInstall(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.native_init = d_storage.DStore.__init__
        self.native_rank = d_storage.DStore.record_rank_snapshot
        G._INSTALLED[0] = False
        self.addCleanup(self.restore)

    def restore(self):
        d_storage.DStore.__init__ = self.native_init
        d_storage.DStore.record_rank_snapshot = self.native_rank
        G._INSTALLED[0] = False

    def test_new_stores_get_the_split_gate_and_the_switch_files_turn_it_off(self):
        self.assertTrue(G.install(d_storage))
        self.assertFalse(G.install(d_storage))                                   # idempotent
        s = d_storage.DStore(self.tmp.name)
        self.assertIsInstance(s.lock, G.SplitGate)
        off = Path(self.tmp.name) / "off"
        off.mkdir()
        (off / G.OFF_FILE).write_text("1")
        self.assertNotIsInstance(d_storage.DStore(str(off)).lock, G.SplitGate)
        with patch.dict(os.environ, {"ARTITRADE_GATE_SPLIT": "0"}):
            self.assertNotIsInstance(d_storage.DStore(self.tmp.name + "/x").lock, G.SplitGate)

    def test_the_ledger_stays_correct_while_research_and_trade_write_at_the_same_time(self):
        G.install(d_storage)
        store = d_storage.DStore(self.tmp.name)
        with store.lock, store.connect() as c:
            c.execute("INSERT OR REPLACE INTO accounts(tf,cash,realized_pnl,last_update) VALUES('5m',1000000,0,'')")
        errors, stop = [], threading.Event()

        def research():
            try:
                n = 0
                while not stop.is_set():
                    with store.lock, store.connect() as c:                      # data gate: a long bookkeeping write
                        c.executemany("INSERT INTO audit(event_key,ts,tf,code,category,payload,seen_at) VALUES(?,?,?,?,?,?,?)",
                                      [("r%d-%d" % (n, i), "t", "5m", "000000", "RESEARCH", "{}", "t") for i in range(300)])
                    n += 1
            except Exception as exc:
                errors.append(("research", repr(exc)))

        th = threading.Thread(target=research, name="ARTITRADE_D_CANDIDATE_RESEARCH_ONLY")
        th.start()
        try:
            for i in range(60):                                                  # the paper ticks of the main thread
                with store.lock.urgent(), store.connect() as c:
                    c.execute("UPDATE accounts SET cash=cash-1, last_update=? WHERE tf='5m'", (str(i),))
        except Exception as exc:
            errors.append(("trade", repr(exc)))
        stop.set()
        th.join()
        self.assertEqual(errors, [])
        with store.connect() as c:
            self.assertEqual(c.execute("SELECT cash FROM accounts WHERE tf='5m'").fetchone()[0], 1000000 - 60)
            self.assertGreater(c.execute("SELECT COUNT(*) FROM audit").fetchone()[0], 0)

    def test_rank_bookkeeping_runs_on_the_data_gate(self):
        G.install(d_storage)
        store = d_storage.DStore(self.tmp.name)
        seen = []
        original = store.lock.data.acquire

        def spy(*a, **kw):
            seen.append(True)
            return original(*a, **kw)

        store.lock.data.acquire = spy
        store.record_rank_snapshot({"005930": (1, 100)}, {"005930": ("KOSPI", "삼성전자")}, at="20261204090000")
        self.assertTrue(seen)


class Wiring(unittest.TestCase):
    def test_runtime_installs_it_and_wraps_the_screen_snapshot(self):
        rt = (Path(__file__).resolve().parents[1] / "app/src/main/python/android_runtime_v078.py").read_text("utf8")
        self.assertIn("stock_gate_split_v116", rt)
        self.assertIn("_gate_data_domain()", rt)

    def test_the_trading_half_is_never_moved(self):
        text = Path(G.__file__).read_text("utf8")
        for name in ("fix14", "HISTORY_INDICATORS", "FAST_PAPER_TICKS", "gap-repair"):
            self.assertNotIn('"%s' % name.upper(), text.split("DATA_THREAD_MARKS =")[1].split("\n")[0])


if __name__ == "__main__":
    unittest.main()
