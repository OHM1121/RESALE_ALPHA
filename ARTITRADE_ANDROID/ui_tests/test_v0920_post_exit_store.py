"""0.9.2 (#213): the research-only POST_EXIT_HIGH store stays readable and small.

Owner export 2026-11-30: the file was 2.38 GB (1,578 of 2,099 cases came from one fragmented position, every case wrote its own copy of the same minute path) and its header had been
overwritten by 24 bytes of a TLS record (17 03 03 00 13 + 19 bytes) so that every reader reported "file is not a database"."""
from __future__ import annotations

import datetime as dt
import os
import sqlite3
import sys
import tempfile
import time
import unittest
from contextlib import closing
from pathlib import Path

ROOT = Path(__file__).parents[1]
sys.path.insert(0, str(ROOT / "app/src/main/python"))
import post_exit_high_v053 as high          # noqa: E402
import post_exit_sources_v053 as sources    # noqa: E402
import post_exit_store_v092 as store        # noqa: E402

KST = dt.timezone(dt.timedelta(hours=9))
TLS = bytes.fromhex("1703030013") + bytes(range(0xa5, 0xa5 + 19))           # a TLS 1.3 alert record: 5 header bytes + 19 payload bytes = 24 bytes


T0 = dt.datetime.now(KST).replace(microsecond=0) - dt.timedelta(hours=6)       # sales "a few hours ago": a case whose window already ended would be EXPIRED


def at(hour=0, minute=0, second=0, day=None):
    """hour / minute / second are OFFSETS from T0 (6 hours ago)."""
    return T0 + dt.timedelta(hours=hour, minutes=minute, seconds=second)


def make_store(folder, cases=3):
    """A tracker store with enough pages for a real header (>= 2 pages), checkpointed so that the main file holds the data."""
    tracker = high.Tracker(folder)
    for n in range(cases):
        tracker.register("coin", "ma", "5m", "KRW-X%d" % n, "ACTUAL_FILLED", 100, at(0, n).isoformat(), "coin/x:position:%d:ref" % n,
                         exit_evidence="CONFIRMED", execution_mode="ORIGINAL_PAPER_FILL", target_price=106)
    with closing(sqlite3.connect(str(tracker.path))) as con:
        for n in range(400):                                              # make sure the file spans several pages
            con.execute("INSERT INTO errors VALUES(?,?,?)", (n, "TEST", "x" * 200))
        con.commit()
        con.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    return tracker


class Header(unittest.TestCase):
    def test_a_tls_record_over_the_header_is_rebuilt_and_the_data_survives(self):
        with tempfile.TemporaryDirectory() as t:
            tracker = make_store(Path(t) / "ARTITRADE_PHONE_MAIN_V070")
            path = tracker.path
            with open(path, "r+b") as handle:
                handle.seek(5)
                handle.write(TLS)                                          # exactly what the export showed: bytes 5..28
            self.assertEqual(store.header_state(path), "DAMAGED")
            with self.assertRaises(sqlite3.DatabaseError):
                with closing(sqlite3.connect(str(path))) as con:
                    con.execute("SELECT count(*) FROM cases").fetchone()
            actions = store.ensure_store(path)
            self.assertEqual(actions, ["HEADER_REPAIRED"])
            self.assertEqual(store.header_state(path), "OK")
            with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as con:
                self.assertEqual(con.execute("SELECT count(*) FROM cases").fetchone()[0], 3)
                self.assertEqual(con.execute("SELECT count(*) FROM errors").fetchone()[0], 400)
                self.assertEqual(con.execute("PRAGMA integrity_check").fetchone()[0], "ok")

    def test_a_new_tracker_over_a_damaged_store_repairs_it_instead_of_failing(self):
        with tempfile.TemporaryDirectory() as t:
            root = Path(t) / "ARTITRADE_PHONE_MAIN_V070"
            path = make_store(root).path
            with open(path, "r+b") as handle:
                handle.seek(5)
                handle.write(TLS)
            again = high.Tracker(root)                                     # the constructor used to raise "file is not a database"
            self.assertEqual(again.summary()["total_cases"], 3)
            self.assertIn("HEADER_REPAIRED", again.summary()["store_actions"])

    def test_garbage_is_quarantined_outside_the_ledger_folder_and_a_new_store_starts(self):
        with tempfile.TemporaryDirectory() as t:
            root = Path(t) / "ARTITRADE_PHONE_MAIN_V070"
            root.mkdir()
            (root / high.FILE).write_bytes(os.urandom(40960))
            tracker = high.Tracker(root)
            self.assertEqual(tracker.summary()["total_cases"], 0)
            moved = list((Path(t) / "ARTITRADE_REPAIR_BACKUPS").glob("POST_EXIT_HIGH_DAMAGED_*.bak"))
            self.assertEqual(len(moved), 1)
            self.assertFalse([p for p in root.rglob("*") if p.name != high.FILE and p.suffix in (".sqlite3", ".bak", ".part")])   # nothing new inside the ledger folder

    def test_a_healthy_store_is_left_alone(self):
        with tempfile.TemporaryDirectory() as t:
            path = make_store(Path(t) / "ARTITRADE_PHONE_MAIN_V070").path
            self.assertEqual(store.ensure_store(path), [])


class WhatIsRegistered(unittest.TestCase):
    def rows(self, n, step, qty=100.0, price=3.0):
        base = at(0, 0, 0)
        return [(base + dt.timedelta(seconds=step * i), {"id": str(i), "qty": qty, "price": price}) for i in range(n)]

    def test_micro_fills_one_to_two_seconds_apart_are_one_window(self):
        sells = self.rows(1578, 1, qty=100.0, price=60.0)
        self.assertEqual(len(store.partial_filter(sells, "coin")), 1)

    def test_spaced_sales_are_separate_windows_up_to_the_cap(self):
        sells = self.rows(20, 300, qty=1000.0, price=10.0)
        kept = store.partial_filter(sells, "coin")
        self.assertEqual(len(kept), store.MAX_PARTIAL_CASES)
        self.assertEqual([k[1]["id"] for k in kept], [str(i) for i in range(store.MAX_PARTIAL_CASES)])

    def test_a_fill_below_the_exchange_minimum_is_not_a_window(self):
        sells = self.rows(3, 600, qty=1.0, price=100.0)                  # 100 KRW
        self.assertEqual(store.partial_filter(sells, "coin"), [])
        self.assertEqual(len(store.partial_filter(self.rows(3, 600, qty=1.0, price=6000.0), "coin")), 3)

    def test_the_sources_scan_registers_one_case_for_a_fragmented_position(self):
        with tempfile.TemporaryDirectory() as t:
            root = Path(t) / "ARTITRADE_PHONE_MAIN_V070"
            db = root / "coin" / "ma_epoch_v067" / "upbit_paper.sqlite3"
            db.parent.mkdir(parents=True)
            with closing(sqlite3.connect(str(db))) as con:
                con.execute("CREATE TABLE positions(id INTEGER PRIMARY KEY,tf TEXT,market TEXT,ref_at TEXT,entry_at TEXT,entry TEXT,qty TEXT,status TEXT,target TEXT)")
                con.execute("CREATE TABLE executions(id INTEGER PRIMARY KEY,position_id INTEGER,at TEXT,side TEXT,qty TEXT,price TEXT,reason TEXT,fill_method TEXT)")
                con.execute("INSERT INTO positions VALUES(50,'5m','KRW-P','2026-11-20T15:30:00+00:00','2026-11-21T00:34:57+09:00','3574','0','OPEN','3645')")
                con.execute("INSERT INTO executions VALUES(1,50,'2026-11-21T00:34:57+09:00','BUY','47','3574','BUY','PAPER')")
                for i in range(60):
                    con.execute("INSERT INTO executions VALUES(?,50,?,'SELL','100','3700','FIRST','PAPER')",
                                (10 + i, (at(0, 58, 0) + dt.timedelta(seconds=i)).isoformat()))
                con.commit()
            problems = []
            items = sources._actual(root, "coin", "ma", "coin/ma_epoch_v067/upbit_paper.sqlite3", problems)
            partial = [i for i in items if ":partialfill:" in i["source_ref"]]
            self.assertEqual(len(partial), 1, problems)
            self.assertTrue(partial[0]["source_ref"].endswith(":10"))     # the FIRST fill of the burst keeps its identity


class StoreSize(unittest.TestCase):
    def fragmented_store(self, root, extra_symbol_cases=2):
        tracker = high.Tracker(root)
        for i in range(40):                                               # 40 burst cases of one position + a few normal cases
            tracker.register("coin", "ma", "5m", "KRW-P", "ACTUAL_FILLED", 100, (at(0, 58, 0) + dt.timedelta(seconds=i)).isoformat(),
                             "coin/x:partialfill:50:%d" % i, exit_evidence="CONFIRMED", execution_mode="ORIGINAL_PAPER_FILL", target_price=110)
        for i in range(extra_symbol_cases):
            tracker.register("coin", "ma", "5m", "KRW-Q", "ACTUAL_FILLED", 100, (at(2, i * 10, 0)).isoformat(), "coin/x:position:%d:ref" % i,
                             exit_evidence="CONFIRMED", execution_mode="ORIGINAL_PAPER_FILL", target_price=110)
        tracker._refresh_watch(int(time.time()))
        return tracker

    def test_minute_rows_are_written_for_the_leading_cases_only(self):
        with tempfile.TemporaryDirectory() as t:
            tracker = self.fragmented_store(Path(t) / "ARTITRADE_PHONE_MAIN_V070")
            self.assertEqual(len(tracker._path_cases), store.PATH_CASES_PER_GROUP * 1 + 2)       # 3 of the 40 burst cases + both KRW-Q cases
            quotes = [("coin", "KRW-P", 100 + (i % 7), at(4, 5, i % 60), "UPBIT_PUBLIC_RECEIPT") for i in range(300)]
            tracker.record_batch(quotes)
            with closing(sqlite3.connect(str(tracker.path))) as con:
                paths = con.execute("SELECT count(DISTINCT case_id) FROM minute_path").fetchone()[0]
                tracked = con.execute("SELECT count(*) FROM cases WHERE sample_count>0").fetchone()[0]
            self.assertLessEqual(paths, store.PATH_CASES_PER_GROUP)
            self.assertEqual(tracked, 40)                                                       # every case still counts its own samples / peak / trough

    def test_compact_drops_burst_duplicates_keeps_every_other_case_and_its_numbers(self):
        with tempfile.TemporaryDirectory() as t:
            root = Path(t) / "ARTITRADE_PHONE_MAIN_V070"
            tracker = self.fragmented_store(root)
            tracker._path_cases = None                                    # the old behaviour: every case writes its own minute rows
            tracker.record_batch([("coin", "KRW-P", 100 + (i % 7), at(4, 5, i % 60), "UPBIT_PUBLIC_RECEIPT") for i in range(200)])
            with closing(sqlite3.connect(str(tracker.path))) as con:
                rows_before = con.execute("SELECT count(*) FROM minute_path").fetchone()[0]
            summary = store.compact(tracker.path)
            self.assertEqual(summary["cases_before"], 42)
            self.assertEqual(summary["cases_after"], 3)                    # 1 burst case + 2 normal cases
            with closing(sqlite3.connect(tracker.path.resolve().as_uri() + "?mode=ro", uri=True)) as con:
                self.assertEqual(con.execute("PRAGMA integrity_check").fetchone()[0], "ok")
                rows_after = con.execute("SELECT count(*) FROM minute_path").fetchone()[0]
                self.assertLess(rows_after, rows_before)
                peak = con.execute("SELECT peak,sample_count FROM cases WHERE source_ref LIKE '%partialfill:50:0'").fetchone()
                self.assertEqual(peak[0], 106)
                self.assertGreater(peak[1], 0)
                self.assertEqual(con.execute("SELECT count(*) FROM errors WHERE scope='COMPACT'").fetchone()[0], 1)
            backups = list((Path(t) / "ARTITRADE_REPAIR_BACKUPS").glob("*"))
            self.assertEqual([b for b in backups if b.name.endswith(".part")], [])     # the temporary file never stays

    def test_the_tick_path_is_switched_off_while_the_store_is_rebuilt(self):
        with tempfile.TemporaryDirectory() as t:
            tracker = self.fragmented_store(Path(t) / "ARTITRADE_PHONE_MAIN_V070")
            tracker._maintaining = True
            self.assertFalse(tracker.quote("coin", "KRW-P", 101, at(4, 5, 0), "UPBIT_PUBLIC_RECEIPT", received_at=at(4, 5, 0)))
            tracker._maintaining = False

    def test_the_new_unified_guard_never_touches_the_original_sell_ledgers(self):
        source = (ROOT / "app/src/main/python/post_exit_store_v092.py").read_text(encoding="utf-8")
        for forbidden in ("executions", "positions", "ARTITRADE_D.sqlite3", "upbit_paper.sqlite3"):
            self.assertNotIn(forbidden, source.split('"""', 2)[2], forbidden)


if __name__ == "__main__":
    unittest.main()
