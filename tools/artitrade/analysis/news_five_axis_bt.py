"""GEM #001 back-test of the five-axis news price plan on daily bars. argv: <krx dir> <flow_hist dir> <flow_long dir> <shares.json> <out.json>

Signal (stand-in for a news event, known at the close of day E): traded value >= 50 billion won and >= 3x its 20-day average, close >= +5 %, up candle.
A resting buy limit is valid E+1 .. E+5 and fills only when the low goes THROUGH it. Exits are judged on daily bars, stop before target.
  A  old style: limit / target / stop as fixed ratios (medians of GEM's 19 listed orders), 3 % trail, leader break -4 % (leader = proxy, see below)
  B  five-axis plan, no leader break, 1.5xATR trail after the first target
  C  B plus the close-based exits: long upper wick + volume + RSI, support zone lost, 5-day average lost
The historical leader of a stock is not recorded anywhere: the proxy is the most traded name (60 days) among those whose daily returns correlate >= 0.5.
Axis 1 (catalyst grade, score, fair upside) is GEM's input and does not exist for the past: B and C run without it.
Data limits: split-adjusted prices, only shares listed today (survivorship bias), flows only for names that were among the most traded.
"""
import collections
import json
import math
import pathlib
import sys

import numpy as np

ROOT = pathlib.Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "ARTITRADE_ANDROID" / "app" / "src" / "main" / "python"))
import news_five_axis_pricer as P  # noqa: E402
import news_risk_guard as G        # noqa: E402

SEED, SLOTS, SLIP, ENTRY_DAYS, HOLD_DAYS = 2_000_000, 5, 0.003, 5, 7
FEE, TAX = G.FEE_RATE, G.SELL_TAX_RATE
# GEM order #007 lists: (date, code, prev close, limit, target, stop)
GEM19 = [("20240122", "042700", 57700, 58500, 68500, 55700), ("20240126", "000270", 93000, 93900, 115000, 89700), ("20240202", "105560", 61300, 61000, 68900, 58200),
         ("20240205", "042700", 59400, 60300, 78500, 57300), ("20240223", "196170", 105000, 115000, 147000, 109500), ("20240223", "042700", 76400, 77500, 88200, 73800),
         ("20240318", "161580", 16070, 16310, 19600, 15490), ("20240325", "000250", 85500, 94000, 117500, 89500), ("20240326", "089030", 31000, 31200, 34450, 29650),
         ("20240326", "033100", 33250, 33500, 39200, 31850), ("20261001", "000490", 7440, 7550, 8490, 7170), ("20261006", "347700", 24600, 24950, 28200, 23700),
         ("20261006", "100790", 17900, 18170, 20550, 17260), ("20261110", "007660", 63300, 64200, 72500, 61000), ("20261112", "007660", 82000, 83200, 94000, 79000),
         ("20261126", "272210", 47250, 47800, 53800, 45500), ("20261127", "336260", 22400, 22600, 25400, 21500), ("20261130", "263860", 40950, 41500, 47000, 39400),
         ("20261130", "007660", 68400, 69500, 78500, 66000)]
A_LIMIT = float(np.median([x[3] / x[2] for x in GEM19]))
A_TARGET = float(np.median([x[4] / x[3] for x in GEM19]))
A_STOP = float(np.median([x[5] / x[3] for x in GEM19]))


class Data:
    def __init__(self, krx, hist, long, shares):
        self.bars, self.index = {}, {}
        for p in pathlib.Path(krx).glob("*.json"):
            rows = [tuple(r) for r in json.loads(p.read_text()) if r[1] and r[2] and r[3] and r[4] and r[5]]
            if len(rows) > 130:
                self.bars[p.stem] = rows
                self.index[p.stem] = {r[0]: i for i, r in enumerate(rows)}
        self.flows = {}
        for folder in (hist, long):
            for p in pathlib.Path(folder).glob("*.json"):
                j = json.loads(p.read_text())
                if j:
                    self.flows.setdefault(p.stem, {}).update({d: v[1] + v[2] for d, v in j.items()})
        self.shares = json.loads(pathlib.Path(shares).read_text())
        self.days = [r[0] for r in self.bars["005930"]]
        self.day_i = {d: i for i, d in enumerate(self.days)}
        self.codes = sorted(self.bars)
        n, m = len(self.codes), len(self.days)
        self.val = np.zeros((n, m))
        close = np.full((n, m), np.nan)
        for k, c in enumerate(self.codes):
            for r in self.bars[c]:
                j = self.day_i.get(r[0])
                if j is not None:
                    self.val[k, j], close[k, j] = r[4] * r[5], r[4]
        with np.errstate(invalid="ignore", divide="ignore"):
            ret = close[:, 1:] / close[:, :-1] - 1
        ret[~np.isfinite(ret) | (np.abs(ret) > 0.31)] = 0.0
        self.ret = np.concatenate([np.zeros((n, 1)), ret], axis=1)
        self.code_i = {c: k for k, c in enumerate(self.codes)}

    def broken(self, code, a, b):
        """A jump beyond the daily limit inside [a, b]: an unadjusted event, the window is not used."""
        rows = self.bars[code]
        return any(abs(rows[i][4] / rows[i - 1][4] - 1) > 0.31 for i in range(max(1, a), min(len(rows), b + 1)))

    def signals(self, start, end, min_value=5e10, ratio=3.0, jump=1.05):
        out = []
        for c in self.codes:
            rows = self.bars[c]
            value = [r[4] * r[5] for r in rows]
            run = sum(value[100:120])
            for i in range(120, len(rows)):
                d, o, _, _, cl, _ = rows[i]
                if start <= d <= end and value[i] >= min_value and value[i] >= ratio * run / 20 and cl >= rows[i - 1][4] * jump and cl > o and cl >= 1000 and not self.broken(c, i - 120, i):
                    out.append((d, c, i, value[i]))
                run += value[i] - value[i - 20]
        return sorted(out, key=lambda s: (s[0], -s[3]))

    def leader(self, code, day):
        t = self.day_i.get(day)
        if t is None or t < 60:
            return None
        k = self.code_i[code]
        avg = self.val[:, t - 59:t + 1].mean(axis=1)
        cand = np.where(avg > avg[k])[0]
        if not len(cand):
            return None
        cand = cand[np.argsort(-avg[cand])][:400]
        w = self.ret[:, t - 59:t + 1]
        me = w[k] - w[k].mean()
        others = w[cand] - w[cand].mean(axis=1, keepdims=True)
        den = np.sqrt((others ** 2).sum(axis=1) * (me ** 2).sum())
        with np.errstate(invalid="ignore", divide="ignore"):
            corr = (others @ me) / den
        hit = np.where(corr >= 0.5)[0]
        return self.codes[cand[hit[0]]] if len(hit) else None


def plan_a(data, code, i):
    close = data.bars[code][i][4]
    limit = G.round_down_to_tick(close * A_LIMIT)
    return {"status": "OK", "limit_price": limit, "stop_loss_price": G.round_down_to_tick(limit * A_STOP), "tp1_price": G.round_down_to_tick(limit * A_TARGET),
            "atr_14": P.atr(data.bars[code][max(0, i - 20):i + 1]), "support_zone": None}


def plan_b(data, code, i, cfg=P.CFG):
    return P.price_plan(data.bars[code][max(0, i - 159):i + 1], data.flows.get(code), None, require_catalyst=False, cfg=cfg)


def trade(data, code, i, plan, variant, leader=None, hold=HOLD_DAYS):
    """One order from signal bar i -> None (never filled) or {fill_i, fill, legs[(date, price, 'HALF'|'REST', reason)], net_pct, ...}."""
    rows = data.bars[code]
    limit, stop, target, a = plan["limit_price"], plan["stop_loss_price"], plan["tp1_price"], plan.get("atr_14") or 0
    fill_i = None
    for d in range(i + 1, min(i + 1 + ENTRY_DAYS, len(rows))):
        _, o, h, low, _, _ = rows[d]
        if d == i + 1 and o >= rows[i][4] * 1.20:
            return None
        if low < limit:
            fill_i, entry = d, (o if o < limit else limit)
            break
        if h > target:
            return None
    if fill_i is None or data.broken(code, fill_i, fill_i + hold + 1):
        return None
    zone = plan.get("support_zone")
    legs, hit1, peak, above5, lead_peak = [], False, entry, False, 0.0
    lead_i = data.index.get(leader, {}) if leader else {}
    for d in range(fill_i, len(rows)):
        day, o, h, low, c, v = rows[d]
        if not hit1 and low <= stop:
            px = (min(o, stop) if d > fill_i else min(entry, stop)) * (1 - SLIP)
            legs.append((day, px, "REST", "STOP"))
            break
        sold = False
        if d > fill_i:
            if not hit1:
                if h > target:
                    legs.append((day, max(o, target), "HALF", "TP1"))
                    hit1, peak, sold = True, max(o, target), True
            else:
                line = max(entry, peak * 0.97 if variant == "A" else peak - 1.5 * a)
                if low <= line:
                    legs.append((day, min(o, line) * (1 - SLIP), "REST", "BREAKEVEN" if line <= entry else "TRAIL"))
                    break
                peak = max(peak, h)
        j = lead_i.get(day)
        if j is not None:
            lead = data.bars[leader][j]
            lead_peak = max(lead_peak, lead[4] if d == fill_i else lead[2])
            if variant == "A" and d > fill_i and not sold and lead[4] <= lead_peak * 0.96:
                legs.append((day, c * (1 - SLIP), "REST", "LEADER_BREAK"))
                break
        ma5 = sum(r[4] for r in rows[d - 4:d + 1]) / 5
        if variant == "C" and d > fill_i and not sold:
            avg_v = sum(r[5] for r in rows[d - 20:d]) / 20
            wick = (h - max(o, c)) / (h - low) if h > low else 0
            r20 = P.rsi([r[4] for r in rows[d - 25:d + 1]], 20)
            why = ("PEAK_WICK" if wick >= 0.5 and v >= 1.5 * avg_v and r20 is not None and r20 >= 70 else
                   "ZONE_LOST" if zone and c < zone["zone_low"] else "MA5_LOST" if above5 and c < ma5 else "")
            if why:
                legs.append((day, c * (1 - SLIP), "REST", why))
                break
        above5 = above5 or c > ma5
        if d - fill_i >= hold:
            legs.append((day, c, "REST", "TIME"))
            break
    else:
        legs.append((rows[-1][0], rows[-1][4], "REST", "OPEN_AT_END"))
    cost = entry * (1 + FEE)
    got, left = 0.0, 1.0
    for _, px, what, _ in legs:
        part = 0.5 if what == "HALF" else left
        got += part * px * (1 - FEE - TAX)
        left -= part
    after = rows[data.index[code][legs[-1][0]] + 1: data.index[code][legs[-1][0]] + 11]
    return {"code": code, "fill_day": rows[fill_i][0], "fill": entry, "legs": legs, "net_pct": (got / cost - 1) * 100, "reason": legs[-1][3],
            "recovered": legs[-1][3] == "STOP" and any(r[2] > entry for r in after)}


def portfolio(data, trades, start, end):
    """2,000,000 won, 5 slots of equity/5, whole shares, compounding; daily marked equity."""
    by_day = collections.defaultdict(list)
    for t in trades:
        by_day[t["fill_day"]].append(t)
    cash, held, curve, taken = float(SEED), [], [], []
    last_leg = max([t["legs"][-1][0] for t in trades] + [end])
    for day in [d for d in data.days if start <= d <= last_leg]:
        equity = cash + sum(h["qty"] * h["mark"] for h in held)
        for t in by_day.get(day, []):
            if len(held) >= SLOTS or any(h["t"]["code"] == t["code"] for h in held):
                continue
            qty = int(min(equity / SLOTS, cash) // (t["fill"] * (1 + FEE)))
            if qty < 1:
                continue
            cost = qty * t["fill"] * (1 + FEE)
            cash -= cost
            held.append({"t": t, "qty": qty, "all": qty, "mark": t["fill"], "cost": cost, "got": 0.0})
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
                taken.append(h["got"] - h["cost"])
                continue
            j = data.index[h["t"]["code"]].get(day)
            if j is not None:
                h["mark"] = data.bars[h["t"]["code"]][j][4]
        curve.append((day, cash + sum(h["qty"] * h["mark"] for h in held)))
    peak, mdd = SEED, 0.0
    for _, e in curve:
        peak = max(peak, e)
        mdd = min(mdd, e / peak - 1)
    quarters, prev = {}, SEED
    for n, (day, e) in enumerate(curve):
        q = f"{day[:4]}Q{(int(day[4:6]) - 1) // 3 + 1}"
        nxt = curve[n + 1][0] if n + 1 < len(curve) else ""
        if not nxt or f"{nxt[:4]}Q{(int(nxt[4:6]) - 1) // 3 + 1}" != q:
            quarters[q] = round((e / prev - 1) * 100, 1)
            prev = e
    final = curve[-1][1] if curve else SEED
    wins, losses = [x for x in taken if x > 0], [-x for x in taken if x <= 0]
    return {"trades": len(taken), "win_pct": round(100 * len(wins) / len(taken), 1) if taken else 0,
            "payoff": round((sum(wins) / len(wins)) / (sum(losses) / len(losses)), 2) if wins and losses else 0,
            "net_won": int(round(final - SEED)), "return_pct": round((final / SEED - 1) * 100, 1), "mdd_pct": round(mdd * 100, 1), "quarters": quarters}


def per_trade(trades):
    if not trades:
        return {"n": 0}
    xs = [t["net_pct"] for t in trades]
    stops = [t for t in trades if t["reason"] == "STOP"]
    return {"n": len(xs), "avg_pct": round(float(np.mean(xs)), 3), "win_pct": round(100 * sum(x > 0 for x in xs) / len(xs), 1),
            "se_pct": round(float(np.std(xs) / math.sqrt(len(xs))), 3), "stopped": len(stops), "stopped_then_recovered": sum(t["recovered"] for t in stops),
            "reasons": dict(collections.Counter(t["reason"] for t in trades))}


def run(data, start, end, variants=("A", "B", "C"), cfg=P.CFG, hold=HOLD_DAYS, min_value=5e10):
    sig = data.signals(start, end, min_value=min_value)
    plans = {(c, i): plan_b(data, c, i, cfg) for _, c, i, _ in sig}
    leaders = {(c, i): data.leader(c, d) for d, c, i, _ in sig} if "A" in variants else {}
    refused = collections.Counter(r for p in plans.values() if p["status"] != "OK" for r in p["reasons"])
    out = {"signals": len(sig), "plan_ok": sum(p["status"] == "OK" for p in plans.values()), "refused": dict(refused)}
    for v in variants:
        trades, same_names, big, small = [], [], [], []
        for _, c, i, _ in sig:
            plan = plan_a(data, c, i) if v == "A" else plans[(c, i)]
            if plan["status"] != "OK":
                continue
            t = trade(data, c, i, plan, v, leaders.get((c, i)) if v == "A" else None, hold)
            if not t:
                continue
            trades.append(t)
            (big if data.shares.get(c, 0) * data.bars[c][i][4] >= 5e12 else small).append(t)
            if v == "A" and plans[(c, i)]["status"] == "OK":
                same_names.append(t)
        out[v] = {"portfolio": portfolio(data, trades, start, end), "per_trade": per_trade(trades), "large_cap": per_trade(big), "small_cap": per_trade(small)}
        if v == "A":
            out["A_on_B_signals"] = per_trade(same_names)
            out["A_no_leader_break"] = per_trade([t for t in (trade(data, c, i, plan_a(data, c, i), v, None, hold) for _, c, i, _ in sig) if t])
    return out


def samples(data):
    out = {}
    for c in ("018260", "053800", "005380", "281820"):
        i = len(data.bars[c]) - 1
        p = plan_b(data, c, i)
        out[c] = {"as_of": data.bars[c][i][0], **{k: p.get(k) for k in ("status", "reasons", "prev_close", "atr_14", "foreign_inst_avg_price", "vwap", "anchor_candle", "core_zones",
                                                                           "limit_price", "stop_loss_price", "tp1_price", "rr", "limit_price_basis", "stop_loss_basis", "tp1_price_basis")}}
    return out


def gem19(data):
    out = []
    for day, c, prev, limit, target, stop in GEM19:
        idx = data.index.get(c, {})
        days = [d for d in idx if d < day]
        if not days:
            out.append({"day": day, "code": c, "error": "NO_DATA"})
            continue
        i = idx[max(days)]
        close = data.bars[c][i][4]
        scale = close / prev                            # GEM's prices are unadjusted; the files are split-adjusted
        gem = {"limit_price": limit * scale, "stop_loss_price": stop * scale, "tp1_price": target * scale, "atr_14": P.atr(data.bars[c][max(0, i - 20):i + 1]), "support_zone": None}
        mine = plan_b(data, c, i)
        tg = trade(data, c, i, gem, "A")
        tb = trade(data, c, i, mine, "B") if mine["status"] == "OK" else None
        out.append({"day": day, "code": c, "scale": round(scale, 3), "gem_net_pct": None if not tg else round(tg["net_pct"], 2), "gem_exit": None if not tg else tg["reason"],
                    "five_status": mine["status"], "five_reasons": mine["reasons"], "five": [mine.get("limit_price"), mine.get("stop_loss_price"), mine.get("tp1_price")],
                    "five_net_pct": None if not tb else round(tb["net_pct"], 2), "five_exit": None if not tb else tb["reason"]})
    return out


def main(argv):
    data = Data(*argv[1:5])
    last = data.days[-1]
    res = {"last_day": last, "a_ratios": [round(A_LIMIT, 4), round(A_TARGET, 4), round(A_STOP, 4)]}
    res["last_year"] = run(data, "20251219", last)
    print("last year done", flush=True)
    res["years"] = {str(y): run(data, f"{y}0101", f"{y}1231") for y in range(2019, 2026)}
    print("years done", flush=True)
    res["sensitivity_last_year_B"] = {}
    for name, kw in (("stop_1atr", {"cfg": dict(P.CFG, stop_atr=1.0)}), ("hold_15d", {"hold": 15}), ("value_100bn", {"min_value": 1e11}),
                     ("rr_2", {"cfg": dict(P.CFG, min_rr=2.0)}), ("confluence_1", {"cfg": dict(P.CFG, min_confluence=1)}), ("zone_score_4", {"cfg": dict(P.CFG, min_score=4)})):
        r = run(data, "20251219", last, variants=("B",), **kw)
        res["sensitivity_last_year_B"][name] = {"plan_ok": r["plan_ok"], **r["B"]["portfolio"], "avg_pct": r["B"]["per_trade"].get("avg_pct")}
    res["samples"] = samples(data)
    res["gem19"] = gem19(data)
    pathlib.Path(argv[5]).write_text(json.dumps(res, ensure_ascii=False, indent=1, default=float), encoding="utf-8")
    print("DONE", flush=True)


if __name__ == "__main__":
    main(sys.argv)
