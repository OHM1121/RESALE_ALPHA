"""1.8.3: the ledger of the old phone moves into a fresh install through the whole-ledger backup."""
import json, os, pathlib, sqlite3, tempfile, unittest

import android_research_bundle as RB
import ledger_import_v183 as LI

JAVA = pathlib.Path(__file__).resolve().parent.parent / "app" / "src" / "main" / "java" / "com" / "artitrade" / "mobile"


def _ledger(root, executions=3, marker=True):
    os.makedirs(root + "/coin/swap", exist_ok=True)
    c = sqlite3.connect(root + "/coin/swap/swap_paper.sqlite3")
    c.execute("CREATE TABLE IF NOT EXISTS executions(id INTEGER PRIMARY KEY, side TEXT)")
    c.execute("CREATE TABLE IF NOT EXISTS swap_positions(id INTEGER PRIMARY KEY, market TEXT)")
    for i in range(executions):
        c.execute("INSERT INTO executions(side) VALUES('BUY')")
    c.commit(); c.close()
    if marker:
        with open(root + "/ARTITRADE_FRESH_EPOCH_V106.json", "w") as f:
            json.dump({"schema": "ARTITRADE_FRESH_PAPER_EPOCH_V106", "epoch_id": "EPOCH-OLD-PHONE", "state": "COMMITTED", "completed_at_utc": "2026-12-01T00:00:00+00:00"}, f)


def _backup(src_root, out):
    os.makedirs(out, exist_ok=True)
    RB.make_bundle(src_root, out, "all", bundle_kind="ledger")


class Import(unittest.TestCase):
    def test_round_trip_into_a_fresh_install(self):
        with tempfile.TemporaryDirectory() as base:
            old = base + "/old/ARTITRADE_PHONE_MAIN_V070"; _ledger(old, executions=5)
            bundle = base + "/usb"; _backup(old, bundle)
            self.assertIsNotNone(LI.find_first_part(bundle))
            files = base + "/files"; os.makedirs(files + "/ARTITRADE_PHONE_MAIN_V070")
            _ledger(files + "/ARTITRADE_PHONE_MAIN_V070", executions=0, marker=False)            # the fresh install: a ledger without any trade
            open(files + "/ARTITRADE_LEDGER_GUARD_V002.json", "w").write("{}")                   # the witness of the fresh install
            r = LI.restore(bundle, files, now=1000)
            self.assertTrue(r["ok"], r)
            self.assertEqual((r["epoch_id"], r["executions"]), ("EPOCH-OLD-PHONE", 5))
            live = files + "/ARTITRADE_PHONE_MAIN_V070"
            self.assertEqual(LI.executions_in(live), 5)
            self.assertFalse(os.path.exists(files + "/ARTITRADE_LEDGER_GUARD_V002.json"))        # the guards take the restored ledger as the baseline
            self.assertFalse(os.path.exists(live + "/analysis"))                                 # the bundle's own reports are not part of the ledger
            self.assertTrue(os.path.isdir(files + "/ARTITRADE_PHONE_MAIN_V070.before_import_1000"))
            self.assertEqual(r["clear_prefs"], ["artitrade_fresh_epoch_applied_v106", "artitrade_ledger_guard_v002"])
            import ledger_rollback_guard_v002 as G                                              # the app's own guard takes the restored ledger as its baseline on the next start
            out = json.loads(G.verify_json(live, False))
            self.assertTrue(out.get("ok"), out)
            self.assertEqual(out.get("epoch_id"), "EPOCH-OLD-PHONE")

    def test_an_install_that_already_traded_is_never_overwritten(self):
        with tempfile.TemporaryDirectory() as base:
            old = base + "/old/ARTITRADE_PHONE_MAIN_V070"; _ledger(old, executions=5)
            bundle = base + "/usb"; _backup(old, bundle)
            files = base + "/new_files"; _ledger(files + "/ARTITRADE_PHONE_MAIN_V070", executions=2)
            r = LI.restore(bundle, files)
            self.assertEqual((r["ok"], r["reason"]), (False, "LIVE_LEDGER_HAS_TRADES_NOT_OVERWRITTEN"))
            self.assertEqual(LI.executions_in(files + "/ARTITRADE_PHONE_MAIN_V070"), 2)

    def test_a_traded_install_is_replaced_only_when_asked_and_its_folder_is_kept(self):
        with tempfile.TemporaryDirectory() as base:
            old = base + "/old/ARTITRADE_PHONE_MAIN_V070"; _ledger(old, executions=5)
            bundle = base + "/usb"; _backup(old, bundle)
            files = base + "/files"; _ledger(files + "/ARTITRADE_PHONE_MAIN_V070", executions=2, marker=False)
            self.assertEqual(LI.restore(bundle, files)["reason"], "LIVE_LEDGER_HAS_TRADES_NOT_OVERWRITTEN")
            r = LI.restore(bundle, files, now=7, replace_existing=True)
            self.assertTrue(r["ok"], r)
            self.assertEqual(LI.executions_in(files + "/ARTITRADE_PHONE_MAIN_V070"), 5)
            self.assertEqual(LI.executions_in(files + "/ARTITRADE_PHONE_MAIN_V070.before_import_7"), 2)        # the emulator's own records are kept, not deleted
            self.assertEqual(json.loads(LI.restore_json(bundle, base + "/f2", "1"))["ok"], True)

    def test_a_full_import_writes_the_one_time_reset_markers_and_gmo_only_keeps_everything_else(self):
        with tempfile.TemporaryDirectory() as base:
            old = base + "/old/ARTITRADE_PHONE_MAIN_V070"; _ledger(old, executions=5)
            os.makedirs(old + "/stock", exist_ok=True)
            json.dump({"cash": 1500000.0, "positions": {"005930": {"qty": 3}}, "orders": {}, "fills": [], "buy_fills": [{"code": "005930"}]},
                      open(old + "/stock/PROJECTGMO_V1.0_account_state.json", "w"))
            bundle = base + "/usb"; _backup(old, bundle)
            files = base + "/files"; os.makedirs(files + "/ARTITRADE_PHONE_MAIN_V070")
            _ledger(files + "/ARTITRADE_PHONE_MAIN_V070", executions=0, marker=False)
            r = LI.restore(bundle, files, now=1000)
            self.assertTrue(r["ok"], r)
            self.assertIn("ARTITRADE_GMO_LEDGER_RESET_V116_DONE.json", r["done_markers_written"])
            for name in LI.DONE_FILES:
                self.assertTrue(os.path.isfile(files + "/" + name), name)
            # an install that already trades: only the 수급매매 account is replaced, the rest stays
            files2 = base + "/files2"; live2 = files2 + "/ARTITRADE_PHONE_MAIN_V070"
            _ledger(live2, executions=7)
            os.makedirs(live2 + "/stock", exist_ok=True)
            json.dump({"cash": 2000000.0, "positions": {}, "orders": {}, "fills": [], "buy_fills": []},
                      open(live2 + "/stock/PROJECTGMO_V1.0_account_state.json", "w"))
            g = LI.restore_gmo_only(bundle, files2, now=2000)
            self.assertTrue(g["ok"], g)
            self.assertEqual((g["positions"], g["buy_fills"]), (1, 1))
            self.assertEqual(LI.executions_in(live2), 7)                                       # the other records are untouched
            self.assertEqual(json.load(open(live2 + "/stock/PROJECTGMO_V1.0_account_state.json"))["cash"], 1500000.0)
            self.assertEqual(json.load(open(files2 + "/ARTITRADE_GMO_BEFORE_IMPORT_2000/stock/PROJECTGMO_V1.0_account_state.json"))["cash"], 2000000.0)
            self.assertFalse(os.path.exists(files2 + "/ARTITRADE_IMPORT_TMP"))

    def test_a_backup_without_a_gmo_account_state_is_refused_for_the_gmo_only_import(self):
        with tempfile.TemporaryDirectory() as base:
            old = base + "/old/ARTITRADE_PHONE_MAIN_V070"; _ledger(old, executions=5)
            bundle = base + "/usb"; _backup(old, bundle)
            files = base + "/files"; _ledger(files + "/ARTITRADE_PHONE_MAIN_V070", executions=2)
            self.assertEqual(LI.restore_gmo_only(bundle, files)["reason"], "BACKUP_HAS_NO_GMO_ACCOUNT_STATE")

    def test_a_backup_without_a_committed_epoch_marker_or_without_parts_is_refused(self):
        with tempfile.TemporaryDirectory() as base:
            self.assertEqual(LI.restore(base + "/empty", base + "/f")["reason"], "NO_LEDGER_BACKUP_PARTS_IN_FOLDER")
            old = base + "/old/ARTITRADE_PHONE_MAIN_V070"; _ledger(old, marker=False)
            bundle = base + "/usb"; _backup(old, bundle)
            r = LI.restore(bundle, base + "/f2")
            self.assertEqual(r["reason"], "BACKUP_HAS_NO_COMMITTED_EPOCH_MARKER")
            self.assertFalse(os.path.exists(base + "/f2/ARTITRADE_PHONE_MAIN_V070"))

    def test_a_damaged_part_is_refused_before_anything_is_replaced(self):
        with tempfile.TemporaryDirectory() as base:
            old = base + "/old/ARTITRADE_PHONE_MAIN_V070"; _ledger(old)
            bundle = base + "/usb"; _backup(old, bundle)
            first = LI.find_first_part(bundle)
            data = bytearray(first.read_bytes()); data[len(data) // 2] ^= 0xFF; first.write_bytes(bytes(data))
            files = base + "/f"; os.makedirs(files + "/ARTITRADE_PHONE_MAIN_V070")
            r = LI.restore(bundle, files)
            self.assertFalse(r["ok"])
            self.assertTrue(os.path.isdir(files + "/ARTITRADE_PHONE_MAIN_V070"))


class Wiring(unittest.TestCase):
    def test_the_drawer_has_the_backup_and_import_rows(self):
        a = (JAVA / "UnifiedVisualActivity.java").read_text("utf8")
        self.assertIn("전체 원장 백업   ·   PC·새 기기로 옮길 때", a)
        self.assertIn("원장 가져오기   ·   새로 설치한 앱에서 백업 폴더 선택", a)
        self.assertIn('callAttr("restore_json"', a)
        self.assertIn('"artitrade_fresh_epoch_applied_v106","artitrade_ledger_guard_v002"', a)
        self.assertIn("REQUEST_IMPORT_LEDGER", a)
        # 1.8.8: the process ends right after the swap (before any engine of this process can save its old in-memory ledger)
        block = a[a.index("final boolean replaceExisting){"):]
        block = block[:block.index("private static void deleteTree")]
        self.assertLess(block.index('"artitrade_import_notice"'), block.index("android.os.Process.killProcess"))
        self.assertLess(block.index("android.os.Process.killProcess"), block.index('"원장 가져오기 완료"'))
        self.assertIn("수급매매만 복원", a)
        self.assertIn("showLedgerImportNotice();", a[a.index("protected void onResume(){"):][:200])
        self.assertIn('"보관 후 가져오기"', a)


if __name__ == "__main__":
    unittest.main()
