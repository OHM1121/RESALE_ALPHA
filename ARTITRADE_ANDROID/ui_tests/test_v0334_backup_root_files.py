"""0.3.34: every root-level file the backup WRITER includes must pass the backup CHECKER.

12-18: 0.10.4 added spread_blackbox_v0104.sqlite3 to the writer list only; every backup since then failed its own check
(daily backup EXISTING_DAILY_ZIP_UNVERIFIED_NO_REPLACEMENT, a full backup could not be imported). One shared ROOT_FILES list now.
"""
import importlib.util
import inspect
import sqlite3
from contextlib import closing
import tempfile
import unittest
from pathlib import Path

SOURCE = Path(__file__).parents[1] / "app/src/main/python/android_ledger_backup.py"
spec = importlib.util.spec_from_file_location("artitrade_backup_root_files_under_test", SOURCE)
backup = importlib.util.module_from_spec(spec)
spec.loader.exec_module(backup)


class RootFiles(unittest.TestCase):
    def test_backup_with_every_root_file_passes_its_own_check(self):
        with tempfile.TemporaryDirectory(prefix="artitrade_root_files_", ignore_cleanup_errors=True) as tmp:
            root = Path(tmp) / "phone"; (root / "stock").mkdir(parents=True); (root / "coin").mkdir()
            with closing(sqlite3.connect(root / "stock" / "ARTITRADE_D.sqlite3")) as c:
                c.execute("CREATE TABLE t(id INTEGER)"); c.execute("INSERT INTO t VALUES(1)"); c.commit()
            for name in backup.ROOT_FILES:
                p = root / name
                if name.endswith(".sqlite3"):
                    with closing(sqlite3.connect(p)) as c: c.execute("CREATE TABLE t(id INTEGER)"); c.execute("INSERT INTO t VALUES(1)"); c.commit()
                else:
                    p.write_text('{"ok": true}', encoding="utf-8")
            out = Path(tmp) / "full.zip"
            backup.make_backup(str(root), str(out))
            info = backup.validate_backup(str(out))
            self.assertTrue(info["ok"])
            self.assertIn("spread_blackbox_v0104.sqlite3", backup.ROOT_FILES)

    def test_writer_and_checker_use_the_same_list(self):
        self.assertIn("ROOT_FILES", inspect.getsource(backup._candidate))
        self.assertIn("ROOT_FILES", inspect.getsource(backup.validate_backup))


if __name__ == "__main__":
    unittest.main()
