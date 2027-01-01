"""0.7.9: coin MA entry is evaluated by the clock (quiet coins included) and waiting orders get their book at once."""
from __future__ import annotations

import datetime as dt
import random
import threading
import time
import types
import unittest
from decimal import Decimal
from pathlib import Path

import ma_clock_entry_v0790 as ce
import ma_v061_coin_runtime as legacy
import ma_v067_coin_runtime as rt
import ma_v067_policy as policy

KST = dt.timezone(dt.timedelta(hours=9))
SRC = (Path(__file__).resolve().parents[1] / "app/src/main/python/ma_clock_entry_v0790.py").read_text(encoding="utf-8")


def walk(seed, n=140):
    rnd = random.Random(seed)
    x, out = 100.0, []
    drift = rnd.choice((-0.25, -0.1, 0.0))
    for _ in range(n):
        x = max(5.0, x * (1 + drift / 100 + rnd.uniform(-1.2, 1.2) / 100))
        out.append(round(x, 4))
    return out[:-1], out[-1]


def aligned_case():
    for seed in range(5000):
        closes, price = walk(seed)
        if policy.upward_transition_on_forming(closes, Decimal(str(price)), 5).get("kind") == "REVERSAL_UP":
            return closes, Decimal(str(price))
    raise AssertionError("no aligned case")


def at_close_minus(seconds, tf="30m"):
    now = dt.datetime.now(KST)
    step = 30
    end = now.replace(minute=(now.minute // step) * step, second=0, microsecond=0) + dt.timedelta(minutes=step)
    return end - dt.timedelta(seconds=seconds)


class FakeClient:
    def __init__(self, tickers, books):
        self._t, self._b, self.calls = tickers, books, []

    def tickers(self):
        self.calls.append("tickers")
        return self._t

    def orderbooks(self, codes):
        self.calls.append(("orderbooks", tuple(codes)))
        return [self._b[c] for c in codes if c in self._b]


def rest_book(market, ask="101", size="50"):
    return {"market": market, "orderbook_units": [{"ask_price": ask, "bid_price": "100", "ask_size": size, "bid_size": "9"}] * 3}


class FakeLedger:
    def __init__(self):
        self.lock = threading.RLock()
        self.sr_instrument_ticks = {}
        self.registered, self.pushed = [], []
        self._ma_v067_live_ticks = {}

    def record_candidate(self, candidate, symbol, now):
        self.registered.append((symbol, candidate["frame"]))
        return True

    def process_book(self, book, at=None):
        self.pushed.append(book["market"])
        return 0


class Runner:
    def __init__(self, client):
        self.client, self._lock, self.last_book, self.stop_event = client, threading.RLock(), {}, threading.Event()
        self.tick_sizes = {"KRW-QUIET": "1", "KRW-FLAT": "1", "KRW-NEW": "1", "KRW-OLD": "1"}


class Pieces(unittest.TestCase):
    def test_window_is_inside_the_unchanged_10_to_2_window(self):
        self.assertTrue(10 >= ce.SCAN_FROM > ce.SCAN_TO >= 2)
        now = at_close_minus(5)
        self.assertEqual([tf for tf, _ in ce.scan_frames(now, ("30m",), rt._bar_close)], ["30m"])
        self.assertEqual(ce.scan_frames(at_close_minus(20), ("30m",), rt._bar_close), [])
        self.assertEqual(ce.scan_frames(at_close_minus(1), ("30m",), rt._bar_close), [])

    def test_last_trade_price_has_no_age_limit_and_bad_rows_are_ignored(self):
        rows = [{"market": "KRW-A", "trade_price": 12.5, "trade_timestamp": 1}, {"market": "BTC-X", "trade_price": 1},
                {"market": "KRW-B", "trade_price": None}, {"market": "KRW-C", "trade_price": 0}, "junk", {"market": "KRW-D", "trade_price": "7"}]
        self.assertEqual(ce.last_trade_prices(rows), {"KRW-A": Decimal("12.5"), "KRW-D": Decimal("7")})
        self.assertEqual(ce.last_trade_prices(rows, {"KRW-D"}), {"KRW-D": Decimal("7")})

    def test_rest_book_is_native_shape_and_stamped_with_the_fetch_time(self):
        book = ce.book_from_rest(rest_book("KRW-A"), 1234)
        self.assertEqual((book["ask"], book["bid"], book["ask_size"], book["timestamp"]), ("101", "100", "50", 1234))
        self.assertEqual(len(book["bid_levels"]), 3)
        self.assertIsNone(ce.book_from_rest({"market": "KRW-A", "orderbook_units": []}, 1))
        self.assertIsNone(ce.book_from_rest({"orderbook_units": [{}]}, 1))

    def test_alignment_check_is_exactly_the_buy_rule(self):
        agree = hits = 0
        for seed in range(1500):
            closes, price = walk(seed)
            price = Decimal(str(price))
            direct = policy.upward_transition_on_forming(closes, price, 5).get("kind") == "REVERSAL_UP"
            got = ce.aligned_markets(lambda tf, s, now: closes, ["KRW-X"], {"KRW-X": price}, 5, policy, "30m", None)
            self.assertEqual(direct, bool(got), seed)
            agree += 1
            hits += direct
        self.assertEqual(agree, 1500)
        self.assertGreater(hits, 5)

    def test_symbol_without_price_or_history_is_skipped(self):
        closes, price = aligned_case()
        self.assertEqual(ce.aligned_markets(lambda *a: closes, ["KRW-X"], {}, 5, policy, "30m", None), [])
        self.assertEqual(ce.aligned_markets(lambda *a: closes[:50], ["KRW-X"], {"KRW-X": price}, 5, policy, "30m", None), [])


class ClockScan(unittest.TestCase):
    def setUp(self):
        import old_entry_v042
        old_entry_v042.lift(self)                            # 0.4.2: this class tests the old entry rule itself
        self.closes, self.price = aligned_case()
        self.now = at_close_minus(5)
        bars = [{"close": c, "start": self.now - dt.timedelta(minutes=30 * (len(self.closes) - i))} for i, c in enumerate(self.closes)]
        stamp = self.now.astimezone(dt.timezone.utc)
        __import__("fresh_rule_v0680").touch("coin")      # the coin stream is alive (normal connection)
        import ma_bear_gate_v158 as _gate
        self._gate = _gate
        self._gate_was = _gate.ENABLED
        _gate.ENABLED = False                            # 1.5.8: this test is about the clock scan, not the BTC gate (own tests: test_v1580_ma_bear_gate.py)
        fixed = self.now

        class FixedDT(dt.datetime):
            @classmethod
            def now(cls, tz=None):
                return fixed.astimezone(tz) if tz else fixed.replace(tzinfo=None)
        self._rt_dt = rt.dt
        rt.dt = types.SimpleNamespace(datetime=FixedDT, timedelta=dt.timedelta, timezone=dt.timezone, date=dt.date, time=dt.time)
        with legacy._HISTORY_LOCK:
            self._saved = dict(legacy._HISTORY)
            legacy._HISTORY.clear()
            legacy._HISTORY[("30m", "KRW-QUIET")] = (stamp, bars)
            legacy._HISTORY[("30m", "KRW-FLAT")] = (stamp, [dict(b, close=100.0) for b in bars])

    def tearDown(self):
        self._gate.ENABLED = self._gate_was
        rt.dt = self._rt_dt
        with legacy._HISTORY_LOCK:
            legacy._HISTORY.clear()
            legacy._HISTORY.update(self._saved)

    def test_quiet_coin_without_any_recent_trade_is_registered_and_filled_path_is_called(self):
        client = FakeClient([{"market": "KRW-QUIET", "trade_price": float(self.price), "trade_timestamp": 1},
                             {"market": "KRW-FLAT", "trade_price": 100.0}],
                            {"KRW-QUIET": rest_book("KRW-QUIET"), "KRW-FLAT": rest_book("KRW-FLAT")})
        runner, ledger = Runner(client), FakeLedger()
        end = rt._bar_close(self.now, "30m")[1]
        # the stream knows nothing recent about this coin (last tick an hour old)
        ledger._ma_v067_live_ticks["KRW-QUIET"] = (self.price, time.monotonic() - 3600)
        n = ce.clock_scan(runner, ledger, "30m", end, self.now, rt, lambda: self.now)
        self.assertEqual(n, 1)
        self.assertEqual(ledger.registered, [("KRW-QUIET", "30m")])
        self.assertEqual(ledger.pushed, ["KRW-QUIET"])                       # native process_book gets the book at once
        self.assertEqual(client.calls[0], "tickers")
        self.assertEqual(client.calls[1], ("orderbooks", ("KRW-QUIET",)))      # books only for the symbol that passed the rule

    def test_a_bar_is_registered_only_once(self):
        client = FakeClient([{"market": "KRW-QUIET", "trade_price": float(self.price)}], {"KRW-QUIET": rest_book("KRW-QUIET")})
        runner, ledger = Runner(client), FakeLedger()
        end = rt._bar_close(self.now, "30m")[1]
        ce.clock_scan(runner, ledger, "30m", end, self.now, rt, lambda: self.now)
        ce.clock_scan(runner, ledger, "30m", end, self.now, rt, lambda: self.now)
        self.assertEqual(len(ledger.registered), 1)

    def test_instrument_tick_is_added_like_the_vendor_dispatcher_does(self):
        runner = Runner(FakeClient([], {}))
        self.assertEqual(ce.with_tick(runner, {"market": "KRW-QUIET"})["sr_tick_size"], "1")
        self.assertEqual(ce.with_tick(runner, {"market": "KRW-QUIET", "sr_tick_size": "5"})["sr_tick_size"], "5")

    def test_no_ask_quantity_means_no_candidate(self):
        client = FakeClient([{"market": "KRW-QUIET", "trade_price": float(self.price)}], {"KRW-QUIET": rest_book("KRW-QUIET", size="0")})
        runner, ledger = Runner(client), FakeLedger()
        end = rt._bar_close(self.now, "30m")[1]
        self.assertEqual(ce.clock_scan(runner, ledger, "30m", end, self.now, rt, lambda: self.now), 0)
        self.assertEqual(ledger.registered, [])

    def test_rest_failure_means_no_scan_and_never_raises(self):
        class Broken(FakeClient):
            def tickers(self):
                raise RuntimeError("down")
        client = Broken([], {"KRW-QUIET": rest_book("KRW-QUIET")})
        runner, ledger = Runner(client), FakeLedger()
        ledger._ma_v067_live_ticks["KRW-QUIET"] = (self.price, time.monotonic())   # a cached tick must NOT be used instead
        end = rt._bar_close(self.now, "30m")[1]
        self.assertEqual(ce.clock_scan(runner, ledger, "30m", end, self.now, rt, lambda: self.now), 0)
        self.assertEqual(ledger.registered, [])

    def test_dead_stream_means_no_scan(self):
        fresh = __import__("fresh_rule_v0680")
        fresh._LAST["coin"] = 0.0
        client = FakeClient([{"market": "KRW-QUIET", "trade_price": float(self.price)}], {"KRW-QUIET": rest_book("KRW-QUIET")})
        runner, ledger = Runner(client), FakeLedger()
        end = rt._bar_close(self.now, "30m")[1]
        self.assertEqual(ce.clock_scan(runner, ledger, "30m", end, self.now, rt, lambda: self.now), 0)
        self.assertEqual(client.calls, [])               # not even a REST call
        self.assertEqual(ledger.registered, [])


class PendingPush(unittest.TestCase):
    class Ledger(FakeLedger):
        def __init__(self, markets):
            super().__init__()
            self._m = markets

        def connect(self):
            outer = self

            class Conn:
                def __enter__(s):
                    return s

                def __exit__(s, *a):
                    return False

                def execute(s, sql):
                    class R:
                        def fetchall(_):
                            return [(m,) for m in outer._m]
                    return R()
            return Conn()

    def test_fresh_received_book_is_used_and_old_one_is_replaced_by_a_rest_snapshot(self):
        client = FakeClient([], {"KRW-OLD": rest_book("KRW-OLD")})
        runner = Runner(client)
        now_ms = time.time() * 1000
        runner.last_book = {"KRW-NEW": {"market": "KRW-NEW", "timestamp": now_ms - 1000},
                            "KRW-OLD": {"market": "KRW-OLD", "timestamp": now_ms - 60000}}
        ledger = self.Ledger(["KRW-NEW", "KRW-OLD"])
        self.assertEqual(ce.push_pending(runner, ledger), 2)
        self.assertEqual(sorted(ledger.pushed), ["KRW-NEW", "KRW-OLD"])
        self.assertEqual(client.calls, [("orderbooks", ("KRW-OLD",))])

    def test_nothing_pending_means_no_call(self):
        client = FakeClient([], {})
        self.assertEqual(ce.push_pending(Runner(client), self.Ledger([])), 0)
        self.assertEqual(client.calls, [])


class Wiring(unittest.TestCase):
    def test_stopped_frame_is_not_scanned_and_no_order_or_account_call_exists(self):
        self.assertIn('pause.active_frames("coin", "ma"', SRC)
        body = "\n".join(line for line in SRC.splitlines() if not line.lstrip().startswith(("#", '"""')))
        for word in ("private", "Authorization", "jwt", "place_order", "/v1/orders", "/v1/accounts"):
            self.assertNotIn(word, body)

    def test_tick_hook_starts_the_thread(self):
        text = (Path(__file__).resolve().parents[1] / "app/src/main/python/ma_v067_coin_runtime.py").read_text(encoding="utf-8")
        self.assertIn("ma_clock_entry_v0790", text)

    def test_thread_is_started_once(self):
        class R(Runner):
            pass
        runner = R(FakeClient([], {}))
        ce._STATE["thread"] = None
        try:
            self.assertTrue(ce.ensure_started(runner))
            self.assertFalse(ce.ensure_started(runner))
        finally:
            runner.stop_event.set()
            time.sleep(0.6)
            ce._STATE["thread"] = None


if __name__ == "__main__":
    unittest.main()
