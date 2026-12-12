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
    mid = [(.08, .05, None, None), (.08, .05, .15, None)]
    wide = [(T1, X, S, D) for T1 in (.03, .05, .08, .12) for X in (.03, .05, .08, .12) for S in (None, .10, .15, .25) for D in (None, 20, 45)]
    cache = {}
    def ev(rule, ex_, lo, hi):
        key = (rule, ex_, lo, hi)
        if key not in cache: cache[key] = st.stats(sim2(data, F, mk(*rule), ex_, lo, hi))
        return cache[key]
    res = {"coins": len(data), "n_entry_rules": len(grid), "n_exit_variants": len(wide), "folds": []}
    for lo, hi in FOLDS:
        c1 = []
        for rule in grid:
            for ex_ in mid:
                a_ = ev(rule, ex_, "0000", lo)
                if a_ and a_["n"] >= 30 and a_["net_won"] > 0: c1.append((a_["net_won"] / a_["n"], rule))
        c1.sort(key=lambda x: -x[0]); seen = []; [seen.append(r) for _, r in c1 if r not in seen]; top_rules = seen[:10]
        c2 = []
        for rule in top_rules:
            for ex_ in wide:
                a_ = ev(rule, ex_, "0000", lo)
                if a_ and a_["n"] >= 30 and a_["net_won"] > 0: c2.append((a_["net_won"] / a_["n"], rule, ex_, a_))
        c2.sort(key=lambda x: -x[0]); picks = [{"rule": r, "exit": e, "train": a_, "test": ev(r, e, lo, hi)} for _, r, e, a_ in c2[:5]]
        o_ex = (.08, .05, None, None)
        res["folds"].append({"test": [lo, hi], "picks": picks, "orig_test": ev(orig, o_ex, lo, hi), "orig_train": ev(orig, o_ex, "0000", lo)})
        print(lo, "stage1 cand", len(c1), "stage2 cand", len(c2), "best", None if not picks else (picks[0]["rule"], picks[0]["exit"], picks[0]["train"]["n"], picks[0]["train"]["net_won"], "test", picks[0]["test"]), "orig test", res["folds"][-1]["orig_test"], flush=True)
    json.dump(res, open(sys.argv[2], "w"), ensure_ascii=False, default=list)


def trade2(rows, i, T1, X, S, D, MAXH=180):
    e = rows[i][4]; peak = None; n = len(rows)
    for j in range(i + 1, min(n, i + 1 + MAXH)):
        o, h, l, c = rows[j][1], rows[j][2], rows[j][3], rows[j][4]
        if S is not None and l <= e * (1 - S): return j, min(o, e * (1 - S)) * (1 - st.SLIP), "stop"
        if peak is not None:
            lvl = peak * (1 - X)
            if l <= lvl: return j, min(o, lvl) * (1 - st.SLIP), "trail"
            peak = max(peak, h)
        elif h >= e * (1 + T1): peak = h
        elif D is not None and j - i >= D: return j, c * (1 - st.SLIP), "time"
    j = min(n - 1, i + MAXH); return j, rows[j][4], ("open" if j == n - 1 and j < i + MAXH else "time")


def sim2(data, F, mask_fn, ex_, lo, hi):
    T1, X, S, D = ex_; tr = []
    for m, rows in data.items():
        mk_ = mask_fn(F[m]); free = 0
        for i in np.nonzero(mk_)[0]:
            if i < free or i >= len(rows) - 1 or not (lo <= rows[i][0] < hi): continue
            j, px, why = trade2(rows, int(i), T1, X, S, D); e = rows[i][4]
            tr.append({"m": m, "date": rows[i][0], "ret": px / e - 1 - 2 * st.FEE, "why": why, "days": j - i}); free = j + 1
    return tr


if __name__ == "__main__": main()
