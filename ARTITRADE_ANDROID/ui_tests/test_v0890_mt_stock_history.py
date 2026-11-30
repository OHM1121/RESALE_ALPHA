"""0.8.9 (#210): stock MarketTrend closed-bar history during the session (built IN MEMORY, never written to the shared bars table).

Owner 2026-11-30 ("이력 부족 ... 원인 수정해"): right after every 30m boundary 144 of 153 stocks had no closed history (`OPERATIONAL_WATCH_HISTORY_MISSING`), because
(1) today's regular-session 30m / 60m bars were never built during the session (the engine's 5m -> 30m/60m derivation ran only at start-up),
(2) armed RSI watches / held positions waited behind the same 1 call/s + 120 s per-key throttle as every other pair (the coin lap of 0.6.9 had a priority; the stock lap did not)."""
from __future__ import annotations

import datetime as dt
import inspect
import sqlite3
import threading
import time
import types
import unittest
from pathlib import Path
from unittest import mock

import test_v0550_mt_history_preload as base

h = base.h
runtime = base.runtime
KST = base.KST
CODE = "090710"


class Fake:
    """Coordinator + runner with a real in-memory bars table (no derivation hook: the module builds the rows itself and never writes the table)."""

    def __init__(self):
        self.conn = sqlite3.connect(":memory:", check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("CREATE TABLE bars(code TEXT,market TEXT,frame TEXT,ts TEXT,open REAL,high REAL,low REAL,close REAL,volume REAL,source TEXT)")
        store = types.SimpleNamespace(connect=lambda: base._Conn(self.conn))
        self.runner = types.SimpleNamespace(store=store, market_map={CODE: ("KOSDAQ", "x")})
        self.co = types.SimpleNamespace(rt=types.SimpleNamespace(stock_runner=self.runner), lock=threading.RLock(), _history={}, stop_event=threading.Event(),
                                        _nl1118_watches={}, _positions={})

    def add(self, frame, stamp, close=100.0, source="LIVE_WS_0B", high=None, low=None):
        self.conn.execute("INSERT INTO bars VALUES(?,?,?,?,?,?,?,?,?,?)", (CODE, "KOSDAQ", frame, stamp, close, high if high is not None else close + 1, low if low is not None else close - 1, close, 1000, source))
        self.conn.commit()

    def add_5m(self, day, first_hhmm, count, base=100.0):
        h0, m0 = int(first_hhmm[:2]), int(first_hhmm[2:])
        for i in range(count):
            minutes = h0 * 60 + m0 + 5 * i
            self.add("5m", "%s%02d%02d00" % (day, minutes // 60, minutes % 60), base + i)

    def count(self, frame):
        return self.conn.execute("SELECT COUNT(*) FROM bars WHERE frame=?", (frame,)).fetchone()[0]


def seed_history(fake, last_hhmm_exclusive_day="20261127"):
    """25 older 30m bars up to the previous session's last bar."""
    out = []
    for day in ("20261125", "20261126", "20261127"):
        for k in range(13):
            minutes = 9 * 60 + k * 30
            out.append("%s%02d%02d00" % (day, minutes // 60, minutes % 60))
    for stamp in out[-30:]:
        fake.add("30m", stamp)


@unittest.skipUnless(base.RUNTIME, "needs the original engine on sys.path")
class Derive(unittest.TestCase):
    NOW = dt.datetime(2026, 11, 30, 9, 31, 0, tzinfo=KST)

    def test_a_just_completed_bar_is_built_in_memory_from_six_complete_5m_bars(self):
        fake = Fake()
        seed_history(fake)
        fake.add_5m("20261130", "0900", 6)                                              # 09:00 .. 09:25 : the 09:00 30m bar, ended 09:30
        n = h.derive_pass(fake.co, self.NOW)
        self.assertEqual(n, 1)
        rows = fake.co._history[("stock", CODE, "30m")]
        self.assertEqual(rows[-1]["end"], dt.datetime(2026, 11, 30, 9, 30, tzinfo=KST))
        self.assertEqual(rows[-1]["close"], 105.0)                                        # the close of the last 5m bar
        self.assertEqual(rows[-1]["source"], "LOCAL_KRX_VERIFIED")                      # the stock entry path accepts only these two labels for its last 21 bars
        self.assertIn("derived_from", rows[-1])

    def test_the_derived_row_passes_the_source_check_of_the_stock_entry_path(self):
        import inspect
        import market_trend_1118_runtime as nl
        self.assertIn('("LOCAL_KRX_VERIFIED","KIWOOM_VERIFIED")', inspect.getsource(nl))
        fake = Fake()
        seed_history(fake)
        fake.add_5m("20261130", "0900", 6)
        h.derive_pass(fake.co, self.NOW)
        self.assertIn(fake.co._history[("stock", CODE, "30m")][-1]["source"], ("LOCAL_KRX_VERIFIED", "KIWOOM_VERIFIED"))

    def test_nothing_is_written_to_the_shared_bars_table(self):
        # PRIMARY KEY(code, frame, ts) + INSERT OR IGNORE everywhere: a derived row would displace the official broker bar (and its volume) that arrives later.
        fake = Fake()
        seed_history(fake)
        fake.add_5m("20261130", "0900", 6)
        before = fake.count("30m"), fake.count("60m"), fake.count("5m")
        h.derive_pass(fake.co, self.NOW)
        self.assertEqual((fake.count("30m"), fake.count("60m"), fake.count("5m")), before)

    def test_a_missing_5m_bar_means_no_bar_and_nothing_is_filled(self):
        fake = Fake()
        seed_history(fake)
        fake.add_5m("20261130", "0900", 3)
        fake.add_5m("20261130", "0920", 2)                                              # 09:15 is missing
        self.assertEqual(h.derive_pass(fake.co, self.NOW), 0)
        self.assertNotIn(("stock", CODE, "30m"), fake.co._history)

    def test_the_official_bar_wins_when_it_is_already_there(self):
        fake = Fake()
        seed_history(fake)
        fake.add("30m", "20261130090000", 777.0, "FIX15_VERIFIED_KIWOOM_REST")           # the official 09:00 bar
        fake.add_5m("20261130", "0900", 6)
        h.derive_pass(fake.co, self.NOW)
        rows = fake.co._history.get(("stock", CODE, "30m"))
        self.assertIsNone(rows)                                                           # nothing newer than the official bar: no derived row, history untouched

    def test_a_stock_without_live_5m_bars_is_not_derived(self):
        fake = Fake()
        seed_history(fake)
        self.assertEqual(h.derive_pass(fake.co, self.NOW), 0)
        self.assertNotIn(("stock", CODE, "30m"), fake.co._history)

    def test_an_older_derived_series_never_replaces_a_newer_history(self):
        fake = Fake()
        seed_history(fake)
        fake.add_5m("20261130", "0900", 6)
        newer = [{"start": self.NOW, "end": self.NOW + dt.timedelta(hours=1), "close": 1.0, "high": 1.0, "low": 1.0, "source": "KIWOOM_VERIFIED"}] * 30
        fake.co._history[("stock", CODE, "30m")] = newer
        h.derive_pass(fake.co, self.NOW)
        self.assertIs(fake.co._history[("stock", CODE, "30m")], newer)

    def test_the_loop_runs_only_while_the_regular_session_is_open(self):
        fake = Fake()
        calls = []
        with mock.patch.object(h, "derive_pass", lambda co, now=None: calls.append(1) or 0), mock.patch("krx_session_v041.is_regular_open", return_value=False), \
                mock.patch.object(h, "DERIVE_PERIOD", 0.01):
            t = threading.Thread(target=h._derive_loop, args=(fake.co,), daemon=True)
            t.start()
            time.sleep(0.08)
            fake.co.stop_event.set()
            t.join(1)
        self.assertEqual(calls, [])


class Priority(unittest.TestCase):
    def setUp(self):
        h._STATE["last_rest"] = 0.0
        h._STATE["key_rest"].clear()

    def test_an_important_pair_uses_a_short_gap_and_a_short_cooldown(self):
        key = ("stock", CODE, "30m")
        self.assertTrue(h.rest_allowed(key, 1000.0, important=True))
        self.assertFalse(h.rest_allowed(("stock", "000001", "30m"), 1000.2, important=True))   # 0.35 s gap
        self.assertTrue(h.rest_allowed(("stock", "000001", "30m"), 1000.4, important=True))
        self.assertFalse(h.rest_allowed(key, 1003.0, important=True))                          # 5 s per key
        self.assertTrue(h.rest_allowed(key, 1006.0, important=True))

    def test_an_ordinary_pair_keeps_the_one_second_gap_and_the_two_minute_cooldown(self):
        key = ("stock", CODE, "30m")
        self.assertTrue(h.rest_allowed(key, 2000.0))
        self.assertFalse(h.rest_allowed(("stock", "000001", "30m"), 2000.5))
        self.assertTrue(h.rest_allowed(("stock", "000001", "30m"), 2001.1))
        self.assertFalse(h.rest_allowed(key, 2100.0))
        self.assertTrue(h.rest_allowed(key, 2121.0))

    def test_important_pairs_are_armed_watches_and_held_stock_pairs(self):
        co = types.SimpleNamespace(lock=threading.RLock(),
                                   _nl1118_watches={("stock", "A", "30m"): {"status": "WATCHING"}, ("stock", "B", "30m"): {"status": "READY"}, ("coin", "KRW-X", "30m"): {"status": "WATCHING"}},
                                   _positions={1: types.SimpleNamespace(market="stock", symbol="C", frame="60m"), 2: types.SimpleNamespace(market="coin", symbol="KRW-Y", frame="30m")})
        self.assertEqual(h.important_pairs(co), {("A", "30m"), ("C", "60m")})

    def test_the_raw_history_wrapper_asks_for_priority_of_important_pairs(self):
        source = inspect.getsource(h.make_raw_history)
        self.assertIn("important=(code, frame) in important_pairs(self)", source)


@unittest.skipUnless(base.RUNTIME, "needs the original engine on sys.path")
class Lap(unittest.TestCase):
    def test_the_stock_lap_uses_the_boundary_rules_like_the_coin_lap(self):
        source = inspect.getsource(runtime.Coordinator._prefetch)
        for needle in ("armed_pairs", "order_key", "lap_token", "history_is_behind", "retry_after"):
            self.assertIn(needle, source)
        self.assertNotIn('if market=="coin" and boundary.lap_token', source)
        self.assertNotIn('if market=="coin" and complete:', source)
        self.assertIn("retry_after=45 if complete else 12", source)


if __name__ == "__main__":
    unittest.main()
