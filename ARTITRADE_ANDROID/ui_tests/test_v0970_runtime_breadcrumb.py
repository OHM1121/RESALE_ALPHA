#!/usr/bin/env python3
import json
import tempfile
import time
import sqlite3
import unittest
import zipfile
from pathlib import Path

import runtime_breadcrumb_v097 as B


class Breadcrumb(unittest.TestCase):
    def setUp(self):
        B._STARTED = False

    def test_writes_ring_and_previous_summary(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / B.NAME
            p.write_text(json.dumps({"clean_exit": False, "ring": [
                {"t": 1.0, "rss_mb": 700, "threads": 30, "fds": 90},
                {"t": 2.0, "rss_mb": 1000, "threads": 41, "fds": 120}]}))
            self.assertTrue(B.start(tmp, interval=0.05))
            self.assertFalse(B.start(tmp, interval=0.05))  # once per process
            time.sleep(0.3)
            data = json.loads(p.read_text())
            self.assertEqual(data["previous_run"]["peak_rss_mb"], 1000)
            self.assertFalse(data["previous_run"]["clean_exit"])
            self.assertGreaterEqual(len(data["ring"]), 2)
            self.assertIn("rss_mb", data["ring"][0])

    def test_summary_of_garbage_is_none(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / B.NAME).write_text("not json")
            self.assertIsNone(B.summarize_previous(Path(tmp) / B.NAME))
            self.assertIsNone(B.summarize_previous(Path(tmp) / "none.json"))

    def test_errors_export_carries_the_breadcrumb(self):
        from android_research_bundle import make_bundle
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "src"
            (root / "coin" / "base").mkdir(parents=True)
            with sqlite3.connect(root / "coin" / "base" / "error_original.sqlite3") as c:
                c.execute("CREATE TABLE issues(id INTEGER PRIMARY KEY, code TEXT)")
                c.execute("INSERT INTO issues(code) VALUES('X')")
            crumb = {"clean_exit": False, "previous_run": None, "ring": [{"t": 1.0, "rss_mb": 900}]}
            (root / B.NAME).write_text(json.dumps(crumb))
            out = Path(tmp) / "out"
            out.mkdir()
            resp = json.loads(make_bundle(str(root), str(out), "coin", 500_000_000, None, "errors",
                                          json.dumps({"schema": "ARTITRADE_ERROR_HISTORY_V088"})))
            with zipfile.ZipFile(out / resp["files"][0]["name"]) as z:
                self.assertEqual(json.loads(z.read("analysis/runtime_breadcrumb_v097.json")), crumb)

    def test_hub_function_starts_it_once_and_the_switch_disables_it(self):
        import os
        from unittest.mock import patch
        import android_runtime_v078 as ar

        class Runtime:
            started = True

            def __init__(self, root):
                self.root = root

            def hub_records(self, for_ui=False):
                return "{}"

        for disabled in ("1", "0"):
            B._STARTED = False
            with tempfile.TemporaryDirectory() as tmp:
                fake_core = type("C", (), {"_RUNTIME": Runtime(Path(tmp))})
                with patch.object(ar, "_core", fake_core), patch.dict(os.environ, {"ARTITRADE_DISABLE_BREADCRUMB": disabled}):
                    self.assertEqual(ar.hub_records_ui_v104(), "{}")
                    self.assertEqual(B._STARTED, disabled == "0")
                time.sleep(0.05)


if __name__ == "__main__":
    unittest.main()
