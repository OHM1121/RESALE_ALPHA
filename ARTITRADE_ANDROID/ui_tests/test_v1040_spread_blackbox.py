#!/usr/bin/env python3
"""0.10.4: spread black box - owner surge thresholds, change-only ring, controls, own file, feed never blocked."""
import datetime as dt
import queue
import sqlite3
import tempfile
import time
import unittest
from pathlib import Path

import spread_blackbox_v0104 as S

KST = dt.timezone(dt.timedelta(hours=9))
# a KRX regular-session moment: 2026-12-02 09:31:00 KST
T0 = dt.datetime(2026, 12, 2, 9, 31, 0, tzinfo=KST).timestamp()


def reset():
    S._RINGS.clear()
    S._BARS.clear()
    S._STATE.update(root=None, installed=False, queue=None, thread=None, dropped=0, events=0, controls=0, errors=0, day="", day_events=0)


class Rules(unittest.TestCase):
    def setUp(self):
        reset()

    def test_owner_thresholds(self):
        self.assertEqual(S.THRESHOLD["stock"], {"5m": 2.0, "30m": 3.5, "60m": 5.0, "day": 10.0})
        self.assertEqual(S.THRESHOLD["coin"], {"5m": 3.0, "30m": 5.0, "60m": 7.0, "day": 15.0})

    def test_a_bar_range_reaches_the_threshold_once_per_bar(self):
        t = T0 - (T0 % 300)                                # start of a 5m bar
        self.assertEqual(S.surge_frames("stock", "005930", 1000.0, t + 1), [])
        self.assertEqual(S.surge_frames("stock", "005930", 1019.0, t + 20), [])           # +1.9 %: below 2 %
        hit = S.surge_frames("stock", "005930", 1020.0, t + 40)                            # +2.0 % = (high - low) / low
        self.assertEqual([h[0] for h in hit], ["5m"])
        self.assertAlmostEqual(hit[0][1], 2.0)
        again = S.surge_frames("stock", "005930", 1021.0, t + 50)                          # same bar: 5m does not fire again
        self.assertNotIn("5m", [h[0] for h in again])

    def test_larger_frames_and_markets_use_their_own_thresholds(self):
        t = T0 - (T0 % 3600)
        S.surge_frames("coin", "KRW-AAA", 100.0, t + 1)
        self.assertEqual([h[0] for h in S.surge_frames("coin", "KRW-AAA", 103.0, t + 2)], ["5m"])        # coin 5m 3 %
        self.assertEqual([h[0] for h in S.surge_frames("coin", "KRW-AAA", 105.0, t + 3)], ["30m"])      # coin 30m 5 %
        self.assertEqual([h[0] for h in S.surge_frames("coin", "KRW-AAA", 107.0, t + 4)], ["60m"])      # coin 60m 7 %
        S.surge_frames("stock", "000660", 100.0, t + 1)
        self.assertEqual([h[0] for h in S.surge_frames("stock", "000660", 102.0, t + 2)], ["5m"])       # stock 5m 2 %

    def test_a_new_bar_starts_fresh(self):
        t = T0 - (T0 % 300)
        S.surge_frames("stock", "005930", 1000.0, t + 1)
        S.surge_frames("stock", "005930", 1030.0, t + 2)
        S.surge_frames("stock", "005930", 1000.0, t + 301)          # next bar opens
        self.assertEqual(S.surge_frames("stock", "005930", 1010.0, t + 302), [])

    def test_coin_day_starts_at_0900_kst_stock_day_at_midnight(self):
        utc_midnight = int(T0 // 86400) * 86400                     # = 09:00 KST
        self.assertNotEqual(S.bucket("coin", "day", utc_midnight - 1), S.bucket("coin", "day", utc_midnight))
        self.assertEqual(S.bucket("stock", "day", utc_midnight - 1), S.bucket("stock", "day", utc_midnight))


class Ring(unittest.TestCase):
    def setUp(self):
        reset()

    def test_change_only_and_window(self):
        S.push_quote("stock", "005930", 100.0, 101.0, 1000.0)
        S.push_quote("stock", "005930", 100.0, 101.0, 1001.0)       # unchanged: not stored
        S.push_quote("stock", "005930", 100.0, 102.0, 1002.0)
        self.assertEqual(len(S.trail("stock", "005930", 1003.0)), 2)
        late = 1000.0 + S.RING_SECONDS + 1
        S.push_quote("stock", "005930", 100.0, 103.0, late)         # the first samples fall out of the window
        self.assertEqual([x[2] for x in S.trail("stock", "005930", late)], [102.0, 103.0])
        S.push_quote("stock", "005930", 0.0, 10.0, 5000.0)           # invalid book: ignored
        S.push_quote("stock", "005930", 11.0, 10.0, 5001.0)          # crossed book: ignored
        self.assertEqual(len(S._RINGS[("stock", "005930")]), 2)

    def test_sizes_are_sampled_with_a_gap_v136(self):
        """1.3.6: best-level sizes ride along; a size-only change is stored at most every SIZE_MIN_GAP seconds, a price change always."""
        S.push_quote("coin", "KRW-AAA", 100.0, 101.0, 1000.0, 5.0, 7.0)
        S.push_quote("coin", "KRW-AAA", 100.0, 101.0, 1001.0, 6.0, 7.0)                       # size changed inside the gap: not stored
        S.push_quote("coin", "KRW-AAA", 100.0, 101.0, 1000.0 + S.SIZE_MIN_GAP, 6.0, 7.0)      # size changed after the gap: stored
        S.push_quote("coin", "KRW-AAA", 100.0, 101.0, 1000.0 + S.SIZE_MIN_GAP + 1, 6.0, 7.0)  # nothing changed: not stored
        S.push_quote("coin", "KRW-AAA", 100.0, 102.0, 1000.0 + S.SIZE_MIN_GAP + 2, 6.0, 7.0)  # price changed: stored at once
        got = S.trail("coin", "KRW-AAA", 1000.0 + S.SIZE_MIN_GAP + 3)
        self.assertEqual([(x[3], x[4]) for x in got], [(5.0, 7.0), (6.0, 7.0), (6.0, 7.0)])
        S.push_quote("coin", "KRW-BBB", 100.0, 101.0, 1000.0)                                  # no sizes (stock feed): the old behaviour
        S.push_quote("coin", "KRW-BBB", 100.0, 101.0, 1100.0)
        self.assertEqual(len(S._RINGS[("coin", "KRW-BBB")]), 1)
        S.push_quote("coin", "KRW-CCC", 100.0, 101.0, 1000.0, "x", float("nan"))
        self.assertEqual(S._RINGS[("coin", "KRW-CCC")][0][3:], (None, None))

    def test_sizes_are_stored_and_old_files_migrate_v136(self):
        with tempfile.TemporaryDirectory() as d:
            old = sqlite3.connect(str(Path(d) / S.DB_NAME))                                   # a file made by 0.10.4 .. 1.3.5
            old.executescript("CREATE TABLE bb_events(id INTEGER PRIMARY KEY AUTOINCREMENT, market TEXT NOT NULL, code TEXT NOT NULL, frame TEXT NOT NULL, kind TEXT NOT NULL,"
                              " detected_at REAL NOT NULL, range_pct REAL, threshold REAL, bar_high REAL, bar_low REAL, t_high REAL, t_low REAL, n_samples INTEGER);"
                              "CREATE TABLE bb_samples(event_id INTEGER NOT NULL, t REAL NOT NULL, bid REAL NOT NULL, ask REAL NOT NULL, spread_pct REAL NOT NULL);"
                              "INSERT INTO bb_samples VALUES(1, 1.0, 100.0, 101.0, 1.0);")
            old.commit(); old.close()
            row = {"market": "coin", "code": "KRW-AAA", "frame": "5m", "kind": "SURGE", "detected_at": time.time(), "range_pct": 3.5, "threshold": 3.0, "bar_high": 1.0, "bar_low": 1.0,
                   "t_high": 0, "t_low": 0, "samples": [(1.0, 100.0, 101.0, 5.0, 7.0), (2.0, 100.0, 102.0)]}
            eid = S.write_event(Path(d), row)
            with sqlite3.connect(str(Path(d) / S.DB_NAME)) as c:
                rows = c.execute("SELECT t,bid_size,ask_size FROM bb_samples ORDER BY rowid").fetchall()
            self.assertEqual(rows, [(1.0, None, None), (1.0, 5.0, 7.0), (2.0, None, None)])
            self.assertEqual(eid, 1)

    def test_memory_cap(self):
        for i in range(S.RING_MAX + 50):
            S.push_quote("coin", "KRW-AAA", 100.0 + i, 101.0 + i, 1000.0 + i * 0.1)
        self.assertLessEqual(len(S._RINGS[("coin", "KRW-AAA")]), S.RING_MAX)


class Events(unittest.TestCase):
    def setUp(self):
        reset()
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def test_surge_saves_the_trail_and_one_control(self):
        S._STATE["root"] = Path(self.tmp.name)
        S._STATE["queue"] = queue.Queue(maxsize=50)
        base = T0 - (T0 % 300)
        for i in range(5):
            S.on_quote("stock", "005930", 1000.0 + i, 1001.0 + i, base + i)
            S.on_quote("stock", "000660", 500.0 + i, 501.0 + i, base + i)     # an ordinary symbol with data
        S.on_trade("stock", "005930", 1000.0, base + 6)
        S.on_trade("stock", "005930", 1021.0, base + 7)                       # +2.1 % in one 5m bar
        rows = []
        while not S._STATE["queue"].empty():
            rows.append(S._STATE["queue"].get())
        self.assertEqual(sorted(r["kind"] for r in rows), ["CONTROL", "SURGE"])
        surge = next(r for r in rows if r["kind"] == "SURGE")
        control = next(r for r in rows if r["kind"] == "CONTROL")
        self.assertEqual((surge["code"], surge["frame"], surge["threshold"]), ("005930", "5m", 2.0))
        self.assertEqual(len(surge["samples"]), 5)
        self.assertEqual(control["code"], "000660")
        eid = S.write_event(Path(self.tmp.name), surge)
        with sqlite3.connect(Path(self.tmp.name) / S.DB_NAME) as c:
            self.assertEqual(c.execute("SELECT code,kind,n_samples FROM bb_events WHERE id=?", (eid,)).fetchone(), ("005930", "SURGE", 5))
            spread = c.execute("SELECT spread_pct FROM bb_samples WHERE event_id=? ORDER BY t LIMIT 1", (eid,)).fetchone()[0]
            self.assertAlmostEqual(spread, (1001.0 - 1000.0) / 1000.5 * 100, places=6)

    def test_full_queue_drops_and_never_blocks_or_raises(self):
        S._STATE["queue"] = queue.Queue(maxsize=1)
        base = T0 - (T0 % 300)
        S.on_trade("stock", "005930", 1000.0, base + 1)
        S.on_trade("stock", "005930", 1021.0, base + 2)
        S.on_trade("coin", "KRW-AAA", 100.0, base + 1)
        S.on_trade("coin", "KRW-AAA", 104.0, base + 2)
        self.assertGreaterEqual(S._STATE["dropped"], 1)
        S.on_trade("stock", "005930", "garbage", base + 3)           # bad input: swallowed
        S.on_quote("stock", "005930", None, None)
        self.assertGreaterEqual(S._STATE["errors"], 1)

    def test_old_events_are_deleted_after_30_days(self):
        row = {"market": "stock", "code": "005930", "frame": "5m", "kind": "SURGE", "detected_at": time.time() - 40 * 86400,
               "range_pct": 2.5, "threshold": 2.0, "bar_high": 1.0, "bar_low": 1.0, "t_high": 0, "t_low": 0, "samples": [(1.0, 100.0, 101.0)]}
        S.write_event(Path(self.tmp.name), row)
        row["detected_at"] = time.time()
        S.write_event(Path(self.tmp.name), row)
        with sqlite3.connect(Path(self.tmp.name) / S.DB_NAME) as c:
            self.assertEqual(c.execute("SELECT COUNT(*) FROM bb_events").fetchone()[0], 1)
            self.assertEqual(c.execute("SELECT COUNT(*) FROM bb_samples").fetchone()[0], 1)


class Feed(unittest.TestCase):
    def setUp(self):
        reset()

    def test_kiwoom_messages_feed_the_ring_and_the_surge_check(self):
        S._STATE["queue"] = queue.Queue(maxsize=20)
        base = T0 - (T0 % 300)
        book = {"trnm": "REAL", "data": [{"item": "005930", "type": "0D", "values": {"41": "+1001", "51": "-1000"}}]}
        S.stock_message(book, base + 1)
        S.stock_message({"trnm": "REAL", "data": [{"item": "005930", "type": "0B", "values": {"10": "+1000"}}]}, base + 2)
        S.stock_message({"trnm": "REAL", "data": [{"item": "005930", "type": "0B", "values": {"10": "+1022"}}]}, base + 3)
        self.assertEqual(len(S.trail("stock", "005930", base + 4)), 1)
        self.assertEqual(S._STATE["events"], 1)
        # NXT, other message types and the after-hours session are ignored
        S.stock_message({"trnm": "REAL", "data": [{"item": "005930_NX", "type": "0B", "values": {"10": "5000"}}]}, base + 5)
        S.stock_message({"trnm": "LOGIN"}, base + 5)
        evening = dt.datetime(2026, 12, 2, 18, 0, tzinfo=KST).timestamp()
        S.stock_message({"trnm": "REAL", "data": [{"item": "000660", "type": "0D", "values": {"41": "10", "51": "9"}}]}, evening)
        self.assertNotIn(("stock", "000660"), S._RINGS)

    def test_install_keeps_the_originals_first_and_their_results(self):
        import at_close_bridge
        import d_upbit
        saved = (at_close_bridge.publish, d_upbit.CoinLedger.process_book, d_upbit.UpbitPaperRunner._dispatch_public_mark)
        calls = []
        at_close_bridge.publish = lambda msg: calls.append("publish") or "ORIG"
        d_upbit.CoinLedger.process_book = lambda self, book, at=None: calls.append("book") or 7
        d_upbit.UpbitPaperRunner._dispatch_public_mark = lambda self, code, price, seen=None: calls.append("mark") or None
        try:
            S.install()
            self.assertEqual(at_close_bridge.publish({"trnm": "REAL", "data": []}), "ORIG")
            self.assertEqual(d_upbit.CoinLedger.process_book(object(), {"market": "KRW-AAA", "bid": "100", "ask": "101"}), 7)
            d_upbit.UpbitPaperRunner._dispatch_public_mark(object(), "KRW-AAA", "100")
            self.assertEqual(calls, ["publish", "book", "mark"])
            self.assertIn(("coin", "KRW-AAA"), S._RINGS)
            self.assertTrue(getattr(at_close_bridge.publish, "_v0104", False))
        finally:
            at_close_bridge.publish, d_upbit.CoinLedger.process_book, d_upbit.UpbitPaperRunner._dispatch_public_mark = saved
            reset()

    def test_the_writer_starts_once(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertTrue(S.start(tmp))
            self.assertFalse(S.start(tmp))


class Export(unittest.TestCase):
    def test_the_black_box_file_travels_with_the_ledger_exports(self):
        import android_ledger_backup as B
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / S.DB_NAME).write_bytes(b"x")
            (root / "unrelated_cache.sqlite3").write_bytes(b"x")
            self.assertTrue(B._candidate(root, root / S.DB_NAME))
            self.assertFalse(B._candidate(root, root / "unrelated_cache.sqlite3"))


if __name__ == "__main__":
    unittest.main()
