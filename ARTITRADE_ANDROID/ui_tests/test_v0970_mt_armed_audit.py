#!/usr/bin/env python3
"""0.9.7: every WATCHING stock MarketTrend key leaves an evidence row; entry rules are untouched."""
import datetime as dt
import threading
import time
import unittest
from types import SimpleNamespace
from unittest import mock

import mt_armed_audit_v097 as A
import market_trend_1118_runtime as M

KST = M.mt.KST
NOW = dt.datetime(2026, 12, 2, 10, 0, tzinfo=KST)


def bars(n=22):
    return [{"end": NOW - dt.timedelta(minutes=5 * (n - i)), "close": 100.0 + i} for i in range(n)]


class Classify(unittest.TestCase):
    def run_c(self, closed=None, fresh=True, expires=None, first=None, cond=object()):
        closed = bars() if closed is None else closed
        return A.classify(closed, NOW - dt.timedelta(hours=1), expires or NOW + dt.timedelta(hours=1), NOW, fresh,
                          lambda *a: cond,
                          lambda rows, started: first if first is not None else (rows[-1]["end"] if rows else None))

    def test_reasons(self):
        self.assertEqual(self.run_c(fresh=False), "MT_ARMED_NO_FRESH_PRINT")
        self.assertEqual(self.run_c(closed=[]), "MT_ARMED_NO_COMPLETED_BAR")
        self.assertEqual(self.run_c(expires=NOW - dt.timedelta(seconds=1)), "MT_ARMED_WATCH_EXPIRED")
        b = bars()
        self.assertEqual(A.classify(b, NOW, NOW + dt.timedelta(hours=1), NOW, True, lambda *a: 1, lambda r, s: None),
                         "MT_ARMED_NO_CLOSE_ABOVE_MIDDLE")
        self.assertEqual(self.run_c(first=b[0]["end"]), "MT_ARMED_FIRST_CROSS_PASSED")
        self.assertEqual(self.run_c(cond=None), "MT_ARMED_SLOPE_FAIL")
        self.assertEqual(self.run_c(), "MT_ARMED_QUALIFIED")


class AuditPass(unittest.TestCase):
    def fake(self):
        rows = []
        key = ("stock", "005930", "30m")
        co = SimpleNamespace(
            lock=threading.RLock(), _history={key: bars()}, _quotes={"stock": {"005930": (70000.0, time.monotonic())}},
            _nl1118_watches={key: {"status": "WATCHING", "observed_at": (NOW - dt.timedelta(hours=1)).isoformat(),
                                   "expires_at": (NOW + dt.timedelta(hours=5)).isoformat(), "rsi20": 28.0},
                             ("stock", "000660", "30m"): {"status": "READY"},
                             ("coin", "KRW-BTC", "30m"): {"status": "WATCHING"}},
            _record_entry_block=lambda *a, **k: rows.append(a))
        return co, rows

    def test_only_watching_stock_rows_written(self):
        co, rows = self.fake()
        with mock.patch.object(M, "_confirmed_recent", return_value=bars()):
            n = A.audit(co, "stock", NOW)
        self.assertEqual(n, 1)
        self.assertEqual(rows[0][1], "005930")
        self.assertTrue(rows[0][4].startswith("MT_ARMED_"))
        self.assertEqual(A.audit(co, "coin", NOW), 0)

    def test_audit_failure_never_breaks_entry_cycle(self):
        import market_trend_runtime_v043 as runtime
        saved = runtime.Coordinator._preclose_candidates
        calls = []
        runtime.Coordinator._preclose_candidates = lambda self, market, now: calls.append(market) or "orig"
        try:
            A._INSTALLED = False
            A.install()
            co = SimpleNamespace(lock=threading.RLock())
            co._nl1118_watches = None  # audit() will raise
            self.assertEqual(runtime.Coordinator._preclose_candidates(co, "stock", NOW), "orig")
            self.assertEqual(calls, ["stock"])
            self.assertTrue(hasattr(co, "_v097_mt_audit_error"))
        finally:
            runtime.Coordinator._preclose_candidates = saved
            A._INSTALLED = False


if __name__ == "__main__":
    unittest.main()
