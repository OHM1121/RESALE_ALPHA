import json, os, pathlib, subprocess, sys, tempfile, unittest
ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

class M1Host(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True); os.environ["ARTITRADE_PC_HOME"] = self.tmp.name
    def tearDown(self): self.tmp.cleanup(); os.environ.pop("ARTITRADE_PC_HOME", None)

    def test_paths_use_override_and_phone_ledger_name(self):
        from artitrade_pc import paths
        self.assertEqual(paths.ledger_dir(), pathlib.Path(self.tmp.name) / "files" / "ARTITRADE_PHONE_MAIN_V070")

    def test_core_hash_locked_and_extracted_like_java(self):
        from artitrade_pc import core, paths
        out = core.prepare_core()
        self.assertTrue((out / "android_live_bridge.py").is_file()); self.assertGreater(len(list(out.rglob("*"))), 70)
        self.assertEqual(core.prepare_core(), out)            # second call reuses the marker, overlay rewritten

    def test_core_rejects_wrong_digest(self):
        from artitrade_pc import core
        k = core._constants(); real = core._constants
        core._constants = lambda: dict(k, CORE_SHA256="0" * 64)
        try:
            with self.assertRaises(core.SecurityException): core.prepare_core()
        finally: core._constants = real

    def test_shims_write_state_files_in_utf8(self):
        from artitrade_pc import shims, paths
        shims.install()
        from java import jclass
        from com.chaquo.python import Python
        app = Python.getPlatform().getApplication()
        jclass("com.artitrade.mobile.LinkStatusBridgeV0760").publish(app, '{"upbit":"한글"}', "ev")
        d = json.loads((paths.state_dir() / "link_status_v0760.json").read_text(encoding="utf-8"))
        self.assertIn("한글", d["state"]); self.assertEqual(d["event"], "ev")
        with self.assertRaises(ImportError): jclass("java.net.URL")
        self.assertNotEqual(jclass("com.artitrade.mobile.WebTransportV0750").ready(app, 1), "ok")

    def test_host_starts_disarmed_and_second_instance_is_refused(self):
        env = dict(os.environ, ARTITRADE_DISABLE_BREADCRUMB="1", PYTHONDONTWRITEBYTECODE="1", ARTITRADE_PC_HOME=self.tmp.name)
        cmd = [sys.executable, "-X", "utf8", "-m", "artitrade_pc.host", "--seconds", "12", "--interval", "2", "--fresh-start"]
        p1 = subprocess.Popen(cmd, cwd=ROOT, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8")
        import time; time.sleep(6)
        p2 = subprocess.run(cmd, cwd=ROOT, env=env, capture_output=True, text=True, encoding="utf-8", timeout=60)
        out, err = p1.communicate(timeout=90)
        self.assertEqual(p2.returncode, 2, p2.stderr)
        self.assertEqual(p1.returncode, 0, err)
        self.assertIn('"live_enabled": {"stock": false, "coin": false}', out)
        self.assertGreaterEqual(len((pathlib.Path(self.tmp.name) / "logs/snapshots.jsonl").read_text(encoding="utf-8").splitlines()), 1)

if __name__ == "__main__": unittest.main()
