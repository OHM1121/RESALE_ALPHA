"""0.3.32: PC clock check against an NTP server (stdlib only, UDP 123, read-only; it never sets the clock).

Why: on 2026-12-18 the owner's PC clock was 6.9 s slow (the Windows Time service was stopped and never synchronised). Every freshness rule of the engine
(`-0.5 <= age <= 3 s`, the 115 s backlog rule, the book-time check of the REST book inquiry) compares a BROKER time stamp with this PC's clock, so a slow clock
makes a just-arrived print look like it comes from the future and it is refused as 'not fresh'. The screen shows a warning when the offset is larger than WARN_SECONDS.
"""
from __future__ import annotations

import json
import socket
import struct
import time

NTP_SERVERS = ("time.windows.com", "pool.ntp.org", "time.google.com")
# 0.3.35: was 1.5 s. The Upbit socket refuses a trade whose exchange time is more than 0.5 s AHEAD of this PC's clock (vendor d_upbit,
# `trade_age < -0.5`), so a PC only 0.93 s slow (2026-12-19 12:17) silently dropped the freshest prints and the coin MA bar-close watchdog
# reported 13-15 coins per bar without a fresh tick while Upbit had traded them seconds before. The warning must come before that limit.
WARN_SECONDS = 0.4
CHECK_EVERY_SECONDS = 600.0
FIRST_CHECK_AFTER_SECONDS = 15.0
_NTP_UNIX_DELTA = 2208988800


def query_offset(server, timeout=3.0, now=time.time):
    """Offset in seconds (server time minus this PC's time) from one SNTP exchange, or None."""
    packet = b"\x1b" + 47 * b"\0"
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.settimeout(timeout)
        t1 = now()
        sock.sendto(packet, (server, 123))
        data, _ = sock.recvfrom(512)
        t4 = now()
    if len(data) < 48:
        return None
    fields = struct.unpack("!12I", data[:48])
    t2 = fields[8] - _NTP_UNIX_DELTA + fields[9] / 2 ** 32           # server receive time
    t3 = fields[10] - _NTP_UNIX_DELTA + fields[11] / 2 ** 32         # server transmit time
    if fields[10] == 0:
        return None
    return ((t2 - t1) + (t3 - t4)) / 2.0


def measure(servers=NTP_SERVERS, samples=3, query=query_offset):
    """Median offset over a few samples of the first server that answers: {'offset_s', 'server', 'samples'} or None."""
    for server in servers:
        values = []
        for _ in range(samples):
            try:
                value = query(server)
            except Exception:
                value = None
            if value is not None:
                values.append(value)
        if values:
            values.sort()
            return {"offset_s": round(values[len(values) // 2], 3), "server": server, "samples": len(values)}
    return None


def warning_text(offset_s):
    """Owner-facing text, or '' when the clock is good enough."""
    if offset_s is None or abs(offset_s) < WARN_SECONDS:
        return ""
    way = "느립니다" if offset_s > 0 else "빠릅니다"
    return ("PC 시계가 실제 시각보다 약 %.1f초 %s. 체결 시각이 어긋나 '최신 체결'이 거부될 수 있습니다. 관리자 PowerShell에서 "
            "Set-Service w32time -StartupType Automatic; Start-Service w32time; w32tm /resync /force 를 실행해 시계를 맞춰 주세요. "
            "0.5초만 늦어도 업비트 최신 체결이 거부됩니다.") % (abs(offset_s), way)


def save(path, result, now=time.time):
    try:
        row = dict(result or {}, checked_at=int(now()))
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(row, fh, ensure_ascii=False)
    except Exception:
        pass
