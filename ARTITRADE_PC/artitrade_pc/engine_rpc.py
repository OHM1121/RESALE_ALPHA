"""Subprocess engine isolation (0.3.19): runs the Python trading engine in its own OS process
so the PySide6 GUI process has 0% Python GIL contention — matching Android's Java-UI / Python-Engine split.

Protocol: 127.0.0.1 loopback TCP, 4-byte big-endian length prefix + UTF-8 JSON, authenticated with a per-launch
128-bit random token. Parent-PID watchdog guarantees zero orphan worker processes if the GUI exits unexpectedly."""
from __future__ import annotations

import json
import os
import secrets as _secrets
import socket
import socketserver
import struct
import subprocess
import sys
import threading
import time
import traceback

from .host import FreshStartRequired


class _PreEncoded:
    """0.3.34: a result already turned into JSON bytes once (the screen records, 561 KB, and the 2 s snapshot) -
    the handler splices the bytes into the frame instead of encoding the same tree again for every request."""
    __slots__ = ("raw",)

    def __init__(self, raw: bytes):
        self.raw = raw


def _encode(obj) -> bytes:
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


def _send_frame(sock: socket.socket, obj: dict) -> None:
    res = obj.get("result") if isinstance(obj, dict) else None
    if isinstance(res, _PreEncoded):
        raw = b'{"ok":true,"result":' + res.raw + b'}'
    else:
        raw = _encode(obj)
    sock.sendall(struct.pack(">I", len(raw)) + raw)


def _recv_exact(sock: socket.socket, n: int) -> bytes:
    buf = bytearray()
    while len(buf) < n:
        chunk = sock.recv(n - len(buf))
        if not chunk:
            raise EOFError("rpc connection closed")
        buf.extend(chunk)
    return bytes(buf)


def _recv_frame(sock: socket.socket) -> dict:
    hdr = _recv_exact(sock, 4)
    (n,) = struct.unpack(">I", hdr)
    if n > 128 * 1024 * 1024:
        raise ValueError("rpc frame too large")
    return json.loads(_recv_exact(sock, n).decode("utf-8"))


def _pid_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    if os.name == "nt":
        try:
            import ctypes
            SYNCHRONIZE = 0x00100000
            h = ctypes.windll.kernel32.OpenProcess(SYNCHRONIZE, False, int(pid))
            if not h:
                return False
            try:
                return ctypes.windll.kernel32.WaitForSingleObject(h, 0) == 0x00000102  # WAIT_TIMEOUT
            finally:
                ctypes.windll.kernel32.CloseHandle(h)
        except Exception:
            return True
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def _clean_worker_env() -> dict:
    env = dict(os.environ)
    env["PYTHONUTF8"] = "1"
    env["PYINSTALLER_RESET_ENVIRONMENT"] = "1"
    for k in ("_MEIPASS2", "PYTHONHOME", "PYTHONPATH"):
        env.pop(k, None)
    return env


def run_worker(token: str, ppid: int = 0) -> int:
    """Entry point for `--engine-worker`: runs EngineHost + Bridge in an isolated process."""
    if os.name == "nt":
        try:
            import asyncio as _aio
            if hasattr(_aio, "WindowsSelectorEventLoopPolicy"):
                _aio.set_event_loop_policy(_aio.WindowsSelectorEventLoopPolicy())
        except Exception:
            pass
    from .secrets_store import Secrets
    from .host import EngineHost
    from .bridge import Bridge

    sec = Secrets()
    host = EngineHost(sec)
    bridge = Bridge(host)
    state = {"boot": "idle", "pct": 5, "stage": "엔진 워커 준비 중…", "err": "", "fresh": False}
    state_lock = threading.Lock()
    rec_cache = {"etag": "", "data": None, "at": 0.0}
    rec_gen = [0]
    rec_lock = threading.Lock()
    recheck_lock = threading.Lock()
    snap_cache = {"data": None, "at": 0.0}
    snap_cache_lock = threading.Lock()
    stop_evt = threading.Event()

    def _invalidate_records():
        """Lock-free cache invalidation so fast RPCs (strategy_pause, manual_paper_sell, etc.) never block behind a slow hub_records_ui scan."""
        rec_gen[0] += 1
        rec_cache["at"] = 0.0

    def _fallback_live_snapshot(err_text: str = "") -> dict:
        """Zero-I/O in-memory fallback snapshot directly from android_live_bridge._RUNTIME when full snapshot() errors/blocks on G:."""
        out = {"ok": True, "started": bool(host.started), "engine_initialized": bool(host.started), "_snap_fallback": True}
        if err_text:
            out["_snap_error"] = err_text[:200]
        try:
            import android_live_bridge as _alb
            rt = getattr(_alb, "_RUNTIME", None)
            if rt is not None:
                now_m = time.monotonic()
                cr = getattr(rt, "coin_runner", None)
                sr = getattr(rt, "stock_runner", None)
                q_ts = float(getattr(cr, "_last_ws_quote", 0) or 0) if cr else 0.0
                f_ts = float(getattr(cr, "_ws_last_frame", 0) or 0) if cr else 0.0
                c_on = bool(cr is not None and getattr(cr, "_ws_connected", False) and f_ts > 0 and 0 <= now_m - f_ts <= 20.0 and q_ts > 0 and 0 <= now_m - q_ts <= 20.0)
                s_on = bool(sr is not None and getattr(sr, "_confirmed_ws_session", False))
                out["started"] = bool(getattr(rt, "started", host.started))
                out["engine_initialized"] = out["started"]
                out["coin"] = {"connected": c_on, "status": str(getattr(cr, "status", "") or "") if cr else ""}
                out["stock"] = {"connected": s_on, "status": str(getattr(sr, "status", "") or "") if sr else ""}
                out["stock_feed"] = {
                    "ws_session_confirmed": s_on,
                    "subscribed": len(getattr(sr, "subscriptions", []) or []) if sr else 0,
                    "receive_queue_depth": getattr(sr, "_feed_message_queue", None).qsize() if sr is not None and getattr(sr, "_feed_message_queue", None) is not None else 0,
                    "receive_max_lag_ms": round(float(getattr(sr, "_feed_lag_max_ms", 0) or 0), 1) if sr else 0.0,
                }
                out["startup_preload_v081"] = {
                    "updated_at_ms": int(time.time() * 1000),
                    "engine_initialized": out["started"],
                    "coin": {"ws_ready": c_on, "subscriptions_requested": len(getattr(cr, "tracked", []) or []) if cr else 0},
                    "stock": {"ws_ready": s_on, "subscriptions": len(getattr(sr, "subscriptions", []) or []) if sr else 0},
                }
        except Exception:
            pass
        return out

    def _get_snapshot_cached():
        now = time.monotonic()
        cached = snap_cache["data"]
        if cached is not None and (now - snap_cache["at"]) < 2.0:
            return cached
        with snap_cache_lock:
            now = time.monotonic()
            if snap_cache["data"] is not None and (now - snap_cache["at"]) < 2.0:
                return snap_cache["data"]
            res = bridge.snapshot()
            if not isinstance(res, dict) or res.get("error"):
                err_txt = f"{res.get('error', '')} {res.get('detail', '')}".strip() if isinstance(res, dict) else "INVALID_SNAPSHOT"
                res = _fallback_live_snapshot(err_txt)
            res = _PreEncoded(_encode(res))                 # 0.3.34: encoded once per 2 s, not once per screen request
            snap_cache["data"] = res
            snap_cache["at"] = time.monotonic()
            return res

    def _on_stage(pct, text):
        with state_lock:
            state["pct"] = int(pct or 0)
            state["stage"] = str(text or "")

    def _start_bg():
        with state_lock:
            if state["boot"] in ("starting", "ready"):
                return
            state["boot"] = "starting"; state["err"] = ""; state["fresh"] = False
        try:
            host.start(on_stage=_on_stage)
            with state_lock:
                state["boot"] = "ready"; state["pct"] = 85; state["stage"] = "엔진 기동 완료 · 화면 데이터 준비 중…"
            threading.Thread(target=lambda: _get_records_cached("", force=False), name="worker-rec-warm", daemon=True).start()
        except FreshStartRequired as e:
            with state_lock:
                state["boot"] = "fresh"; state["fresh"] = True; state["err"] = str(e)
        except Exception as e:
            with state_lock:
                state["boot"] = "error"; state["err"] = f"{type(e).__name__}: {e}"

    def _get_records_cached(client_etag: str = "", force: bool = False):
        import hashlib
        with rec_lock:
            now = time.monotonic()
            if force or rec_cache["data"] is None or (now - rec_cache["at"] >= 40.0):
                gen_before = rec_gen[0]
                data = bridge.hub_records_ui()
                raw = _encode(data)
                rec_cache["etag"] = hashlib.sha256(raw).hexdigest()[:20]
                rec_cache["data"] = data
                rec_cache["raw"] = raw                      # 0.3.34: the same bytes go to the screen - no second encode of 561 KB
                rec_cache["at"] = time.monotonic() if rec_gen[0] == gen_before else 0.0
            if client_etag and client_etag == rec_cache["etag"]:
                return {"unchanged": True, "etag": rec_cache["etag"]}
            return _PreEncoded(b'{"unchanged":false,"etag":' + _encode(rec_cache["etag"]) + b',"records":' + rec_cache["raw"] + b'}')

    def _dispatch(method: str, args: list):
        if method == "ping":
            return {"ok": True, "started": bool(host.started)}
        if method == "start_async":
            threading.Thread(target=_start_bg, name="worker-start", daemon=True).start()
            return {"ok": True}
        if method == "boot_status":
            with state_lock:
                return dict(state, started=bool(host.started))
        if method == "stop":
            host.stop()
            return {"ok": True}
        if method == "recheck":
            if not recheck_lock.acquire(blocking=False):     # 0.3.34: a slow recheck is still running - never stack a second full ledger scan on top of it
                return {"ok": True, "result": {"busy": True}}
            try: host.recheck()
            finally: recheck_lock.release()
            return {"ok": True}
        if method == "live_keys":      # read from the protected file here: keys never travel between the processes
            from . import live
            res = live.new_keys(Secrets().get()); _invalidate_records()
            return {"ok": res is not None, "links": res or {}}
        if method == "snapshot":
            return _get_snapshot_cached()
        if method == "hub_records_ui":
            _get_records_cached("", force=True)
            return _PreEncoded(rec_cache.get("raw") or b"{}")
        if method == "hub_records_ui_if_changed":
            cetag = str(args[0] or "") if args else ""
            force = bool(args[1]) if len(args) > 1 else False
            return _get_records_cached(cetag, force=force)
        if method == "price_snapshot":
            return bridge.price_snapshot()
        if method == "score_snapshot":
            return bridge.score_snapshot()
        if method == "manual_paper_sell":
            res = bridge.manual_paper_sell(args[0])
            _invalidate_records()
            return res
        if method == "strategy_pause":
            req = args[0] if args else {}
            res = bridge.strategy_pause(req)
            if isinstance(req, dict) and req.get("op") == "set":
                _invalidate_records()
            return res
        if method == "gmo_immediate_buy":
            res = bridge.gmo_immediate_buy(args[0])
            _invalidate_records()
            return res
        if method == "set_trend_manual":
            return bridge.set_trend_manual(args[0], args[1])
        if method == "set_live":
            return bridge.set_live(args[0], args[1])
        if method == "operation_snapshot":
            return bridge.operation_snapshot()
        if method == "operation_settings":
            return bridge.operation_settings()
        if method == "apply_operation":
            res = bridge.apply_operation(args[0])
            _invalidate_records()
            return res
        if method == "export_bundle":
            return bridge.export_bundle(*args)
        if method == "call_raw":
            return bridge._call(args[0], *args[1:])
        if method == "shutdown":
            stop_evt.set()
            return {"ok": True}
        return {"ok": False, "error": f"UNKNOWN_METHOD:{method}"}

    class _Handler(socketserver.BaseRequestHandler):
        def handle(self):
            try:
                self.request.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
                req = _recv_frame(self.request)
                if req.get("token") != token:
                    _send_frame(self.request, {"ok": False, "error": "UNAUTHORIZED"})
                    return
                res = _dispatch(str(req.get("method") or ""), list(req.get("args") or []))
                _send_frame(self.request, {"ok": True, "result": res})
            except Exception as e:
                try:
                    _send_frame(self.request, {"ok": False, "error": f"{type(e).__name__}: {e}"})
                except Exception:
                    pass

    class _Server(socketserver.ThreadingTCPServer):
        allow_reuse_address = True
        daemon_threads = True
        request_queue_size = 128          # 0.3.32: the default backlog of 5 overflowed while the engine was busy -> WinError 10061 shown as "engine start blocked"

    srv = _Server(("127.0.0.1", 0), _Handler)
    port = srv.server_address[1]
    threading.Thread(target=srv.serve_forever, kwargs={"poll_interval": 0.25}, name="rpc-srv", daemon=True).start()
    print(f"ARTITRADE_WORKER_READY {port}", flush=True)

    while not stop_evt.is_set():
        if ppid > 0 and not _pid_alive(ppid):
            break
        stop_evt.wait(1.5)
    try:
        host.stop()
    except Exception:
        pass
    try:
        srv.shutdown()
    except Exception:
        pass
    return 0


class _RpcClient:
    def __init__(self, port: int, token: str):
        self.port, self.token = port, token

    CONNECT_RETRIES = 8                   # 0.3.32: a busy engine may refuse / reset a connection for a moment; that is not a failed start
    CONNECT_PAUSE = 0.25

    def _call_once(self, method: str, args, timeout: float):
        with socket.create_connection(("127.0.0.1", self.port), timeout=timeout) as sock:
            sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            sock.settimeout(timeout)
            _send_frame(sock, {"token": self.token, "method": method, "args": list(args)})
            resp = _recv_frame(sock)
            if not resp.get("ok"):
                raise RuntimeError(str(resp.get("error") or "RPC_ERROR"))
            return resp.get("result")

    def call(self, method: str, *args, timeout: float = 120.0):
        last = None
        for attempt in range(self.CONNECT_RETRIES):
            try:
                return self._call_once(method, args, timeout)
            except (ConnectionRefusedError, ConnectionResetError) as exc:      # nothing was processed by the engine: safe to repeat any method
                last = exc
                time.sleep(min(2.0, self.CONNECT_PAUSE * (attempt + 1)))
        raise last


class RemoteHost:
    """Drop-in subprocess-backed replacement for EngineHost: runs the entire engine in a separate Python process."""
    def __init__(self, secrets=None):
        self.secrets = secrets
        self.started = False
        self.mod = None
        self._proc: subprocess.Popen | None = None
        self._client: _RpcClient | None = None
        self._token = _secrets.token_hex(16)
        self._lock = threading.Lock()

    def _spawn(self) -> _RpcClient:
        with self._lock:
            if self._client is not None and self._proc is not None and self._proc.poll() is None:
                return self._client
            if getattr(sys, "frozen", False):
                cmd = [sys.executable, "--engine-worker", "--token", self._token, "--ppid", str(os.getpid())]
            else:
                cmd = [sys.executable, "-X", "utf8", "-m", "artitrade_pc.app", "--engine-worker", "--token", self._token, "--ppid", str(os.getpid())]
            try:
                from . import paths as _paths
                _lp = _paths.state_dir() / "engine_worker.log"
                _lp.parent.mkdir(parents=True, exist_ok=True)
                _err_fh = _lp.open("a", encoding="utf-8", errors="replace")
            except Exception:
                _err_fh = subprocess.DEVNULL
            kw = {"stdout": subprocess.PIPE, "stderr": _err_fh, "text": True, "env": _clean_worker_env()}
            if os.name == "nt":
                kw["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
            proc = subprocess.Popen(cmd, **kw)
            deadline = time.monotonic() + 60.0
            port = 0
            while time.monotonic() < deadline:
                if proc.poll() is not None:
                    raise RuntimeError(f"engine worker exited early (code={proc.returncode})")
                line = proc.stdout.readline() if proc.stdout else ""
                if line.startswith("ARTITRADE_WORKER_READY "):
                    port = int(line.split()[1])
                    break
            if port <= 0:
                proc.kill()
                raise RuntimeError("engine worker failed to report ready port")
            self._proc = proc
            self._client = _RpcClient(port, self._token)
            return self._client

    def prewarm_async(self):
        """Spawn the isolated engine worker and start booting immediately in parallel with GUI construction."""
        def _run():
            try:
                cli = self._spawn()
                cli.call("start_async", timeout=60.0)      # 0.4.4: a busy computer answers late, not never
            except Exception:
                pass
        threading.Thread(target=_run, name="worker-prewarm", daemon=True).start()

    def start(self, on_stage=None):
        def _stage(p, t):
            if callable(on_stage):
                try: on_stage(p, t)
                except Exception: pass
        _stage(8, "독립 엔진 프로세스 시작 중…")
        cli = self._spawn()
        cli.call("start_async", timeout=60.0)
        last_pct = 8
        while True:
            st = cli.call("boot_status", timeout=60.0)
            p = int(st.get("pct") or 0)
            if p >= last_pct:
                last_pct = p
                _stage(p, str(st.get("stage") or "엔진 준비 중…"))
            b = st.get("boot")
            if b == "ready":
                self.started = True
                return {"ok": True, "started": True, "live_enabled": False}
            if b == "fresh":
                raise FreshStartRequired(str(st.get("err") or "fresh start required"))
            if b == "error":
                raise RuntimeError(str(st.get("err") or "engine start failed"))
            time.sleep(0.12)

    def stop(self):
        self.started = False
        cli, proc = self._client, self._proc
        self._client = None; self._proc = None
        if cli is not None:
            try: cli.call("shutdown", timeout=3.0)
            except Exception: pass
        if proc is not None:
            try: proc.wait(timeout=4.0)
            except Exception:
                try: proc.kill()
                except Exception: pass

    def recheck(self):
        if self._client is not None:
            self._client.call("recheck", timeout=120.0)

    def snapshot(self):
        if self._client is None:
            return {"started": False}
        return self._client.call("snapshot", timeout=20.0)


class RemoteBridge:
    """Drop-in replacement for Bridge backed by RemoteHost RPC (0% GIL contention with GUI)."""
    def __init__(self, host: RemoteHost):
        self.host = host
        self.results = {}
        self.sell_outstanding = 0
        self._last_good_snap = {}
        self._last_pause_state = None

    def _rpc(self, method: str, *args, timeout: float = 90.0):
        cli = self.host._client
        if cli is None or not self.host.started:
            return {"ok": False, "error": "ENGINE_NOT_READY"}
        try:
            return cli.call(method, *args, timeout=timeout)
        except Exception as e:
            return {"ok": False, "error": f"ENGINE_RPC_FAILED:{method}", "detail": f"{type(e).__name__}: {e}"}

    def _call(self, name: str, *args, **_kw):
        return self._rpc("call_raw", name, *args, timeout=30.0)

    def snapshot(self):
        r = self._rpc("snapshot", timeout=30.0)
        if isinstance(r, dict) and not r.get("error"):
            if self.host.started: r["started"] = True
            self._last_good_snap = r
            sp = r.get("strategy_pause")
            if isinstance(sp, dict) and isinstance(sp.get("markets"), dict):
                self._last_pause_state = sp
            return r
        if self.host.started and self.host._proc is not None and self.host._proc.poll() is None and self._last_good_snap:
            return dict(self._last_good_snap, started=True)
        return r
    def hub_records_ui(self): return self._rpc("hub_records_ui", timeout=120.0)
    def hub_records_ui_if_changed(self, etag: str = "", force: bool = False): return self._rpc("hub_records_ui_if_changed", etag, bool(force), timeout=120.0)
    def price_snapshot(self): return self._rpc("price_snapshot", timeout=10.0)
    def score_snapshot(self): return self._rpc("score_snapshot", timeout=15.0)
    def manual_paper_sell(self, request: dict):
        self.sell_outstanding += 1
        try:
            res = self._rpc("manual_paper_sell", request, timeout=45.0)
            rid = str(request.get("request_id") or "")
            if isinstance(res, dict) and rid:
                self.results[rid] = res
            return res
        finally:
            self.sell_outstanding -= 1
    def strategy_pause(self, request: dict):
        res = self._rpc("strategy_pause", request, timeout=20.0)
        if isinstance(res, dict) and res.get("ok") and isinstance(res.get("state"), dict):
            self._last_pause_state = res["state"]
        return res
    def gmo_immediate_buy(self, code: str): return self._rpc("gmo_immediate_buy", code, timeout=30.0)
    def set_trend_manual(self, market, enabled): return self._rpc("set_trend_manual", market, bool(enabled), timeout=20.0)
    def set_live(self, market, enabled):
        if enabled: return {"ok": False, "error": "SIMULATED_ACCOUNT_ONLY_NO_BROKER_ORDERS"}
        return self._rpc("set_live", market, False, timeout=15.0)
    def operation_snapshot(self): return self._rpc("operation_snapshot", timeout=15.0)
    def operation_settings(self): return self._rpc("operation_settings", timeout=15.0)
    def apply_operation(self, settings: dict): return self._rpc("apply_operation", settings, timeout=20.0)
    def export_bundle(self, out_dir, scope="all", kind="research"): return self._rpc("export_bundle", out_dir, scope, kind, timeout=600.0)
