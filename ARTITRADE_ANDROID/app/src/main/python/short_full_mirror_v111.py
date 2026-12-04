"""1.1.1 (#235, owner 2026-12-04): the EXACT mirror of the long exit process for the virtual short - the real long exit function run on a reflected price path.

Idea: a short at entry E earns (E - P) / E. A long at the same entry on the reflected price P' = 2E - P earns (P' - E) / E = the same number. So feeding the reflected price into the UNCHANGED
long exit function (`new_legacy_1118_policy.exit_signal`: partial TP1 30 %, +1 % protection after the first sale, TP2 35 %, first-target floor / trailing after the second, return to entry,
hard stop, holding expiry; for MA also the lookback-low close stop) gives, step by step, the short that does everything the long does with the direction turned round:
  long profit-sell  (price above entry)  <->  short profit-sell (price below entry)
  long loss-sell    (price below entry)  <->  short loss-sell   (price above entry)
No exit rule is re-implemented here; the leg only (a) turns real prices into policy prices, (b) applies the sales the function asks for, (c) fills them (limit levels at their level, everything
else at the trigger level or worse, with half the spread against the position), (d) adds the costs. The long leg of the same engine (`short=False`) uses the identical code on the plain price path, so
"long, real process" and "short, full mirror" are an exact pair.

Pure functions on plain dicts (JSON-safe, kept inside the shadow's state file). No network, no order.
"""
from __future__ import annotations

import datetime as dt

import new_legacy_1118_policy as pol

VERSION = "SHORT_FULL_MIRROR_V111"
UTC = dt.timezone.utc
TAKER = 0.055
MAKER = 0.02
MIN_FRACTION = 1e-9
FLOOR = 1e-6                                   # a reflected price can not be <= 0 (a rise of 100 % wipes the short out): clamp, the hard stop acts long before

TARGET_REASONS = ("NL1118_TP1", "NL1118_TP2")


def reflect(price, entry):
    return max(2.0 * entry - price, entry * FLOOR)


def init_leg(kind, frame, entry, short, ref_low, ref_high, lookback_distance, deadline_ms, swap=False):
    """A new leg. `entry` is the leg's own fill price (long: above the base by half a spread, short: below it).
    `lookback_distance` = base - lowest low of the last 50 completed frame bars (MA only; None / <= 0 = the stop is ignored, as the rule says)."""
    t = pol.targets(entry, frame, kind, ref_low, ref_high)
    state = {"kind": kind, "market": "coin", "frame": frame, "entry": entry, "stop": t["stop"], "first": t["first"], "second": t["second"], "trail": t["trail"],
             "qty0": 1.0, "qty": 1.0, "stage": 0, "stage1_filled": 0.0, "stage2_filled": 0.0,
             "deadline": dt.datetime.fromtimestamp(deadline_ms / 1000.0, UTC).isoformat()}
    if kind == "ma" and lookback_distance is not None and lookback_distance > 0:
        state.update(nl1120=True, nl1120_stop_price=entry - lookback_distance, nl1120_stop_confirmed=False)
    return {"pol": state, "E": entry, "short": bool(short), "swap": bool(swap), "rem": 1.0, "gross": 0.0, "fees": TAKER, "open": True, "bk": None, "bk_close": None,
            "reasons": [], "funding_pct": 0.0, "events": 0}


SWAP_MAKER = ("NL1118_REFERENCE_HARD_STOP", "NL1118_HARD_STOP_15PCT")      # role swap: the long's stops are the short's take profits (limit orders)
SWAP_RISING = ("NL1118_TP1", "NL1118_TP2")                                  # role swap: the long's targets are the short's stop-outs (price rising)


def _adverse(fp, entry, short, half):
    """Policy-space fill price after the half spread that works against the position (taker exits)."""
    if short:
        actual = (2.0 * entry - fp) * (1.0 + half)
        return reflect(actual, entry)
    return fp * (1.0 - half)


def _level(reason, p):
    entry = p["entry"]
    if reason == "NL1118_TP1":
        return p["first"]
    if reason == "NL1118_TP2":
        return p["second"]
    if reason in ("NL1118_REFERENCE_HARD_STOP",):
        return p["stop"]
    if reason == "NL1118_HARD_STOP_15PCT":
        return entry * 0.85
    if reason == "NL1118_PRE_FIRST_RETURN_TO_ENTRY":
        return entry
    if reason == "NL1118_AFTER_FIRST_PLUS_1_STOP":
        return entry * 1.01
    if reason == "NL1118_AFTER_SECOND_FIRST_FLOOR":
        return p["first"]
    if reason == "NL1118_AFTER_SECOND_TRAIL":
        return float(p.get("peak_after_second") or entry) * (1.0 - float(p["trail"]))
    if reason == "NL1120_LOOKBACK_LOW_CLOSE_STOP":
        return float(p.get("nl1120_stop_price") or entry)
    return None                                                              # holding expiry / unknown: the observed price itself


def step(leg, bar, half, frame_seconds):
    """Advance one 1-minute candle (ms, o, h, l, c, v; REAL prices). Returns the sales made: [{reason, frac, price (policy space, after spread), maker}].
    The candle's prices are visited adverse first: open, the worst, the best, close (a stop is counted before a target, like the simple legs)."""
    if not leg["open"]:
        return []
    ms, o, h, l, c, _v = bar
    p, entry, short = leg["pol"], leg["E"], leg["short"]
    swap = bool(leg.get("swap"))
    bucket = ms // (frame_seconds * 1000)
    if leg["bk"] is None:
        leg["bk"] = bucket
    elif bucket > leg["bk"]:                                                 # a completed frame bar: the lookback-low CLOSE stop (MA) is judged on its close only
        if p.get("nl1120") is True and leg["bk_close"] is not None:
            closed = reflect(leg["bk_close"], entry) if (short and not swap) else leg["bk_close"]
            if closed < float(p["nl1120_stop_price"]):
                p["nl1120_stop_confirmed"] = True
        leg["bk"] = bucket
    leg["bk_close"] = c
    if swap:
        seq = [o, h, l, c]                                                    # the short is hurt by the high: worst first
    elif short:
        seq = [reflect(o, entry), reflect(h, entry), reflect(l, entry), reflect(c, entry)]
    else:
        seq = [o, l, h, c]
    now = dt.datetime.fromtimestamp((ms + 60000) / 1000.0, UTC)
    sales = []
    for price in seq:
        for _ in range(8):
            sig = pol.exit_signal(p, price, now)
            if sig is None:
                break
            reason, frac = sig
            take = min(float(p["qty"]), float(p["qty"]) * float(frac))
            if take <= MIN_FRACTION:
                break
            level = _level(reason, p)
            po = o if (swap or not short) else reflect(o, entry)                 # the candle's OPEN in the leg's own price space: a gap decides the fill, never the candle's extreme
            if swap:
                # the long's process on the REAL price path, booked as a short: its targets are stop-outs (price rising), its stops are take profits (price falling)
                maker = reason in SWAP_MAKER
                if level is None:
                    fill = c * (1.0 + half)
                elif reason in SWAP_RISING:
                    fill = max(level, po) * (1.0 + half)
                elif maker:
                    fill = min(level, po)
                else:
                    fill = min(level, po) * (1.0 + half)
            else:
                maker = reason in TARGET_REASONS
                if level is None:
                    fill = _adverse(reflect(c, entry) if short else c, entry, short, half)
                elif maker:
                    fill = max(level, po)
                else:
                    fill = _adverse(min(level, po), entry, short, half)
            p["qty"] = float(p["qty"]) - take
            leg["rem"] = max(0.0, leg["rem"] - take)
            if reason == "NL1118_TP1":
                p["stage"] = 1
                p["stage1_filled"] = float(p.get("stage1_filled", 0.0)) + take
            elif reason == "NL1118_TP2":
                p["stage"] = 2
                p["stage2_filled"] = float(p.get("stage2_filled", 0.0)) + take
            gross_i = take * ((entry - fill) / entry if swap else (fill / entry - 1.0)) * 100.0
            fee_i = take * (MAKER if maker else TAKER)
            leg["gross"] += gross_i
            leg["fees"] += fee_i
            leg["reasons"].append(reason.replace("NL1118_", "").replace("NL1120_", ""))
            leg["events"] += 1
            sales.append({"reason": reason, "frac": take, "price": fill, "maker": maker, "gross_pct": gross_i, "fee_pct": fee_i})
            if p["qty"] <= MIN_FRACTION or float(frac) >= 1.0:
                leg["open"] = False
                leg["rem"] = 0.0
                return sales
    return sales


def force_close(leg, price, half, reason="TIME"):
    """Close what is left at `price` (REAL price) - holding gap or the end of the data."""
    if not leg["open"]:
        return None
    p, entry, short = leg["pol"], leg["E"], leg["short"]
    take = float(p["qty"])
    if leg.get("swap"):
        fp = price * (1.0 + half)
        gross_i = take * (entry - fp) / entry * 100.0
    else:
        fp = _adverse(reflect(price, entry) if short else price, entry, short, half)
        gross_i = take * (fp / entry - 1.0) * 100.0
    leg["gross"] += gross_i
    leg["fees"] += take * TAKER
    leg["reasons"].append(reason)
    p["qty"] = 0.0
    leg["rem"] = 0.0
    leg["open"] = False
    leg["events"] += 1
    return {"reason": reason, "frac": take, "price": fp, "maker": False, "gross_pct": gross_i, "fee_pct": take * TAKER}


def net_pct(leg):
    return leg["gross"] - leg["fees"] + leg["funding_pct"]
