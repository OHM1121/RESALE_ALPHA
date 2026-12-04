"""0.9.7 (#220): the ledger price of an OPEN coin position follows the live price (owner: BERA valued at 138 while the live price was 117)."""
from __future__ import annotations

import sqlite3
import sys
import tempfile
import threading
import unittest
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch

PY = Path(__file__).resolve().parents[1] / "app/src/main/python"
sys.path.insert(0, str(PY))
import coin_mark_refresh_v097 as cmr
import d_upbit
from coin_ma_engine import MACoinLedger

NOW = 1_800_000_000.0


class StubLedger:
    """Only what the module touches: lock, connect(), mark_ticker()."""

    def __init__(self, codes):
        self.lock = threading.RLock()
        self.marks = {}
        self.con = sqlite3.connect(":memory:", check_same_thread=False)
        self.con.execute("CREATE TABLE positions(market TEXT, status TEXT)")
        for code, status in codes:
            self.con.execute("INSERT INTO positions VALUES(?,?)", (code, status))

    def connect(self):
        return self.con

    def mark_ticker(self, market, price, at=None):
        self.marks[market] = price
        return True


class StubRunner:
    def __init__(self, ledger, ma_ledger=None, trades=None, rest=None):
        self.ledger = ledger
        self.ma_ledger = ma_ledger
        self._v086_last_trade_by_code = trades or {}
        self.rest_rows = rest
        self.rest_calls = []
        self.client = self
        self._dispatch_public_mark = lambda code, price, seen=None: [ledger.mark_ticker(code, price, seen)] + ([ma_ledger.mark_ticker(code, price, seen)] if ma_ledger else [])

    def get(self, path, params):
        self.rest_calls.append((path, params))
        if isinstance(self.rest_rows, Exception):
            raise self.rest_rows
        return self.rest_rows


class Refresh(unittest.TestCase):
    def test_open_positions_get_the_websocket_trade_price(self):
        ledger = StubLedger([("KRW-BERA", "OPEN"), ("KRW-OLD", "CLOSED")])
        runner = StubRunner(ledger, trades={"KRW-BERA": (int(NOW * 1000) - 800, 117.0), "KRW-OLD": (int(NOW * 1000), 5.0)})
        done = cmr.refresh(runner, NOW)
        self.assertEqual(done, {"KRW-BERA": "WS_TRADE"})
        self.assertEqual(ledger.marks, {"KRW-BERA": Decimal("117.0")})
        self.assertEqual(runner.rest_calls, [])

    def test_both_wallets_are_covered(self):
        a, b = StubLedger([("KRW-A", "OPEN")]), StubLedger([("KRW-B", "OPEN")])
        runner = StubRunner(a, b, trades={"KRW-A": (int(NOW * 1000), 10.0), "KRW-B": (int(NOW * 1000), 20.0)})
        self.assertEqual(set(cmr.refresh(runner, NOW)), {"KRW-A", "KRW-B"})

    def test_an_old_websocket_price_falls_back_to_one_rest_call_for_all_missing_coins(self):
        ledger = StubLedger([("KRW-BERA", "OPEN"), ("KRW-X", "OPEN"), ("KRW-Y", "OPEN")])
        old = int(NOW * 1000) - 120_000
        runner = StubRunner(ledger, trades={"KRW-BERA": (old, 138.0), "KRW-Y": (int(NOW * 1000), 7.0)},
                            rest=[{"market": "KRW-BERA", "trade_price": 117}, {"market": "KRW-X", "trade_price": 3.5}])
        done = cmr.refresh(runner, NOW)
        self.assertEqual(done, {"KRW-BERA": "REST_TICKER", "KRW-X": "REST_TICKER", "KRW-Y": "WS_TRADE"})
        self.assertEqual(ledger.marks["KRW-BERA"], Decimal("117"))
        self.assertEqual(runner.rest_calls, [("/v1/ticker", {"markets": "KRW-BERA,KRW-X"})])

    def test_rest_is_not_called_more_than_every_15_seconds_and_a_failure_is_swallowed(self):
        ledger = StubLedger([("KRW-BERA", "OPEN")])
        runner = StubRunner(ledger, rest=RuntimeError("429"))
        cmr.refresh(runner, NOW)
        cmr.refresh(runner, NOW + 5)
        self.assertEqual(len(runner.rest_calls), 1)
        self.assertEqual(runner._v097_mark_stats["rest_failed"], 1)
        runner.rest_rows = [{"market": "KRW-BERA", "trade_price": 117}]
        cmr.refresh(runner, NOW + 20)
        self.assertEqual(ledger.marks["KRW-BERA"], Decimal("117"))

    def test_nothing_open_nothing_done(self):
        runner = StubRunner(StubLedger([("KRW-A", "CLOSED")]))
        self.assertEqual(cmr.refresh(runner, NOW), {})
        self.assertEqual(runner.rest_calls, [])

    def test_garbage_prices_are_ignored(self):
        ledger = StubLedger([("KRW-A", "OPEN")])
        runner = StubRunner(ledger, trades={"KRW-A": (int(NOW * 1000), -1.0)}, rest=[{"market": "KRW-A", "trade_price": None}])
        self.assertEqual(cmr.refresh(runner, NOW), {})


class RealLedger(unittest.TestCase):
    def test_the_real_mark_column_follows_and_the_scale_guard_still_applies(self):
        tmp = tempfile.TemporaryDirectory(prefix="mark-0970-")
        self.addCleanup(tmp.cleanup)
        wallet = MACoinLedger(Path(tmp.name) / "coin_ma")
        with wallet.lock, wallet.connect() as c:
            c.execute("""INSERT INTO positions(tf,market,name,ref_at,entry_at,entry,qty0,qty,entry_fee,target,peak,mark,first_qty,hold_until)
                         VALUES('5m','KRW-BERA','BERA','r','2026-12-01T19:15:00+09:00','123','1625','1625',100,'125.46','123','123','487','')""")
        runner = StubRunner(wallet, trades={"KRW-BERA": (int(NOW * 1000), 117.0)})
        runner._dispatch_public_mark = lambda code, price, seen=None: wallet.mark_ticker(code, price, seen)
        cmr.refresh(runner, NOW)
        with wallet.lock, wallet.connect() as c:
            self.assertEqual(Decimal(c.execute("SELECT mark FROM positions").fetchone()[0]), Decimal("117"))
        runner._v086_last_trade_by_code = {"KRW-BERA": (int(NOW * 1000), 1_000_000.0)}      # a quote of another unit: refused by the unchanged guard
        cmr.refresh(runner, NOW + 5)
        with wallet.lock, wallet.connect() as c:
            self.assertEqual(Decimal(c.execute("SELECT mark FROM positions").fetchone()[0]), Decimal("117"))


class Wiring(unittest.TestCase):
    def test_install_wraps_the_public_cycle_once_and_runs_after_the_original(self):
        calls = []
        original = d_upbit.UpbitPaperRunner._run_public_cycle
        try:
            cmr._INSTALLED = False
            cmr.install()
            wrapped = d_upbit.UpbitPaperRunner._run_public_cycle
            self.assertTrue(getattr(wrapped, "_v097", False))
            cmr.install()
            self.assertIs(d_upbit.UpbitPaperRunner._run_public_cycle, wrapped)
        finally:
            d_upbit.UpbitPaperRunner._run_public_cycle = original
            cmr._INSTALLED = False

    def test_the_wrapper_never_raises_and_is_throttled(self):
        ran = []
        original = d_upbit.UpbitPaperRunner._run_public_cycle
        try:
            d_upbit.UpbitPaperRunner._run_public_cycle = lambda self: ran.append("native") or "result"
            cmr._INSTALLED = False
            cmr.install()
            runner = object.__new__(d_upbit.UpbitPaperRunner)
            with patch.object(cmr, "refresh", side_effect=RuntimeError("boom")) as refresh:
                self.assertEqual(d_upbit.UpbitPaperRunner._run_public_cycle(runner), "result")
                d_upbit.UpbitPaperRunner._run_public_cycle(runner)
                self.assertEqual(refresh.call_count, 1)                    # second call is inside REFRESH_SECONDS
            self.assertEqual(ran, ["native", "native"])
        finally:
            d_upbit.UpbitPaperRunner._run_public_cycle = original
            cmr._INSTALLED = False


if __name__ == "__main__":
    unittest.main()
