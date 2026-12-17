"""Unit tests for PC-only live local mirror (0.3.4): real-time error JSONL, secret redaction,
deduplication across restarts, atomic ledger snapshot replacement, and failure preservation."""
import hashlib
import json
import os
import pathlib
import tempfile
import unittest
import zipfile


class LiveMirrorTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self._prev_home = os.environ.get("ARTITRADE_PC_HOME")
        os.environ["ARTITRADE_PC_HOME"] = self._tmp.name

    def tearDown(self):
        if self._prev_home is None:
            os.environ.pop("ARTITRADE_PC_HOME", None)
        else:
            os.environ["ARTITRADE_PC_HOME"] = self._prev_home
        self._tmp.cleanup()

    def test_errors_are_mirrored_realtime_deduped_and_redacted(self):
        from artitrade_pc.live_mirror import LiveMirror

        out_dir = pathlib.Path(self._tmp.name) / "mirror_out"
        m = LiveMirror()
        m.set_config(enabled=True, folder=str(out_dir), interval_min=15)

        rec = {
            "coin": {
                "shared": {
                    "errors": {
                        "items": [
                            {"at": 1734300000000, "stage": "upbit_ws", "message": "auth failed appkey=TOPSECRET123"},
                            {"at": 1734300001000, "stage": "coin_ma", "message": "timeout"},
                        ]
                    }
                }
            }
        }
        m.on_hub_data(rec, {"errors": []})
        # Second poll with same records must not duplicate lines
        m.on_hub_data(rec, {"errors": []})

        jsonl = out_dir / "errors_live.jsonl"
        self.assertTrue(jsonl.is_file())
        lines = [json.loads(x) for x in jsonl.read_text(encoding="utf-8").splitlines() if x.strip()]
        self.assertEqual(len(lines), 2)
        joined = jsonl.read_text(encoding="utf-8")
        self.assertNotIn("TOPSECRET123", joined)
        self.assertIn("[REDACTED]", joined)
        self.assertTrue((out_dir / "errors_latest.json").is_file())
        self.assertTrue((out_dir / "README.txt").is_file())

        # Restarting LiveMirror loads persisted seen hashes and still avoids duplicates
        m2 = LiveMirror()
        m2.on_hub_data(rec, {"errors": []})
        lines_after = [x for x in jsonl.read_text(encoding="utf-8").splitlines() if x.strip()]
        self.assertEqual(len(lines_after), 2)

        # A brand-new error appends exactly 1 new line
        m2.on_hub_data(rec, {"errors": [{"at": 1734300009000, "stage": "kiwoom_rest", "message": "502 bad gateway"}]})
        lines_new = [x for x in jsonl.read_text(encoding="utf-8").splitlines() if x.strip()]
        self.assertEqual(len(lines_new), 3)

    def test_disabled_mirror_writes_nothing(self):
        from artitrade_pc.live_mirror import LiveMirror

        out_dir = pathlib.Path(self._tmp.name) / "disabled_out"
        m = LiveMirror()
        m.set_config(enabled=False, folder=str(out_dir))
        m.on_hub_data({}, {"errors": [{"at": 1734300000000, "stage": "test", "message": "err"}]})
        self.assertFalse((out_dir / "errors_live.jsonl").exists())

    def test_snapshot_replaces_atomically_and_preserves_previous_on_failure(self):
        from artitrade_pc import paths
        from artitrade_pc.live_mirror import LiveMirror

        paths.ledger_dir().mkdir(parents=True, exist_ok=True)
        out_dir = pathlib.Path(self._tmp.name) / "snap_out"
        payloads = [b"ledger-v1", b"ledger-v2"]

        def fake_backup(_ledger_root, out_zip):
            if not payloads:
                raise RuntimeError("simulated_backup_error")
            data = payloads.pop(0)
            with zipfile.ZipFile(out_zip, "w") as zf:
                zf.writestr("state.txt", data)
            return out_zip

        m = LiveMirror(backup_fn=fake_backup)
        m.set_config(enabled=True, folder=str(out_dir), interval_min=5)

        r1 = m.snapshot_now("manual")
        self.assertTrue(r1["ok"])
        target = out_dir / "latest_ledger.zip"
        self.assertTrue(target.is_file())
        sha1 = hashlib.sha256(target.read_bytes()).hexdigest()
        self.assertEqual(r1["sha256"], sha1)
        self.assertIn(sha1, (out_dir / "latest_ledger.zip.sha256").read_text(encoding="utf-8"))

        # Second snapshot atomically replaces the first
        r2 = m.snapshot_now("scheduled")
        self.assertTrue(r2["ok"])
        sha2 = hashlib.sha256(target.read_bytes()).hexdigest()
        self.assertNotEqual(sha1, sha2)
        self.assertEqual(r2["sha256"], sha2)

        # Third snapshot fails -> previous latest_ledger.zip stays intact and no .tmp.zip remains
        r3 = m.snapshot_now("scheduled")
        self.assertFalse(r3["ok"])
        self.assertEqual(hashlib.sha256(target.read_bytes()).hexdigest(), sha2)
        self.assertEqual(list(out_dir.glob("*.tmp.zip")), [])

    def test_config_persists_and_validates_interval(self):
        from artitrade_pc.live_mirror import LiveMirror

        m = LiveMirror()
        cfg = m.set_config(enabled=True, folder=str(pathlib.Path(self._tmp.name) / "custom"), interval_min=30)
        self.assertEqual(cfg["interval_min"], 30)
        self.assertTrue(cfg["enabled"])
        # Unsupported interval is ignored
        cfg2 = m.set_config(interval_min=999)
        self.assertEqual(cfg2["interval_min"], 30)

    def test_ledger_json_is_mirrored_realtime_without_zip(self):
        from artitrade_pc.live_mirror import LiveMirror

        out_dir = pathlib.Path(self._tmp.name) / "ledger_live_out"
        m = LiveMirror()
        m.set_config(enabled=True, folder=str(out_dir))
        rec = {
            "stock": {"gmo": {"ledger": {"accounts": [{"tf": "gmo", "seed": 2000000, "cash": 1500000}], "positions": [], "pending": [], "executions": []}}},
            "coin": {"swap": {"ledger": {"swap": {"seed": 2000000, "cash": 1200000, "invested": 800000, "pool": 50000}, "positions": [], "pending": [], "executions": []}}},
        }
        m.on_hub_data(rec, {"started": True, "errors": []})
        self.assertTrue((out_dir / "ledger_live.json").is_file())
        self.assertTrue((out_dir / "ledger_summary.json").is_file())
        live = json.loads((out_dir / "ledger_live.json").read_text(encoding="utf-8"))
        summary = json.loads((out_dir / "ledger_summary.json").read_text(encoding="utf-8"))
        self.assertIn("records", live)
        self.assertIn("stock/gmo", summary["strategies"])
        self.assertIn("coin/swap", summary["strategies"])
        self.assertEqual(summary["strategies"]["coin/swap"]["wallet"]["vault"], 50000.0)
        st = m.status()
        self.assertTrue(st["last_ledger_kst"])
        self.assertGreater(st["last_ledger_bytes"], 0)

    def test_gem_plain_text_error_summary_generated_and_redacted(self):
        import time as _time
        from artitrade_pc.live_mirror import LiveMirror

        out_dir = pathlib.Path(self._tmp.name) / "gem_txt_out"
        m = LiveMirror()
        m.set_config(enabled=True, folder=str(out_dir))
        now_ms = int(_time.time() * 1000)
        rec = {
            "coin": {
                "shared": {
                    "errors": {
                        "items": [
                            {"at": now_ms, "code": "UPBIT_WS_BOOK_BACKLOG", "severity": "WARN", "message": "book waited 3.5s before processing proc_max_ms=15000 appkey=SECRET_XYZ"},
                            {"at": now_ms - 60_000, "code": "MA_V014_HELD_EXIT_BLOCK", "severity": "ERROR", "message": "KRW-TRAC BOOK_STALE 6.2s"},
                        ]
                    }
                }
            }
        }
        m.on_hub_data(rec, {"errors": []})
        txt_path = out_dir / "errors_summary_for_gem.txt"
        self.assertTrue(txt_path.is_file())
        body = txt_path.read_text(encoding="utf-8")
        self.assertIn("ARTITRADE LIVE ERROR SUMMARY FOR GEM", body)
        self.assertIn("UPBIT_WS_BOOK_BACKLOG", body)
        self.assertIn("MA_V014_HELD_EXIT_BLOCK", body)
        self.assertIn("queue_wait_max=3.50s", body)
        self.assertIn("proc_max=15000ms", body)
        self.assertIn("[2-1] 최근 3시간 내 ERROR/CRITICAL", body)
        self.assertIn("[2-2] 전체 ERROR/CRITICAL 코드·종목별 집계", body)
        self.assertNotIn("SECRET_XYZ", body)


if __name__ == "__main__":
    unittest.main()
