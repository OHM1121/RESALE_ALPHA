"""0.9.4 (owner 2026-11-30): the stock reference-bar (AT) BUY is refused when ATR10 >= 10 %.

Study 2026-11-30: 16 of 34 AT positions had ATR10 >= 10 %: -48,338 KRW (-2.20 % each) vs -14,084 KRW (-0.58 %) below."""
from __future__ import annotations

import datetime as dt
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import at_atr_filter_v094 as atr
import at_market_score_gate_v107 as gate
import market_research_v033 as mr
import reference_1118_runtime as ref
from d_storage import DStore, KST
from d_v19_portfolio import Book, D19PaperEngine

gate.install()
ref.install()

WHEN = dt.datetime(2026, 11, 18, 13, 28, 5, tzinfo=KST)
CODE = "990014"


def day_bars(con, code, ranges, last_day=dt.date(2026, 11, 17), close=1000.0):
    """one daily bar per calendar day going back from last_day, high-low = range % of the close"""
    day = last_day
    for r in ranges:
        con.execute("INSERT INTO bars(code,market,frame,ts,open,high,low,close,volume,source) VALUES(?,?,?,?,?,?,?,?,?,?)",
                    (code, "KOSDAQ", "day", day.strftime("%Y%m%d") + "000000", close, close * (1 + r / 200), close * (1 - r / 200), close, 1000, "T"))
        day -= dt.timedelta(days=1)


class Atr10(unittest.TestCase):
    def setUp(self):
        self.c = sqlite3.connect(":memory:")
        self.c.execute("CREATE TABLE bars(code TEXT,market TEXT,frame TEXT,ts TEXT,open REAL,high REAL,low REAL,close REAL,volume REAL,source TEXT)")

    def test_mean_of_ten_ranges(self):
        day_bars(self.c, "A", [10.0] * 5 + [12.0] * 5)
        self.assertAlmostEqual(atr.atr10_pct(self.c, "A", WHEN), 11.0)

    def test_exactly_ten_percent_is_blocked_and_just_below_is_not(self):
        day_bars(self.c, "A", [10.0] * 10)
        self.assertTrue(atr.stock_check(self.c, "A", WHEN).startswith(atr.REASON))
        day_bars(self.c, "B", [9.9] * 10)
        self.assertIsNone(atr.stock_check(self.c, "B", WHEN))

    def test_todays_partial_bar_is_never_used(self):
        day_bars(self.c, "A", [2.0] * 10)
        day_bars(self.c, "A", [60.0], last_day=WHEN.date())            # a huge range today must not count
        self.assertAlmostEqual(atr.atr10_pct(self.c, "A", WHEN), 2.0)

    def test_fewer_than_ten_days_does_not_block_and_is_counted(self):
        day_bars(self.c, "A", [30.0] * 9)
        before = atr.UNVERIFIED_COUNT["stock"]
        self.assertIsNone(atr.stock_check(self.c, "A", WHEN))
        self.assertEqual(atr.UNVERIFIED_COUNT["stock"], before + 1)

    def test_a_broken_table_does_not_block(self):
        self.assertIsNone(atr.stock_check(sqlite3.connect(":memory:"), "A", WHEN))


class _Publisher:
    def snapshot(self):
        return {"stock": {"score": 24, "stale": False, "market_open": True, "source": "TEST_SIGNED_SCORE_V033"}}


class D19Buy(unittest.TestCase):
    def prepare(self, code, ranges):
        tmp = tempfile.TemporaryDirectory(prefix="atr-0940-")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "ARTITRADE_PHONE_MAIN_V070"
        self.store = DStore(self.root / "stock")
        self.engine = D19PaperEngine(self.store)
        self.engine.book = Book()
        self.engine.book._items[(code, "KRX")] = (2600, 2590, 10000, WHEN - dt.timedelta(seconds=0.4))
        with self.store.lock, self.store.connect() as c:
            c.execute("INSERT INTO bars(code,market,frame,ts,open,high,low,close,volume,source) VALUES(?,?,?,?,?,?,?,?,?,?)",
                      (code, "KOSDAQ", "30m", "20261117133000", 2600, 3200, 2500, 2800, 15000, "SYNTHETIC_KRX_0B_COMPLETED"))
            day_bars(c, code, ranges)
            c.execute("INSERT INTO signals(event_key,ts,tf,code,name,market,ref_ts,buy_price,target,score,features,decision) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                      ("SIM_0940" + code, "20261117140000", "30m", code, "REGRESSION_0940", "KOSDAQ", "20261117133000", 2500, 2800, 69., '{"ranking_engine":"AT_DIVERSE_1_1_ACTIVE"}', "PENDING"))
            sid = c.execute("SELECT last_insert_rowid()").fetchone()[0]
            c.execute("INSERT INTO v19_orders(signal_id,code,tf,venue,score,limit_won,since_ts,status) VALUES(?,?,?,?,?,?,?,?)",
                      (sid, code, "30m", "KRX", 69., 2600, "20261117140000", "PENDING"))

    def buy(self):
        with patch.dict(mr._WORKERS, {str(self.root.resolve()): _Publisher()}, clear=True), patch("d_v19_portfolio.live_session", return_value=True), \
                patch("at_atr_filter_v094.dt") as fake:
            fake.datetime.now.return_value = WHEN
            fake.timezone = dt.timezone
            fake.timedelta = dt.timedelta
            with self.store.lock, self.store.connect() as c:
                row = c.execute("SELECT * FROM v19_orders WHERE status='PENDING'").fetchone()
                return self.engine._buy_limit_depth(c, row, WHEN, "KRX", 2600, 1000)

    def positions(self):
        with self.store.connect() as c:
            return c.execute("SELECT COUNT(*) FROM positions").fetchone()[0]

    def test_atr_ten_or_more_creates_no_position(self):
        self.prepare(CODE, [12.0] * 10)
        ok, reason = self.buy()[:2]
        self.assertFalse(ok)
        self.assertIn(atr.REASON, reason)
        self.assertEqual(self.positions(), 0)

    def test_atr_below_ten_buys_as_before(self):
        self.prepare(CODE, [6.0] * 10)
        result = self.buy()
        self.assertTrue(result[0], result)
        self.assertEqual(self.positions(), 1)

    def test_unknown_history_buys_as_before(self):
        self.prepare(CODE, [30.0] * 5)
        self.assertTrue(self.buy()[0])


class Wiring(unittest.TestCase):
    def test_both_native_buy_paths_use_the_same_reason_function(self):
        src = (Path(__file__).resolve().parents[1] / "app/src/main/python/reference_1118_runtime.py").read_text(encoding="utf-8")
        self.assertIn("import at_atr_filter_v094 as atr", src)
        self.assertEqual(src.count("_surge_reason(c,"), 3)          # definition + D19 buy + legacy buy

    def test_coin_is_not_covered(self):
        src = (Path(__file__).resolve().parents[1] / "app/src/main/python/at_atr_filter_v094.py").read_text(encoding="utf-8")
        self.assertNotIn("coin_check", src)


if __name__ == "__main__":
    unittest.main()
