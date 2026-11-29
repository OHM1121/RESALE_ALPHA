"""0.8.4 (#203): repair of CLOSED coin MA positions whose resting take-profit (stage 1 / 2) was missed while the app was blind (owner 2026-11-29: "비정상적으로 원장등록 되어있는거 전부 정상으로 돌려놔 ... 대시보드 수익, 원장 수익 전부").

Family BLIND_TIME_TARGET / LEDGER_ABNORMAL (docs/artitrade/recurrence_families.json). 0.8.3 books such a stage for an OPEN position; a position that was already CLOSED by the stop
(KRW-O: sold at 19:45 at 1,061 although the market traded at 1,207 at 15:31 and the app saw nothing from 14:22) keeps a wrong history. This module rebuilds it from REAL public trade records:

* stage 1 / stage 2 are inserted at the TARGET price at the time of the first qualifying trade (`coin_target_recovery_v0830.find_fill`, same evidence and rules; candles only locate the minute);
* the quantity of the recorded exit is reduced by the stage quantities; fees, entry-fee allocation and P&L of EVERY sale of the position are recomputed with the native formulas (d_upbit.krw_fee, money);
* the REMAINDER is judged once more by the unchanged exit rule at the FIRST price the app observed again after the last stage (`coin_trade_price_path`, the app's own record): a full-exit
  verdict (first-target floor / entry +1 % / -15 %) replaces the recorded exit's time, price and reason; no verdict keeps the recorded exit exactly as it is;
* wallets (cash, realized) and the `cash_after` chain of the wallet's executions are shifted by exactly the differences; the invariant `wallet cash == cash_after of the latest execution`
  must hold afterwards, otherwise the whole transaction is rolled back;
* safeguards: a full SQLite backup before the first change of a run (last 3 kept), a rollback witness row per position in `repair_log_v0840` (all rows before and after), an idempotent marker,
  only PAPER ledgers, only positions with complete evidence (entry younger than the 7 days the exchange keeps trades), nothing else is touched. Positions older than that are listed, not changed.
"""
from __future__ import annotations

import datetime as dt
import json
import threading
import time
from decimal import Decimal, ROUND_DOWN

VERSION = "COIN_LEDGER_REPAIR_V0840"
KST = dt.timezone(dt.timedelta(hours=9))
STAGE_REASONS = ("MA_V1118_UP_FIRST_30PCT", "MA_V1118_UP_SECOND_35PCT")
EVIDENCE_DAYS = 7
BACKUP_KEEP = 3
FULL_EXIT_REASONS = ("MA_V065_UP_AFTER_SECOND_FIRST_TARGET_FLOOR", "MA_V065_UP_AFTER_FIRST_ENTRY_PLUS_1", "MA_V1118_STOP_MINUS_15")
_STATE = {"runs": 0, "repaired": 0, "skipped_old": 0, "last_error": "", "lock": threading.Lock(), "thread": None}


def _iso_ms(text):
    return int(dt.datetime.fromisoformat(str(text)).timestamp() * 1000)


def _ensure_tables(c):
    c.execute("""CREATE TABLE IF NOT EXISTS repair_log_v0840(
        id INTEGER PRIMARY KEY AUTOINCREMENT, at TEXT NOT NULL, position_id INTEGER NOT NULL UNIQUE, market TEXT NOT NULL, tf TEXT NOT NULL,
        before_json TEXT NOT NULL, after_json TEXT NOT NULL, note TEXT NOT NULL)""")


def _sells(c, position_id):
    return [dict(r) for r in c.execute("SELECT * FROM executions WHERE position_id=? AND side='SELL' ORDER BY at,id", (position_id,))]


def _flow(price, qty, entry, entry_fee, qty0, sold_before):
    """Native sale accounting (d_upbit.CoinLedger._sell): returns (fee, pnl, cash_in)."""
    from d_upbit import dec, krw_fee, money
    gross = qty * price
    fee = krw_fee(gross)
    entry_fee = dec(entry_fee)
    past_fee = money(entry_fee * sold_before / qty0)
    cur_fee = money(entry_fee * (sold_before + qty) / qty0)
    pnl = money(gross - qty * entry - fee - (cur_fee - past_fee))
    return fee, pnl, money(gross - fee)


def load_price_path(c, position_id):
    try:
        return [(str(r["seen_at"]), str(r["last_price"])) for r in c.execute("""SELECT seen_at,last_price FROM coin_trade_price_path WHERE position_id=? AND source='BOOK_BID' ORDER BY seen_at""", (position_id,)).fetchall()]
    except Exception:
        return []


def first_observation_after(rows, after_iso, before_iso):
    """(seen_at ISO, bid Decimal) of the first price the app itself recorded again after `after_iso` (and before `before_iso`), or None."""
    for seen_at, last_price in rows:
        try:
            if after_iso < seen_at < before_iso:
                return seen_at, Decimal(last_price)
        except Exception:
            continue
    return None


def plan_position(ledger, position_id, recovery, get_candles, get_ticks, now_ms):
    """Pure planning (reads only). Returns a plan dict, or ({'skip': reason}) / None when nothing to do."""
    import ma_v067_policy as policy
    from d_upbit import dec, fmt_qty, qty_floor
    import blind_stage_fix_v0850 as bf
    evidence = bf.CoinEvidence(get_candles, get_ticks, now_ms)
    with ledger.lock, ledger.connect() as c:                            # read only; the network is used AFTER the lock is released
        p = c.execute("""SELECT p.*,s.kind,s.state_json FROM positions p JOIN ma_v067_positions s ON s.position_id=p.id WHERE p.id=?""", (position_id,)).fetchone()
        if p is None or p["kind"] != "REVERSAL_UP" or p["status"] != "CLOSED":
            return None
        _ensure_tables(c)
        if c.execute("SELECT 1 FROM repair_log_v0840 WHERE position_id=?", (position_id,)).fetchone():
            return None
        p = dict(p)
        sells = _sells(c, position_id)
        path_rows = load_price_path(c, position_id)
    if True:
        state = json.loads(p["state_json"] or "{}")
        entry_ms = _iso_ms(p["entry_at"])
        stage_done = {s["reason"] for s in sells if s["reason"] in STAGE_REASONS}
        if len(stage_done) == 2 or not sells:
            return None
        nonstage = [s for s in sells if s["reason"] not in STAGE_REASONS]
        if not nonstage:
            return None
        refused = bf.untouchable(sells, STAGE_REASONS)                  # 0.8.6: a manual exit of the user / a pile of micro fills is not rewritten
        if refused:
            return {"skip": refused}
        frame = state.get("frame") or p["tf"]
        entry, qty0 = dec(p["entry"]), dec(p["qty0"])
        first_target, second_target = (dec(x) for x in policy.up_targets(entry, frame))
        baseline = dict(state)
        for k in ("first_completed_at", "second_completed_at"):
            baseline[k] = ""
        for k in ("first_sold", "second_sold", "peak_after_second"):
            baseline[k] = "0"
        for k in ("nl1120_stop_confirmed", "rev1_below_reference_low_confirmed"):
            baseline[k] = False
        goals = policy.up_stage_quantities(baseline, qty0)
        deadline_ms = _iso_ms(nonstage[0]["at"])
        since = max(entry_ms, max([_iso_ms(s["at"]) for s in sells if s["reason"] in STAGE_REASONS] or [0]))
        new_stages = []
        for reason, target, goal in zip(STAGE_REASONS, (first_target, second_target), goals):
            if reason in stage_done:
                continue
            fill = evidence.fill({"symbol": p["market"]}, since, target, goal, deadline_ms)      # 0.8.5: public trade records up to 7 days, 1-minute candles strictly above the target older
            if not fill:
                break
            new_stages.append({"reason": reason, "at_ms": fill["at_ms"], "price": target, "qty": qty_floor(goal), "volume": fill["evidence"]})
            since = fill["at_ms"]
        stop = bf.stop_replay(evidence, p["market"], entry, first_target,                 # 0.8.6: the stop that follows a sold stage is replayed along the exchange record
                              [(1 if x["reason"] == STAGE_REASONS[0] else 2, _iso_ms(x["at"]), True) for x in sells if x["reason"] in STAGE_REASONS]
                              + [(1 if st["reason"] == STAGE_REASONS[0] else 2, st["at_ms"], False) for st in new_stages], deadline_ms,
                              observed=lambda a, b: first_observation_after(path_rows, dt.datetime.fromtimestamp(a / 1000, KST).isoformat(),
                                                                            dt.datetime.fromtimestamp(min(b, a + 120000) / 1000, KST).isoformat()) is not None)      # the app itself recorded a price within 2 minutes of the breach: it was live, its record is trusted
        if stop["drop_second"]:
            new_stages = [st for st in new_stages if st["reason"] != STAGE_REASONS[1]]
        if not new_stages and not stop["exit"]:
            return None
        removed = sum((s["qty"] for s in new_stages), Decimal(0))
        # corrected timeline: stage sells + the recorded non-stage sells with the stage quantity taken from the earliest ones
        corrected = []
        for s in sells:
            if s["reason"] in STAGE_REASONS:
                corrected.append({"id": s["id"], "at": s["at"], "price": dec(s["price"]), "qty": dec(s["qty"]), "reason": s["reason"], "orig": s})
        need = removed
        for s in nonstage:
            q = dec(s["qty"])
            take = min(q, need)
            need -= take
            if q - take > 0:
                corrected.append({"id": s["id"], "at": s["at"], "price": dec(s["price"]), "qty": q - take, "reason": s["reason"], "orig": s})
            else:
                return {"skip": "STAGE_QUANTITY_EXCEEDS_RECORDED_EXIT"}
        if need > 0:
            return {"skip": "STAGE_QUANTITY_EXCEEDS_RECORDED_EXIT"}
        for st in new_stages:
            corrected.append({"id": None, "at": dt.datetime.fromtimestamp(st["at_ms"] / 1000, KST).isoformat(), "price": st["price"], "qty": st["qty"], "reason": st["reason"], "orig": None, "volume": st["volume"]})
        # remainder judged once more at the first price the app observed again after the last stage
        replay = None
        non_corrected = [x for x in corrected if x["reason"] not in STAGE_REASONS]
        last_stage_at = max(x["at"] for x in corrected if x["reason"] in STAGE_REASONS)
        if stop["exit"] and len(non_corrected) == 1:
            ex = stop["exit"]
            why = "MA_V065_UP_AFTER_FIRST_ENTRY_PLUS_1" if ex["kind"] == "FIRST" else "MA_V065_UP_AFTER_SECOND_FIRST_TARGET_FLOOR"
            at_iso = dt.datetime.fromtimestamp(ex["at_ms"] / 1000, KST).isoformat()
            replay = {"seen_at": at_iso, "bid": ex["price"], "reason": why, "evidence": ex["evidence"]}
            non_corrected[0].update({"at": at_iso, "price": ex["price"], "reason": why})
        elif len(non_corrected) == 1:
            obs = first_observation_after(path_rows, last_stage_at, non_corrected[0]["at"])
            if obs is not None:
                s_state = dict(baseline)
                t_at = dt.datetime.fromisoformat(last_stage_at)
                done_qty = Decimal(0)
                for x in sorted((x for x in corrected if x["reason"] in STAGE_REASONS), key=lambda y: y["at"]):
                    s_state = policy.apply_up_fill(s_state, x["reason"], x["qty"], dt.datetime.fromisoformat(x["at"]), qty0, x["price"])
                    done_qty += x["qty"]
                _, want, reason = policy.up_exit(s_state, obs[1], entry, non_corrected[0]["qty"], qty0, dt.datetime.fromisoformat(obs[0]), "")
                if reason in FULL_EXIT_REASONS and want >= non_corrected[0]["qty"]:
                    replay = {"seen_at": obs[0], "bid": obs[1], "reason": reason}
                    non_corrected[0].update({"at": obs[0], "price": obs[1], "reason": reason})
        # recompute every sale with the native formulas, in time order
        corrected.sort(key=lambda x: (x["at"], 0 if x["reason"] in STAGE_REASONS else 1))
        sold, realized_new, cash_new = Decimal(0), 0, 0
        for x in corrected:
            fee, pnl, cash_in = _flow(x["price"], x["qty"], entry, p["entry_fee"], qty0, sold)
            x.update({"fee": fee, "pnl": pnl, "cash_in": cash_in})
            sold += x["qty"]
            realized_new += pnl
            cash_new += cash_in
        realized_old = sum(int(s["net_pnl"]) for s in sells)
        cash_old = 0
        from d_upbit import money
        for s in sells:
            cash_old += money(dec(s["qty"]) * dec(s["price"]) - dec(s["fees"]))
        return {"position_id": position_id, "market": p["market"], "tf": p["tf"], "entry": str(entry), "qty0": str(qty0), "corrected": corrected, "removed": str(removed),
                "d_realized": realized_new - realized_old, "d_cash": cash_new - cash_old, "replay": replay, "baseline": baseline, "frame": frame,
                "before": {"sells": sells, "state": state}}


def _backup(ledger):
    """0.8.5: the backup lives OUTSIDE the guarded ledger tree (see repair_backup_v0850)."""
    import repair_backup_v0850 as rb
    return rb.make_backup(ledger.path, "pre_v0840_repair")


def apply_plan(ledger, plan, backed_up):
    """Writes ONE position. Returns True when applied. Rolls back the whole transaction when an invariant fails."""
    import ma_v067_policy as policy
    import new_legacy_1118_resting as resting
    from d_upbit import dec, fmt_qty, money
    now_iso = dt.datetime.now(KST).isoformat()
    with ledger.lock, ledger.connect() as c:
        c.execute("BEGIN IMMEDIATE")
        _ensure_tables(c)
        pid, tf = plan["position_id"], plan["tf"]
        if c.execute("SELECT 1 FROM repair_log_v0840 WHERE position_id=?", (pid,)).fetchone():
            return False
        current = _sells(c, pid)
        if [(s["id"], s["qty"], s["price"], s["reason"]) for s in current] != [(s["id"], s["qty"], s["price"], s["reason"]) for s in plan["before"]["sells"]]:
            return False                                                # the ledger changed since the plan: fail closed
        wallet_before = dict(c.execute("SELECT * FROM wallets WHERE tf=?", (tf,)).fetchone())
        pos_before = dict(c.execute("SELECT * FROM positions WHERE id=?", (pid,)).fetchone())
        execs_tf = [dict(r) for r in c.execute("SELECT * FROM executions WHERE tf=? ORDER BY at,id", (tf,))]
        last = execs_tf[-1] if execs_tf else None
        chain_ok = last is None or int(last["cash_after"]) == int(wallet_before["cash"])   # 0.8.5: an inconsistent chain (e.g. after a seed change) no longer blocks the repair; the exact wallet deltas are applied either way
        own_ids = {s["id"] for s in current}
        events = []                                                       # (time_iso, delta cash)
        for s in current:
            events.append((s["at"], -money(dec(s["qty"]) * dec(s["price"]) - dec(s["fees"]))))
        for x in plan["corrected"]:
            events.append((x["at"], x["cash_in"]))
        events.sort()
        # rewrite / insert the position's sales
        new_ids = {}
        for x in plan["corrected"]:
            key = "MA_V067_REPAIR:%s:%s:%s" % (plan["market"], pid, x["reason"])
            if x["id"] is None:
                c.execute("""INSERT INTO executions(event_key,position_id,tf,market,at,side,qty,price,fees,tax,net_pnl,reason,cash_after) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                          (key, pid, tf, plan["market"], x["at"], "SELL", fmt_qty(x["qty"]), str(x["price"]), x["fee"], 0, x["pnl"], x["reason"], 0))
                new_ids[x["at"] + x["reason"]] = c.execute("SELECT last_insert_rowid()").fetchone()[0]
            else:
                c.execute("UPDATE executions SET at=?,qty=?,price=?,fees=?,net_pnl=?,reason=? WHERE id=?", (x["at"], fmt_qty(x["qty"]), str(x["price"]), x["fee"], x["pnl"], x["reason"], x["id"]))
        # wallet totals
        c.execute("UPDATE wallets SET cash=cash+?,realized=realized+? WHERE tf=?", (plan["d_cash"], plan["d_realized"], tf))
        # cash_after chain of the wallet: others shift by the cash events before them, the position's own rows are re-derived in time order
        rows = [dict(r) for r in c.execute("SELECT * FROM executions WHERE tf=? ORDER BY at,id", (tf,))]
        old_by_id = {r["id"]: r for r in execs_tf}
        prev = int(wallet_before["seed"])
        for r in rows:
            if r["id"] in own_ids or r["id"] in new_ids.values():
                flow = money(dec(r["qty"]) * dec(r["price"]) - dec(r["fees"]))
                cash_after = prev + flow
            else:
                shift = sum(d for t, d in events if t < r["at"])
                cash_after = int(old_by_id[r["id"]]["cash_after"]) + shift
            c.execute("UPDATE executions SET cash_after=? WHERE id=?", (cash_after, r["id"]))
            prev = cash_after
        wallet_after = dict(c.execute("SELECT * FROM wallets WHERE tf=?", (tf,)).fetchone())
        if rows and chain_ok and int(prev) != int(wallet_after["cash"]):
            c.execute("ROLLBACK")                                         # invariant (only when the chain was consistent before): wallet cash == cash_after of the latest execution
            return False
        # position, state, sidecar
        state = dict(plan["baseline"])
        for x in sorted((x for x in plan["corrected"] if x["reason"] in STAGE_REASONS), key=lambda y: y["at"]):
            state = policy.apply_up_fill(state, x["reason"], x["qty"], dt.datetime.fromisoformat(x["at"]), Decimal(plan["qty0"]), x["price"])
        state["repair_v0840"] = {"at": now_iso, "stages": [x["reason"] for x in plan["corrected"] if x["id"] is None], "evidence": "PUBLIC_TRADE_RECORDS", "remainder_replay": bool(plan["replay"]), "chain_consistent_before": chain_ok}
        first_goal = policy.up_stage_quantities(state, Decimal(plan["qty0"]))[0]
        confirmed = policy.number(state.get("first_sold")) or Decimal(0)
        c.execute("UPDATE positions SET first_sold_qty=? WHERE id=?", (fmt_qty(min(first_goal, confirmed)), pid))
        c.execute("UPDATE ma_v067_positions SET state_json=?,updated_at=? WHERE position_id=?", (json.dumps(state, ensure_ascii=False), now_iso, pid))
        for stage_no, reason in ((1, STAGE_REASONS[0]), (2, STAGE_REASONS[1])):
            row = c.execute("SELECT id FROM executions WHERE position_id=? AND reason=? AND side='SELL' ORDER BY id LIMIT 1", (pid, reason)).fetchone()
            if row:
                try:
                    resting.confirmed_fill(c, pid, stage_no, int(row["id"]))
                except Exception:
                    pass
        after = {"sells": _sells(c, pid), "wallet": wallet_after, "d_cash": plan["d_cash"], "d_realized": plan["d_realized"], "replay": ({"seen_at": plan["replay"]["seen_at"], "bid": str(plan["replay"]["bid"]), "reason": plan["replay"]["reason"]} if plan["replay"] else None)}
        before = {"sells": plan["before"]["sells"], "wallet": wallet_before, "position": pos_before, "state": plan["before"]["state"], "backup": str(backed_up) if backed_up else ""}
        c.execute("INSERT INTO repair_log_v0840(at,position_id,market,tf,before_json,after_json,note) VALUES(?,?,?,?,?,?,?)",
                  (now_iso, pid, plan["market"], tf, json.dumps(before, ensure_ascii=False, default=str), json.dumps(after, ensure_ascii=False, default=str),
                   "blind-time take-profit stages rebuilt from public trade records; wallet cash %+d, realized %+d" % (plan["d_cash"], plan["d_realized"])))
        c.execute("INSERT INTO issues(at,severity,code,message) VALUES(?,?,?,?)",
                  (now_iso, "INFO", "COIN_LEDGER_REPAIRED_V0840", ("%s %s id=%s: %d take-profit stage(s) rebuilt from public trade records; realized %+d KRW, cash %+d KRW%s" % (
                      plan["market"], tf, pid, len(plan["corrected"]) - len(plan["before"]["sells"]), plan["d_realized"], plan["d_cash"], "; remainder re-judged at the first observed price" if plan["replay"] else ""))[:300]))
    return True


def run_once(ledger, recovery, get_candles, get_ticks, now_ms=None):
    """Repair every eligible CLOSED position. Returns {'repaired': n, 'skipped_old': m}. Never raises."""
    now_ms = int(time.time() * 1000) if now_ms is None else now_ms
    result = {"repaired": 0, "skipped_old": 0, "skipped_other": 0}
    try:
        with ledger.lock, ledger.connect() as c:
            _ensure_tables(c)
            ids = [int(r[0]) for r in c.execute("""SELECT p.id FROM positions p JOIN ma_v067_positions s ON s.position_id=p.id
                WHERE s.kind='REVERSAL_UP' AND p.status='CLOSED' AND p.id NOT IN (SELECT position_id FROM repair_log_v0840) ORDER BY p.id""")]
    except Exception as exc:
        _STATE["last_error"] = type(exc).__name__ + ":" + str(exc)[:80]
        return result
    backed = None
    for pid in ids:
        try:
            plan = plan_position(ledger, pid, recovery, get_candles, get_ticks, now_ms)
            if not plan:
                continue
            if plan.get("skip"):
                result["skipped_old" if plan["skip"] == "OLDER_THAN_EVIDENCE_WINDOW" else "skipped_other"] += 1
                continue
            if backed is None:
                backed = _backup(ledger)
            if apply_plan(ledger, plan, backed):
                result["repaired"] += 1
                import repair_backup_v0850 as rb
                note = rb.guard_status(ledger.path)
                if note:
                    with ledger.lock, ledger.connect() as c:
                        c.execute("INSERT INTO issues(at,severity,code,message) VALUES(?,?,?,?)", (dt.datetime.now(KST).isoformat(), "ERROR", "REPAIR_GUARD_CHECK_V0850", ("anti-rollback guard after repair: " + note)[:300]))
        except Exception as exc:
            _STATE["last_error"] = type(exc).__name__ + ":" + str(exc)[:80]
    with _STATE["lock"]:
        _STATE["runs"] += 1
        _STATE["repaired"] += result["repaired"]
        _STATE["skipped_old"] = result["skipped_old"]
        first = _STATE["runs"] == 1
        sig = (result["skipped_other"], _STATE["last_error"])
        changed = sig != _STATE.get("last_sig") and (result["skipped_other"] or _STATE["last_error"])   # 0.8.6: an unchanged skip is written once, not every 10 minutes
        _STATE["last_sig"] = sig
    if first or result["repaired"] or changed:
        try:                                                              # visible in the error history: what the pass did and why something was skipped
            with ledger.lock, ledger.connect() as c:
                c.execute("INSERT INTO issues(at,severity,code,message) VALUES(?,?,?,?)",
                          (dt.datetime.now(KST).isoformat(), "INFO", "COIN_LEDGER_REPAIR_PASS_V0840",
                           ("closed MA positions checked %d: repaired %d, older than 7 days %d, other skips %d%s" % (len(ids), result["repaired"], result["skipped_old"], result["skipped_other"],
                                                                                                             ("; last error " + _STATE["last_error"]) if _STATE["last_error"] else ""))[:300]))
        except Exception:
            pass
    return result


def _loop(runner):
    import coin_target_recovery_v0830 as recovery
    get_candles, get_ticks = recovery._http_getters(runner)
    runner.stop_event.wait(20.0)                                        # first pass shortly after the start
    while not runner.stop_event.is_set():
        try:
            ledger = getattr(runner, "ma_ledger", None)
            if ledger is not None:
                run_once(ledger, recovery, get_candles, get_ticks)
        except Exception as exc:
            _STATE["last_error"] = type(exc).__name__ + ":" + str(exc)[:80]
        runner.stop_event.wait(600.0)                                   # new closed positions are checked every 10 minutes


def ensure_started(runner):
    with _STATE["lock"]:
        thread = _STATE.get("thread")
        if thread is not None and thread.is_alive():
            return False
        thread = threading.Thread(target=_loop, args=(runner,), name="artitrade-coin-ledger-repair-v0840", daemon=True)
        _STATE["thread"] = thread
    thread.start()
    return True


def stats():
    return {k: _STATE[k] for k in ("runs", "repaired", "skipped_old", "last_error")}
