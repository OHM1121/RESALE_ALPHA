"""0.9.2 (#213): the best bid / ask a PAPER BUY saw is stored with the BUY (record only).

Study 2026-11-30: 23 of 33 stock AT entries returned to their entry price within 10 minutes; whether they were bought into a wide spread could not be answered because the fill kept no quote."""
from __future__ import annotations

import datetime as dt
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import at_market_score_gate_v107 as gate
import fill_quote_v092 as fq
import market_research_v033 as mr
import reference_1118_runtime as ref
from d_storage import DStore, KST
from d_v19_portfolio import Book, D19PaperEngine

gate.install()
ref.install()

WHEN = dt.datetime(2026, 11, 18, 13, 28, 5, tzinfo=KST)
CODE = "990013"


class Metrics(unittest.TestCase):
    def test_spread_and_distance_from_the_mid(self):
        spread, pct, mid, vs = fq.metrics(2590, 2600, 2600)
        self.assertEqual((spread, mid), (10, 2595.0))
        self.assertAlmostEqual(pct, 10 / 2595 * 100)
        self.assertAlmostEqual(vs, (2600 / 2595 - 1) * 100)

    def test_a_crossed_or_missing_quote_has_no_metrics(self):
        self.assertEqual(fq.metrics(2610, 2600, 2600), (None, None, None, None))
        self.assertEqual(fq.metrics(None, 2600, 2600), (None, None, None, None))
        self.assertEqual(fq.metrics(0, 2600, 2600), (None, None, None, None))

    def test_record_never_raises_and_a_missing_side_is_explained(self):
        con = sqlite3.connect(":memory:")
        self.assertTrue(fq.record_buy(con, "coin", 7, "KRW-X", "trend", "30m", "2026-11-30T10:00:00+09:00", 100.0, 5.0, ask=100.0, ask_qty=9.0, source="T"))
        row = con.execute("SELECT bid,ask,spread,note FROM fill_quote_v092").fetchone()
        self.assertEqual((row[0], row[1], row[2], row[3]), (None, 100.0, None, "BID_NOT_PASSED_TO_THE_BUY_PATH"))
        con.close()
        self.assertFalse(fq.record_buy(con, "coin", 7, "KRW-X", "trend", "30m", "x", 1, 1))        # closed connection: False, no exception

    def test_the_same_buy_is_not_recorded_twice(self):
        con = sqlite3.connect(":memory:")
        for _ in range(3):
            fq.record_buy(con, "coin", 7, "KRW-X", "ma", "5m", "2026-11-30T10:00:00+09:00", 100.0, 5.0, bid=99.0, ask=100.0)
        self.assertEqual(con.execute("SELECT COUNT(*) FROM fill_quote_v092").fetchone()[0], 1)


class Readers(unittest.TestCase):
    def test_coin_book_dict(self):
        out = fq.from_coin_book({"ask": "101", "bid": "100", "ask_size": "3", "bid_size": "4", "timestamp": 1_000_000}, now_ms=1_000_250)
        self.assertEqual((out["ask"], out["bid"], out["ask_qty"], out["bid_qty"], out["book_age_ms"]), ("101", "100", "3", "4", 250.0))
        self.assertEqual(fq.from_coin_book(None), {})

    def test_stock_book_holds_the_venue_quote(self):
        book = Book()
        book._items[(CODE, "KRX")] = (2600, 2590, 4000, WHEN - dt.timedelta(seconds=1.5))
        book._bid_depth[(CODE, "KRX")] = (2590, 1800, WHEN - dt.timedelta(seconds=1.5))
        out = fq.from_stock_book(book, CODE, "KRX", WHEN)
        self.assertEqual((out["ask"], out["bid"], out["ask_qty"], out["bid_qty"]), (2600, 2590, 4000, 1800))
        self.assertAlmostEqual(out["book_age_ms"], 1500.0)
        self.assertEqual(fq.from_stock_book(book, "000000", "KRX", WHEN), {})
        self.assertEqual(fq.from_stock_book(object(), CODE, "KRX", WHEN), {})


class _FakeMarketPublisher:
    def snapshot(self):
        return {"stock": {"score": 24, "stale": False, "market_open": True, "source": "TEST_SIGNED_SCORE_V033"}}


class StockAtBuy(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="fill-quote-0920-")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "ARTITRADE_PHONE_MAIN_V070"
        self.store = DStore(self.root / "stock")
        self.engine = D19PaperEngine(self.store)
        self.engine.book = Book()
        self.engine.book._items[(CODE, "KRX")] = (2600, 2590, 10000, WHEN - dt.timedelta(seconds=0.4))
        self.engine.book._bid_depth[(CODE, "KRX")] = (2590, 3300, WHEN - dt.timedelta(seconds=0.4))
        with self.store.lock, self.store.connect() as c:
            c.execute("""INSERT INTO bars(code,market,frame,ts,open,high,low,close,volume,source) VALUES(?,?,?,?,?,?,?,?,?,?)""",
                      (CODE, "KOSDAQ", "30m", "20261117133000", 2600, 3200, 2500, 2800, 15000, "SYNTHETIC_KRX_0B_COMPLETED"))
            c.execute("""INSERT INTO signals(event_key,ts,tf,code,name,market,ref_ts,buy_price,target,score,features,decision) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)""",
                      ("SIM_0920", "20261117140000", "30m", CODE, "REGRESSION_0920", "KOSDAQ", "20261117133000", 2500, 2800, 69., '{"ranking_engine":"AT_DIVERSE_1_1_ACTIVE"}', "PENDING"))
            signal_id = c.execute("SELECT last_insert_rowid()").fetchone()[0]
            c.execute("""INSERT INTO v19_orders(signal_id,code,tf,venue,score,limit_won,since_ts,status) VALUES(?,?,?,?,?,?,?,?)""",
                      (signal_id, CODE, "30m", "KRX", 69., 2600, "20261117140000", "PENDING"))

    def buy(self):
        with patch.dict(mr._WORKERS, {str(self.root.resolve()): _FakeMarketPublisher()}, clear=True), patch("d_v19_portfolio.live_session", return_value=True):
            with self.store.lock, self.store.connect() as c:
                row = c.execute("SELECT * FROM v19_orders WHERE status='PENDING'").fetchone()
                return self.engine._buy_limit_depth(c, row, WHEN, "KRX", 2600, 1000)

    def test_the_book_the_fill_saw_is_kept_with_the_position(self):
        result = self.buy()
        self.assertTrue(result[0], result)
        with self.store.connect() as c:
            row = c.execute("SELECT * FROM fill_quote_v092").fetchone()
            position = c.execute("SELECT id,entry_price,entry_qty FROM positions").fetchone()
        self.assertEqual(row["position_id"], position["id"])
        self.assertEqual((row["market"], row["strategy"], row["frame"], row["venue"], row["side"]), ("stock", "at", "30m", "KRX", "BUY"))
        self.assertEqual((row["bid"], row["ask"], row["bid_qty"], row["ask_qty"]), (2590, 2600, 3300, 10000))
        self.assertAlmostEqual(row["spread_pct"], 10 / 2595 * 100)
        self.assertAlmostEqual(row["book_age_ms"], 400.0)
        self.assertEqual(row["fill_price"], position["entry_price"])
        self.assertEqual(row["source"], "D19_0D_BOOK_AT_FILL")

    def test_the_fill_itself_is_exactly_what_it_was_without_the_record(self):
        with patch("fill_quote_v092.record_buy", side_effect=RuntimeError("boom")):
            result = self.buy()
        self.assertTrue(result[0], result)                                   # a failing recorder cannot touch the BUY
        with self.store.connect() as c:
            self.assertEqual(c.execute("SELECT COUNT(*) FROM positions").fetchone()[0], 1)
            self.assertEqual(c.execute("SELECT COUNT(*) FROM executions").fetchone()[0], 1)
            self.assertEqual(c.execute("SELECT COUNT(*) FROM nl1118_reference_positions").fetchone()[0], 1)

    def test_the_new_table_is_not_an_execution_table_for_the_anti_rollback_guard(self):
        import ledger_rollback_guard_v002 as guard
        self.assertNotIn(fq.TABLE.lower(), guard.EXECUTION_TABLES)


if __name__ == "__main__":
    unittest.main()


class ScoreFreshnessAtTheBuy(unittest.TestCase):
    """0.9.2: the score the BUY used is stored with its age and session (evening NXT entries of 11-23..11-27 carried a 15:28 value the study could not tell from a current one)."""

    def test_age_stale_flag_and_session_are_kept(self):
        snap = {"score": 76.5, "basis": "LAST_KNOWN_SCORE_STALE_AT_BUY", "stale": True, "asof": 1_000_000.0}
        with patch("buy_record_v0430.score_snapshot", return_value=snap), patch("krx_session_v041.is_regular_open", return_value=False), \
                patch("krx_session_v041.after_hours_status", return_value=(True, "시간외")):
            info = fq.score_info("stock", now=1_000_000.0 + 16_029)
        self.assertEqual((info["score"], info["stale"], info["session"]), (76.5, True, "AFTER_HOURS"))
        self.assertAlmostEqual(info["age_s"], 16_029.0)
        con = sqlite3.connect(":memory:")
        fq.record_buy(con, "stock", 5, "000000", "at", "60m", "20261124160001", 85800.0, 3.0, bid=85700, ask=85800, score=info)
        row = con.execute("SELECT market_score,score_basis,score_stale,score_age_s,score_session FROM fill_quote_v092").fetchone()
        self.assertEqual((row[0], row[1], row[2], row[4]), (76.5, "LAST_KNOWN_SCORE_STALE_AT_BUY", 1, "AFTER_HOURS"))
        self.assertAlmostEqual(row[3], 16_029.0)

    def test_coin_is_always_24h(self):
        with patch("buy_record_v0430.score_snapshot", return_value={"score": -3.0, "basis": "SIGNED_MARKET_SCORE_V033", "stale": False, "asof": 5.0}):
            info = fq.score_info("coin", now=65.0)
        self.assertEqual((info["session"], info["stale"], info["age_s"]), ("24H", False, 60.0))

    def test_an_unavailable_score_is_stored_as_unknown_not_as_zero(self):
        with patch("buy_record_v0430.score_snapshot", side_effect=RuntimeError("no runtime")):
            info = fq.score_info("stock")
        self.assertIsNone(info["score"])
        self.assertIsNone(info["stale"])


class AfterHoursGapIsVisible(unittest.TestCase):
    def worker(self):
        cls = [v for k, v in vars(mr).items() if isinstance(v, type) and hasattr(v, "_after_hours_display")][0]
        return object.__new__(cls)

    class _Ledger:
        def __init__(self, score):
            self.score = score

        def score_at(self, market, stamp, max_age_seconds=0):
            return self.score

    def test_no_recent_score_inside_the_window_says_so(self):
        w = self.worker()
        w._after_hours_status = "시간외 점수 미수신: 일부 지표 미수신"
        with patch("krx_session_v041.after_hours_status", return_value=(True, "시간외")):
            out = w._after_hours_display(self._Ledger(None), {"score": None, "status": "휴장"}, now=time_now())
        self.assertTrue(out["after_hours_gap"])
        self.assertIsNone(out["score"])
        self.assertTrue(out["stale"])
        self.assertIn("미수신", out["status"])

    def test_a_recent_score_is_published_as_before(self):
        w = self.worker()
        with patch("krx_session_v041.after_hours_status", return_value=(True, "시간외")):
            out = w._after_hours_display(self._Ledger(12.5), {"score": None}, now=time_now())
        self.assertEqual(out["score"], 12.5)
        self.assertFalse(out["stale"])
        self.assertNotIn("after_hours_gap", out)

    def test_outside_the_window_nothing_changes(self):
        w = self.worker()
        snap = {"score": None, "status": "휴장"}
        with patch("krx_session_v041.after_hours_status", return_value=(False, "시간외 아님")):
            self.assertEqual(w._after_hours_display(self._Ledger(None), snap, now=time_now()), snap)


def time_now():
    import time
    return time.time()
