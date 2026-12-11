"""1.5.3 (owner 2026-12-11 "청산허용"): a held coin MA position is no longer kept waiting for a fresh book. The fill is the LOWER of the stale bid and the live ticker trade."""
import datetime as dt
import time
import unittest
from unittest.mock import patch

import ma_v067_coin_runtime as runtime
import test_v014_cfg_native_sell_quote_regression as base

SYMBOL, ENTRY, genuine_book = base.SYMBOL, base.ENTRY, base.genuine_book


class StaleBookExit(base.MAOriginalNativePaperSimulation):
    def _live_trade(self, price):
        self.wallet._ma_v067_live_ticks = {SYMBOL: (price, time.monotonic())}

    def _stale_first_target(self, bid, trade):
        runtime_now = ENTRY + dt.timedelta(seconds=40)
        stale = genuine_book(bid, bid + 1, runtime_now - dt.timedelta(seconds=40))      # a book 40 s old
        if trade is not None:
            self._live_trade(trade)
        with patch.object(self.wallet, "write_issue") as report:
            runtime._process_v067_exits(self.wallet, stale, runtime_now)
        return report

    def sells(self):
        return [x for x in self.sell_receipts() if x["side"] == "SELL"]

    def test_stale_book_without_a_live_trade_still_blocks(self):
        report = self._stale_first_target(120, None)
        self.assertEqual(self.sells(), [])
        self.assertTrue(any("BOOK_STALE" in str(v) for v in report.call_args_list))

    def test_stale_book_with_a_live_trade_sells_at_the_lower_price(self):
        self._stale_first_target(120, 119)                       # the stale bid 120 is above the first target; the live trade 119 is too
        sells = self.sells()
        self.assertTrue(sells and sells[0]["reason"].startswith("MA_V1118_UP_FIRST"))
        with self.wallet.connect() as c:
            price = float(c.execute("SELECT price FROM executions WHERE position_id=? AND side='SELL' ORDER BY id", (self.pid,)).fetchone()["price"])
        self.assertLessEqual(price, 119.0)                       # never the stale 120

    def test_a_live_trade_below_the_target_does_not_sell_on_a_stale_book(self):
        self._stale_first_target(120, 110)                       # the market already fell: no profit exit from the old bid
        self.assertEqual(self.sells(), [])

    def test_a_book_older_than_the_limit_stays_blocked(self):
        runtime_now = ENTRY + dt.timedelta(seconds=500)
        stale = genuine_book(120, 121, runtime_now - dt.timedelta(seconds=400))
        self._live_trade(120)
        runtime._process_v067_exits(self.wallet, stale, runtime_now)
        self.assertEqual(self.sells(), [])


if __name__ == "__main__":
    unittest.main()
