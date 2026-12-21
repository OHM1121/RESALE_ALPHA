"""0.3.38 (owner 2026-12-20): a held supply-demand (수급매매) position that receives no usable quote must SAY so, with the reason.

Case (this PC, 2026-12-17 10:12 .. 12-18): HD건설기계 was held and subscribed, yet the engine accepted no print for two days. The Windows log shows the PC clock
was stepped +6.99 s on 2026-12-18 20:08, i.e. it had been about 7 s slow. Every vendor freshness gate (`exchange_stamp_is_fresh`, -0.5 <= age <= 3 s) then sees a
just-received print as coming from the future and refuses it; for a HELD code the refusal leaves no row anywhere, so the exit was off and nothing showed it.
(The clock itself is fixed by the hourly Windows time sync set on 2026-12-19; the PC app already warns from 0.4 s.)

Change (nothing about orders, fills, prices or the freshness rule):
* every KRX print of a held code is classified at the feed ingress: ok / future (exchange or receipt stamp ahead of the PC clock) / late (older than 3 s);
* in the KRX regular session, when the engine has accepted no print of a held code for GAP_SECONDS, the issue GMO_HELD_QUOTE_GAP is written (at most once per
  REPEAT_SECONDS per code) with the counts and the likely reason, the holding's row name carries a warning, and `gmo_held_quote_v0338.json` keeps the counts.
"""
from __future__ import annotations

import datetime as dt
import json
import threading
import time
from pathlib import Path

VERSION = "GMO_HELD_QUOTE_WATCH_V0338"
KST = dt.timezone(dt.timedelta(hours=9))
GAP_SECONDS = 300.0
REPEAT_SECONDS = 1800.0
PERIOD = 30.0
FUTURE_LIMIT = -0.5          # the vendor rule of d_minute_repair_fast.exchange_stamp_is_fresh; read only, never changed
LATE_LIMIT = 3.0
STATE_FILE = "gmo_held_quote_v0338.json"

_STATE = {"installed": False, "day": "", "codes": {}, "gap": {}, "reported": {}, "threads": set()}


def _now():
    return dt.datetime.now(KST)


def classify(tick, now=None):
    """'ok' | 'future' | 'late' | 'bad' for one KRX print (the same two stamps the vendor gate reads)."""
    now = now or _now()
    try:
        exchange = dt.datetime.fromisoformat(str(tick[8]))
        received = dt.datetime.fromisoformat(str(tick[6]))
        er, rr = (now - exchange).total_seconds(), (now - received).total_seconds()
    except (ValueError, TypeError, IndexError):
        return "bad", 0.0
    if er < FUTURE_LIMIT or rr < FUTURE_LIMIT:
        return "future", round(er, 2)
    if er > LATE_LIMIT or rr > LATE_LIMIT or (received - exchange).total_seconds() > LATE_LIMIT:
        return "late", round(er, 2)
    return "ok", round(er, 2)


def _new_stats():
    return {"ok": 0, "future": 0, "late": 0, "bad": 0, "worst_ahead_sec": 0.0, "last_print_at": ""}


def _day_reset(now):
    day = now.date().isoformat()
    if _STATE["day"] != day:
        _STATE.update({"day": day, "codes": {}, "gap": {}, "reported": {}})


def observe(runner, tick, now=None):
    """Feed-worker hook: lock-free read of the positions, never raises."""
    try:
        if len(tick) < 9 or tick[7] != "KRX":
            return
        code = str(tick[0])
        pos = runner.gmo.engine.positions.get(code)
        if pos is None or getattr(pos, "qty", 0) <= 0:
            return
        now = now or _now()
        _day_reset(now)
        kind, age = classify(tick, now)
        s = _STATE["codes"].setdefault(code, _new_stats())
        s[kind] += 1
        s["last_print_at"] = str(tick[6])
        if kind == "future":
            s["worst_ahead_sec"] = min(s["worst_ahead_sec"], age)
    except Exception:
        pass


def reason_text(stats):
    total = sum(stats[k] for k in ("ok", "future", "late", "bad"))
    if not total:
        return "시세 수신 0건 - 실시간 구독 확인"
    if stats["future"] > stats["ok"]:
        return "체결 %d건 중 %d건이 PC 시계보다 앞섬(최대 %.1f초) - PC 시계 확인" % (total, stats["future"], -stats["worst_ahead_sec"])
    if stats["late"] > stats["ok"]:
        return "체결 %d건 중 %d건이 3초 넘게 지연" % (total, stats["late"])
    return "체결 %d건 수신(정상 %d건) - 엔진 전달 확인" % (total, stats["ok"])


def _regular_session(now, root):
    if not "0900" <= now.strftime("%H%M") < "1520":
        return False
    try:
        from d_gmo_runtime import _in_session
        return bool(_in_session(now.date(), root))
    except Exception:
        return now.weekday() < 5


def check(runner, now=None, started_at=None):
    """One watchdog pass. Returns the codes currently without an accepted print."""
    now = now or _now()
    _day_reset(now)
    gmo = runner.gmo
    if not _regular_session(now, gmo.root):
        _STATE["gap"] = {}
        return []
    open_at = now.replace(hour=9, minute=0, second=0, microsecond=0)
    floor = max(open_at, started_at) if started_at else open_at
    gaps = {}
    for code, pos in list(gmo.engine.positions.items()):
        if getattr(pos, "qty", 0) <= 0:
            continue
        since = floor
        try:
            since = max(floor, dt.datetime.fromisoformat(pos.last_at))
        except (ValueError, TypeError):
            pass
        seconds = (now - since).total_seconds()
        if seconds < GAP_SECONDS:
            continue
        stats = _STATE["codes"].get(code) or _new_stats()
        gaps[code] = int(seconds)
        last = _STATE["reported"].get(code)
        if last is None or (now - last).total_seconds() >= REPEAT_SECONDS:
            _STATE["reported"][code] = now
            try:
                runner.store.issue("GMO_HELD_QUOTE_GAP",
                                   "수급매매 보유 %s: %d분째 매도 판단용 시세 없음 - %s" % (getattr(pos, "name", code), seconds // 60, reason_text(stats)),
                                   details={"code": code, "gap_sec": int(seconds), "counts": dict(stats), "stage": getattr(pos, "stage", ""), "version": VERSION},
                                   key="GMO_HELD_QUOTE_GAP:%s:%s" % (code, now.isoformat(timespec="minutes")))
            except Exception:
                pass
    _STATE["gap"] = gaps
    return sorted(gaps)


def write_state(runner, now=None):
    try:
        path = Path(runner.gmo.root) / STATE_FILE
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps({"version": VERSION, "at": (now or _now()).isoformat(timespec="seconds"), "day": _STATE["day"],
                                   "gap_sec": _STATE["gap"], "codes": _STATE["codes"]}, ensure_ascii=False), encoding="utf-8")
        tmp.replace(path)
    except Exception:
        pass


def annotate(rows):
    """Display only: the holding's name carries the gap so the screen shows it."""
    for row in rows or []:
        seconds = _STATE["gap"].get(str(row.get("code")))
        if seconds and row.get("gmo") and "⚠" not in str(row.get("name")):
            row["name"] = "%s ⚠시세 없음 %d분" % (row.get("name"), seconds // 60)
    return rows


def _loop(runner):
    started = _now()
    while not runner.stop_event.is_set():
        try:
            check(runner, started_at=started)
            write_state(runner)
        except Exception:
            pass
        runner.stop_event.wait(PERIOD)


def install():
    if _STATE["installed"]:
        return
    import d_gmo_runtime
    import d_live
    cls = d_live.LivePaperRunner
    native_new_tick = cls._new_tick

    def _new_tick(self, tick):
        observe(self, tick)
        return native_new_tick(self, tick)
    cls._new_tick = _new_tick

    native_workers = cls._start_market_workers

    def _start_market_workers(self):
        native_workers(self)
        if id(self) not in _STATE["threads"]:
            _STATE["threads"].add(id(self))
            threading.Thread(target=_loop, args=(self,), name="ARTITRADE_V0338_GMO_QUOTE_WATCH", daemon=True).start()
    cls._start_market_workers = _start_market_workers

    native_snapshot = d_gmo_runtime.GMOService.snapshot

    def snapshot(self):
        out = native_snapshot(self)
        try:
            annotate(out.get("positions"))
        except Exception:
            pass
        return out
    d_gmo_runtime.GMOService.snapshot = snapshot
    _STATE["installed"] = True
