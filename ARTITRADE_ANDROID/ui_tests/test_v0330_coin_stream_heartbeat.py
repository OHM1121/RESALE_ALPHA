"""PC EXE: coin MA never bought because `fresh_rule_v0680.alive('coin')` was always False (nobody forwarded the stream heartbeat).

Evidence (error history 2026-12-16 23:00 .. 2026-12-18 10:30): MA_CLOCK_SKIPPED_COIN_STREAM_NOT_ALIVE 91 rows, no coin MA entry after 2026-12-16 15:59.
Synthetic runners only; no network, no broker, no orders."""
import pathlib
import sys
import time
import types
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "app/src/main/python"))
import fresh_rule_v0680 as fresh
import ma_clock_entry_v0790 as clock


def runner(connected=True, last=None):
    return types.SimpleNamespace(_ws_connected=connected, _ws_last_frame=time.monotonic() if last is None else last)


class CoinHeartbeat(unittest.TestCase):
    def setUp(self):
        fresh._LAST["coin"] = 0.0
        fresh._LAST["stock"] = 0.0

    def test_before_the_fix_nothing_makes_the_stream_alive(self):
        self.assertFalse(fresh.alive("coin"))

    def test_connected_runner_with_a_fresh_frame_makes_the_stream_alive(self):
        self.assertTrue(clock.bridge_stream_alive(runner()))
        self.assertTrue(fresh.alive("coin"))

    def test_disconnected_runner_stays_not_alive(self):
        self.assertFalse(clock.bridge_stream_alive(runner(connected=False)))
        self.assertFalse(fresh.alive("coin"))

    def test_no_frame_ever_received_stays_not_alive(self):
        self.assertFalse(clock.bridge_stream_alive(runner(last=0.0)))
        self.assertFalse(fresh.alive("coin"))

    def test_a_silent_socket_expires_after_the_alive_window(self):
        clock.bridge_stream_alive(runner(last=time.monotonic() - 60.0))
        self.assertFalse(fresh.alive("coin"), "last frame 60 s ago is older than the 15 s window")

    def test_a_recent_frame_inside_the_window_is_alive(self):
        clock.bridge_stream_alive(runner(last=time.monotonic() - 5.0))
        self.assertTrue(fresh.alive("coin"))

    def test_stock_is_never_touched_by_the_coin_bridge(self):
        clock.bridge_stream_alive(runner())
        self.assertFalse(fresh.alive("stock"))

    def test_garbage_attributes_never_raise(self):
        for bad in (None, "x", True, -1.0, float("nan")):
            self.assertIn(clock.bridge_stream_alive(types.SimpleNamespace(_ws_connected=True, _ws_last_frame=bad)), (True, False))
        self.assertFalse(clock.bridge_stream_alive(object()))

    def test_the_heartbeat_never_moves_backwards(self):
        clock.bridge_stream_alive(runner(last=time.monotonic()))
        newest = fresh._LAST["coin"]
        clock.bridge_stream_alive(runner(last=time.monotonic() - 30.0))
        self.assertEqual(fresh._LAST["coin"], newest)


if __name__ == "__main__":
    unittest.main()
