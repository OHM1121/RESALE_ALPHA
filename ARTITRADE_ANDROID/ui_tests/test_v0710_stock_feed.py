"""0.7.1: Kiwoom feed - DNS last-good address for api.kiwoom.com and a failure counter that forgets a healthy run (stock export 2026-11-29: 116 feed restarts, 147 disconnect episodes)."""
from __future__ import annotations

import re
import socket
import tempfile
import types
import unittest
from pathlib import Path

import dns_last_good_v0700 as dns
import feed_retry_v0710 as retry

SRC = Path(__file__).resolve().parents[1] / "app/src/main/python"


class RetryCounter(unittest.TestCase):
    def test_quick_failures_back_off_to_sixty_seconds(self):
        a, delays = 0, []
        for _ in range(8):
            a = retry.next_attempt(a, 3.0)
            delays.append(retry.delay_seconds(a))
        self.assertEqual(delays, [2, 4, 8, 16, 32, 60, 60, 60])

    def test_failure_after_a_healthy_run_restarts_at_two_seconds(self):
        a = 0
        for _ in range(7):
            a = retry.next_attempt(a, 5.0)
        self.assertEqual(retry.delay_seconds(a), 60)
        a = retry.next_attempt(a, retry.HEALTHY_RUN_SECONDS)
        self.assertEqual((a, retry.delay_seconds(a)), (1, 2))

    def test_supervisor_uses_the_module(self):
        text = (SRC / "android_runtime_v078.py").read_text(encoding="utf-8")
        self.assertIn("_retry.next_attempt(attempt,time.monotonic()-started_at)", text)
        self.assertIn("_retry.delay_seconds(attempt)", text)
        self.assertNotIn("min(60,2**min(attempt,6))", text)
        self.assertIn("ORIGINAL_STOCK_RUN(self)", text.replace("_ORIGINAL_STOCK_RUN(self)", "ORIGINAL_STOCK_RUN(self)"))


class KiwoomDns(unittest.TestCase):
    def setUp(self):
        dns.uninstall()
        self.tmp = tempfile.TemporaryDirectory()

    def tearDown(self):
        dns.uninstall()
        self.tmp.cleanup()

    def test_kiwoom_host_gets_last_good_address_and_websocket_port(self):
        table = {"api.kiwoom.com": ["211.1.2.3"]}

        def getaddrinfo(host, port, family=0, type=0, proto=0, flags=0):
            row = table[host]
            if isinstance(row, Exception):
                raise row
            return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (ip, int(port))) for ip in row]

        sock = types.SimpleNamespace(getaddrinfo=getaddrinfo, gaierror=socket.gaierror, AF_INET=socket.AF_INET, AF_INET6=socket.AF_INET6,
                                     AF_UNSPEC=socket.AF_UNSPEC, SOCK_STREAM=socket.SOCK_STREAM, SOCK_DGRAM=socket.SOCK_DGRAM)
        dns.install(sock, path=str(Path(self.tmp.name) / "c.json"))
        rows = []
        dns.bind_reporter(lambda c, m: rows.append(c), "api.kiwoom.com")
        sock.getaddrinfo("api.kiwoom.com", 443, 0, socket.SOCK_STREAM)
        table["api.kiwoom.com"] = socket.gaierror(7, "No address associated with hostname")
        self.assertEqual(sock.getaddrinfo("api.kiwoom.com", 10000, 0, socket.SOCK_STREAM)[0][4], ("211.1.2.3", 10000))
        self.assertEqual(rows, ["KIWOOM_DNS_LAST_GOOD_V0710"])

    def test_runtime_binds_both_reporters(self):
        text = (SRC / "android_runtime_v078.py").read_text(encoding="utf-8")
        self.assertIn("'api.kiwoom.com')", text)
        self.assertIn("'api.upbit.com')", text)
        self.assertTrue(re.search(r"HOSTS = frozenset\(\{\"api.upbit.com\", \"api.kiwoom.com\"\}\)", (SRC / "dns_last_good_v0700.py").read_text(encoding="utf-8")))


if __name__ == "__main__":
    unittest.main()
