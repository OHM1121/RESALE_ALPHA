"""0.3.37: the 0.3.29 idle-market book gate dropped every book of a market with no position and no pending order - which is every NEW
coin MA entry - so the MA watch / entry decision never ran (no MA_PREWATCH / UP_ decision since 12-17 16:00). While a MA watch or entry
window of an active frame is open the MA ledger's book must reach the MA decision; outside it, and for any other ledger, the gate stays."""
from __future__ import annotations

import datetime as dt
import unittest
from unittest import mock

import coin_ma_engine
import coin_partial_entry_v094 as partial
import ma_v067_coin_runtime as mrt
import strategy_pause_v0730 as pause

KST = dt.timezone(dt.timedelta(hours=9))


def at(h, m, s):
    return dt.datetime(2026, 12, 19, h, m, s, tzinfo=KST)


class EntryWindow(unittest.TestCase):
    def setUp(self):
        p = mock.patch.object(pause, "active_frames", lambda market, strategy, frames: ("30m", "day"))
        p.start(); self.addCleanup(p.stop)

    def test_watch_and_entry_windows_of_an_active_frame_are_open(self):
        self.assertTrue(mrt.entry_window_open(at(14, 59, 35)), "25 s before the 30m close = watch window")
        self.assertTrue(mrt.entry_window_open(at(14, 59, 55)), "5 s before the 30m close = entry window")

    def test_outside_the_windows_it_is_closed(self):
        self.assertFalse(mrt.entry_window_open(at(14, 50, 0)))
        self.assertFalse(mrt.entry_window_open(at(14, 59, 59)), "1 s before the close is after the entry window")

    def test_a_stopped_frame_opens_nothing(self):
        # 14:54:55 is 5 s before a 5m close; 5m is stopped, so no window
        self.assertFalse(mrt.entry_window_open(at(14, 54, 55)))


class Gate(unittest.TestCase):
    def setUp(self):
        p = mock.patch.object(pause, "active_frames", lambda market, strategy, frames: ("30m", "day"))
        p.start(); self.addCleanup(p.stop)

    def test_ma_ledger_inside_a_window_is_let_through(self):
        ledger = coin_ma_engine.MACoinLedger.__new__(coin_ma_engine.MACoinLedger)
        self.assertTrue(partial._ma_entry_window_open(ledger, at(14, 59, 52)))
        self.assertFalse(partial._ma_entry_window_open(ledger, at(14, 40, 0)))

    def test_any_other_ledger_keeps_the_gate(self):
        self.assertFalse(partial._ma_entry_window_open(object(), at(14, 59, 52)))

    def test_the_wrapper_consults_the_window_before_dropping(self):
        import inspect
        src = inspect.getsource(partial.install)
        self.assertIn("nobody_active(self,sym) and not _ma_entry_window_open(self,at)", src)


if __name__ == "__main__":
    unittest.main()
