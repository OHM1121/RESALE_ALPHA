"""2026-12-05 (owner: shorts on BYBIT perpetuals WITH funding). Data: Binance USDT-M perpetual 1-hour klines and the REALISED 8-hourly funding of 60 coins, 2024-09 .. 2026-11 (fetchperp.py); Bybit's own history is blocked here, and the price proxy was checked against Bybit's tick file
(ALGOUSDT 2026-12-03, 24 hourly bars: mean |close difference| 0.034 %, max 0.117 %). Short P&L = -(exit/entry - 1) + the sum of the funding rates paid TO the short while it is open (positive funding = longs pay shorts) - costs:
perp taker fee 0.055 % per side + 0.05 % slippage per side = 0.21 % round trip (stress x1.5 printed).
Rules = the mirror of the long pullback (capshort.py) on perp daily bars (UTC day): RSI(2) > T (85 / 90 / 95), the coin below its MA50 / MA150 (or no trend filter), BTC perp below its 50-day / 200-day average, breadth block (>= 6 of the 60 coins up >= 5 % that day or none),
resting sell limit 0 / 1 / 2 % above the signal close (the next day's high must trade through it by 0.4 %), stop 10 % / 15 % above the entry or none, exit when the close falls below MA5, max 10 days. Robust = all three chronological thirds positive and n >= 80 AFTER funding and costs.
Env ARTITRADE_ANALYSIS_WORK2 / ARTITRADE_ANALYSIS_WORK = the 2-year dir."""
import os, sys, json, bisect, statistics, collections, itertools, datetime as dt
import numpy as np
import pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
os.environ.setdefault("ARTITRADE_ANALYSIS_WORK", "/tmp/claude-0/ana2y")
import capmasters as M
W2 = os.environ.get("ARTITRADE_ANALYSIS_WORK2", "/tmp/claude-0/ana2y")
COST = 0.21


def load_perp():
    out = {}
    d = os.path.join(W2, "perp")
    for f in sorted(os.listdir(d)):
        if not f.endswith("_1h.json"):
            continue
        coin = f[:-8]
        obj = json.load(open(os.path.join(d, f))); rows = obj["rows"]
        fund = json.load(open(os.path.join(d, coin + "_fund.json")))
        df = pd.DataFrame(rows, columns=["t", "o", "h", "l", "c", "v", "tb"])
        df["d"] = df["t"] // 86400
        g = df.groupby("d")
        D = pd.DataFrame({"o": g["o"].first(), "h": g["h"].max(), "l": g["l"].min(), "c": g["c"].last(), "v": g["v"].sum(), "k": g["t"].count()})
        D = D[D["k"] >= 20].reset_index()
        ft = [x[0] for x in fund]; fr = [x[1] for x in fund]
        out[coin] = (D, ft, fr)
    return out


def funding_sum(ft, fr, t_in, t_out):
    i = bisect.bisect_right(ft, t_in); j = bisect.bisect_right(ft, t_out)
    return 100 * sum(fr[i:j])


def eng(D, ft, fr, entry, ok, lim, stop, with_funding=True, cost=COST, through=0.4, hold=10):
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
                res = (max(st, o[j]) if j > j0 else st, j, 43200); break
            if j > j0 and c[j - 1] < ma5[j - 1]:
                res = (o[j], j, 0); break
        if res is None:
            j = min(n, j0 + hold) - 1; res = (c[j], j, 86400)
        px, j, off = res
        t_in = int(dd[j0]) * 86400 + 43200 if lim else int(dd[j0]) * 86400
        t_out = int(dd[j]) * 86400 + off
        fund = funding_sum(ft, fr, t_in, t_out) if with_funding else 0.0
        tr.append(dict(t0=int(dd[j0]) * 86400, t1=int(dd[j]) * 86400, r=-100 * (px / e - 1) + fund - cost, fund=fund))
        free = j + 1
    return tr


def main():
    perp = load_perp()
    print("perp coins loaded: %d" % len(perp))
    btcD = perp["BTC"][0].set_index("d"); bc = btcD["c"]
    ma200 = bc.rolling(200).mean(); ma50 = bc.rolling(50).mean()
    bf = {"BTC<50d": lambda d: bool(bc.get(d, np.nan) < ma50.get(d, np.nan)), "BTC<200d": lambda d: bool(bc.get(d, np.nan) < ma200.get(d, np.nan))}
    up = collections.Counter()
    for coin, (D, ft, fr) in perp.items():
        r = D["c"].pct_change().values
        for d, x in zip(D["d"].values, r):
            if x >= 0.05:
                up[int(d)] += 1
    prepped = {coin: (M.prep(D), ft, fr) for coin, (D, ft, fr) in perp.items()}
    # funding summary
    allf = [x for coin, (D, ft, fr) in perp.items() for x in fr]
    print("realised 8h funding of all coins and months: mean %+.4f %%, median %+.4f %%, share of payments > 0: %.0f %%" % (100 * statistics.mean(allf), 100 * statistics.median(allf), 100 * sum(1 for x in allf if x > 0) / len(allf)))
    res = {}
    for thr, trend, bn, brd, lim, stop in itertools.product((85, 90, 95), ("none", 50, 150), bf, ("none", "u6"), (0, 1, 2), (None, 10, 15)):
        tr = []; tr_nf = []
        okc = {}
        for coin, (D, ft, fr) in prepped.items():
            c = D["c"]
            ent = (D["rsi2"] > thr)
            if trend != "none":
                ent = ent & (c < D["ma%d" % trend])
            ent = ent.fillna(False).values
            okd = np.array([bf[bn](int(d)) and (brd == "none" or up.get(int(d), 0) >= 6) for d in D["d"].values])
            for t in eng(D, ft, fr, ent, okd, lim, stop):
                t["m"] = coin; tr.append(t)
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
        rows.append((statistics.mean(r), len(r), 100 * sum(1 for x in r if x > 0) / len(r), th, key, statistics.mean(x["fund"] for x in tr)))
    rob = [x for x in rows if x[1] >= 80 and all((not np.isnan(v)) and v > 0 for v in x[3])]
    print("combinations %d, >= 40 trades %d, robust (n >= 80, three thirds positive after funding and costs) %d" % (len(res), len(rows), len(rob)))
    print("   RSI2> trend  BTC      breadth limit stop     n   win%  mean%  funding%/trade  thirds")
    for mean, n, win, th, key, fnd in sorted(rob, key=lambda x: -min(x[3]))[:15]:
        print("   %-5s %-5s %-8s %-7s %-5s %-5s %4d %4.0f%% %+6.2f %+6.2f   %+.2f / %+.2f / %+.2f" % (*key, n, win, mean, fnd, *th))
    print("ingredient means over all combinations:")
    for pos, nm in ((0, "RSI2 above"), (1, "coin trend"), (2, "BTC"), (3, "breadth"), (4, "limit % above"), (5, "stop %")):
        agg = collections.defaultdict(list)
        for mean, n, win, th, key, fnd in rows:
            agg[key[pos]].append(mean)
        print("   %-14s %s" % (nm, "  ".join("%s: %+.2f%% (%d)" % (k, statistics.mean(v), len(v)) for k, v in agg.items())))
    print("mean funding per trade over all combinations: %+.3f %%" % statistics.mean(x[5] for x in rows))
    import pickle
    pickle.dump(res, open(os.path.join(W2, "capshort2_trades.pkl"), "wb"))
    if rob:
        best = max(rob, key=lambda x: min(x[3]))
        key = best[4]; tr = sorted(res[key], key=lambda x: x["t0"])
        open_ = []; perday = collections.Counter(); taken = []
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
        print("BEST ROBUST SHORT: RSI2 > %s, coin below MA %s, %s, breadth %s, limit %s %% above, stop %s" % key)
        print("| year-month | trades | win | loss | sum net % (incl. funding) | funding % | P&L on seed 200 (25 %% per trade, 1x) |\n|---|---|---|---|---|---|---|")
        fk, lk = min(by), max(by); tot = [0, 0, 0, 0.0, 0.0, 0.0]
        for y in range(fk[0], lk[0] + 1):
            ys = [0, 0, 0, 0.0, 0.0, 0.0]
            for mo in range(1, 13):
                if (y, mo) < fk or (y, mo) > lk:
                    continue
                xs_ = by.get((y, mo), [])
                row = [len(xs_), sum(1 for x in xs_ if x["r"] > 0), sum(1 for x in xs_ if x["r"] <= 0), sum(x["r"] for x in xs_), sum(x["fund"] for x in xs_), sum(x["pnl"] for x in xs_)]
                print("| %d-%02d | %d | %d | %d | %+.2f | %+.2f | %+.2f |" % (y, mo, *row))
                ys = [a + b for a, b in zip(ys, row)]
            print("| **%d** | %d | %d | %d | %+.2f | %+.2f | **%+.2f** |" % (y, *ys))
            tot = [a + b for a, b in zip(tot, ys)]
        print("| **all** | %d | %d | %d | %+.2f | %+.2f | **%+.2f** |" % tuple(tot))
        print("win %.0f %%, P&L on seed 200 = %+.1f %%; worst single trade %+.1f %%" % (100 * tot[1] / max(1, tot[0]), 100 * tot[5] / 200, min(x["r"] for x in taken)))
        # stress: cost x1.5 and no funding
        for lab, kw in (("cost x1.5 (0.315 %)", dict(cost=COST * 1.5)), ("without funding (what the Upbit proxy showed)", dict(with_funding=False))):
            tr2 = []
            thr, trend, bn, brd, lim, stop = key
            for coin, (D, ft, fr) in prepped.items():
                c = D["c"]; ent = (D["rsi2"] > thr)
                if trend != "none":
                    ent = ent & (c < D["ma%d" % trend])
                okd = np.array([bf[bn](int(d)) and (brd == "none" or up.get(int(d), 0) >= 6) for d in D["d"].values])
                tr2 += eng(D, ft, fr, ent.fillna(False).values, okd, lim, stop, **kw)
            print("   stress %-46s n %d mean %+.2f %% win %.0f %%" % (lab, len(tr2), statistics.mean(x["r"] for x in tr2), 100 * sum(1 for x in tr2 if x["r"] > 0) / len(tr2)))


if __name__ == "__main__":
    main()
