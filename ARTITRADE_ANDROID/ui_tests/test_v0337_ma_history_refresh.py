"""0.3.37: the coin MA closed-bar history is refreshed right after every close of an active frame (one public candle request per coin), and a stale history is reported, not silent."""
from __future__ import annotations

import datetime as dt
import threading
import types
import unittest

import d_upbit
import ma_clock_entry_v0790 as ce
import ma_v061_coin_runtime as legacy

UTC = dt.timezone.utc
KST = dt.timezone(dt.timedelta(hours=9))


def candle(start, close):
    kst = start.astimezone(dt.timezone(dt.timedelta(hours=9)))
    return {"candle_date_time_utc": start.strftime("%Y-%m-%dT%H:%M:%S"), "candle_date_time_kst": kst.strftime("%Y-%m-%dT%H:%M:%S"), "opening_price": close, "high_price": close + 1, "low_price": close - 1,
            "trade_price": close, "candle_acc_trade_volume": 10.0}


class FakeClient:
    def __init__(self, newest_end):
        self.newest_end, self.calls = newest_end, []

    def candles(self, code, tf, count):
        self.calls.append((code, tf, count))
        sec = d_upbit.SECONDS[tf]
        first = self.newest_end - dt.timedelta(seconds=sec * 150)
        return [candle(first + dt.timedelta(seconds=sec * i), 100.0 + i) for i in range(150)]


class Refresh(unittest.TestCase):
    def setUp(self):
        self.saved = dict(legacy._HISTORY)
        legacy._HISTORY.clear()

    def tearDown(self):
        legacy._HISTORY.clear()
        legacy._HISTORY.update(self.saved)

    def test_stores_the_just_closed_bar_in_the_vendor_shape_and_skips_fresh_codes(self):
        close = dt.datetime(2026, 12, 19, 4, 0, tzinfo=UTC)
        now = close + dt.timedelta(seconds=5)
        client = FakeClient(close)
        n = ce.refresh_history("30m", now, ["KRW-EGLD", "KRW-BTC"], client, legacy, d_upbit)
        self.assertEqual(n, 2)
        stamp, bars = legacy._HISTORY[("30m", "KRW-EGLD")]
        self.assertEqual(stamp, close)
        self.assertEqual(len(bars), ce.HISTORY_KEEP)
        self.assertEqual(bars[-1]["start"] + dt.timedelta(minutes=30), close)
        self.assertTrue({"start", "open", "high", "low", "close", "volume"} <= set(bars[-1]))
        calls = len(client.calls)
        self.assertEqual(ce.refresh_history("30m", now + dt.timedelta(seconds=3), ["KRW-EGLD", "KRW-BTC"], client, legacy, d_upbit), 0)
        self.assertEqual(len(client.calls), calls, "a code whose history already ends at the newest close is not asked again")

    def test_a_coin_with_too_few_bars_is_asked_once_per_close(self):
        close = dt.datetime(2026, 12, 19, 4, 0, tzinfo=UTC)
        client = FakeClient(close)
        short = lambda code, tf, count: client.calls.append((code, tf, count)) or client_candles(code, tf, count)[-60:]
        client_candles = FakeClient(close).candles
        client.candles = short
        ce._SHORT_SEEN.clear()
        for k in range(5):
            ce.refresh_history("30m", close + dt.timedelta(seconds=3 + 3 * k), ["KRW-NEW"], client, legacy, d_upbit)
        self.assertEqual(len(client.calls), 1, "a recent listing is not re-requested every pass of the same close")
        ce.refresh_history("30m", close + dt.timedelta(minutes=30, seconds=3), ["KRW-NEW"], client, legacy, d_upbit)
        self.assertEqual(len(client.calls), 2, "the next close asks again")

    def test_an_unpublished_bar_is_not_stored_and_is_asked_again(self):
        close = dt.datetime(2026, 12, 19, 4, 0, tzinfo=UTC)
        client = FakeClient(close - dt.timedelta(minutes=30))     # the exchange still ends one bar earlier
        self.assertEqual(ce.refresh_history("30m", close + dt.timedelta(seconds=3), ["KRW-EGLD"], client, legacy, d_upbit), 0)
        self.assertNotIn(("30m", "KRW-EGLD"), legacy._HISTORY)

    def test_refreshed_history_is_accepted_by_the_clock_scan_at_the_next_close(self):
        import ma_v067_coin_runtime as rt
        close = dt.datetime(2026, 12, 19, 4, 0, tzinfo=UTC)
        ce.refresh_history("30m", close + dt.timedelta(seconds=5), ["KRW-EGLD"], FakeClient(close), legacy, d_upbit)
        next_scan = (close + dt.timedelta(minutes=30) - dt.timedelta(seconds=5)).astimezone(KST)
        self.assertGreaterEqual(len(rt._prior_verified_closes("30m", "KRW-EGLD", next_scan)), 121)
        self.assertEqual(ce.stale_symbols(rt._prior_verified_closes, ["KRW-EGLD"], "30m", next_scan), [])
        later = next_scan + dt.timedelta(minutes=30)
        self.assertEqual(ce.stale_symbols(rt._prior_verified_closes, ["KRW-EGLD"], "30m", later), ["KRW-EGLD"])

    def test_refresh_window_leaves_the_last_seconds_to_the_clock_scan(self):
        import ma_v067_coin_runtime as rt
        close = dt.datetime(2026, 12, 19, 13, 0, tzinfo=KST)
        due = lambda s: ce.refresh_due(close + dt.timedelta(seconds=s), "30m", rt._bar_close, 1800)
        self.assertFalse(due(1))
        self.assertTrue(due(3))
        self.assertTrue(due(1700))
        self.assertFalse(due(1795))

    def test_universe_is_the_vendor_entry_set_without_warnings(self):
        runner = types.SimpleNamespace(_lock=threading.Lock(), ledger=types.SimpleNamespace(_allowed_new_markets={"x"}),
                                       entry_markets=["KRW-A", "KRW-B", "BTC-C"], tracked=["KRW-Z"], market_warnings={"KRW-B"})
        self.assertEqual(ce.entry_universe(runner), ["KRW-A"])
        runner.ledger._allowed_new_markets = None
        self.assertEqual(ce.entry_universe(runner), ["KRW-Z"])


class StaleIsReported(unittest.TestCase):
    def test_all_stale_is_not_called_no_symbol_meets_rule(self):
        src = open(ce.__file__, encoding="utf-8").read()
        self.assertIn('"HISTORY_STALE"', src)
        self.assertIn('"MA_CLOCK_HISTORY_STALE"', src)
        row = ce._note_scan("30m", dt.datetime(2026, 12, 19, 13, 0, tzinfo=KST), "HISTORY_STALE", 50, 0, 0, 50)
        self.assertEqual((row["outcome"], row["stale"]), ("HISTORY_STALE", 50))

    def test_stats_show_the_refresh(self):
        st = ce.stats()
        self.assertIn("history_refresh", st)
        self.assertTrue({"fetched", "stored", "not_yet", "failed", "last_pass"} <= set(st["history_refresh"]))


if __name__ == "__main__":
    unittest.main()
