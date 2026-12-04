"""1.0.4 (#228): stock reference-bar (AT) exits must not depend on the live tick pipeline.

Owner report (12-04, repeated): after the first take-profit the price fell back to the buy price and the rest was not sold.

Evidence (error export 2026-12-04 11:03, `feed_health_v0450.jsonl`, `ARTITRADE_D.sqlite3`):
* Every regular session since 11-30 the Kiwoom feed pipeline discards 94-98 % of the frames (12-03 10:00-11:00: 2,011 processed, 69,309 discarded;
  feed queue 2,500-3,800, scheduling lag up to 3.8 s, 1011 ping time-outs, gate holders up to 24 s). The vendor rules drop every frame / tick that is
  older than 3 s when the consumer reaches it - a safety rule that stays - so the exit decision of a HELD stock is only evaluated for the few ticks
  that happen to be fresh.
* 090360 (로보스타, day, entry 67,500): TP1 12-03 16:56 @70,700 (3 of 7). The +1 % protection line is 68,175. On 12-04 the app itself recorded real 0B prints
  of 68,000 (09:20), 68,100 (09:21-09:22), 68,000 (09:47) in its minute bars, the plan's last evaluated tick was 10:09:31, and the remaining 4 shares were
  still open at the export (11:03; last_price still 70,700 of the day before). The rule `NL1118_AFTER_FIRST_PLUS_1_STOP` was correct and was never asked.
* 09:53-10:09 the phone had no network at all ("Network is unreachable"), a second blind period.
* Stock AT top-ups (FIX8 lots bought after the first fill) never refreshed the plan: 9 of 39 positions carried a `qty0` of the FIRST lot only
  (066970 day: qty0 2 of 7 -> TP1 sold 1 share and TP2 1 share, the other 5 were counted as the last third).

Root fix (overlay only; vendor engine, 3 s freshness rules, `exit_signal` and every price rule unchanged):
1. PRINT RING: every real 0B print of a held code is kept at RECEIVE time (the socket loop, before any queue, via `at_close_bridge.publish`).
2. REPLAY: a sentinel thread looks every second at prints older than 3.5 s (the live path has had its chance) that are newer than the plan's last evaluated
   tick, finds the FIRST print at which `exit_signal` fires and books it through the unchanged `_act` / `_sell` path at THAT print's price and time
   (fill method LIVE_KRX_0B_TRADE_TOUCH_REPLAY_V104, audit row STOCK_AT_REMAINDER_REPLAY_V104). A real stop-limit order would have filled there.
3. BAR CATCH-UP for blind periods (no prints at all): a completed 1-minute bar (official KA10080 or app-built) that proves a trade at or below a STOP line
   (never a target - R15: a candle high is no proof of a fill) books the stop at min(line, bar open), rounded down to the tick.
4. QUANTITIES: after a top-up the plan's `qty0` and the PAPER resting rows follow the position's real lot size (only while nothing was sold; the price
   reference stays the first verified fill, 0.9.4).
"""
from __future__ import annotations

import collections
import datetime as dt
import json
import threading
import time

VERSION = "STOCK_REMAINDER_GUARD_V104"
KST = dt.timezone(dt.timedelta(hours=9))
RING_MAX = 400
REPLAY_AFTER = 3.5          # seconds: fresher prints still belong to the live path
LOOP_SECONDS = 1.0
HELD_REFRESH = 4.0
BAR_GAP_SECONDS = 90.0      # no evaluated tick for this long while the market is open -> look at completed 1-minute bars
BAR_EVERY = 20.0
FILL_METHOD = "LIVE_KRX_0B_TRADE_TOUCH_REPLAY_V104"
BAR_FILL_METHOD = "KIWOOM_1M_LOW_STOP_REPLAY_V104"
STOP_REASONS = ("NL1118_AFTER_FIRST_PLUS_1_STOP", "NL1118_PRE_FIRST_RETURN_TO_ENTRY", "NL1118_REFERENCE_HARD_STOP",
                "NL1118_AFTER_SECOND_FIRST_FLOOR", "NL1118_AFTER_SECOND_TRAIL")
STATE_KEYS = ("seen_above_entry", "rte_armed_v0340", "peak_after_second")

_HELD = frozenset()
_RING = {}
_SEEN = {}
_BAR_LAST = {}
_STATE = {"installed": False, "thread": None, "replays": 0, "bar_replays": 0, "errors": 0, "resynced": 0, "last_error": ""}
_LOCK = threading.Lock()


# ------------------------------------------------------------------ receive side (must stay tiny: it runs in the socket loop)
def on_message(msg, now=None):
    held = _HELD
    if not held or not isinstance(msg, dict) or msg.get("trnm") != "REAL":
        return
    t = time.time() if now is None else now
    for row in msg.get("data") or ():
        try:
            if row.get("type") != "0B":
                continue
            item = str(row.get("item") or "")
            code = item[:6] if item[:6].isdigit() else "".join(ch for ch in item if ch.isdigit())[-6:]
            if code not in held:
                continue
            price = abs(int(float(str((row.get("values") or {}).get("10") or 0).replace(",", ""))))
            if price <= 0:
                continue
            ring = _RING.get(code)
            if ring is None:
                ring = _RING.setdefault(code, collections.deque(maxlen=RING_MAX))
            ring.append((t, "NXT" if "NX" in item.upper() else "KRX", price))
        except Exception:
            _STATE["errors"] += 1


def stamp(t):
    return dt.datetime.fromtimestamp(t, KST).strftime("%Y%m%d%H%M%S")


# ------------------------------------------------------------------ pure rule evaluation
def first_breach(plan, prints):
    """prints: [(at 'YYYYmmddHHMMSS', price)] in time order. Returns (index, reason, state_before_the_fire) or None.
    The unchanged `exit_signal` is asked print by print on a copy, so `seen_above_entry` / peaks are built exactly as the live path would have."""
    import new_legacy_1118_policy as nl
    sim = dict(plan)
    for i, (at, price) in enumerate(prints):
        try:
            when = dt.datetime.strptime(str(at), "%Y%m%d%H%M%S").replace(tzinfo=KST)
        except ValueError:
            continue
        before = {k: sim.get(k) for k in STATE_KEYS if k in sim}
        due = nl.exit_signal(sim, float(price), when, None)
        if due is not None:
            return i, due[0], before
    return None


def _tick(price):
    try:
        import partial_entry_v094 as pe
        tick = pe.tick_size("stock", price)
        return int(tick) if tick else 1
    except Exception:
        return 1


def line_for(plan, reason):
    entry = float(plan.get("entry") or 0)
    if reason == "NL1118_AFTER_FIRST_PLUS_1_STOP":
        return entry * 1.01
    if reason == "NL1118_PRE_FIRST_RETURN_TO_ENTRY":
        return entry
    if reason == "NL1118_REFERENCE_HARD_STOP":
        return float(plan.get("stop") or 0)
    if reason == "NL1118_AFTER_SECOND_FIRST_FLOOR":
        return float(plan.get("first") or 0)
    if reason == "NL1118_AFTER_SECOND_TRAIL":
        return float(plan.get("peak_after_second") or entry) * (1 - float(plan.get("trail") or 0))
    return 0.0


def bar_breach(plan, bars):
    """bars: [(ts 'YYYYmmddHHMM00', open, high, low)] completed 1-minute bars in time order.
    A STOP line only: the bar's low is a real trade at or below the line. Returns (ts, price, reason, state_before) or None."""
    import new_legacy_1118_policy as nl
    sim = dict(plan)
    for ts, o, h, l in bars:
        try:
            when = dt.datetime.strptime(str(ts)[:12] + "30", "%Y%m%d%H%M%S").replace(tzinfo=KST)
        except ValueError:
            continue
        nl.exit_signal(sim, float(h), when, None)          # builds seen_above_entry / peaks only; a high never books anything
        before = {k: sim.get(k) for k in STATE_KEYS if k in sim}
        due = nl.exit_signal(dict(sim), float(l), when, None)
        if due is not None and due[0] in STOP_REASONS:
            line = line_for(plan, due[0])
            raw = min(line, float(o)) if o else line
            tick = _tick(raw)
            price = int(raw // tick * tick)
            if price > 0 and price <= line + 1e-9:
                return str(ts)[:12] + "30", price, due[0], before
        nl.exit_signal(sim, float(l), when, None)
    return None


# ------------------------------------------------------------------ quantities after a top-up
def resync_quantities(c, position_id):
    """The plan was written from the FIRST fill; a FIX8 top-up raises the lot. Only while nothing was sold."""
    import new_legacy_1118_policy as nl
    import new_legacy_1118_resting as resting
    import reference_1118_runtime as ref
    pos = c.execute("SELECT * FROM positions WHERE id=? AND status='OPEN'", (int(position_id),)).fetchone()
    plan = ref._read(c, int(position_id))
    if pos is None or plan is None or plan.get("market") != "stock":
        return False
    total = int(pos["entry_qty"])
    if (int(plan.get("stage", 0)) > 0 or float(plan.get("stage1_filled", 0) or 0) > 0 or float(plan.get("stage2_filled", 0) or 0) > 0
            or int(pos["qty"]) != total or float(plan.get("qty0", 0) or 0) == float(total)):
        return False
    plan["qty0"] = float(total)
    plan["qty"] = float(total)
    first_q, second_q = nl.stage_quantity(total, "stock", 1), nl.stage_quantity(total, "stock", 2)
    plan["sell_intents"][0]["quantity"] = first_q
    plan["sell_intents"][1]["quantity"] = second_q
    ref._save(c, plan)
    resting.place(c, int(position_id), "stock", plan["symbol"], pos["tf"], str(pos["entry_ts"]), resting.amount(total), plan["first"], plan["second"],
                  resting.amount(first_q), resting.amount(second_q), paper=True)
    _STATE["resynced"] += 1
    return True


def repair_open_positions(c):
    n = 0
    for r in c.execute("SELECT id FROM positions WHERE status='OPEN' AND qty>0 AND exit_policy='NEW_LEGACY_1118'").fetchall():
        try:
            if resync_quantities(c, r["id"]):
                n += 1
        except Exception:
            _STATE["errors"] += 1
    return n


# ------------------------------------------------------------------ sentinel
def _runner():
    try:
        import android_live_bridge as bridge
        return getattr(getattr(bridge, "_RUNTIME", None), "stock_runner", None)
    except Exception:
        return None


def refresh_held(runner):
    """Codes of OPEN stock AT positions (plain read, no ledger gate)."""
    global _HELD
    with runner.engine.store.connect() as c:
        rows = c.execute("SELECT id,code FROM positions WHERE status='OPEN' AND qty>0 AND exit_policy='NEW_LEGACY_1118'").fetchall()
    codes = frozenset(str(r["code"]) for r in rows)
    _HELD = codes
    for gone in [k for k in _RING if k not in codes]:
        _RING.pop(gone, None)
        _SEEN.pop(gone, None)
    return {str(r["code"]): int(r["id"]) for r in rows}


def _venue_ok(engine, c, pos, venue, at):
    from d_v19_portfolio import _position_exit_venue
    when = dt.datetime.strptime(at, "%Y%m%d%H%M%S").replace(tzinfo=KST)
    return bool(_position_exit_venue(engine._origin_venue(c, pos["id"]), pos, venue, when))


def _book(engine, c, pos, plan, at, price, reason, method, extra):
    import reference_1118_runtime as ref
    ctx = engine._execution_context
    old = getattr(ctx, "fill_method", None)
    ctx.fill_method = method
    try:
        out = ref._act(engine, c, pos, {"open": price, "high": price, "low": price, "close": price, "volume": 0, "code": pos["code"]}, at)
    finally:
        if old is None:
            try:
                del ctx.fill_method
            except AttributeError:
                pass
        else:
            ctx.fill_method = old
    sold = c.execute("SELECT 1 FROM executions WHERE position_id=? AND ts=? AND side='SELL' AND fill_method=? LIMIT 1", (pos["id"], at, method)).fetchone()
    try:
        engine.store.audit(c, "stock-remainder-replay:%s:%s:%s" % (pos["id"], reason, at), at, pos["tf"], pos["code"], "STOCK_AT_REMAINDER_REPLAY_V104",
                           dict(extra, reason=reason, price=int(price), position_id=int(pos["id"]), booked=bool(sold), method=method,
                                note="the real print / bar was observed earlier than the live path could evaluate it; booked at that price and time"))
    except Exception:
        pass
    return bool(sold)


def process_code(runner, code, ripe, held_ids):
    """Replay for one held code. `ripe` = [(recv_t, venue, price)] older than REPLAY_AFTER."""
    import reference_1118_runtime as ref
    engine = runner.engine
    store = engine.store
    booked = 0
    for pid in held_ids:
        with store.connect() as c:                                   # cheap pre-check without the ledger gate
            pos = c.execute("SELECT * FROM positions WHERE id=? AND status='OPEN' AND qty>0", (pid,)).fetchone()
            plan = ref._read(c, pid) if pos is not None else None
            if plan is None:
                continue
            last = str(plan.get("last_verified_tick_at") or "")
            prints = []
            for t, venue, price in ripe:
                at = stamp(t)
                if at > last and at > str(pos["entry_ts"]) and _venue_ok(engine, c, pos, venue, at):
                    prints.append((at, price))
            if not prints or first_breach(plan, prints) is None:
                continue
        with store.lock.urgent(), store.connect() as c:              # the same urgent lane as the live tick
            pos = c.execute("SELECT * FROM positions WHERE id=? AND status='OPEN' AND qty>0", (pid,)).fetchone()
            plan = ref._read(c, pid) if pos is not None else None
            if plan is None:
                continue
            last = str(plan.get("last_verified_tick_at") or "")
            prints = [(at, price) for at, price in prints if at > last]
            hit = first_breach(plan, prints) if prints else None
            if hit is None:
                continue
            idx, reason, before = hit
            at, price = prints[idx]
            plan.update({k: v for k, v in before.items() if v is not None})
            ref._save(c, plan)
            ok = _book(engine, c, pos, plan, at, price, reason, FILL_METHOD, {"source": "RECEIVE_RING", "ring_prints": len(ripe), "lag_s": round(time.time() - ripe[-1][0], 1)})
            if ok:
                booked += 1
                _STATE["replays"] += 1
    if booked:
        try:
            runner._ledger_changed()
        except Exception:
            pass
    return booked


def bar_catchup(runner, code, held_ids, now):
    import reference_1118_runtime as ref
    engine = runner.engine
    store = engine.store
    booked = 0
    stamp_now = stamp(now)
    for pid in held_ids:
        with store.connect() as c:
            pos = c.execute("SELECT * FROM positions WHERE id=? AND status='OPEN' AND qty>0", (pid,)).fetchone()
            plan = ref._read(c, pid) if pos is not None else None
            if plan is None:
                continue
            last = str(plan.get("last_verified_tick_at") or str(pos["entry_ts"]))
            gap = (dt.datetime.strptime(stamp_now, "%Y%m%d%H%M%S") - dt.datetime.strptime(last, "%Y%m%d%H%M%S")).total_seconds()
            if gap < BAR_GAP_SECONDS or not ("090100" <= stamp_now[8:] < "153000"):
                continue
            floor = max(last[:12] + "00", str(pos["entry_ts"])[:12] + "00")
            rows = c.execute("""SELECT ts,open,high,low FROM bars WHERE code=? AND frame='1m' AND ts>? AND ts<=? AND substr(ts,9,4)>='0900' AND substr(ts,9,4)<'1530'
                               ORDER BY ts""", (code, floor, (dt.datetime.strptime(stamp_now, "%Y%m%d%H%M%S") - dt.timedelta(seconds=60)).strftime("%Y%m%d%H%M00"))).fetchall()
            bars = [(r["ts"], r["open"], r["high"], r["low"]) for r in rows]
            if not bars or bar_breach(plan, bars) is None:
                continue
        with store.lock.urgent(), store.connect() as c:
            pos = c.execute("SELECT * FROM positions WHERE id=? AND status='OPEN' AND qty>0", (pid,)).fetchone()
            plan = ref._read(c, pid) if pos is not None else None
            if plan is None:
                continue
            hit = bar_breach(plan, [b for b in bars if b[0][:12] > str(plan.get("last_verified_tick_at") or "")[:12]])
            if hit is None:
                continue
            at, price, reason, before = hit
            plan.update({k: v for k, v in before.items() if v is not None})
            ref._save(c, plan)
            if _book(engine, c, pos, plan, at, price, reason, BAR_FILL_METHOD, {"source": "COMPLETED_1M_BAR", "bars_checked": len(bars)}):
                booked += 1
                _STATE["bar_replays"] += 1
    if booked:
        try:
            runner._ledger_changed()
        except Exception:
            pass
    return booked


def _loop():
    last_refresh = 0.0
    last_bar = 0.0
    repaired = False
    while True:
        time.sleep(LOOP_SECONDS)
        try:
            runner = _runner()
            if runner is None or getattr(runner, "engine", None) is None:
                continue
            now = time.time()
            if now - last_refresh >= HELD_REFRESH:
                last_refresh = now
                ids = refresh_held(runner)
                if not ids:
                    continue
                if not repaired:
                    repaired = True                              # once per process: lots bought before this version carry a first-lot plan
                    with runner.engine.store.lock, runner.engine.store.connect() as c:
                        repair_open_positions(c)
            # a code can hold several positions (frames): ask the DB for all of them
            for code in list(_HELD):
                ring = _RING.get(code)
                ripe = [x for x in list(ring) if now - x[0] >= REPLAY_AFTER] if ring else []
                if ripe and ripe[-1][0] > _SEEN.get(code, 0.0):
                    _SEEN[code] = ripe[-1][0]
                    process_code(runner, code, ripe, _ids_for(runner, code))
                if now - last_bar >= BAR_EVERY:
                    bar_catchup(runner, code, _ids_for(runner, code), now)
            if now - last_bar >= BAR_EVERY:
                last_bar = now
        except Exception as exc:
            _STATE["errors"] += 1
            _STATE["last_error"] = repr(exc)[:200]


def _ids_for(runner, code):
    with runner.engine.store.connect() as c:
        return [int(r["id"]) for r in c.execute("SELECT id FROM positions WHERE code=? AND status='OPEN' AND qty>0 AND exit_policy='NEW_LEGACY_1118' ORDER BY id", (code,)).fetchall()]


def start():
    with _LOCK:
        if _STATE["thread"] is not None:
            return False
        th = threading.Thread(target=_loop, name="ARTITRADE_STOCK_REMAINDER_GUARD", daemon=True)
        _STATE["thread"] = th
        th.start()
        return True


def install():
    """Receive-side tap (the original publish is ALWAYS called first and its result returned) + the sentinel thread."""
    if _STATE["installed"]:
        return
    import os
    import at_close_bridge
    native = at_close_bridge.publish

    def publish(msg):
        result = native(msg)
        try:
            on_message(msg)
        except Exception:
            _STATE["errors"] += 1
        return result

    publish._v104_guard = True
    at_close_bridge.publish = publish
    _STATE["installed"] = True
    if os.environ.get("ARTITRADE_DISABLE_BREADCRUMB") != "1":
        start()
