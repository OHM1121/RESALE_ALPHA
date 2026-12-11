"""2026-12-11 (owner: "tune the five thresholds a little, add more evidence, is that really the best profit?"). Raw features per coin/day (once), then a threshold sweep with a
walk-forward guard: thresholds are chosen on entries BEFORE 2025-12-11 (train), judged on entries from 2025-12-11 (test, never used for choosing).
Exit fixed (T1 8 %, X 5 %, stop none / 15 %) so the exit is not tuned together with the entry. Costs as cheap_strategy.py.
Usage: cheap_tune.py <daily cache json> <out json>"""
import json, sys, os, math, itertools, statistics
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cheap_study as cs, cheap_strategy as st

SPLIT = "2025-12-11"


def features(rows):
    n = len(rows); C = np.array([r[4] for r in rows]); O = np.array([r[1] for r in rows]); H = np.array([r[2] for r in rows]); L = np.array([r[3] for r in rows])
    V = np.array([r[5] for r in rows]); VAL = np.array([r[6] for r in rows]); vw = np.where(V > 0, VAL / np.where(V > 0, V, 1), C)
    F = {k: np.full(n, np.nan) for k in ("f1", "f2", "f3", "f4", "f5v", "f5r", "pos", "bull", "d5", "dd30", "low20")}
    lb = np.floor(np.log(vw) / math.log(1.02)).astype(int)
    for i in range(400, n):
        c = C[i]; v90 = V[i - 89:i + 1].sum()
        F["f1"][i] = V[i - 89:i + 1][vw[i - 89:i + 1] > c].sum() / v90 if v90 > 0 else 0
        v365 = V[i - 364:i + 1].sum(); F["f2"][i] = c / (VAL[i - 364:i + 1].sum() / v365) if v365 > 0 else 1
        F["f3"][i] = c / C[i - 199:i + 1].mean()
        a = max(0, i - 749); prof = {}
        for k in range(a, i + 1): prof[lb[k]] = prof.get(lb[k], 0) + VAL[k]
        b0 = lb[i]; vals = sorted(prof.values(), reverse=True); F["f4"][i] = (vals.index(prof[b0]) + 1) / len(vals)
        pv = V[i - 20:i].mean(); F["f5v"][i] = V[i] / pv if pv > 0 else 0; r = cs.rsi14(list(C[:i + 1]), i) if False else None
        g = np.maximum(np.diff(C[i - 14:i + 1]), 0).sum(); l = np.maximum(-np.diff(C[i - 14:i + 1]), 0).sum(); F["f5r"][i] = 100 if l == 0 else 100 - 100 / (1 + g / l)
        F["pos"][i] = (c - L[i]) / (H[i] - L[i]) if H[i] > L[i] else .5; F["bull"][i] = float(c > O[i]); F["d5"][i] = c / C[i - 5] - 1
        F["dd30"][i] = c / H[i - 29:i + 1].max() - 1; F["low20"][i] = float(L[i] <= L[i - 20:i].min())
    return F


def sim(data, F, mask_fn, stop, T1=0.08, X=0.05, lo="0000", hi="9999"):
    tr = []
    for m, rows in data.items():
        mk = mask_fn(F[m]); free = 0
        for i in np.nonzero(mk)[0]:
            if i < free or i >= len(rows) - 1 or not (lo <= rows[i][0] < hi): continue
            j, px, why = st.trade(rows, int(i), T1, X, stop); e = rows[i][4]
            tr.append({"m": m, "date": rows[i][0], "ret": px / e - 1 - 2 * st.FEE, "why": why, "days": j - i}); free = j + 1
    return tr


def main():
    raw = json.load(open(sys.argv[1])); data = {m: r for m, r in raw.items() if len(r) >= 800}
    F = {m: features(r) for m, r in data.items()}; res = {"markets": list(data), "sweep": []}
    grid = list(itertools.product((.85, .90, .95, .98), (.55, .65, .75, .85), (.6, .7, .8, .9), (.1, .2, .3), (1.5, 2.5, 4.0), (30, 35, 40), (3, 4, 5)))
    for stop in (None, 0.15):
        rows_out = []
        for (t1, t2, t3, t4, t5v, t5r, K) in grid:
            def fn(f, t1=t1, t2=t2, t3=t3, t4=t4, t5v=t5v, t5r=t5r, K=K):
                s = (f["f1"] >= t1).astype(int) + (f["f2"] <= t2) + (f["f3"] <= t3) + (f["f4"] <= t4) + ((f["f5v"] >= t5v) & (f["f5r"] <= t5r))
                return s >= K
            a = sim(data, F, fn, stop, hi=SPLIT); b = sim(data, F, fn, stop, lo=SPLIT)
            rows_out.append({"p": [t1, t2, t3, t4, t5v, t5r, K], "train": st.stats(a), "test": st.stats(b)})
        res["sweep"].append({"stop": stop, "rows": rows_out})
    json.dump(res, open(sys.argv[2], "w"), ensure_ascii=False)
    print("done", len(grid))


if __name__ == "__main__": main()
