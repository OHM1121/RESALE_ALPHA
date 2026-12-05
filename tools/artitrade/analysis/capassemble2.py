"""capassemble.py follow-up (the train-then-test search found NOTHING: top train rules 90-99 % win / +6-7 % collapsed to -2 to -4 % on the unseen test, 0 passed, shuffle check 1 of 25 passed).
Second screen = CONSISTENCY: all single / pair conditions x 3 entries x 24 exits on the whole ~2 years (36,682 daily decision points, 60 coins), a rule counts only if the mean net return is >= +0.5 % in EACH of three chronological thirds with n >= 25 in each.
Chance baseline: the same screen after shuffling the outcome rows between events INSIDE each third (keeps every third's base rate). Reads <WORK>/assemble_cache.pkl. Env ARTITRADE_ANALYSIS_WORK."""
import os, sys, pickle, datetime as dt
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import capassemble as A
WORK = A.WORK


def screen(Xf, Rflat, third, pool, masks, nmin=25, thr=0.5):
    hits = []
    for a in range(len(pool)):
        for b in range(a, len(pool)):
            if b > a and pool[a][0] == pool[b][0]:
                continue
            m = masks[a] if b == a else masks[a] & masks[b]
            idxs = [np.where(m & (third == k))[0] for k in range(3)]
            if min(len(i) for i in idxs) < nmin:
                continue
            means = []; ns = []
            for idx in idxs:
                sub = Rflat[idx]; ok = ~np.isnan(sub)
                n = ok.sum(axis=0)
                with np.errstate(all="ignore"):
                    means.append(np.where(ok, sub, 0).sum(axis=0) / n)
                ns.append(n)
            mn = np.minimum.reduce(means); nn = np.minimum.reduce(ns)
            mn = np.where(nn >= nmin, mn, -1e9)
            j = int(np.argmax(mn))
            if mn[j] >= thr:
                hits.append((float(mn[j]), a, b, j, [float(x[j]) for x in means], [int(x[j]) for x in ns]))
    return sorted(hits, key=lambda h: -h[0])


def main():
    t0, names, Xf, meta, R, K, X, F = pickle.load(open(os.path.join(WORK, "assemble_cache.pkl"), "rb"))
    ne = len(meta)
    ts = np.array([t0 + m[1] * 3600 for m in meta])
    edges = np.quantile(ts, [1 / 3, 2 / 3])
    third = np.where(ts < edges[0], 0, np.where(ts < edges[1], 1, 2))
    print("decision points %d; thirds end %s / %s / %s" % (ne, dt.datetime.fromtimestamp(edges[0], dt.timezone.utc).strftime("%Y-%m"), dt.datetime.fromtimestamp(edges[1], dt.timezone.utc).strftime("%Y-%m"), dt.datetime.fromtimestamp(ts.max(), dt.timezone.utc).strftime("%Y-%m")))
    Rflat = R.reshape(ne, -1)
    pool = A.cond_pool(Xf, np.arange(ne))
    masks = [A.mask_of(Xf, c) for c in pool]
    ntests = sum(1 for a in range(len(pool)) for b in range(a, len(pool)) if b == a or pool[a][0] != pool[b][0])
    hits = screen(Xf, Rflat, third, pool, masks)
    print("rules (%d single/pair rules x 72 entry-exit columns) with mean >= +0.5%% in ALL three thirds (n >= 25 each): %d" % (ntests, len(hits)))
    for mn, a, b, j, means, ns in hits[:15]:
        d = A.desc(pool, names, (a,) if a == b else (a, b))
        print("  %s | %s\n      thirds: mean %s  n %s" % (d, A.col_desc(j), " / ".join("%+.2f%%" % x for x in means), ns))
    rng = np.random.default_rng(3)
    counts = []
    for rep in range(3):
        perm = np.arange(ne)
        for k in range(3):
            ix = np.where(third == k)[0]
            perm[ix] = rng.permutation(ix)
        h = screen(Xf, Rflat[perm], third, pool, masks)
        counts.append(len(h))
    print("CHANCE BASELINE (outcomes shuffled inside each third, 3 repetitions): %s rules pass the same screen" % counts)


if __name__ == "__main__":
    main()
