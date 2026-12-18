"""0.7.2 (#191): read-only network diagnosis for the coin feed - which transport still works while the feed is dead?

Evidence (coin export 2026-11-29 16:34, app 0.7.0): from 14:22 on EVERY Upbit call of the app fails (REST `ReadTimeout`, websocket `_ssl handshake timed out`, no Top35 snapshot for 2 h),
also after an app restart, on Wi-Fi, with Tailscale off, DNS resolving. The phone browser on the same Wi-Fi gets the same API at once (small and large answer). So the path and the
exchange are fine and only the app's own transport (Python `requests` / `ssl` inside Chaquopy) is refused or stalled. The export cannot say whether the TCP connect, the TLS handshake or the
answer is the stalled stage, or whether Android's own HTTP stack (Java) works. Without that a fix would be a guess.

While the coin feed has been silent for DIAG_AFTER_SECONDS this module runs (first at once, then at most every DIAG_EVERY_SECONDS) a short probe of `api.upbit.com` and writes ONE row
`UPBIT_NET_DIAG_V0720` into the coin issue list:
  * per resolved address: TCP connect ms, TLS handshake ms (handshake only, no data is sent, so the certificate is not trusted for anything),
  * Python `requests` GET of a small and a large public URL: status, bytes, ms or the error class,
  * Java `HttpsURLConnection` GET of the same URLs through Chaquopy (Android's own stack): status, bytes, ms or the error.
It reads public market data only. It creates no price, book, order or fill, never changes a ledger and never runs while the feed is healthy.
"""
from __future__ import annotations

import socket
import ssl
import threading
import time

VERSION = "NET_DIAG_V0740"
HOST = "api.upbit.com"
SMALL_URL = "https://api.upbit.com/v1/ticker?markets=KRW-BTC"
LARGE_URL = "https://api.upbit.com/v1/market/all?is_details=true"
DIAG_AFTER_SECONDS = 90.0
DIAG_EVERY_SECONDS = 300.0
MAX_ROWS_PER_PROCESS = 24
_STATE = {"thread": None, "rows": 0}


def should_probe(silent_seconds, since_last_probe, rows_written):
    """True when the feed is silent long enough, the last probe is old enough and the per-process cap is not reached."""
    return (silent_seconds >= DIAG_AFTER_SECONDS and since_last_probe >= DIAG_EVERY_SECONDS
            and rows_written < MAX_ROWS_PER_PROCESS)


def _ms(start):
    return int((time.monotonic() - start) * 1000)


def probe_tcp_tls(host=HOST, port=443, limit=3, connect_timeout=5.0, tls_timeout=8.0):
    out = []
    try:
        infos = socket.getaddrinfo(host, port, 0, socket.SOCK_STREAM)
    except Exception as exc:
        return ["dns=%s" % type(exc).__name__]
    seen = []
    for info in infos:
        ip = info[4][0]
        if ip in seen:
            continue
        seen.append(ip)
        if len(seen) > limit:
            break
        t0 = time.monotonic()
        raw = None
        try:
            raw = socket.create_connection((ip, port), timeout=connect_timeout)
            tcp = _ms(t0)
        except Exception as exc:
            out.append("%s tcp=%s" % (ip, type(exc).__name__))
            continue
        try:
            ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)  # 0.3.33: CERT_NONE below, so no certificate store load (it cost ~73 ms of GIL time per probe)
            ctx.check_hostname = False
            ctx.verify_mode = ssl.CERT_NONE  # handshake timing only: no request is sent over this socket
            raw.settimeout(tls_timeout)
            t1 = time.monotonic()
            with ctx.wrap_socket(raw, server_hostname=host):
                out.append("%s tcp=%dms tls=%dms" % (ip, tcp, _ms(t1)))
        except Exception as exc:
            out.append("%s tcp=%dms tls=%s" % (ip, tcp, type(exc).__name__))
        finally:
            try:
                raw.close()
            except Exception:
                pass
    return out


def probe_requests(url, timeout=(4, 12)):
    t0 = time.monotonic()
    try:
        import requests
        response = requests.get(url, timeout=timeout, headers={"Accept": "application/json"})
        return "py %d %dB %dms" % (response.status_code, len(response.content), _ms(t0))
    except Exception as exc:
        return "py %s %dms" % (type(exc).__name__, _ms(t0))


def probe_java(url, connect_ms=5000, read_ms=12000):
    t0 = time.monotonic()
    try:
        from java import jarray, jbyte, jclass
    except Exception:
        return "java unavailable"
    try:
        conn = jclass("java.net.URL")(url).openConnection()
        conn.setConnectTimeout(connect_ms)
        conn.setReadTimeout(read_ms)
        conn.setRequestProperty("Accept", "application/json")
        status = conn.getResponseCode()
        stream = conn.getInputStream() if status < 400 else conn.getErrorStream()
        buf = jarray(jbyte)(8192)
        total = 0
        while stream is not None:
            n = stream.read(buf)
            if n < 0:
                break
            total += n
        try:
            conn.disconnect()
        except Exception:
            pass
        return "java %d %dB %dms" % (status, total, _ms(t0))
    except Exception as exc:
        return "java %s %dms" % (type(exc).__name__, _ms(t0))


def build_report(tcp_tls, rows):
    return "feed silent; " + " | ".join(["; ".join(tcp_tls) or "no address"] + rows)[:900]


def run_probe(tcp=probe_tcp_tls, py=probe_requests, java=probe_java):
    rows = []
    for label, url in (("small", SMALL_URL), ("large", LARGE_URL)):
        rows.append(label + ": " + py(url) + ", " + java(url))
    return build_report(tcp(), rows)


# ---------------------------------------------------------------- 0.7.4 (#193): which stage / address / client is refused?
OTHER_TLS_HOSTS = ("www.google.com", "api.kiwoom.com", "www.cloudflare.com")
DOH_URL = "https://1.1.1.1/dns-query?name=api.upbit.com&type=A"


def probe_tls(target, sni=None, tls12=False, timeout=6.0, port=443):
    """Handshake timing only (CERT_NONE, nothing is sent afterwards). `sni=None` sends no server name."""
    t0 = time.monotonic()
    raw = None
    try:
        raw = socket.create_connection((target, port), timeout=min(timeout, 5.0))
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)  # 0.3.33: CERT_NONE below, so no certificate store load (it cost ~73 ms of GIL time per probe)
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        if tls12:
            ctx.maximum_version = ssl.TLSVersion.TLSv1_2
        raw.settimeout(timeout)
        with ctx.wrap_socket(raw, server_hostname=sni):
            return "ok%dms" % _ms(t0)
    except Exception as exc:
        return "%s%dms" % (type(exc).__name__, _ms(t0))
    finally:
        try:
            if raw is not None:
                raw.close()
        except Exception:
            pass


def probe_http80(host=HOST, timeout=6.0):
    """Plain HTTP on port 80: is the TCP data path alive when TLS is not involved?"""
    t0 = time.monotonic()
    try:
        with socket.create_connection((host, 80), timeout=min(timeout, 5.0)) as raw:
            raw.settimeout(timeout)
            raw.sendall(("GET / HTTP/1.1\r\nHost: %s\r\nConnection: close\r\n\r\n" % host).encode("ascii"))
            line = raw.recv(64).split(b"\r\n")[0].decode("ascii", "replace")
            return "%s %dms" % (line[:30] or "empty", _ms(t0))
    except Exception as exc:
        return "%s%dms" % (type(exc).__name__, _ms(t0))


def probe_doh_addresses(timeout=6.0):
    """Addresses of the host from a public DoH resolver (to see whether the phone's resolver hands out a different set)."""
    try:
        import requests
        data = requests.get(DOH_URL, headers={"accept": "application/dns-json"}, timeout=timeout).json()
        return [str(a.get("data")) for a in data.get("Answer", []) if a.get("type") == 1][:6]
    except Exception as exc:
        return ["doh=" + type(exc).__name__]


def run_extra(tls=probe_tls, http80=probe_http80, doh=probe_doh_addresses, resolve=None):
    """Second row: all addresses, TLS 1.2 / no SNI, other hosts, plain HTTP and the public-resolver addresses."""
    resolve = resolve or (lambda: [i[4][0] for i in socket.getaddrinfo(HOST, 443, socket.AF_INET, socket.SOCK_STREAM)])
    try:
        ips = list(dict.fromkeys(resolve()))
    except Exception as exc:
        ips = []
        parts = ["dns=" + type(exc).__name__]
    else:
        parts = []
    first = ips[0] if ips else HOST
    parts.append("all:" + ",".join("%s=%s" % (ip, tls(ip, HOST)) for ip in ips[:8]))
    parts.append("tls12:" + tls(first, HOST, True))
    parts.append("nosni:" + tls(first, None))
    parts.append("other:" + ",".join("%s=%s" % (h, tls(h, h)) for h in OTHER_TLS_HOSTS))
    parts.append("http80:" + http80())
    answers = doh()
    extra = [ip for ip in answers if ip not in ips and not ip.startswith("doh=")]
    parts.append("doh:" + (",".join("%s=%s" % (ip, tls(ip, HOST)) for ip in extra[:3]) if extra else ",".join(answers[:1] or ["none"])))
    return "feed silent (2/2); " + " | ".join(parts)[:1300]


# ---------------------------------------------------------------- 0.7.4 (#193): the same read-only diagnosis for the Kiwoom (stock) feed
KIWOOM_HOST = "api.kiwoom.com"
_STOCK = {"thread": None, "rows": 0}


def krx_session_open(now=None):
    """Weekday 09:00-15:30 KST (a holiday only costs one useless probe row, it never trades)."""
    from datetime import datetime, timedelta, timezone
    now = now or datetime.now(timezone(timedelta(hours=9)))
    return now.weekday() < 5 and (9, 0) <= (now.hour, now.minute) < (15, 30)


def run_stock_probe(tcp=probe_tcp_tls, tls=probe_tls, http80=probe_http80, resolve=None):
    resolve = resolve or (lambda: [i[4][0] for i in socket.getaddrinfo(KIWOOM_HOST, 443, socket.AF_INET, socket.SOCK_STREAM)])
    try:
        ips = list(dict.fromkeys(resolve()))
    except Exception as exc:
        return "stock feed down; dns=" + type(exc).__name__
    first = ips[0] if ips else KIWOOM_HOST
    parts = ["; ".join(tcp(KIWOOM_HOST, 443, 4)), "tls12:" + tls(first, KIWOOM_HOST, True), "nosni:" + tls(first, None),
             "other:" + ",".join("%s=%s" % (h, tls(h, h)) for h in ("www.google.com", "api.upbit.com")), "http80:" + http80(KIWOOM_HOST)]
    return "stock feed down; " + " | ".join(parts)[:1000]


def _stock_loop(runner, report, clock=time.monotonic, sleep=None, session_open=krx_session_open):
    last_probe, down_since = -1e9, None
    wait = sleep or runner.stop_event.wait
    while not runner.stop_event.is_set():
        try:
            connected = bool(getattr(runner, "_confirmed_ws_session", True))
            if session_open() and not connected:
                down_since = clock() if down_since is None else down_since
            else:
                down_since = None
            if down_since is not None and should_probe(clock() - down_since, clock() - last_probe, _STOCK["rows"]):
                last_probe = clock()
                _STOCK["rows"] += 1
                report("KIWOOM_NET_DIAG_V0740", run_stock_probe())
        except Exception:
            pass
        if wait(30.0):
            break


def start_stock(runner, report):
    thread = _STOCK.get("thread")
    if thread is not None and thread.is_alive():
        return False
    thread = threading.Thread(target=_stock_loop, args=(runner, report), name="artitrade-net-diag-stock-v0740", daemon=True)
    _STOCK["thread"] = thread
    thread.start()
    return True


def _loop(runner, report, clock=time.monotonic, sleep=None):
    last_probe = -1e9
    born = clock()
    wait = sleep or runner.stop_event.wait
    while not runner.stop_event.is_set():
        try:
            last_live = float(getattr(runner, "last_live", 0.0) or 0.0)
            silent = clock() - (last_live if last_live > 0 else born)
            if should_probe(silent, clock() - last_probe, _STATE["rows"]):
                last_probe = clock()
                _STATE["rows"] += 1
                report("UPBIT_NET_DIAG_V0720", run_probe())
                report("UPBIT_NET_DIAG2_V0740", run_extra())
        except Exception:
            pass
        if wait(30.0):
            break


def start(runner, report):
    """One daemon thread per process; `report(code, message)` writes the issue row."""
    thread = _STATE.get("thread")
    if thread is not None and thread.is_alive():
        return False
    thread = threading.Thread(target=_loop, args=(runner, report), name="artitrade-net-diag-v0720", daemon=True)
    _STATE["thread"] = thread
    thread.start()
    return True
