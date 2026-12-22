"""Which chart features at the close of T0 separate (a) quick winners, (b) stopped-out-then-rebounded and (c) stopped-out-and-kept-falling trades?

Rules of the 12-22 one-year directive (news_1y_orders_bt), whole position sold at the target; every disclosure of 2023-2026 (KIND list) plus GEM's own list.
argv: <krx dir> <contracts.json> <out.json>. Features use bars up to T0 only. Chosen on 2023-2024, checked on 2025-2026 (AUC on the same side of 0.5 in both).
"""
import json
import pathlib
import sys

import numpy as np

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import news_1y_orders_bt as O       # noqa: E402
import news_exit_entry_study as S   # noqa: E402
P, G = O.P, O.G
FEE, TAX = O.FEE, O.TAX


class Mini:
    def __init__(self, krx, codes):
        self.bars, self.index, self.flows = {}, {}, {}
        for c in codes:
            f = pathlib.Path(krx) / f"{c}.json"
            if f.exists():
                rows = [tuple(r) for r in json.loads(f.read_text()) if r[1] and r[2] and r[3] and r[4] and r[5]]
                if len(rows) > 170:
                    self.bars[c], self.index[c] = rows, {r[0]: k for k, r in enumerate(rows)}
        self.days = [r[0] for r in self.bars["005930"]]

    def broken(self, code, a, b):
        rows = self.bars[code]
        return any(abs(rows[i][4] / rows[i - 1][4] - 1) > 0.31 for i in range(max(1, a), min(len(rows), b + 1)))


def features(rows, i, pl, grade):
    d, o, h, low, c, v = rows[i]
    a, prev = pl["atr"], rows[i - 1][4]
    rng = (h - low) or 1.0
    avg_v = sum(r[5] for r in rows[i - 20:i]) / 20
    hi120 = max(r[2] for r in rows[i - 119:i + 1])
    lo120 = min(r[3] for r in rows[i - 119:i + 1])
    ma20 = sum(r[4] for r in rows[i - 19:i + 1]) / 20
    ma60 = sum(r[4] for r in rows[i - 59:i + 1]) / 60
    bars = rows[max(0, i - 159):i + 1]
    zones = P.core_zones(bars, a, P.anchor_candle(bars))
    limit, stop, target = pl["limit"], pl["stop"], pl["target"]
    under = [z for z in zones if z["zone_high"] <= limit + 0.25 * a]
    on = [z for z in zones if z["zone_low"] - 0.25 * a <= limit <= z["zone_high"] + 0.25 * a]
    above = [z["zone_low"] for z in zones if z["zone_low"] > limit]
    return {
        "atr_pct": a / c * 100, "t0_ret_pct": (c / prev - 1) * 100, "t0_body_pct": (c - o) / o * 100, "t0_upper_wick": (h - max(o, c)) / rng,
        "t0_lower_wick": (min(o, c) - low) / rng, "t0_close_pos": (c - low) / rng, "t0_range_atr": rng / a, "vol_ratio": v / avg_v,
        "value_100m": c * v / 1e8, "ret20_pct": (c / rows[i - 20][4] - 1) * 100, "ret5_pct": (c / rows[i - 5][4] - 1) * 100,
        "pos120": (c - lo120) / ((hi120 - lo120) or 1.0), "off_high120_pct": (c / hi120 - 1) * 100, "above_ma20_pct": (c / ma20 - 1) * 100, "above_ma60_pct": (c / ma60 - 1) * 100,
        "limit_depth_pct": (limit / c - 1) * 100, "stop_dist_atr": (limit - stop) / a, "stop_dist_pct": (limit - stop) / limit * 100,
        "limit_in_core_zone": 1.0 if on else 0.0, "zone_score": max([z["score"] for z in on], default=0),
        "support_gap_atr": min([(limit - z["zone_high"]) / a for z in under], default=9.0), "resistance_gap_atr": min([(z - limit) / a for z in above], default=9.0),
        "target_atr": (target - limit) / a, "n_zones_under": float(len([z for z in zones if z["center"] < limit])),
    }


def outcome(rows, t):
    j = next(k for k, r in enumerate(rows) if r[0] == t["exit_day"])
    f = next(k for k, r in enumerate(rows) if r[0] == t["fill_day"])
    after = rows[j + 1:j + 8]
    net = (t["exit"] * (1 - FEE - TAX) / (t["fill"] * (1 + FEE)) - 1) * 100
    first3 = rows[f:f + 3]
    out = {"net": net, "days": j - f, "why": t["why"], "held": t["held"], "mfe3": (max(r[2] for r in first3) / t["fill"] - 1) * 100, "mae3": (min(r[3] for r in first3) / t["fill"] - 1) * 100}
    if len(after) == 7 and not t["held"]:
        out["after_high_pct"] = (max(r[2] for r in after) / t["exit"] - 1) * 100
        out["after_high_vs_buy_pct"] = (max(r[2] for r in after) / t["fill"] - 1) * 100
        out["after_low_pct"] = (min(r[3] for r in after) / t["exit"] - 1) * 100
        out["after_close_pct"] = (after[-1][4] / t["exit"] - 1) * 100
    d, o, h, low, c, v = rows[j]                                    # the candle of the exit day
    out.update(x_close_vs_stop=(c / t["stop"] - 1) * 100, x_gap=float(o <= t["stop"]), x_lower_wick=(min(o, c) - low) / ((h - low) or 1.0),
               x_vol_ratio=v / (sum(r[5] for r in rows[j - 20:j]) / 20), x_range_pct=(h / low - 1) * 100, x_ret_pct=(c / rows[j - 1][4] - 1) * 100)
    if t["why"] == "TARGET" and out["days"] <= 3:
        out["cls"] = "FAST"
    elif t["why"] == "STOP" and "after_high_pct" in out:
        out["cls"] = "WHIP" if out["after_high_vs_buy_pct"] > 0 else "FALL" if out["after_high_pct"] <= 2 else "BOUNCE_BELOW_BUY"
    else:
        out["cls"] = "OTHER"
    return out


def auc(x, y):
    x, y = np.asarray(x, float), np.asarray(y, float)
    if len(x) < 8 or len(y) < 8:
        return None
    return float(((x[:, None] > y[None, :]).mean() + 0.5 * (x[:, None] == y[None, :]).mean()))


def main(argv):
    seen = set()
    for month in json.loads(pathlib.Path(argv[2]).read_text(encoding="utf-8")).values():
        for stamp, short, name, _, market in month["rows"]:
            if "공급계약" in name and "정정" not in name and "해지" not in name:
                seen.add((stamp[:10].replace("-", ""), short + "0"))
    listed = [(f"2025{d[4:]}" if False else d, c, g) for d, c, g in O.DATED]
    codes = {c for _, c in seen} | {c for _, c, _ in listed} | {"005930"}
    data = Mini(argv[1], codes)
    rows_out = []
    for source, events in (("kind", [(d, c, "A") for d, c in sorted(seen)]), ("gem", listed)):
        for day, code, grade in events:
            rows = data.bars.get(code)
            if not rows:
                continue
            i = next((k for k, r in enumerate(rows) if r[0] >= day), None)
            if i is None or i < 160 or i + 1 >= len(rows) or rows[i][4] / rows[i - 1][4] - 1 > 0.20 or data.broken(code, i - 120, i + 10):
                continue
            pl = O.plan(data, code, i, grade)
            t = O.trade(data, code, i, pl)
            if not t:
                continue
            rec = {"src": source, "day": rows[i][0], "code": code, "skip_rule": bool(pl["skip"])}
            rec.update(features(rows, i, pl, grade))
            rec.update(outcome(rows, t))
            rows_out.append(rec)
    pathlib.Path(argv[3]).write_text(json.dumps(rows_out, ensure_ascii=False, default=float), encoding="utf-8")
    pop = [r for r in rows_out if r["src"] == "kind"]
    names = [k for k in pop[0] if k not in ("src", "day", "code", "skip_rule", "net", "days", "why", "held", "mfe3", "mae3", "cls") and not k.startswith("after")]
    print("trades", len(pop), {k: sum(r["cls"] == k for r in pop) for k in ("FAST", "WHIP", "FALL", "BOUNCE_BELOW_BUY", "OTHER")})
    for k in ("FAST", "WHIP", "FALL", "BOUNCE_BELOW_BUY", "OTHER"):
        g = [r for r in pop if r["cls"] == k]
        if g:
            print(f"{k:17s} n={len(g)} avg_net={np.mean([r['net'] for r in g]):.2f} days={np.mean([r['days'] for r in g]):.1f} mfe3={np.mean([r['mfe3'] for r in g]):.1f} mae3={np.mean([r['mae3'] for r in g]):.1f}")
    def split(period):
        a, b = ("20230101", "20241231") if period == 0 else ("20250101", "20261231")
        return [r for r in pop if a <= r["day"] <= b]
    print("\nfeature | FASTvsSTOP auc(23-24, 25-26) | WHIPvsFALL auc(23-24, 25-26) | medians FAST/WHIP/FALL")
    for f in names:
        cells = []
        for pos, neg in ((("FAST",), ("WHIP", "FALL", "BOUNCE_BELOW_BUY")), (("WHIP",), ("FALL",))):
            cells.append([auc([r[f] for r in split(p) if r["cls"] in pos], [r[f] for r in split(p) if r["cls"] in neg]) for p in (0, 1)])
        med = [np.median([r[f] for r in pop if r["cls"] == k]) if any(r["cls"] == k for r in pop) else None for k in ("FAST", "WHIP", "FALL")]
        fmt = lambda c: "  -  " if c is None else f"{c:.2f}"
        both = lambda c: c[0] is not None and c[1] is not None and ((c[0] - .5) * (c[1] - .5) > 0) and min(abs(c[0] - .5), abs(c[1] - .5)) >= 0.06
        star = "*" if both(cells[0]) else " ", "*" if both(cells[1]) else " "
        print(f"{f:20s} {star[0]} {fmt(cells[0][0])} {fmt(cells[0][1])} | {star[1]} {fmt(cells[1][0])} {fmt(cells[1][1])} | " + " / ".join("-" if m is None else f"{m:.2f}" for m in med))
    print("\nGEM list trades:")
    for r in rows_out:
        if r["src"] == "gem":
            print(r["day"], r["code"], r["cls"], round(r["net"], 1), r["why"], {k: round(r[k], 2) for k in ("atr_pct", "t0_ret_pct", "t0_upper_wick", "vol_ratio", "pos120", "above_ma20_pct", "limit_in_core_zone", "support_gap_atr", "resistance_gap_atr", "stop_dist_pct")})


if __name__ == "__main__":
    main(sys.argv)
