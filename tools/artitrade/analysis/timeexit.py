"""Owner hypothesis (2026-12-11): good coins reach the first target within 1-2 days, the rest exit at break-even or lose big.
Q1 time to the first target, Q2 final result of those that did not make it in 48 h, Q3 conditional survival,
Q4 counterfactual time exit at T hours (12/24/48/72) at the 1-minute close, fee 0.05 %, slippage 0.1 %.
Samples: coin real fills (MA 30m + MarketTrend) with public 1-minute candles (reuses rulesim's cache).
Usage: ARTITRADE_LEDGER_ROOT=<export> CACHE=<rulesim cache> python3 timeexit.py out.json
"""
import os, sys, json, random, statistics as st
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import coinstops as CS
import rulesim as RS

BINS_T = [("<6h", 0, 6), ("6-12h", 6, 12), ("12-24h", 12, 24), ("24-48h", 24, 48), ("48h+", 48, 1e9)]
BINS_P = [(">=+3%", 3, 1e9), ("0..+3%", 0.0, 3), ("-0.5..0% (break-even)", -0.5, 0.0), ("-3..-0.5%", -3, -0.5), ("-8..-3%", -8, -3), ("<=-8%", -1e9, -8)]


def boot(deltas, n=5000, seed=5):
    r = random.Random(seed); k = len(deltas); s = sorted(sum(deltas[r.randrange(k)] for _ in range(k)) for _ in range(n)); return [round(s[int(.025 * n)]), round(s[int(.975 * n)])]


def main(out):
    P = RS.prep(CS.load())
    for p in P:
        p["mins"] = RS.minutes(p["market"], int(p["t0"]) - 60, int(p["t1"]) + 60)
        fs = next((CS.ts(e["at"]) for e in p["sells"] if p["target"] and float(e["price"]) >= p["target"] * 0.995), None)
        p["t_first_h"] = (fs - p["t0"]) / 3600 if fs else None
        p["hold_h"] = (p["t1"] - p["t0"]) / 3600
        p["pct"] = p["pnl"] / p["invested"] * 100 if p["invested"] else 0.0
    n = len(P); res = dict(n=n, total=round(sum(p["pnl"] for p in P)))
    hit = [p for p in P if p["t_first_h"] is not None]
    cum = 0; q1 = []
    for name, a, b in BINS_T:
        k = sum(a <= p["t_first_h"] < b for p in hit); cum += k
        q1.append(dict(bin=name, n=k, cum_pct=round(cum / len(hit) * 100, 1) if hit else None))
    res["q1"] = dict(reached=len(hit), of=n, bins=q1, median_h=round(st.median(p["t_first_h"] for p in hit), 1) if hit else None,
                     within24=sum(p["t_first_h"] < 24 for p in hit), within48=sum(p["t_first_h"] < 48 for p in hit))
    miss = [p for p in P if p["t_first_h"] is None or p["t_first_h"] >= 48]
    q2 = []
    for name, a, b in BINS_P:
        S = [p for p in miss if a <= p["pct"] < b]
        q2.append(dict(bin=name, n=len(S), pnl=round(sum(p["pnl"] for p in S))))
    res["q2"] = dict(n=len(miss), bins=q2, never_reached=sum(p["t_first_h"] is None for p in miss))
    q3 = []
    for T in (12, 24, 48):
        S = [p for p in P if (p["t_first_h"] is None or p["t_first_h"] >= T) and p["hold_h"] > T]
        later = [p for p in S if p["t_first_h"] is not None]
        q3.append(dict(T=T, still_held=len(S), later_reached=len(later), share=round(len(later) / len(S) * 100, 1) if S else None,
                       mean_pct=round(st.mean(p["pct"] for p in S), 2) if S else None, mean_won=round(st.mean(p["pnl"] for p in S)) if S else None,
                       reached_mean_pct=round(st.mean(p["pct"] for p in later), 2) if later else None, notreached_mean_pct=round(st.mean(p["pct"] for p in S if p not in later), 2) if len(S) > len(later) else None))
    res["q3"] = q3
    order = sorted(range(n), key=lambda i: P[i]["t0"]); rank = {i: k for k, i in enumerate(order)}; half = n // 2
    q4 = []
    for T in (12, 24, 48, 72):
        deltas = [0.0] * n; changed = []
        for i, p in enumerate(P):
            if p["hold_h"] <= T or (p["t_first_h"] is not None and p["t_first_h"] < T):
                continue
            tt = p["t0"] + T * 3600
            px = next((m[3] for m in p["mins"] if m[0] >= tt), None)
            if px is None:
                continue
            d = RS.cf_net(p, p["q0"], px * (1 - RS.SLIP)) - p["pnl"]
            deltas[i] = d; changed.append(i)
        pos = sum(deltas[i] for i in changed if deltas[i] > 0); neg = sum(deltas[i] for i in changed if deltas[i] < 0)
        q4.append(dict(T=T, changed=len(changed), avoided=round(pos), gave_up=round(-neg), net=round(sum(deltas)),
                       first_half=round(sum(deltas[i] for i in range(n) if rank[i] < half)), second_half=round(sum(deltas[i] for i in range(n) if rank[i] >= half)),
                       boot95=boot(deltas), reached_later=sum(1 for i in changed if P[i]["t_first_h"] is not None)))
    res["q4"] = q4
    res["hold_expiry"] = dict(ma_exits=[e["reason"] for p in P for e in p["sells"] if "HOLD_EXPIRY" in e["reason"]].__len__(), note="MA hold expiry 80 h (ledger HOLD_EXPIRY rows), MarketTrend deadline ~100 h (payload.deadline)")
    json.dump(res, open(out, "w"), ensure_ascii=False, indent=1)
    return res


if __name__ == "__main__":
    r = main(sys.argv[1]); print(json.dumps(r, ensure_ascii=False)[:3500])
