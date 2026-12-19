"""0.3.31 feed CPU diet: memoised GMO calendar lookups (same answers, far fewer disk reads), spread black box off the receiving thread, thread priorities.
Synthetic stand-ins for the vendor modules only (copies of their pure date logic): no network, no broker, no order."""
import datetime as dt
import pathlib
import sys
import tempfile
import threading
import time
import types
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "app/src/main/python"))
import feed_cpu_diet_v0331 as F

KST = dt.timezone(dt.timedelta(hours=9))
STATIC_CLOSED = {"20261225"}


def make_core():
    """Copy of the vendor d_calendar.calendar_status / load_closed_overrides and d_gmo_runtime._in_session / _index (same bodies), with a read counter."""
    mod = types.SimpleNamespace(reads=0)

    def calendar_status(date_time, closed_overrides=None):
        stamp = date_time.strftime("%Y%m%d")
        if date_time.weekday() >= 5:
            return False, "WEEKEND"
        if stamp in STATIC_CLOSED or stamp in (closed_overrides or set()):
            return False, "KRX_CLOSED_CALENDAR"
        return True, "POTENTIAL_REGULAR_TRADING_DAY"

    def load_closed_overrides(store_root):
        mod.reads += 1
        path = store_root / "krx_closed_dates.txt"
        if not path.exists():
            return set()
        return {line.strip() for line in path.read_text(encoding="utf-8-sig").splitlines() if len(line.strip()) == 8 and line.strip().isdigit()}

    def _date(v):
        return dt.datetime.strptime(str(v).replace("-", "")[:8], "%Y%m%d").date()

    def _in_session(day, root):
        value = dt.datetime.combine(day, dt.datetime.min.time(), tzinfo=KST)
        return calendar_status(value, load_closed_overrides(root))[0]

    def _index(entry_date, now_date, root):
        if _date(now_date) < _date(entry_date):
            return 0
        index, d, finish = 0, _date(entry_date), _date(now_date)
        while d <= finish and index < 90:
            if mod._in_session(d, root):
                index += 1
            d += dt.timedelta(days=1)
        return index

    mod._in_session, mod._index = _in_session, _index
    return mod


class CalendarMemo(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.tmp.cleanup)
        self.root = pathlib.Path(self.tmp.name)
        self.core = make_core()
        self.native_in, self.native_index = self.core._in_session, self.core._index
        F._CAL.update(root=None, stat=None, checked=0.0, version=0, in_session={}, index={})
        self.old_recheck = F.RECHECK_SECONDS
        self.addCleanup(lambda: setattr(F, "RECHECK_SECONDS", self.old_recheck))
        self.events = [("2026-11-19", "2026-11-20"), ("2026-12-01", "2026-12-02"), ("2026-12-10", "2026-12-11"), ("2026-12-16", "2026-12-17")]

    def patched(self):
        self.assertTrue(F.patch_calendar(self.core))
        return self.core

    def test_same_answers_as_the_native_functions(self):
        want = [self.native_index(entry, "2026-12-18", self.root) for _, entry in self.events]
        days = [dt.date(2026, 12, 1) + dt.timedelta(days=i) for i in range(40)]
        want_days = [self.native_in(d, self.root) for d in days]
        core = self.patched()
        self.assertEqual([core._index(entry, "2026-12-18", self.root) for _, entry in self.events], want)
        self.assertEqual([core._in_session(d, self.root) for d in days], want_days)
        self.assertEqual(core._index("2026-12-20", "2026-12-18", self.root), 0)        # now before the entry: the native early return

    def test_the_closed_date_file_is_read_once_not_once_per_day(self):
        core = self.patched()
        for _, entry in self.events:
            core._index(entry, "2026-12-18", self.root)
        first = self.core.reads
        self.assertGreater(first, 0)
        for _ in range(500):                                                           # 500 watchlist passes
            for _, entry in self.events:
                core._index(entry, "2026-12-18", self.root)
        self.assertEqual(self.core.reads, first, "a repeated pass must not touch the closed-date file again")
        self.assertGreater(F._STATE["memo_hits"], 1000)

    def test_a_new_closed_date_is_picked_up(self):
        F.RECHECK_SECONDS = 0.0                                                        # look at the file on every call
        core = self.patched()
        day = dt.date(2026, 12, 17)
        self.assertTrue(core._in_session(day, self.root))
        before = core._index("2026-12-16", "2026-12-18", self.root)
        (self.root / "krx_closed_dates.txt").write_text("20261217\n", encoding="utf-8")
        self.assertFalse(core._in_session(day, self.root))
        self.assertEqual(core._index("2026-12-16", "2026-12-18", self.root), before - 1)

    def test_a_bad_argument_still_raises_like_the_native_function(self):
        core = self.patched()
        with self.assertRaises(Exception):
            core._index("not-a-date", "2026-12-18", self.root)
        with self.assertRaises(TypeError):
            core._in_session([1], self.root)                                           # unhashable: no memo, the native error comes through

    def test_patch_is_idempotent(self):
        self.patched()
        self.assertFalse(F.patch_calendar(self.core))


class SpreadTap(unittest.TestCase):
    def setUp(self):
        self.seen = []
        self.mod = types.SimpleNamespace(stock_message=lambda msg, now=None: self.seen.append((msg, now)))
        for k in ("tap_in", "tap_done", "tap_dropped", "tap_errors"):
            F._STATE[k] = 0

    def msg(self, n):
        return {"trnm": "REAL", "data": [{"item": "005930", "type": "0B", "n": n}]}

    def test_messages_are_handled_in_order_with_their_receive_time(self):
        tap = F.patch_spread_tap(self.mod, start_worker=False)
        t0 = time.time()
        for n in range(5):
            self.mod.stock_message(self.msg(n))
        self.assertEqual(self.seen, [], "the receiving thread must only queue")
        self.assertEqual(tap.drain(), 5)
        self.assertEqual([m["data"][0]["n"] for m, _ in self.seen], [0, 1, 2, 3, 4])
        self.assertTrue(all(t0 <= at <= time.time() for _, at in self.seen))
        self.mod.stock_message(self.msg(9), now=123.5)
        tap.drain()
        self.assertEqual(self.seen[-1][1], 123.5)

    def test_other_frames_are_not_queued(self):
        tap = F.patch_spread_tap(self.mod, start_worker=False)
        self.mod.stock_message({"trnm": "LOGIN"})
        self.mod.stock_message("not a dict")
        self.assertEqual(len(tap), 0)

    def test_a_full_queue_drops_the_oldest_and_a_handler_error_does_not_stop_the_rest(self):
        calls = []

        def handler(*item):
            calls.append(item[0])
            if item[0] == 1:
                raise ValueError("boom")

        tap = F.TapQueue(handler, maxlen=3)
        for n in range(5):
            tap.put((n,))
        self.assertEqual(F._STATE["tap_dropped"], 2)
        tap.drain()
        self.assertEqual(calls, [2, 3, 4])
        tap.put((1,))
        tap.put((7,))
        tap.drain()
        self.assertEqual(calls[-2:], [1, 7])
        self.assertEqual(F._STATE["tap_errors"], 1)

    def test_the_worker_thread_drains_by_itself(self):
        F.patch_spread_tap(self.mod, start_worker=True)
        for n in range(20):
            self.mod.stock_message(self.msg(n))
        deadline = time.time() + 3
        while len(self.seen) < 20 and time.time() < deadline:
            time.sleep(0.01)
        self.assertEqual([m["data"][0]["n"] for m, _ in self.seen], list(range(20)))
        self.assertIn("ARTITRADE_V0331_FEED_TAP", [t.name for t in threading.enumerate()])

    def test_the_receiving_thread_returns_at_once_even_if_the_original_is_slow(self):
        self.mod.stock_message = lambda msg, now=None: time.sleep(0.05)
        tap = F.patch_spread_tap(self.mod, start_worker=False)
        t = time.perf_counter()
        for n in range(100):
            self.mod.stock_message(self.msg(n))
        self.assertLess(time.perf_counter() - t, 0.05, "100 queued messages must cost far less than one slow original call")
        self.assertEqual(len(tap), 100)


class Priorities(unittest.TestCase):
    def setUp(self):
        self._lower = F.LOWER_ENABLED

    def tearDown(self):
        F.LOWER_ENABLED = self._lower

    def test_research_threads_are_not_lowered_by_default_v0335(self):
        F.LOWER_ENABLED = False
        self.assertEqual(F.wanted_priority("ARTITRADE_V108_SHORT_SHADOW"), 0)
        self.assertEqual(F.wanted_priority("spread-blackbox-quotes"), 0)
        self.assertEqual(F.wanted_priority("ARTITRADE_V071_WS_ORDERED_RECEIVER"), 1, "feed threads keep their raise")

    def test_names_map_to_levels(self):
        F.LOWER_ENABLED = True
        for name in ("ARTITRADE_V108_SHORT_SHADOW", "artitrade-v053-postsale-research", "artitrade-research-evidence-audit", "artitrade-ai-evidence-v040",
                     "ma-signal-audit", "ARTITRADE_V0890_MT_HISTORY_DERIVE", "ARTITRADE_D_DIAGNOSTICS_ONLY", "ARTITRADE_V0331_FEED_TAP"):
            self.assertEqual(F.wanted_priority(name), -1, name)
        for name in ("ARTITRADE_D_REALTIME_READONLY", "ARTITRADE_V071_WS_ORDERED_RECEIVER", "AT_CLOSE_STOCK_SHARED", "artitrade-upbit-public-ws",
                     "ARTITRADE_GMO_PRIORITY_TICKS", "ARTITRADE_D_FAST_PAPER_TICKS"):
            self.assertEqual(F.wanted_priority(name), 1, name)
        for name in ("MainThread", "artitrade-market-trend-v043-stock", "ARTITRADE_STOCK_REMAINDER_GUARD", "swap_v1", "", None):
            self.assertEqual(F.wanted_priority(name), 0, name)

    def test_sweep_sets_each_thread_once_and_counts_failures(self):
        F.LOWER_ENABLED = True
        for k in ("raised", "lowered", "prio_errors"):
            F._STATE[k] = 0
        set_calls = []
        threads = [types.SimpleNamespace(native_id=11, name="ARTITRADE_V108_SHORT_SHADOW"), types.SimpleNamespace(native_id=12, name="ARTITRADE_D_REALTIME_READONLY"),
                   types.SimpleNamespace(native_id=13, name="swap_v1"), types.SimpleNamespace(native_id=None, name="ma-signal-audit"),
                   types.SimpleNamespace(native_id=14, name="artitrade-ai-evidence-v040")]

        def setter(nid, level):
            set_calls.append((nid, level))
            if nid == 14:
                raise OSError("denied")
            return True

        done = set()
        self.assertEqual(F.sweep(done, threads, setter), 2)
        self.assertEqual(set_calls, [(11, -1), (12, 1), (14, -1)])
        self.assertEqual((F._STATE["lowered"], F._STATE["raised"], F._STATE["prio_errors"]), (1, 1, 1))
        self.assertEqual(F.sweep(done, threads, setter), 0, "a thread that was classified is not touched again")

    @unittest.skipUnless(sys.platform == "win32", "Windows thread priorities")
    def test_the_real_windows_call_works_on_the_current_thread(self):
        self.assertTrue(F._set_native_priority(threading.get_native_id(), 0))          # NORMAL = no change, proves OpenThread / SetThreadPriority


if __name__ == "__main__":
    unittest.main()
