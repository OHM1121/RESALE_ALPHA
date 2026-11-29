"""0.7.0 (owner 2026-11-29 "코인 실시간 시세 못받아오는 원인 수정"): the Upbit feed dies whenever the phone's DNS lookup of api.upbit.com fails.

Evidence (device export 2026-11-29 15:57, app 0.6.9, owner confirms Tailscale is always on):
* 21 quote gaps (> 15 min without a Top35 snapshot) between 11-21 and 11-29, the longest 11-29 00:16 -> 03:14.
* Reconnect reasons of the websocket: 148 keepalive ping timeouts, 89 `gaierror: [Errno 7] No address associated with hostname`,
  45 TLS handshake timeouts. REST `universe` / `ticker` / `orderbook` fail at the same moments with NameResolutionError.
* Android reports `net=vpn validated=1` the whole time, so the network is "up" while the resolver of the VPN does not answer
  (Tailscale MagicDNS takes over the DNS of the phone; when its resolver or its control link stalls every lookup fails even though
  a connection to the exchange itself would work).

Root cause (interface): the vendor feed resolves `api.upbit.com` through the system resolver on EVERY reconnect and EVERY REST call and has no answer when
that single dependency fails. A lookup failure is an outage of the whole coin feed (websocket reconnect loop, REST fallback, candles, books).

Fix: this module wraps `socket.getaddrinfo` for the exchange host only. Every successful lookup is remembered (memory + a small cache file). When a later lookup of the
SAME host fails with a resolver error (`socket.gaierror`), the last good addresses are returned instead, so the TLS connection is still made to the exchange under the
unchanged host name (certificate and host name are verified exactly as before; SNI is unchanged). Nothing else changes: no price, candle, book, order or fill is created or
replaced, other hosts (Kiwoom, GitHub, the PC hub) keep the plain system behaviour, and a host that was never resolved successfully still raises the original error.
A stale cache cannot hide a real outage: if the cached address does not answer the connection fails exactly as before.

It does NOT repair a dead network path (TLS handshake / read timeouts with a resolving host name); those stay visible as reconnects.
"""
from __future__ import annotations

import json
import os
import socket as _socket
import tempfile
import threading
import time

VERSION = "DNS_LAST_GOOD_V0700"
# 0.7.1 (#190): api.kiwoom.com added - stock export 2026-11-29: 897 of 903 unhandled errors and 50 of 116 feed restarts were DNS failures of this host
HOSTS = frozenset({"api.upbit.com", "api.kiwoom.com"})
MAX_AGE_SECONDS = 7 * 24 * 3600
PERSIST_EVERY_SECONDS = 3600.0
REPORT_EVERY_SECONDS = 300.0
CACHE_FILE = "artitrade_dns_last_good_v0700.json"

_LOCK = threading.Lock()
_STATE = {"installed": False, "original": None, "cache": {}, "fallbacks": 0, "refused": 0, "last_fallback": 0.0,
          "persisted_at": 0.0, "reporters": {}, "reported_at_by": {}, "silent": {}, "rotation": {}, "rotated": 0, "path": None, "sock": None}


def _cache_path():
    return os.path.join(tempfile.gettempdir(), CACHE_FILE)


def _load(path):
    try:
        with open(path, "r", encoding="utf-8") as handle:
            raw = json.load(handle)
        out = {}
        for host, row in (raw.get("hosts") or {}).items():
            ips = [str(x) for x in (row.get("ips") or []) if isinstance(x, str) and x]
            if host in HOSTS and ips and isinstance(row.get("at"), (int, float)):
                out[host] = {"ips": ips, "at": float(row["at"])}
        return out
    except Exception:
        return {}


def _persist(path, cache):
    try:
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as handle:
            json.dump({"version": VERSION, "hosts": cache}, handle)
        os.replace(tmp, path)
    except Exception:
        pass


def _host_key(host):
    if isinstance(host, bytes):
        try:
            host = host.decode("ascii")
        except Exception:
            return None
    if not isinstance(host, str):
        return None
    key = host.strip().rstrip(".").lower()
    return key if key in HOSTS else None


def _addresses(results):
    """Unique literal addresses (IPv4 first) of a getaddrinfo result."""
    v4, v6 = [], []
    for item in results or ():
        try:
            family, sockaddr = item[0], item[4]
            ip = str(sockaddr[0])
        except Exception:
            continue
        if family == _socket.AF_INET and ip not in v4:
            v4.append(ip)
        elif family == _socket.AF_INET6 and ip not in v6:
            v6.append(ip)
    return v4 + v6


def _remember(key, results, now, path):
    ips = _addresses(results)
    if not ips:
        return
    with _LOCK:
        old = _STATE["cache"].get(key)
        # 0.7.4: remember the union of recently seen addresses (newest first, at most 12) so the rotation / fallback has a pool even when the resolver hands out few.
        if old is not None:
            ips = (ips + [ip for ip in old["ips"] if ip not in ips])[:12]
        changed = old is None or old["ips"] != ips
        _STATE["cache"][key] = {"ips": ips, "at": now}
        due = changed or now - _STATE["persisted_at"] >= PERSIST_EVERY_SECONDS
        if due:
            _STATE["persisted_at"] = now
            snapshot = {k: dict(v) for k, v in _STATE["cache"].items()}
    if due:
        _persist(path, snapshot)


def _port_number(port):
    if port is None:
        return 0
    if isinstance(port, bool):
        return None
    if isinstance(port, int):
        return port
    if isinstance(port, (str, bytes)):
        text = port.decode("ascii", "ignore") if isinstance(port, bytes) else port
        return int(text) if text.isdigit() else None
    return None


def fallback_results(ips, port, family=0, type_=0, proto=0, sock=_socket):
    """getaddrinfo-shaped tuples for stream sockets, or None when the request is not a plain TCP lookup."""
    number = _port_number(port)
    if number is None or type_ not in (0, sock.SOCK_STREAM):
        return None
    out = []
    for ip in ips:
        v6 = ":" in ip
        fam = sock.AF_INET6 if v6 else sock.AF_INET
        if family not in (0, sock.AF_UNSPEC, fam):
            continue
        out.append((fam, sock.SOCK_STREAM, proto or 6, "", (ip, number, 0, 0) if v6 else (ip, number)))
    return out or None


def _report(message, key=None):
    reporters = _STATE.get("reporters") or {}
    reporter = reporters.get(key) or reporters.get(None)
    now = time.monotonic()
    last = _STATE.setdefault("reported_at_by", {})
    if reporter is None or now - last.get(key, -1e9) < REPORT_EVERY_SECONDS:
        return
    last[key] = now
    try:
        reporter("UPBIT_DNS_LAST_GOOD_V0700" if key != "api.kiwoom.com" else "KIWOOM_DNS_LAST_GOOD_V0710", message)
    except Exception:
        pass


def bind_silence(host, fn):
    """`fn()` -> True while the feed of `host` has been silent for a while (then the address order is rotated, see `_failover`)."""
    _STATE.setdefault("silent", {})[host] = fn


def _is_silent(key):
    fn = (_STATE.get("silent") or {}).get(key)
    try:
        return bool(fn()) if fn else False
    except Exception:
        return False


def _failover(key, results, port, family, type_, proto, sock, cached_ips):
    """0.7.4 (#193): while the feed is silent, hand out the known addresses of the host in a ROTATING order.

    Evidence (export 2026-11-29 16:56): TCP connects to the first addresses but the TLS handshake never answers; neither the Python nor the Java stack gets through while the
    phone browser does. A client only tries the next address when the connect fails, so one dead address kept every retry on the same dead path. Rotating the order makes each
    new attempt use another address. Healthy feed: the order is untouched.
    """
    known = _addresses(results)
    for ip in cached_ips:
        if ip not in known:
            known.append(ip)
    if len(known) < 2:
        return results
    built = fallback_results(known, port, family, type_, proto, sock)
    if not built:
        return results
    with _LOCK:
        n = _STATE["rotation"].get(key, 0)
        _STATE["rotation"][key] = n + 1
        _STATE["rotated"] += 1
    k = n % len(built)
    return built[k:] + built[:k]


def bind_reporter(reporter, host=None):
    """`reporter(code, message)` writes a row into the issue list of that market (rate limited per host); never raises."""
    _STATE.setdefault("reporters", {})[host] = reporter


def stats():
    with _LOCK:
        return {"fallbacks": _STATE["fallbacks"], "refused": _STATE["refused"], "rotated": _STATE["rotated"],
                "hosts": {k: {"ips": len(v["ips"]), "age_s": round(time.time() - v["at"], 1)} for k, v in _STATE["cache"].items()}}


def install(sock=None, path=None, clock=time.time):
    """Wrap `sock.getaddrinfo` once (idempotent). Returns True when the wrapper is active."""
    sock = sock or _socket
    with _LOCK:
        if _STATE["installed"] and _STATE["sock"] is sock:
            return True
        original = sock.getaddrinfo
        target = path or _cache_path()
        _STATE.update({"installed": True, "original": original, "path": target, "sock": sock,
                       "cache": _load(target), "fallbacks": 0, "refused": 0, "persisted_at": 0.0})

    def getaddrinfo(host, port, family=0, type=0, proto=0, flags=0):  # noqa: A002 - signature of socket.getaddrinfo
        key = _host_key(host)
        if key is None:
            return original(host, port, family, type, proto, flags)
        try:
            results = original(host, port, family, type, proto, flags)
        except sock.gaierror:
            now = clock()
            with _LOCK:
                row = _STATE["cache"].get(key)
                row = dict(row) if row else None
            if row is None or now - row["at"] > MAX_AGE_SECONDS:
                with _LOCK:
                    _STATE["refused"] += 1
                raise
            built = fallback_results(row["ips"], port, family, type, proto, sock)
            if built is None:
                raise
            with _LOCK:
                _STATE["fallbacks"] += 1
                _STATE["last_fallback"] = now
                count = _STATE["fallbacks"]
            _report("system resolver failed for %s; last good address used (%d addresses, %.0f s old, fallbacks=%d)" % (
                key, len(row["ips"]), now - row["at"], count), key)
            return built
        _remember(key, results, clock(), target)
        if _is_silent(key):
            try:
                with _LOCK:
                    cached_ips = list((_STATE["cache"].get(key) or {}).get("ips") or [])
                rotated = _failover(key, results, port, family, type, proto, sock, cached_ips)
                if rotated is not results:
                    _report("feed silent: address order of %s rotated (%d addresses, step %d)" % (
                        key, len(rotated), _STATE["rotation"].get(key, 0)), key)
                return rotated
            except Exception:
                return results
        return results

    getaddrinfo._artitrade_v0700 = True
    sock.getaddrinfo = getaddrinfo
    return True


def uninstall():
    """Test helper: restore the original resolver."""
    with _LOCK:
        sock, original = _STATE.get("sock"), _STATE.get("original")
        if sock is not None and original is not None:
            sock.getaddrinfo = original
        _STATE.update({"installed": False, "original": None, "sock": None, "cache": {}, "reporters": {}, "reported_at_by": {}, "silent": {}, "rotation": {}, "rotated": 0})
