"""0.7.4: while the feed is silent the known addresses of the exchange host are handed out in a rotating order (export 2026-11-29 16:56: TCP connects, TLS never answers on the first addresses)."""
from __future__ import annotations

import socket
import tempfile
import types
import unittest
from pathlib import Path

import dns_last_good_v0700 as dns


def fake(table):
    def getaddrinfo(host, port, family=0, type=0, proto=0, flags=0):
        row = table[host]
        if isinstance(row, Exception):
            raise row
        if not str(port).isdigit():
            raise socket.gaierror(-8, "service not known")
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (ip, int(port))) for ip in row]
    return types.SimpleNamespace(getaddrinfo=getaddrinfo, gaierror=socket.gaierror, AF_INET=socket.AF_INET, AF_INET6=socket.AF_INET6,
                                 AF_UNSPEC=socket.AF_UNSPEC, SOCK_STREAM=socket.SOCK_STREAM, SOCK_DGRAM=socket.SOCK_DGRAM)


class Rotation(unittest.TestCase):
    def setUp(self):
        dns.uninstall()
        self.tmp = tempfile.TemporaryDirectory()
        self.silent = [False]
        self.table = {"api.upbit.com": ["1.1.1.1", "2.2.2.2", "3.3.3.3"], "api.kiwoom.com": ["9.9.9.9"]}
        self.sock = fake(self.table)
        dns.install(self.sock, path=str(Path(self.tmp.name) / "c.json"))
        dns.bind_silence("api.upbit.com", lambda: self.silent[0])

    def tearDown(self):
        dns.uninstall()
        self.tmp.cleanup()

    def first(self):
        return self.sock.getaddrinfo("api.upbit.com", 443, 0, socket.SOCK_STREAM)[0][4][0]

    def test_healthy_feed_keeps_the_system_order(self):
        self.assertEqual([self.first() for _ in range(4)], ["1.1.1.1"] * 4)
        self.assertEqual(dns.stats()["rotated"], 0)

    def test_silent_feed_walks_through_every_address_and_returns_to_normal(self):
        self.first()                                  # remembered while healthy
        self.silent[0] = True
        self.assertEqual([self.first() for _ in range(6)], ["1.1.1.1", "2.2.2.2", "3.3.3.3", "1.1.1.1", "2.2.2.2", "3.3.3.3"])
        self.silent[0] = False
        self.assertEqual(self.first(), "1.1.1.1")

    def test_cached_addresses_join_the_rotation_and_other_hosts_are_untouched(self):
        self.first()
        self.table["api.upbit.com"] = ["1.1.1.1"]     # the resolver now hands out one address only
        self.silent[0] = True
        self.assertEqual({self.first() for _ in range(3)}, {"1.1.1.1", "2.2.2.2", "3.3.3.3"})
        self.assertEqual(self.sock.getaddrinfo("api.kiwoom.com", 443, 0, socket.SOCK_STREAM)[0][4][0], "9.9.9.9")

    def test_ports_and_non_stream_lookups_are_kept(self):
        self.silent[0] = True
        self.assertEqual(self.sock.getaddrinfo("api.upbit.com", 443, 0, socket.SOCK_STREAM)[0][4][1], 443)
        with self.assertRaises(socket.gaierror):                # service names are passed through untouched (no invented answer)
            self.sock.getaddrinfo("api.upbit.com", "https", 0, socket.SOCK_STREAM)

    def test_runtime_binds_the_silence_probe(self):
        text = (Path(__file__).resolve().parents[1] / "app/src/main/python/android_runtime_v078.py").read_text(encoding="utf-8")
        self.assertIn("bind_silence('api.upbit.com',_upbit_silent)", text)


if __name__ == "__main__":
    unittest.main()
