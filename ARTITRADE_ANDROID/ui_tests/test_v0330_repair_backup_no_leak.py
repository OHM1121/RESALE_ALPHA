"""Repair backups must not leak `*.bak.part` files (live evidence 2026-12-18: 40 x 513 MB in 8 h on Windows).

Root cause (CONFIRMED): `with sqlite3.connect(..) as c` commits but does not close, so the `.part` file stayed open and `Path.replace` raised WinError 32; the finished copy was
left behind, `KEEP` rotated only `*.bak`, and `coin_ledger_repair_v0840._loop` retried every 10 minutes. Synthetic temp databases only; no broker, no orders.
"""
import os
import pathlib
import shutil
import sqlite3
import sys
import tempfile
import types
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "app/src/main/python"))
import repair_backup_v0850 as rb

TAG = "pre_v0840_repair"


class RepairBackupNoLeak(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.tmp.cleanup)
        base = pathlib.Path(self.tmp.name)
        self.db = base / "ledger" / "upbit_paper.sqlite3"
        self.db.parent.mkdir()
        con = sqlite3.connect(str(self.db))
        con.execute("create table t(x)")
        con.executemany("insert into t values(?)", [(i,) for i in range(50)])
        con.commit()
        con.close()
        self.folder = rb.backup_dir(self.db)

    def files(self, suffix):
        return sorted(p.name for p in self.folder.glob("*" + suffix)) if self.folder.exists() else []

    def test_success_leaves_one_valid_bak_and_no_part_and_closes_files(self):
        final = rb.make_backup(self.db, TAG)
        self.assertEqual(self.files(".bak.part"), [])
        self.assertEqual(self.files(".bak"), [final.name])
        con = sqlite3.connect(str(final))
        try:
            self.assertEqual(con.execute("select count(*) from t").fetchone()[0], 50)
        finally:
            con.close()
        # no handle may stay open on either side (Windows refuses to delete / rename an open file)
        os.remove(str(final))
        os.remove(str(self.db))

    def test_defect_with_block_alone_does_not_close_the_connection(self):
        """Documents the original mistake: after `with sqlite3.connect()` the file is still open (Windows: replace fails)."""
        temp = self.folder.parent / "probe.part"
        with sqlite3.connect(str(self.db)) as src, sqlite3.connect(str(temp)) as dst:
            src.backup(dst)
        try:
            src.execute("select 1")          # still usable => still open
            still_open = True
        except sqlite3.ProgrammingError:
            still_open = False
        self.assertTrue(still_open)
        src.close()
        dst.close()

    def test_failed_rename_removes_its_own_part_file(self):
        with mock.patch.object(pathlib.Path, "replace", side_effect=PermissionError("WinError 32")):
            with self.assertRaises(PermissionError):
                rb.make_backup(self.db, TAG)
        self.assertEqual(self.files(".bak.part"), [])
        self.assertEqual(self.files(".bak"), [])

    def test_leftover_part_files_of_earlier_failures_are_purged(self):
        self.folder.mkdir(parents=True)
        old = self.folder / ("%s_%s_20261218024821.bak.part" % (TAG, self.db.stem))
        old.write_bytes(b"x" * 1024)
        other = self.folder / ("%s_%s_20261218024821.bak.part" % ("pre_other", "other"))
        other.write_bytes(b"y")
        rb.make_backup(self.db, TAG)
        self.assertFalse(old.exists())
        self.assertTrue(other.exists(), "another tag / database must not be touched")

    def test_low_disk_refuses_before_writing_anything(self):
        with mock.patch.object(shutil, "disk_usage", return_value=types.SimpleNamespace(free=1024)):
            with self.assertRaises(OSError) as ctx:
                rb.make_backup(self.db, TAG)
        self.assertIn("BACKUP_SKIPPED_LOW_DISK", str(ctx.exception))
        self.assertEqual(self.files(".bak.part"), [])
        self.assertEqual(self.files(".bak"), [])

    def test_only_keep_newest_finals_are_retained(self):
        self.folder.mkdir(parents=True)
        for i in range(rb.KEEP + 2):
            (self.folder / ("%s_%s_2026010100000%d.bak" % (TAG, self.db.stem, i))).write_bytes(b"old")
        rb.make_backup(self.db, TAG)
        self.assertEqual(len(self.files(".bak")), rb.KEEP)
        self.assertEqual(self.files(".bak.part"), [])

    def test_repeated_passes_do_not_grow_the_folder(self):
        for _ in range(6):
            with mock.patch.object(pathlib.Path, "replace", side_effect=PermissionError("WinError 32")):
                with self.assertRaises(PermissionError):
                    rb.make_backup(self.db, TAG)
        self.assertEqual(self.files(".bak.part"), [])


if __name__ == "__main__":
    unittest.main()
