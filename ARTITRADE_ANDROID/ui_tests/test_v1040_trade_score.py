#!/usr/bin/env python3
"""1.0.4: market score at BUY and SELL on every trade row; stored once; old holding cohort discarded once."""
import datetime as dt
import sqlite3
import tempfile
import unittest
from pathlib import Path

import trade_score_v104 as T

KST = dt.timezone(dt.timedelta(hours=9))


def epoch(y, mo, d, h, mi, s=0):
    return dt.datetime(y, mo, d, h, mi, s, tzinfo=KST).timestamp()


class Base(unittest.TestCase):
    def setUp(self):
        T._CACHE.clear()
        T._SEEN.clear()
        T._PENDING.clear()
        T._STATE.update(stamped=0, stored=0, errors=0, purged=False, last_flush=0.0)
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        with sqlite3.connect(self.root / T.DB_NAME) as c:
            c.executescript("""CREATE TABLE score_events(market TEXT NOT NULL, ts INTEGER NOT NULL, score REAL NOT NULL, band TEXT NOT NULL, meta TEXT NOT NULL, PRIMARY KEY(market,ts));
                CREATE TABLE cohort_segments(id INTEGER PRIMARY KEY AUTOINCREMENT, market TEXT, band TEXT, start_ts INTEGER, end_ts INTEGER);
                CREATE TABLE cohort_positions(segment_id INTEGER, identity TEXT, start_return REAL, latest_return REAL, last_ts INTEGER);""")
            for ts, score in ((epoch(2026, 12, 3, 9, 0), -95.0), (epoch(2026, 12, 3, 9, 30), -20.0), (epoch(2026, 12, 3, 14, 0), 65.0)):
                c.execute("INSERT INTO score_events VALUES('stock',?,?,'x','{}')", (int(ts), score))
            c.execute("INSERT INTO score_events VALUES('coin',?,?,'x','{}')", (int(epoch(2026, 12, 3, 9, 0)), 10.0))
            c.execute("INSERT INTO cohort_segments(market,band,start_ts) VALUES('stock','0~19',1)")
            c.execute("INSERT INTO cohort_positions VALUES(1,'stock/at/30m/1',0,1,1)")


class Lookup(Base):
    def test_epoch_formats(self):
        e = epoch(2026, 12, 3, 9, 5, 7)
        self.assertEqual(T.to_epoch("20261203090507"), e)
        self.assertEqual(T.to_epoch("2026-12-03T09:05:07+09:00"), e)
        self.assertEqual(T.to_epoch("2026-12-03T09:05:07"), e)                 # naive = KST
        self.assertEqual(T.to_epoch(int(e * 1000)), int(e * 1000) / 1000.0)
        self.assertIsNone(T.to_epoch(""))
        self.assertIsNone(T.to_epoch("garbage"))

    def test_the_last_score_at_or_before_the_moment_and_never_a_stale_one(self):
        self.assertEqual(T.score_at(self.root, "stock", epoch(2026, 12, 3, 9, 10))[0], -95.0)
        self.assertEqual(T.score_at(self.root, "stock", epoch(2026, 12, 3, 9, 30))[0], -20.0)
        self.assertEqual(T.score_at(self.root, "stock", epoch(2026, 12, 3, 8, 0))[0], None)             # before the journal
        self.assertEqual(T.score_at(self.root, "stock", epoch(2026, 12, 3, 16, 0))[0], None)            # 2 h after the last entry: after-hours gap stays empty

    def test_a_trade_bought_at_minus_95_and_sold_at_plus_65_carries_both(self):
        row = {"side": "SELL", "code": "190510", "entry_at": "20261203091000", "ts": "20261203140500", "position_id": 7, "net_profit": 3000}
        T.stamp(self.root, row)
        self.assertEqual((row["buy_score"], row["sell_score"]), (-95.0, 65.0))
        self.assertEqual(row["buy_score_age_s"], 600)

    def test_coin_rows_use_the_coin_journal(self):
        row = {"side": "SELL", "code": "KRW-BTC", "entry_at": "2026-12-03T09:20:00+09:00", "at": "2026-12-03T09:40:00+09:00"}
        T.stamp(self.root, row)
        self.assertEqual((row["buy_score"], row["sell_score"]), (10.0, 10.0))

    def test_a_buy_row_gets_its_own_buy_score_and_no_sell_score(self):
        row = {"side": "BUY", "code": "005930", "ts": "20261203095000"}
        T.stamp(self.root, row)
        self.assertEqual(row["buy_score"], -20.0)
        self.assertNotIn("sell_score", row)

    def test_values_already_on_the_row_are_never_overwritten_and_bad_rows_never_raise(self):
        row = {"side": "SELL", "code": "005930", "entry_at": "20261203091000", "ts": "20261203140500", "buy_score": 1.5}
        T.stamp(self.root, row)
        self.assertEqual(row["buy_score"], 1.5)
        T.stamp(self.root, None)
        T.stamp(None, {"side": "SELL"})
        T.stamp(self.root / "missing", {"side": "SELL", "code": "005930", "ts": "20261203140500"})


class Positions(Base):
    def test_a_holding_card_gets_the_score_of_its_buy_moment(self):
        stock = {"code": "190510", "entry_ts": "20261203091000"}
        coin = {"market": "KRW-ETH", "entry_at": "2026-12-03T09:20:00+09:00"}
        T.stamp_position(self.root, stock)
        T.stamp_position(self.root, coin)
        self.assertEqual((stock["buy_score"], coin["buy_score"]), (-95.0, 10.0))
        T.stamp_position(self.root, {"code": "190510"})
        T.stamp_position(None, stock)


class Store(Base):
    def test_rows_are_stored_once_and_the_old_cohort_is_discarded_once(self):
        row = {"side": "SELL", "code": "190510", "tf": "60m", "entry_at": "20261203091000", "ts": "20261203140500", "position_id": 7, "net_profit": 3000, "price": 18880, "qty": 5}
        T.stamp(self.root, row)
        T.stamp(self.root, dict(row))                                           # the same row on the next screen refresh
        self.assertEqual(T.flush(self.root, every=0.0, now=100.0), 1)
        self.assertEqual(T.flush(self.root, every=0.0, now=200.0), 0)
        T.stamp(self.root, dict(row))
        self.assertEqual(T.flush(self.root, every=0.0, now=300.0), 0)           # already stored
        with sqlite3.connect(self.root / T.DB_NAME) as c:
            self.assertEqual(c.execute("SELECT buy_score,sell_score,net_profit FROM trade_scores_v104").fetchall(), [(-95.0, 65.0, 3000.0)])
            self.assertEqual(c.execute("SELECT COUNT(*) FROM cohort_positions").fetchone()[0], 0)
            self.assertEqual(c.execute("SELECT COUNT(*) FROM cohort_segments").fetchone()[0], 0)
            self.assertEqual(c.execute("SELECT COUNT(*) FROM score_events").fetchone()[0], 4)           # the journal itself is untouched
            self.assertEqual(c.execute("SELECT COUNT(*) FROM schema_marks_v104").fetchone()[0], 1)

    def test_the_purge_runs_only_once(self):
        self.assertTrue(T.purge_old_cohorts(self.root))
        with sqlite3.connect(self.root / T.DB_NAME) as c:
            c.execute("INSERT INTO cohort_segments(market,band,start_ts) VALUES('stock','0~19',2)")
        T._STATE["purged"] = False
        self.assertFalse(T.purge_old_cohorts(self.root))                        # the mark exists: the NEW cohort rows are kept
        with sqlite3.connect(self.root / T.DB_NAME) as c:
            self.assertEqual(c.execute("SELECT COUNT(*) FROM cohort_segments").fetchone()[0], 1)

    def test_flush_is_rate_limited(self):
        self.assertEqual(T.flush(self.root, every=30.0, now=1000.0), 0)
        row = {"side": "SELL", "code": "190510", "entry_at": "20261203091000", "ts": "20261203140500", "position_id": 8}
        T.stamp(self.root, row)
        self.assertEqual(T.flush(self.root, every=30.0, now=1010.0), 0)         # too soon
        self.assertEqual(T.flush(self.root, every=30.0, now=1031.0), 1)


if __name__ == "__main__":
    unittest.main()
