"""0.7.5 (#194): automatic fallback of the coin feed to Android's WebView (Chrome network stack) while the direct path is dead.

Evidence (coin export 2026-11-29 17:22, app 0.7.4): every one of 13+ addresses of api.upbit.com accepts the TCP connection but never answers the TLS
handshake of the Python client AND of the Java client (HttpsURLConnection); the phone's Chrome gets the same API at once. Address rotation (0.7.4) did not help
because all addresses behave the same, so the refusal depends on the CLIENT, not on an address.

What this does (public market data only, no key, no account, no order):
  * `UpbitPublicClient.get` (REST) and `websockets.sync.client.connect` (the public websocket) are wrapped. While the transport is OFF both call the unchanged
    originals. While it is ON they go through `WebTransportV0750` (a hidden WebView loaded on https://api.upbit.com, same-origin fetch / WebSocket).
  * A controller thread switches ON when the coin feed has been silent for SWITCH_ON_AFTER seconds AND the WebView can fetch a small public URL, and switches OFF
    again when the direct path completes a TLS handshake (checked every RECHECK_EVERY seconds). Every switch is written to the coin issue list as
    `UPBIT_WEB_TRANSPORT_V0750`; a failing WebView probe is recorded too (that would mean the refusal depends on the app, not on the client library).
  * Nothing else changes: the vendor engine, freshness rules, ledgers, strategies and the stock feed are untouched; a failure in this module always falls back to the original path.
"""
from __future__ import annotations

import json
import threading
import time
from urllib.parse import urlencode

VERSION = "WEB_TRANSPORT_V0750"
SWITCH_ON_AFTER = 90.0
RECHECK_EVERY = 300.0
PROBE_PATH = "/v1/ticker?markets=KRW-BTC"
CLOSED = "\x00CLOSED"
_STATE = {"on": False, "installed": False, "backend": None, "since": 0.0, "switches": 0, "last_probe_error": "", "reporter": None, "thread": None}
_LOCK = threading.RLock()


# ------------------------------------------------------------------ backend (Chaquopy -> Java)
class JavaBackend:
    """Thin adapter over com.artitrade.mobile.WebTransportV0750 (static methods)."""

    def __init__(self):
        from com.chaquo.python import Python
        from java import jclass
        self._cls = jclass("com.artitrade.mobile.WebTransportV0750")
        self._app = Python.getPlatform().getApplication()

    def ready(self, timeout_ms=20000):
        return str(self._cls.ready(self._app, int(timeout_ms)))

    def fetch(self, path, timeout_ms):
        return str(self._cls.fetch(path, int(timeout_ms)))

    def ws_open(self, path, timeout_ms):
        return int(self._cls.wsOpen(path, int(timeout_ms)))

    def ws_send(self, ws_id, text):
        self._cls.wsSend(int(ws_id), text)

    def ws_poll(self, ws_id, timeout_ms):
        return str(self._cls.wsPoll(int(ws_id), int(timeout_ms)))

    def ws_close(self, ws_id):
        self._cls.wsClose(int(ws_id))


def backend():
    with _LOCK:
        if _STATE["backend"] is None:
            _STATE["backend"] = JavaBackend()
        return _STATE["backend"]


def is_on():
    return bool(_STATE["on"])


def _report(message):
    reporter = _STATE.get("reporter")
    if reporter:
        try:
            reporter("UPBIT_WEB_TRANSPORT_V0750", message)
        except Exception:
            pass


# ------------------------------------------------------------------ REST
def rest_get(path, params=None, timeout_ms=15000, be=None):
    """GET through the WebView; returns the decoded JSON or raises like the direct client (RuntimeError / TimeoutError)."""
    be = be or backend()
    target = path + ("?" + urlencode(params) if params else "")
    reply = json.loads(be.fetch(target, timeout_ms))
    if "e" in reply:
        if reply["e"] == "TIMEOUT":
            raise TimeoutError("WEB_TRANSPORT_TIMEOUT")
        raise RuntimeError("WEB_TRANSPORT_" + str(reply["e"])[:60])
    status = int(reply.get("s", 0))
    if status == 418:
        raise RuntimeError("UPBIT_IP_TEMP_BLOCKED_418")
    if status == 429:
        raise RuntimeError("UPBIT_RATE_LIMIT_429")
    if status != 200:
        raise RuntimeError("UPBIT_HTTP_%d" % status)
    return json.loads(reply.get("b") or "null")


# ------------------------------------------------------------------ websocket (same surface the vendor loop uses: send / recv(timeout) / context manager)
class WebSocketConnection:
    def __init__(self, ws_id, be):
        self._id, self._be, self._closed = ws_id, be, False

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()
        return False

    def send(self, message):
        if self._closed:
            raise ConnectionError("WEB_TRANSPORT_WS_CLOSED")
        self._be.ws_send(self._id, message if isinstance(message, str) else bytes(message).decode("utf-8"))

    def recv(self, timeout=None):
        if self._closed:
            raise ConnectionError("WEB_TRANSPORT_WS_CLOSED")
        text = self._be.ws_poll(self._id, int(max(0.05, float(timeout if timeout is not None else 1.0)) * 1000))
        if text == CLOSED:
            self._closed = True
            raise ConnectionError("WEB_TRANSPORT_WS_CLOSED")
        if text == "":
            raise TimeoutError("timed out waiting for a frame")
        return text

    def close(self):
        if not self._closed:
            self._closed = True
            try:
                self._be.ws_close(self._id)
            except Exception:
                pass


def ws_connect(path="/websocket/v1", open_timeout=10.0, be=None):
    be = be or backend()
    ws_id = be.ws_open(path, int(float(open_timeout) * 1000))
    if ws_id < 0:
        raise TimeoutError("WEB_TRANSPORT_WS_NOT_OPENED")
    return WebSocketConnection(ws_id, be)


# ------------------------------------------------------------------ install: wrap the vendor REST client and the websocket connect
def install(d_upbit, ws_client_module=None):
    """Idempotent. While the transport is OFF both wrappers call the originals untouched."""
    with _LOCK:
        if _STATE["installed"]:
            return True
        if ws_client_module is None:
            import websockets.sync.client as ws_client_module
        client = d_upbit.UpbitPublicClient
        original_get = client.get
        original_connect = ws_client_module.connect

        def get(self, path, params=None):
            if _STATE["on"]:
                try:
                    self._pace(path)
                except Exception:
                    pass
                return rest_get(path, params)
            return original_get(self, path, params)

        def connect(uri, *args, **kwargs):
            if _STATE["on"] and str(uri).startswith("wss://api.upbit.com/"):
                return ws_connect(str(uri)[len("wss://api.upbit.com"):], kwargs.get("open_timeout", 10.0))
            return original_connect(uri, *args, **kwargs)

        client.get = get
        ws_client_module.connect = connect
        _STATE["installed"] = True
        return True


# ------------------------------------------------------------------ controller
def web_probe(be=None):
    """True when the WebView can fetch a small public URL (also loads the WebView on first use)."""
    be = be or backend()
    ready = be.ready()
    if ready != "ok":
        _STATE["last_probe_error"] = ready
        return False
    try:
        rest_get(PROBE_PATH, None, 12000, be)
        _STATE["last_probe_error"] = ""
        return True
    except Exception as exc:
        _STATE["last_probe_error"] = type(exc).__name__ + ":" + str(exc)[:60]
        return False


def decide(on, silent_seconds, since_switch, direct_ok, web_ok, last_web_fail_age):
    """Pure decision: 'on', 'off' or None. `direct_ok`/`web_ok` are callables evaluated only when needed."""
    if not on:
        if silent_seconds < SWITCH_ON_AFTER or last_web_fail_age < 120.0:
            return None
        return "on" if web_ok() else "web_failed"
    if since_switch >= RECHECK_EVERY and direct_ok():
        return "off"
    return None


def _loop(runner, report, direct_ok, web_ok, clock=time.monotonic, sleep=None):
    wait = sleep or runner.stop_event.wait
    born = clock()
    last_fail = -1e9
    while not runner.stop_event.is_set():
        try:
            last_live = float(getattr(runner, "last_live", 0.0) or 0.0)
            silent = clock() - (last_live if last_live > 0 else born)
            action = decide(_STATE["on"], silent, clock() - _STATE["since"], direct_ok, web_ok, clock() - last_fail)
            if action == "on":
                _STATE.update({"on": True, "since": clock()})
                _STATE["switches"] += 1
                report("UPBIT_WEB_TRANSPORT_V0750", "ON: direct path silent %.0f s, WebView transport carries REST and websocket" % silent)
            elif action == "off":
                _STATE.update({"on": False, "since": clock()})
                _STATE["switches"] += 1
                report("UPBIT_WEB_TRANSPORT_V0750", "OFF: direct TLS works again")
            elif action == "web_failed":
                last_fail = clock()
                report("UPBIT_WEB_TRANSPORT_V0750", "WebView probe failed (%s): the refusal is not specific to the client library" % _STATE["last_probe_error"])
        except Exception:
            pass
        if wait(20.0):
            break


def direct_tls_ok(host="api.upbit.com"):
    """One TLS handshake of the normal Python stack (timing only, nothing is sent)."""
    import socket
    import net_diag_v0720 as diag
    try:
        ip = socket.getaddrinfo(host, 443, socket.AF_INET, socket.SOCK_STREAM)[0][4][0]
    except Exception:
        return False
    return diag.probe_tls(ip, host, False, 6.0).startswith("ok")


def start(runner, report):
    """One controller thread per process."""
    thread = _STATE.get("thread")
    if thread is not None and thread.is_alive():
        return False
    _STATE["reporter"] = report
    thread = threading.Thread(target=_loop, args=(runner, report, direct_tls_ok, web_probe), name="artitrade-web-transport-v0750", daemon=True)
    _STATE["thread"] = thread
    thread.start()
    return True


def reset_for_test():
    with _LOCK:
        _STATE.update({"on": False, "installed": False, "backend": None, "since": 0.0, "switches": 0, "last_probe_error": "", "reporter": None, "thread": None})
