#!/usr/bin/env python3
"""1.3.0 (#256, owner 2026-12-05 "1, 3번 기록 해야해"): (1) the MarketTrend BUY record keeps the bid (and its size) of the quote it bought with - was NULL / BID_NOT_PASSED_TO_THE_BUY_PATH;
(3) every coin BUY gets a 15-level order-book DEPTH snapshot (both sides, sizes) in its own file - record only, background thread, never raises."""
import datetime as dt
import json
import sqlite3
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

import fill_depth_v130 as D
import fill_quote_v092 as FQ
from market_trend_v043 import KST
from market_trend_wallet_v054 import TrendWalletV054
import test_v054_wallet as W

PY = Path(D.__file__).parent

BOOK = {"market": "KRW-BTC", "timestamp": int(time.time() * 1000) - 400, "orderbook_units": [
    {"ask_price": 10000 + 10 * i, "bid_price": 9990 - 10 * i, "ask_size": 1.0 + i, "bid_size": 2.0 + i} for i in range(15)]}


def root_with_wallet():
    tmp = tempfile.TemporaryDirectory()
    rt = W.RT(tmp.name)
    return tmp, rt, TrendWalletV054(rt)


def quote_row(root, strategy="trend"):
    cx = sqlite3.connect(str(Path(root) / "coin" / "trend" / "market_trend_wallet_v054.sqlite3"))
    cx.row_factory = sqlite3.Row
    try:
        return [dict(r) for r in cx.execute("select * from fill_quote_v092 where strategy=?", (strategy,))]
    finally:
        cx.close()


class TrendBid(unittest.TestCase):
    def setUp(self):
        self.tmp, self.rt, self.w = root_with_wallet()
        self.addCleanup(self.tmp.cleanup)
        self.at = dt.datetime(2026, 12, 5, 10, 4, 48, tzinfo=KST)
        import listing_fixture
        listing_fixture.listed_long_ago("KRW-BTC")                                  # 1.2.7: a coin buy needs a known listing age
        mock.patch.object(D, "record_async", lambda *a, **k: None).start()          # the depth thread is tested below
        self.addCleanup(mock.patch.stopall)

    def buy(self, quote):
        if quote is not None:
            FQ.set_quote(quote)
        return self.w.buy("coin", "30m", "KRW-BTC", "BTC", 10000, 20, self.at, "2026-12-05T10:30:00+09:00", 28.5)

    def test_the_bid_of_the_quote_is_recorded(self):
        pos, status = self.buy({"ask": 10000.0, "bid": 9990.0, "ask_size": 20.0, "bid_size": 7.5})
        self.assertEqual(status, "BOUGHT")
        row = quote_row(self.rt.root)[0]
        self.assertEqual((row["bid"], row["ask"], row["bid_qty"], row["ask_qty"]), (9990.0, 10000.0, 7.5, 20.0))
        self.assertAlmostEqual(row["spread_pct"], 100 * 10 / 9995, places=4)
        self.assertEqual(row["source"], "TREND_QUOTE_AT_FILL")
        self.assertEqual(row["note"], "")

    def test_without_a_quote_it_is_as_before(self):
        self.buy(None)
        row = quote_row(self.rt.root)[0]
        self.assertIsNone(row["bid"])
        self.assertEqual(row["note"], "BID_NOT_PASSED_TO_THE_BUY_PATH")
        self.assertEqual(row["source"], "TREND_ASK_AT_FILL")

    def test_a_quote_of_another_ask_is_not_used(self):
        self.buy({"ask": 10500.0, "bid": 10490.0, "ask_size": 20.0, "bid_size": 7.5})
        self.assertIsNone(quote_row(self.rt.root)[0]["bid"])

    def test_an_old_quote_is_dropped(self):
        FQ.set_quote({"ask": 10000.0, "bid": 9990.0})
        held = FQ._CTX.quote
        FQ._CTX.quote = (held[0], held[1] - 31.0)
        self.assertIsNone(FQ.take_quote())
        FQ.set_quote({"ask": 1.0})
        self.assertEqual(FQ.take_quote(), {"ask": 1.0})
        self.assertIsNone(FQ.take_quote())                                                 # read once

    def test_the_three_trend_callers_hand_over_their_quote(self):
        for name, needle in (("market_trend_runtime_v043.py", "set_quote(verified)"), ("market_trend_1118_runtime.py", "set_quote(fresh)"), ("market_trend_preplan_v099.py", "set_quote(dict(q")):
            self.assertIn(needle, (PY / name).read_text(encoding="utf-8"), name)


class Depth(unittest.TestCase):
    def test_summary_of_one_book(self):
        got = D.summarize(BOOK)
        best_bid, best_ask, spread, b5, a5, b15, a15, bl, al, stamp = got
        self.assertEqual((best_bid, best_ask), (9990.0, 10000.0))
        self.assertAlmostEqual(spread, 100 * 10 / 9995, places=4)
        self.assertAlmostEqual(a5, sum((10000 + 10 * i) * (1.0 + i) for i in range(5)))
        self.assertAlmostEqual(b15, sum((9990 - 10 * i) * (2.0 + i) for i in range(15)))
        self.assertEqual(len(json.loads(bl)), 15)
        self.assertEqual(json.loads(al)[0], [10000.0, 1.0])
        self.assertIsNone(D.summarize({"orderbook_units": []}))
        self.assertIsNone(D.summarize(None))

    def test_the_snapshot_is_written_in_its_own_file(self):
        with tempfile.TemporaryDirectory() as root:
            th = D.record_async(root, "trend", 7, "KRW-BTC", "30m", "2026-12-05T10:04:48+09:00", fetch=lambda url: [BOOK])
            th.join(5)
            cx = sqlite3.connect(str(Path(root) / "coin" / D.FILE)); cx.row_factory = sqlite3.Row
            row = dict(cx.execute("select * from fill_depth_v130").fetchone()); cx.close()
            self.assertEqual((row["strategy"], row["position_id"], row["side"], row["market"], row["frame"]), ("trend", 7, "BUY", "KRW-BTC", "30m"))
            self.assertEqual((row["best_bid"], row["best_ask"], row["note"]), (9990.0, 10000.0, ""))
            self.assertGreater(row["bid15_value"], row["bid5_value"])
            self.assertGreaterEqual(row["snap_age_ms"], 300)
            self.assertEqual(len(json.loads(row["ask_levels"])), 15)
            self.assertEqual(row["source"], "UPBIT_REST_ORDERBOOK_AFTER_FILL")

    def test_a_failed_read_leaves_a_visible_note_and_does_not_raise(self):
        with tempfile.TemporaryDirectory() as root:
            def down(url):
                raise OSError("network down")
            D.record_async(root, "ma", 3, "KRW-ETH", "5m", "2026-12-05T10:00:00+09:00", fetch=down).join(5)
            cx = sqlite3.connect(str(Path(root) / "coin" / D.FILE)); cx.row_factory = sqlite3.Row
            row = dict(cx.execute("select * from fill_depth_v130").fetchone()); cx.close()
            self.assertEqual(row["note"], "REST_FAILED:OSError")
            self.assertIsNone(row["best_bid"])

    def test_it_returns_at_once_even_when_the_read_is_slow(self):
        with tempfile.TemporaryDirectory() as root:
            t0 = time.monotonic()
            th = D.record_async(root, "ma", 9, "KRW-XRP", "5m", "2026-12-05T10:00:00+09:00", fetch=lambda url: (time.sleep(1.0), [BOOK])[1])
            self.assertLess(time.monotonic() - t0, 0.3)
            th.join(5)

    def test_the_same_fill_is_written_once(self):
        with tempfile.TemporaryDirectory() as root:
            for _ in range(2):
                D.record_async(root, "ma", 3, "KRW-ETH", "5m", "2026-12-05T10:00:00+09:00", fetch=lambda url: [BOOK]).join(5)
            cx = sqlite3.connect(str(Path(root) / "coin" / D.FILE))
            self.assertEqual(cx.execute("select count(*) from fill_depth_v130").fetchone()[0], 1)
            cx.close()

    def test_nothing_in_the_module_can_place_an_order(self):
        src = (PY / "fill_depth_v130.py").read_text(encoding="utf-8")
        for bad in ("broker", "fok(", "place_order", "/v1/orders", "access_key", "Authorization"):
            self.assertNotIn(bad, src)

    def test_root_of_a_coin_ledger(self):
        self.assertEqual(D.root_of_ledger("/data/ARTITRADE/coin/ma_epoch_v067/upbit_paper.sqlite3"), Path("/data/ARTITRADE"))


class Wiring(unittest.TestCase):
    def test_every_coin_buy_record_starts_the_depth_read_after_its_quote(self):
        for name, needle in (("reference_1118_runtime.py", 'depth.record_async(depth.root_of_ledger(self.path),"reference",p["id"]'),
                             ("ma_v067_coin_runtime.py", "depth.record_async(depth.root_of_ledger(self.path),'ma',pos['id']"),
                             ("market_trend_wallet_v054.py", "depth.record_async(self.root,'trend',pos.position_id,symbol,frame,stamp)")):
            src = (PY / name).read_text(encoding="utf-8")
            self.assertIn(needle, src, name)
            self.assertLess(src.index("fq.record_buy("), src.index(needle), name)


if __name__ == "__main__":
    unittest.main()


class ExportIncludesIt(unittest.TestCase):
    def test_the_research_bundle_picks_the_depth_file_up(self):
        import android_ledger_backup as B
        with tempfile.TemporaryDirectory() as root:
            (Path(root) / "coin").mkdir()
            f = Path(root) / "coin" / D.FILE
            f.write_bytes(b"x")
            self.assertTrue(B._candidate(Path(root), f))
