"""2026-12-06 (owner: 'judge conservatively whether the swapping strategy (candidate 1 short + candidate 3 long) is adopted'): chance test of CANDIDATE 1 (short search of capshort2.py, 324 configs, funding included).
Shuffle test with the search included: every daily bar of all perp coins and BTC is moved to a random date (same permutation for all coins, funding series left at its true dates), the same 324-config search and the robustness filter (n >= 80, three thirds positive, thirds cut over all signals of all configs) run on each world.
Statistics: number of robust configs, best 'smallest third mean', capital-limited profit (<= 2 entries a day, <= 4 open, 25 % of 2,000,000 won each) of the best robust config. Usage: python3 -I capproof1.py [real|null N]"""
import os, sys, bisect, statistics, collections, itertools, pickle, time
import numpy as np
import pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
os.environ.setdefault("ARTITRADE_ANALYSIS_WORK", "/tmp/claude-0/ana2y")
import capmasters as M
import capshort2 as S
import capnew2 as N

SEED = 2000000
GRID = list(itertools.product((85, 90, 95), ("none", 50, 150), ("BTC<50d", "BTC<200d"), ("none", "u6"), (0, 1, 2), (None, 10, 15)))
KEY_S1 = (95, "none", "BTC<50d", "u6", 1, None)


def eng(P, ent, ok, lim, stop, through=0.4, hold=10, cost=0.21, kill=None):
    dd = P["dd"]; o = P["o"]; h = P["h"]; l = P["l"]; c = P["c"]; ma5 = P["ma5"]; ft = P["ft"]; fr = P["fr"]
    n = len(dd); tr = []; free = 0
    for i in np.flatnonzero(ent & ok):
        if i < 1 or i > n - 3 or i < free:
            continue
        j0 = i + 1
        if dd[j0] - dd[i] != 1:
            continue
        lp = c[i] * (1 + lim / 100)
        if h[j0] < lp * (1 + through / 100):
            continue
        e = max(lp, o[j0]); st = e * (1 + stop / 100) if stop else None; res = None
        for j in range(j0, min(n, j0 + hold)):
            if st is not None and h[j] >= st:
                res = (max(st, o[j]) if j > j0 else st, j, 43200); break
            if j > j0 and (c[j - 1] < ma5[j - 1] or (kill is not None and kill.get(int(dd[j - 1]), False))):
                res = (o[j], j, 0); break
        if res is None:
            j = min(n, j0 + hold) - 1; res = (c[j], j, 86400)
        px, j, off = res
        t_in = int(dd[j0]) * 86400 + 43200 if lim else int(dd[j0]) * 86400
        t_out = int(dd[j]) * 86400 + off
        fund = S.funding_sum(ft, fr, t_in, t_out)
        tr.append(dict(t0=int(dd[j0]) * 86400, t1=int(dd[j]) * 86400, r=-100 * (px / e - 1) + fund - cost))
        free = j + 1
    return tr


def prepare(perp):
    btc = perp["BTC"][0].set_index("d")["c"]; ma50 = btc.rolling(50).mean(); ma200 = btc.rolling(200).mean()
    bf = {"BTC<50d": {int(d): bool(btc[d] < ma50[d]) for d in btc.index if not np.isnan(ma50[d])}, "BTC<200d": {int(d): bool(btc[d] < ma200[d]) for d in btc.index if not np.isnan(ma200[d])}}
    up = collections.Counter()
    for coin, (D, ft, fr) in perp.items():
        r = D["c"].pct_change().values
        for d, x in zip(D["d"].values, r):
            if x >= 0.05:
                up[int(d)] += 1
    P = {}
    for coin, (D, ft, fr) in perp.items():
        c = D["c"]; dd = D["d"].values.astype(np.int64)
        P[coin] = dict(dd=dd, o=D["o"].values, h=D["h"].values, l=D["l"].values, c=c.values, ma5=c.rolling(5).mean().values, ft=ft, fr=fr,
                       rsi=M.rsi(c, 2).values, ma50=c.rolling(50).values if False else c.rolling(50).mean().values, ma150=c.rolling(150).mean().values,
                       ok={bn: np.array([bf[bn].get(int(d), False) for d in dd]) for bn in bf}, brd=np.array([up.get(int(d), 0) >= 6 for d in dd]))
    return P


def search(P):
    res = {}
    for key in GRID:
        thr, trend, bn, brd, lim, stop = key; tr = []
        for coin, p in P.items():
            ent = (p["rsi"] > thr) & ~np.isnan(p["rsi"])
            if trend != "none":
                ent = ent & (p["c"] < p["ma%d" % trend]) & ~np.isnan(p["ma%d" % trend])
            ok = p["ok"][bn] & (p["brd"] if brd == "u6" else True)
            tr += eng(p, ent, ok, lim, stop)
        res[key] = tr
    allt = sorted(x["t0"] for v in res.values() for x in v)
    if len(allt) < 10:
        return 0, 0.0, 0.0
    cuts = (allt[len(allt) // 3], allt[2 * len(allt) // 3]); rob = []
    for key, tr in res.items():
        if len(tr) < 80:
            continue
        th = []
        for k in range(3):
            xs = [x["r"] for x in tr if (k == 0 and x["t0"] < cuts[0]) or (k == 1 and cuts[0] <= x["t0"] < cuts[1]) or (k == 2 and x["t0"] >= cuts[1])]
            th.append(statistics.mean(xs) if len(xs) >= 10 else float("nan"))
        if all((not np.isnan(v)) and v > 0 for v in th):
            tk = N.book(tr); rob.append((min(th), sum(x["pnl"] for x in tk) / 200 * SEED, key))
    if not rob:
        return 0, 0.0, 0.0
    return len(rob), max(r[0] for r in rob), max(r[1] for r in rob)


def to_perp(perp, seed):
    rng = np.random.default_rng(seed)
    grid = perp["BTC"][0]["d"].values.astype(np.int64); n = len(grid)
    pi = rng.permutation(n); pos = {int(d): i for i, d in enumerate(grid)}; out = {}
    for coin, (D, ft, fr) in perp.items():
        Dg = D[D["d"].isin(grid)].reset_index(drop=True); idx = np.array([pos[int(d)] for d in Dg["d"].values])
        fo = np.ones(n); fh = np.ones(n); fl = np.ones(n); fc = np.ones(n)
        o = Dg["o"].values; h = Dg["h"].values; l = Dg["l"].values; c = Dg["c"].values; dv = Dg["d"].values
        for a in range(1, len(Dg)):
            if dv[a] - dv[a - 1] == 1:
                t = idx[a]; fo[t] = o[a] / c[a - 1]; fh[t] = h[a] / o[a]; fl[t] = l[a] / o[a]; fc[t] = c[a] / o[a]
        t0, t1 = idx[0], idx[-1]; L = t1 - t0 + 1
        no = np.empty(L); nh = np.empty(L); nl = np.empty(L); nc = np.empty(L); prev = c[0]
        for a in range(L):
            s = pi[t0 + a]; oo = prev * fo[s] if a > 0 else prev
            no[a] = oo; nh[a] = oo * fh[s]; nl[a] = oo * fl[s]; nc[a] = oo * fc[s]; prev = nc[a]
        out[coin] = (pd.DataFrame({"d": grid[t0:t1 + 1], "o": no, "h": nh, "l": nl, "c": nc, "v": 1.0, "k": 24}), ft, fr)
    return out


def _null(seed):
    perp = S.load_perp()
    return (seed,) + search(prepare(to_perp(perp, seed)))


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else "real"
    if mode == "real":
        perp = S.load_perp(); t = time.time(); r = search(prepare(perp)); print("real: robust configs %d, best smallest-third mean %+.2f %%, best capital-limited profit %s원, time %.0fs" % (r[0], r[1], format(round(r[2]), ","), time.time() - t))
    else:
        import multiprocessing as mp
        N_ = int(sys.argv[2])
        with mp.Pool(4) as p:
            res = p.map(_null, list(range(2000, 2000 + N_)))
        pickle.dump(res, open("/tmp/claude-0/ana2y/capproof1_null.pkl", "wb"))
        for r in res:
            print(r)



def holdout():
    perp = S.load_perp(); P = prepare(perp); res = {}
    for key in GRID:
        thr, trend, bn, brd, lim, stop = key; tr = []
        for coin, p in P.items():
            ent = (p["rsi"] > thr) & ~np.isnan(p["rsi"])
            if trend != "none":
                ent = ent & (p["c"] < p["ma%d" % trend]) & ~np.isnan(p["ma%d" % trend])
            tr += eng(p, ent, p["ok"][bn] & (p["brd"] if brd == "u6" else True), lim, stop)
        res[key] = tr
    import datetime as dt
    for lab, S0, rev in (("train until 2025-10, test from 2025-11", int(dt.datetime(2025, 11, 1, tzinfo=dt.timezone.utc).timestamp()), False), ("train from 2025-11, test before (reversed)", int(dt.datetime(2025, 11, 1, tzinfo=dt.timezone.utc).timestamp()), True)):
        rows = []
        for key, tr in res.items():
            a = [x for x in tr if (x["t0"] >= S0 if rev else x["t0"] < S0)]; b = [x for x in tr if (x["t0"] < S0 if rev else x["t0"] >= S0)]
            if len(a) < 40:
                continue
            allt = sorted(x["t0"] for x in a); k = len(allt)
            th = [statistics.mean([x["r"] for x in a if lo <= x["t0"] < hi] or [-99]) for lo, hi in ((0, allt[k // 3]), (allt[k // 3], allt[2 * k // 3]), (allt[2 * k // 3], 10 ** 12))]
            if min(th) <= 0 or not b:
                continue
            rows.append((statistics.mean(x["r"] for x in a), sum(x["pnl"] for x in N.book(a)) / 200 * SEED, key, len(b), statistics.mean(x["r"] for x in b), sum(x["pnl"] for x in N.book(b)) / 200 * SEED))
        rows.sort(key=lambda r: -r[1])
        pos = sum(1 for r in rows if r[5] > 0)
        print("%s: %d robust configs in training; test part: %d earned money (%.0f %%), median test result %s원; best three of training -> test: %s" % (lab, len(rows), pos, 100 * pos / max(1, len(rows)), format(round(statistics.median([r[5] for r in rows])), ",") if rows else "-", ", ".join("%s원" % format(round(r[5]), "+,") for r in rows[:3])))
        s1 = [r for r in rows if r[2] == KEY_S1]
        if s1:
            print("   candidate 1 config: training mean %+.2f %% profit %s원 -> test n %d mean %+.2f %% profit %s원" % (s1[0][0], format(round(s1[0][1]), "+,"), s1[0][3], s1[0][4], format(round(s1[0][5]), "+,")))


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "holdout":
        holdout()
    else:
        main()
