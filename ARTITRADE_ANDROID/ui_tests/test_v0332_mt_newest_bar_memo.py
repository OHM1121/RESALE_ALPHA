"""0.3.32 (GEM #008 CC-4, partial accept: freshness first, strategy values unchanged): the newest-bar lookup of `Coordinator._process_closed` is measured once per unchanged history list.
Run: python test_v0332_mt_newest_bar_memo.py"""
import datetime as dt
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "app" / "src" / "main" / "python"))

import market_trend_v043 as mt  # noqa: E402
from market_trend_runtime_v043 import Coordinator  # noqa: E402


class TestRt:
    def __init__(self, root):
        self.root = Path(root)
        self.stock_runner = None
        self.coin_runner = None
        self._halted = {}

    def live_enabled(self, market):
        return False

    def halt_market(self, *args):
        raise AssertionError("PAPER must not send LIVE orders")


class CountingEnd(dt.datetime):
    reads = 0


def bars(count, start, step_minutes=5):
    base = dt.datetime(2026, 12, 18, 9, 0, tzinfo=mt.KST)
    rows = []
    for i in range(count):
        end = base + dt.timedelta(minutes=step_minutes * (start + i))
        close = 100.0 + (start + i) % 7
        rows.append({"end": end, "close": close, "high": close + 1, "low": close - 1, "source": "LOCAL_KRX_VERIFIED"})
    return rows


class NewestBarMemo(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.co = Coordinator(TestRt(temp.name))
        self.addCleanup(self.co.stop)

    def run_cycle(self):
        self.co._process_closed("stock")

    def test_unchanged_history_is_measured_once_and_gives_the_same_decision(self):
        key = ("stock", "005930", "5m")
        rows = bars(30, 0)
        newest = max(r["end"] for r in rows)
        self.co._history[key] = rows
        self.co._last_closed[key] = newest                        # nothing new closed: the cycle must skip this key, as before
        self.run_cycle()
        memo = self.co._max_end_memo[key]
        self.assertIs(memo[0], rows)
        self.assertEqual(memo[1], newest)
        for _ in range(3):
            self.run_cycle()
        self.assertIs(self.co._max_end_memo[key][0], rows)
        self.assertEqual(self.co._last_closed[key], newest)

    def test_replaced_history_is_measured_again_at_once(self):
        key = ("stock", "005930", "5m")
        first = bars(30, 0)
        self.co._history[key] = first
        self.co._last_closed[key] = max(r["end"] for r in first)
        self.run_cycle()
        self.assertEqual(self.co._max_end_memo[key][1], max(r["end"] for r in first))
        second = bars(31, 0)                                      # a new bar closed: a different list object
        self.co._history[key] = second
        self.run_cycle()
        self.assertIs(self.co._max_end_memo[key][0], second)
        self.assertEqual(self.co._max_end_memo[key][1], max(r["end"] for r in second))
        self.assertGreater(self.co._max_end_memo[key][1], max(r["end"] for r in first))

    def test_a_new_bar_still_reaches_the_ledger_latch_in_the_same_cycle(self):
        key = ("stock", "005930", "5m")
        first = bars(30, 0)
        self.co._history[key] = first
        self.co._last_closed[key] = max(r["end"] for r in first)
        self.run_cycle()
        second = bars(31, 0)
        self.co._history[key] = second
        self.run_cycle()
        # the new bar is processed (the old code did exactly the same: newest != last closed)
        self.assertEqual(self.co._last_closed[key], max(r["end"] for r in second))

    def test_short_history_is_skipped_before_any_measurement(self):
        key = ("stock", "000660", "5m")
        self.co._history[key] = bars(10, 0)
        self.run_cycle()
        self.assertNotIn(key, self.co._max_end_memo)


if __name__ == "__main__":
    unittest.main(verbosity=1)
