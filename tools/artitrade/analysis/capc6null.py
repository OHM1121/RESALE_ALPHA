import sys, time, statistics
import numpy as np
sys.path.insert(0, "/home/user/RESALE_ALPHA/tools/artitrade/analysis")
import capoverlay as O, capc6guard as G, capproof as P, capmasters as M
ad = M.daily_all()
HOLDS = (1, 2, 3, 4, 5, 6, 7, 8, 10)
def stat(W):
    for m, p in W.coins.items(): p["dn"] = np.array([W.kill.get(int(d), False) for d in p["dd"]])
    best = (-99, None); allres = {}
    for h in HOLDS:
        s = G.signals(W, hold=h)
        if len(s) < 60: continue
        # per-day-held return, three thirds by entry time
        tt = sorted(x["t0"] for x in s); k = len(tt)
        cut = (tt[k//3], tt[2*k//3]); vals = []
        for lo, hi in ((0, cut[0]), (cut[0], cut[1]), (cut[1], 10**12)):
            xs = [x for x in s if lo <= x["t0"] < hi]
            if not xs: vals.append(-99); continue
            vals.append(statistics.mean(x["r"] for x in xs) / max(1.0, statistics.mean((x["t1"] - x["t0"]) / 86400 + 1 for x in xs)))
        v = min(vals); allres[h] = v
        if v > best[0]: best = (v, h)
    return best, allres
# G.signals filters t0 >= O.START; for shuffled worlds the dates are the same grid, fine
t = time.time(); real = stat(P.World(ad)); print("real", real[0], {h: round(v, 2) for h, v in real[1].items()}, "%.0fs" % (time.time() - t), flush=True)
N = int(sys.argv[1]); out = []
for s in range(N):
    r = stat(P.World(P.shuffled(ad, 3000 + s)))[0]; out.append(r); print(s, r, flush=True)
print("null worlds with best >= real: %d / %d ; median null best %.2f max %.2f" % (sum(1 for r in out if r[0] >= real[0][0]), N, statistics.median(r[0] for r in out), max(r[0] for r in out)))
