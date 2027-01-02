"""실전 0.0.2 (owner 2027-01-02): the real ledger goes to the same Google Drive as the paper one, in a folder and under names of its own; the paper folder is never touched."""
import pathlib, sqlite3, tempfile, unittest
from unittest import mock
from artitrade_pc import edition, live_mirror as M, paths


class Drive(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory(ignore_cleanup_errors=True); self.addCleanup(t.cleanup); self.root = pathlib.Path(t.name); self.drive = self.root / "drive"; self.paper = self.drive / "원장 라이브"; self.paper.mkdir(parents=True); (self.paper / "ledger_live.json").write_text("paper")
        self.home = self.root / "home"; (self.home / "files" / "ARTITRADE_PHONE_MAIN_V070").mkdir(parents=True)
        env = {k: v for k, v in __import__("os").environ.items() if k != "ARTITRADE_PC_HOME"}
        for p in (mock.patch.dict("os.environ", env, clear=True), mock.patch.object(edition, "LIVE", True), mock.patch.object(M, "google_drive", lambda: self.drive), mock.patch.object(paths, "data_root", lambda: self.home), mock.patch.object(paths, "state_dir", lambda: self.home / "pc_state"), mock.patch.object(paths, "ledger_dir", lambda: self.home / "files" / "ARTITRADE_PHONE_MAIN_V070")): p.start(); self.addCleanup(p.stop)
    def names(self): return sorted(f.name for f in (self.drive / "실매매 원장").iterdir())
    def test_everything_is_in_its_own_folder_under_its_own_names(self):
        with sqlite3.connect(self.home / "live_orders_backup.sqlite3") as c: c.execute("CREATE TABLE meta(a)")
        c.close(); m = M.LiveMirror(backup_fn=lambda root, out: pathlib.Path(out).write_bytes(b"zip")); m.copy_orders()
        self.assertTrue(m.snapshot_now()["ok"]); m._sync_live_ledger(m.target_dir(), {"stock": {}, "coin": {}}, {})
        n = self.names(); self.assertTrue({"실매매_주문기록.sqlite3", "실매매_latest_ledger.zip", "실매매_latest_ledger.zip.sha256", "실매매_ledger_live.json", "실매매_README.txt"} <= set(n), n); self.assertTrue(all(x.startswith("실매매_") for x in n), n)
        self.assertEqual([f.name for f in self.paper.iterdir()], ["ledger_live.json"]); self.assertEqual((self.paper / "ledger_live.json").read_text(), "paper"); self.assertEqual(list((self.home / "pc_state").glob("*.zip")), [])
        self.assertIn("실제 돈", (self.drive / "실매매 원장" / "실매매_README.txt").read_text(encoding="utf-8"))
    def test_the_order_book_follows_every_change(self):
        f = self.home / "live_orders_backup.sqlite3"; f.write_bytes(b"1"); m = M.LiveMirror(); m.copy_orders(); to = self.drive / "실매매 원장" / "실매매_주문기록.sqlite3"; self.assertEqual(to.read_bytes(), b"1")
        f.write_bytes(b"22"); __import__("os").utime(f, (2e9, 2e9)); m.copy_orders(); self.assertEqual(to.read_bytes(), b"22")
    def test_a_large_ledger_is_backed_up_once_a_day_also_after_a_restart(self):
        import time; made = []
        def run():
            m = M.LiveMirror(backup_fn=lambda root, out: (made.append(1), pathlib.Path(out).write_bytes(b"zip"))); m._ledger_bytes = lambda: 700 * 1024 * 1024; m.start(0); time.sleep(0.8); m.stop(); m._thread.join(5); return m
        run(); self.assertEqual(len(made), 1); self.assertIn("실매매_latest_ledger.zip", self.names()); run(); self.assertEqual(len(made), 1)
        M.guard.Prefs(M.PREF).put(zip_at=time.time() - 90000); run(); self.assertEqual(len(made), 2)
    def test_without_the_drive_it_stays_on_the_pc(self):
        with mock.patch.object(M, "google_drive", lambda: None): self.assertEqual(M.default_folder(), self.home / "live_share")
    def test_the_paper_program_keeps_its_names_and_writes_no_order_book(self):
        (self.home / "live_orders_backup.sqlite3").write_bytes(b"1")
        with mock.patch.object(edition, "LIVE", False), mock.patch.object(M, "default_folder", lambda: self.root / "p"):
            m = M.LiveMirror(backup_fn=lambda root, out: pathlib.Path(out).write_bytes(b"zip")); m.copy_orders(); self.assertFalse((self.root / "p").exists()); m.snapshot_now(); self.assertEqual(sorted(f.name for f in (self.root / "p").iterdir()), ["README.txt", "latest_ledger.zip", "latest_ledger.zip.sha256", "mirror_status.json"])


if __name__ == "__main__": unittest.main()
