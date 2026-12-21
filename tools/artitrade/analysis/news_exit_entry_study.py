"""Which buy / sell changes help the GEM #006 rules? Judged on every supply-contract disclosure 2023-2026, not on the 27 listed events.

argv: <krx dir> <flow_hist dir> <flow_long dir> <shares.json> <index dir> <contracts.json (KIND list)> <out.json>
Base = GEM #006 rules with the owner's change of 12-22: the whole position is sold at the first target. Grade A, upside 15 % for the population
(the grade of a past disclosure is unknown). The candidate changes were fixed before any result was looked at. Choose on 2023-2024, check on 2025-2026.
"""
import json
import pathlib
import sys

import numpy as np

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import news_gem006_bt as E          # noqa: E402
import news_five_axis_bt as B       # noqa: E402
P, G = B.P, B.G
FEE, TAX, SLIP = B.FEE, B.TAX, B.SLIP

BASE = {"full": True, "days": 7, "dead": True, "stop_on": "low", "min_atr": 1.5, "cap": 0.10, "rr": 1.5, "wait": 5, "confirm": False, "filter": "", "band": ""}
CANDIDATES = {
    "half_at_target_old": {"full": False},
    "hold_15d": {"days": 15}, "hold_30d": {"days": 30}, "no_dead_momentum_exit": {"dead": False},
    "stop_on_close": {"stop_on": "close"}, "stop_2atr_cap15": {"min_atr": 2.0, "cap": 0.15},
    "no_rr_filter": {"rr": 0.0}, "buy_after_support_holds": {"confirm": True}, "wait_3d": {"wait": 3}, "deeper_band_B": {"band": "B"},
    "index_above_ma20": {"filter": "index"}, "t0_value_10bn": {"filter": "value"}, "t0_up_day": {"filter": "up"}, "above_ma60": {"filter": "ma60"},
}


def pieces(data, code, i):
    """Everything a plan needs that does not depend on the variant, known at the close of T0."""
    bars = data.bars[code][max(0, i - 159):i + 1]
    _, o, _, low0, c, v = bars[-1]
    a = P.atr(bars)
    zones = P.core_zones(bars, a, P.anchor_candle(bars))
    closes = [r[4] for r in bars]
    cands = [(min(z["zone_high"], c), z["zone_low"]) for z in zones if z["center"] <= c]
    flow = P.flow_average(bars, data.flows.get(code))[0]
    cands += [(px, px) for px in ((o + c) / 2, o, flow, sum(closes[-20:]) / 20, sum(closes[-5:]) / 5) if px]
    return {"a": a, "o": o, "low0": low0, "c": c, "cands": cands, "zones": [z["zone_low"] for z in zones],
            "up": c > bars[-2][4], "ma60": len(closes) >= 60 and c > sum(closes[-60:]) / 60, "value": c * v}


def plan(x, grade, upside, v):
    c, a = x["c"], x["a"]
    lo, hi = (c * (1 + p / 100) for p in E.BAND[v["band"] or grade])
    inside = [q for q in x["cands"] if lo <= q[0] <= hi]
    if inside:
        price, support = max(inside, key=lambda q: q[0])
    else:
        price = min((x["o"] + c) / 2, c - 0.5 * a)
        support = price
    limit = G.round_down_to_tick(price)
    stop = G.round_down_to_tick(max(min(min(support, x["low0"], x["o"]) - 0.5 * a, limit - v["min_atr"] * a), limit * (1 - v["cap"])))
    above = [z for z in x["zones"] if z > limit]
    target = max(limit + 2 * a, min(above) * 0.985) if above else limit + 2 * a
    target = G.round_down_to_tick(min(limit * (1 + upside / 100), target))
    rr = (target - limit) / (limit - stop) if limit > stop else 0
    return {"limit": limit, "stop": stop, "target": target, "atr": a, "rr": rr, "upside": upside}


def trade(data, code, i, pl, v):
    rows = data.bars[code]
    limit, stop, a = pl["limit"], pl["stop"], pl["atr"]
    fill_i = None
    for d in range(i + 1, min(i + 1 + v["wait"], len(rows))):
        o, low, c = rows[d][1], rows[d][3], rows[d][4]
        if o < limit or low < limit:
            if not v["confirm"]:
                fill_i, entry = d, (o if o < limit else limit)
                break
            if c < stop:
                return None
            if c >= limit and d + 1 < len(rows):                    # the support held on the close: buy the next open
                fill_i, entry = d + 1, rows[d + 1][1] * (1 + SLIP)
                if entry <= stop:
                    return None
                break
    if fill_i is None:
        return None
    if entry - stop < 1.0 * a:
        stop = G.round_down_to_tick(max(entry - v["min_atr"] * a, entry * (1 - v["cap"])))
    target = min(entry * (1 + pl["upside"] / 100), pl["target"] if pl["target"] > entry else entry + 2 * a)
    hard = entry * 0.85
    legs, hit1, peak = [], False, rows[fill_i][2]
    for d in range(fill_i, len(rows)):
        day, o, h, low, c, vol = rows[d]
        later = d > fill_i
        line = stop if v["stop_on"] == "low" else hard
        if not hit1 and low <= line:
            legs.append((day, (min(o, line) if later else min(entry, line)) * (1 - SLIP), "REST", "STOP"))
            break
        if not hit1 and v["stop_on"] == "close" and c < stop:
            legs.append((day, c * (1 - SLIP), "REST", "STOP"))
            break
        if hit1:
            trail = max(entry, peak - 1.5 * a)
            if low <= trail:
                legs.append((day, min(o, trail) * (1 - SLIP), "REST", "TRAIL"))
                break
        elif later and h > target:
            if v["full"]:
                legs.append((day, max(o, target), "REST", "TARGET"))
                break
            legs.append((day, max(o, target), "HALF", "TP1"))
            hit1 = True
        peak = max(peak, h)
        if later:
            why = ""
            avg20 = sum(r[5] for r in rows[d - 20:d]) / 20
            wick = (h - max(o, c)) / (h - low) if h > low else 0
            rsi = P.rsi([r[4] for r in rows[d - 25:d + 1]], 20)
            if c / entry - 1 >= 0.10 and wick >= 0.5 and vol >= 1.5 * avg20 and rsi is not None and rsi >= 70:
                why = "CLIMAX"
            elif hit1 and c < sum(r[4] for r in rows[d - 4:d + 1]) / 5:
                why = "BELOW_MA5"
            elif v["dead"] and d - fill_i >= 3 and max(r[2] for r in rows[d - 2:d + 1]) <= max(r[2] for r in rows[fill_i:d - 2]) and vol < 0.5 * sum(r[5] for r in rows[d - 5:d]) / 5:
                why = "DEAD_MOMENTUM"
            elif d - fill_i >= v["days"]:
                why = "TIME"
            if why:
                legs.append((day, c * (1 - SLIP), "REST", why))
                break
    else:
        legs.append((rows[-1][0], rows[-1][4], "REST", "OPEN_AT_END"))
    return E.finish(code, rows, fill_i, entry, legs)


def account(data, trades, start, end, cap, seed=2_000_000):
    """At most `cap` won per stock, 5 stocks at once, whole shares, never more than the cash."""
    by_day = {}
    for t in trades:
        by_day.setdefault(t["fill_day"], []).append(t)
    cash, held, done, peak, mdd = float(seed), [], {}, seed, 0.0
    last = max([t["legs"][-1][0] for t in trades] + [end])
    for day in [d for d in data.days if start <= d <= last]:
        for t in by_day.get(day, []):
            if len(held) >= 5 or any(h["t"]["code"] == t["code"] for h in held):
                continue
            qty = int(min(cap, cash) // (t["fill"] * (1 + FEE)))
            if qty < 1:
                continue
            cash -= qty * t["fill"] * (1 + FEE)
            held.append({"t": t, "qty": qty, "all": qty, "mark": t["fill"], "cost": qty * t["fill"] * (1 + FEE), "got": 0.0})
        for h in list(held):
            for leg_day, px, what, _ in h["t"]["legs"]:
                if leg_day != day:
                    continue
                q = h["all"] // 2 if what == "HALF" else h["qty"]
                money = q * px * (1 - FEE - TAX)
                cash += money
                h["got"] += money
                h["qty"] -= q
            if h["qty"] <= 0:
                held.remove(h)
                done[(h["t"]["code"], h["t"]["fill_day"])] = (h["all"], h["got"] - h["cost"], h["cost"])
                continue
            j = data.index[h["t"]["code"]].get(day)
            if j is not None:
                h["mark"] = data.bars[h["t"]["code"]][j][4]
        eq = cash + sum(h["qty"] * h["mark"] for h in held)
        peak = max(peak, eq)
        mdd = min(mdd, eq / peak - 1)
    final = cash + sum(h["qty"] * h["mark"] for h in held)
    return {"trades": len(done), "net_won": int(round(final - seed)), "mdd_pct": round(mdd * 100, 1)}, done


def main(argv):
    data = B.Data(*argv[1:5])
    idx = {m: json.loads((pathlib.Path(argv[5]) / f"idx_{m}.json").read_text()) for m in ("KOSPI", "KOSDAQ")}
    above_ma = {}
    for m, series in idx.items():
        days = sorted(series)
        for k in range(19, len(days)):
            above_ma[(m, days[k])] = series[days[k]] > sum(series[d] for d in days[k - 19:k + 1]) / 20
    seen = {}
    for month in json.loads(pathlib.Path(argv[6]).read_text(encoding="utf-8")).values():
        for stamp, short, name, _, market in month["rows"]:
            if "공급계약" in name and "정정" not in name and "해지" not in name:
                seen[(stamp[:10].replace("-", ""), short + "0")] = "KOSDAQ" if "코스닥" in market else "KOSPI"
    events = []
    for (day, code), market in sorted(seen.items()):
        if code not in data.bars:
            continue
        rows = data.bars[code]
        i = int(np.searchsorted([r[0] for r in rows], day, side="right")) - 1
        if i < 160 or i + 1 >= len(rows) or rows[i][4] / rows[i - 1][4] - 1 > 0.20 or data.broken(code, i - 120, i + 10):
            continue
        x = pieces(data, code, i)
        if x["a"]:
            x["index"] = above_ma.get((market, rows[i][0]), False)
            events.append((rows[i][0], code, i, x))
    listed = []
    for d, c, g, up in E.EVENTS:
        i = data.index[c].get(d)
        if (d, c) in E.NOT_KNOWN_AT_T0 or data.bars[c][i][4] / data.bars[c][i - 1][4] - 1 > 0.20:
            continue
        x = pieces(data, c, i)
        x["index"] = above_ma.get(("KOSPI" if c in ("267260", "097230", "005960", "028260", "322000", "042660", "077500", "375500", "307950", "034020", "003070", "064350") else "KOSDAQ", d), False)
        listed.append((d, c, i, x, g, up))
    print("events", len(events), "listed", len(listed), flush=True)

    def keep(x, v):
        ok = {"index": x["index"], "value": x["value"] >= 1e10, "up": x["up"], "ma60": x["ma60"]}
        return all(ok[f] for f in v["filter"].split(",") if f)

    def population(v, a, b):
        xs = []
        for day, code, i, x in events:
            if not (a <= day <= b) or not keep(x, v):
                continue
            pl = plan(x, "A", 15.0, v)
            if pl["rr"] < v["rr"]:
                continue
            t = trade(data, code, i, pl, v)
            if t:
                xs.append(t["net_pct"])
        if not xs:
            return {"n": 0}
        return {"n": len(xs), "avg_pct": round(float(np.mean(xs)), 3), "se_pct": round(float(np.std(xs) / len(xs) ** 0.5), 3),
                "win_pct": round(100 * sum(q > 0 for q in xs) / len(xs), 1), "sum_won_600k": int(round(sum(xs) * 6000))}

    def on_list(v):
        out = []
        for d, c, i, x, g, up in listed:
            pl = plan(x, g, up, v)
            if keep(x, v) and pl["rr"] >= v["rr"]:
                t = trade(data, c, i, pl, v)
                if t:
                    out.append((d, t))
        return out

    spans = {"design_2023_2024": ("20230101", "20241231"), "check_2025_2026": ("20250101", "20261231")}
    res = {"events": len(events), "population": {}, "list": {}}

    def study(name, v):
        res["population"][name] = {k: population(v, *s) for k, s in spans.items()}
        ts = [t for _, t in on_list(v)]
        res["list"][name] = {str(cap): account(data, ts, "20251222", data.days[-1], cap)[0] for cap in (400_000, 600_000)}
        p, q = res["population"][name]["design_2023_2024"], res["population"][name]["check_2025_2026"]
        print(f"{name:24s} design n={p.get('n')} avg={p.get('avg_pct')} win={p.get('win_pct')} | check n={q.get('n')} avg={q.get('avg_pct')} win={q.get('win_pct')} | list "
              f"40={res['list'][name]['400000']['net_won']} 60={res['list'][name]['600000']['net_won']} n={res['list'][name]['600000']['trades']}", flush=True)

    study("base_full_at_target", BASE)
    for name, change in CANDIDATES.items():
        study(name, dict(BASE, **change))
    base = res["population"]["base_full_at_target"]["design_2023_2024"]["avg_pct"]
    better = [n for n, c in CANDIDATES.items() if n != "half_at_target_old" and res["population"][n]["design_2023_2024"].get("avg_pct", -99) > base + 0.1]
    combo = dict(BASE)
    for n in better:                                                  # everything that helped on 2023-2024, stacked
        change = dict(CANDIDATES[n])
        if "filter" in change:
            change["filter"] = ",".join(f for f in (combo["filter"], change["filter"]) if f)
        combo.update(change)
    res["combined_of"] = better
    study("combined", combo)

    detail = {}
    for name, v in (("base", BASE), ("combined", combo)):
        ts = on_list(v)
        done = account(data, [t for _, t in ts], "20251222", data.days[-1], 600_000)[1]
        detail[name] = [{"day": d, "code": t["code"], "fill_day": t["fill_day"], "fill": round(t["fill"]), "exit_day": t["legs"][-1][0], "exit": round(t["legs"][-1][1]), "why": t["reason"],
                         "pct": round(t["net_pct"], 2), "qty": done.get((t["code"], t["fill_day"]), (0, 0, 0))[0], "won": int(round(done.get((t["code"], t["fill_day"]), (0, 0, 0))[1]))} for d, t in ts]
    res["detail_600k"] = detail
    res["population_account_2023_2026"] = {}
    for name, v in (("base", BASE), ("combined", combo)):
        trades = []
        for day, code, i, x in events:
            pl = plan(x, "A", 15.0, v)
            if keep(x, v) and pl["rr"] >= v["rr"]:
                t = trade(data, code, i, pl, v)
                if t:
                    trades.append(t)
        res["population_account_2023_2026"][name] = account(data, sorted(trades, key=lambda t: t["fill_day"]), "20230101", data.days[-1], 600_000)[0]
    print("combined_of", better, "account", res["population_account_2023_2026"])
    pathlib.Path(argv[7]).write_text(json.dumps(res, ensure_ascii=False, indent=1, default=float), encoding="utf-8")


if __name__ == "__main__":
    main(sys.argv)
