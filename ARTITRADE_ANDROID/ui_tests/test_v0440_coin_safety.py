"""0.4.4 (owner 2027-01-02): a contract that only shares the name of a coin is never opened; a stopped time frame writes no "history missing"; the first minute after the start is no broken link."""
import importlib.util
import json
import pathlib
import threading
import types
import unittest
from unittest import mock

spec = importlib.util.spec_from_file_location("unified_runtime_tests", pathlib.Path(__file__).with_name("test_v0420_unified_runtime.py"))
R = importlib.util.module_from_spec(spec)
spec.loader.exec_module(R)
import link_status_v0760 as LS  # noqa: E402
import market_trend_runtime_v043 as MT  # noqa: E402
import strategy_pause_v0730 as SP  # noqa: E402

B, U = R.B, R.U


class Strangers(R.Base):
    def rows(self, **close):
        return {m: [(9, v, v, v, v, 1.0, 9e9), (10, v, v, v, v, 1.0, 9e9)] for m, v in close.items()}

    def test_who_is_a_stranger(self):
        spot = self.rows(a=1400.0, b=2800.0, c=4200.0, d=1460.0, on=100.0, pump=2000.0)
        perp = self.rows(a=1.0, b=2.0, c=3.0, d=1.0, on=64.0, pump=1.0)
        self.assertEqual(U.strangers(spot, perp, 10), {"on", "pump"})
        self.assertEqual(U.strangers(spot, {k: perp[k] for k in "abc"}, 10), set())      # too few to know the rate
        self.assertEqual(U.strangers(spot, {**perp, "x": perp["a"]}, 10), {"on", "pump"})
        self.assertEqual(U.strangers(spot, perp, 11), set())

    def test_it_is_never_shorted_and_the_others_still_are(self):
        market = R.make_market()

        class S(R.FakeSource):
            odd = ()

            def perp_days(self, m, today):
                rows, now_open = super().perp_days(m, today)
                k = 50.0 if m in self.odd else 1.0
                return [(r[0],) + tuple(x * k for x in r[1:5]) + r[5:] for r in rows], now_open * k

            def perp_markets(self):
                return {m: p * (50.0 if m in self.odd else 1.0) for m, p in super().perp_markets().items()}

        def shorts(name, odd):
            led, src = self.ledger(name), S(market)
            src.odd = odd
            self.run_from(led, src, R.D0 + 375, R.D0 + 460)
            return {r[0]: r[1] for r in led.cx.execute("SELECT market, COUNT(*) FROM u_positions WHERE perp=1 GROUP BY market")}, led

        before, _ = shorts("a", ())
        odd = max((m for m in before if m.startswith("KRW-C")), key=before.get)
        after, led = shorts("b", (odd,))
        self.assertNotIn(odd, after)
        self.assertTrue(after)
        self.assertEqual(led.cx.execute("SELECT COUNT(*) FROM u_orders WHERE perp=1 AND market=?", (odd,)).fetchone()[0], 0)
        self.assertIn(odd, json.loads(led.cx.execute("SELECT log FROM u_days ORDER BY day DESC LIMIT 1").fetchone()[0])["strangers"])

    def test_one_that_is_held_when_it_comes_apart_is_still_closed(self):
        market = R.make_market()
        led, src = self.ledger(), R.FakeSource(market)
        day = R.D0 + 375
        while not any(p["perp"] for p in (led.load_state() or {"positions": []})["positions"]):
            self.run_from(led, src, day, day)
            day += 1
        mine = {p["id"] for p in led.load_state()["positions"] if p["perp"]}
        with mock.patch.object(U, "strangers", lambda *a: set(market)):
            self.run_from(led, src, day, day + 12)
        self.assertFalse(mine & {p["id"] for p in led.load_state()["positions"]})
        self.assertFalse([p for p in led.load_state()["positions"] if p["perp"]])


class Watch(unittest.TestCase):
    def reported(self, paused):
        out, stop = [], threading.Event()

        def record(*a):
            out.append(a[2])

        me = types.SimpleNamespace(stop_event=types.SimpleNamespace(is_set=stop.is_set, wait=lambda s=0: stop.set()), lock=threading.RLock(), _candidates={"coin": ["KRW-BTC"]}, _quotes={"coin": {"KRW-BTC": (1.0, MT.time.monotonic())}},
                                   watch=mock.Mock(), _sealed_watch={}, _entry_block_counts={"coin": MT.collections.Counter() if hasattr(MT, "collections") else __import__("collections").Counter()}, _closed_series=lambda *a: [],
                                   _record_entry_block=record, _last_fetch_error={}, journal=mock.Mock())
        late = lambda now, market, frame: now.replace(microsecond=0) + MT.dt.timedelta(seconds=MT.mt.FRAME_SECS[frame] - 200)
        with mock.patch.object(MT, "_end_clock", late), mock.patch.object(SP, "is_paused", lambda m, s, f=None: f in paused):
            MT.Coordinator._watch_loop(me, "coin")
        return out

    def test_a_stopped_frame_is_silent_and_a_running_one_still_reports(self):
        self.assertEqual(self.reported(()), ["30m", "60m", "day"])
        self.assertEqual(self.reported(("30m", "day")), ["60m"])
        self.assertEqual(self.reported(("30m", "60m", "day")), [])

    def test_the_coin_signals_of_this_strategy_are_stopped(self):
        self.assertTrue(all(SP.is_paused("coin", "trend", f) for f in ("30m", "60m", "day")))


class FirstMinute(unittest.TestCase):
    def events(self, ages, gap):
        LS.reset_for_test()
        out, t = [], [1000.0]
        for age in ages:
            LS.step(lambda: t[0], lambda: (age, True), lambda: True, lambda: True, lambda j, e: out.append(e), lambda c, m: None)
            t[0] += gap
        return [e.split(" ")[0] for e in out if e]

    def test_it(self):
        with mock.patch.object(LS, "probe_upbit_rest", lambda: "ok"):
            self.assertEqual(self.events([None, None, 2, 3], 20), [])
            self.assertEqual(self.events([None] * 6, 20), ["LINK_DOWN"])
            self.assertEqual(self.events([200, 3], 20), ["LINK_DOWN", "LINK_RECOVERED"])


if __name__ == "__main__":
    unittest.main()
