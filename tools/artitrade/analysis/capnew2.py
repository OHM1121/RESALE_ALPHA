"""capnew.py follow-up: stress the three most plausible configurations of the new strategy (RSI(2) pullback + BTC regime + market-wide sell-off + resting limit + Connors exit).
(1) fill realism: the limit counts as filled only if the day's low is THROUGH the limit by 0 / 0.4 / 1.0 % (queue-priority safety), +0.1 % extra on every exit; (2) capital-limited book (<= 2 new trades a day, <= 4 open, 25 % of 200 each, no compounding); (3) year / month table of the best configuration under the strictest fill that stays positive.
A  RSI2 < 15, no coin trend filter, BTC > 200-day, >= 6 coins down >= 5 % that day, limit 2 % below the close, exit close > MA5
B  RSI2 < 15, coin above MA150, BTC > 50-day, breadth, limit 2 %, exit close > MA5
C  RSI2 < 10, coin above MA50, BTC > 200-day, breadth, limit 1 %, exit close > MA5
Env ARTITRADE_ANALYSIS_WORK = the 2-year dir."""
import os, sys, statistics, collections, datetime as dt
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import capmasters as M

CFG = {"A": (15, "none", "BTC>200d", 2), "B": (15, 150, "BTC>50d", 2), "C": (10, 50, "BTC>200d", 1)}


def engine3(D, cost, entry, exitf, ok, lim, through, hold=10):
    o = D["o"].values; h = D["h"].values; l = D["l"].values; c = D["c"].values; dd = D["d"].values
    n = len(D); trades = []; free = 0
    for i in range(1, n - 2):
        if i < free or not entry[i] or not ok[i]:
            continue
        j0 = i + 1
        if dd[j0] - dd[i] != 1:
            continue
        lp = c[i] * (1 - lim / 100)
        if l[j0] > lp * (1 - through / 100):
            continue
        e = min(lp, o[j0])
        res = None
        for j in range(j0, min(n, j0 + hold)):
            if j > j0 and exitf[j - 1]:
                res = (o[j], j); break
        if res is None:
            j = min(n, j0 + hold) - 1
            res = (c[j], j)
        px, j = res
        trades.append(dict(t0=int(dd[j0]) * 86400, t1=int(dd[j]) * 86400, r=100 * (px / e - 1) - cost - 0.1))
        free = j + 1
    return trades


def book(tr):
    tr = sorted(tr, key=lambda x: x["t0"]); open_ = []; perday = collections.Counter(); taken = []
    for x in tr:
        if perday[x["t0"] // 86400] >= 2:
            continue
        open_ = [o_ for o_ in open_ if o_ > x["t0"]]
        if len(open_) >= 4:
            continue
        open_.append(x["t1"]); perday[x["t0"] // 86400] += 1; taken.append(dict(x, pnl=50.0 * x["r"] / 100))
    return taken


def main():
    ad = M.daily_all()
    btc = ad["KRW-BTC"][0].set_index("d"); bc = btc["c"]
    ma200 = bc.rolling(200).mean(); ma50 = bc.rolling(50).mean()
    btcf = {"BTC>50d": lambda d: bool(bc.get(d, np.nan) > ma50.get(d, np.nan)), "BTC>200d": lambda d: bool(bc.get(d, np.nan) > ma200.get(d, np.nan))}
    cnt = collections.Counter()
    for m, (D, cost) in ad.items():
        r = D["c"].pct_change().values
        for d, x in zip(D["d"].values, r):
            if x <= -0.05:
                cnt[int(d)] += 1
    prepped = {m: (M.prep(D), cost) for m, (D, cost) in ad.items()}
    out = {}
    for name, (thr, trend, bname, lim) in CFG.items():
        for through in (0.0, 0.4, 1.0):
            tr = []
            for m, (D, cost) in prepped.items():
                c = D["c"]
                ent = (D["rsi2"] < thr)
                if trend != "none":
                    ent = ent & (c > D["ma%d" % trend])
                ent = ent.fillna(False).values
                okd = np.array([btcf[bname](int(d)) and cnt.get(int(d), 0) >= 6 for d in D["d"].values])
                for t in engine3(D, cost, ent, (c > D["ma5"]).fillna(False).values, okd, lim, through):
                    t["m"] = m; tr.append(t)
            out[(name, through)] = tr
            r = [x["r"] for x in tr]
            tk = book(tr)
            pnl = sum(x["pnl"] for x in tk)
            allt = sorted(x["t0"] for x in tr)
            th = [statistics.mean([x["r"] for x in tr if lo <= x["t0"] < hi] or [float("nan")]) for lo, hi in ((0, allt[len(allt) // 3]), (allt[len(allt) // 3], allt[2 * len(allt) // 3]), (allt[2 * len(allt) // 3], 10 ** 12))]
            print("%s through %.1f%%: all signals n %3d win %2.0f%% mean %+.2f%% thirds %+.2f / %+.2f / %+.2f | capital-limited: %3d trades, P&L %+.1f on 200 (%+.1f%%)" % (name, through, len(r), 100 * sum(1 for x in r if x > 0) / len(r), statistics.mean(r), th[0], th[1], th[2], len(tk), pnl, 100 * pnl / 200))
    # table for the best config that still wins at through 0.4
    best = max(((k, v) for k, v in out.items() if k[1] == 0.4), key=lambda kv: sum(x["pnl"] for x in book(kv[1])))
    tk = book(best[1])
    by = collections.OrderedDict()
    for x in tk:
        d = dt.datetime.fromtimestamp(x["t0"], dt.timezone.utc)
        by.setdefault((d.year, d.month), []).append(x)
    print()
    print("YEAR / MONTH table of configuration %s with the limit traded THROUGH by 0.4 %% (+0.1 %% exit slippage), capital-limited:" % best[0][0])
    print("| year-month | trades | win | loss | sum net % | P&L on seed 200 |\n|---|---|---|---|---|---|")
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
