"""1.8.2: the BTC feed of the coin MA gate is not lost for the first signal."""
import datetime as dt, pathlib, unittest

import ma_bear_gate_v158 as G

UTC = dt.timezone.utc


def _rows(unit_s, n, last_start):
    out = []
    for k in range(n):
        s = last_start - dt.timedelta(seconds=unit_s * k)
        out.append({"candle_date_time_utc": s.strftime("%Y-%m-%dT%H:%M:%S"), "trade_price": 100.0 + k})
    return out


class FeedStart(unittest.TestCase):
    def setUp(self):
        self._get, self._feed = G._get, dict(G._FEED)
        G._FEED["day"] = None; G._FEED["h60"] = None

    def tearDown(self):
        G._get = self._get
        G._FEED.update(self._feed)

    def test_the_first_evaluation_without_a_feed_refreshes_once_instead_of_blocking_the_signal(self):
        now = dt.datetime(2026, 12, 13, 10, 30, 0, tzinfo=UTC)
        day_last = (now - dt.timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
        hour_last = now.replace(minute=0, second=0, microsecond=0) - dt.timedelta(hours=1)

        def fake(path, params, timeout=6):
            return _rows(86400, 60, day_last) if "days" in path else _rows(3600, 30, hour_last)
        G._get = fake
        breg, b24, why = G.btc_context(now)
        self.assertEqual(why, "GATE_DATA_BTC_MISSING")                      # nothing loaded yet: this is what the first signal used to meet
        out = G.evaluate("KRW-AAA", "30m", 100.0, now, history=[])
        self.assertNotEqual(out["reason"], "GATE_DATA_BTC_MISSING")          # the one bounded refresh delivered the numbers
        self.assertIsNotNone(out["breg"])

    def test_the_feed_is_started_with_the_runtime(self):
        src = (pathlib.Path(__file__).resolve().parent.parent / "app/src/main/python/android_runtime_v078.py").read_text("utf8")
        self.assertIn("_g158.ensure_started()", src)


if __name__ == "__main__":
    unittest.main()
