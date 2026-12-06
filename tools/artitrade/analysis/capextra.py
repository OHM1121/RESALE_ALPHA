"""2026-12-06: extra chance tests for candidate 1 (short) and candidate 4 (long, BTC > 50-day): (a) FIXED-config shuffle test (no search: how often does the same rule earn this much on a shuffled world), (b) day-clustered t and bootstrap, (c) block-shuffled worlds (7-day blocks keep short-term volatility clustering) with the whole search for candidate 1, (d) hold-out of candidate 4's own config.
Usage: python3 -I capextra.py [fixed N | block N | stats | holdout4]"""
import os, sys, statistics, collections, pickle, datetime as dt
import numpy as np
import pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
os.environ.setdefault("ARTITRADE_ANALYSIS_WORK", "/tmp/claude-0/ana2y")
import capmasters as M
import capshort2 as S
import capnew2 as N
import capproof as P
import capproof1 as P1

C4 = (20, 150, 6, 4, "ma5")
C1 = P1.KEY_S1


def run_c1(perp_world):
    Pp = P1.prepare(perp_world)
    thr, trend, bn, brd, lim, stop = C1; tr = []
    for coin, p in Pp.items():
        ent = (p["rsi"] > thr) & ~np.isnan(p["rsi"])
        ok = p["ok"][bn] & (p["brd"] if brd == "u6" else True)
        tr += P1.eng(p, ent, ok, lim, stop)
    return tr


def stat(tr):
    if not tr:
        return (0, 0.0, 0.0)
    tk = N.book(tr)
    return (len(tr), statistics.mean(x["r"] for x in tr), sum(x["pnl"] for x in tk) / 200 * P.SEED)


def _fixed(args):
    which, seed = args
    ad = M.daily_all()
    if which == "c4":
        W = P.World(P.shuffled(ad, seed)); return stat(W.run(C4))
    perp = S.load_perp(); return stat(run_c1(P1.to_perp(perp, seed)))


def _block(seed, B=7):
    perp = S.load_perp()
    rng = np.random.default_rng(seed)
    grid = perp["BTC"][0]["d"].values.astype(np.int64); n = len(grid)
    nb = (n + B - 1) // B; order = rng.permutation(nb)
    pi = np.concatenate([np.arange(b * B, min(n, (b + 1) * B)) for b in order])
    import capproof1 as X
    orig = np.random.default_rng
    # reuse to_perp with a fixed permutation by monkeypatching the generator
    class Fake:
        def permutation(self, k): return pi
    X.np.random.default_rng = lambda s: Fake()
    try:
        w = X.to_perp(perp, seed)
    finally:
        X.np.random.default_rng = orig
    return (seed,) + X.search(X.prepare(w))


def clustered(tr, label):
    by = collections.defaultdict(list)
    for x in tr:
        by[x["t0"] // 86400].append(x["r"])
    dm = [statistics.mean(v) for v in by.values()]
    mu = statistics.mean(dm); se = statistics.stdev(dm) / len(dm) ** 0.5
    rng = np.random.default_rng(7); bs = [np.mean(rng.choice(dm, len(dm))) for _ in range(5000)]
    print("%s: %d signals on %d days, mean per signal day %+.2f %% (t = %.2f), bootstrap 95 %% range %+.2f .. %+.2f %%" % (label, len(tr), len(dm), mu, mu / se, np.percentile(bs, 2.5), np.percentile(bs, 97.5)))


def main():
    mode = sys.argv[1]
    if mode in ("fixed", "block"):
        import multiprocessing as mp
        n_ = int(sys.argv[2])
        with mp.Pool(4) as p:
            if mode == "fixed":
                r4 = p.map(_fixed, [("c4", s) for s in range(4000, 4000 + n_)]); r1 = p.map(_fixed, [("c1", s) for s in range(5000, 5000 + n_)])
                pickle.dump((r4, r1), open("/tmp/claude-0/ana2y/capextra_fixed.pkl", "wb"))
            else:
                rb = p.map(_block, list(range(6000, 6000 + n_)))
                pickle.dump(rb, open("/tmp/claude-0/ana2y/capextra_block.pkl", "wb"))
        print("done")
    elif mode == "stats":
        ad = M.daily_all(); W = P.World(ad)
        tr4 = W.run(C4); print("candidate 4", C4, "real:", stat(tr4)); clustered(tr4, "candidate 4")
        perp = S.load_perp(); tr1 = run_c1(perp); print("candidate 1 real:", stat(tr1)); clustered(tr1, "candidate 1")
    elif mode == "holdout4":
        ad = M.daily_all(); W = P.World(ad)
        S0 = int(dt.datetime(2025, 11, 1, tzinfo=dt.timezone.utc).timestamp())
        tr = W.run(C4)
        a = [x for x in tr if x["t0"] < S0]; b = [x for x in tr if x["t0"] >= S0]
        for lab, x in (("before 2025-11", a), ("from 2025-11", b)):
            tk = N.book(x)
            print("candidate 4 %s: %d signals, mean %+.2f %%, win %.0f %%, %d entry fills, profit %s원" % (lab, len(x), statistics.mean(y["r"] for y in x) if x else 0, 100 * sum(1 for y in x if y["r"] > 0) / max(1, len(x)), len(tk), format(round(sum(y["pnl"] for y in tk) / 200 * P.SEED), ",")))
        # selection-on-train: choose by min-third on the first part, judge on the second
        rows = []
        for cfg in P.GRID:
            t = W.run(cfg); aa = [x for x in t if x["t0"] < S0]; bb = [x for x in t if x["t0"] >= S0]
            if len(aa) < 40 or not bb:
                continue
            th = []
            allt = sorted(x["t0"] for x in aa); k = len(allt)
            th = [statistics.mean([x["r"] for x in aa if lo <= x["t0"] < hi] or [-99]) for lo, hi in ((0, allt[k // 3]), (allt[k // 3], allt[2 * k // 3]), (allt[2 * k // 3], 10 ** 12))]
            if min(th) <= 0:
                continue
            rows.append((min(th), cfg, len(bb), statistics.mean(x["r"] for x in bb), sum(x["pnl"] for x in N.book(bb)) / 200 * P.SEED))
        rows.sort(key=lambda r: -r[0])
        print("train-selected (train until 2025-10, by smallest-third mean): %d robust; test: %d profitable (%.0f %%), median test mean %+.2f %%" % (len(rows), sum(1 for r in rows if r[4] > 0), 100 * sum(1 for r in rows if r[4] > 0) / max(1, len(rows)), statistics.median(r[3] for r in rows) if rows else 0))
        for r in rows[:3]:
            print("   top by train: %s -> test n %d mean %+.2f %% profit %s원" % (r[1], r[2], r[3], format(round(r[4]), "+,")))


if __name__ == "__main__":
    main()
