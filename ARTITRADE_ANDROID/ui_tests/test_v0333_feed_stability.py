"""0.3.33 feed_stability_v0333: periodic full collection of unclosed SQLite connections, Upbit pong deadline widened for Upbit URLs only."""
import gc
import os
import sqlite3
import sys
import types
import unittest
import weakref

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app", "src", "main", "python"))
import feed_stability_v0333 as fs


class Tracked(sqlite3.Connection):
    pass


class FeedStabilityTest(unittest.TestCase):
    def setUp(self):
        fs._STATE.update(runs=0, collected=0, max_ms=0.0, last_ms=0.0, sum_ms=0.0, every=fs.GC_EVERY, errors=0, ws_widened=0, ws_seen=0)

    def test_run_once_frees_unclosed_connections(self):
        refs = []
        gc.disable()
        try:
            for _ in range(300):
                c = sqlite3.connect(":memory:", factory=Tracked)
                c.execute("create table t(a)")
                with c:
                    c.execute("insert into t values (1)")
                refs.append(weakref.ref(c))
                del c
            before = sum(1 for r in refs if r() is not None)
            fs.run_once()
            after = sum(1 for r in refs if r() is not None)
        finally:
            gc.enable()
        self.assertGreater(before, 200)           # the cycle really keeps them alive until a collection
        self.assertEqual(after, 0)
        self.assertEqual(fs.stats()["runs"], 1)
        self.assertGreater(fs.stats()["collected"], 0)

    def test_slow_pass_doubles_the_wait_and_a_quick_one_halves_it(self):
        times = iter([0.0, 1.0, 2.0, 2.001])                      # first pass 1000 ms, second 1 ms
        fs.run_once(clock=lambda: next(times))
        self.assertEqual(fs.stats()["every"], fs.GC_EVERY * 2)
        fs.run_once(clock=lambda: next(times))
        self.assertEqual(fs.stats()["every"], fs.GC_EVERY)

    def test_wait_never_exceeds_the_cap(self):
        times = iter([float(i) for i in range(40)])
        for _ in range(10):
            fs.run_once(clock=lambda: next(times) * 2)            # every pass "takes" 2000 ms
        self.assertEqual(fs.stats()["every"], fs.MAX_EVERY)

    def test_upbit_connect_gets_a_longer_pong_deadline(self):
        seen = {}

        def real(uri, *a, **k):
            seen.update(uri=uri, k=k)
            return "ws"
        wrapped = fs.widen_connect(real)
        self.assertEqual(wrapped("wss://api.upbit.com/websocket/v1", open_timeout=10, ping_interval=20, ping_timeout=30), "ws")
        self.assertEqual(seen["k"]["ping_timeout"], fs.UPBIT_PING_TIMEOUT)
        self.assertEqual(seen["k"]["ping_interval"], 20)
        self.assertEqual(fs.stats()["ws_widened"], 1)

    def test_other_hosts_are_untouched(self):
        seen = {}

        def real(uri, *a, **k):
            seen.update(k=k)
        wrapped = fs.widen_connect(real)
        wrapped("wss://api.kiwoom.com:10000/api/dostk/websocket", ping_timeout=30)
        self.assertEqual(seen["k"]["ping_timeout"], 30)
        self.assertEqual(fs.stats()["ws_seen"], 0)

    def test_already_longer_or_disabled_ping_is_kept(self):
        seen = {}

        def real(uri, *a, **k):
            seen.clear()
            seen.update(k=k)
        wrapped = fs.widen_connect(real)
        wrapped("wss://api.upbit.com/websocket/v1", ping_timeout=200)
        self.assertEqual(seen["k"]["ping_timeout"], 200)
        wrapped("wss://api.upbit.com/websocket/v1", ping_timeout=None)
        self.assertIsNone(seen["k"]["ping_timeout"])
        wrapped("wss://api.upbit.com/websocket/v1")
        self.assertNotIn("ping_timeout", seen["k"])

    def test_install_wraps_once_and_starts_no_thread_on_request(self):
        mod = types.SimpleNamespace(connect=lambda uri, *a, **k: None)
        fs._STATE["installed"] = False
        fs.install(start_thread=False, client_module=mod)
        first = mod.connect
        fs._STATE["installed"] = False
        fs.install(start_thread=False, client_module=mod)
        self.assertIs(mod.connect, first)
        self.assertTrue(first._v0333_widened)
        fs._STATE["installed"] = False


if __name__ == "__main__":
    unittest.main()
