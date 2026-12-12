"""1.5.9: the record-only market-low log (bottom_record_v159): pure features, store, one loop pass, failure isolation."""
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app" / "src" / "main" / "python"))
import bottom_record_v159 as B  # noqa: E402


def _days(n, start=500.0, step=-1.0, vol=10.0):
    out = []
    for i in range(n):
        c = start + step * i
        out.append((1000 + i, c, c * 1.01, c * 0.99, c, vol, vol * c))
    return out


class Fake:
    def __init__(self, fail=()):
        self.fail = set(fail)
        self.price = 100_000_000.0

    def _chk(self, name):
        if name in self.fail:
            raise B.FetchError(name)

    def upbit_ticker(self, markets):
        self._chk("ticker")
        return {"KRW-BTC": {"trade_price": self.price, "signed_change_rate": -0.06, "acc_trade_price_24h": 5e11,
                            "highest_52_week_price": 160e6, "lowest_52_week_price": 90e6},
                "KRW-USDT": {"trade_price": 1400.0}}

    def upbit_book(self, market):
        self._chk("book")
        return {"orderbook_units": [{"bid_price": 99.0, "ask_price": 100.0, "bid_size": 3.0, "ask_size": 1.0},
                                    {"bid_price": 98.0, "ask_price": 101.0, "bid_size": 2.0, "ask_size": 2.0}]}

    def upbit_ticks(self, market, count=200):
        self._chk("ticks")
        return [{"trade_volume": 1.0, "ask_bid": "BID"}, {"trade_volume": 3.0, "ask_bid": "ASK"}]

    def bybit(self, path, params):
        self._chk("bybit")
        if "tickers" in path:
            return {"result": {"list": [{"lastPrice": "70000", "markPrice": "70001", "indexPrice": "70002", "fundingRate": "-0.0002",
                                         "openInterestValue": "9e9", "turnover24h": "1e10", "price24hPcnt": "-0.05"}]}}
        if "open-interest" in path:
            return {"result": {"list": [{"openInterest": str(100 - i)} for i in range(25)]}}
        return {"result": {"list": [{"buyRatio": "0.4", "sellRatio": "0.6"}]}}

    def fng(self):
        self._chk("fng")
        return {"data": [{"value": "12", "value_classification": "Extreme Fear"}]}

    def upbit_days(self, market, count=200):
        return []

    def universe(self, n=60):
        return []


class Pure(unittest.TestCase):
    def test_book_depth_and_trade_flow(self):
        d = B.book_depth(Fake().upbit_book("x"))
        self.assertAlmostEqual(d["depth_ratio_all"], 1.6667, places=3)
        self.assertEqual(B.trade_flow(Fake().upbit_ticks("x"))["taker_buy_share"], 0.25)
        self.assertEqual(B.book_depth({}), {})

    def test_daily_features_and_breadth(self):
        rows = _days(210)
        f = B.daily_features(rows)
        self.assertLess(f["ret_5d"], 0)
        self.assertIn("vs_ma200", f)
        self.assertGreater(f["overhead_volume_share_90d"], 0.98)             # a steady fall: every earlier price is above the close
        br = B.breadth({"A": rows, "B": _days(210, step=1.0)})
        self.assertEqual(br["coins"], 2)
        self.assertEqual(br["share_at_90d_low"], 0.5)
        self.assertEqual(B.daily_features(_days(5)), {})

    def test_kimchi_fng_ratio_fall(self):
        self.assertAlmostEqual(B.kimchi(100.0, 10.0, 10.0), 0.0)
        self.assertIsNone(B.kimchi(None, 10.0, 10.0))
        self.assertEqual(B.parse_fng({"data": [{"value": "12", "value_classification": "Extreme Fear"}]})["fng"], 12)
        self.assertEqual(B.parse_fng({}), {})
        self.assertAlmostEqual(B.parse_ls_ratio(Fake().bybit("/account-ratio", {}))["ls_ratio"], 0.6667, places=3)
        self.assertTrue(B.fast_fall([(0, 100.0)], 97.0, 3600, None))
        self.assertFalse(B.fast_fall([(0, 100.0)], 99.0, 3600, -0.01))
        self.assertTrue(B.fast_fall([], 99.0, 3600, -0.06))


class Loop(unittest.TestCase):
    def test_snapshot_fields_and_failure_isolation(self):
        snap = B.take_snapshot(Fake())
        self.assertEqual(snap["fng"], 12)
        self.assertAlmostEqual(snap["ls_ratio"], 0.6667, places=3)
        self.assertEqual(snap["funding"], -0.0002)
        self.assertIsNotNone(snap["kimchi_pct"])
        bad = B.take_snapshot(Fake(fail=("book", "bybit", "fng")))
        self.assertEqual(sorted(bad["errors"]), ["book:FetchError", "bybit_oi:FetchError", "bybit_ratio:FetchError",
                                                 "bybit_ticker:FetchError", "fng:FetchError"])
        self.assertIsNotNone(bad["btc_krw"])                                # the other fields stay

    def test_step_writes_hourly_event_daily_once(self):
        with tempfile.TemporaryDirectory() as td:
            store = B.Store(td)
            src = Fake()
            state = {}
            t0 = 1_800_000_000 - (1_800_000_000 % 86400) + 3 * 3600        # 03:00 UTC, past the daily delay
            self.assertEqual(B.step(store, src, state, t0), ["hourly", "daily"])
            self.assertEqual(B.step(store, src, state, t0 + 60), [])      # the 24 h change is -6 % (fast fall) but the event cadence has not passed
            self.assertEqual(B.step(store, src, state, t0 + 700), ["event"])
            self.assertEqual(B.step(store, src, state, t0 + 760), [])
            self.assertEqual(store.count(), 3)
            self.assertEqual(B.step(store, src, state, t0 + 4500), ["hourly"])
            self.assertEqual(store.last_day(), t0 // 86400 - 1)
            store.close()

    def test_down_ticker_writes_nothing_and_does_not_raise(self):
        with tempfile.TemporaryDirectory() as td:
            store = B.Store(td)
            t0 = 1_800_000_000 - (1_800_000_000 % 86400) + 100          # before the daily delay
            self.assertEqual(B.step(store, Fake(fail=("ticker",)), {}, t0), [])
            store.close()


if __name__ == "__main__":
    unittest.main()
