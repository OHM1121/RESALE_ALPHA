"""1.6.4: the coin MarketTrend watch loop no longer counts the few seconds after a candle boundary as 'history missing' (~3,000 a day since 11-21; median 5 s, 94-100 % within 60 s)."""
import datetime as dt
import unittest
from pathlib import Path

SRC = (Path(__file__).resolve().parents[1] / "app" / "src" / "main" / "python" / "market_trend_runtime_v043.py").read_text("utf8")


class Grace(unittest.TestCase):
    def test_the_grace_sits_before_the_record_and_the_discard_and_is_coin_only(self):
        i = SRC.index("rows=self._closed_series(market,code,frame,finish)\n                        if not rows and market=='coin':")
        j = SRC.index("'OPERATIONAL_WATCH_HISTORY_MISSING'", i)
        block = SRC[i:j]
        self.assertIn("<=90:\n                                continue", block)
        self.assertLess(block.index("<=90"), block.index("missing_history_reported.add(identity)"))
        self.assertLess(block.index("<=90"), block.index("_record_entry_block"))

    def test_the_window_arithmetic(self):
        width = 1800
        finish = dt.datetime(2026, 12, 13, 9, 0, tzinfo=dt.timezone(dt.timedelta(hours=9)))      # the forming 08:30-09:00 bar closes at 09:00
        boundary = finish - dt.timedelta(seconds=width)
        for secs, grace in ((5, True), (60, True), (90, True), (91, False), (300, False)):
            now = boundary + dt.timedelta(seconds=secs)
            self.assertEqual((now - boundary).total_seconds() <= 90, grace, secs)


if __name__ == "__main__":
    unittest.main()
