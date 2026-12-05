"""2026-12-05 (owner: 'all coins move with BTC; the app labels every coin BTC-unrelated; find the BTC bottom, or build the portfolio from coins that follow / oppose / ignore BTC').
Data: ~2 years of Upbit hourly candles (fetch2y.py), 60 coins, Binance taker flow for BTC. Env ARTITRADE_ANALYSIS_WORK (2-year dir), ARTITRADE_LEDGER_ROOT.
A. per coin: correlation / beta of hourly returns to BTC over the last 180 days and in each half (stability); how the app's current rule (|coin| >= 3 x |BTC| in a BTC bar that moved >= 2 %) would label it on 60-min bars.
B. ledger hedge test: result of the 326 positions minus beta x the BTC move over the position's own hold (a perfectly BTC-hedged book): mean, spread, win share.
C. BTC bottom candidates (pre-listed, not searched): forward 1 / 3 / 7 day BTC return after each signal against the unconditional average."""
import os, sys, json, glob, statistics, math, bisect, collections, datetime as dt
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
W = os.environ.get("ARTITRADE_ANALYSIS_WORK", "/tmp/claude-0/ana2y")


def series(m):
    rows = json.load(open(os.path.join(W, "edge", "60m", m + ".json")))
    return {r[0]: r[4] for r in rows}, rows


def part_a():
    btc, _ = series("KRW-BTC")
    ts = sorted(btc)
    t_end = ts[-1]
    out = []
    for f in sorted(glob.glob(os.path.join(W, "edge", "60m", "KRW-*.json"))):
        m = os.path.basename(f)[:-5]
        if m == "KRW-BTC":
            continue
        c, rows = series(m)
        x = []; y = []; xt = []
        for t in ts:
            if t < t_end - 180 * 86400:
                continue
            p = t - 3600
            if p in btc and t in btc and p in c and t in c:
                x.append(btc[t] / btc[p] - 1); y.append(c[t] / c[p] - 1); xt.append(t)
        if len(x) < 2000:
            continue
        x = np.array(x); y = np.array(y)
        cor = float(np.corrcoef(x, y)[0, 1]); beta = float(np.cov(x, y)[0, 1] / np.var(x, ddof=1))
        h = len(x) // 2
        c1 = float(np.corrcoef(x[:h], y[:h])[0, 1]); c2 = float(np.corrcoef(x[h:], y[h:])[0, 1])
        # the app's rule on 60-min bars: BTC bar >= 2 %: coin >= 3x and same direction -> FOLLOW, opposite -> OPPOSITE, else UNRELATED
        labs = collections.Counter()
        for a, b in zip(x, y):
            if abs(a) >= 0.02:
                if abs(b) < 3 * abs(a):
                    labs["UNRELATED"] += 1
                else:
                    labs["FOLLOW" if (a > 0) == (b > 0) else "OPPOSITE"] += 1
        big = [(a, b) for a, b in zip(x, y) if abs(a) >= 0.01]
        same = sum(1 for a, b in big if (a > 0) == (b > 0)) / max(1, len(big))
        out.append((m, cor, beta, c1, c2, labs, same, len(big)))
    return out


def main():
    res = part_a()
    cors = [r[1] for r in res]
    print("A. %d coins, hourly returns of the last 180 days vs BTC" % len(res))
    print("   correlation: median %.2f, min %.2f, max %.2f; beta: median %.2f; correlation below 0.3: %d coins, below 0.5: %d, negative: %d" % (statistics.median(cors), min(cors), max(cors), statistics.median(r[2] for r in res), sum(1 for c in cors if c < 0.3), sum(1 for c in cors if c < 0.5), sum(1 for c in cors if c < 0)))
    tiers = collections.Counter("strong follow (corr >= 0.7)" if r[1] >= 0.7 else "follow (0.5-0.7)" if r[1] >= 0.5 else "weak (0.3-0.5)" if r[1] >= 0.3 else "unrelated (< 0.3)" for r in res)
    print("   by correlation: %s" % dict(tiers))
    tot = collections.Counter()
    for r in res:
        tot.update(r[5])
    ncoin = collections.Counter()
    for r in res:
        n = sum(r[5].values())
        if n >= 3:
            ncoin[max(r[5], key=lambda k: (r[5][k], k))] += 1
    print("   the app's rule (|coin| >= 3x|BTC| in a BTC bar >= 2 %%): observations %s; coin labels by majority %s (coins with >= 3 observations)" % (dict(tot), dict(ncoin)))
    print("   share of coin hours moving in BTC's direction when BTC moved >= 1 %% in the hour: median %.0f %%" % (100 * statistics.median(r[6] for r in res)))
    print("   most independent 8 coins (correlation, beta, correlation in the first / second half of the 180 days):")
    for r in sorted(res, key=lambda r: r[1])[:8]:
        print("      %-12s corr %.2f beta %.2f (halves %.2f / %.2f)" % (r[0], r[1], r[2], r[3], r[4]))
    print("   most BTC-like 5 coins:")
    for r in sorted(res, key=lambda r: -r[1])[:5]:
        print("      %-12s corr %.2f beta %.2f" % (r[0], r[1], r[2]))
    # B hedge on ledger
    import load as L
    btc, rows = series("KRW-BTC")
    bts = sorted(btc)
    def px(t):
        i = bisect.bisect_right(bts, t) - 1
        return btc[bts[i]]
    P = [p for p in L.all_coin() if not (p["src"] == "coin_ma" and len(p["sells"]) > 20)]
    xs = []; ys = []
    for p in P:
        if p["exit_t"] > p["entry_t"]:
            xs.append(100 * (px(p["exit_t"]) / px(p["entry_t"]) - 1)); ys.append(p["ret"])
    xs = np.array(xs); ys = np.array(ys)
    beta = float(np.cov(xs, ys)[0, 1] / np.var(xs, ddof=1))
    print()
    print("B. ledger (n %d positions): raw mean result %+.2f %%, win %.0f %%, std %.2f; BTC move over the holds: mean %+.2f %%" % (len(ys), ys.mean(), 100 * (ys > 0).mean(), ys.std(), xs.mean()))
    for h in (0.5, 0.79, 1.0):
        r = ys - h * xs
        print("   hedged with a BTC short of %.2f x the position (no fee / funding): mean %+.2f %%, win %.0f %%, std %.2f (vs raw %.2f)" % (h, r.mean(), 100 * (r > 0).mean(), r.std(), ys.std()))
    # C bottoms
    print()
    print("C. BTC bottom candidates (daily decisions at the 09:00 KST close; forward return of BTC in KRW)")
    bn = json.load(open(os.path.join(W, "binance1h", "BTC.json")))
    bflow = {r[0]: (r[5] - r[6], r[6], r[5]) for r in bn}
    days = sorted({t // 86400 for t in bts})
    closes = {}
    for t in bts:
        closes[t] = btc[t]
    def c_at(t):
        return closes.get(t)
    recs = []
    for d in days:
        t = d * 86400
        if any((t - 3600 * k) not in closes for k in (1, 25, 169)) or (t + 7 * 86400 - 3600) not in closes:
            continue
        c1 = closes[t - 3600]
        r24 = 100 * (c1 / closes[t - 25 * 3600] - 1)
        hi30 = max((closes[t - 3600 * k] for k in range(1, 24 * 30, 6) if (t - 3600 * k) in closes), default=c1)
        dd30 = 100 * (c1 / hi30 - 1)
        sell24 = sum(bflow.get(t - 3600 * k, (0, 0, 0))[0] for k in range(1, 25)); buy24 = sum(bflow.get(t - 3600 * k, (0, 0, 0))[1] for k in range(1, 25)); q24 = sum(bflow.get(t - 3600 * k, (0, 0, 0))[2] for k in range(1, 25))
        net6 = sum(bflow.get(t - 3600 * k, (0, 0, 0))[1] - bflow.get(t - 3600 * k, (0, 0, 0))[0] for k in range(1, 7))
        prev = []
        for j in range(1, 21):
            s = sum(bflow.get(t - 86400 * j - 3600 * k, (0, 0, 0))[0] for k in range(1, 25))
            if s > 0:
                prev.append(s)
        mult = (sell24 - buy24) / (sum(prev) / len(prev)) if (sell24 - buy24) > 0 and len(prev) >= 5 else 0.0
        fwd = [100 * (closes[t + h * 86400 - 3600] / c1 - 1) for h in (1, 3, 7)]
        recs.append(dict(d=d, r24=r24, dd30=dd30, mult=mult, net6=net6, buyshare=buy24 / q24 if q24 else 0.5, fwd=fwd))
    allf = [np.mean([r["fwd"][i] for r in recs]) for i in range(3)]
    print("   unconditional ( %d days): mean forward return 1d %+.2f %%, 3d %+.2f %%, 7d %+.2f %%" % (len(recs), *allf))
    sigs = [
        ("BTC fell >= 3 % in 24 h", lambda r: r["r24"] <= -3),
        ("BTC fell >= 3 % AND last 6 h aggressive buyers dominate", lambda r: r["r24"] <= -3 and r["net6"] > 0),
        ("BTC net taker dump >= 2x normal AND last 6 h buyers dominate", lambda r: r["mult"] >= 2 and r["net6"] > 0),
        ("BTC 10 %+ below its 30-day high", lambda r: r["dd30"] <= -10),
        ("BTC 10 %+ below the 30-day high AND last 6 h buyers dominate", lambda r: r["dd30"] <= -10 and r["net6"] > 0),
        ("taker buy share of 24 h <= 46 %", lambda r: r["buyshare"] <= 0.46),
    ]
    for lab, f in sigs:
        g = [r for r in recs if f(r)]
        if len(g) < 8:
            print("   %-62s n %d (too few)" % (lab, len(g))); continue
        m = [np.mean([r["fwd"][i] for r in g]) for i in range(3)]
        up = [100 * np.mean([r["fwd"][i] > 0 for r in g]) for i in range(3)]
        clusters = 1 + sum(1 for a, b in zip(g, g[1:]) if b["d"] - a["d"] > 3)
        print("   %-62s n %3d (%d separate episodes): 1d %+.2f %% (up %.0f %%), 3d %+.2f %% (up %.0f %%), 7d %+.2f %% (up %.0f %%)" % (lab, len(g), clusters, m[0], up[0], m[1], up[1], m[2], up[2]))


if __name__ == "__main__":
    os.environ.setdefault("ARTITRADE_LEDGER_ROOT", "/tmp/claude-0/err1204/restored")
    main()
