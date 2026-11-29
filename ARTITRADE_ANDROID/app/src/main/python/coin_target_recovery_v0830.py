"""0.8.3 (#202): a coin MA take-profit (1st / 2nd target) that the exchange would have filled while the app was blind is booked from REAL public trade records.

Why (owner 2026-11-29, KRW-O MA 5m, position 160): bought 13:34 at 1,183, targets 1,206.66 / 1,230.79. From 14:22 to 17:22+ the coin feed was dead (ReadTimeout / TLS handshake timeouts, no Top35
snapshot after 14:21). At 15:31 the market traded at 1,207, at 16:15 up to 1,328 (public 1-minute candles and public trade records). Nothing was sold; at 19:45 the closed-bar stop sold everything at 1,061 (-10.41 %).
A real take-profit is a RESTING limit sell (R15) and would have filled at 15:31 although the phone was offline. The coin MA target path (`ma_v067_coin_runtime._process_v067_exits`) sells into the live bid, so it only
fills while the app sees a book at or above the target; a touch the app could not see was never recovered. History: 0.5.5 - 0.5.7 (#171 - #173) fixed exactly this for the stock supply-demand (GMO) strategy only.

Rule (nothing is invented):
* Evidence is the exchange's own public trade list (`/v1/trades/ticks`, time, price, volume of every trade); candles only LOCATE the minute. A candle high alone is never a fill.
* A resting sell at the target price is filled by the first trade AFTER the order existed with price >= target (same evidence as a live print in the resting model); the stage quantity is filled when the
  volume of trades at or above the target reaches it. The sale is booked at the TARGET price at the time of that trade, through the unchanged native `_sell` (fees, wallets, receipts, sidecar).
* Only the two resting stages (30 % / 35 %). App-evaluated exits (stops, floors, trailing, expiry) are not replayed for the blind time: an app-managed exit the app could not run would not have executed in real trading either.
* Live first: only trades older than SETTLE_SECONDS are used, so the normal live path always gets its chance; a stage already sold is never sold twice (state and event key).
* Fail closed: any REST failure, missing trade list, or evidence older than the 7 days the exchange keeps means no fill and a retry on the next pass. Public data only; no key, no account, no order.
"""
from __future__ import annotations

import datetime as dt
import json
import threading
import time
from decimal import Decimal, ROUND_DOWN

VERSION = "COIN_TARGET_RECOVERY_V0830"
KST = dt.timezone(dt.timedelta(hours=9))
UTC = dt.timezone.utc
SETTLE_SECONDS = 60.0
PERIOD_SECONDS = 45.0
MAX_TICK_PAGES = 8
MAX_FILL_MINUTES = 4
BASE = "https://api.upbit.com"
_STATE = {"scanned": {}, "thread": None, "passes": 0, "fills": 0, "last_error": "", "ticks_lock": threading.Lock(), "ticks_last": 0.0}


# ------------------------------------------------------------------ evidence
def _ms(value):
    return int(value.timestamp() * 1000)


def prints_between(get_ticks, market, start_ms, end_ms, now_ms):
    """All public trades with start_ms <= time < end_ms, ascending, or None when they cannot be read completely (fail closed)."""
    if end_ms <= start_ms:
        return []
    last = dt.datetime.fromtimestamp((end_ms - 1) / 1000, UTC)
    days_ago = (dt.datetime.fromtimestamp(now_ms / 1000, UTC).date() - last.date()).days
    if days_ago < 0 or days_ago > 7:
        return None
    bound = last + dt.timedelta(seconds=1)
    to_text = bound.strftime("%H%M%S") if bound.date() == last.date() else "235959"
    out, cursor, reached = {}, None, False
    for _ in range(MAX_TICK_PAGES):
        params = {"market": market, "to": to_text, "count": 500, "days_ago": days_ago}
        if cursor:
            params["cursor"] = cursor
        rows = get_ticks(params)
        if not isinstance(rows, list):
            return None
        usable = [r for r in rows if isinstance(r, dict) and "timestamp" in r and "sequential_id" in r]
        if not usable:
            reached = True                                             # nothing older: the list is complete
            break
        for row in usable:
            try:
                out[int(row["sequential_id"])] = (int(row["timestamp"]), Decimal(str(row["trade_price"])), Decimal(str(row["trade_volume"])))
            except (TypeError, ValueError, ArithmeticError):
                continue
        oldest = min(int(r["timestamp"]) for r in usable)
        if oldest <= start_ms or len(rows) < 500:
            reached = True
            break
        cursor = str(min(int(r["sequential_id"]) for r in usable))
    if not reached:
        return None                                                    # the page limit was hit before the start of the window: incomplete evidence
    return sorted(x for x in out.values() if start_ms <= x[0] < end_ms)


def minute_candidates(get_candles, market, since_ms, until_ms, target):
    """Start (ms) of every completed 1-minute candle in [since, until) whose high reached `target`, ascending; (list, scanned_to_ms)."""
    first_minute = since_ms - since_ms % 60000
    last_minute = until_ms - until_ms % 60000
    if last_minute <= first_minute:
        return [], first_minute
    hits, minute, scanned = [], last_minute, first_minute
    rows_all = []
    to_text = dt.datetime.fromtimestamp(last_minute / 1000, UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    guard = 0
    while guard < 40:
        guard += 1
        rows = get_candles({"market": market, "count": 200, "to": to_text})
        if not isinstance(rows, list) or not rows:
            break
        rows_all.extend(rows)
        oldest = min(dt.datetime.fromisoformat(r["candle_date_time_utc"]).replace(tzinfo=UTC) for r in rows)
        if _ms(oldest) <= first_minute:
            break
        to_text = oldest.strftime("%Y-%m-%dT%H:%M:%SZ")
    else:
        return None, first_minute
    if not rows_all:
        return [], first_minute
    for r in rows_all:
        try:
            start = _ms(dt.datetime.fromisoformat(r["candle_date_time_utc"]).replace(tzinfo=UTC))
            if first_minute <= start < last_minute and Decimal(str(r["high_price"])) >= target:
                hits.append(start)
        except (KeyError, TypeError, ValueError, ArithmeticError):
            continue
    return sorted(set(hits)), last_minute


def find_fill(get_candles, get_ticks, market, since_ms, target, qty_needed, now_ms, scan_from_ms=None):
    """({'at_ms', 'target', 'volume'} or None, scanned_to_ms or None).

    The first trade after `since_ms` at or above `target` starts the fill; the stage is complete when the volume of trades at or above the target reaches `qty_needed`.
    """
    until_ms = now_ms - int(SETTLE_SECONDS * 1000)
    hits, scanned = minute_candidates(get_candles, market, max(since_ms, scan_from_ms or 0), until_ms, target)
    if hits is None:
        return None, None
    if not hits:
        return None, scanned
    cum = Decimal(0)
    for start in hits[:MAX_FILL_MINUTES]:
        prints = prints_between(get_ticks, market, max(start, since_ms + 1), min(start + 60000, until_ms), now_ms)
        if prints is None:
            return None, None                                          # evidence unreadable: no fill, no progress
        for ts, price, volume in prints:
            if ts > since_ms and price >= target:
                cum += volume
                if cum >= qty_needed:
                    return {"at_ms": ts, "target": target, "volume": cum}, None
    return None, None


# ------------------------------------------------------------------ booking (native sell path)
def _stage_plan(policy, state, entry, frame, qty, qty0):
    """(reason, wanted qty, target price) of the next RESTING stage, or None. Same stage maths as `policy.up_exit`, without the app-evaluated exits."""
    first_target, second_target = policy.up_targets(entry, frame)
    first_goal, second_goal = policy.up_stage_quantities(state, qty0)
    first_sold = policy.number(state.get("first_sold")) or Decimal(0)
    second_sold = policy.number(state.get("second_sold")) or Decimal(0)
    if first_sold < first_goal:
        return "MA_V1118_UP_FIRST_30PCT", min(qty, first_goal - first_sold), first_target
    if second_sold < second_goal:
        return "MA_V1118_UP_SECOND_35PCT", min(qty, second_goal - second_sold), second_target
    return None


def book_fill(ledger, rt, position_id, fill, reason, want, target):
    """Book ONE stage through the native `_sell` inside the ledger lock. Returns the executed quantity (Decimal) or 0."""
    import ma_v067_policy as policy
    import new_legacy_1118_resting as resting
    from d_upbit import qty_floor, MIN_VIRTUAL_ORDER_KRW
    at = dt.datetime.fromtimestamp(fill["at_ms"] / 1000, KST)
    with ledger.lock, ledger.connect() as c:
        c.execute("BEGIN IMMEDIATE")
        p = c.execute("""SELECT p.*,s.kind,s.state_json FROM positions p JOIN ma_v067_positions s ON s.position_id=p.id
                         WHERE p.id=? AND p.status='OPEN' AND p.qty!='0'""", (position_id,)).fetchone()
        if p is None or p["kind"] != "REVERSAL_UP":
            return Decimal(0)
        try:
            state = json.loads(p["state_json"] or "{}")
        except (TypeError, ValueError):
            return Decimal(0)
        qty = policy.number(p["qty"]) or Decimal(0)
        plan = _stage_plan(policy, state, p["entry"], state.get("frame") or p["tf"], qty, p["qty0"])
        if plan is None or plan[0] != reason:
            return Decimal(0)                                          # the live path (or an earlier pass) already did this stage
        desired = qty_floor(min(plan[1], qty))
        if desired <= 0:
            return Decimal(0)
        price = Decimal(str(target))
        if desired * price < MIN_VIRTUAL_ORDER_KRW and desired < plan[1] and desired < qty:
            return Decimal(0)
        key = "MA_V067_CATCHUP:%s:%s:%s" % (p["market"], p["id"], reason)
        if c.execute("SELECT 1 FROM executions WHERE event_key=?", (key,)).fetchone():
            return Decimal(0)
        fill_price = price.quantize(Decimal("0.00000001"), rounding=ROUND_DOWN)
        if not ledger._sell(c, p, desired, fill_price, at.isoformat(), reason, event_key=key):
            return Decimal(0)
        executed = c.execute("SELECT id,qty,price FROM executions WHERE event_key=? AND side='SELL' AND position_id=?", (key, p["id"])).fetchone()
        if executed is None:
            return Decimal(0)
        actually = policy.number(executed["qty"]) or Decimal(0)
        if actually <= 0:
            return Decimal(0)
        stage_no = 1 if reason == "MA_V1118_UP_FIRST_30PCT" else 2
        try:
            resting.confirmed_fill(c, int(p["id"]), stage_no, int(executed["id"]))
        except Exception as sidecar:                                   # the wallet SELL is the authority; the plan sidecar must never undo it
            resting.record_fault(c, int(p["id"]), stage_no, "CONFIRMED_FILL_FAILED %s: %s" % (type(sidecar).__name__, sidecar))
        applied = policy.apply_up_fill(state, reason, actually, at, p["qty0"], executed["price"])
        applied["catchup_v0830"] = {"stage": stage_no, "trade_at": at.isoformat(), "evidence": "PUBLIC_TRADE_RECORDS", "volume_at_or_above_target": str(fill.get("volume"))}
        c.execute("UPDATE ma_v067_positions SET state_json=?,updated_at=? WHERE position_id=?", (json.dumps(applied, ensure_ascii=False), dt.datetime.now(KST).isoformat(), p["id"]))
        if stage_no == 1:
            first_goal = policy.up_stage_quantities(applied, p["qty0"])[0]
            confirmed = policy.number(applied.get("first_sold")) or Decimal(0)
            existing = policy.number(p["first_sold_qty"]) or Decimal(0) if "first_sold_qty" in p.keys() else Decimal(0)
            verified = min(first_goal, confirmed)
            if verified > existing:
                c.execute("UPDATE positions SET first_sold_qty=? WHERE id=?", (str(verified), p["id"]))
        try:
            c.execute("INSERT INTO issues(at,severity,code,message) VALUES(?,?,?,?)",
                      (dt.datetime.now(KST).isoformat(), "INFO", "COIN_TARGET_RECOVERED_V0830",
                       ("%s %s id=%s stage %d target %s booked at the time of the first public trade at or above it (%s); app was blind" % (
                           p["market"], p["tf"], p["id"], stage_no, fill_price, at.strftime("%m-%d %H:%M:%S")))[:300]))
        except Exception:
            pass
        return actually


# ------------------------------------------------------------------ one pass over the open MA positions
def open_positions(ledger):
    import ma_v067_policy as policy
    try:
        with ledger.lock, ledger.connect() as c:
            rows = c.execute("""SELECT p.id,p.market,p.tf,p.entry_at,p.entry,p.qty,p.qty0,s.state_json FROM positions p
                                JOIN ma_v067_positions s ON s.position_id=p.id WHERE p.status='OPEN' AND p.qty!='0' AND s.kind='REVERSAL_UP'""").fetchall()
            last_sells = {}
            for r in c.execute("SELECT position_id,MAX(at) FROM executions WHERE side='SELL' GROUP BY position_id").fetchall():
                last_sells[int(r[0])] = r[1]
    except Exception:
        return []
    out = []
    for r in rows:
        try:
            state = json.loads(r["state_json"] or "{}")
            plan = _stage_plan(policy, state, r["entry"], state.get("frame") or r["tf"], policy.number(r["qty"]) or Decimal(0), r["qty0"])
            if plan is None:
                continue
            since = dt.datetime.fromisoformat(str(r["entry_at"]))
            last = last_sells.get(int(r["id"]))
            if last:
                since = max(since, dt.datetime.fromisoformat(str(last)))
            out.append({"id": int(r["id"]), "market": str(r["market"]), "since_ms": _ms(since), "plan": plan})
        except (TypeError, ValueError, KeyError):
            continue
    return out


def run_pass(ledger, rt, get_candles, get_ticks, now_ms=None):
    """Returns the number of stages booked. Never raises."""
    now_ms = int(time.time() * 1000) if now_ms is None else now_ms
    booked = 0
    for item in open_positions(ledger):
        since_ms, plan = item["since_ms"], item["plan"]
        for _ in range(2):                                             # stage 1 then (after it) stage 2
            reason, want, target = plan
            mark = (item["id"], reason, str(target))
            try:
                fill, scanned = find_fill(get_candles, get_ticks, item["market"], since_ms, target, want, now_ms, _STATE["scanned"].get(mark))
            except Exception as exc:
                _STATE["last_error"] = type(exc).__name__ + ":" + str(exc)[:80]
                break
            if fill is None:
                if scanned:                                            # completed minutes below the target need not be read again
                    _STATE["scanned"][mark] = scanned
                    if len(_STATE["scanned"]) > 500:
                        _STATE["scanned"].clear()
                break
            executed = book_fill(ledger, rt, item["id"], fill, reason, want, target)
            if executed <= 0:
                break
            booked += 1
            since_ms = fill["at_ms"]
            nxt = [x for x in open_positions(ledger) if x["id"] == item["id"]]
            if not nxt:
                break
            plan = nxt[0]["plan"]
    with _STATE["ticks_lock"]:
        _STATE["passes"] += 1
        _STATE["fills"] += booked
    return booked


# ------------------------------------------------------------------ runtime wiring
def _http_getters(runner):
    client = runner.client

    def get_candles(params):
        return client.get("/v1/candles/minutes/1", params)

    def get_ticks(params):
        import d_upbit
        with _STATE["ticks_lock"]:
            wait = 0.15 - (time.monotonic() - _STATE["ticks_last"])
            if wait > 0:
                time.sleep(wait)
            _STATE["ticks_last"] = time.monotonic()
        d_upbit.ensure_tls_bundle()
        response = client.s.get(BASE + "/v1/trades/ticks", params=params, timeout=(4, 12))
        if response.status_code in (418, 429):
            raise RuntimeError("UPBIT_TICKS_RATE_%d" % response.status_code)
        response.raise_for_status()
        return response.json()
    return get_candles, get_ticks


def _loop(runner):
    import ma_v067_coin_runtime as rt
    get_candles, get_ticks = _http_getters(runner)
    while not runner.stop_event.is_set():
        try:
            ledger = getattr(runner, "ma_ledger", None)
            if ledger is not None:
                run_pass(ledger, rt, get_candles, get_ticks)
        except Exception as exc:
            _STATE["last_error"] = type(exc).__name__ + ":" + str(exc)[:80]
        runner.stop_event.wait(PERIOD_SECONDS)


def ensure_started(runner):
    thread = _STATE.get("thread")
    if thread is not None and thread.is_alive():
        return False
    with _STATE["ticks_lock"]:
        thread = _STATE.get("thread")
        if thread is not None and thread.is_alive():
            return False
        thread = threading.Thread(target=_loop, args=(runner,), name="artitrade-coin-target-recovery-v0830", daemon=True)
        _STATE["thread"] = thread
    thread.start()
    return True


def stats():
    return {k: _STATE[k] for k in ("passes", "fills", "last_error")}
