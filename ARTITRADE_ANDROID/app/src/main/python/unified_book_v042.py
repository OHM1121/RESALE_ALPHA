"""0.4.2 (owner 2027-01-01, AG directive #137): the ACCOUNT of 유니파이드 전략 (UNIFIED, coin, PAPER only) - pure rules, no network, no file.

The signals and exits are AG's four certified modules (unified_strategy_config_v040 / regime_allocator / long_engine / short_engine), unchanged. This module owns what they leave to the program:
two separated accounts (LONG = Upbit KRW spot, SHORT = USDT perpetuals, isolated), the idle-cash transfer that arrives one day later, the month-end savings of each account, fills, costs, sizes, slots.

One call of `run_day` handles ONE closed UTC day `dk` and the open of `dk + 1`, in this order:
 1. transfers that arrive at this open; 2. the exit rule of every position on the closed bar of `dk` (a time exit / liquidation is booked on `dk`); 3. the month-end savings when `dk` was the last day of a month;
 4. the plans of AG's modules, computed with the positions held at the close (a position that leaves at this open is still "held" for the plan, as in a bar-by-bar backtest); 5. the exits flagged for the next open;
 6. the idle-cash transfer plan; 7. the new entries (market entries at the open, resting limits valid for `dk + 1`).
Choices the directive leaves open (written here so that nobody has to guess): a perpetual position is judged on the candles of its OWN contract (entry, stop, MA20 in USDT); a transfer decided at this open arrives at the NEXT daily open;
BULL_LEADER buys / trims towards its target weight only outside a 1.25x band; one market is held once per account (VALUE_DCA excepted: a separate vault); the month result is the realized result.
Every position keeps AG's `research_snapshot`; every refused entry leaves its reason in the day log (R30). All amounts are won.
"""
from __future__ import annotations

import datetime as dt

import unified_long_engine_v040 as UL
import unified_regime_allocator_v040 as UA
import unified_short_engine_v040 as US
import unified_strategy_config_v040 as C

VERSION = "UNIFIED_BOOK_V042"
UTC = dt.timezone.utc
SEED = int(C.TOTAL_SEED_KRW)
LONG, SHORT = "LONG", "SHORT"
SPOT_SLEEVES = ("BULL", "LONG", "FLUSH", "REL", "FILL", "VALUE_DCA")
PERP_SLEEVES = ("LOW20", "BLEED", "REJ", "PERP_FLUSH", "BEAR_CORE_TOP4")
CORE_SHORTS = ("LOW20", "BLEED", "REJ")
BULL_BAND = C.BULL_TRIM_MULT
NO_DATA_DAYS = 2                            # a market without a candle for more than 2 days (delisted / halted) is closed at its last close: it must not keep a slot forever
PERP_VENUE = "BYBIT_USDT_PERP"              # the public perpetual feed this program already reads (directive: Binance or Bybit)


def month_of(day):
    d = dt.datetime.fromtimestamp(int(day) * 86400, UTC)
    return "%04d-%02d" % (d.year, d.month)


def new_state(long_weight=C.ALLOC_LONG_TRANSITION, seed=SEED):
    a = round(seed * float(long_weight), 2)
    return {"version": VERSION, "seed": seed, "next_id": 1, "last_day": None, "fill_hour": 0, "last_bull_rebal_day": -999999, "last_transfer_day": None, "last_dca_month": None,
            "accounts": {LONG: {"cash": a, "vault": 0.0, "month_pnl": 0.0}, SHORT: {"cash": seed - a, "vault": 0.0, "month_pnl": 0.0}},
            "positions": [], "orders": [], "in_transit": [], "transfer_fees": 0.0, "realized": 0.0, "regime": None}


def change_seed(state, seed):
    """0.4.4: the owner's seed in 계좌 설정. Like the other wallets: only idle cash moves (by the target weight of the two accounts); holdings and results stay. Too little idle cash refuses the change."""
    delta = float(seed) - float(state.get("seed", SEED))
    acc, w = state["accounts"], float((state.get("regime") or {}).get("target_long_weight") or C.ALLOC_LONG_TRANSITION)
    part = {LONG: round(delta * w, 2)}
    part[SHORT] = delta - part[LONG]
    for a, b in ((LONG, SHORT), (SHORT, LONG)):
        short = -(acc[a]["cash"] + part[a])
        if short > 0:
            part[a] += short
            part[b] -= short
    if min(acc[a]["cash"] + part[a] for a in part) < -0.01:
        raise ValueError("유니파이드 전략 잔여현금 부족: 시드 감소 불가")
    for a in part:
        acc[a]["cash"] = max(0.0, acc[a]["cash"] + part[a])
    state["seed"] = int(seed)
    return delta


# ------------------------------------------------------------------ valuation
def spot_qty(pos):
    return pos["size"] * (1.0 - C.SPOT_SIDE_COST_FRAC) / pos["entry"]


def net_pct(pos, price, funding=None):
    """Net result in percent of the money put in when the position is closed at `price` (all costs in)."""
    if not pos["perp"]:
        return 100.0 * (spot_qty(pos) * price * (1.0 - C.SPOT_SIDE_COST_FRAC) / pos["size"] - 1.0)
    f = float(pos.get("funding", 0.0) if funding is None else funding)      # percent a SHORT receives
    if pos["side"] == SHORT:
        return US.compute_short_net_pct(pos["entry"], price, funding_pct=f, leverage=pos["lev"])
    return max(-100.0, pos["lev"] * (100.0 * (price / pos["entry"] - 1.0) - f - C.PERP_RT_COST_PCT))


def value(pos, price=None):
    return pos["size"] * (1.0 + net_pct(pos, price or pos.get("mark") or pos["entry"]) / 100.0)


def equity(state, acct):
    """Active equity of one account: cash + open positions. The savings vault is never in it."""
    return state["accounts"][acct]["cash"] + sum(value(p) for p in state["positions"] if p["acct"] == acct)


def total_equity(state):
    a = state["accounts"]
    return equity(state, LONG) + equity(state, SHORT) + a[LONG]["vault"] + a[SHORT]["vault"] + sum(t["net"] for t in state["in_transit"])


def held(state, acct, sleeves=None):
    return [p for p in state["positions"] if p["acct"] == acct and (sleeves is None or p["sleeve"] in sleeves)]


def tactical(state):
    return held(state, LONG, ("LONG", "FLUSH", "REL", "FILL"))


# ------------------------------------------------------------------ bookings
def _snap(p):
    return {k: p[k] for k in ("id", "acct", "sleeve", "side", "market", "perp", "lev", "entry", "size", "entry_day", "signal_day", "entry_at", "limit", "tranche", "research")}


def open_position(state, ev, acct, sleeve, market, price, size, day, at, signal_day, research=None, side=LONG, lev=1.0, limit=0.0, **extra):
    """Takes `size` won from the account's cash. The id of a resting order is kept by its position."""
    perp = acct == SHORT
    pid = extra.pop("pid", None)
    if pid is None:
        pid = state["next_id"]
        state["next_id"] += 1
    research = dict(research or {})
    if perp:
        research["exchange"] = PERP_VENUE
        if state.get("usdkrw"):
            research["usdkrw"] = state["usdkrw"]             # the size is in won, the price in USDT: without the rate nobody can say how many coins it was
    pos = {"id": pid, "acct": acct, "sleeve": sleeve, "side": side, "market": market, "perp": perp, "lev": float(lev), "entry": float(price), "size": float(size), "entry_day": int(day), "signal_day": int(signal_day),
           "entry_at": int(at), "limit": float(limit), "tranche": int(extra.pop("tranche", 1)), "research": research, "mark": float(price), "max_gain_frac": 0.0,
           "funding": 0.0, "funding_from": int(at)}
    pos.update(extra)
    state["accounts"][acct]["cash"] -= pos["size"]
    state["positions"].append(pos)
    ev.append(dict(_snap(pos), type="ENTRY"))
    return pos


def add_to(state, ev, pos, price, size, at, tranche=None):
    """A second buy of the same position (BULL top-up, BEAR_CORE tranche 2): weighted average entry; the funding so far is scaled to the larger size."""
    old = pos["size"]
    pos["entry"] = (old + size) / (old / pos["entry"] + size / price)
    pos["size"] = old + size
    pos["funding"] = pos["funding"] * old / pos["size"]
    if tranche:
        pos["tranche"] = tranche
    state["accounts"][pos["acct"]]["cash"] -= size
    ev.append({"type": "ADD", "id": pos["id"], "entry": pos["entry"], "size": pos["size"], "tranche": pos["tranche"], "add": size, "price": price, "at": int(at)})


def _book_result(state, acct, money_back, pnl):
    a = state["accounts"][acct]
    a["cash"] += money_back
    a["month_pnl"] += pnl
    state["realized"] += pnl


def close_position(state, ev, pos, price, day, at, kind, frac=1.0):
    """Sells the whole position, or the part `frac` of it (BULL trim: the sold part becomes its own closed row)."""
    pct = net_pct(pos, price)
    sold = pos["size"] * frac
    pnl = sold * pct / 100.0
    _book_result(state, pos["acct"], sold + pnl, pnl)
    e = dict(_snap(pos), type="EXIT", day=int(day), at=int(at), price=float(price), kind=kind, net_pct=pct, pnl=pnl, funding=pos.get("funding", 0.0), size=sold)
    if frac < 1.0:
        e["id"], e["part_of"] = state["next_id"], pos["id"]
        state["next_id"] += 1
        pos["size"] -= sold
        e["left"] = pos["size"]
    else:
        state["positions"] = [p for p in state["positions"] if p["id"] != pos["id"]]
    ev.append(e)
    return pnl


def yield_fill(state, ev, market, need, marks, day, at):
    """Directive 3.1-5: a FILL holding gives its slot / cash / coin to a higher sleeve (AG `plan_fill_yield_victims`), sold at the market price. Without a fresh price it is not sold."""
    rows = []
    for p in tactical(state):
        px = marks.get(p["market"]) or p.get("mark") or p["entry"]
        rows.append(dict(p, mark_pnl_pct=net_pct(p, px), mark_value_krw=value(p, px)))
    for v in UL.plan_fill_yield_victims(rows, market, need, state["accounts"][LONG]["cash"]):
        px = marks.get(v["market"])
        pos = next((p for p in state["positions"] if p["id"] == v["id"]), None)
        if px and pos:
            close_position(state, ev, pos, px, day, at, "YIELD")


# ------------------------------------------------------------------ resting limits and FILL (used by the minute loop and by the catch-up)
def fill_order(state, ev, order, price, day, at, marks=None):
    """A touched resting limit becomes a position when its account still has the slot and the money. Returns None or the reason of the refusal."""
    state["orders"] = [o for o in state["orders"] if o["id"] != order["id"]]
    m, sl = order["market"], order["sleeve"]
    why = None
    if sl == "PERP_FLUSH":
        if len(held(state, SHORT, ("PERP_FLUSH",))) >= C.PERP_FLUSH_MAX_SLOTS:
            why = "SLOTS_FULL"
        elif any(p["market"] == m for p in held(state, SHORT)):
            why = "ALREADY_HELD"
        else:
            size = US.compute_perp_flush_order_size(m, equity(state, SHORT), state["accounts"][SHORT]["cash"], order.get("value_krw"))
            if size <= 0:
                why = "NO_CASH"
            else:
                open_position(state, ev, SHORT, sl, m, price, size, day, at, order["signal_day"], order["research"], limit=order["limit"], pid=order["id"])
    else:
        others = [p for p in held(state, LONG) if p["sleeve"] not in ("FILL", "VALUE_DCA")]
        if any(p["market"] == m for p in others):
            why = "ALREADY_HELD"
        else:
            want = min(equity(state, LONG) * order["slot_frac"], C.compute_alt_liquidity_cap_krw(m, order.get("value_krw")))
            yield_fill(state, ev, m, want, marks or {}, day, at)
            if len(tactical(state)) >= C.LONG_SLOTS:
                why = "SLOTS_FULL"
            elif any(p["market"] == m for p in tactical(state)):
                why = "ALREADY_HELD"
            else:
                size = UL.compute_long_order_size(m, order["slot_frac"], equity(state, LONG), state["accounts"][LONG]["cash"], order.get("value_krw"))
                if size <= 0:
                    why = "NO_CASH"
                else:
                    open_position(state, ev, LONG, sl, m, price, size, day, at, order["signal_day"], order["research"], limit=order["limit"], pid=order["id"])
    if why:
        ev.append({"type": "SKIPPED", "id": order["id"], "reason": why})
    return why


def expire_orders(state, ev, day):
    for o in [o for o in state["orders"] if o["valid_day"] <= day]:
        ev.append({"type": "EXPIRED", "id": o["id"], "reason": "지정가 미도달"})
    state["orders"] = [o for o in state["orders"] if o["valid_day"] > day]


def fill_event(state, ev, btc_60m, alt_returns, alt_values, prices, at, blocked=()):
    """Directive 3.1-5: the 60-minute BTC crash (AG `evaluate_fill_event`); a market buy at the live price. Returns AG's answer (trigger, reason)."""
    core = {p["market"] for p in held(state, LONG) if p["sleeve"] in ("BULL", "VALUE_DCA")}
    alts = {m: r for m, r in alt_returns.items() if m not in core and m not in blocked and prices.get(m)}
    r = UL.evaluate_fill_event(btc_60m, alts, equity(state, LONG), tactical(state), at, alt_values)
    day = int(at) // 86400
    for o in r["orders"]:
        size = min(o["size_krw"], state["accounts"][LONG]["cash"])
        if size < C.MIN_ORDER_KRW:
            r["reason"] = "NO_CASH"
            continue
        px = prices[o["market"]]
        open_position(state, ev, LONG, "FILL", o["market"], px, size, day, at, day, o["research_snapshot"], limit=px * (1.0 + C.FILL_TARGET_PCT))
    return r


def fill_exits(state, ev, highs, prices, at):
    """FILL: the resting +3 % sale (the highest price since the buy, minute candles that START after it) or the market sale after 24 hours."""
    for p in held(state, LONG, ("FILL",)):
        target = p["entry"] * (1.0 + C.FILL_TARGET_PCT)
        hi = highs.get(p["id"])
        if hi and hi >= target:
            close_position(state, ev, p, target, int(at) // 86400, at, "TP")
        elif at - p["entry_at"] >= C.FILL_HOLD_HOURS * 3600 and prices.get(p["market"]):
            close_position(state, ev, p, prices[p["market"]] * (1.0 - C.FILL_SLIP_PCT), int(at) // 86400, at, "TIME_24H")


def retry_open_exits(state, ev, spot, perp, at):
    """An exit flagged for an open whose price could not be read is sold at the first price that can."""
    for p in [p for p in state["positions"] if p.get("exit_next_open")]:
        px = (perp if p["perp"] else spot).get(p["market"])
        if px:
            close_position(state, ev, p, px, int(at) // 86400, at, p["exit_reason"])


# ------------------------------------------------------------------ the daily run
def _rows_of(pos, krw, perp):
    return (perp if pos["perp"] else krw).get(pos["market"]) or []


def _decide(pos, rows, dk, btc_up50):
    """(action, reason, price). HOLD when the bar is missing; NO_DATA after more than NO_DATA_DAYS days without one."""
    idx = C.find_day_index(rows, dk)
    if idx is None:
        past = [r for r in rows if r[0] < dk]
        last = past[-1][0] if past else pos["entry_day"] - 1
        if dk - max(last, pos["entry_day"] - 1) > NO_DATA_DAYS:
            return "EXIT_CLOSE", "NO_DATA", (past[-1][4] if past else pos["entry"])
        return "HOLD", "BAR_MISSING", None
    view = dict(pos, days_held=dk - pos["entry_day"] + 1, entry_price=pos["entry"], leverage=pos["lev"], exit_next_open=False)
    sl = pos["sleeve"]
    if sl in CORE_SHORTS:
        view["hold_days"] = {"LOW20": C.LOW20_HOLD_DAYS, "BLEED": C.BLEED_HOLD_DAYS, "REJ": C.REJ_HOLD_DAYS}[sl]
        d = US.evaluate_short_exit(view, rows, idx)
    elif sl == "PERP_FLUSH":
        d = US.evaluate_perp_flush_exit(view, rows, idx)
    elif sl == "BEAR_CORE_TOP4":
        d = US.evaluate_bear_core_exit_or_pyramid(view, rows, idx)
    else:
        d = UL.evaluate_daily_exit(view, rows, idx, btc_up50=btc_up50)
        if "updated_max_gain_frac" in d:
            pos["max_gain_frac"] = d["updated_max_gain_frac"]
            pos["ma_window"] = d["ma_window"]
    pos["mark"] = rows[idx][4]
    return d["action"], d["reason"], d["fill_price"]


def run_day(state, dk, krw, perp, opens, perp_opens, market_entries=True, limit_entries=True, blocked=(), marks=None, funding=None, at=None, placed_at=None, strangers=()):
    """strangers: markets whose perpetual is not the same thing as the spot coin (no new perpetual entry). krw / perp: {market: ascending (day, o, h, l, c, volume, value_krw)}; opens / perp_opens: {market: the price of the open of dk + 1}; funding(market, t_in, t_out) -> percent a short receives.
    Returns (events, day log)."""
    ev, skipped = [], []
    day1 = dk + 1
    at = int(at or day1 * 86400)
    marks = dict(opens if marks is None else marks)
    rates = sorted(opens[m] / p for m, p in (perp_opens or {}).items() if p and opens.get(m))
    if len(rates) >= 3:
        state["usdkrw"] = round(rates[len(rates) // 2], 2)   # median of won price / USDT price over the same coins at the same open
    acc = state["accounts"]
    # 1. arrivals
    for t in [t for t in state["in_transit"] if t["arrive_day"] <= day1]:
        acc[t["to"]]["cash"] += t["net"]
        ev.append({"type": "ARRIVE", "day": t["day"], "at": at})
    state["in_transit"] = [t for t in state["in_transit"] if t["arrive_day"] > day1]
    regime = UA.evaluate_macro_regime(krw.get("KRW-BTC"), dk)
    # 2. the closed bar
    flagged, pyramid = {}, []
    for p in list(state["positions"]):
        if p["entry_day"] > dk or p["sleeve"] == "FILL":
            continue
        if p["perp"] and funding:
            f = funding(p["market"], p["funding_from"], day1 * 86400)
            if f is not None:
                p["funding"] += f
                p["funding_from"] = day1 * 86400
        if p.get("exit_next_open"):
            flagged[p["id"]] = p["exit_reason"]
            continue
        if p["sleeve"] == "VALUE_DCA":
            i = C.find_day_index(_rows_of(p, krw, perp), dk)
            if i is not None:
                p["mark"] = krw[p["market"]][i][4]
            continue
        action, reason, px = _decide(p, _rows_of(p, krw, perp), dk, regime["up50"] if regime else None)
        if action in ("EXIT_CLOSE", "LIQUIDATE"):
            close_position(state, ev, p, px, dk, day1 * 86400, reason)
        elif action == "FLAG_NEXT_OPEN":
            flagged[p["id"]] = reason
        elif action == "PYRAMID_NEXT_OPEN":
            pyramid.append(p["id"])
    # 3. month end
    if month_of(dk) != month_of(day1):
        for name in (LONG, SHORT):
            a = acc[name]
            pnl = a["month_pnl"]
            a["cash"], a["vault"], moved = UA.apply_month_end_savings(a["cash"], a["vault"], pnl)
            a["month_pnl"] = 0.0
            ev.append({"type": "MONTH", "key": month_of(dk) + "/" + name, "pnl": pnl, "moved": moved, "vault": a["vault"], "base": equity(state, name)})
    log = {"day": dk, "strangers": sorted(strangers), "regime": regime, "flagged": len(flagged), "skipped": skipped, "transfer": None, "bull": None, "orders": 0, "signals": {}}
    plan = short = pflush = core = dca = None
    if regime is not None:
        plan = UL.generate_daily_plan(krw, dk, held(state, LONG), state["last_bull_rebal_day"])
        elig = set(perp) - set(strangers)
        short = US.generate_daily_short_signals(krw, dk, elig)
        pflush = US.generate_perp_flush_orders(krw, dk, elig)
        core = US.generate_bear_core_top4_plan(krw, dk, total_equity(state), held(state, SHORT, ("BEAR_CORE_TOP4",)), elig)
        dca = UL.evaluate_value_dca_vault(krw, dk, total_equity(state), equity(state, LONG), acc[LONG]["cash"],
                                          [dict(p, mark_value_krw=value(p)) for p in held(state, LONG, ("VALUE_DCA",))], state["last_dca_month"], month_of(dk))
        for name, what in (("BEAR_CORE_TOP4", core), ("VALUE_DCA", dca)):
            if what["action"] == "EXIT_ALL_NEXT_OPEN":
                for p in state["positions"]:
                    if p["sleeve"] == name:
                        flagged.setdefault(p["id"], what["reason"])
        log["breadth"] = plan["breadth"]
        log["signals"] = {"bull": plan["bull_target_weights"], "limit": [(o["sleeve"], o["market"]) for o in plan["limit_orders"]], "rel": [o["market"] for o in plan["rel_orders"]],
                          "short": [(s["sleeve"], s["market"]) for s in short["signals"]], "perp_flush": [o["market"] for o in pflush["orders"]], "bear_core": core["action"], "value_dca": dca["action"]}
    targets = plan["bull_target_weights"] if plan else None
    if targets is not None:
        for p in held(state, LONG, ("BULL",)):
            if p["market"] not in targets:
                flagged.setdefault(p["id"], "BULL_REGIME_EXIT" if not targets else "BULL_REBALANCE_OUT")
    # 5. exits at the open
    for p in list(state["positions"]):
        if p["id"] in flagged:
            px = (perp_opens if p["perp"] else opens).get(p["market"])
            if px:
                close_position(state, ev, p, px, day1, at, flagged[p["id"]])
            else:
                p["exit_next_open"], p["exit_reason"] = True, flagged[p["id"]]
                skipped.append([p["sleeve"], p["market"], "EXIT_PRICE_MISSING"])
    if regime is None:
        state["last_day"] = dk
        return ev, log
    state["regime"] = {k: regime[k] for k in ("day", "regime", "full_bear", "macro_bull", "up20", "up50", "up200", "btc_close", "btc_ma20", "btc_ma50", "btc_ma200", "btc_rsi14", "btc_d14_pct", "target_long_weight")}
    # 6. idle cash between the exchanges (only on a day whose open is really now: a missed day moves no money)
    if market_entries:
        t = UA.plan_idle_cash_reallocation(equity(state, LONG), acc[LONG]["cash"], equity(state, SHORT), acc[SHORT]["cash"], regime["target_long_weight"], current_day=dk, last_transfer_day=state["last_transfer_day"])
        log["transfer"] = t["reason"]
        if t["direction"] != "NONE":
            src, dst = (SHORT, LONG) if t["direction"] == "SHORT_TO_LONG" else (LONG, SHORT)
            acc[src]["cash"] -= t["gross_amount_krw"]
            state["transfer_fees"] += t["fee_krw"]
            state["last_transfer_day"] = dk
            row = {"day": dk, "from": src, "to": dst, "gross": t["gross_amount_krw"], "fee": t["fee_krw"], "net": t["net_amount_krw"], "arrive_day": day1 + 1}
            state["in_transit"].append(row)
            ev.append(dict(row, type="TRANSFER", at=at, current=t["current_long_weight"], target=t["target_long_weight"]))
    # 7. entries
    if market_entries:
        _bull(state, ev, plan, targets, opens, marks, dk, at, flagged, blocked, skipped)
        if targets is not None:
            state["last_bull_rebal_day"] = dk
            log["bull"] = sorted(targets)
        _rel(state, ev, plan["rel_orders"], opens, marks, dk, at, blocked, skipped)
        _dca(state, ev, dca, opens, dk, at, skipped)
        _core(state, ev, core, pyramid, perp_opens, dk, at, blocked, skipped)
        _shorts(state, ev, short["signals"], perp_opens, dk, at, blocked, skipped)
    if limit_entries:
        log["orders"] = _place(state, ev, plan["limit_orders"], pflush["orders"], perp, dk, int(placed_at or at), blocked, skipped)
    if not market_entries:
        skipped.append(["ALL", "", "시가 진입 시각(09:00부터 2시간)을 지나 시장가 진입 안 함"])
    state["last_day"] = dk
    return ev, log


def _bull(state, ev, plan, targets, opens, marks, dk, at, flagged, blocked, skipped):
    if not targets:
        return
    eq = equity(state, LONG)
    mine = {p["market"]: p for p in held(state, LONG, ("BULL",))}
    values = {m: o for m, o in ((m, (plan["bull_research"].get(m) or {}).get("value_krw")) for m in targets)}
    gone = {e["market"] for e in ev if e["type"] == "EXIT" and e["sleeve"] == "BULL"}
    for m, w in targets.items():                                            # first the sales, then the buys
        p = mine.get(m)
        if p and opens.get(m) and value(p, opens[m]) > eq * w * BULL_BAND:
            close_position(state, ev, p, opens[m], dk + 1, at, "BULL_TRIM", frac=1.0 - eq * w / value(p, opens[m]))
    for m, w in targets.items():
        p, px = mine.get(m), opens.get(m)
        if m in gone or (p and p["id"] in flagged):
            skipped.append(["BULL", m, "같은 시가에 청산한 종목"])
            continue
        if m in blocked:
            skipped.append(["BULL", m, "거래지원 종료 경고"])
            continue
        if not px:
            skipped.append(["BULL", m, "시가 없음"])
            continue
        have = value(p, px) if p else 0.0
        if p and have * BULL_BAND >= eq * w:
            continue
        want = min(eq * w, C.compute_alt_liquidity_cap_krw(m, values[m])) - have
        if want < C.MIN_ORDER_KRW:
            continue
        for f in [f for f in held(state, LONG, ("FILL",)) if f["market"] == m]:
            if marks.get(m):
                close_position(state, ev, f, marks[m], dk + 1, at, "YIELD")
        if any(t["market"] == m for t in tactical(state)):
            skipped.append(["BULL", m, "다른 규칙으로 이미 보유"])
            continue
        while state["accounts"][LONG]["cash"] < want - 1 and held(state, LONG, ("FILL",)):
            n = len(state["positions"])
            yield_fill(state, ev, m, want, marks, dk + 1, at)
            if len(state["positions"]) == n:
                break
        size = min(want, state["accounts"][LONG]["cash"])
        if size < C.MIN_ORDER_KRW:
            skipped.append(["BULL", m, "현금 부족"])
        elif p:
            add_to(state, ev, p, px, size, at)
        else:
            open_position(state, ev, LONG, "BULL", m, px, size, dk + 1, at, dk, plan["bull_research"].get(m))


def _rel(state, ev, orders, opens, marks, dk, at, blocked, skipped):
    for o in orders:
        m, px = o["market"], opens.get(o["market"])
        others = [p for p in held(state, LONG) if p["sleeve"] not in ("FILL", "VALUE_DCA")]
        why = "거래지원 종료 경고" if m in blocked else "시가 없음" if not px else "이미 보유" if any(p["market"] == m for p in others) else None
        if why is None:
            want = min(equity(state, LONG) * o["slot_frac"], C.compute_alt_liquidity_cap_krw(m, o["value_krw"]))
            yield_fill(state, ev, m, want, marks, dk + 1, at)
            if len(tactical(state)) >= C.LONG_SLOTS or any(p["market"] == m for p in tactical(state)):
                why = "자리 없음"
            else:
                size = UL.compute_long_order_size(m, o["slot_frac"], equity(state, LONG), state["accounts"][LONG]["cash"], o["value_krw"])
                if size > 0:
                    open_position(state, ev, LONG, "REL", m, px, size, dk + 1, at, dk, o["research_snapshot"])
                else:
                    why = "현금 부족"
        if why:
            skipped.append(["REL", m, why])


def _dca(state, ev, dca, opens, dk, at, skipped):
    bought = False
    for o in dca["orders"]:
        px = opens.get(o["market"])
        size = min(o["size_krw"], state["accounts"][LONG]["cash"])
        if not px or size < C.MIN_ORDER_KRW:
            skipped.append(["VALUE_DCA", o["market"], "시가 없음" if not px else "현금 부족"])
            continue
        open_position(state, ev, LONG, "VALUE_DCA", o["market"], px, size, dk + 1, at, dk, o["research_snapshot"])
        bought = True
    if bought:
        state["last_dca_month"] = month_of(dk)


def _core(state, ev, core, pyramid, perp_opens, dk, at, blocked, skipped):
    for pid in pyramid:
        p = next((p for p in state["positions"] if p["id"] == pid), None)
        if p is None or p["market"] in blocked or not perp_opens.get(p["market"]):
            continue
        size = US.compute_bear_core_margin_size(p["market"], p["init_margin_frac"], equity(state, SHORT), state["accounts"][SHORT]["cash"], p["lev"])
        if size > 0:
            add_to(state, ev, p, perp_opens[p["market"]], size, at, tranche=2)
    for o in core["orders"]:
        m, px = o["market"], perp_opens.get(o["market"])
        why = "거래지원 종료 경고" if m in blocked else "선물 시세 없음" if not px else "이미 보유" if any(p["market"] == m for p in held(state, SHORT)) else None
        if why is None:
            size = US.compute_bear_core_margin_size(m, o["init_margin_frac"], equity(state, SHORT), state["accounts"][SHORT]["cash"], o["leverage"], o["value_krw"])
            if size > 0:
                open_position(state, ev, SHORT, "BEAR_CORE_TOP4", m, px, size, dk + 1, at, dk, o["research_snapshot"], side=SHORT, lev=o["leverage"], init_margin_frac=o["init_margin_frac"])
            else:
                why = "현금 부족"
        if why:
            skipped.append(["BEAR_CORE_TOP4", m, why])


def _shorts(state, ev, signals, perp_opens, dk, at, blocked, skipped):
    for s in signals:
        m, px = s["market"], perp_opens.get(s["market"])
        why = ("거래지원 종료 경고" if m in blocked else "선물 시세 없음" if not px else "이미 보유" if any(p["market"] == m for p in held(state, SHORT))
               else "자리 없음" if len(held(state, SHORT, CORE_SHORTS)) >= C.SHORT_SLOTS else None)
        if why is None:
            size = US.compute_short_order_size(s["size_scale"], equity(state, SHORT), state["accounts"][SHORT]["cash"], m, s["value_krw"])
            if size > 0:
                open_position(state, ev, SHORT, s["sleeve"], m, px, size, dk + 1, at, dk, s["research_snapshot"], side=SHORT, lev=C.SHORT_LEVERAGE)
            else:
                why = "현금 부족"
        if why:
            skipped.append([s["sleeve"], m, why])


def _place(state, ev, spot_orders, perp_orders, perp, dk, placed_at, blocked, skipped):
    """Resting limits for the day dk + 1. PERP_FLUSH rests on the perpetual: 8 % under the close of the contract itself."""
    n = 0
    for o in list(spot_orders) + list(perp_orders):
        m, is_perp = o["market"], o["sleeve"] == "PERP_FLUSH"
        mine = held(state, SHORT) if is_perp else [p for p in held(state, LONG) if p["sleeve"] not in ("FILL", "VALUE_DCA")]
        limit, through = o["limit_price"], o["fill_through_price"]
        why = "거래지원 종료 경고" if m in blocked else "이미 보유" if any(p["market"] == m for p in mine) else None
        if why is None and is_perp:
            i = C.find_day_index(perp.get(m) or [], dk)
            if i is None:
                why = "선물 시세 없음"
            else:
                limit = perp[m][i][4] * (1.0 - C.PERP_FLUSH_LIMIT_BELOW)
                through = limit * (1.0 - C.LIMIT_THROUGH_BUFFER)
        if why:
            skipped.append([o["sleeve"], m, why])
            continue
        row = {"id": state["next_id"], "acct": SHORT if is_perp else LONG, "sleeve": o["sleeve"], "market": m, "perp": is_perp, "signal_day": dk, "valid_day": dk + 1, "limit": limit, "through": through,
               "slot_frac": o["slot_frac"], "value_krw": o["value_krw"], "placed_at": placed_at, "checked_to": placed_at, "research": o["research_snapshot"]}
        state["next_id"] += 1
        state["orders"].append(row)
        ev.append(dict(row, type="ORDER"))
        n += 1
    return n
