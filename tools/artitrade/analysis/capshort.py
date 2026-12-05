"""capnew.py mirror for a FALLING market (the long system is dormant while BTC < its 200-day average, as it is now): 'sell the rip' = Connors RSI(2) mirrored. Paper / Bybit-style short on Upbit prices as proxy (no funding modelled; fee + spread as cost, +0.1 % exit slippage).
Entry: RSI(2) > T (85 / 90 / 95) [the coin closed far above its short-term average], coin below its trend average (none / MA50 / MA150), BTC below its 50-day / 200-day average, breadth block = >= 6 of 60 coins UP >= 5 % that day (a market-wide squeeze), a resting SELL limit 0 / 1 / 2 % above the signal close filled inside the next day only (the day's high must trade through it by 0.4 %), exit when the close falls below MA5 (max 10 days), stop 10 % above the entry or none.
Scores per combination: n, win (net > 0), mean net %, mean in each chronological third, robust = all three thirds positive and n >= 80. Env ARTITRADE_ANALYSIS_WORK = the 2-year dir."""
import os, sys, statistics, collections, itertools, datetime as dt
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import capmasters as M


def eng(D, cost, entry, ok, lim, stop, through=0.4, hold=10):
    o = D["o"].values; h = D["h"].values; l = D["l"].values; c = D["c"].values; dd = D["d"].values; ma5 = D["ma5"].values
    n = len(D); tr = []; free = 0
    for i in range(1, n - 2):
        if i < free or not entry[i] or not ok[i]:
            continue
        j0 = i + 1
        if dd[j0] - dd[i] != 1:
            continue
        lp = c[i] * (1 + lim / 100)
        if h[j0] < lp * (1 + through / 100):
            continue
        e = max(lp, o[j0]); st = e * (1 + stop / 100) if stop else None
        res = None
        for j in range(j0, min(n, j0 + hold)):
            if st is not None and h[j] >= st:
                res = (max(st, o[j]) if j > j0 else st, j); break
            if j > j0 and c[j - 1] < ma5[j - 1]:
                res = (o[j], j); break
        if res is None:
            j = min(n, j0 + hold) - 1; res = (c[j], j)
        px, j = res
        tr.append(dict(t0=int(dd[j0]) * 86400, t1=int(dd[j]) * 86400, r=-100 * (px / e - 1) - cost - 0.1))
        free = j + 1
    return tr


def main():
    ad = M.daily_all()
    btc = ad["KRW-BTC"][0].set_index("d"); bc = btc["c"]
    ma200 = bc.rolling(200).mean(); ma50 = bc.rolling(50).mean()
    bf = {"BTC<50d": lambda d: bool(bc.get(d, np.nan) < ma50.get(d, np.nan)), "BTC<200d": lambda d: bool(bc.get(d, np.nan) < ma200.get(d, np.nan))}
    up = collections.Counter()
    for m, (D, cost) in ad.items():
        r = D["c"].pct_change().values
        for d, x in zip(D["d"].values, r):
            if x >= 0.05:
                up[int(d)] += 1
    prepped = {m: (M.prep(D), cost) for m, (D, cost) in ad.items()}
    res = {}
    for thr, trend, bn, brd, lim, stop in itertools.product((85, 90, 95), ("none", 50, 150), bf, ("none", "u6"), (0, 1, 2), (None, 10)):
        tr = []
        for m, (D, cost) in prepped.items():
            c = D["c"]
            ent = (D["rsi2"] > thr)
            if trend != "none":
                ent = ent & (c < D["ma%d" % trend])
            ent = ent.fillna(False).values
            okd = np.array([bf[bn](int(d)) and (brd == "none" or up.get(int(d), 0) >= 6) for d in D["d"].values])
            for t in eng(D, cost, ent, okd, lim, stop):
                t["m"] = m; tr.append(t)
        res[(thr, trend, bn, brd, lim, stop)] = tr
    allt = sorted(x["t0"] for v in res.values() for x in v)
    cuts = (allt[len(allt) // 3], allt[2 * len(allt) // 3])
    rows = []
    for key, tr in res.items():
        if len(tr) < 40:
            continue
        th = []
        for k in range(3):
            xs = [x["r"] for x in tr if (k == 0 and x["t0"] < cuts[0]) or (k == 1 and cuts[0] <= x["t0"] < cuts[1]) or (k == 2 and x["t0"] >= cuts[1])]
            th.append(statistics.mean(xs) if len(xs) >= 10 else float("nan"))
        r = [x["r"] for x in tr]
        rows.append((statistics.mean(r), len(r), 100 * sum(1 for x in r if x > 0) / len(r), th, key))
    rob = [x for x in rows if x[1] >= 80 and all((not np.isnan(v)) and v > 0 for v in x[3])]
    print("combinations %d, with >= 40 trades %d, robust (n >= 80, three thirds positive) %d" % (len(res), len(rows), len(rob)))
    print("   RSI2> trend  BTC      breadth limit stop     n   win%  mean%  thirds")
    for mean, n, win, th, key in sorted(rob, key=lambda x: -min(x[3]))[:15]:
        print("   %-5s %-5s %-8s %-7s %-5s %-5s %4d %4.0f%% %+6.2f  %+.2f / %+.2f / %+.2f" % (*key, n, win, mean, *th))
    print("ingredient means over all combinations:")
    for pos, nm in ((0, "RSI2 above"), (1, "coin trend"), (2, "BTC"), (3, "breadth"), (4, "limit % above"), (5, "stop")):
        agg = collections.defaultdict(list)
        for mean, n, win, th, key in rows:
            agg[key[pos]].append(mean)
        print("   %-14s %s" % (nm, "  ".join("%s: %+.2f%% (%d)" % (k, statistics.mean(v), len(v)) for k, v in agg.items())))
    print("active BTC<200d days: %.0f %% of all days since 2025-01" % (100 * np.mean([bool(bf["BTC<200d"](int(d))) for d in btc.index if int(d) * 86400 >= 1735689600])))


if __name__ == "__main__":
    main()
