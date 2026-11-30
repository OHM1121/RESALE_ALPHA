"""0.9.5 (#218): a SQLite header overwritten by a TLS record (2026-11-30 22:09, owner: "프로그램 먹통됨") is repaired in place and no longer stops the screen or the engine start.

Export 2026-11-30 22:33 (app 0.9.4): market_trend_v043.sqlite3 began `SQLit` + 17 03 03 00 13 + 19 bytes (one TLS 1.3 close_notify). The hub raised "file is not a database" on every refresh."""
from __future__ import annotations

import json
import os
import sqlite3
import struct
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

PY = Path(__file__).resolve().parents[1] / "app/src/main/python"
sys.path.insert(0, str(PY))
import ledger_rollback_guard_v002 as guard
import market_trend_runtime_v043 as rt
import market_trend_v043 as mt
import sqlite_header_guard_v095 as hg

TLS_ALERT = bytes.fromhex("1703030013" + "2838834b4451ffa1969842302bede5f1bb3dfe")      # the 24 bytes seen in the export (5-byte header + 19 payload)


def make_db(path, page=4096, wal=False, rows=3000):
    con = sqlite3.connect(str(path))
    con.execute("PRAGMA page_size=%d" % page)
    if wal:
        con.execute("PRAGMA journal_mode=WAL")
    con.execute("CREATE TABLE events(id INTEGER PRIMARY KEY, name TEXT, payload TEXT)")
    con.executemany("INSERT INTO events(name,payload) VALUES(?,?)", [("e%d" % i, "x" * 120) for i in range(rows)])
    con.commit()
    if wal:
        con.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    con.close()
    for suffix in ("-wal", "-shm"):
        try:
            os.remove(str(path) + suffix)
        except OSError:
            pass


def damage(path):
    with open(path, "r+b") as handle:
        handle.seek(5)
        handle.write(TLS_ALERT)


def count(path):
    with sqlite3.connect(str(path)) as con:
        return con.execute("SELECT COUNT(*) FROM events").fetchone()[0]


class Fixture(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="hg-0950-")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "ARTITRADE_PHONE_MAIN_V070"
        self.root.mkdir()
        hg._LAST_SWEEP.clear()


class Repair(Fixture):
    def test_the_exact_damage_of_the_export_is_repaired_and_no_row_is_lost(self):
        path = self.root / "market_trend_v043.sqlite3"
        make_db(path, wal=True)
        damage(path)
        self.assertEqual(hg.state(path), "DAMAGED")
        self.assertTrue(hg.looks_like_tls_record(open(path, "rb").read(100)))
        with self.assertRaises(sqlite3.DatabaseError):
            count(path)
        self.assertEqual(hg.ensure(path, wal=True), "REPAIRED")
        self.assertEqual(hg.state(path), "OK")
        self.assertEqual(count(path), 3000)
        with sqlite3.connect(str(path)) as con:
            self.assertEqual(con.execute("PRAGMA integrity_check").fetchone()[0], "ok")

    def test_other_page_sizes_are_found_by_trying_them(self):
        for page in (1024, 2048, 8192):
            path = self.root / ("p%d.sqlite3" % page)
            make_db(path, page=page)
            damage(path)
            self.assertEqual(hg.ensure(path), "REPAIRED", page)
            self.assertEqual(count(path), 3000)

    def test_only_the_first_32_bytes_change(self):
        path = self.root / "a.sqlite3"
        make_db(path)
        good = path.read_bytes()
        damage(path)
        hg.ensure(path)
        after = path.read_bytes()
        self.assertEqual(after[32:], good[32:])
        self.assertEqual(after[:16], good[:16])

    def test_unrepairable_file_is_reported_and_left_exactly_as_it_was(self):
        path = self.root / "garbage.sqlite3"
        path.write_bytes(os.urandom(4096 * 5))
        before = path.read_bytes()
        self.assertEqual(hg.ensure(path), "UNREPAIRABLE")
        self.assertEqual(path.read_bytes(), before)

    def test_a_healthy_file_is_never_touched(self):
        path = self.root / "ok.sqlite3"
        make_db(path)
        before = path.read_bytes()
        self.assertEqual(hg.ensure(path), "OK")
        self.assertEqual(path.read_bytes(), before)

    def test_backup_and_journal_go_outside_the_ledger_folder(self):
        path = self.root / "market_trend_v043.sqlite3"
        make_db(path)
        damage(path)
        listing = sorted(p.name for p in self.root.rglob("*"))
        hg.ensure(path)
        self.assertEqual(sorted(p.name for p in self.root.rglob("*")), listing)          # nothing created inside
        folder = self.root.parent / "ARTITRADE_REPAIR_BACKUPS"
        self.assertTrue(any(p.name.startswith("market_trend_v043.sqlite3.header_") for p in folder.iterdir()))
        row = json.loads((folder / hg.JOURNAL_NAME).read_text("utf-8").splitlines()[-1])
        self.assertEqual((row["outcome"], row["tls_record_signature"], row["page_size"]), ("REPAIRED", True, 4096))

    def test_sweep_checks_the_whole_tree_and_reports_only_what_was_not_ok(self):
        (self.root / "coin" / "base").mkdir(parents=True)
        a = self.root / "coin" / "base" / "upbit_paper.sqlite3"
        b = self.root / "execution_decisions_v074.sqlite3"
        c = self.root / "bad.sqlite3"
        make_db(a)
        make_db(b)
        c.write_bytes(os.urandom(4096 * 3))
        damage(a)
        out = hg.sweep(self.root)
        self.assertEqual(out, {"coin/base/upbit_paper.sqlite3": "REPAIRED", "bad.sqlite3": "UNREPAIRABLE"})
        self.assertEqual(count(a), 3000)

    def test_throttle(self):
        path = self.root / "a.sqlite3"
        make_db(path)
        self.assertEqual(hg.ensure_throttled(path, every=60), "OK")
        damage(path)
        self.assertEqual(hg.ensure_throttled(path, every=60), "SKIPPED")
        self.assertEqual(hg.ensure_throttled(path, every=0), "REPAIRED")


class Journal(Fixture):
    def test_the_real_journal_reads_again_after_the_damage_without_a_restart(self):
        journal = mt.TrendJournal(self.root)
        with journal.connect() as c:
            c.execute("INSERT INTO events(event_key,at,market,strategy,frame,symbol,mode,reason) VALUES('k',1.0,'coin','trend','30m','KRW-X','OBSERVED','R')")
        journal.path.exists()
        for suffix in ("-wal", "-shm"):
            try:
                os.remove(str(journal.path) + suffix)
            except OSError:
                pass
        damage(journal.path)
        hg._LAST_SWEEP.clear()
        rows = journal.events_recent(10)                   # connect() repairs first
        self.assertEqual([r["event_key"] for r in rows], ["k"])


class Hub(Fixture):
    def test_an_unreadable_journal_does_not_stop_the_hub(self):
        src = (PY / "market_trend_runtime_v043.py").read_text(encoding="utf-8")
        self.assertIn("journal_events=self.journal.events_recent(350)", src)
        self.assertIn("JOURNAL_READ:", src)
        self.assertNotIn("for x in forensic+self.journal.events_recent(350):", src)

    def test_ui_refresh_repairs_and_retries_once(self):
        import android_runtime_v078 as ar
        calls = []

        class Runtime:
            started = True

            def __init__(self, root):
                self.root = root

            def hub_records(self, for_ui=False):
                calls.append(1)
                if len(calls) == 1:
                    raise sqlite3.DatabaseError("file is not a database")
                return '{"ok":true}'

        path = self.root / "market_trend_v043.sqlite3"
        make_db(path)
        damage(path)
        fake_core = type("C", (), {"_RUNTIME": Runtime(self.root)})
        with patch.object(ar, "_core", fake_core):
            hg._LAST_SWEEP.clear()
            self.assertEqual(ar.hub_records_ui_v104(), '{"ok":true}')
        self.assertEqual(len(calls), 2)
        self.assertEqual(hg.state(path), "OK")


class AntiRollbackGuard(Fixture):
    def epoch(self):
        return __import__("datetime").datetime(2026, 11, 1, tzinfo=__import__("datetime").timezone.utc)

    def test_a_busy_database_is_retried_not_a_permanent_stop(self):
        path = self.root / "execution_decisions_v074.sqlite3"
        make_db(path)
        attempts = []
        real = guard._measure_once

        def flaky(db, epoch_time):
            attempts.append(1)
            if len(attempts) < 3:
                raise guard.RollbackBlocked("EXECUTION_DB_UNREADABLE_STOP_NO_RESTORE:OperationalError")
            return real(db, epoch_time)

        with patch.object(guard, "_measure_once", flaky), patch("time.sleep") as sleep:
            self.assertEqual(guard._measure(path, self.epoch()), {})
        self.assertEqual(len(attempts), 3)
        self.assertEqual(sleep.call_count, 2)

    def test_a_database_that_stays_busy_is_still_refused(self):
        path = self.root / "execution_decisions_v074.sqlite3"
        make_db(path)
        with patch.object(guard, "_measure_once", side_effect=guard.RollbackBlocked("EXECUTION_DB_UNREADABLE_STOP_NO_RESTORE:OperationalError")), patch("time.sleep"):
            with self.assertRaises(guard.RollbackBlocked):
                guard._measure(path, self.epoch())

    def test_a_damaged_header_is_repaired_once_then_measured(self):
        path = self.root / "execution_decisions_v074.sqlite3"
        make_db(path)
        damage(path)
        self.assertEqual(guard._measure(path, self.epoch()), {})
        self.assertEqual(hg.state(path), "OK")

    def test_an_unrepairable_file_still_stops_the_start(self):
        path = self.root / "execution_decisions_v074.sqlite3"
        path.write_bytes(os.urandom(4096 * 4))
        with self.assertRaises(guard.RollbackBlocked) as ctx:
            guard._measure(path, self.epoch())
        self.assertIn("EXECUTION_DB_UNREADABLE_STOP_NO_RESTORE", str(ctx.exception))

    def test_the_guard_sweeps_before_it_measures(self):
        src = (PY / "ledger_rollback_guard_v002.py").read_text(encoding="utf-8")
        self.assertIn("sqlite_header_guard_v095", src)


class PostExitStoreAgrees(Fixture):
    """The 0.9.2 tracker repair and the generic guard must agree on the same damaged store (both write the same deterministic bytes)."""

    def test_a_damaged_post_exit_store_is_repaired_by_the_sweep_and_the_tracker_accepts_it(self):
        import post_exit_store_v092 as pes
        path = self.root / "POST_EXIT_HIGH_V053.sqlite3"
        con = sqlite3.connect(str(path))
        con.executescript(pes.SCHEMA_SQL)
        con.executemany("INSERT INTO errors(at,scope,reason) VALUES(?,?,?)", [(i, "S", "r" * 300) for i in range(400)])
        con.commit()
        con.close()
        damage(path)
        self.assertEqual(pes.header_state(path), "DAMAGED")
        self.assertEqual(hg.sweep(self.root), {"POST_EXIT_HIGH_V053.sqlite3": "REPAIRED"})
        self.assertEqual(pes.header_state(path), "OK")
        self.assertTrue(pes._opens(path))
        damage(path)
        self.assertTrue(pes.repair_header(path))                      # the tracker's own repair still works on the same file
        self.assertEqual(hg.state(path), "OK")


if __name__ == "__main__":
    unittest.main()
