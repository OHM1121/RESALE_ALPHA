"""0.7.3 (owner 2026-11-29): stop / resume a strategy, or only one of its time frames, for coin and stock.

Contract (owner wording): a stopped strategy must not even get into the buy WAITING list, and a stopped time frame must never keep another time frame of the SAME strategy
from taking the symbol (5m A is waiting, 1h A shows a buy signal, 5m is stopped -> 1h buys A).

What "stopped" means here (new entries only):
  * no new candidate / waiting order / watch is created for the stopped scope,
  * an already waiting (unfilled) order of the stopped scope is cancelled and can never fill,
  * the stopped scope is invisible to the cross-frame competition (it is filtered out BEFORE the best frame is chosen),
  * exits of positions that are already held are NEVER touched: a stop is not a sale and never a reason to hold a position without its exit rules.
Nothing here creates a price, order or fill. Paper wallets, cash and history are not changed; stopping and resuming is lossless.

State: one small JSON file in the app root (survives restarts), key `market/strategy/frame` with frame `*` = the whole strategy. A failure to read it never stops trading
(fail open) and is counted in `stats()`; the owner sees the state in the app and in the runtime snapshot (`strategy_pause`).
"""
from __future__ import annotations

import json
import os
import threading
import time

VERSION = "STRATEGY_PAUSE_V0730"
FILE_NAME = "strategy_pause_v0730.json"
ALL = "*"
FRAMES4 = ("5m", "30m", "60m", "day")
FRAMES3 = ("30m", "60m", "day")

# market -> strategy id -> (label, frames); frames () = the strategy has no time frame
CATALOG = {
    "coin": {
        "unified": ("유니파이드 전략", ()),
        "swap": ("스와핑", ()),
        "panic": ("마켓패닉", ()),
        "reference": ("기준봉", FRAMES4),
        "ma": ("MA", FRAMES4),
        "trend": ("마켓트렌드", FRAMES3),
    },
    "stock": {
        "at": ("기준봉", FRAMES4),
        "ma": ("MA", FRAMES4),
        "trend": ("마켓트렌드", FRAMES3),
        "gmo": ("수급매매", ()),
        "close": ("종가베팅", ()),
    },
}

# 1.3.3 (owner 2026-12-06): the reference-bar strategy of the coins and of the stocks is DISCARDED (every frame had a net loss in the executed history, ENTRY_EDGE section 47). A retired scope never takes a new entry,
# whatever the saved pause file says and whatever the screen asks; positions already held keep their exits (a stop is not a sale). The pause file also gets the entry on the first start, so the waiting orders are cancelled
# through the listeners exactly as for a stop by hand.
# 1.5.9 retired the coin MarketTrend; 1.6.1 (owner 2026-12-12: "마켓패닉은 3조각") lets it buy again, but ONLY through mt_sleeve_gate_v161 (BTC falling + deep pull-back + 72-hour fall, 30m / 60m)
# 0.3.46 (owner 2026-12-31): coin MA day frame is DISCARDED (4-year net backtest 2023-2026: only net-losing coin account, 186 trades, PF 0.79, -67.0만); existing held exits stay intact, no new day entries.
# 0.4.2 (owner 2027-01-01, AG directive #137): 유니파이드 전략 replaces 스와핑, 마켓패닉 and coin MA. They take no new entry; what they hold keeps its exits and ledgers until nothing is left (WIND_DOWN = shown with that badge).
# coin/trend is the third leg of the 마켓패닉 account (mt_sleeve_gate_v161): it buys with that account's money, so it stops with it.
WIND_DOWN = (("coin", "swap"), ("coin", "panic"), ("coin", "ma"))
RETIRED = (("coin", "reference"), ("stock", "at"), ("coin", "trend")) + WIND_DOWN
RETIRED_FRAMES = (("coin", "ma", "day"),)
# 실전 (owner 2027-01-02: "실제에서는 시간봉이라는 개념을 없애"): a strategy has no time frames to choose from. These are its buy signals, those that ran in the paper program that day;
# the signals of one strategy share one wallet (one seed, one cash, one number of positions). All others never buy and nothing on a screen can switch them on.
LIVE = os.environ.get("ARTITRADE_EDITION") == "LIVE"
SIGNALS = {"ma": ("30m",), "trend": ("30m", "60m", "day")}
if LIVE:
    RETIRED_FRAMES += tuple(("stock", s, f) for s, on in SIGNALS.items() for f in CATALOG["stock"][s][1] if f not in on)

_LOCK = threading.RLock()
_STATE = {"root": None, "paused": {}, "loaded_from": None, "read_errors": 0, "write_errors": 0, "blocked": {}, "listeners": []}


def valid_scope(market, strategy, frame=ALL):
    row = CATALOG.get(market, {}).get(strategy)
    if row is None:
        return False
    return frame == ALL or frame in row[1]


def _key(market, strategy, frame):
    return "%s/%s/%s" % (market, strategy, frame or ALL)


def _path(root):
    return os.path.join(str(root), FILE_NAME)


def configure(root):
    """Point the store at the app root (idempotent) and load the saved state once per root."""
    with _LOCK:
        if root is None or _STATE["loaded_from"] == str(root):
            return
        _STATE["root"] = str(root)
        _STATE["loaded_from"] = str(root)
        _STATE["paused"] = _read(_path(root))


def _read(path):
    try:
        with open(path, "r", encoding="utf-8") as handle:
            raw = json.load(handle)
        out = {}
        for key, row in (raw.get("paused") or {}).items():
            parts = str(key).split("/")
            if len(parts) == 3 and valid_scope(*parts) and isinstance(row, dict):
                out[key] = {"at": float(row.get("at") or 0.0)}
        return out
    except FileNotFoundError:
        return {}
    except Exception:
        _STATE["read_errors"] += 1
        return {}


def _write():
    root = _STATE.get("root")
    if not root:
        return False
    try:
        path = _path(root)
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as handle:
            json.dump({"version": VERSION, "paused": _STATE["paused"]}, handle, ensure_ascii=False)
            handle.flush()
            try:
                os.fsync(handle.fileno())
            except Exception:
                pass
        os.replace(tmp, path)
        return True
    except Exception:
        _STATE["write_errors"] += 1
        return False


def _auto_configure():
    if _STATE["loaded_from"] is not None:
        return
    try:
        import android_live_bridge as core
        rt = getattr(core, "_RUNTIME", None)
        root = getattr(rt, "root", None)
        if root:
            configure(root)
    except Exception:
        pass


def is_paused(market, strategy, frame=None):
    """True when the whole strategy or this time frame is stopped. Never raises."""
    if (market, strategy) in RETIRED:
        return True
    if frame not in (None, ALL) and (market, strategy, frame) in RETIRED_FRAMES:
        return True
    try:
        if _STATE["loaded_from"] is None:
            _auto_configure()
        paused = _STATE["paused"]
        if not paused:
            return False
        return _key(market, strategy, ALL) in paused or (frame not in (None, ALL) and _key(market, strategy, frame) in paused)
    except Exception:
        return False


def note_block(market, strategy, frame, what):
    """Count one refused entry (diagnostic only)."""
    try:
        key = "%s/%s/%s:%s" % (market, strategy, frame or ALL, what)
        _STATE["blocked"][key] = _STATE["blocked"].get(key, 0) + 1
    except Exception:
        pass


def active_frames(market, strategy, frames):
    """The frames of `frames` that are NOT stopped (used to filter cross-frame choices)."""
    return tuple(f for f in frames if not is_paused(market, strategy, f))


def set_paused(market, strategy, frame, paused, now=None):
    """Stop (True) or resume (False) a scope. Returns the new snapshot; raises ValueError for an unknown scope."""
    frame = frame or ALL
    if not valid_scope(market, strategy, frame):
        raise ValueError("unknown strategy scope")
    if not paused and ((market, strategy) in RETIRED or (frame not in (None, ALL) and (market, strategy, frame) in RETIRED_FRAMES)):
        return snapshot()                                   # a discarded strategy or frame cannot be resumed
    with _LOCK:
        if _STATE["loaded_from"] is None:
            _auto_configure()
        key = _key(market, strategy, frame)
        if paused:
            _STATE["paused"][key] = {"at": float(time.time() if now is None else now)}
        else:
            _STATE["paused"].pop(key, None)
            # resuming the whole strategy also clears its single frames (except permanently retired frames); resuming one frame of a stopped strategy is refused by the UI
            if frame == ALL:
                for f in CATALOG[market][strategy][1]:
                    if (market, strategy, f) not in RETIRED_FRAMES:
                        _STATE["paused"].pop(_key(market, strategy, f), None)
        _write()
        listeners = list(_STATE["listeners"])
    if paused:
        for listener in listeners:
            try:
                listener(market, strategy, frame)
            except Exception:
                pass
    return snapshot()


def retire_discarded(now=None):
    """1.3.3: writes the stop of every RETIRED scope (and 0.3.46 RETIRED_FRAMES) once (idempotent) so the listeners cancel their waiting orders; returns the scopes newly written."""
    done = []
    for market, strategy in RETIRED:
        try:
            if _key(market, strategy, ALL) not in _STATE["paused"]:
                set_paused(market, strategy, ALL, True, now)
                done.append("%s/%s" % (market, strategy))
        except Exception:
            pass
    for market, strategy, frame in RETIRED_FRAMES:
        try:
            if _key(market, strategy, frame) not in _STATE["paused"]:
                set_paused(market, strategy, frame, True, now)
                done.append("%s/%s/%s" % (market, strategy, frame))
        except Exception:
            pass
    return done


def add_pause_listener(callback):
    """`callback(market, strategy, frame)` runs after a stop (used to cancel waiting orders at once)."""
    with _LOCK:
        if callback not in _STATE["listeners"]:
            _STATE["listeners"].append(callback)


def stopped_frames(market, strategy):
    """Frames currently stopped for a strategy; all frames when the whole strategy is stopped."""
    frames = CATALOG.get(market, {}).get(strategy, ("", ()))[1]
    if is_paused(market, strategy, None):
        return tuple(frames) or (ALL,)
    return tuple(f for f in frames if is_paused(market, strategy, f))


def snapshot():
    """JSON-ready state for the UI and the runtime snapshot."""
    markets = {}
    for market, strategies in CATALOG.items():
        rows = []
        for sid, (label, frames) in strategies.items():
            if (market, sid) in RETIRED:
                continue                                      # 1.3.5: a discarded strategy is not shown (no row, no check box); the stop itself stays in force
            visible = [] if LIVE else [f for f in frames if (market, sid, f) not in RETIRED_FRAMES]
            whole = _key(market, sid, ALL) in _STATE["paused"]
            rows.append({"id": sid, "label": label, "frames": visible, "paused": whole,
                         "paused_frames": [f for f in visible if _key(market, sid, f) in _STATE["paused"]]})
        markets[market] = rows
    wind_down = [{"market": m, "id": s, "label": CATALOG[m][s][0]} for m, s in WIND_DOWN if (m, s) in RETIRED]
    return {"version": VERSION, "markets": markets, "wind_down": wind_down, "read_errors": _STATE["read_errors"], "write_errors": _STATE["write_errors"],
            "blocked": dict(_STATE["blocked"])}


def request(payload):
    """Entry point used by the Android service: `{"op": "get" | "set", "market", "strategy", "frame", "paused"}` -> JSON text."""
    try:
        data = json.loads(payload) if isinstance(payload, str) else dict(payload or {})
        if data.get("op") == "set":
            return json.dumps({"ok": True, "state": set_paused(str(data.get("market")), str(data.get("strategy")),
                                                               str(data.get("frame") or ALL), bool(data.get("paused")))},
                              ensure_ascii=False)
        _auto_configure()
        return json.dumps({"ok": True, "state": snapshot()}, ensure_ascii=False)
    except Exception as exc:
        return json.dumps({"ok": False, "error": type(exc).__name__ + ": " + str(exc)[:120]}, ensure_ascii=False)


def reset_for_test():
    with _LOCK:
        _STATE.update({"root": None, "paused": {}, "loaded_from": None, "read_errors": 0, "write_errors": 0, "blocked": {}, "listeners": []})
