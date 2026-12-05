#!/usr/bin/env python3
"""1.2.7 (#253, owner 2026-12-05 "내가 상장 3개월 미만 종목 사지 말라했잖아"): no NEW coin entry of a symbol listed less than 3 months ago, in EVERY
coin strategy (MA had it since 0.4.3; MarketTrend bought KRW-MEME2 at 12-05 02:00, three days after its listing on 12-02 20:00, and the reference bar had no
check either). Also the Bybit virtual shorts (perpetuals launched less than 90 days ago are left out of the scanned universe)."""
import datetime as dt
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

import at_market_score_gate_v107 as gate
import buy_record_v0430 as record
import bybit_public_v108 as B
import market_regime_v0290 as regime
import market_score_size_v0200 as size
import short_shadow_v108 as S
import test_v1080_short_shadow as T

UTC = dt.timezone.utc
NOW = dt.datetime(2026, 12, 4, 17, 0, tzinfo=UTC)          # 12-05 02:00 KST, the MEME2 buy


def days_from(first, now=NOW):
    n = (now - first).days + 1
    return [{"candle_date_time_utc": (first + dt.timedelta(days=i)).replace(tzinfo=None).isoformat(timespec="seconds"), "trade_price": 1} for i in range(n)]


class Base(unittest.TestCase):
    def setUp(self):
        record._LISTING.clear()
        record._FAIL.clear()
        self.addCleanup(record._LISTING.clear)
        self.addCleanup(record._FAIL.clear)


class MemeTwo(Base):
    def test_the_meme2_buy_is_blocked(self):
        listed = dt.datetime(2026, 12, 2, 11, 0, tzinfo=UTC)          # first candle 12-02 20:00 KST
        with mock.patch.object(record, "_fetch", return_value=days_from(listed.replace(hour=0))):
            self.assertIn("COIN_LISTED_UNDER_3_MONTHS_V0430:KRW-MEME2", record.coin_listing_block("KRW-MEME2", NOW))


class MarketTrendAndMa(Base):
    def decision(self, symbol):
        return regime.ma_trend_decision("/nonexistent", "coin", score=5.0, score_known=True, symbol=symbol, frame="30m", closes=[1.0] * 10, now=NOW)

    def test_young_symbol_blocked(self):
        with mock.patch.object(record, "_fetch", return_value=days_from(NOW - dt.timedelta(days=30))):
            self.assertIn("COIN_LISTED_UNDER_3_MONTHS_V0430", self.decision("KRW-NEW")["block"])

    def test_old_symbol_not_blocked(self):
        record._LISTING["KRW-OLD"] = ("20261204", 365)
        self.assertIsNone(self.decision("KRW-OLD")["block"])

    def test_unknown_age_blocks(self):
        with mock.patch.object(record, "_fetch", side_effect=OSError("down")):
            self.assertIn("COIN_LISTING_AGE_UNVERIFIED_V0430", self.decision("KRW-UNK")["block"])

    def test_score_block_still_wins(self):
        mock.patch.object(gate, "ENTRY_SCORE_GATES", True).start(); self.addCleanup(mock.patch.stopall)   # 1.2.8: score gates only behind their switch
        record._LISTING["KRW-OLD"] = ("20261204", 365)
        d = regime.ma_trend_decision("/nonexistent", "coin", score=45.0, score_known=True, symbol="KRW-OLD", frame="30m", closes=[1.0] * 10, now=NOW)
        self.assertIn("COIN_SCORE_AT_OR_ABOVE_40", d["block"])

    def test_stock_is_not_touched(self):
        with mock.patch.object(record, "coin_listing_block", side_effect=AssertionError("must not be asked for stock")):
            regime.ma_trend_decision("/nonexistent", "stock", score=5.0, score_known=True, symbol="005930", frame="30m", closes=[1.0] * 10, now=NOW)

    def test_the_market_trend_wallet_uses_this_decision(self):
        src = Path(regime.__file__).with_name("market_trend_wallet_v054.py").read_text(encoding="utf-8")
        self.assertIn("decision=size.decision(self.root,market,symbol,frame)", src)
        self.assertIn("if block:return None,block", src)


class ReferenceBar(Base):
    def allowed(self, symbol):
        with mock.patch.object(gate, "score_evidence", return_value={"negative": False, "positive": True, "score": 12.0, "basis": "SIGNED_MARKET_SCORE_V033"}):
            return gate.buy_allowed("/x", "coin", symbol, "5m")

    def test_young_symbol_refused(self):
        with mock.patch.object(record, "_fetch", return_value=days_from(NOW - dt.timedelta(days=3))):
            self.assertFalse(self.allowed("KRW-NEW"))

    def test_old_symbol_allowed(self):
        record._LISTING["KRW-OLD"] = ("20261204", 365)
        self.assertTrue(self.allowed("KRW-OLD"))


class BybitUniverse(unittest.TestCase):
    def make(self, launches):
        class Api(T.Api):
            def fetch_tickers(self):
                rows = []
                for sym, turn in (("OLDUSDT", "2000000"), ("NEWUSDT", "3000000")):
                    rows += B.parse_tickers({"result": {"list": [{"symbol": sym, "lastPrice": "1", "bid1Price": "0.99", "ask1Price": "1.01", "turnover24h": turn, "price24hPcnt": "0"}]}})
                return rows

            def fetch_launch_times(self):
                if isinstance(launches, Exception):
                    raise launches
                return launches

        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        return S.Shadow(tmp.name, Api(NOW))

    def test_a_perpetual_launched_10_days_ago_is_not_scanned(self):
        now_ms = time.time() * 1000
        sh = self.make({"OLDUSDT": int(now_ms - 400 * 86400000), "NEWUSDT": int(now_ms - 10 * 86400000)})
        sh.refresh_universe(time.monotonic())
        self.assertEqual([u["symbol"] for u in sh.universe], ["OLDUSDT"])
        self.assertEqual(sh.status["listing_filter"], "OK")

    def test_launch_times_unreadable_and_never_known_no_filter_but_flagged(self):
        sh = self.make(B.BybitError("HTTP 403"))
        sh.refresh_universe(time.monotonic())
        self.assertEqual(sorted(u["symbol"] for u in sh.universe), ["NEWUSDT", "OLDUSDT"])
        self.assertEqual(sh.status["listing_filter"], "UNVERIFIED")

    def test_parser(self):
        got = B.parse_launch_times({"result": {"list": [{"symbol": "AUSDT", "launchTime": "1700000000000"}, {"symbol": "BUSDT"}, {"bad": 1}]}})
        self.assertEqual(got, {"AUSDT": 1700000000000, "BUSDT": 0})


if __name__ == "__main__":
    unittest.main()
