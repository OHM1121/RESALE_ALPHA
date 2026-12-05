"""2026-12-05 capmasters.py follow-up. Only ONE classic system had a positive net mean in all three chronological thirds: Connors RSI(2) pullback in an uptrend with the BTC > 50-day filter (n 147, +0.61 %, thirds +2.82 / +0.67 / +0.15; without the BTC filter -0.24 %).
It is also the one that matches the lesson of the owner's own fills (buy weakness inside strength, not strength). This script builds the NEW strategy around that core by assembling the blocks the earlier studies found useful, tested as a grid with a robustness check:
  core: RSI(2) below T (5 / 10 / 15) and the coin above its own trend average (none / 50 / 100 / 200 days)
  BTC relation: none / BTC > 50-day / BTC > 200-day / BTC 20-day return > 0 ; market breadth block: none / >= 6 of 60 coins down >= 5 % in 24 h (daily proxy: close vs the previous close)
  entry (lesson: patient limit): next open / limit 1 % / limit 2 % below the signal close, fill inside the next day only
  exit: close > MA5 (Connors) / target +4 % stop -10 % 10 d / target +6 % stop -10 % 10 d / target +3 % stop -8 % 5 d.
Scores per combination: n, win (net > 0), mean net %, the mean in each third and each year; a combination is robust when all three thirds are positive and n >= 120. The capital-limited year / month table (<= 2 new trades a day, <= 4 open, 25 % of 200 each) is printed for the best robust one.
Env ARTITRADE_ANALYSIS_WORK = the 2-year dir."""
import os, sys, statistics, collections, datetime as dt, itertools, pickle
import numpy as np
import pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import capmasters as M
W = M.W


def engine2(D, cost, entry, exitf, stop_pct, tgt_pct, max_hold, ok, lim):
    o = D["o"].values; h = D["h"].values; l = D["l"].values; c = D["c"].values; dd = D["d"].values
    n = len(D); trades = []; free = 0
    for i in range(1, n - 2):
        if i < free or not entry[i] or not ok[i]:
            continue
        j0 = i + 1
        if dd[j0] - dd[i] != 1:
            continue
        if lim > 0:
            lp = c[i] * (1 - lim / 100)
            if l[j0] > lp:
                continue
            e = min(lp, o[j0])
        else:
            e = o[j0]
        stop = e * (1 - stop_pct / 100) if stop_pct else None; tgt = e * (1 + tgt_pct / 100) if tgt_pct else None
        res = None
        for j in range(j0, min(n, j0 + max_hold)):
            if j > j0 and exitf is not None and exitf[j - 1]:
                res = (o[j], j, "signal"); break
            if stop is not None and l[j] <= stop:
                res = (min(stop, o[j]), j, "stop"); break
            if tgt is not None and h[j] >= tgt:
                res = (max(tgt, o[j]) if j > j0 else tgt, j, "target"); break
        if res is None:
            j = min(n, j0 + max_hold) - 1
            res = (c[j], j, "time")
        px, j, why = res
        trades.append(dict(m=None, t0=int(dd[j0]) * 86400, t1=int(dd[j]) * 86400, r=100 * (px / e - 1) - cost, why=why))
        free = j + 1
    return trades


def main():
    ad = M.daily_all()
    btc = ad["KRW-BTC"][0].set_index("d"); bc = btc["c"]
    ma200 = bc.rolling(200).mean(); ma50 = bc.rolling(50).mean(); r20 = bc / bc.shift(20) - 1
    btcf = {"none": lambda d: True, "BTC>50d": lambda d: bool(bc.get(d, np.nan) > ma50.get(d, np.nan)), "BTC>200d": lambda d: bool(bc.get(d, np.nan) > ma200.get(d, np.nan)), "BTC20d>0": lambda d: bool(r20.get(d, np.nan) > 0)}
    # breadth proxy per day: coins whose close fell >= 5 % versus the previous close
    cnt = collections.Counter()
    for m, (D, cost) in ad.items():
        r = D["c"].pct_change().values
        for d, x in zip(D["d"].values, r):
            if x <= -0.05:
                cnt[int(d)] += 1
    prepped = {m: (M.prep(D), cost) for m, (D, cost) in ad.items()}
    exits = {"c>MA5": (None, None, 10, True), "T4/S10/10d": (10, 4, 10, False), "T6/S10/10d": (10, 6, 10, False), "T3/S8/5d": (8, 3, 5, False)}
    results = {}
    for thr, trend, bname, brd, lim, xname in itertools.product((5, 10, 15), ("none", 50, 150, 200), btcf, ("none", "b6"), (0, 1, 2), exits):
        stop, tgt, hold, usema = exits[xname]
        tr_all = []
        for m, (D, cost) in prepped.items():
            c = D["c"]
            ent = (D["rsi2"] < thr)
            if trend != "none":
                ent = ent & (c > D["ma%d" % trend])
            ent = ent.fillna(False).values
            okd = np.array([btcf[bname](int(d)) and (brd == "none" or cnt.get(int(d), 0) >= 6) for d in D["d"].values])
            exf = (c > D["ma5"]).fillna(False).values if usema else None
            for t in engine2(D, cost, ent, exf, stop, tgt, hold, okd, lim):
                t["m"] = m; tr_all.append(t)
        results[(thr, trend, bname, brd, lim, xname)] = tr_all
    t_all = sorted(x["t0"] for v in results.values() for x in v)
    cuts = (t_all[len(t_all) // 3], t_all[2 * len(t_all) // 3])
    rows = []
    for key, tr in results.items():
        if len(tr) < 60:
            continue
        th = []
        for k in range(3):
            xs_ = [x["r"] for x in tr if (k == 0 and x["t0"] < cuts[0]) or (k == 1 and cuts[0] <= x["t0"] < cuts[1]) or (k == 2 and x["t0"] >= cuts[1])]
            th.append(statistics.mean(xs_) if len(xs_) >= 15 else float("nan"))
        r = [x["r"] for x in tr]
        rows.append((statistics.mean(r), len(r), 100 * sum(1 for x in r if x > 0) / len(r), th, key))
    robust = [x for x in rows if x[1] >= 120 and all(v > 0 for v in x[3]) and not any(np.isnan(v) for v in x[3])]
    print("combinations %d (with >= 60 trades %d); robust (n >= 120, all three thirds positive): %d" % (len(results), len(rows), len(robust)))
    print("   thr trend  BTC       breadth limit exit        n   win%   mean%  thirds")
    for mean, n, win, th, key in sorted(robust, key=lambda x: -min(x[3]))[:25]:
        print("   %-3s %-6s %-9s %-7s %-5s %-11s %4d %5.0f%% %+6.2f  %+.2f / %+.2f / %+.2f" % (key[0], key[1], key[2], key[3], key[4], key[5], n, win, mean, *th))
    print()
    print("neighbourhood check of the single ingredients (mean over ALL combinations that contain them, robust or not):")
    for pos, nm in ((0, "RSI2 threshold"), (1, "coin trend average"), (2, "BTC filter"), (3, "breadth block"), (4, "limit % below the close"), (5, "exit")):
        agg = collections.defaultdict(list)
        for mean, n, win, th, key in rows:
            agg[key[pos]].append(mean)
        print("   %-24s %s" % (nm, "  ".join("%s: %+.2f%% (%d combos)" % (k, statistics.mean(v), len(v)) for k, v in agg.items())))
    pickle.dump({k: v for k, v in results.items()}, open(os.path.join(W, "capnew_trades.pkl"), "wb"))
    if robust:
        best = max(robust, key=lambda x: min(x[3]))
        key = best[4]
        tr = sorted(results[key], key=lambda x: x["t0"])
        busy = {}; open_ = []; taken = []; perday = collections.Counter()
        for x in tr:
            if perday[x["t0"] // 86400] >= 2:
                continue
            open_ = [o_ for o_ in open_ if o_ > x["t0"]]
            if len(open_) >= 4:
                continue
            open_.append(x["t1"]); perday[x["t0"] // 86400] += 1; taken.append(dict(x, pnl=50.0 * x["r"] / 100))
        by = collections.OrderedDict()
        for x in taken:
            d = dt.datetime.fromtimestamp(x["t0"], dt.timezone.utc)
            by.setdefault((d.year, d.month), []).append(x)
        print()
        print("BEST ROBUST: RSI2 < %s, coin above MA %s, %s, breadth %s, limit %s %%, exit %s" % key)
        print("| year-month | trades | win (net>0) | loss | sum net % | P&L on seed 200 (25 %% per trade) |\n|---|---|---|---|---|---|")
        fk, lk = min(by), max(by); tot = [0, 0, 0, 0.0, 0.0]
        for y in range(fk[0], lk[0] + 1):
            ys = [0, 0, 0, 0.0, 0.0]
            for mo in range(1, 13):
                if (y, mo) < fk or (y, mo) > lk:
                    continue
                xs_ = by.get((y, mo), [])
                row = [len(xs_), sum(1 for x in xs_ if x["r"] > 0), sum(1 for x in xs_ if x["r"] <= 0), sum(x["r"] for x in xs_), sum(x["pnl"] for x in xs_)]
                print("| %d-%02d | %d | %d | %d | %+.2f | %+.2f |" % (y, mo, *row))
                ys = [a + b for a, b in zip(ys, row)]
            print("| **%d** | %d | %d | %d | %+.2f | **%+.2f** |" % (y, *ys))
            tot = [a + b for a, b in zip(tot, ys)]
        print("| **all** | %d | %d | %d | %+.2f | **%+.2f** |" % tuple(tot))
        print("win %.0f %%, P&L on seed 200 = %+.1f %%" % (100 * tot[1] / max(1, tot[0]), 100 * tot[4] / 200))


if __name__ == "__main__":
    main()
