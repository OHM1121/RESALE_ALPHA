#!/usr/bin/env python3
"""1.0.5: two-lane feed queue - held / ordered symbols first, newest frames only, never Full."""
import queue
import tempfile
import threading
import unittest
from pathlib import Path

import feed_priority_v105 as F


def frame(code, t, kind="raw", typ="0B"):
    msg = {"trnm": "REAL", "data": [{"item": code, "type": typ, "values": {"10": "100"}}]}
    return (1, kind, msg, t, t)


class Clock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        self.t += 1e-4                                  # time always moves on, so a waiting get(timeout) ends
        return self.t


class Lanes(unittest.TestCase):
    def setUp(self):
        F._INTEREST = frozenset({"090360", "066970"})
        F._STATE.update(dropped_low=0, dropped_high=0, skipped_stale=0, served_high=0, served_low=0)
        self.clock = Clock()
        self.addCleanup(lambda: setattr(F, "_INTEREST", None))

    def q(self):
        return F.PriorityFeedQueue(4096, clock=self.clock)

    def test_held_symbols_are_served_before_the_crowd(self):
        q = self.q()
        t = self.clock.t
        for code in ("005930", "000660", "035420"):
            q.put_nowait(frame(code, t))
        q.put_nowait(frame("090360", t))
        first = q.get(timeout=0.01)
        self.assertEqual(first[2]["data"][0]["item"], "090360")

    def test_one_low_frame_after_every_four_high_ones(self):
        q = self.q()
        t = self.clock.t
        q.put_nowait(frame("005930", t))
        for _ in range(10):
            q.put_nowait(frame("090360", t))
        order = [q.get(timeout=0.01)[2]["data"][0]["item"] for _ in range(6)]
        self.assertEqual(order, ["090360"] * 4 + ["005930"] + ["090360"])

    def test_each_lane_keeps_only_the_newest_frames_and_never_raises_full(self):
        q = F.PriorityFeedQueue(1, clock=self.clock)               # a maxsize of 1 must not make put_nowait raise
        t = self.clock.t
        for i in range(500):
            q.put_nowait(frame("005930", t + i * 1e-6))
        for i in range(500):
            q.put_nowait(frame("090360", t + i * 1e-6))
        self.assertLessEqual(q.waiting(), F.HIGH_MAX + F.LOW_MAX)
        self.assertGreater(F._STATE["dropped_low"], 0)
        self.assertGreater(F._STATE["dropped_high"], 0)
        kept = [q.get(timeout=0.01) for _ in range(q.waiting())]
        high = [e[3] for e in kept if e[2]["data"][0]["item"] == "090360"]
        self.assertEqual(high[-1], t + 499 * 1e-6)                     # the newest frame is the one that survived
        self.assertGreaterEqual(min(high), t + (500 - F.HIGH_MAX) * 1e-6)

    def test_a_waiting_book_is_replaced_by_the_newer_one_but_prints_are_kept(self):
        q = self.q()
        t = self.clock.t
        q.put_nowait(frame("090360", t, typ="0D"))
        q.put_nowait(frame("090360", t + 0.1, typ="0B"))
        q.put_nowait(frame("090360", t + 0.2, typ="0D"))
        q.put_nowait(frame("090360", t + 0.3, typ="0B"))
        got = [q.get(timeout=0.01) for _ in range(3)]
        self.assertEqual([(e[2]["data"][0]["type"], round(e[3] - t, 1)) for e in got], [("0B", 0.1), ("0D", 0.2), ("0B", 0.3)])
        self.assertEqual(F._STATE["coalesced_books"], 1)

    def test_control_frames_flush_and_unknown_interest_are_high(self):
        self.assertTrue(F.is_high((1, "flush", "20261204090100", 0, 0)))
        self.assertTrue(F.is_high((1, "raw", {"trnm": "LOGIN"}, 0, 0)))
        self.assertTrue(F.is_high((1, "raw", {"trnm": "REAL", "data": []}, 0, 0)))
        self.assertFalse(F.is_high(frame("005930", 0)))
        self.assertTrue(F.is_high(frame("090360", 0)))
        self.assertTrue(F.is_high(frame("090360_NX", 0)))           # NXT suffix
        self.assertTrue(F.is_high(frame("A090360", 0)))
        F._INTEREST = None
        self.assertTrue(F.is_high(frame("005930", 0)))               # unknown set: the old behaviour

    def test_a_frame_older_than_the_window_is_skipped_at_the_head(self):
        q = self.q()
        old, fresh = self.clock.t - 3.5, self.clock.t - 0.2
        q.put_nowait(frame("090360", old))
        q.put_nowait(frame("090360", fresh))
        got = q.get(timeout=0.01)
        self.assertEqual(got[3], fresh)
        self.assertEqual(F._STATE["skipped_stale"], 1)
        with self.assertRaises(queue.Empty):
            q.get(timeout=0.01)

    def test_depth_follows_the_measured_service_rate(self):
        q = self.q()
        shallow = q._limits()[0]
        for _ in range(200):                                          # 200 frames served inside the window = 40/s
            q.put_nowait(frame("090360", self.clock.t))
            q.get(timeout=0.01)
        self.assertGreater(q._limits()[0], shallow)
        self.assertGreaterEqual(q._limits()[0], 90)

    def test_get_blocks_until_a_frame_arrives(self):
        q = self.q()
        out = []
        th = threading.Thread(target=lambda: out.append(q.get(timeout=2)))
        th.start()
        q.put_nowait(frame("090360", self.clock.t))
        th.join(3)
        self.assertEqual(len(out), 1)
        self.assertIsNone(q.task_done())

    def test_shed_frames_keep_the_overload_visible_to_the_health_counters_and_the_background_yield(self):
        q = self.q()
        for _ in range(300):                                          # a flood: most frames are shed
            q.put_nowait(frame("005930", self.clock.t))
        self.assertGreaterEqual(q.qsize(), 120)                       # stock_feed_resilience_v0450.FEED_Q_HIGH
        self.assertLessEqual(q.waiting(), F.LOW_MAX + 8)
        self.clock.t += 20.0                                          # the window passes
        self.assertLess(q.qsize(), 20)

    def test_queue_interface_used_by_the_vendor_worker_and_the_health_counters(self):
        q = self.q()
        self.assertTrue(q.empty())
        q.put_nowait(frame("005930", self.clock.t))
        self.assertEqual(q.qsize(), 1)
        self.assertFalse(q.empty())


class Simulation(unittest.TestCase):
    """The 12-03 situation: 21 frames/s arrive, 4/s of them for held / ordered symbols, the worker serves 3 frames/s and drops what is older than 3 s."""

    def run_sim(self, make_queue, seconds=120):
        clock = Clock()
        clock.t = 1000.0

        def tick(seconds_step):
            clock.t += seconds_step

        q = make_queue(clock)
        held_total = held_fresh = 0
        arrival_gap, service_gap = 1 / 21.0, 1 / 3.0
        next_arrival = next_service = clock.t
        codes = ["005930", "000660", "035420", "051910", "090360"]
        n = 0
        end = clock.t + seconds
        while clock.t < end:
            clock.t = min(next_arrival, next_service)
            if clock.t >= next_arrival:
                code = "090360" if n % 5 == 0 else codes[n % 4]               # 1 of 5 frames for the held symbol (~4/s), half of them books
                typ = "0D" if (n // 5) % 2 else "0B"
                if code == "090360" and typ == "0B":
                    held_total += 1                                            # prints are what an exit needs
                q.put_nowait(frame(code, clock.t, typ=typ))
                n += 1
                next_arrival += arrival_gap
            if clock.t >= next_service:
                next_service += service_gap
                try:
                    entry = q.get(timeout=0.0001)
                except queue.Empty:
                    continue
                if clock.t - entry[3] <= 3.0 and entry[2]["data"][0]["item"] == "090360" and entry[2]["data"][0]["type"] == "0B":    # the worker's own 3 s rule
                    held_fresh += 1
        return held_fresh / max(1, held_total)

    def test_held_frames_are_served_fresh_with_two_lanes_and_lost_in_the_old_fifo(self):
        F._INTEREST = frozenset({"090360"})
        self.addCleanup(lambda: setattr(F, "_INTEREST", None))

        class Fifo:                                                   # the vendor queue: one FIFO, 4,096 deep
            def __init__(self, clock):
                self.items = []
                self.clock = clock

            def put_nowait(self, e):
                if len(self.items) < 4096:
                    self.items.append(e)

            def get(self, timeout=None):
                if not self.items:
                    raise queue.Empty
                return self.items.pop(0)

        class Tick(F.PriorityFeedQueue):
            pass
        fifo = self.run_sim(Fifo)
        lanes = self.run_sim(lambda clock: F.PriorityFeedQueue(4096, clock=lambda: clock.t))
        self.assertLess(fifo, 0.20)                                   # the measured situation: a few percent of the held frames are lucky
        self.assertGreater(lanes, 0.80)                               # the held symbol's prints (~2/s) fit into the 3 frames/s of capacity; books are coalesced
        self.assertGreater(lanes, fifo * 3)


class Interest(unittest.TestCase):
    class Gmo:
        def holding_codes(self):
            return {"006140"}

        def active_buy_watchlist(self, now):
            return {"241560"}

    class Ma:
        def pinned_stocks(self):
            return {"000680": ("KOSPI", "LS")}

    def runner(self, root):
        r = type("R", (), {})()
        r._paper_interest_ready = True
        r._paper_interest_held = frozenset({"090360"})
        r._paper_interest_limits = {("123456", "KRX"): 5000}
        r.gmo, r.ma = self.Gmo(), self.Ma()
        r.store = type("S", (), {"root": root})()
        return r

    def test_union_of_held_ordered_gmo_ma_close_and_marketrend_open_positions(self):
        import sqlite3
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "stock" / "trend"
            path.mkdir(parents=True)
            with sqlite3.connect(path / "market_trend_wallet_v054.sqlite3") as c:
                c.execute("CREATE TABLE positions(id INTEGER, symbol TEXT, status TEXT, qty INTEGER)")
                c.execute("INSERT INTO positions VALUES(1,'005380','OPEN',3)")
                c.execute("INSERT INTO positions VALUES(2,'000270','CLOSED',0)")
            F._MT.update(at=0.0, codes=frozenset())
            got = F.compute_interest(self.runner(Path(tmp)), now=100.0)
            self.assertTrue({"090360", "123456", "006140", "241560", "000680", "005380"} <= got)
            self.assertNotIn("000270", got)

    def test_not_ready_runner_means_unknown(self):
        r = self.runner(None)
        r._paper_interest_ready = False
        self.assertIsNone(F.compute_interest(r))
        self.assertIsNone(F.compute_interest(None))

    def test_a_failing_accessor_never_raises(self):
        r = self.runner(None)
        r.gmo = object()
        r.ma = object()
        self.assertIn("090360", F.compute_interest(r))


class Install(unittest.TestCase):
    def test_new_runners_get_the_two_lane_queue_and_the_switch_interval_drops(self):
        import sys
        import d_live
        saved_init, saved_interval, flag = d_live.LivePaperRunner.__init__, sys.getswitchinterval(), F._STATE["installed"]
        F._STATE["installed"] = False

        def fake_init(self, *a, **k):
            self._feed_message_queue = queue.Queue(maxsize=4096)

        d_live.LivePaperRunner.__init__ = fake_init
        try:
            self.assertTrue(F.install())
            self.assertFalse(F.install())
            r = d_live.LivePaperRunner.__new__(d_live.LivePaperRunner)
            d_live.LivePaperRunner.__init__(r)
            self.assertIsInstance(r._feed_message_queue, F.PriorityFeedQueue)
            self.assertAlmostEqual(sys.getswitchinterval(), F.SWITCH_INTERVAL, places=6)
        finally:
            d_live.LivePaperRunner.__init__ = saved_init
            sys.setswitchinterval(saved_interval)
            F._STATE["installed"] = flag


if __name__ == "__main__":
    unittest.main()
