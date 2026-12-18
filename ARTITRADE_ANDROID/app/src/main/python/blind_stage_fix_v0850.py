"""0.8.5 (#204): blind-time take-profit recovery AND ledger repair for coin reference, coin MarketTrend, stock MarketTrend and stock MA (owner 2026-11-29: "나머지 전략도 전부 같은 복구 - 결과물로 가져와").

Family BLIND_TIME_TARGET / LEDGER_ABNORMAL (docs/artitrade/recurrence_families.json). 0.8.3 (live) and 0.8.4 (closed positions) covered the coin MA; this module applies the SAME rule to the other four engines:

  coin reference  : CoinLedger (runner.ledger) + plan table nl1118_reference_positions, reasons NL1118_TP1 / NL1118_TP2
  coin MarketTrend: TrendWalletV054 (coin) payload, reasons MT_TP1 / MT_TP2
  stock MarketTrend: TrendWalletV054 (stock) payload, reasons MT_TP1 / MT_TP2
  stock MA        : stock_ma_engine ledger + ma_v067_positions, reasons MA_V1118_UP_FIRST_30PCT / MA_V1118_UP_SECOND_35PCT

Rule (identical to 0.8.3 / 0.8.4; nothing is invented): a resting take-profit at the target price is filled by a REAL trade strictly or equally above it after the order existed.
Evidence: coin <= 7 days: the exchange's public trade records (find_fill of coin_target_recovery_v0830); coin older: the exchange's 1-minute candles (a candle whose HIGH is strictly above the target proves a trade above it, so
a resting sell at the target was executed - price-time priority; the minute containing the order is skipped, the sale is booked at the END of that minute, the candle volume must cover the stage quantity);
stock: the stored official 1m / 5m bars (same strict rule; the sale is booked at the bar end, the bar volume must cover the quantity). The sale is booked at the TARGET price (stock: rounded up to a whole won).
OPEN position: the missed stage is booked now (native accounting formulas of each engine). CLOSED position: the stage sales are inserted at their time, the recorded exit quantity is reduced, every sale of the position is recomputed with the
engine's formulas, wallet / account cash and realized and the cash_after chain are shifted by exactly the differences (invariant: cash == cash_after of the latest execution, else rollback), the recorded exit stays as recorded (no price record exists to re-judge it),
backup + `repair_log_v0850` witness + idempotent marker. App-evaluated exits are not replayed for the blind time.
"""
from __future__ import annotations

import datetime as dt
import json
import math
import threading
import time
from decimal import Decimal, ROUND_DOWN

VERSION = "BLIND_STAGE_FIX_V0850"
KST = dt.timezone(dt.timedelta(hours=9))
UTC = dt.timezone.utc
SETTLE_SECONDS = 60.0
PERIOD_SECONDS = 60.0
REPAIR_PERIOD_SECONDS = 600.0
EVIDENCE_TICK_DAYS = 7
BACKUP_KEEP = 3
_STATE = {"thread": None, "lock": threading.Lock(), "booked": 0, "repaired": 0, "last_error": "", "scanned": {}}


def _ms(value):
    return int(value.timestamp() * 1000)


def _iso_ms(text):
    value = dt.datetime.fromisoformat(str(text))
    if value.tzinfo is None:
        value = value.replace(tzinfo=KST)
    return _ms(value)


# ============================================================== evidence
class CoinEvidence:
    """Public Upbit records: trade list up to 7 days back, 1-minute candles (strictly above the target) older."""

    def __init__(self, get_candles, get_ticks, now_ms=None):
        self.get_candles, self.get_ticks = get_candles, get_ticks
        self.now_ms = now_ms

    def fill(self, pos, since_ms, target, qty_needed, until_ms):
        import coin_target_recovery_v0830 as ct
        now_ms = self.now_ms or int(time.time() * 1000)
        if since_ms >= now_ms - (EVIDENCE_TICK_DAYS * 86400 - 3600) * 1000:
            found, _ = ct.find_fill(self.get_candles, self.get_ticks, pos["symbol"], since_ms, target, qty_needed, until_ms + int(ct.SETTLE_SECONDS * 1000))
            if found:
                return {"at_ms": found["at_ms"], "price": target, "evidence": "PUBLIC_TRADE_RECORDS"}
            return None
        return self._candles(pos["symbol"], since_ms, target, qty_needed, until_ms)

    def _minute_rows(self, market, first_minute, last_minute):
        rows, to_text, guard = [], dt.datetime.fromtimestamp(last_minute / 1000, UTC).strftime("%Y-%m-%dT%H:%M:%SZ"), 0
        while guard < 60:
            guard += 1
            page = self.get_candles({"market": market, "count": 200, "to": to_text})
            if not isinstance(page, list) or not page:
                break
            rows.extend(page)
            oldest = min(dt.datetime.fromisoformat(r["candle_date_time_utc"]).replace(tzinfo=UTC) for r in page)
            if _ms(oldest) <= first_minute:
                break
            to_text = oldest.strftime("%Y-%m-%dT%H:%M:%SZ")
        else:
            return None
        return rows

    def breach(self, symbol, since_ms, until_ms, threshold):
        """0.8.6: the FIRST moment after `since_ms` (before `until_ms`) at which the market traded at or below `threshold` (the app-evaluated stop that a blind app could not execute).
        Public trade records (<= 7 days: the exact trade) else the 1-minute candle low (the end of that minute, the candle open when it already opened below). None = no proof / unreadable."""
        import coin_target_recovery_v0830 as ct
        now_ms = self.now_ms or int(time.time() * 1000)
        first_minute = since_ms - since_ms % 60000
        last_minute = until_ms - until_ms % 60000
        if last_minute <= first_minute:
            return None
        rows = self._minute_rows(symbol, first_minute, last_minute)
        if not rows:
            return None
        minutes = []
        for r in rows:
            try:
                start = _ms(dt.datetime.fromisoformat(r["candle_date_time_utc"]).replace(tzinfo=UTC))
                if first_minute <= start < last_minute and Decimal(str(r["low_price"])) <= threshold:
                    minutes.append((start, Decimal(str(r.get("opening_price", r["low_price"])))))
            except (KeyError, TypeError, ValueError, ArithmeticError):
                continue
        minutes.sort()
        if since_ms >= now_ms - (EVIDENCE_TICK_DAYS * 86400 - 3600) * 1000:
            for start, _ in minutes[:ct.MAX_FILL_MINUTES]:
                prints = ct.prints_between(self.get_ticks, symbol, max(start, since_ms + 1), min(start + 60000, until_ms), now_ms)
                if prints is None:
                    return None
                for ts, price, _volume in prints:
                    if ts > since_ms and price <= threshold:
                        return {"at_ms": ts, "price": price, "evidence": "PUBLIC_TRADE_RECORDS"}
            return None
        for start, opening in minutes:
            if start >= first_minute + 60000 and start + 60000 <= until_ms:
                return {"at_ms": start + 60000, "price": min(threshold, opening), "evidence": "PUBLIC_1M_CANDLE_LOW"}
        return None

    def _candles(self, market, since_ms, target, qty_needed, until_ms):
        first_minute = since_ms - since_ms % 60000 + 60000          # the minute that contains the order is skipped
        last_minute = until_ms - until_ms % 60000
        if last_minute <= first_minute:
            return None
        rows, to_text, guard = [], dt.datetime.fromtimestamp(last_minute / 1000, UTC).strftime("%Y-%m-%dT%H:%M:%SZ"), 0
        while guard < 60:
            guard += 1
            page = self.get_candles({"market": market, "count": 200, "to": to_text})
            if not isinstance(page, list) or not page:
                break
            rows.extend(page)
            oldest = min(dt.datetime.fromisoformat(r["candle_date_time_utc"]).replace(tzinfo=UTC) for r in page)
            if _ms(oldest) <= first_minute:
                break
            to_text = oldest.strftime("%Y-%m-%dT%H:%M:%SZ")
        else:
            return None
        cum = Decimal(0)
        for r in sorted(rows, key=lambda x: x["candle_date_time_utc"]):
            try:
                start = _ms(dt.datetime.fromisoformat(r["candle_date_time_utc"]).replace(tzinfo=UTC))
                if not (first_minute <= start < last_minute) or Decimal(str(r["high_price"])) <= target:
                    continue
                cum += Decimal(str(r.get("candle_acc_trade_volume") or 0))
                if cum >= qty_needed:
                    return {"at_ms": start + 60000, "price": target, "evidence": "PUBLIC_1M_CANDLE_STRICTLY_ABOVE_TARGET"}
            except (KeyError, TypeError, ValueError, ArithmeticError):
                continue
        return None


class StockBarEvidence:
    """Stored official 1m / 5m bars of the stock store: a bar whose high is strictly above the target proves the resting sell was executed."""

    def __init__(self, connect):
        self.connect = connect

    def fill(self, pos, since_ms, target, qty_needed, until_ms):
        code = pos["symbol"]
        stamp = dt.datetime.fromtimestamp(since_ms / 1000, KST).strftime("%Y%m%d%H%M%S")
        target_won = Decimal(int(math.ceil(target)))
        try:
            with self.connect() as c:
                for frame, seconds in (("1m", 60), ("5m", 300)):
                    rows = c.execute("SELECT ts,high,volume FROM bars WHERE code=? AND frame=? AND ts>? ORDER BY ts", (code, frame, stamp)).fetchall()
                    if not rows:
                        continue
                    cum = Decimal(0)
                    for r in rows:
                        start = dt.datetime.strptime(str(r[0])[:14], "%Y%m%d%H%M%S").replace(tzinfo=KST)
                        end_ms = _ms(start) + seconds * 1000
                        if _ms(start) <= since_ms or end_ms > until_ms:
                            continue
                        if Decimal(str(r[1])) < target_won:
                            continue
                        cum += Decimal(str(r[2] or 0))
                        if cum >= qty_needed:
                            return {"at_ms": end_ms, "price": target_won, "evidence": "OFFICIAL_BAR_REACHED_TARGET"}
        except Exception:
            return None
        return None


def _stock_breach(self, symbol, since_ms, until_ms, threshold):
    """0.8.6: first stored official bar after `since_ms` whose low is at or below `threshold` (booked at the bar end, at the open when it already opened below, whole won)."""
    stamp = dt.datetime.fromtimestamp(since_ms / 1000, KST).strftime("%Y%m%d%H%M%S")
    limit = Decimal(int(math.floor(threshold)))
    try:
        with self.connect() as c:
            for frame, seconds in (("1m", 60), ("5m", 300)):
                for r in c.execute("SELECT ts,open,low FROM bars WHERE code=? AND frame=? AND ts>? ORDER BY ts", (symbol, frame, stamp)).fetchall():
                    start = dt.datetime.strptime(str(r[0])[:14], "%Y%m%d%H%M%S").replace(tzinfo=KST)
                    end_ms = _ms(start) + seconds * 1000
                    if _ms(start) <= since_ms or end_ms > until_ms:
                        continue
                    if Decimal(str(r[2])) <= threshold:
                        return {"at_ms": end_ms, "price": min(limit, Decimal(int(math.floor(float(r[1]))))), "evidence": "OFFICIAL_BAR_LOW"}
    except Exception:
        return None
    return None


StockBarEvidence.breach = _stock_breach


# ============================================================== generic planning
AFTER_FIRST_GUARD = Decimal("1.01")
STOP_MARGIN_MS = 120000
GENERIC_STOP_MARGIN_MS = 600000                                         # engines without an own price-path record: 10 minutes without an exit is not a live app


MANUAL_MARKERS = ("사용자", "MANUAL", "FORCE", "수동")
MAX_STAGE_RECORDS = 20


def untouchable(sells, stage_reasons):
    """0.8.6: a position whose exit the USER made by hand, or whose stage record is a pile of micro fills (old-version artefact), is never rewritten (the repair only corrects app-evaluated exits)."""
    for x in sells:
        if x["reason"] not in stage_reasons and any(m in str(x["reason"]) for m in MANUAL_MARKERS):
            return "MANUAL_EXIT_NOT_REWRITTEN"
    if sum(1 for x in sells if x["reason"] in stage_reasons) > MAX_STAGE_RECORDS:
        return "FRAGMENTED_STAGE_RECORD_NOT_REWRITTEN"
    return ""


def stop_replay(evidence, symbol, entry, first_target, fills, until_ms, margin_ms=STOP_MARGIN_MS):
    """0.8.6 (owner 2026-11-30, DKA): once the FIRST stage is sold, a trade at or below entry +1 % (before stage 2) / at or below the first target (after stage 2) sells everything
    (the unchanged `AFTER_FIRST_PLUS_1` / `AFTER_SECOND_FIRST_FLOOR` rules). A stage that the REPAIR inserts was never known to the app, so the stop that follows it was never evaluated: it is replayed along
    the exchange record between that stage and the recorded exit. A stage the app recorded itself was followed by the app's own evaluation: that exit is trusted and never replayed.
    fills = [(stage_no, at_ms, recorded)]. Returns {'drop_second': bool, 'exit': {'at_ms','price','kind','evidence'} or None}."""
    none = {"drop_second": False, "exit": None}
    by = {no: (at, rec) for no, at, rec in fills}
    if 1 not in by or not hasattr(evidence, "breach"):
        return none

    def margin(found):
        return margin_ms if found.get("evidence") == "PUBLIC_TRADE_RECORDS" else max(margin_ms, GENERIC_STOP_MARGIN_MS)      # a candle only locates the minute

    if not by[1][1]:                                                    # stage 1 inserted by the repair: the +1 % guard was never evaluated
        guard = evidence.breach(symbol, by[1][0], until_ms, entry * AFTER_FIRST_GUARD)
        if guard and (2 not in by or guard["at_ms"] <= by[2][0]):
            if 2 in by and by[2][1]:
                return none                                            # stage 2 was recorded by the app itself: the record is trusted
            if until_ms - guard["at_ms"] <= margin(guard):
                return none
            return {"drop_second": 2 in by, "exit": dict(guard, kind="FIRST")}
    if 2 in by and not by[2][1]:                                        # stage 2 inserted by the repair: the first-target floor was never evaluated
        floor = evidence.breach(symbol, by[2][0], until_ms, first_target)
        if floor and until_ms - floor["at_ms"] > margin(floor):
            return {"drop_second": False, "exit": dict(floor, kind="SECOND")}
    return none


def stage_todo(pos):
    return [s for s in pos["stages"] if s["reason"] not in pos["done"]]


def missing_fills(pos, evidence, since_ms, until_ms):
    """Sequentially find the missing stage fills (stage 2 only after stage 1)."""
    out, cursor = [], since_ms
    for s in stage_todo(pos):
        fill = evidence.fill(pos, cursor, s["target"], s["goal"], until_ms)
        if not fill:
            break
        out.append((s, fill))
        cursor = fill["at_ms"]
    return out


def plan_closed(adapter, pos, evidence, now_ms):
    sells = pos["sells"]
    nonstage = [x for x in sells if x["reason"] not in adapter.stage_reasons]
    if not nonstage or not stage_todo(pos):
        return None
    refused = untouchable(sells, adapter.stage_reasons)
    if refused:
        return {"skip": refused}
    deadline = _iso_ms(nonstage[0]["at"])
    since = max(_ms(pos["entry_at"]), max([_iso_ms(x["at"]) for x in sells if x["reason"] in adapter.stage_reasons] or [0]))
    found = missing_fills(pos, evidence, since, deadline)
    replay = None
    if getattr(adapter, "after_first_reason", None):                      # 0.8.6: the remainder is replayed along the exchange record (entry +1 % guard / first-target floor)
        recorded = [(st["no"], _iso_ms(x["at"]), True) for st in pos["stages"] for x in sells if x["reason"] == st["reason"]]
        fills = recorded + [(st["no"], f["at_ms"], False) for st, f in found]
        replay = stop_replay(evidence, pos["symbol"], pos["entry"], pos["stages"][0]["target"], fills, deadline, margin_ms=GENERIC_STOP_MARGIN_MS)
        if replay["drop_second"]:
            found = [(st, f) for st, f in found if st["no"] != 2]
    if not found and not (replay and replay["exit"]):
        return None
    removed = sum((adapter.fill_qty(s["goal"]) for s, _ in found), Decimal(0))
    corrected = [dict(x, orig=True) for x in sells if x["reason"] in adapter.stage_reasons]
    need = removed
    for x in nonstage:
        take = min(x["qty"], need)
        need -= take
        if x["qty"] - take <= 0:
            return {"skip": "STAGE_QUANTITY_EXCEEDS_RECORDED_EXIT"}
        corrected.append(dict(x, qty=x["qty"] - take, orig=True))
    if need > 0:
        return {"skip": "STAGE_QUANTITY_EXCEEDS_RECORDED_EXIT"}
    for s, fill in found:
        corrected.append({"id": None, "at": dt.datetime.fromtimestamp(fill["at_ms"] / 1000, KST).isoformat(), "price": fill["price"], "qty": adapter.fill_qty(s["goal"]),
                          "reason": s["reason"], "orig": False, "evidence": fill["evidence"], "stage": s["no"]})
    if replay and replay["exit"] and len(nonstage) == 1:
        ex = replay["exit"]
        reason = adapter.after_first_reason if ex["kind"] == "FIRST" else adapter.after_second_reason
        for x in corrected:
            if x["reason"] not in adapter.stage_reasons:
                x.update({"at": dt.datetime.fromtimestamp(ex["at_ms"] / 1000, KST).isoformat(), "price": ex["price"], "reason": reason, "replay": ex["evidence"]})
    corrected.sort(key=lambda x: (x["at"], 0 if x["reason"] in adapter.stage_reasons else 1))
    sold, tot_pnl, tot_cash = Decimal(0), 0, 0
    for x in corrected:
        fee, tax, pnl, cash_in = adapter.flow(pos, x["price"], x["qty"], sold)
        x.update({"fee": fee, "tax": tax, "pnl": pnl, "cash_in": cash_in})
        sold += x["qty"]
        tot_pnl += pnl
        tot_cash += cash_in
    old_pnl = sum(int(x["pnl"]) for x in sells)
    old_cash = sum(int(x["cash_in"]) for x in sells)
    return {"pos": pos, "corrected": corrected, "d_realized": tot_pnl - old_pnl, "d_cash": tot_cash - old_cash, "removed": str(removed)}


def _backup(path, tag="pre_v0850_repair"):
    """The backup lives OUTSIDE the guarded ledger tree (see repair_backup_v0850)."""
    import repair_backup_v0850 as rb
    return rb.make_backup(path, tag)


LOG_DDL = """CREATE TABLE IF NOT EXISTS repair_log_v0850(id INTEGER PRIMARY KEY AUTOINCREMENT, at TEXT NOT NULL, position_id INTEGER NOT NULL UNIQUE,
    symbol TEXT NOT NULL, tf TEXT NOT NULL, before_json TEXT NOT NULL, after_json TEXT NOT NULL, note TEXT NOT NULL)"""


def apply_closed(adapter, plan, backup_path):
    """One closed position: rewrite / insert its sales, shift wallet + cash_after chain, witness. Rolls back when the invariant fails."""
    pos = plan["pos"]
    now_iso = dt.datetime.now(KST).isoformat()
    with adapter.lock, adapter.connect() as c:
        c.execute("BEGIN IMMEDIATE")
        c.execute(LOG_DDL)
        if c.execute("SELECT 1 FROM repair_log_v0850 WHERE position_id=?", (pos["id"],)).fetchone():
            return False
        current = adapter.sells(c, pos["id"])
        if [(x["id"], str(x["qty"]), str(x["price"]), x["reason"]) for x in current] != [(x["id"], str(x["qty"]), str(x["price"]), x["reason"]) for x in pos["sells"]]:
            c.execute("ROLLBACK")
            return False
        wallet = adapter.wallet(c, pos["tf"])
        execs = adapter.executions(c, pos["tf"]) if adapter.has_cash_after else []
        chain_ok = not (adapter.has_cash_after and execs and int(execs[-1]["cash_after"]) != int(wallet["cash"]))   # an inconsistent chain (e.g. after a seed change) does not block the repair
        own = {x["id"] for x in current}
        events = [(x["at"], -int(x["cash_in"])) for x in current] + [(x["at"], x["cash_in"]) for x in plan["corrected"]]
        new_ids = []
        for x in plan["corrected"]:
            if x["id"] is None:
                new_ids.append(adapter.insert_sell(c, pos, x))
            else:
                adapter.update_sell(c, x)
        adapter.update_wallet(c, pos["tf"], plan["d_cash"], plan["d_realized"])
        if adapter.has_cash_after:
            rows = adapter.executions(c, pos["tf"])
            old_by_id = {x["id"]: x for x in execs}
            prev = int(wallet["seed"])
            for r in rows:
                if r["id"] in own or r["id"] in new_ids:
                    cash_after = prev + adapter.row_cash(r)
                else:
                    cash_after = int(old_by_id[r["id"]]["cash_after"]) + sum(d for t, d in events if t < r["at"])
                adapter.set_cash_after(c, r["id"], cash_after)
                prev = cash_after
            after_wallet = adapter.wallet(c, pos["tf"])
            if rows and chain_ok and int(prev) != int(after_wallet["cash"]):
                c.execute("ROLLBACK")
                return False
        adapter.after_closed(c, plan)
        c.execute("INSERT INTO repair_log_v0850(at,position_id,symbol,tf,before_json,after_json,note) VALUES(?,?,?,?,?,?,?)",
                  (now_iso, pos["id"], pos["symbol"], pos["tf"], json.dumps({"sells": pos["sells"], "wallet": wallet, "backup": str(backup_path or "")}, default=str, ensure_ascii=False),
                   json.dumps({"sells": adapter.sells(c, pos["id"]), "d_cash": plan["d_cash"], "d_realized": plan["d_realized"]}, default=str, ensure_ascii=False),
                   "%s: missed take-profit stage(s) rebuilt from real records; cash %+d realized %+d" % (adapter.name, plan["d_cash"], plan["d_realized"])))
        adapter.note(c, "COIN_LEDGER_REPAIRED_V0850" if adapter.market == "coin" else "STOCK_LEDGER_REPAIRED_V0850",
                     "%s %s id=%s: %d stage sale(s) rebuilt from real records; realized %+d KRW, cash %+d KRW" % (adapter.name, pos["symbol"], pos["id"], len(new_ids), plan["d_realized"], plan["d_cash"]), now_iso)
    return True


def run_closed(adapter, evidence, now_ms=None):
    now_ms = int(time.time() * 1000) if now_ms is None else now_ms
    out = {"repaired": 0, "skipped": 0}
    try:
        with adapter.lock, adapter.connect() as c:
            c.execute(LOG_DDL)
            positions = [p for p in adapter.positions(c) if p["status"] == "CLOSED" and not c.execute("SELECT 1 FROM repair_log_v0850 WHERE position_id=?", (p["id"],)).fetchone()]
    except Exception as exc:
        _STATE["last_error"] = adapter.name + ":" + type(exc).__name__ + ":" + str(exc)[:80]
        return out
    backup = None
    for pos in positions:
        try:
            plan = plan_closed(adapter, pos, evidence, now_ms)
            if not plan:
                continue
            if plan.get("skip"):
                out["skipped"] += 1
                continue
            if backup is None:
                backup = _backup(adapter.db_path)
            if apply_closed(adapter, plan, backup):
                out["repaired"] += 1
                import repair_backup_v0850 as rb
                note = rb.guard_status(adapter.db_path)
                if note:
                    with adapter.lock, adapter.connect() as c:
                        adapter.note(c, "REPAIR_GUARD_CHECK_V0850", "anti-rollback guard after repair: " + note, dt.datetime.now(KST).isoformat())
        except Exception as exc:
            _STATE["last_error"] = adapter.name + ":" + type(exc).__name__ + ":" + str(exc)[:80]
    with _STATE["lock"]:
        _STATE["repaired"] += out["repaired"]
    key = "pass:" + adapter.name
    first = key not in _STATE["scanned"]
    _STATE["scanned"][key] = 1
    sig = (out["skipped"], _STATE["last_error"])
    changed = sig != _STATE["scanned"].get("sig:" + adapter.name) and (out["skipped"] or _STATE["last_error"])        # 0.8.6: an unchanged skip is written once, not every pass
    _STATE["scanned"]["sig:" + adapter.name] = sig
    if first or out["repaired"] or changed:
        try:                                                              # visible in the error history
            with adapter.lock, adapter.connect() as c:
                adapter.note(c, "LEDGER_REPAIR_PASS_V0850", "%s: closed positions checked %d, repaired %d, skipped %d%s" % (adapter.name, len(positions), out["repaired"], out["skipped"],
                             ("; last error " + _STATE["last_error"]) if _STATE["last_error"] else ""), dt.datetime.now(KST).isoformat())
        except Exception:
            pass
    return out


def run_open(adapter, evidence, now_ms=None):
    """OPEN positions: book the missed stage(s) now (live first: only evidence older than SETTLE_SECONDS)."""
    now_ms = int(time.time() * 1000) if now_ms is None else now_ms
    booked = 0
    try:
        with adapter.lock, adapter.connect() as c:
            positions = [p for p in adapter.positions(c) if p["status"] == "OPEN"]
    except Exception as exc:
        _STATE["last_error"] = adapter.name + ":" + type(exc).__name__ + ":" + str(exc)[:80]
        return 0
    until = now_ms - int(SETTLE_SECONDS * 1000)
    for pos in positions:
        if not stage_todo(pos):
            continue
        since = max(_ms(pos["entry_at"]), max([_iso_ms(x["at"]) for x in pos["sells"] if x["reason"] in adapter.stage_reasons] or [0]))
        try:
            for stage, fill in missing_fills(pos, evidence, since, until)[:2]:
                if adapter.book_open(pos, stage, fill):
                    booked += 1
                    pos["done"].add(stage["reason"])
                else:
                    break
        except Exception as exc:
            _STATE["last_error"] = adapter.name + ":" + type(exc).__name__ + ":" + str(exc)[:80]
    with _STATE["lock"]:
        _STATE["booked"] += booked
    return booked


# ============================================================== adapters
class _Base:
    has_cash_after = True
    stage_reasons = ()
    after_first_reason = None                                           # 0.8.6: reason names of the stop that follows a stage (None = this engine has another rule: not replayed)
    after_second_reason = None
    market = "coin"
    name = "base"
    lock = None
    db_path = None

    def fill_qty(self, goal):
        return goal

    def note(self, c, code, message, now_iso):
        try:
            c.execute("INSERT INTO issues(at,severity,code,message) VALUES(?,?,?,?)", (now_iso, "INFO", code, message[:300]))
        except Exception:
            pass

    def after_closed(self, c, plan):
        pass


# ---------------------------------------------------------------- coin reference (CoinLedger)
class CoinReference(_Base):
    name, market = "coin_reference", "coin"
    stage_reasons = ("NL1118_TP1", "NL1118_TP2")
    after_first_reason, after_second_reason = "NL1118_AFTER_FIRST_PLUS_1_STOP", "NL1118_AFTER_SECOND_FIRST_FLOOR"

    def __init__(self, ledger):
        self.ledger = ledger
        self.lock = ledger.lock
        self.db_path = ledger.path

    def connect(self):
        return self.ledger.connect()

    def sells(self, c, pid):
        from d_upbit import dec, money
        out = []
        for r in c.execute("SELECT * FROM executions WHERE position_id=? AND side='SELL' ORDER BY at,id", (pid,)):
            out.append({"id": r["id"], "at": r["at"], "qty": dec(r["qty"]), "price": dec(r["price"]), "reason": r["reason"], "fees": int(r["fees"]), "tax": int(r["tax"]),
                        "pnl": int(r["net_pnl"]), "cash_in": money(dec(r["qty"]) * dec(r["price"]) - dec(r["fees"]))})
        return out

    def positions(self, c):
        import new_legacy_1118_policy as nl
        from d_upbit import dec
        out = []
        try:
            rows = c.execute("""SELECT p.*,r.intent_json FROM positions p JOIN nl1118_reference_positions r ON r.position_id=p.id WHERE r.policy=?""", (nl.POLICY,)).fetchall()
        except Exception:
            return out
        for p in rows:
            try:
                plan = json.loads(p["intent_json"] or "{}")
                qty0 = dec(p["qty0"])
                stages = [{"no": n, "reason": rs, "target": dec(str(plan[key])), "goal": dec(str(nl.stage_quantity(float(qty0), "coin", n))).quantize(Decimal("0.00000001"), rounding=ROUND_DOWN)}
                          for n, rs, key in ((1, "NL1118_TP1", "first"), (2, "NL1118_TP2", "second"))]
                sells = self.sells(c, p["id"])
                out.append({"id": int(p["id"]), "symbol": str(p["market"]), "tf": str(p["tf"]), "status": str(p["status"]), "entry_at": dt.datetime.fromisoformat(str(p["entry_at"])), "entry": dec(p["entry"]),
                            "qty0": qty0, "qty": dec(p["qty"]), "entry_fee": p["entry_fee"], "stages": stages, "sells": sells, "done": {x["reason"] for x in sells if x["reason"] in self.stage_reasons}, "plan": plan})
            except (KeyError, TypeError, ValueError, ArithmeticError):
                continue
        return out

    def flow(self, pos, price, qty, sold_before):
        from d_upbit import dec, krw_fee, money
        gross = qty * price
        fee = krw_fee(gross)
        ef = dec(pos["entry_fee"])
        buy_cost = money(ef * (sold_before + qty) / pos["qty0"]) - money(ef * sold_before / pos["qty0"])
        return fee, 0, money(gross - qty * pos["entry"] - fee - buy_cost), money(gross - fee)

    def wallet(self, c, tf):
        return dict(c.execute("SELECT * FROM wallets WHERE tf=?", (tf,)).fetchone())

    def executions(self, c, tf):
        return [dict(r) for r in c.execute("SELECT * FROM executions WHERE tf=? ORDER BY at,id", (tf,))]

    def row_cash(self, r):
        from d_upbit import dec, money
        return money(dec(r["qty"]) * dec(r["price"]) - dec(r["fees"])) if r["side"] == "SELL" else 0

    def insert_sell(self, c, pos, x):
        from d_upbit import fmt_qty
        key = "NL1118_REPAIR:%s:%s:%s" % (pos["symbol"], pos["id"], x["reason"])
        c.execute("""INSERT INTO executions(event_key,position_id,tf,market,at,side,qty,price,fees,tax,net_pnl,reason,cash_after) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                  (key, pos["id"], pos["tf"], pos["symbol"], x["at"], "SELL", fmt_qty(x["qty"]), str(x["price"]), x["fee"], 0, x["pnl"], x["reason"], 0))
        return c.execute("SELECT last_insert_rowid()").fetchone()[0]

    def update_sell(self, c, x):
        from d_upbit import fmt_qty
        c.execute("UPDATE executions SET at=?,qty=?,price=?,fees=?,net_pnl=?,reason=? WHERE id=?", (x["at"], fmt_qty(x["qty"]), str(x["price"]), x["fee"], x["pnl"], x["reason"], x["id"]))

    def update_wallet(self, c, tf, d_cash, d_realized):
        c.execute("UPDATE wallets SET cash=cash+?,realized=realized+? WHERE tf=?", (d_cash, d_realized, tf))

    def set_cash_after(self, c, rid, value):
        c.execute("UPDATE executions SET cash_after=? WHERE id=?", (value, rid))

    def after_closed(self, c, plan):
        self._plan_after(c, plan["pos"], [x for x in plan["corrected"] if x["reason"] in self.stage_reasons])

    def _plan_after(self, c, pos, stage_sales):
        import new_legacy_1118_policy as nl
        import new_legacy_1118_resting as resting
        plan = dict(pos["plan"])
        for x in stage_sales:
            if x["reason"] == "NL1118_TP1":
                plan["stage1_filled"] = float(x["qty"])
                plan["stage"] = max(1, int(plan.get("stage", 0)))
            else:
                plan["stage2_filled"] = float(x["qty"])
                plan["stage"] = max(2, int(plan.get("stage", 0)))
                plan["peak_after_second"] = float(x["price"])
        plan["qty"] = 0.0 if pos["status"] == "CLOSED" else plan.get("qty")
        c.execute("UPDATE nl1118_reference_positions SET intent_json=?,updated_at=? WHERE position_id=?", (json.dumps(plan, ensure_ascii=False, separators=(",", ":")), dt.datetime.now(UTC).isoformat(), pos["id"]))
        for no, reason in ((1, "NL1118_TP1"), (2, "NL1118_TP2")):
            row = c.execute("SELECT id FROM executions WHERE position_id=? AND reason=? AND side='SELL' ORDER BY id LIMIT 1", (pos["id"], reason)).fetchone()
            if row:
                try:
                    resting.confirmed_fill(c, pos["id"], no, int(row["id"]))
                except Exception:
                    pass

    def book_open(self, pos, stage, fill):
        from d_upbit import qty_floor
        at = dt.datetime.fromtimestamp(fill["at_ms"] / 1000, KST)
        with self.lock, self.connect() as c:
            c.execute("BEGIN IMMEDIATE")
            p = c.execute("SELECT * FROM positions WHERE id=? AND status='OPEN' AND qty!='0'", (pos["id"],)).fetchone()
            if p is None:
                return False
            if c.execute("SELECT 1 FROM executions WHERE position_id=? AND reason=? AND side='SELL'", (pos["id"], stage["reason"])).fetchone():
                return False
            qty = qty_floor(min(stage["goal"], pos["qty"]))
            if qty <= 0:
                return False
            key = "NL1118_CATCHUP:%s:%s:%s" % (pos["symbol"], pos["id"], stage["reason"])
            if not self.ledger._sell(c, p, qty, fill["price"], at.isoformat(), stage["reason"], event_key=key):
                return False
            sale = {"reason": stage["reason"], "qty": qty, "price": fill["price"]}
            self._plan_after(c, dict(pos, status="OPEN"), [sale])
            self.note(c, "COIN_TARGET_RECOVERED_V0850", "%s %s id=%s stage %d booked at the first real trade at or above the target (%s)" % (self.name, pos["symbol"], pos["id"], stage["no"], at.strftime("%m-%d %H:%M:%S")), dt.datetime.now(KST).isoformat())
        return True


# ---------------------------------------------------------------- MarketTrend wallet (coin and stock)
class Trend(_Base):
    stage_reasons = ("MT_TP1", "MT_TP2")
    after_first_reason, after_second_reason = "NL1118_AFTER_FIRST_PLUS_1_STOP", "NL1118_AFTER_SECOND_FIRST_FLOOR"

    def __init__(self, wallet, market, positions_in_memory=None):
        self.tw, self.market = wallet, market
        self.name = market + "_trend"
        self.lock = wallet.order_lock
        self.db_path = wallet._path(market)
        self.in_memory = positions_in_memory or (lambda: {})

    def connect(self):
        return self.tw._connect(self.market)

    def _money(self, v):
        from market_trend_wallet_v043 import _money
        return _money(v)

    def sells(self, c, pid):
        out = []
        for r in c.execute("SELECT * FROM executions WHERE position_id=? AND side='SELL' ORDER BY at,id", (pid,)):
            out.append({"id": r["id"], "at": r["at"], "qty": Decimal(str(r["qty"])), "price": Decimal(str(r["price"])), "reason": r["reason"], "fees": int(r["fees"]), "tax": int(r["tax"]),
                        "pnl": int(r["net_pnl"]), "cash_in": int(round(float(r["qty"]) * float(r["price"]))) - int(r["fees"]) - int(r["tax"])})
        return out

    def positions(self, c):
        import new_legacy_1118_policy as nl
        out = []
        for p in c.execute("SELECT * FROM positions").fetchall():
            try:
                payload = json.loads(p["payload"] or "{}")
                if payload.get("nl1118_policy") != "NEW_LEGACY_1118" or payload.get("target1") is None:
                    continue
                qty0 = Decimal(str(p["qty0"]))
                stages = [{"no": 1, "reason": "MT_TP1", "target": Decimal(str(payload["target1"])), "goal": self._goal(nl.stage_quantity(float(qty0), self.market, 1))},
                          {"no": 2, "reason": "MT_TP2", "target": Decimal(str(payload["target2"])), "goal": self._goal(nl.stage_quantity(float(qty0), self.market, 2))}]
                sells = self.sells(c, p["id"])
                out.append({"id": int(p["id"]), "symbol": str(p["symbol"]), "tf": str(p["tf"]), "status": "OPEN" if str(p["status"]) == "TREND_OPEN" and float(p["qty"]) > 0 else "CLOSED",
                            "entry_at": dt.datetime.fromisoformat(str(p["entry_at"])), "entry": Decimal(str(p["entry"])), "qty0": qty0, "qty": Decimal(str(p["qty"])), "entry_fee": p["entry_fee"],
                            "stages": stages, "sells": sells, "done": {x["reason"] for x in sells if x["reason"] in self.stage_reasons}, "payload": payload, "mode": str(p["execution_mode"])})
            except (KeyError, TypeError, ValueError, ArithmeticError):
                continue
        return [x for x in out if x["mode"] == "PAPER"]

    def _goal(self, value):
        d = Decimal(str(value))
        return Decimal(int(d)) if self.market == "stock" else d.quantize(Decimal("0.00000001"), rounding=ROUND_DOWN)

    def fill_qty(self, goal):
        return Decimal(int(goal)) if self.market == "stock" else goal

    def flow(self, pos, price, qty, sold_before):
        from market_trend_wallet_v043 import COIN_FEE, STOCK_FEE, STOCK_SELL_TAX
        gross = self._money(float(qty) * float(price))
        fee = self._money(gross * (STOCK_FEE if self.market == "stock" else COIN_FEE))
        tax = self._money(gross * STOCK_SELL_TAX) if self.market == "stock" else 0
        buyfee = self._money(int(pos["entry_fee"]) * float(qty) / float(pos["qty0"]))
        pnl = gross - self._money(float(qty) * float(pos["entry"])) - fee - tax - buyfee
        return fee, tax, pnl, gross - fee - tax

    def wallet_row(self, c, tf):
        return dict(c.execute("SELECT * FROM accounts WHERE tf=?", (tf,)).fetchone())

    def wallet(self, c, tf):
        return self.wallet_row(c, tf)

    def executions(self, c, tf):
        return [dict(r) for r in c.execute("SELECT * FROM executions WHERE tf=? ORDER BY at,id", (tf,))]

    def row_cash(self, r):
        if r["side"] != "SELL":
            return 0
        return self._money(float(r["qty"]) * float(r["price"])) - int(r["fees"]) - int(r["tax"])

    def insert_sell(self, c, pos, x):
        key = "MT54:REPAIR:%s:%s:%s" % (pos["symbol"], pos["id"], x["reason"])
        c.execute("""INSERT INTO executions(event_key,position_id,tf,symbol,at,side,qty,price,fees,tax,net_pnl,cash_after,execution_mode,broker_order_id,reason) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                  (key, pos["id"], pos["tf"], pos["symbol"], x["at"], "SELL", float(x["qty"]), float(x["price"]), x["fee"], x["tax"], x["pnl"], 0, "PAPER", "", x["reason"]))
        return c.execute("SELECT last_insert_rowid()").fetchone()[0]

    def update_sell(self, c, x):
        c.execute("UPDATE executions SET at=?,qty=?,price=?,fees=?,tax=?,net_pnl=?,reason=? WHERE id=?", (x["at"], float(x["qty"]), float(x["price"]), x["fee"], x["tax"], x["pnl"], x["reason"], x["id"]))

    def update_wallet(self, c, tf, d_cash, d_realized):
        c.execute("UPDATE accounts SET cash=cash+?,realized=realized+? WHERE tf=?", (d_cash, d_realized, tf))

    def set_cash_after(self, c, rid, value):
        c.execute("UPDATE executions SET cash_after=? WHERE id=?", (value, rid))

    def _payload_after(self, c, pos, stage_sales, closed):
        payload = dict(pos["payload"])
        for x in stage_sales:
            if x["reason"] == "MT_TP1":
                payload["tp1_sold"] = float(x["qty"])
                payload["stage"] = max(1, int(payload.get("stage", 0)))
            else:
                payload["tp2_sold"] = float(x["qty"])
                payload["stage"] = max(2, int(payload.get("stage", 0)))
                payload["peak"] = float(x["price"])
        payload["last_action"] = stage_sales[-1]["reason"] if stage_sales else payload.get("last_action")
        c.execute("UPDATE positions SET payload=?,updated_at=? WHERE id=?", (json.dumps(payload, ensure_ascii=False), dt.datetime.now(KST).isoformat(), pos["id"]))
        import new_legacy_1118_resting as resting
        for no, reason in ((1, "MT_TP1"), (2, "MT_TP2")):
            row = c.execute("SELECT id FROM executions WHERE position_id=? AND reason=? AND side='SELL' ORDER BY id LIMIT 1", (pos["id"], reason)).fetchone()
            if row:
                try:
                    resting.confirmed_fill(c, pos["id"], no, int(row["id"]))
                except Exception:
                    pass
        return payload

    def after_closed(self, c, plan):
        self._payload_after(c, plan["pos"], [x for x in plan["corrected"] if x["reason"] in self.stage_reasons], True)

    def book_open(self, pos, stage, fill):
        at = dt.datetime.fromtimestamp(fill["at_ms"] / 1000, KST)
        qty = self.fill_qty(stage["goal"])
        with self.lock, self.connect() as c:
            c.execute("BEGIN IMMEDIATE")
            r = c.execute("SELECT * FROM positions WHERE id=? AND status='TREND_OPEN'", (pos["id"],)).fetchone()
            if r is None or float(r["qty"]) <= 0:
                return False
            if c.execute("SELECT 1 FROM executions WHERE position_id=? AND reason=? AND side='SELL'", (pos["id"], stage["reason"])).fetchone():
                return False
            qty = min(qty, Decimal(str(r["qty"])))
            sold_before = Decimal(str(r["qty0"])) - Decimal(str(r["qty"]))
            fee, tax, pnl, cash_in = self.flow(pos, fill["price"], qty, sold_before)
            rest = max(0.0, float(r["qty"]) - float(qty))
            acct = c.execute("SELECT cash FROM accounts WHERE tf=?", (pos["tf"],)).fetchone()
            new_cash = int(acct["cash"]) + cash_in
            c.execute("UPDATE accounts SET cash=?,realized=realized+? WHERE tf=?", (new_cash, pnl, pos["tf"]))
            payload = dict(pos["payload"])
            if stage["reason"] == "MT_TP1":
                payload["tp1_sold"] = float(payload.get("tp1_sold", 0)) + float(qty)
                if payload["tp1_sold"] >= float(stage["goal"]) - 1e-7:
                    payload["stage"] = max(1, int(payload.get("stage", 0)))
            else:
                payload["tp2_sold"] = float(payload.get("tp2_sold", 0)) + float(qty)
                if payload["tp2_sold"] >= float(stage["goal"]) - 1e-7:
                    payload["stage"] = max(2, int(payload.get("stage", 0)))
                    payload["peak"] = float(fill["price"])
            payload["qty"] = rest
            payload["last_action"] = stage["reason"]
            payload["last_price"] = float(fill["price"])
            c.execute("UPDATE positions SET qty=?,mark=?,status=?,payload=?,updated_at=? WHERE id=?",
                      (rest, float(fill["price"]), "CLOSED" if rest <= 1e-8 else "TREND_OPEN", json.dumps(payload, ensure_ascii=False), at.isoformat(), pos["id"]))
            key = "MT54:CATCHUP:%s:%s:%s" % (pos["symbol"], pos["id"], stage["reason"])
            c.execute("""INSERT INTO executions(event_key,position_id,tf,symbol,at,side,qty,price,fees,tax,net_pnl,cash_after,execution_mode,broker_order_id,reason) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                      (key, pos["id"], pos["tf"], pos["symbol"], at.isoformat(), "SELL", float(qty), float(fill["price"]), fee, tax, pnl, new_cash, "PAPER", "", stage["reason"]))
            execution_id = c.execute("SELECT last_insert_rowid()").fetchone()[0]
            try:
                import new_legacy_1118_resting as resting
                resting.confirmed_fill(c, pos["id"], stage["no"], int(execution_id))
            except Exception:
                pass
            self.note(c, "COIN_TARGET_RECOVERED_V0850" if self.market == "coin" else "STOCK_TARGET_RECOVERED_V0850",
                      "%s %s id=%s stage %d booked at the first real trade at or above the target (%s)" % (self.name, pos["symbol"], pos["id"], stage["no"], at.strftime("%m-%d %H:%M:%S")), dt.datetime.now(KST).isoformat())
        try:                                                              # the coordinator keeps the open position in memory: keep it in step
            for mem in list(self.in_memory().values()):
                if int(getattr(mem, "position_id", -1)) == int(pos["id"]):
                    mem.qty = rest
                    mem.tp1_sold = payload.get("tp1_sold", getattr(mem, "tp1_sold", 0))
                    mem.tp2_sold = payload.get("tp2_sold", getattr(mem, "tp2_sold", 0))
                    mem.stage = payload.get("stage", mem.stage)
        except Exception:
            pass
        return True


# ---------------------------------------------------------------- stock MA (stock_ma_engine ledger)
class StockMA(_Base):
    name, market = "stock_ma", "stock"
    stage_reasons = ("MA_V1118_UP_FIRST_30PCT", "MA_V1118_UP_SECOND_35PCT")
    has_cash_after = False

    def __init__(self, service):
        self.service = service
        self.lock = service.lock
        self.db_path = service.db

    def connect(self):
        from stock_ma_engine import _connect
        return _connect(self.service.db)

    def sells(self, c, pid):
        out = []
        for r in c.execute("SELECT * FROM executions WHERE position_id=? AND side='SELL' ORDER BY ts,id", (pid,)):
            out.append({"id": r["id"], "at": r["ts"], "qty": Decimal(int(r["qty"])), "price": Decimal(int(r["price"])), "reason": r["reason"], "fees": int(r["fees"]), "tax": int(r["tax"]),
                        "pnl": int(r["net_profit"]), "cash_in": int(r["qty"]) * int(r["price"]) - int(r["fees"]) - int(r["tax"])})
        return out

    def positions(self, c):
        import ma_v067_policy as policy
        out = []
        try:
            rows = c.execute("""SELECT p.*,s.state_json,s.kind FROM positions p JOIN ma_v067_positions s ON s.position_id=p.id WHERE s.kind='REVERSAL_UP'""").fetchall()
        except Exception:
            return out
        for p in rows:
            try:
                state = json.loads(p["state_json"] or "{}")
                frame = state.get("frame") or p["tf"]
                entry, qty0 = Decimal(int(p["entry"])), Decimal(int(p["qty0"]))
                t1, t2 = (Decimal(str(x)) for x in policy.up_targets(entry, frame))
                g1, g2 = policy.up_stage_quantities(state, qty0)
                stages = [{"no": 1, "reason": self.stage_reasons[0], "target": t1, "goal": Decimal(int(g1))}, {"no": 2, "reason": self.stage_reasons[1], "target": t2, "goal": Decimal(int(g2))}]
                sells = self.sells(c, p["id"])
                out.append({"id": int(p["id"]), "symbol": str(p["code"]), "tf": str(p["tf"]), "status": str(p["status"]), "entry_at": dt.datetime.fromisoformat(str(p["entry_at"])), "entry": entry,
                            "qty0": qty0, "qty": Decimal(int(p["qty"])), "stages": stages, "sells": sells, "done": {x["reason"] for x in sells if x["reason"] in self.stage_reasons}, "state": state, "name": str(p["name"])})
            except (KeyError, TypeError, ValueError, ArithmeticError):
                continue
        return out

    def fill_qty(self, goal):
        return Decimal(int(goal))

    def flow(self, pos, price, qty, sold_before):
        from stock_ma_engine import FEE, SELL_TAX
        gross = int(qty) * int(price)
        fee, tax = round(gross * FEE), round(gross * SELL_TAX)
        net = gross - int(qty) * int(pos["entry"]) - fee - tax - round(int(qty) * int(pos["entry"]) * FEE)
        return fee, tax, net, gross - fee - tax

    def wallet(self, c, tf):
        return dict(c.execute("SELECT * FROM accounts WHERE tf=?", (tf,)).fetchone())

    def executions(self, c, tf):
        return []

    def insert_sell(self, c, pos, x):
        c.execute("INSERT INTO executions(tf,position_id,code,name,ts,side,qty,price,fees,tax,net_profit,reason) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                  (pos["tf"], pos["id"], pos["symbol"], pos.get("name", ""), x["at"], "SELL", int(x["qty"]), int(x["price"]), x["fee"], x["tax"], x["pnl"], x["reason"]))
        return c.execute("SELECT last_insert_rowid()").fetchone()[0]

    def update_sell(self, c, x):
        c.execute("UPDATE executions SET ts=?,qty=?,price=?,fees=?,tax=?,net_profit=?,reason=? WHERE id=?", (x["at"], int(x["qty"]), int(x["price"]), x["fee"], x["tax"], x["pnl"], x["reason"], x["id"]))

    def update_wallet(self, c, tf, d_cash, d_realized):
        c.execute("UPDATE accounts SET cash=cash+?,realized=realized+? WHERE tf=?", (d_cash, d_realized, tf))

    def after_closed(self, c, plan):
        import ma_v067_policy as policy
        pos = plan["pos"]
        state = dict(pos["state"])
        for x in [x for x in plan["corrected"] if x["reason"] in self.stage_reasons]:
            state = policy.apply_up_fill(state, x["reason"], x["qty"], dt.datetime.fromisoformat(x["at"]), pos["qty0"], x["price"])
        state["repair_v0850"] = {"at": dt.datetime.now(KST).isoformat(), "evidence": "REAL_RECORDS"}
        c.execute("UPDATE ma_v067_positions SET state_json=?,updated_at=? WHERE position_id=?", (json.dumps(state, ensure_ascii=False), dt.datetime.now(KST).isoformat(), pos["id"]))
        self._resting(c, pos["id"])

    def _resting(self, c, pid):
        import new_legacy_1118_resting as resting
        for no, reason in ((1, self.stage_reasons[0]), (2, self.stage_reasons[1])):
            row = c.execute("SELECT id FROM executions WHERE position_id=? AND reason=? AND side='SELL' ORDER BY id LIMIT 1", (pid, reason)).fetchone()
            if row:
                try:
                    resting.confirmed_fill(c, pid, no, int(row["id"]))
                except Exception:
                    pass

    def book_open(self, pos, stage, fill):
        import ma_v067_policy as policy
        at = dt.datetime.fromtimestamp(fill["at_ms"] / 1000, KST)
        with self.lock, self.connect() as c:
            c.execute("BEGIN IMMEDIATE")
            p = c.execute("SELECT p.*,s.state_json FROM positions p JOIN ma_v067_positions s ON s.position_id=p.id WHERE p.id=? AND p.status='OPEN'", (pos["id"],)).fetchone()
            if p is None or int(p["qty"]) < 1:
                return False
            if c.execute("SELECT 1 FROM executions WHERE position_id=? AND reason=? AND side='SELL'", (pos["id"], stage["reason"])).fetchone():
                return False
            qty = min(int(stage["goal"]), int(p["qty"]))
            if qty < 1:
                return False
            fee, tax, net, cash_in = self.flow(pos, fill["price"], Decimal(qty), Decimal(0))
            c.execute("UPDATE accounts SET cash=cash+?,realized=realized+? WHERE tf=?", (cash_in, net, p["tf"]))
            c.execute("INSERT INTO executions(tf,position_id,code,name,ts,side,qty,price,fees,tax,net_profit,reason) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                      (p["tf"], p["id"], p["code"], p["name"], at.isoformat(), "SELL", qty, int(fill["price"]), fee, tax, net, stage["reason"]))
            remain = int(p["qty"]) - qty
            state = policy.apply_up_fill(json.loads(p["state_json"] or "{}"), stage["reason"], Decimal(qty), at, Decimal(int(p["qty0"])), Decimal(int(fill["price"])))
            first_goal, second_goal = policy.up_stage_quantities(state, Decimal(int(p["qty0"])))
            first_done = 1 if (first_goal > 0 and (policy.number(state.get("first_sold")) or Decimal(0)) >= first_goal) else 0
            second_done = 1 if (second_goal > 0 and (policy.number(state.get("second_sold")) or Decimal(0)) >= second_goal) else 0
            c.execute("UPDATE positions SET qty=?,status=?,last_price=?,first_sold=CASE WHEN ? THEN 1 ELSE first_sold END,second_sold=CASE WHEN ? THEN 1 ELSE second_sold END WHERE id=?",
                      (remain, "CLOSED" if remain == 0 else "OPEN", int(fill["price"]), first_done, second_done, p["id"]))
            c.execute("UPDATE ma_v067_positions SET state_json=?,updated_at=? WHERE position_id=?", (json.dumps(state, ensure_ascii=False), dt.datetime.now(KST).isoformat(), p["id"]))
            self._resting(c, p["id"])
            self.note(c, "STOCK_TARGET_RECOVERED_V0850", "stock_ma %s id=%s stage %d booked at the first official bar at/above the target (%s)" % (p["code"], p["id"], stage["no"], at.strftime("%m-%d %H:%M")), dt.datetime.now(KST).isoformat())
        return True


# ============================================================== runtime wiring
def _coin_getters(runner):
    import coin_target_recovery_v0830 as ct
    return ct._http_getters(runner)


def _loop():
    import android_live_bridge as core
    last_repair = 0.0
    time.sleep(25.0)
    while True:
        try:
            rt = getattr(core, "_RUNTIME", None)
            if rt is None:
                time.sleep(30.0)
                continue
            coin = getattr(rt, "coin_runner", None)
            stock = getattr(rt, "stock_runner", None)
            co = getattr(rt, "market_trend", None)
            adapters = []
            if coin is not None and getattr(coin, "stop_event", None) is not None and not coin.stop_event.is_set():
                get_candles, get_ticks = _coin_getters(coin)
                cev = CoinEvidence(get_candles, get_ticks)
                if getattr(coin, "ledger", None) is not None:
                    adapters.append((CoinReference(coin.ledger), cev))
                if co is not None and getattr(co, "standalone_wallet", None) is not None:
                    adapters.append((Trend(co.standalone_wallet, "coin", lambda co=co: co._positions), cev))
            if stock is not None and getattr(stock, "store", None) is not None:
                sev = StockBarEvidence(stock.store.connect)
                if co is not None and getattr(co, "standalone_wallet", None) is not None:
                    adapters.append((Trend(co.standalone_wallet, "stock", lambda co=co: co._positions), sev))
                if getattr(stock, "ma", None) is not None:
                    adapters.append((StockMA(stock.ma), sev))
            do_repair = time.monotonic() - last_repair >= REPAIR_PERIOD_SECONDS
            for adapter, evidence in adapters:
                run_open(adapter, evidence)
                if do_repair:
                    run_closed(adapter, evidence)
            if do_repair:
                last_repair = time.monotonic()
        except Exception as exc:
            _STATE["last_error"] = type(exc).__name__ + ":" + str(exc)[:80]
        time.sleep(PERIOD_SECONDS)


def ensure_started():
    with _STATE["lock"]:
        thread = _STATE.get("thread")
        if thread is not None and thread.is_alive():
            return False
        thread = threading.Thread(target=_loop, name="artitrade-blind-stage-fix-v0850", daemon=True)
        _STATE["thread"] = thread
    thread.start()
    return True


def stats():
    return {k: _STATE[k] for k in ("booked", "repaired", "last_error")}
