"""1.8.0 (owner 2026-12-13): the indicator numbers of the buy / sell bar of the STOCK strategies (AT, close, stock MA), written in the quiet hours.

The owner's standing rule R16: what needs no real time runs between the market close and the next open (and on weekends). So the numbers are NOT taken at the buy: this job runs only outside
the trading window (weekdays 07:55-20:05 is the window, the rest is free) and asks Kiwoom for the chart of each stock that still has no numbers - one call every 0.5 s through the shared rate gate,
at most 40 trades a night, never while the live feed queue is busy. The numbers are computed with the same code as the coin recorder (RSI, moving averages, Bollinger) from the CLOSED bars up to the
signal bar and stored in `stock/indicators/buy_indicators.sqlite3`. The ledgers are only read. A trade whose bar is older than the first chart page keeps 'no numbers' (and says so in the status file).
The column names of the stock ledgers are detected from the tables themselves; what cannot be found is reported in `stock/indicators/buy_indicators_status.json` instead of guessed.
"""
from __future__ import annotations
import datetime as dt
import json
import sqlite3
import threading
import time
from contextlib import closing
from pathlib import Path

import buy_indicators_v178 as BI

KST = dt.timezone(dt.timedelta(hours=9))
STORE = "stock/indicators/buy_indicators.sqlite3"
STATUS = "stock/indicators/buy_indicators_status.json"
SOURCES = (("at", "stock/ARTITRADE_D.sqlite3"), ("ma", "stock/MA_EPOCH_V067/STOCK_MA_ENGINE_V1/ma_paper.sqlite3"), ("close", "stock/close/AT_CLOSE_PAPER.sqlite3"))
MAX_PER_NIGHT = 40
FRAME_MIN = {"5m": 5, "30m": 30, "60m": 60}
_STATE = {"thread": None, "stop": False, "night": None, "done": 0}


def in_window(now):
    """The trading window in which the broker limit belongs to the strategies (weekdays 07:55 - 20:05 KST)."""
    return now.weekday() < 5 and "0755" <= now.strftime("%H%M") <= "2005"


def _col(cols, *names):
    for n in names:
        if n in cols:
            return n
    return None


def _int(v):
    try:
        return int(float(str(v).replace(",", "").replace("+", "").replace("-", "")))
    except (TypeError, ValueError):
        return 0


def parse_minute(packet, secs, now):
    raw = (packet or {}).get("stk_min_pole_chart_qry") or []
    out = {}
    cutoff = now.astimezone(KST).replace(tzinfo=None)
    for r in raw:
        digits = "".join(ch for ch in str(r.get("cntr_tm") or "") if ch.isdigit())
        if len(digits) < 12:
            continue
        try:
            start = dt.datetime.strptime(digits[:14].ljust(14, "0"), "%Y%m%d%H%M%S")
        except ValueError:
            continue
        if start + dt.timedelta(seconds=secs) > cutoff:
            continue
        o, h, l, c, v = (_int(r.get(k)) for k in ("open_pric", "high_pric", "low_pric", "cur_prc", "trde_qty"))
        if min(o, h, l, c) <= 0:
            continue
        ts = int(start.replace(tzinfo=KST).timestamp())
        out[ts] = (ts, float(o), float(h), float(l), float(c), float(v))
    return [out[k] for k in sorted(out)]


def parse_daily(packet):
    raw = (packet or {}).get("stk_dt_pole_chart_qry") or []
    out = {}
    for r in raw:
        d = "".join(ch for ch in str(r.get("dt") or "") if ch.isdigit())[:8]
        if len(d) != 8:
            continue
        o, h, l, c, v = (_int(r.get(k)) for k in ("open_pric", "high_pric", "low_pric", "cur_prc", "trde_qty"))
        if min(o, h, l, c) <= 0:
            continue
        ts = int(dt.datetime.strptime(d, "%Y%m%d").replace(tzinfo=KST).timestamp())
        out[ts] = (ts, float(o), float(h), float(l), float(c), float(v))
    return [out[k] for k in sorted(out)]


def fetch_bars(api, code, frame, signal_ts, now, gate=None):
    """Closed bars up to and including the one that starts at signal_ts (first chart page only)."""
    if gate:
        gate()
    if frame == "day":
        packet = api.post("ka10081", "/api/dostk/chart", {"stk_cd": code, "base_dt": now.strftime("%Y%m%d"), "upd_stkpc_tp": "1"})
        bars = parse_daily(packet)
    else:
        packet = api.post("ka10080", "/api/dostk/chart", {"stk_cd": code, "tic_scope": str(FRAME_MIN[frame]), "upd_stkpc_tp": "1", "base_dt": now.strftime("%Y%m%d")})
        bars = parse_minute(packet, FRAME_MIN[frame] * 60, now)
    return [b for b in bars if b[0] <= int(signal_ts)]


def _store(root):
    p = Path(root) / STORE
    p.parent.mkdir(parents=True, exist_ok=True)
    cx = sqlite3.connect(str(p), timeout=5.0)
    cx.execute("""CREATE TABLE IF NOT EXISTS ind(strategy TEXT NOT NULL, exec_id INTEGER NOT NULL, position_id INTEGER, market TEXT, tf TEXT, side TEXT, at TEXT,
                  signal_start INTEGER, ok INTEGER NOT NULL DEFAULT 0, tries INTEGER NOT NULL DEFAULT 0, numbers TEXT, err TEXT, updated_at INTEGER, PRIMARY KEY(strategy, exec_id))""")
    return cx


def _epoch(v):
    s = str(v or "").strip()
    if not s:
        return None
    try:
        d = dt.datetime.fromisoformat(s.replace("Z", "+00:00"))
        if d.tzinfo is None:
            d = d.replace(tzinfo=KST)
        return int(d.timestamp())
    except ValueError:
        pass
    digits = "".join(ch for ch in s if ch.isdigit())
    for fmt, n in (("%Y%m%d%H%M%S", 14), ("%Y%m%d%H%M", 12), ("%Y%m%d", 8)):
        if len(digits) >= n:
            try:
                return int(dt.datetime.strptime(digits[:n], fmt).replace(tzinfo=KST).timestamp())
            except ValueError:
                pass
    return None


def pending(root, cx, report):
    """New executions of the stock ledgers without a finished row, oldest first. `report` collects what could not be read."""
    done = {(r[0], r[1]) for r in cx.execute("SELECT strategy, exec_id FROM ind WHERE ok=1 OR tries>=?", (BI.MAX_TRIES,))}
    out = []
    for strategy, rel in SOURCES:
        path = Path(root) / rel
        if not path.is_file():
            continue
        try:
            with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=3)) as c:
                c.row_factory = sqlite3.Row
                tabs = {r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")}
                if "executions" not in tabs:
                    report.append("%s: no executions table" % strategy)
                    continue
                ecols = {r[1] for r in c.execute("PRAGMA table_info(executions)")}
                pcols = {r[1] for r in c.execute("PRAGMA table_info(positions)")} if "positions" in tabs else set()
                code_c = _col(ecols, "code", "market", "symbol")
                at_c = _col(ecols, "at", "ts", "executed_at", "created_at")
                side_c = _col(ecols, "side")
                tf_e = _col(ecols, "tf", "frame")
                if not (code_c and at_c and side_c and "id" in ecols):
                    report.append("%s: executions columns not found %s" % (strategy, sorted(ecols)[:12]))
                    continue
                pos = {}
                if pcols and "id" in pcols:
                    ref_c = _col(pcols, "ref_at", "ref_ts", "signal_at")
                    tf_p = _col(pcols, "tf", "frame")
                    for r in c.execute("SELECT * FROM positions"):
                        d = dict(r)
                        pos[d["id"]] = {"ref_at": d.get(ref_c) if ref_c else None, "tf": d.get(tf_p) if tf_p else None}
                for r in c.execute("SELECT * FROM executions ORDER BY id DESC LIMIT 300"):
                    d = dict(r)
                    if (strategy, d["id"]) in done:
                        continue
                    pid = d.get("position_id")
                    meta = pos.get(pid) or {}
                    tf = str(d.get(tf_e) or meta.get("tf") or "day") if (tf_e or meta.get("tf")) else "day"
                    out.append({"strategy": strategy, "exec_id": d["id"], "position_id": pid, "market": str(d[code_c]).strip(), "tf": tf, "side": str(d[side_c]).upper(),
                                "at": d[at_c], "ref_at": meta.get("ref_at")})
        except sqlite3.Error as exc:
            report.append("%s: %s" % (strategy, type(exc).__name__))
    out.sort(key=lambda x: (str(x["at"]), x["exec_id"]))
    return out


def step(root, api, now=None, limit=MAX_PER_NIGHT, gate=None, sleep=time.sleep):
    """One night pass. Returns (rows finished, report). Nothing happens inside the trading window."""
    now = now or dt.datetime.now(KST)
    report = []
    if in_window(now):
        return 0, ["IN_TRADING_WINDOW"]
    done = 0
    with closing(_store(root)) as cx:
        for e in pending(root, cx, report)[:limit]:
            code = "".join(ch for ch in e["market"] if ch.isdigit() or ch.isalpha()).upper()
            code = code[1:] if len(code) == 7 and code[0] == "A" else code
            frame = e["tf"] if e["tf"] in ("5m", "30m", "60m", "day") else "day"
            sig = _epoch(e["ref_at"]) if e["side"] in ("BUY", "매수") else None
            if sig is None:
                at = _epoch(e["at"])
                size = 86400 if frame == "day" else FRAME_MIN[frame] * 60
                sig = None if at is None else (at - (at + 9 * 3600) % size if frame == "day" else at // size * size)
            ok, numbers, err = 0, "", ""
            try:
                if sig is None:
                    err = "NO_SIGNAL_TIME"
                else:
                    bars = fetch_bars(api, code, frame, sig, now, gate)
                    d = BI.compute(bars)
                    if d and abs(d.get("signal_bar_start", 0) - sig) < (86400 if frame == "day" else FRAME_MIN[frame] * 60):
                        numbers, ok = json.dumps(d, ensure_ascii=False), 1
                    else:
                        err = "SIGNAL_BAR_NOT_IN_FIRST_PAGE"
            except Exception as exc:
                err = type(exc).__name__ + ": " + str(exc)[:80]
            tries = (cx.execute("SELECT tries FROM ind WHERE strategy=? AND exec_id=?", (e["strategy"], e["exec_id"])).fetchone() or [0])[0] + 1
            cx.execute("INSERT OR REPLACE INTO ind(strategy,exec_id,position_id,market,tf,side,at,signal_start,ok,tries,numbers,err,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                       (e["strategy"], e["exec_id"], e["position_id"], e["market"], frame, e["side"], str(e["at"]), sig, ok, tries, numbers, err, int(time.time())))
            cx.commit()
            if err:
                report.append("%s#%s %s" % (e["strategy"], e["exec_id"], err))
            done += 1
            sleep(0.5)
    return done, report[:20]


def basis_text(root, strategy, exec_id):
    p = Path(root) / STORE
    if not p.is_file():
        return ""
    try:
        with closing(sqlite3.connect(p.resolve().as_uri() + "?mode=ro", uri=True, timeout=3)) as c:
            r = c.execute("SELECT numbers FROM ind WHERE strategy=? AND exec_id=? AND ok=1", (strategy, int(exec_id))).fetchone()
        return BI.text(json.loads(r[0])) if r and r[0] else ""
    except (sqlite3.Error, ValueError, TypeError):
        return ""


def _status(root, **kw):
    try:
        p = Path(root) / STATUS
        p.parent.mkdir(parents=True, exist_ok=True)
        kw["at"] = int(time.time())
        tmp = str(p) + ".tmp"
        Path(tmp).write_text(json.dumps(kw, ensure_ascii=False), encoding="utf-8")
        tmp_path = Path(tmp)
        tmp_path.replace(p)
    except OSError:
        pass


def _runtime():
    try:
        import android_live_bridge as bridge
        return getattr(bridge, "_RUNTIME", None)
    except Exception:
        return None


def _loop(root):
    time.sleep(300.0)
    while not _STATE["stop"]:
        try:
            now = dt.datetime.now(KST)
            night = now.strftime("%Y%m%d") if now.hour >= 20 or now.hour < 8 else None
            runner = getattr(_runtime(), "stock_runner", None)
            api = getattr(runner, "api", None)
            if api is not None and not in_window(now) and _STATE["night"] != (night, _STATE["done"] >= MAX_PER_NIGHT):
                import kiwoom_rate_gate_v148 as gate
                n, report = step(root, api, now, gate=gate.wait)
                _status(root, alive=True, last_pass_rows=n, report=report)
                if n == 0:
                    _STATE["night"] = (night, False)                       # nothing left tonight: look again at the next window
        except Exception as exc:
            _status(root, alive=True, error=type(exc).__name__ + ": " + str(exc)[:100])
        for _ in range(900):
            if _STATE["stop"]:
                return
            time.sleep(1.0)


def start(root):
    t = _STATE.get("thread")
    if t is not None and t.is_alive():
        return
    _STATE["stop"] = False
    t = threading.Thread(target=_loop, args=(root,), name="stock-indicators-night", daemon=True)
    _STATE["thread"] = t
    t.start()
