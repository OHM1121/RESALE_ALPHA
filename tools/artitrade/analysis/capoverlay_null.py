import sys, time, itertools, statistics
import numpy as np
sys.path.insert(0, "/home/user/RESALE_ALPHA/tools/artitrade/analysis")
import capoverlay as O, capproof as P, capmasters as M
ad = M.daily_all()
GR = list(itertools.product((5, 10, 15, 20), (6, 10, 15, 20), (4, 6, 8), ("ma5", "ma10")))
def world_stat(adw, real_up=None):
    W = P.World(adw)
    for m, p in W.coins.items():
        p["dn"] = np.array([W.kill.get(int(d), False) for d in p["dd"]])
    best = -99; cnt = 0; bestcfg = None
    for thr, B, lim, ex in GR:
        tr = []
        for m, p in W.coins.items():
            ent = (p["rsi"] < thr) & ~np.isnan(p["rsi"]) & p["dn"] & (p["cnt"] >= B)
            cand = np.flatnonzero(ent)
            if len(cand):
                tr += P.engine(p["dd"], p["o"], p["h"], p["l"], p["c"], p["cost"], cand, p["ex"][ex], lim)
        if len(tr) < 100: continue
        tt = sorted(x["t0"] for x in tr); k = len(tt)
        th = [statistics.mean([x["r"] for x in tr if lo <= x["t0"] < hi] or [-99]) for lo, hi in ((0, tt[k // 3]), (tt[k // 3], tt[2 * k // 3]), (tt[2 * k // 3], 10 ** 12))]
        s = min(th)
        if s > 0: cnt += 1
        if s > best: best, bestcfg = s, (thr, B, lim, ex)
    return best, cnt, bestcfg
t = time.time(); real = world_stat(ad); print("real", real, "%.0fs" % (time.time() - t), flush=True)
N = int(sys.argv[1]); out = []
for s in range(N):
    r = world_stat(P.shuffled(ad, 1000 + s)); out.append(r); print(s, r, flush=True)
print("null worlds with best-smallest-third >= real: %d / %d ; robust-count >= real: %d / %d" % (sum(1 for r in out if r[0] >= real[0]), N, sum(1 for r in out if r[1] >= real[1]), N))
