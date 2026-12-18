"""0.3.33: HTTPS requests made with `urllib` / `http.client` reuse ONE certificate setup instead of rebuilding it for every request.

Measured on 2026-12-18 (py-spy, threads holding the GIL, 20 s): `ssl.create_default_context -> load_default_certs -> _load_windows_store_certs` was 20 % of all GIL time. Every `urlopen(https://...)`
built a new SSL context, and each build reads the whole Windows certificate store (73 ms on an idle PC, far more under load). Callers: `ARTITRADE_V108_SHORT_SHADOW`, `swap_v133`,
`artitrade-link-status-v0760`. While one of these threads holds the GIL the feed thread cannot run, so this is time taken straight from the quote path.

What this module does: `ssl._create_default_https_context` (the hook `http.client` calls when no context is passed) returns one shared, already verified client context for up to TTL_SECONDS (1 h, so a
changed certificate store is picked up). `ssl.create_default_context` itself is NOT replaced: other code mutates the contexts it gets (CERT_NONE timing probes), and a shared object would leak that.
A caller that passes its own context, cafile or arguments gets exactly what it asked for. Nothing here sends a request, opens a socket or touches an order, a ledger or a quote.

Kill switch: environment variable ARTITRADE_DISABLE_SSL_CONTEXT_CACHE=1. If something else already replaced the hook, this module leaves it alone.
"""
import os
import ssl
import threading
import time

TTL_SECONDS = 3600.0
_LOCK = threading.Lock()
_STATE = {"installed": False, "original": None, "ctx": None, "built_at": 0.0, "hits": 0, "builds": 0, "passthrough": 0, "skipped": ""}


def _cached_https_context(*args, **kwargs):
    original = _STATE["original"]
    if args or kwargs or original is None:
        _STATE["passthrough"] += 1
        return (original or ssl.create_default_context)(*args, **kwargs)
    now = time.monotonic()
    with _LOCK:
        ctx = _STATE["ctx"]
        if ctx is not None and now - _STATE["built_at"] < TTL_SECONDS:
            _STATE["hits"] += 1
            return ctx
    ctx = original()                      # built outside the lock: it takes tens of milliseconds
    with _LOCK:
        _STATE["ctx"] = ctx
        _STATE["built_at"] = now
        _STATE["builds"] += 1
    return ctx


def install(ssl_module=None):
    """Idempotent. Returns True when the hook was replaced."""
    mod = ssl_module or ssl
    if _STATE["installed"]:
        return True
    if str(os.environ.get("ARTITRADE_DISABLE_SSL_CONTEXT_CACHE", "")).strip() == "1":
        _STATE["skipped"] = "KILL_SWITCH"
        return False
    current = getattr(mod, "_create_default_https_context", None)
    if current is None or current is not getattr(mod, "create_default_context", None):
        _STATE["skipped"] = "HOOK_ALREADY_REPLACED"
        return False
    _STATE["original"] = current
    mod._create_default_https_context = _cached_https_context
    _STATE["installed"] = True
    return True


def uninstall(ssl_module=None):
    mod = ssl_module or ssl
    if _STATE["installed"] and getattr(mod, "_create_default_https_context", None) is _cached_https_context:
        mod._create_default_https_context = _STATE["original"]
    _STATE.update(installed=False, original=None, ctx=None, built_at=0.0)


def stats():
    return {k: _STATE[k] for k in ("installed", "hits", "builds", "passthrough", "skipped")}
