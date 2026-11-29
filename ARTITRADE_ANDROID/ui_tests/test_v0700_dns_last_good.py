"""0.7.0: a failing system resolver must not take the whole Upbit feed down (device export 2026-11-29: 89 gaierror reconnects, REST and websocket failing together while Android reports a validated VPN)."""
from __future__ import annotations

import json
import socket
import tempfile
import types
import unittest
from pathlib import Path

import dns_last_good_v0700 as dns


def fake_socket(table):
    """A stand-in `socket` module whose resolver is driven by `table[host]` (list of ips, or an Exception)."""
    calls = []

    def getaddrinfo(host, port, family=0, type=0, proto=0, flags=0):
        calls.append(host)
        row = table.get(host.lower().rstrip("."))
        if isinstance(row, Exception):
            raise row
        if row is None:
            raise socket.gaierror(-2, "Name or service not known")
        out = []
        for ip in row:
            fam = socket.AF_INET6 if ":" in ip else socket.AF_INET
            out.append((fam, socket.SOCK_STREAM, 6, "", (ip, int(port), 0, 0) if ":" in ip else (ip, int(port))))
        return out

    mod = types.SimpleNamespace(getaddrinfo=getaddrinfo, gaierror=socket.gaierror, AF_INET=socket.AF_INET,
                                AF_INET6=socket.AF_INET6, AF_UNSPEC=socket.AF_UNSPEC, SOCK_STREAM=socket.SOCK_STREAM,
                                SOCK_DGRAM=socket.SOCK_DGRAM)
    mod.calls = calls
    return mod


class DnsLastGood(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = str(Path(self.tmp.name) / "cache.json")
        self.now = [1_000_000.0]
        dns.uninstall()

    def tearDown(self):
        dns.uninstall()
        self.tmp.cleanup()

    def install(self, table):
        sock = fake_socket(table)
        dns.install(sock, path=self.path, clock=lambda: self.now[0])
        return sock

    def test_failure_after_success_returns_last_good_address(self):
        table = {"api.upbit.com": ["13.1.2.3", "13.1.2.4"]}
        sock = self.install(table)
        first = sock.getaddrinfo("api.upbit.com", 443, 0, socket.SOCK_STREAM)
        self.assertEqual([r[4][0] for r in first], ["13.1.2.3", "13.1.2.4"])
        table["api.upbit.com"] = socket.gaierror(7, "No address associated with hostname")
        self.now[0] += 3600
        again = sock.getaddrinfo("api.upbit.com", 443, 0, socket.SOCK_STREAM)
        self.assertEqual([r[4] for r in again], [("13.1.2.3", 443), ("13.1.2.4", 443)])
        self.assertEqual(again[0][1], socket.SOCK_STREAM)
        self.assertEqual(dns.stats()["fallbacks"], 1)

    def test_never_resolved_host_still_raises_the_original_error(self):
        sock = self.install({"api.upbit.com": socket.gaierror(7, "No address associated with hostname")})
        with self.assertRaises(socket.gaierror):
            sock.getaddrinfo("api.upbit.com", 443, 0, socket.SOCK_STREAM)
        self.assertEqual(dns.stats()["refused"], 1)

    def test_other_hosts_are_untouched(self):
        table = {"openapi.example.com": ["1.1.1.1"], "api.upbit.com": ["13.1.2.3"]}
        sock = self.install(table)
        sock.getaddrinfo("openapi.example.com", 443, 0, socket.SOCK_STREAM)
        table["openapi.example.com"] = socket.gaierror(7, "x")
        with self.assertRaises(socket.gaierror):
            sock.getaddrinfo("openapi.example.com", 443, 0, socket.SOCK_STREAM)
        self.assertEqual(dns.stats()["fallbacks"], 0)

    def test_cache_older_than_seven_days_is_not_used(self):
        table = {"api.upbit.com": ["13.1.2.3"]}
        sock = self.install(table)
        sock.getaddrinfo("api.upbit.com", 443, 0, socket.SOCK_STREAM)
        table["api.upbit.com"] = socket.gaierror(7, "x")
        self.now[0] += dns.MAX_AGE_SECONDS + 1
        with self.assertRaises(socket.gaierror):
            sock.getaddrinfo("api.upbit.com", 443, 0, socket.SOCK_STREAM)

    def test_only_plain_tcp_lookups_get_the_fallback(self):
        table = {"api.upbit.com": ["13.1.2.3", "2406:da12::1"]}
        sock = self.install(table)
        sock.getaddrinfo("api.upbit.com", 443, 0, socket.SOCK_STREAM)
        table["api.upbit.com"] = socket.gaierror(7, "x")
        with self.assertRaises(socket.gaierror):
            sock.getaddrinfo("api.upbit.com", 443, 0, socket.SOCK_DGRAM)
        with self.assertRaises(socket.gaierror):
            sock.getaddrinfo("api.upbit.com", "https", 0, socket.SOCK_STREAM)
        v4 = sock.getaddrinfo("api.upbit.com", 443, socket.AF_INET, socket.SOCK_STREAM)
        self.assertEqual([r[4] for r in v4], [("13.1.2.3", 443)])
        v6 = sock.getaddrinfo("api.upbit.com", "443", socket.AF_INET6, 0)
        self.assertEqual(v6[0][4], ("2406:da12::1", 443, 0, 0))

    def test_cache_survives_a_restart(self):
        table = {"api.upbit.com": ["13.1.2.3"]}
        sock = self.install(table)
        sock.getaddrinfo("api.upbit.com", 443, 0, socket.SOCK_STREAM)
        self.assertEqual(json.loads(Path(self.path).read_text())["hosts"]["api.upbit.com"]["ips"], ["13.1.2.3"])
        dns.uninstall()
        sock2 = self.install({"api.upbit.com": socket.gaierror(7, "x")})
        self.assertEqual(sock2.getaddrinfo("api.upbit.com", 443, 0, socket.SOCK_STREAM)[0][4], ("13.1.2.3", 443))

    def test_install_is_idempotent_and_host_name_is_case_and_dot_insensitive(self):
        table = {"api.upbit.com": ["13.1.2.3"]}
        sock = self.install(table)
        dns.install(sock, path=self.path, clock=lambda: self.now[0])
        sock.getaddrinfo("API.UPBIT.COM.", 443, 0, socket.SOCK_STREAM)
        table["api.upbit.com"] = socket.gaierror(7, "x")
        self.assertEqual(sock.getaddrinfo("api.upbit.com", 443, 0, socket.SOCK_STREAM)[0][4], ("13.1.2.3", 443))

    def test_reporter_is_rate_limited_and_never_breaks_the_lookup(self):
        table = {"api.upbit.com": ["13.1.2.3"]}
        sock = self.install(table)
        rows = []
        dns.bind_reporter(lambda code, message: rows.append((code, message)), "api.upbit.com")
        dns._STATE["reported_at_by"] = {}
        sock.getaddrinfo("api.upbit.com", 443, 0, socket.SOCK_STREAM)
        table["api.upbit.com"] = socket.gaierror(7, "x")
        for _ in range(5):
            sock.getaddrinfo("api.upbit.com", 443, 0, socket.SOCK_STREAM)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0][0], "UPBIT_DNS_LAST_GOOD_V0700")
        dns.bind_reporter(lambda code, message: 1 / 0, "api.upbit.com")
        dns._STATE["reported_at_by"] = {}
        self.assertTrue(sock.getaddrinfo("api.upbit.com", 443, 0, socket.SOCK_STREAM))

    def test_real_socket_module_install_and_restore(self):
        original = socket.getaddrinfo
        try:
            dns.install(socket, path=self.path)
            self.assertTrue(getattr(socket.getaddrinfo, "_artitrade_v0700", False))
            self.assertTrue(socket.getaddrinfo("127.0.0.1", 80, 0, socket.SOCK_STREAM))
        finally:
            dns.uninstall()
            self.assertIs(socket.getaddrinfo, original)


if __name__ == "__main__":
    unittest.main()
