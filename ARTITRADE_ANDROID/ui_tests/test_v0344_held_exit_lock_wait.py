"""0.3.44 (GEM 20261227 #002: KRW-MMT 15 / KRW-NEAR 8 exits blocked by NATIVE_BOOK_PROCESSING_TIMEOUT).
The 2.5 s budget was started before the wallet lock, so a lock held for more than 2.5 s ate it and the exit was blocked. Synthetic values only."""
import datetime as dt
import threading
import time
import unittest
from unittest.mock import patch

import ma_v067_coin_runtime as runtime
import test_v014_cfg_native_sell_quote_regression as base

SYMBOL, ENTRY, genuine_book = base.SYMBOL, base.ENTRY, base.genuine_book


class HeldExitLockWait(base.MAOriginalNativePaperSimulation):
    def sells(self):
        return [x for x in self.sell_receipts() if x["side"] == "SELL"]

    def test_lock_held_longer_than_the_budget_does_not_block_the_exit(self):
        now = ENTRY + dt.timedelta(seconds=40)
        book = genuine_book(120, 121, now)
        held, release = threading.Event(), threading.Event()

        def holder():
            with self.wallet.lock:
                held.set()
                release.wait(10)

        t = threading.Thread(target=holder); t.start(); held.wait(5)
        threading.Timer(3.2, release.set).start()               # longer than the 2.5 s budget
        with patch.object(self.wallet, "write_issue") as report:
            runtime._process_v067_exits(self.wallet, book, now)
        t.join()
        self.assertFalse(any("NATIVE_BOOK_PROCESSING_TIMEOUT" in str(v) for v in report.call_args_list))
        sells = self.sells()
        self.assertTrue(sells and sells[0]["reason"].startswith("MA_V1118_UP_FIRST"))

    def test_a_slow_step_inside_the_lock_refreshes_with_a_rest_book_once(self):
        now = ENTRY + dt.timedelta(seconds=40)
        book = genuine_book(120, 121, now)
        fresh = dict(book); fresh["source"] = "UPBIT_REST_ORDERBOOK_FALLBACK"
        real = time.monotonic
        calls = {"n": 0}

        def jumpy():                                            # first read inside the lock is 3 s after the start: budget exceeded
            calls["n"] += 1
            return real() + (3.0 if calls["n"] in (2, 3) else 0.0)

        with patch.object(runtime, "_fetch_upbit_rest_book", return_value=fresh) as rest, \
                patch.object(runtime.time, "monotonic", side_effect=jumpy), \
                patch.object(self.wallet, "write_issue") as report:
            runtime._process_v067_exits(self.wallet, book, now)
        self.assertLessEqual(rest.call_count, 1)
        self.assertFalse(any("NATIVE_BOOK_PROCESSING_TIMEOUT" in str(v) for v in report.call_args_list))


if __name__ == "__main__":
    unittest.main()
