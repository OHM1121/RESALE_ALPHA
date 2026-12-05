#!/usr/bin/env python3
"""0.9.8: per-frame bought / sold / open counts and win rate of MarketTrend come from the whole ledger.

Before: performance_by_frame of the MarketTrend wallet had NO bought_count, so the dashboard showed 0 buys for every
coin MarketTrend frame, and closed_count only counted the 500-row preview.
"""
import datetime as dt
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase, main

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "app/src/main/python"))
from market_trend_v043 import KST  # noqa: E402
from market_trend_wallet_v054 import TrendWalletV054  # noqa: E402


class Broker:
    def ready(self):
        return True


class RT:
    def __init__(self, root):
        self.root = Path(root)
        self.upbit = Broker()
        self.kiwoom = Broker()
        self._halted = {}
        self.stock_runner = SimpleNamespace(market_map={})

    def live_enabled(self, market):
        return False

    def halt_market(self, *a):
        raise AssertionError("halt")


class FrameCounts(TestCase):
    def setUp(self):
        import listing_fixture; listing_fixture.listed_long_ago('KRW-AAA', 'KRW-BBB', 'KRW-CCC', 'KRW-DDD')  # 1.2.7 (#253): synthetic coins are long-listed
        self.t = TemporaryDirectory()
        self.addCleanup(self.t.cleanup)
        self.w = TrendWalletV054(RT(self.t.name))
        self.at = dt.datetime(2026, 11, 13, 10, 4, 48, tzinfo=KST)

    def buy(self, frame, symbol, n):
        pos, state = self.w.buy("coin", frame, symbol, symbol, 10000, 1000, self.at + dt.timedelta(minutes=n),
                                "bar-%s-%s" % (frame, n), 28.0)
        self.assertEqual(state, "BOUGHT")
        return pos

    def close(self, pos, price, minute, fraction=1.0, tag="a"):
        return self.w.sell(pos, price, self.at + dt.timedelta(minutes=minute), "USER_SIM_MANUAL:%s%d" % (tag, minute),
                           bid_size=1_000_000, manual_fraction=fraction)

    def test_counts_and_win_rate_per_frame(self):
        a = self.buy("30m", "KRW-AAA", 1)
        b = self.buy("30m", "KRW-BBB", 2)
        c = self.buy("30m", "KRW-CCC", 3)
        d = self.buy("60m", "KRW-DDD", 4)
        self.assertEqual(self.close(a, 11000, 10)[1], "SOLD")                     # win
        self.assertEqual(self.close(b, 9000, 12)[1], "SOLD")                      # loss
        perf = self.w.snapshot("coin")["performance_by_frame"]
        p30, p60 = perf["30m"], perf["60m"]
        self.assertEqual(p30["bought_count"], 3)
        self.assertEqual(p30["total_trades"], 3)
        self.assertEqual(p30["open_count"], 1)          # c still open
        self.assertEqual(p30["closed_count"], 2)        # a, b
        self.assertEqual(p30["win_rate_n"], 2)
        self.assertEqual(p30["win_rate"], 50.0)          # 1 of 2 CLOSED positions wins
        self.assertEqual((p60["bought_count"], p60["open_count"], p60["closed_count"]), (1, 1, 0))
        self.assertIsNone(p60["win_rate"])               # nothing closed: no rate is invented
        self.assertEqual(perf["5m"]["bought_count"], 0)

    def test_win_rate_counts_a_position_once_even_with_many_sell_rows(self):
        a = self.buy("30m", "KRW-AAA", 1)
        for i in range(4):                               # four partial sells, then the rest: five SELL rows, ONE position
            self.close(a, 11000, 10 + i, 0.2)
        self.close(a, 11000, 20, 1.0)
        perf = self.w.snapshot("coin")["performance_by_frame"]["30m"]
        self.assertEqual(perf["win_rate_n"], 1)
        self.assertEqual(perf["win_rate"], 100.0)


class FrameWinRate(TestCase):
    def test_a_position_with_1566_sell_rows_is_one_position(self):
        """Coin MA 5m of the 11-30 ledger: 99 closed positions, 1,726 SELL rows (position 50 alone has 1,566), 43 winning positions."""
        import android_runtime_v078 as ar
        positions = [{"id": i, "tf": "5m", "status": "CLOSED"} for i in range(1, 100)]
        positions += [{"id": 200, "tf": "30m", "status": "CLOSED"}, {"id": 201, "tf": "30m", "status": "OPEN"}]
        rows = []
        for i in range(1, 100):
            if i == 50:
                rows += [{"position_id": 50, "side": "SELL", "net_pnl": 95} for _ in range(1566)]
            else:
                rows.append({"position_id": i, "side": "SELL", "net_pnl": 10 if i <= 42 else -10})
        rows.append({"position_id": 200, "side": "SELL", "net_pnl": -5})
        rows.append({"position_id": 201, "side": "SELL", "net_pnl": 99})   # open position: not a closed result
        rate5 = ar._frame_win_rate(positions, rows, "5m")
        self.assertEqual(rate5, round(43 * 100.0 / 99, 2))     # 43.43 %, not 110 / 1726 = 6.4 %
        self.assertEqual(ar._frame_win_rate(positions, rows, "30m"), 0.0)
        self.assertIsNone(ar._frame_win_rate(positions, rows, "60m"))


if __name__ == "__main__":
    main()
