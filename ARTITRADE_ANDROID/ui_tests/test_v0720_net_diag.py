"""0.7.2: the coin feed must explain itself when it is silent (export 2026-11-29 16:34: every Upbit call of the app failed for 2 h while the browser on the same Wi-Fi worked)."""
from __future__ import annotations

import threading
import types
import unittest
from pathlib import Path

import net_diag_v0720 as diag

SRC = Path(__file__).resolve().parents[1] / "app/src/main/python"


class Gate(unittest.TestCase):
    def test_probe_only_when_silent_old_enough_and_below_cap(self):
        self.assertFalse(diag.should_probe(10, 1e9, 0))
        self.assertFalse(diag.should_probe(200, 100, 0))
        self.assertFalse(diag.should_probe(200, 1e9, diag.MAX_ROWS_PER_PROCESS))
        self.assertTrue(diag.should_probe(200, 1e9, 0))

    def test_report_contains_both_stacks_for_small_and_large(self):
        text = diag.run_probe(tcp=lambda: ["3.1.1.1 tcp=20ms tls=ReadTimeout"],
                              py=lambda url: "py ReadTimeout 4000ms",
                              java=lambda url: "java 200 1234B 300ms")
        self.assertIn("tcp=20ms tls=ReadTimeout", text)
        self.assertEqual(text.count("py ReadTimeout"), 2)
        self.assertEqual(text.count("java 200"), 2)
        self.assertLessEqual(len(text), 920)

    def test_java_probe_is_safe_outside_android(self):
        self.assertEqual(diag.probe_java("https://example.invalid/"), "java unavailable")

    def test_tcp_probe_reports_dns_failure_without_raising(self):
        import socket
        original = socket.getaddrinfo
        socket.getaddrinfo = lambda *a, **k: (_ for _ in ()).throw(socket.gaierror(7, "x"))
        try:
            self.assertEqual(diag.probe_tcp_tls("api.upbit.com"), ["dns=gaierror"])
        finally:
            socket.getaddrinfo = original


class Loop(unittest.TestCase):
    def runner(self, last_live):
        return types.SimpleNamespace(stop_event=threading.Event(), last_live=last_live)

    def test_loop_reports_once_when_silent_and_never_when_healthy(self):
        rows = []
        now = [1000.0]
        orig = diag.run_probe
        diag.run_probe = lambda: "probe"
        diag._STATE["rows"] = 0
        try:
            for last_live, expect in ((now[0] - 5, 0), (now[0] - 500, 1), (0.0, 0)):  # no quote yet: the grace period counts from the start of the loop
                rows.clear(); diag._STATE["rows"] = 0
                r = self.runner(last_live)
                calls = [0]

                def sleep(seconds, r=r, calls=calls):
                    calls[0] += 1
                    if calls[0] >= 2:
                        r.stop_event.set()
                    return r.stop_event.is_set()

                diag._loop(r, lambda c, m: rows.append((c, m)), clock=lambda: now[0], sleep=sleep)
                self.assertEqual(len(rows), expect, (last_live, rows))
        finally:
            diag.run_probe = orig

    def test_runtime_starts_the_diagnosis(self):
        text = (SRC / "android_runtime_v078.py").read_text(encoding="utf-8")
        self.assertIn("_net_diag.start(self,", text)


if __name__ == "__main__":
    unittest.main()
