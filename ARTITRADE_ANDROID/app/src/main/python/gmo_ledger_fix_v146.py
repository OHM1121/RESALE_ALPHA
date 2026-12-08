"""1.4.7 (owner 2026-12-08): supply-demand ledger correction of HD건설기계 (267270): the position of D+1 2026-12-08 is set to 4 shares.

Owner: the entry was 1 share at 81,400 (condition 82,100); per-stock limit 500,000 won (seed 2,000,000 / 4 holdings of the operation settings) and the new split 60 / 25 / 15 % give 3 + 1 shares: "수량 4개 보유중인걸로 원장 수정".
Done like the 1.0.6 ladder repair (no long ledger hold, nothing written outside the engine): the engine's own `fill` / `_cancel` / `acknowledge_cancel` / `_log` inside its RLock for a handful of
orders, the added shares at the price of the real fill (81,400 won = the position's average price, nothing invented), a copy of the state file first, ONE run (the audit row GMO_LEDGER_FIX_V146 is
the marker, it is part of the state file), the state file written once by the service's own atomic `_persist(True)`. Rungs that are still waiting are cancelled (the target quantity is reached).
"""
from __future__ import annotations

import datetime as dt
import json
import shutil
import threading
import time
from pathlib import Path

VERSION = "GMO_LEDGER_FIX_V146"
KST = dt.timezone(dt.timedelta(hours=9))
CODE = "267270"
ENTRY = "2026-12-08"
TARGET_QTY = 4
BACKUP_NAME = "PROJECTGMO_V1.0_account_state.PRE_LEDGER_FIX_V146.json"
MAX_ATTEMPTS = 20
_STATE = {"thread": None, "attempts": 0, "done": False, "last": None}
_LOCK = threading.Lock()


def _orders(engine):
    out = [o for o in engine.orders.values() if o.side == "BUY" and o.code == CODE and str(o.time)[:10] == ENTRY]
    return sorted(out, key=lambda o: o.id)


def apply(service, now=None):
    """Returns a dict describing what was done, or None when there is nothing to do yet / any more. Raises nothing the caller cannot catch."""
    now = now or dt.datetime.now(KST)
    engine = service.engine
    with engine._lock:
        if any(VERSION in str(x) for x in engine.audit):
            return {"skipped": "ALREADY_DONE"}
        pos = engine.positions.get(CODE)
        if pos is None or str(pos.entry_date) != ENTRY or pos.total_qty <= 0:
            return None                                          # the position is not (yet) in the ledger
        if pos.total_qty >= TARGET_QTY:
            engine._log(CODE, VERSION, "no change: %d shares already" % pos.total_qty, now.isoformat(timespec="seconds"))
            service._persist(True)
            return {"skipped": "ALREADY_%d" % pos.total_qty}
        if pos.first_filled_qty > 0 or pos.second_filled_qty > 0 or pos.pending_sell_id or pos.stage != "NORMAL" or pos.exit_stage:
            engine._log(CODE, VERSION, "skipped: an exit has started", now.isoformat(timespec="seconds"))
            return {"skipped": "EXIT_STARTED"}
        root, state_path = Path(service.root), Path(service.state_path)
        if state_path.is_file() and not (root / BACKUP_NAME).exists():
            shutil.copy2(state_path, root / BACKUP_NAME)
        price = float(pos.entry_price)
        fills = [f for f in engine.buy_fills if f.get("code") == CODE and str(f.get("time", ""))[:10] == ENTRY]
        at = str(fills[0]["time"]) if fills else now.isoformat(timespec="seconds")
        orders = _orders(engine)
        rung = {str(o.purpose).rsplit("_", 1)[-1]: o for o in orders}
        steps = []
        need = TARGET_QTY - int(pos.total_qty)
        l1, l2 = rung.get("L1"), rung.get("L2")
        # rung 1 up to 3 shares (60 % of the 500,000 won limit at 82,100), the rest on rung 2 when it exists, else on rung 1
        add1 = min(need, max(0, 3 - int(l1.filled))) if l1 is not None else 0
        rest = need - add1
        add2 = rest if (l2 is not None and rest > 0) else 0
        if l1 is not None:
            add1 += rest - add2
        for order, qty in ((l1, add1), (l2, add2)):
            if order is None or qty <= 0:
                continue
            if order.state not in ("OPEN", "NEW"):
                order.state = "OPEN"
            order.requested = int(order.filled) + qty
            order.limit = max(int(order.limit), int(price + 0.999))
            engine._log(CODE, VERSION, "%s %s: +%d shares at the real fill price %d (owner ledger fix to %d shares)" % (order.id, order.purpose, qty, int(price), TARGET_QTY), at)
            engine.fill(order.id, qty, price, at)
            steps.append({"order": order.id, "added": qty, "price": price})
        for order in _orders(engine):
            if order.state in ("OPEN", "NEW") and int(order.filled) < int(order.requested):
                engine._cancel(order, "owner ledger fix: %d shares reached" % TARGET_QTY, at)
                if order.state == "CANCEL_REQUESTED":
                    engine.acknowledge_cancel(order.id, at)
                steps.append({"order": order.id, "cancelled": True})
        engine._log(CODE, VERSION, "position %s set to %d shares at %.0f won average" % (CODE, TARGET_QTY, engine.positions[CODE].entry_price), at)
    service._persist(True)
    return {"code": CODE, "qty": TARGET_QTY, "steps": steps}


def _runner():
    try:
        import android_live_bridge as bridge
        return getattr(getattr(bridge, "_RUNTIME", None), "stock_runner", None)
    except Exception:
        return None


def _loop():
    while _STATE["attempts"] < MAX_ATTEMPTS and not _STATE["done"]:
        time.sleep(30.0)
        try:
            service = getattr(_runner(), "gmo", None)
            if service is None or getattr(service, "engine", None) is None:
                continue
            _STATE["attempts"] += 1
            result = apply(service)
            _STATE["last"] = result
            if result is not None:
                _STATE["done"] = True
                try:
                    (Path(service.root) / "gmo_ledger_fix_v146.json").write_text(json.dumps(result, ensure_ascii=False, default=str), encoding="utf-8")
                except Exception:
                    pass
        except Exception as exc:
            _STATE["last"] = repr(exc)[:200]


def start():
    with _LOCK:
        if _STATE["thread"] is not None:
            return False
        th = threading.Thread(target=_loop, name="ARTITRADE_V146_GMO_LEDGER_FIX", daemon=True)
        _STATE["thread"] = th
        th.start()
        return True
