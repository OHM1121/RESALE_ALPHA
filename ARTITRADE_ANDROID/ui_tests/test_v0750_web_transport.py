"""0.7.5: automatic WebView fallback of the public coin feed (export 2026-11-29 17:22: every address refuses the TLS handshake of the Python and the Java client, Chrome gets through)."""
from __future__ import annotations

import json
import threading
import types
import unittest
from pathlib import Path

import web_transport_v0750 as wt

SRC = Path(__file__).resolve().parents[1] / "app/src/main/python"
JAVA = Path(__file__).resolve().parents[1] / "app/src/main/java/com/artitrade/mobile/WebTransportV0750.java"


class FakeBackend:
    def __init__(self):
        self.ready_result, self.fetched, self.frames, self.sent, self.closed, self.reply = "ok", [], [], [], [], None
        self.open_id = 7

    def ready(self, timeout_ms=20000):
        return self.ready_result

    def fetch(self, path, timeout_ms):
        self.fetched.append(path)
        return self.reply or json.dumps({"s": 200, "b": json.dumps([{"market": "KRW-BTC", "trade_price": 1}])})

    def ws_open(self, path, timeout_ms):
        self.opened = path
        return self.open_id

    def ws_send(self, i, text):
        self.sent.append((i, text))

    def ws_poll(self, i, timeout_ms):
        return self.frames.pop(0) if self.frames else ""

    def ws_close(self, i):
        self.closed.append(i)


class Base(unittest.TestCase):
    def setUp(self):
        wt.reset_for_test()
        self.be = FakeBackend()
        wt._STATE["backend"] = self.be

    def tearDown(self):
        wt.reset_for_test()


class Rest(Base):
    def test_get_decodes_json_and_maps_exchange_errors(self):
        self.assertEqual(wt.rest_get("/v1/ticker", {"markets": "KRW-BTC"})[0]["market"], "KRW-BTC")
        self.assertEqual(self.be.fetched, ["/v1/ticker?markets=KRW-BTC"])
        for reply, exc in (({"s": 429, "b": ""}, "RATE_LIMIT"), ({"s": 418, "b": ""}, "TEMP_BLOCKED"), ({"s": 500, "b": ""}, "HTTP_500"), ({"e": "TypeError: Failed to fetch"}, "WEB_TRANSPORT")):
            self.be.reply = json.dumps(reply)
            with self.assertRaises(RuntimeError) as ctx:
                wt.rest_get("/v1/ticker")
            self.assertIn(exc, str(ctx.exception))
        self.be.reply = json.dumps({"e": "TIMEOUT"})
        with self.assertRaises(TimeoutError):
            wt.rest_get("/v1/ticker")


class WebSocket(Base):
    def test_surface_matches_what_the_vendor_loop_uses(self):
        with wt.ws_connect("/websocket/v1", 5.0) as ws:
            ws.send('[{"ticket":"x"}]')
            self.be.frames = ['{"type":"ticker"}']
            self.assertEqual(ws.recv(timeout=.75), '{"type":"ticker"}')
            with self.assertRaises(TimeoutError):
                ws.recv(timeout=.75)
            self.be.frames = [wt.CLOSED]
            with self.assertRaises(ConnectionError):
                ws.recv(timeout=.75)
        self.assertEqual(self.be.sent, [(7, '[{"ticket":"x"}]')])
        self.assertEqual(self.be.closed, [])                      # already closed by the page: nothing more to close
        self.be.open_id = -1
        with self.assertRaises(TimeoutError):
            wt.ws_connect()


class Install(Base):
    def make(self):
        calls = []

        class Client:
            def _pace(self, path):
                calls.append(("pace", path))

            def get(self, path, params=None):
                calls.append(("direct", path))
                return "direct"
        d_upbit = types.SimpleNamespace(UpbitPublicClient=Client)
        ws_mod = types.SimpleNamespace(connect=lambda uri, *a, **k: ("direct-ws", uri))
        wt.install(d_upbit, ws_mod)
        return Client(), ws_mod, calls

    def test_off_uses_the_originals_on_uses_the_webview(self):
        client, ws_mod, calls = self.make()
        self.assertEqual(client.get("/v1/ticker"), "direct")
        self.assertEqual(ws_mod.connect("wss://api.upbit.com/websocket/v1"), ("direct-ws", "wss://api.upbit.com/websocket/v1"))
        wt._STATE["on"] = True
        self.assertEqual(client.get("/v1/ticker", {"markets": "KRW-BTC"})[0]["market"], "KRW-BTC")
        self.assertIn(("pace", "/v1/ticker"), calls)
        self.assertIsInstance(ws_mod.connect("wss://api.upbit.com/websocket/v1", open_timeout=10), wt.WebSocketConnection)
        self.assertEqual(self.be.opened, "/websocket/v1")
        self.assertEqual(ws_mod.connect("wss://other.example/ws"), ("direct-ws", "wss://other.example/ws"))   # only the exchange host is ever redirected

    def test_install_is_idempotent(self):
        client, ws_mod, calls = self.make()
        first = client.get
        self.assertTrue(wt.install(types.SimpleNamespace(UpbitPublicClient=type(client)), ws_mod))
        self.assertIs(client.get.__func__ if hasattr(client.get, "__func__") else client.get, first.__func__ if hasattr(first, "__func__") else first)


class Controller(Base):
    def test_decide(self):
        yes, no = (lambda: True), (lambda: False)
        self.assertIsNone(wt.decide(False, 10, 0, no, yes, 1e9))              # feed alive
        self.assertEqual(wt.decide(False, 200, 0, no, yes, 1e9), "on")
        self.assertEqual(wt.decide(False, 200, 0, no, no, 1e9), "web_failed")
        self.assertIsNone(wt.decide(False, 200, 0, no, yes, 30))              # a failed probe is not repeated at once
        self.assertIsNone(wt.decide(True, 500, 100, yes, yes, 1e9))           # too early to re-check the direct path
        self.assertEqual(wt.decide(True, 500, 400, yes, yes, 1e9), "off")
        self.assertIsNone(wt.decide(True, 500, 400, no, yes, 1e9))

    def run_loop(self, silent_for, direct, web, steps, healthy=False):
        rows, clock = [], [1000.0]
        runner = types.SimpleNamespace(stop_event=threading.Event(), last_live=clock[0] - silent_for)
        n = [0]

        def sleep(_):
            n[0] += 1
            clock[0] += 200.0
            if healthy:
                runner.last_live = clock[0]               # quotes keep arriving
            if n[0] >= steps:
                runner.stop_event.set()
            return runner.stop_event.is_set()
        wt._loop(runner, lambda c, m: rows.append(m), lambda: direct, lambda: web, clock=lambda: clock[0], sleep=sleep)
        return rows

    def test_switches_on_when_silent_and_webview_works(self):
        rows = self.run_loop(200, False, True, 2)
        self.assertEqual(len(rows), 1)
        self.assertTrue(rows[0].startswith("ON"))
        self.assertTrue(wt.is_on())

    def test_switches_back_when_the_direct_path_recovers(self):
        wt._STATE.update({"on": True, "since": 0.0})
        rows = self.run_loop(10, True, True, 2, healthy=True)
        self.assertTrue(rows and rows[0].startswith("OFF"))
        self.assertFalse(wt.is_on())

    def test_failed_webview_probe_is_reported_not_hidden(self):
        wt._STATE["last_probe_error"] = "ERR:page_load_timeout"
        rows = self.run_loop(200, False, False, 3)
        self.assertTrue(rows and rows[0].startswith("WebView probe failed (ERR:page_load_timeout)"))
        self.assertFalse(wt.is_on())

    def test_healthy_feed_never_switches(self):
        self.assertEqual(self.run_loop(5, False, True, 3, healthy=True), [])


class Wiring(unittest.TestCase):
    def test_runtime_installs_and_starts_the_transport(self):
        text = (SRC / "android_runtime_v078.py").read_text(encoding="utf-8")
        self.assertIn("_web_transport_v0750.install(_v081_upbit)", text)
        self.assertIn("_wt.start(self,", text)
        self.assertLess(text.index("_web_transport_v0750.install(_v081_upbit)"), text.index("_V0700_UNIVERSE_PREV=_v081_upbit.UpbitPaperRunner._universe"))

    def test_java_class_is_pinned_to_the_public_exchange_origin(self):
        j = JAVA.read_text(encoding="utf-8")
        self.assertIn('ORIGIN = "https://api.upbit.com"', j)
        self.assertIn('path.startsWith("/v1/")', j)
        self.assertIn('path.startsWith("/websocket/")', j)
        for forbidden in ("Authorization", "access_key", "secret", "BrokerSecretStore", "/v1/orders", "jwt"):
            self.assertNotIn(forbidden, j)


if __name__ == "__main__":
    unittest.main()
