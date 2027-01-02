#!/usr/bin/env python3
"""0.9.8: the stock MarketTrend wait window shows only ARMED watches (real buy candidates)."""
import datetime as dt
import threading
import time
import unittest
from types import SimpleNamespace

import market_trend_1118_runtime as M
import mt_wait_rows_v098 as W

KST = M.mt.KST
NOW = dt.datetime(2026, 12, 2, 10, 0, tzinfo=KST)


def bars(n=25):
    return [{"end": NOW - dt.timedelta(minutes=30 * (n - i)), "close": 1000.0 + i, "source": "LOCAL_KRX_VERIFIED"} for i in range(n)]


class Rows(unittest.TestCase):
    def co(self, watches):
        return SimpleNamespace(
            lock=threading.RLock(), _history={("stock", "005930", "30m"): bars()},
            _quotes={"stock": {"005930": (1020.0, time.monotonic())}},
            _nl1118_watches=watches,
            rt=SimpleNamespace(stock_runner=SimpleNamespace(market_map={"005930": ("KOSPI", "삼성전자")})))

    def watch(self, status="WATCHING", hours=5):
        return {"status": status, "observed_at": (NOW - dt.timedelta(hours=1)).isoformat(),
                "expires_at": (NOW + dt.timedelta(hours=hours)).isoformat(), "rsi20": 27.5}

    def test_only_armed_unexpired_stock_watches_are_listed_with_the_exact_buy_line(self):
        watches = {("stock", "005930", "30m"): self.watch(),
                   ("stock", "000660", "30m"): self.watch("READY"),
                   ("stock", "035720", "60m"): self.watch(hours=-1),
                   ("coin", "KRW-BTC", "30m"): self.watch()}
        from unittest import mock
        with mock.patch.object(M, "_confirmed_recent", return_value=bars()):
            rows = W.armed_rows(self.co(watches), "stock", NOW)
        self.assertEqual([r["code"] for r in rows], ["005930"])
        r = rows[0]
        closes = [b["close"] for b in bars()][-19:]
        self.assertAlmostEqual(r["limit_price"], round(sum(closes) / 19.0, 4))
        self.assertEqual((r["name"], r["frame"], r["status"]), ("삼성전자", "30m", "WATCH_PENDING"))
        self.assertIn("종가가 직전 19봉 평균", r["reason"])
        self.assertFalse(r["external_order_pending"])

    def test_the_line_is_the_bollinger_middle_threshold(self):
        """close > (S19 + close) / 20  <=>  close > S19 / 19: price independent."""
        closes = [float(1000 + i) for i in range(19)]
        mean19 = sum(closes) / 19.0
        for close in (mean19 - 1, mean19 + 1):
            middle = (sum(closes) + close) / 20.0
            self.assertEqual(close > middle, close > mean19)

    def test_coin_and_missing_store_do_not_break(self):
        with self.assertRaises(RuntimeError):
            W.armed_rows(self.co({}), "coin", NOW)


if __name__ == "__main__":
    unittest.main()
