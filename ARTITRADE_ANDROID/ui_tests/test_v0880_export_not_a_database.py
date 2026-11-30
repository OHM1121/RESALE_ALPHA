"""0.8.8 (#208): one file with a database suffix that is not an SQLite file must not abort the whole ledger / research export.

Owner 2026-11-30 screenshot: "연구 ZIP 저장 실패 · PyException: DatabaseError: file is not a database" and "전체 원장 백업 실패" (error ZIP of the same minute was fine)."""
from __future__ import annotations

import json
import sqlite3
import tempfile
import unittest
import zipfile
from pathlib import Path

import android_ledger_backup as lb
import android_research_bundle as rb


def make_db(path, rows=3):
    path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(str(path)) as c:
        c.execute("CREATE TABLE executions(id INTEGER PRIMARY KEY, side TEXT)")
        c.executemany("INSERT INTO executions(side) VALUES(?)", [("BUY",)] * rows)


class Candidates(unittest.TestCase):
    def test_repair_backups_next_to_the_ledger_are_not_ledgers(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name in ("pre_v0840_repair_20261129232740.sqlite3", "pre_v0850_repair_x_20261129.sqlite3", "upbit_paper.sqlite3"):
                make_db(root / "coin" / "ma_epoch_v067" / name)
            found = sorted(p.name for p in (root / "coin").rglob("*.sqlite3") if lb._candidate(root, p))
            self.assertEqual(found, ["upbit_paper.sqlite3"])


class SnapshotAny(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)

    def test_a_real_database_is_snapshotted_as_before(self):
        make_db(self.tmp / "a.sqlite3", 4)
        tables, kind, warning = lb.snapshot_any(self.tmp / "a.sqlite3", self.tmp / "out" / "a.sqlite3")
        self.assertEqual((tables, kind, warning), ({"executions": 4}, "sqlite", ""))

    def test_a_file_that_is_not_sqlite_is_copied_raw_and_flagged(self):
        (self.tmp / "bad.sqlite3").write_bytes(b"this is not a database " * 50)
        tables, kind, warning = lb.snapshot_any(self.tmp / "bad.sqlite3", self.tmp / "out" / "bad.sqlite3")
        self.assertEqual((tables, kind, warning), (None, "file", "NOT_A_SQLITE_FILE_COPIED_RAW"))
        self.assertEqual((self.tmp / "out" / "bad.sqlite3").read_bytes(), (self.tmp / "bad.sqlite3").read_bytes())
        self.assertTrue((self.tmp / "bad.sqlite3").exists())                       # the source is never touched

    def test_an_empty_file_is_a_valid_empty_database(self):
        (self.tmp / "empty.sqlite3").write_bytes(b"")
        tables, kind, warning = lb.snapshot_any(self.tmp / "empty.sqlite3", self.tmp / "out" / "empty.sqlite3")
        self.assertEqual((tables, kind), ({}, "sqlite"))

    def test_a_damaged_database_names_the_file(self):
        make_db(self.tmp / "d.sqlite3", 50)
        raw = bytearray((self.tmp / "d.sqlite3").read_bytes())
        for i in range(100, len(raw)):
            raw[i] = 0xAB                                                         # header intact, pages destroyed
        (self.tmp / "d.sqlite3").write_bytes(bytes(raw))
        with self.assertRaises(Exception) as ctx:
            lb.snapshot_any(self.tmp / "d.sqlite3", self.tmp / "out" / "d.sqlite3")
        self.assertIn("d.sqlite3", str(ctx.exception))


class ResearchBundle(unittest.TestCase):
    def test_the_bundle_is_written_although_one_file_is_not_a_database(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "ARTITRADE_PHONE_MAIN_V070"
            make_db(root / "coin" / "base" / "upbit_paper.sqlite3", 5)
            (root / "coin" / "ma_epoch_v067").mkdir(parents=True)
            (root / "coin" / "ma_epoch_v067" / "broken.sqlite3").write_bytes(b"garbage " * 200)
            out = Path(tmp) / "out"
            out.mkdir()
            result = rb.make_bundle(str(root), str(out), "coin")
            data = json.loads(result) if isinstance(result, str) else result
            parts = sorted(out.glob("*.zip"))
            self.assertTrue(parts)
            with zipfile.ZipFile(parts[0]) as z:
                index = json.loads(z.read("analysis/bundle_index.json"))
            sources = index["sources"]
            self.assertIn("coin/base/upbit_paper.sqlite3", sources)
            self.assertEqual(sources["coin/ma_epoch_v067/broken.sqlite3"].get("warning"), "NOT_A_SQLITE_FILE_COPIED_RAW")
            self.assertEqual(sources["coin/base/upbit_paper.sqlite3"]["kind"], "sqlite")


if __name__ == "__main__":
    unittest.main()
