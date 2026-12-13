"""Replacements for the 4 engine modules that call back into Java (found in M0): link_status_v0760, ma_wait_v0770, web_transport_v0750, net_diag_v0720.
They do `from java import jclass` / `from com.chaquo.python import Python` inside functions; install() puts equivalent modules in sys.modules.
What SharedPreferences held (link status, MA wait, pause) is written as JSON files under pc_state/ so the later screen reads the same data.
No Java class is emulated beyond the 4 call sites; WebTransportV0750 (WebView fallback for the public Upbit feed) reports 'no webview' -> the engine keeps the direct path."""
import json, os, sys, time, types, threading, pathlib
from . import paths

_LOCK = threading.Lock()

def _write_state(name: str, payload: dict):
    d = paths.state_dir(); d.mkdir(parents=True, exist_ok=True); tmp = d / (name + ".tmp"); dst = d / (name + ".json")
    with _LOCK:
        tmp.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        for i in range(8):                      # Windows: os.replace can fail while a reader holds the file (plan 3-2)
            try: os.replace(tmp, dst); return
            except PermissionError: time.sleep(0.05 * (i + 1))
        raise PermissionError(str(dst))

class _App:       # what Python.getPlatform().getApplication() returned on Android
    name = "artitrade_pc"

class _LinkStatus:
    @staticmethod
    def publish(app, json_text, event):
        _write_state("link_status_v0760", {"state": json_text or "{}", "at": int(time.time() * 1000), "event": event or ""})
        if event: _write_state("link_status_last_event", {"event": event, "at": int(time.time() * 1000)})

class _MaWait:
    @staticmethod
    def publish(app, json_text): _write_state("ma_wait_v0770", {"state": json_text or "{}", "at": int(time.time() * 1000)})
    @staticmethod
    def publishPause(app, json_text): _write_state("ma_wait_pause", {"result": json_text or "{}", "at": int(time.time() * 1000)})

class _WebTransport:
    @staticmethod
    def ready(app, timeout_ms): return "no webview (PC host)"      # web_probe() -> False, engine never switches to the WebView path
    @staticmethod
    def fetch(path, timeout_ms): raise RuntimeError("web transport unavailable on PC")
    @staticmethod
    def wsOpen(path, timeout_ms): return -1
    @staticmethod
    def wsSend(i, t): pass
    @staticmethod
    def wsPoll(i, ms): return "\x00CLOSED"
    @staticmethod
    def wsClose(i): pass

_CLASSES = {"com.artitrade.mobile.LinkStatusBridgeV0760": _LinkStatus, "com.artitrade.mobile.MaWaitBridgeV0770": _MaWait, "com.artitrade.mobile.WebTransportV0750": _WebTransport}

def _jclass(name):
    if name in _CLASSES: return _CLASSES[name]
    raise ImportError("java class not available on PC: " + name)   # e.g. java.net.URL -> net_diag.probe_java catches and reports

def install():
    java = types.ModuleType("java"); java.jclass = _jclass          # no jarray/jbyte: net_diag.probe_java then returns 'java unavailable'
    com = types.ModuleType("com"); chaquo = types.ModuleType("com.chaquo"); py = types.ModuleType("com.chaquo.python")
    class Python:
        class _Platform:
            @staticmethod
            def getApplication(): return _App()
        @staticmethod
        def getPlatform(): return Python._Platform()
    py.Python = Python; com.chaquo = chaquo; chaquo.python = py
    sys.modules.update({"java": java, "com": com, "com.chaquo": chaquo, "com.chaquo.python": py})
