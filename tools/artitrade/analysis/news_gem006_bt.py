"""GEM #006 back-test: 27 listed supply-contract events, three experiments, daily bars.
argv: <krx dir> <flow_hist dir> <flow_long dir> <shares.json> <index dir> <all_codes.json> <out.json>

The events (date, code, grade, fair upside %) are GEM's list. Disclosure check on OPEN DART (2026-12-22): 25 of 27 match date and amount;
086390 was disclosed on 12-21, not 12-18 (unknown at T0: excluded); 187870 was disclosed on 04-10, a week before the listed date (kept as listed).
Where the order leaves a rule open, the reading used here is written next to it. Daily bars only: stop before target, no target on the fill day.
"""
import json
import pathlib
import sys

import numpy as np

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import news_five_axis_bt as B      # noqa: E402  (data loading, account simulation, old fixed-ratio rules)
P, G = B.P, B.G

EVENTS = """20251222 267260 A 15|20260116 097230 B 14|20260204 089030 B 15|20260227 005960 B 12|20260310 277880 B 15|20260312 028260 A 12|20260331 322000 A 18
20260409 042660 A 13|20260417 187870 B 14|20260504 077500 A 16|20260519 323280 B 16|20260604 122640 A 18|20260605 375500 B 12|20260701 025950 B 15
20260702 089790 A 20|20260713 052860 A 18|20260724 307950 A 15|20260821 034020 A 15|20260825 159010 A 20|20260908 003070 B 12|20260923 064350 A 14
20261002 189330 B 16|20261120 053610 B 15|20261209 025560 B 16|20261210 042660 A 14|20261210 117730 B 15|20261218 086390 S 20"""
EVENTS = [(d, c, g, float(u)) for d, c, g, u in (x.split() for x in EVENTS.replace("\n", "|").split("|"))]
BAND = {"S": (-2.0, 0.0), "A": (-3.5, -1.5), "B": (-6.0, -2.5)}
NOT_KNOWN_AT_T0 = {("20261218", "086390")}
SLIP, FEE, TAX = B.SLIP, B.FEE, B.TAX


def index_of(data, d, c):
    return data.index.get(c, {}).get(d)


def liquid(data, code, i):
    rows = data.bars[code]
    value = rows[i][4] * rows[i][5]
    return value >= 3e10 or value >= 2.0 * sum(r[4] * r[5] for r in rows[i - 20:i]) / 20


def plan(data, code, i, grade, upside, pick="highest", cap="clamp", rr_filter=True):
    """Entry, stop and first target known at the close of T0."""
    bars = data.bars[code][max(0, i - 159):i + 1]
    _, o, _, low0, c, _ = bars[-1]
    a = P.atr(bars)
    zones = P.core_zones(bars, a, P.anchor_candle(bars))
    closes = [r[4] for r in bars]
    cands = [(min(z["zone_high"], c), z["zone_low"], "core_zone") for z in zones if z["center"] <= c]
    flow = P.flow_average(bars, data.flows.get(code))[0]
    for name, px in (("anchor_mid", (o + c) / 2), ("anchor_open", o), ("supply_avg", flow), ("ma20", sum(closes[-20:]) / 20), ("ma5", sum(closes[-5:]) / 5)):
        if px:
            cands.append((px, px, name))
    lo, hi = (c * (1 + x / 100) for x in BAND[grade])
    inside = [x for x in cands if lo <= x[0] <= hi]
    if inside:                                                      # open point: the highest (first to fill) candidate inside the band
        price, support, name = (max if pick == "highest" else min)(inside, key=lambda x: x[0])
    else:
        price = min((o + c) / 2, c - 0.5 * a)
        support, name = price, "fallback"
    limit = G.round_down_to_tick(price)
    stop = min(min(support, low0, o) - 0.5 * a, limit - 1.5 * a)
    capped = stop < limit * 0.90
    stop = G.round_down_to_tick(max(stop, limit * 0.90))            # open point: the 10 % cap wins over the 1.5xATR floor
    above = [z["zone_low"] for z in zones if z["zone_low"] > limit]
    target = limit + 2 * a
    if above:
        target = max(target, min(above) * 0.985)
    target = G.round_down_to_tick(min(limit * (1 + upside / 100), target))
    rr = (target - limit) / (limit - stop) if limit > stop else 0
    why = "RR_BELOW_1_5" if rr_filter and rr < 1.5 else "CAP_CONFLICT" if cap == "reject" and capped else ""
    return {"limit": limit, "stop": stop, "target": target, "atr": a, "rr": rr, "from": name, "capped": capped, "reject": why, "upside": upside, "has_resistance": bool(above)}


def trade(data, code, i, pl):
    rows = data.bars[code]
    limit, stop, a = pl["limit"], pl["stop"], pl["atr"]
    fill_i = None
    for d in range(i + 1, min(i + 6, len(rows))):
        o, low = rows[d][1], rows[d][3]
        if o < limit or low < limit:
            fill_i, entry = d, (o if o < limit else limit)
            break
    if fill_i is None:
        return None
    if entry - stop < 1.0 * a:                                      # open point: reset to 1.5xATR under the real fill, 10 % cap
        stop = G.round_down_to_tick(max(entry - 1.5 * a, entry * 0.90))
    above = pl["target"]
    target = min(entry * (1 + pl["upside"] / 100), above if above > entry else entry + 2 * a)
    legs, hit1, peak = [], False, rows[fill_i][2]
    for d in range(fill_i, len(rows)):
        day, o, h, low, c, v = rows[d]
        later = d > fill_i
        if not hit1 and low <= stop:
            legs.append((day, (min(o, stop) if later else min(entry, stop)) * (1 - SLIP), "REST", "STOP"))
            break
        if hit1:
            line = max(entry, peak - 1.5 * a)
            if low <= line:
                legs.append((day, min(o, line) * (1 - SLIP), "REST", "BREAKEVEN" if line <= entry else "TRAIL"))
                break
        elif later and h > target:
            legs.append((day, max(o, target), "HALF", "TP1"))
            hit1 = True
        peak = max(peak, h)
        if later:
            why = ""
            avg20 = sum(r[5] for r in rows[d - 20:d]) / 20
            wick = (h - max(o, c)) / (h - low) if h > low else 0
            rsi = P.rsi([r[4] for r in rows[d - 25:d + 1]], 20)
            if c / entry - 1 >= 0.10 and wick >= 0.5 and v >= 1.5 * avg20 and rsi is not None and rsi >= 70:
                why = "CLIMAX"
            elif hit1 and c < sum(r[4] for r in rows[d - 4:d + 1]) / 5:
                why = "BELOW_MA5"
            elif d - fill_i >= 3 and max(r[2] for r in rows[d - 2:d + 1]) <= max(r[2] for r in rows[fill_i:d - 2]) and v < 0.5 * sum(r[5] for r in rows[d - 5:d]) / 5:
                why = "DEAD_MOMENTUM"                               # open point: 3 days without a new high and today's volume under half the 5-day average
            elif d - fill_i >= 7:
                why = "TIME"
            if why:
                legs.append((day, c * (1 - SLIP), "REST", why))
                break
    else:
        legs.append((rows[-1][0], rows[-1][4], "REST", "OPEN_AT_END"))
    return finish(code, rows, fill_i, entry, legs)


def open_trade(data, code, i, stop_pct=None, hold=7):
    """Buy the T+1 open, sell the close seven trading days later; optionally with a fixed stop."""
    rows = data.bars[code]
    if i + 1 >= len(rows):
        return None
    f = i + 1
    entry, legs = rows[f][1], []
    for d in range(f, len(rows)):
        day, o, _, low, c, _ = rows[d]
        if stop_pct and low <= entry * (1 - stop_pct):
            legs.append((day, min(o, entry * (1 - stop_pct)) * (1 - SLIP), "REST", "STOP"))
            break
        if d - f >= hold:
            legs.append((day, c * (1 - SLIP), "REST", "TIME"))
            break
    else:
        legs.append((rows[-1][0], rows[-1][4], "REST", "OPEN_AT_END"))
    return finish(code, rows, f, entry, legs)


def finish(code, rows, fill_i, entry, legs):
    got, left = 0.0, 1.0
    for _, px, what, _ in legs:
        part = 0.5 if what == "HALF" else left
        got += part * px * (1 - FEE - TAX)
        left -= part
    return {"code": code, "fill_day": rows[fill_i][0], "fill": entry, "legs": legs, "net_pct": (got / (entry * (1 + FEE)) - 1) * 100, "reason": legs[-1][3], "recovered": False}


def summary(data, rows, end):
    """rows: [(event, trade or None, reject reason)] -> per-trade and account figures."""
    trades = [t for _, t, _ in rows if t]
    xs = [t["net_pct"] for t in trades]
    wins, losses = [x for x in xs if x > 0], [-x for x in xs if x <= 0]
    out = {"events": len(rows), "rejected": sum(1 for r in rows if r[2]), "not_filled": sum(1 for r in rows if not r[1] and not r[2]), "trades": len(xs)}
    if xs:
        out.update(win_pct=round(100 * len(wins) / len(xs), 1), avg_pct=round(float(np.mean(xs)), 2), median_pct=round(float(np.median(xs)), 2),
                   se_pct=round(float(np.std(xs, ddof=1) / len(xs) ** 0.5), 2) if len(xs) > 1 else None,
                   payoff=round(float(np.mean(wins) / np.mean(losses)), 2) if wins and losses else None,
                   avg_without_best=round(float(np.mean(sorted(xs)[:-1])), 2) if len(xs) > 1 else None)
        won_400k = sum(int(400_000 // t["fill"]) == 0 for t in trades)
        out["price_above_one_slot"] = won_400k
        pf = B.portfolio(data, sorted(trades, key=lambda t: t["fill_day"]), "20251222", end)
        out["account"] = {k: pf[k] for k in ("trades", "win_pct", "net_won", "return_pct", "mdd_pct", "quarters")}
    return out


def main(argv):
    data = B.Data(*argv[1:5])
    idx = {m: json.loads((pathlib.Path(argv[5]) / f"idx_{m}.json").read_text()) for m in ("KOSPI", "KOSDAQ")}
    market = json.loads(pathlib.Path(argv[6]).read_text())
    end = data.days[-1]
    usable, excluded = [], []
    for d, c, g, up in EVENTS:
        i = index_of(data, d, c)
        if i is None:
            excluded.append((d, c, "NO_BAR"))
        elif (d, c) in NOT_KNOWN_AT_T0:
            excluded.append((d, c, "DISCLOSED_AFTER_T0"))
        elif data.bars[c][i][4] / data.bars[c][i - 1][4] - 1 > 0.20:
            excluded.append((d, c, "T0_UP_OVER_20PCT"))
        else:
            usable.append((d, c, g, up, i))

    def exp1(**kw):
        rows = []
        for d, c, g, up, i in usable:
            pl = plan(data, c, i, g, up, **kw)
            rows.append(((d, c, i, pl), None if pl["reject"] else trade(data, c, i, pl), pl["reject"]))
        return rows

    def legacy(d, c, i):
        t = B.trade(data, c, i, B.plan_a(data, c, i), "A")
        return t

    runs = {
        "EXP1_spec": exp1(),
        "EXP2_t1_open_7d": [((d, c, i, None), open_trade(data, c, i), "") for d, c, _, _, i in usable],
        "EXP3_legacy_orders_minus5": [((d, c, i, None), legacy(d, c, i), "") for d, c, _, _, i in usable],
        "EXP3b_t1_open_minus5_7d": [((d, c, i, None), open_trade(data, c, i, 0.05), "") for d, c, _, _, i in usable],
        "var_no_rr_filter": exp1(rr_filter=False),
        "var_lowest_support": exp1(pick="lowest"),
        "var_lowest_support_no_rr": exp1(pick="lowest", rr_filter=False),
        "var_reject_cap_conflict": exp1(cap="reject"),
    }
    out = {"excluded": excluded, "usable": len(usable), "results": {}}
    for name, rows in runs.items():
        out["results"][name] = {"all": summary(data, rows, end), "liquid": summary(data, [r for r in rows if liquid(data, r[0][1], r[0][2])], end)}

    detail = []
    for (d, c, i, pl), t, why in runs["EXP1_spec"]:
        t2 = open_trade(data, c, i)
        t3 = legacy(d, c, i)
        ix = idx[market.get(c, "KOSDAQ")]
        excess = None
        if t2 and t2["reason"] == "TIME":
            a, b = t2["fill_day"], t2["legs"][-1][0]
            prev = data.bars[c][i][0]
            if prev in ix and b in ix:
                excess = round((data.bars[c][data.index[c][b]][4] / t2["fill"] - 1) * 100 - (ix[b] / ix[prev] - 1) * 100, 2)
        detail.append({"day": d, "code": c, "liquid": liquid(data, c, i), "close": data.bars[c][i][4], "limit": pl["limit"], "stop": pl["stop"], "target": pl["target"],
                       "rr": round(pl["rr"], 2), "from": pl["from"], "capped": pl["capped"], "reject": why, "resistance": pl["has_resistance"],
                       "exp1": t and [round(t["net_pct"], 2), t["reason"], t["fill_day"]], "exp2": t2 and [round(t2["net_pct"], 2), t2["reason"]], "exp3": t3 and [round(t3["net_pct"], 2), t3["reason"]],
                       "exp2_excess_pct": excess})
    out["detail"] = detail
    pathlib.Path(argv[7]).write_text(json.dumps(out, ensure_ascii=False, indent=1, default=float), encoding="utf-8")
    for name, r in out["results"].items():
        for part, x in r.items():
            acc = x.get("account") or {}
            print(f"{name:28s} {part:6s} ev={x['events']} rej={x['rejected']} nofill={x['not_filled']} n={x['trades']} win={x.get('win_pct')} avg={x.get('avg_pct')} med={x.get('median_pct')} "
                  f"se={x.get('se_pct')} exbest={x.get('avg_without_best')} payoff={x.get('payoff')} | acct n={acc.get('trades')} net={acc.get('net_won')} ret={acc.get('return_pct')} mdd={acc.get('mdd_pct')} big={x.get('price_above_one_slot')}")
    print("excluded", excluded)


if __name__ == "__main__":
    main(sys.argv)
