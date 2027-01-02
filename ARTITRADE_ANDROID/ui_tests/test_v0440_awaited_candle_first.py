"""0.4.4: the just-closed candle a waiting MarketTrend stock needs is asked for first, until it is there."""
import datetime as dt, queue, threading, types, unittest

import stock_ma_trend_coverage_v0260 as C, stock_pending_recovery_v017 as Q

KST = dt.timezone(dt.timedelta(hours=9)); NOW = dt.datetime(2027, 1, 5, 10, 4, tzinfo=KST)


class Co:
    def __init__(self, runner):
        self.lock = threading.RLock(); self._history = {}; self.rt = types.SimpleNamespace(stock_runner=runner); self.read = []
        self._nl1118_watches = {("stock", "032190", "30m"): {"status": "WATCHING"}, ("stock", "000660", "30m"): {"status": "READY"}}
    def _refresh_due_closed_local_v108(self, m, code, frame, begins): self.read.append((code, frame))


def runner():
    r = types.SimpleNamespace(_frame_repair_lock=threading.Lock(), _frame_repair_queued=set(), _frame_repair_seq=5, _frame_repair_queue=queue.PriorityQueue(), _frame_repair_retry={}, _v017_pinned_at=1e18, _v017_pending_pairs=set())
    r._queue_frame_repair = lambda c, f: Q._prioritized_queue(r, c, f); return r


class Awaited(unittest.TestCase):
    def setUp(self):
        self.r = runner(); self.co = Co(self.r); C._NEAR["trend"] = ["032190", "000660"]; self.old = Q._ORIGINAL_QUEUE
        Q._ORIGINAL_QUEUE = lambda r, c, f: r._frame_repair_queue.put_nowait((3, 0, c, f)); self.addCleanup(self.back)
    def back(self): Q._ORIGINAL_QUEUE = self.old; C._NEAR["trend"] = []; C._AWAITED["pairs"] = frozenset()
    def test_it_goes_before_everything_else_and_only_once(self):
        self.r._queue_frame_repair("111111", "5m")
        for _ in range(3): C.refresh_near_closed_bars(self.co, "stock", NOW)
        self.assertEqual([self.r._frame_repair_queue.get_nowait()[2:] for _ in range(2)], [("032190", "30m"), ("111111", "5m")]); self.assertTrue(self.r._frame_repair_queue.empty())
        self.assertIn(("032190", "30m"), self.co.read); self.assertNotIn(("000660", "30m"), self.co.read)        # four minutes on, only the waiting one is still read
    def test_nothing_is_asked_once_the_candle_is_there(self):
        self.co._history[("stock", "032190", "30m")] = [{"end": NOW.replace(minute=0)}]; C.refresh_near_closed_bars(self.co, "stock", NOW)
        self.assertEqual((C.awaited(), self.r._frame_repair_queue.empty()), (frozenset(), True))
    def test_a_booked_retry_keeps_its_time(self):
        self.r._frame_repair_retry[("032190", "30m")] = 1e18; C.refresh_near_closed_bars(self.co, "stock", NOW); self.assertTrue(self.r._frame_repair_queue.empty())


if __name__ == "__main__": unittest.main()
