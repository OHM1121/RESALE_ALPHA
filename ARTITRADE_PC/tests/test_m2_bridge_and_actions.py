import json, os, pathlib, sys, tempfile, unittest, importlib
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen"); os.environ.setdefault("ARTITRADE_DISABLE_BREADCRUMB", "1")
ROOT = pathlib.Path(__file__).resolve().parents[1]; sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "tests"))
JAVA_CALLATTR = "run_json make_bundle set_live snapshot analyze apply apply_saved broker_sells_v008 build_reports due_json dump_threads_v0310 gmo_immediate_buy_v145 hub_records hub_records_ui ledger_audit lookup_batch manual_paper_sell prepare price_snapshot_v089 reset_once_json restore_json run_once score_snapshot_v005 set_network_v092 set_trend_manual start stop strategy_pause_v0730 validate_backup_json verify_json".split()
MODULES = "android_runtime_v078 android_operation_bridge ledger_rollback_guard_v002 ledger_unblock_v0850 ledger_import_v183 android_research_bundle android_ledger_backup android_daily_paper_backup_v003 android_ai_evidence_export_v046 ai_strategy_analysis_v040 trade_history_evidence_v057 legacy_purge_v012 ledger_reset_v114 ledger_reset_v0130 history_reset_v0140 fresh_epoch_reset_v106 cfg_single_paper_cleanup_v015 candidate_reset_v0150".split()

class M2Signatures(unittest.TestCase):
    def test_every_callattr_name_of_the_phone_exists_in_the_engine(self):
        """30 of the 31 names Java calls (the 31st, `insert`, is sys.path.insert) must resolve to a callable in the engine modules the phone loads."""
        from artitrade_pc import core, paths, shims
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as t:
            os.environ["ARTITRADE_PC_HOME"] = t; shims.install(); src = core.prepare_core()
            for p in (str(src), str(paths.engine_python_dir())):
                if p not in sys.path: sys.path.insert(0, p)
            mods = {m: importlib.import_module(m) for m in MODULES}
            missing = [n for n in JAVA_CALLATTR if not any(callable(getattr(m, n, None)) for m in mods.values())]
            self.assertEqual(missing, [])

class FakeHost:
    started = True
    class mod:
        @staticmethod
        def manual_paper_sell(req): return json.dumps({"ok": True, "status": "FILLED", "qty": "1", "price": "100"})
        @staticmethod
        def strategy_pause_v0730(req): return json.dumps({"ok": True, "state": {"markets": {}}})
        @staticmethod
        def snapshot(): return json.dumps({"ok": True, "started": True})
        @staticmethod
        def hub_records_ui(): return json.dumps({"stock": {}, "coin": {}})
        @staticmethod
        def set_live(m, e): return json.dumps({"ok": True, "live_enabled": {m: e}})

class BridgeTests(unittest.TestCase):
    def setUp(self):
        from artitrade_pc.bridge import Bridge; self.b = Bridge(FakeHost())
    def test_manual_sell_requires_confirmation(self):
        r = self.b.manual_paper_sell({"request_id": "x"}); self.assertFalse(r["ok"]); self.assertEqual(r["error"], "MANUAL_SELL_CONFIRMATION_REQUIRED")
    def test_manual_sell_result_kept_by_request_id(self):
        r = self.b.manual_paper_sell({"request_id": "r1", "user_confirmed": True}); self.assertTrue(r["ok"]); self.assertEqual(self.b.results["r1"]["request_id"], "r1")
    def test_live_orders_cannot_be_enabled(self):
        self.assertEqual(self.b.set_live("coin", True)["error"], "SIMULATED_ACCOUNT_ONLY_NO_BROKER_ORDERS")
    def test_engine_failure_is_a_result_not_an_exception(self):
        class Bad(FakeHost):
            class mod:
                @staticmethod
                def snapshot(): raise RuntimeError("boom")
        from artitrade_pc.bridge import Bridge; r = Bridge(Bad()).snapshot(); self.assertFalse(r["ok"]); self.assertIn("boom", r["detail"])
    def test_engine_not_ready(self):
        from artitrade_pc.bridge import Bridge
        class H: started = False; mod = None
        self.assertEqual(Bridge(H()).snapshot()["error"], "ENGINE_NOT_READY")

class Secrets(unittest.TestCase):
    def test_roundtrip_and_no_plaintext_fallback(self):
        from artitrade_pc.secrets_store import Secrets, MemoryBackend, DpapiBackend, SecretsUnavailable
        s = Secrets(MemoryBackend()); s.set(kiwoom_key="a", kiwoom_secret="b"); self.assertTrue(s.has_kiwoom()); self.assertFalse(s.has_upbit())
        if sys.platform != "win32":
            with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as t:
                d = DpapiBackend(pathlib.Path(t) / "x"); 
                with self.assertRaises(SecretsUnavailable): d.save({"a": "b"})
                self.assertFalse((pathlib.Path(t) / "x").exists())           # nothing written in clear text
        else:
            with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as t:
                d = Secrets(DpapiBackend(pathlib.Path(t) / "s.dpapi")); d.set(kiwoom_key="KEYVALUE123", kiwoom_secret="x"); raw = (pathlib.Path(t) / "s.dpapi").read_bytes()
                self.assertNotIn(b"KEYVALUE123", raw); self.assertEqual(d.get()["kiwoom_key"], "KEYVALUE123")

class Pages(unittest.TestCase):
    def test_new_pages_render_and_wait_reasons_shown(self):
        import demo_records
        from PySide6 import QtWidgets
        from artitrade_pc.ui import theme as T
        from artitrade_pc.ui.main_window import MainWindow
        from artitrade_pc import model as M
        app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([]); app.setStyleSheet(T.QSS)
        rec = demo_records.build(); rec["market_research"] = {"coin": {"score": 21.5, "status": "관측 완료", "active_band": "20~39", "asof": 1797172795, "factors": [{"name": "BTC 추세", "value": 30.9, "weight": 0.15, "impact": -38.2}], "bands": [{"band": "20~39", "avg_change_pp": 0.4, "observed_minutes": 12.0}]}, "stock": {"status": "휴장 · 주말"}}
        d = {"records": rec, "snapshot": {"started": True, "errors": []}, "at": 0, "demo": True, "error": ""}
        class H:
            last = d
            class updated: connect = staticmethod(lambda f: None)
            class boot: connect = staticmethod(lambda f: None)
            refresh_now = staticmethod(lambda: None)
        w = MainWindow(H, demo=True); w.resize(1280, 760); w.show()
        for k in ("waiting", "market", "link"): w.go(k); app.processEvents()
        self.assertEqual(M.wait_reason({}), "사유 미기록 (조건 대기)"); self.assertEqual(M.wait_reason({"reason": "BTC 대비 상대 저평가 대기"}), "BTC 대비 상대 저평가 대기")
        self.assertTrue(w.pages["waiting"]._sig and all(x[3] for x in w.pages["waiting"]._sig))
        w.go("market"); app.processEvents(); texts = " ".join(l.text() for l in w.pages["market"].findChildren(QtWidgets.QLabel)); self.assertIn("시장", texts)

class Operation(unittest.TestCase):
    def test_validation_and_saved_copy_outranks_engine(self):
        from artitrade_pc.bridge import Bridge
        applied = []
        class H(FakeHost):
            class ops:
                @staticmethod
                def apply(raw): applied.append(raw); return json.dumps({"ok": True})
                @staticmethod
                def snapshot(): return json.dumps({"ok": True, "settings": {"coin": {"ma": {"frames": {"5m": {"seed": 1, "max_positions": 1}}}}}})
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as t:
            os.environ["ARTITRADE_PC_HOME"] = t; b = Bridge(H())
            self.assertEqual(b.operation_settings()["coin"]["ma"]["frames"]["5m"]["seed"], 1)          # from the engine snapshot
            bad = b.apply_operation({"coin": {"ma": {"frames": {"5m": {"seed": 0, "max_positions": 4}}}}}); self.assertEqual(bad["error"], "OPERATION_VALUE_INVALID"); self.assertEqual(applied, [])
            good = {"coin": {"ma": {"frames": {"5m": {"seed": 2000000, "max_positions": 4}}}}}; self.assertTrue(b.apply_operation(good)["ok"]); self.assertEqual(json.loads(applied[0]), good)
            self.assertEqual(b.operation_settings()["coin"]["ma"]["frames"]["5m"]["seed"], 2000000)     # saved copy now outranks the snapshot
            os.environ.pop("ARTITRADE_PC_HOME")


class Export(unittest.TestCase):
    def test_error_zip_on_a_fresh_ledger_produces_verified_parts(self):
        """Runs the engine's own make_bundle on a real (empty) ledger folder: the PC path of '오류 ZIP' must produce a verified part."""
        from artitrade_pc import core, paths, shims, host as H
        from artitrade_pc.bridge import Bridge
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as t:
            os.environ["ARTITRADE_PC_HOME"] = t; h = H.EngineHost()
            try: h.start()
            except H.FreshStartRequired: from artitrade_pc import guard; guard.fresh_start(); h.start()
            try:
                out = pathlib.Path(t) / "out"; info = Bridge(h).export_bundle(out, "coin", "errors")
                self.assertTrue(info.get("ok"), info); self.assertGreaterEqual(info["parts"], 1)
                for f in info["files"]: self.assertTrue((out / f["name"]).is_file()); self.assertLessEqual((out / f["name"]).stat().st_size, 29 * 1024 * 1024)
                self.assertEqual(Bridge(h).export_bundle(out, "all", "errors")["error"], "EXPORT_SCOPE_INVALID")
            finally: h.stop(); os.environ.pop("ARTITRADE_PC_HOME")


class Guard(unittest.TestCase):
    def _boot(self, home):
        from artitrade_pc import host as H, guard
        os.environ["ARTITRADE_PC_HOME"] = home; h = H.EngineHost()
        try: h.start(); fresh = False
        except H.FreshStartRequired: fresh = True; guard.fresh_start(); h.start()
        return h, fresh
    def test_new_install_needs_the_explicit_fresh_start_then_runs_and_sets_witnesses(self):
        from artitrade_pc import guard, paths
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as t:
            h, fresh = self._boot(t)
            try:
                self.assertTrue(fresh); self.assertEqual(guard.read_marker()["state"], "COMMITTED")
                self.assertTrue(guard.Prefs(guard.GUARD_PREF).get("epoch_id")); self.assertTrue(guard.Prefs(guard.CHECKPOINT_PREF).get("applied_epoch_id"))
                self.assertTrue((paths.data_root() / "files" / guard.DISK_WITNESS).is_file()); h.recheck()          # periodic re-proof passes
            finally: h.stop(); os.environ.pop("ARTITRADE_PC_HOME")
    def test_replaced_marker_and_missing_witness_block_the_engine(self):
        from artitrade_pc import guard, paths
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as t:
            h, _ = self._boot(t); h.stop()
            try:
                m = paths.ledger_dir() / guard.MARKER; j = json.loads(m.read_text(encoding="utf-8")); j2 = dict(j, epoch_id="OTHER-EPOCH"); m.write_text(json.dumps(j2), encoding="utf-8")
                with self.assertRaises(guard.GuardBlocked) as c1: guard.mandatory_fresh_start_pending()
                self.assertIn("OLD_EPOCH_MARKER_REPLACED", str(c1.exception)); m.write_text(json.dumps(j), encoding="utf-8")
                (paths.data_root() / "files" / guard.DISK_WITNESS).unlink()
                with self.assertRaises(guard.GuardBlocked) as c2: guard.verify()
                self.assertIn("WITNESS_MISSING_NO_AUTORESET", str(c2.exception))
            finally: os.environ.pop("ARTITRADE_PC_HOME")
    def test_backup_then_import_into_a_new_install_rehearsal(self):
        """M6 rehearsal on a synthetic ledger: phone-style full backup -> new PC folder -> ledger_import_v183 (unchanged) -> witnesses cleared -> guards accept the restored ledger as baseline."""
        from artitrade_pc import guard, paths
        from artitrade_pc.bridge import Bridge
        import ledger_import_v183 as li
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as a, tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as b, tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as out:
            h, _ = self._boot(a)
            try:
                epoch_a = guard.read_marker()["epoch_id"]; info = Bridge(h).export_bundle(out, "all", "ledger"); self.assertTrue(info.get("ok"), info)
            finally: h.stop()
            os.environ["ARTITRADE_PC_HOME"] = b
            res = json.loads(li.restore_json(out, str(paths.data_root() / "files"), "")); self.assertTrue(res.get("ok"), res)
            guard.clear_witnesses()
            from artitrade_pc import host as H; h2 = H.EngineHost()
            try:
                h2.start(); self.assertEqual(guard.read_marker()["epoch_id"], epoch_a); self.assertEqual(guard.Prefs(guard.GUARD_PREF).get("epoch_id"), epoch_a)
            finally: h2.stop(); os.environ.pop("ARTITRADE_PC_HOME")

class PendingImport(unittest.TestCase):
    def test_import_request_is_applied_before_the_engine_starts(self):
        from artitrade_pc import guard, paths, importer, host as H
        from artitrade_pc.bridge import Bridge
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as a, tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as b, tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as out:
            os.environ["ARTITRADE_PC_HOME"] = a; h = H.EngineHost()
            try: h.start()
            except H.FreshStartRequired: guard.fresh_start(); h.start()
            epoch = guard.read_marker()["epoch_id"]; self.assertTrue(Bridge(h).export_bundle(out, "all", "ledger").get("ok")); h.stop()
            os.environ["ARTITRADE_PC_HOME"] = b; importer.request(out); self.assertTrue((paths.state_dir() / "pending_import.json").is_file())
            h2 = H.EngineHost(); h2.start()                      # start() applies the pending import first, then the guards accept the restored ledger
            try:
                self.assertFalse((paths.state_dir() / "pending_import.json").exists()); self.assertTrue(importer.last_result()["ok"]); self.assertEqual(guard.read_marker()["epoch_id"], epoch)
            finally: h2.stop(); os.environ.pop("ARTITRADE_PC_HOME")
    def test_refused_import_changes_nothing(self):
        from artitrade_pc import importer, paths
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as b, tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as empty:
            os.environ["ARTITRADE_PC_HOME"] = b
            try:
                from artitrade_pc import core, shims; shims.install(); import sys as _s; _s.path.insert(0, str(core.prepare_core())); _s.path.insert(0, str(paths.engine_python_dir()))
                importer.request(empty); r = importer.apply_pending(); self.assertFalse(r["ok"]); self.assertEqual(r["reason"], "NO_LEDGER_BACKUP_PARTS_IN_FOLDER")
            finally: os.environ.pop("ARTITRADE_PC_HOME")
    def test_gmo_only_import_dispatches_restore_gmo_json_and_keeps_witnesses(self):
        from artitrade_pc import importer, guard, paths
        import sys as _s, types
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as b:
            os.environ["ARTITRADE_PC_HOME"] = b
            calls = []
            fake = types.SimpleNamespace(
                restore_gmo_json=lambda src, dst: (calls.append(("gmo", src, dst)) or json.dumps({"ok": True, "positions": 1, "orders": 0, "fills": 0, "buy_fills": 1})),
                restore_json=lambda *a: (calls.append(("full", a)) or json.dumps({"ok": True})),
            )
            prev = _s.modules.get("ledger_import_v183")
            try:
                guard.Prefs(guard.GUARD_PREF).put(epoch_id="keep-me")
                _s.modules["ledger_import_v183"] = fake
                importer.request(b, True, gmo_only=True)
                r = importer.apply_pending()
                self.assertTrue(r["ok"])
                self.assertEqual(len(calls), 1)
                self.assertEqual(calls[0][0], "gmo")
                self.assertEqual(guard.Prefs(guard.GUARD_PREF).get("epoch_id"), "keep-me")
            finally:
                if prev is not None: _s.modules["ledger_import_v183"] = prev
                else: _s.modules.pop("ledger_import_v183", None)
                os.environ.pop("ARTITRADE_PC_HOME", None)

class PeriodicRecheck(unittest.TestCase):
    def test_periodic_recheck_never_runs_the_file_rewriting_migrations(self):
        """Regression (found on Windows CI): legacy_purge_v012 rewrites/deletes ledger files while the engine holds them open -> WinError 32 and a false block."""
        from artitrade_pc import guard
        called = []
        import importlib; real = importlib.import_module
        def spy(name, *a, **k):
            if name in ("legacy_purge_v012", "cfg_single_paper_cleanup_v015", "ledger_reset_v0130", "ledger_reset_v114", "history_reset_v0140", "candidate_reset_v0150"): called.append(name)
            return real(name, *a, **k)
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as t:
            os.environ["ARTITRADE_PC_HOME"] = t; from artitrade_pc import host as H; h = H.EngineHost()
            try: h.start()
            except H.FreshStartRequired: guard.fresh_start(); h.start()
            try:
                importlib.import_module = spy
                try: h.recheck(); h.recheck()
                finally: importlib.import_module = real
                self.assertEqual(called, [])
            finally: h.stop(); os.environ.pop("ARTITRADE_PC_HOME")
if __name__ == "__main__": unittest.main()

if __name__ == "__main__": unittest.main()
