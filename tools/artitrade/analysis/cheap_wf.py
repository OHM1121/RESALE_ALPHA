"""2026-12-12 (owner free hand: tune / add / drop conditions). Cheap-market buy at the close, exit = trail from the first target. Wider sample (all Upbit KRW markets, daily),
EXPANDING walk-forward: for each test year Y in {2024, 2025, 2026} the rule is chosen ONLY on entries before Y-01-01 and judged on year Y. Pooled out-of-sample result vs the
original untuned rule on the same folds. Rule space: thresholds of the five criteria, K, optional extras (market breadth etc.), exit T1 / X / stop.
Usage: cheap_wf.py <daily_all json> <out json>"""
import json, sys, os, itertools, math
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cheap_tune as ct, cheap_strategy as st

FOLDS = [("2024-01-01", "2025-01-01"), ("2025-01-01", "2026-01-01"), ("2026-01-01", "2027-01-01")]


def breadth(F, data):
    dates = {}
    for m, rows in data.items():
        for i, r in enumerate(rows):
            v = F[m]["f3"][i]
            if not np.isnan(v): dates.setdefault(r[0], []).append(v <= .8)
    return {d: (sum(x) / len(x), len(x)) for d, x in dates.items()}


def main():
    raw = json.load(open(sys.argv[1])); data = {m: r for m, r in raw.items() if len(r) >= 500}; print("coins", len(data), flush=True)
    F = {m: ct.features(r) for m, r in data.items()}; B = breadth(F, data)
    for m, rows in data.items():
        F[m]["br"] = np.array([B.get(r[0], (0, 0))[0] if B.get(r[0], (0, 0))[1] >= 20 else np.nan for r in rows])
    def mk(t1, t2, t3, t4, t5v, t5r, K, ex):
        def fn(f):
            s = (f["f1"] >= t1).astype(int) + (f["f2"] <= t2) + (f["f3"] <= t3) + (f["f4"] <= t4) + ((f["f5v"] >= t5v) & (f["f5r"] <= t5r))
            m = s >= K
            if ex == "breadth30": m = m & (f["br"] >= .30)
            elif ex == "breadth15": m = m & (f["br"] >= .15)
            elif ex == "d5": m = m & (f["d5"] <= -.15)
            elif ex == "low20": m = m & (f["low20"] == 1)
            return m
        return fn
    orig = (.95, .65, .70, .20, 2.5, 30, 4, "none")
    grid = list(itertools.product((.90, .95, .98), (.55, .65, .75), (.6, .7, .8), (.1, .2, .3), (2.0, 2.5, 4.0), (30, 35), (3, 4), ("none", "breadth30", "breadth15", "d5", "low20")))
    exits = [(T1, X, S) for T1 in (.05, .08, .12) for X in (.03, .05, .08) for S in (None, .15)]
    cache = {}
    def ev(rule, ex_, lo, hi):
        key = (rule, ex_, lo, hi)
        if key not in cache: cache[key] = st.stats(ct.sim(data, F, mk(*rule), ex_[2], T1=ex_[0], X=ex_[1], lo=lo, hi=hi))
        return cache[key]
    res = {"coins": len(data), "n_rules": len(grid) * len(exits), "folds": []}
    for lo, hi in FOLDS:
        cand = []
        for rule in grid:
            for ex_ in exits:
                a = ev(rule, ex_, "0000", lo)
                if a and a["n"] >= 30 and a["net_won"] > 0: cand.append((a["net_won"] / a["n"], rule, ex_, a))
        cand.sort(key=lambda x: -x[0]); top = cand[:20]
        picks = []
        for _, rule, ex_, a in top[:5]: picks.append({"rule": rule, "exit": ex_, "train": a, "test": ev(rule, ex_, lo, hi)})
        o_ex = (.08, .05, None)
        res["folds"].append({"test": [lo, hi], "n_cand": len(cand), "picks": picks, "orig_test": ev(orig[:7] + (orig[7],), o_ex, lo, hi), "orig_train": ev(orig, o_ex, "0000", lo)})
        print(lo, "cand", len(cand), "best train", None if not top else (top[0][1], top[0][2], top[0][3]["n"], top[0][3]["net_won"]), "test", None if not picks else picks[0]["test"], flush=True)
    json.dump(res, open(sys.argv[2], "w"), ensure_ascii=False, default=list)


if __name__ == "__main__": main()
