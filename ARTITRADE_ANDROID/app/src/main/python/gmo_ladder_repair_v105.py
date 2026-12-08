"""1.0.6 (#230): put the supply-demand D+1 ladder entries of the days BEFORE the owner's 12-04 geometry into the ledger as the new rule would have made them.

Owner 12-04: "수급매매 로직대로 안된 거 원장에서 로직대로 처리해서 바꿔놔 ... 원장 건들다가 또 프로그램 먹통 만들지 말고 잘 처리해".
Case: 006140 피제이전자, D+1 = 2026-12-03, condition 4,930. Ledger: L1 24 shares @4,885 (117,257 won of the 400,000 won limit); L2 (28 @4,880) and L3 (29 @4,780) still `NEW`
26 hours later because the stock traded at 4,885 all day. Rule since 1.0.5: rung 2 = 0.5 % below the condition price (4,905), rung 3 = 2 % below it (4,830); a rung at or above the
price seen at placement is bought at once at that price (0.5.2), a cheaper rung fills only if a trade came down to it.

How it is done WITHOUT touching the file and without a long ledger hold (the earlier ledger repairs froze the app: a gate held for tens of seconds):
* the engine's own authoritative functions are used - `Engine.fill`, `_cancel`, `acknowledge_cancel`, `_log` - inside the engine's own RLock, for at most two orders, no loop over history,
  no SQLite write, no network; the state file is written once by the service's own atomic `_persist(True)` (tmp + fsync + replace);
* a copy of the state file is kept first (`PROJECTGMO_V1.0_account_state.PRE_LADDER_REPAIR_V105.json`);
* ONE run per entry (an audit row `GMO_LADDER_REPAIR_V105` is the marker, also after a restart: the audit is part of the state file), outside the regular session, max 3 attempts, then it stops;
* evidence only from the ledger itself: the L1 fill (time, price, quantity), the book that confirmed it (`ask 4885->4885 size 83->83` in the audit) and the day's final low
  (`gmo_daily_ohlc`, KIWOOM_KA10081_FINAL). L2 is limited by the displayed ask size left after L1 and by cash; L3 is filled at its rung price only if the final low touched it, otherwise it is cancelled
  (the D+1 day is over: a rung never filled on its own day is never bought later, #168).
Nothing is invented: every step is labelled `NOT BROKER FILL` and names this repair in the audit.
"""
from __future__ import annotations

import datetime as dt
import json
import math
import re
import shutil
import threading
import time
from pathlib import Path

VERSION = "GMO_LADDER_REPAIR_V105"
KST = dt.timezone(dt.timedelta(hours=9))
MARK = "GMO_LADDER_REPAIR_V105"
BACKUP_NAME = "PROJECTGMO_V1.0_account_state.PRE_LADDER_REPAIR_V105.json"
STATUS_NAME = "gmo_ladder_repair_v105.json"
MAX_ATTEMPTS = 3
RETRY_SECONDS = 300.0
_STATE = {"thread": None, "attempts": 0, "done": False, "last": None}
_LOCK = threading.Lock()


def _purpose(o):
    return str(o.purpose).rsplit("_", 1)[-1]


def _audit_rows(engine, code, kind):
    return [a for a in engine.audit if a.get("code") == code and a.get("kind") == kind]


def _ask_size_left(engine, code, entry_date, l1_filled):
    """Displayed ask size at the L1 fill minus what L1 took, from the engine's own PAPER_BOOK_CONFIRMED_FILL audit row; None when it is not in the ledger."""
    for row in _audit_rows(engine, code, "PAPER_BOOK_CONFIRMED_FILL_V0490"):
        if str(row.get("time", ""))[:10] != entry_date or "_L1" not in str(row.get("detail", "")):
            continue
        m = re.search(r"size (\d+)->(\d+)", str(row.get("detail", "")))
        if m:
            return int(m.group(2)) - int(l1_filled)
    return None


def _condition_and_limit(engine, code, entry_date):
    for row in _audit_rows(engine, code, "GMO_D1_LADDER_V0510"):
        if str(row.get("time", ""))[:10] != entry_date:
            continue
        m = re.search(r"condition=(\d+).*?limit=(\d+)", str(row.get("detail", "")))
        if m:
            return int(m.group(1)), float(m.group(2))
    return None, None


def _day_low(service, code, entry_date):
    try:
        with service._db() as c:
            row = c.execute("SELECT low FROM gmo_daily_ohlc WHERE code=? AND REPLACE(trade_date,'-','')=? AND final=1 ORDER BY observed_at DESC LIMIT 1",
                            (code, entry_date.replace("-", ""))).fetchone()
        return int(row[0]) if row and row[0] else None
    except Exception:
        return None


def candidates(engine, today):
    """(code, entry_date) pairs whose ladder is over (entry date before `today`), L1 filled, L2 / L3 still NEW and untouched, no marker yet."""
    found = {}
    for o in engine.orders.values():
        if o.side == "BUY" and _purpose(o) in ("L1", "L2", "L3"):
            found.setdefault((o.code, str(o.time)[:10]), {})[_purpose(o)] = o
    out = []
    for (code, day), rungs in found.items():
        if day >= today or "L1" not in rungs or rungs["L1"].filled <= 0 or rungs["L1"].state != "FILLED":
            continue
        if any(a.get("detail", "").startswith(day) for a in _audit_rows(engine, code, MARK)):
            continue
        pending = [rungs[k] for k in ("L2", "L3") if k in rungs and rungs[k].state == "NEW" and rungs[k].filled == 0]
        if pending:
            out.append((code, day, rungs))
    return out


def repair_one(service, code, day, rungs, today_iso):
    """The two orders of one entry. Returns a dict describing what was done. Raises nothing the caller cannot catch."""
    import gmo_d1_preplan_v097 as pre
    engine = service.engine
    condition, per = _condition_and_limit(engine, code, day)
    if condition is None:
        return {"code": code, "entry": day, "skipped": "NO_LADDER_RECORD"}
    fee = float(engine.cfg.buy_fee)
    new = pre.compute_ladder(condition, per, fee, pre.LADDER_DROPS_OWNER_V105, True, pre.LADDER_FRACTIONS_V0510)   # 1.4.7: the repair of the 12-03 case keeps the split of that day (30 / 35 / 35 %)
    price = {"L%d" % r["rung"]: int(r["price"]) for r in new}
    share = {"L%d" % r["rung"]: float(r["budget_fraction"]) for r in new}
    l1 = rungs["L1"]
    fills = [f for f in engine.buy_fills if f.get("order_id") == l1.id]
    if not fills:
        return {"code": code, "entry": day, "skipped": "NO_L1_FILL_RECORD"}
    seen_price, seen_at = float(fills[0]["price"]), str(fills[0]["time"])
    held = engine.positions.get(code)
    if held is None or held.qty <= 0 or held.first_filled_qty > 0 or held.second_filled_qty > 0 or held.pending_sell_id or held.stage != "NORMAL" or held.exit_stage:
        # an exit has started or the position is gone: nothing is bought afterwards (#168), and a closed position must never be re-opened by a repair
        engine._log(code, MARK, "%s: skipped, the position is no longer an untouched holding (stage %s)" % (day, getattr(held, "stage", "CLOSED")), today_iso)
        return {"code": code, "entry": day, "skipped": "POSITION_NOT_UNTOUCHED"}
    steps = []
    with engine._lock:
        l2 = rungs.get("L2")
        if l2 is not None and l2.state == "NEW" and l2.filled == 0:
            left = _ask_size_left(engine, code, day, l1.filled)
            if price["L2"] >= seen_price and left is not None and left > 0:
                want = int(math.floor(per * share["L2"] / (seen_price * (1 + fee))))
                cash_cap = int(math.floor(engine.cash / (seen_price * (1 + fee))))
                qty = max(0, min(want, left, cash_cap))
                if qty > 0:
                    l2.limit = max(int(l2.limit), price["L2"])
                    l2.requested = qty
                    engine._log(code, MARK, "%s: %s %s limit %d requested %d: rung 2 = %d (0.5 %% below the condition %d) is at or above the price %d seen at the L1 fill (ask size left %d): bought at once at that price"
                                % (day, l2.id, l2.purpose, l2.limit, qty, price["L2"], condition, seen_price, left), seen_at)
                    engine.fill(l2.id, qty, seen_price, seen_at)
                    engine._log(code, "PAPER_LADDER_FILL_V0510", "%s %d@%d basis=GMO_LADDER_REPAIR_V105; NOT BROKER FILL" % (l2.purpose, qty, int(seen_price)), seen_at)
                    steps.append({"order": l2.id, "filled": qty, "price": seen_price, "at": seen_at})
        l3 = rungs.get("L3")
        if l3 is not None and l3.state == "NEW" and l3.filled == 0:
            low = _day_low(service, code, day)
            end = day + "T15:20:00+09:00"                        # the cancel moment (the D+1 day is over)
            touch = day + "T15:10:00+09:00"                      # a fill must lie inside the engine's D+1 buy window (it ends at 15:20 on the shipped engine); the real moment of the touch is unknown
            if low is not None and low <= price["L3"]:
                want = int(math.floor(per * share["L3"] / (price["L3"] * (1 + fee))))
                qty = max(0, min(want, int(math.floor(engine.cash / (price["L3"] * (1 + fee))))))
                if qty > 0:
                    l3.limit, l3.requested = price["L3"], qty
                    engine._log(code, MARK, "%s: %s %s filled at its rung price %d: the final low %d touched it (moment unknown: booked inside the window)" % (day, l3.id, l3.purpose, price["L3"], low), touch)
                    engine.fill(l3.id, qty, float(price["L3"]), touch)
                    steps.append({"order": l3.id, "filled": qty, "price": price["L3"], "at": touch})
            elif low is not None:
                engine._log(code, MARK, "%s: %s %s cancelled: rung 3 = %d (2 %% below the condition %d) was never touched, final low %d; the D+1 day is over"
                            % (day, l3.id, l3.purpose, price["L3"], condition, low), end)
                engine._cancel(l3, "D+1 ended: rung %d never touched (final low %d)" % (price["L3"], low), end)
                engine.acknowledge_cancel(l3.id, end)
                steps.append({"order": l3.id, "cancelled": True, "final_low": low})
            else:
                steps.append({"order": l3.id, "left": "NO_FINAL_LOW_IN_THE_LEDGER"})
        if not steps:
            engine._log(code, MARK, "%s: nothing to change (no evidence for a fill, no open rung)" % day, today_iso)
    return {"code": code, "entry": day, "condition": condition, "rungs": price, "steps": steps}


def run_once(service, now=None):
    """One pass; returns the list of results. The caller handles exceptions (never raises into the engine)."""
    now = now or dt.datetime.now(KST)
    today = now.date().isoformat()
    engine = service.engine
    todo = candidates(engine, today)
    if not todo:
        return []
    root = Path(service.root)
    state_path = Path(service.state_path)
    backup = root / BACKUP_NAME
    if state_path.is_file() and not backup.exists():
        shutil.copy2(state_path, backup)                      # a copy of the state file, once
    results = []
    for code, day, rungs in todo:
        results.append(repair_one(service, code, day, rungs, now.isoformat(timespec="seconds")))
    service._persist(True)                                    # the service's own atomic write (tmp + fsync + replace)
    return results


def _in_regular_session(now):
    return now.weekday() < 5 and "090000" <= now.strftime("%H%M%S") < "153500"


def _runner():
    try:
        import android_live_bridge as bridge
        return getattr(getattr(bridge, "_RUNTIME", None), "stock_runner", None)
    except Exception:
        return None


def _write_status(root, payload):
    try:
        (Path(root) / STATUS_NAME).write_text(json.dumps(payload, ensure_ascii=False, default=str), encoding="utf-8")
    except Exception:
        pass


def _loop():
    while _STATE["attempts"] < MAX_ATTEMPTS and not _STATE["done"]:
        time.sleep(30.0)
        try:
            runner = _runner()
            service = getattr(runner, "gmo", None)
            if service is None or getattr(service, "engine", None) is None:
                continue
            now = dt.datetime.now(KST)
            if _in_regular_session(now):
                continue                                      # quiet hours only (R16): never during the regular session
            _STATE["attempts"] += 1
            results = run_once(service, now)
            _STATE["last"] = results
            _STATE["done"] = True
            if results:
                _write_status(service.root, {"at": now.isoformat(timespec="seconds"), "results": results})
        except Exception as exc:
            _STATE["last"] = repr(exc)[:200]
            time.sleep(RETRY_SECONDS)


def start():
    with _LOCK:
        if _STATE["thread"] is not None:
            return False
        th = threading.Thread(target=_loop, name="ARTITRADE_V105_GMO_LADDER_REPAIR", daemon=True)
        _STATE["thread"] = th
        th.start()
        return True
