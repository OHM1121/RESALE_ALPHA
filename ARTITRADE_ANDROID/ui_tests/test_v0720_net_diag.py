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
        orig_extra = diag.run_extra
        diag.run_extra = lambda: "extra"
        diag.run_probe = lambda: "probe"
        diag._STATE["rows"] = 0
        try:
            for last_live, expect in ((now[0] - 5, 0), (now[0] - 500, 2), (0.0, 0)):  # no quote yet: the grace period counts from the start of the loop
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
            diag.run_extra = orig_extra

    def test_extra_row_names_every_stage_address_and_client(self):
        calls = []

        def tls(target, sni=None, tls12=False, **k):
            calls.append((target, sni, tls12))
            return "TimeoutError6000ms" if target.startswith("52.") else "ok40ms"

        text = diag.run_extra(tls=tls, http80=lambda: "HTTP/1.1 301 20ms", doh=lambda: ["3.38.76.203", "52.78.159.6"],
                              resolve=lambda: ["52.78.159.6", "43.201.174.127"])
        self.assertIn("all:52.78.159.6=TimeoutError6000ms,43.201.174.127=ok40ms", text)
        self.assertIn("tls12:TimeoutError6000ms", text)
        self.assertIn("nosni:", text)
        self.assertIn("www.google.com=ok40ms", text)
        self.assertIn("http80:HTTP/1.1 301 20ms", text)
        self.assertIn("doh:3.38.76.203=ok40ms", text)          # only the address the phone's resolver did not give is probed again
        self.assertLessEqual(len(text), 1330)
        self.assertIn(("52.78.159.6", None, False), calls)

    def test_stock_probe_and_loop(self):
        text = diag.run_stock_probe(tcp=lambda h, p, n: ["112.1.1.1 tcp=10ms tls=TimeoutError"], tls=lambda t, s=None, v=False, **k: "ok5ms",
                                    http80=lambda h: "HTTP/1.1 301 9ms", resolve=lambda: ["112.1.1.1"])
        self.assertIn("api.kiwoom", "api.kiwoom.com")
        self.assertIn("tls12:ok5ms", text); self.assertIn("http80:HTTP/1.1 301 9ms", text)
        rows, now = [], [1000.0]
        orig = diag.run_stock_probe
        diag.run_stock_probe = lambda: "stockprobe"
        try:
            for connected, is_open, expect in ((True, True, 0), (False, False, 0), (False, True, 1)):
                rows.clear(); diag._STOCK["rows"] = 0
                r = self.runner(0.0); r._confirmed_ws_session = connected
                clock = [1000.0]; calls = [0]

                def sleep(seconds, r=r, calls=calls, clock=clock):
                    calls[0] += 1; clock[0] += 200.0
                    if calls[0] >= 3:
                        r.stop_event.set()
                    return r.stop_event.is_set()

                diag._stock_loop(r, lambda c, m: rows.append(c), clock=lambda c=clock: c[0], sleep=sleep, session_open=lambda o=is_open: o)
                self.assertEqual(len(rows), expect, (connected, is_open, rows))
        finally:
            diag.run_stock_probe = orig
        self.assertTrue(diag.krx_session_open(__import__("datetime").datetime(2026, 11, 27, 10, 0)))
        self.assertFalse(diag.krx_session_open(__import__("datetime").datetime(2026, 11, 29, 10, 0)))

    def test_runtime_starts_the_diagnosis(self):
        text = (SRC / "android_runtime_v078.py").read_text(encoding="utf-8")
        self.assertIn("_net_diag.start(self,", text)


if __name__ == "__main__":
    unittest.main()
