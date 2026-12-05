"""capassemble2.py follow-up: 41 rules passed the 'positive in all three thirds' screen against 0-1 by chance. Almost all contain MARKET BREADTH (>= 6 of the ~60 coins down >= 5 % in 24 h) + a limit entry 2 % below the close.
Because one market-wide sell-off day produces the same signal on many coins at once, n is inflated: here the honest numbers = distinct DAYS, per-day average, and a capital-limited simulation (at most 2 new trades a day, the most oversold coins first, one position per coin, at most 4 open,
25 % of a seed of 200 per trade, no compounding) with the year / month table. Reads <WORK>/assemble_cache.pkl. Env ARTITRADE_ANALYSIS_WORK. Args: rule name (default all)."""
import os, sys, pickle, collections, datetime as dt, statistics
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import capassemble as A
WORK = A.WORK


def col(entry, T, S_, H):
    ei = [e[0] for e in A.ENTRIES].index(entry)
    xi = A.EXITS.index((T, S_, H * 24))
    return ei, xi


RULES = {
    "R0 every day (no condition)": ([], ("lim2", 4, 12, 16)),
    "R1 breadth>=6": ([("breadth (coins down>=5%)", ">=", 6.0)], ("lim2", 4, 12, 16)),
    "R2 breadth>=6 + dump>=1.33x": ([("breadth (coins down>=5%)", ">=", 6.0), ("net taker sell x (dump)", ">=", 1.33)], ("lim2", 4, 12, 16)),
    "R3 breadth>=6 + value>=1.3x": ([("breadth (coins down>=5%)", ">=", 6.0), ("value vs 20d mean x", ">=", 1.30)], ("lim2", 4, 12, 16)),
    "R4 breadth>=6 + BTC ret24<=-0.35": ([("breadth (coins down>=5%)", ">=", 6.0), ("BTC ret24 %", "<=", -0.35)], ("lim2", 8, 12, 4)),
    "R5 breadth>=6 + buy share<=0.47": ([("breadth (coins down>=5%)", ">=", 6.0), ("taker buy share 24h", "<=", 0.47)], ("lim2", 6, 12, 4)),
}


def run(name, conds, cdef, cache, per_day=2):
    t0, names, Xf, meta, R, K, X, F = cache
    ne = len(meta)
    ts = np.array([t0 + m[1] * 3600 for m in meta])
    m = np.ones(ne, bool)
    for fn, op, th in conds:
        fi = names.index(fn)
        m &= (Xf[:, fi] >= th) if op == ">=" else (Xf[:, fi] <= th)
    ei, xi = col(*cdef)
    r = R[:, ei, xi]
    ok = m & ~np.isnan(r)
    idx = np.where(ok)[0]
    days = collections.defaultdict(list)
    for e in idx:
        days[int(ts[e] // 86400)].append(e)
    edges = np.quantile(ts, [1 / 3, 2 / 3])
    print("== %s | %s, target +%d%%, stop -%d%%, time exit %dd" % (name, cdef[0], cdef[1], cdef[2], cdef[3]))
    ret24 = Xf[:, names.index("ret24 %")]
    print("   events %d on %d distinct days (%.0f%% of the %d days)" % (len(idx), len(days), 100 * len(days) / len({int(t // 86400) for t in ts}), len({int(t // 86400) for t in ts})))
    for k in range(3):
        ee = [e for e in idx if (ts[e] < edges[0]) == (k == 0) and ((ts[e] >= edges[0] and ts[e] < edges[1]) == (k == 1)) and ((ts[e] >= edges[1]) == (k == 2))]
        dd = collections.defaultdict(list)
        for e in ee:
            dd[int(ts[e] // 86400)].append(float(r[e]))
        if ee:
            print("   third %d: events %d, days %d, mean per event %+.2f%%, mean of day averages %+.2f%%, days with a loss average %d" % (k + 1, len(ee), len(dd), statistics.mean(float(r[e]) for e in ee), statistics.mean(statistics.mean(v) for v in dd.values()), sum(1 for v in dd.values() if statistics.mean(v) < 0)))
    taken = []; busy = {}; open_ = []
    for d in sorted(days):
        cand = sorted(days[d], key=lambda e: ret24[e])
        n_day = 0
        for e in cand:
            if n_day >= per_day:
                break
            mk = meta[e][0]
            t_in = t0 + int(F[e, ei]) * 3600; t_out = t0 + int(X[e, ei, xi]) * 3600
            if busy.get(mk, 0) > t_in:
                continue
            open_ = [o for o in open_ if o > t_in]
            if len(open_) >= 4:
                continue
            open_.append(t_out); busy[mk] = t_out; n_day += 1
            taken.append(dict(m=mk, t0=t_in, t1=t_out, k=int(K[e, ei, xi]), r=float(r[e]), pnl=50.0 * float(r[e]) / 100))
    by = collections.OrderedDict()
    for x in taken:
        d = dt.datetime.fromtimestamp(x["t0"], dt.timezone.utc)
        by.setdefault((d.year, d.month), []).append(x)
    if not taken:
        print("   no trades"); return
    tot = [0, 0, 0, 0, 0.0, 0.0]
    lines = []
    fk, lk = min(by), max(by)
    for y in range(fk[0], lk[0] + 1):
        ys = [0, 0, 0, 0, 0.0, 0.0]
        for mo in range(1, 13):
            if (y, mo) < fk or (y, mo) > lk:
                continue
            xs = by.get((y, mo), [])
            row = [len(xs), sum(1 for x in xs if x["k"] == 1), sum(1 for x in xs if x["k"] == -1), sum(1 for x in xs if x["k"] == 0), sum(x["r"] for x in xs), sum(x["pnl"] for x in xs)]
            lines.append("| %d-%02d | %d | %d | %d | %d | %+.2f | %+.2f |" % (y, mo, row[0], row[1], row[2], row[3], row[4], row[5]))
            ys = [p + q for p, q in zip(ys, row)]
        lines.append("| **%d** | %d | %d | %d | %d | %+.2f | **%+.2f** |" % (y, ys[0], ys[1], ys[2], ys[3], ys[4], ys[5]))
        tot = [p + q for p, q in zip(tot, ys)]
    lines.append("| **all** | %d | %d | %d | %d | %+.2f | **%+.2f** |" % (tot[0], tot[1], tot[2], tot[3], tot[4], tot[5]))
    # equity curve drawdown
    eq = 200.0; peak = 200.0; dd = 0.0
    for x in sorted(taken, key=lambda x: x["t1"]):
        eq += x["pnl"]; peak = max(peak, eq); dd = min(dd, (eq - peak) / peak)
    neg_months = sum(1 for v in by.values() if sum(x["pnl"] for x in v) < 0)
    print("   capital-limited (<= %d new trades a day, most oversold first, <= 4 open, 25%% of 200 each): %d trades, win %d / loss %d / draw %d, win/(win+loss) %.0f%%, mean %+.2f%%, P&L %+.1f on 200 (%+.1f%%), worst equity drop %.1f%%, losing months %d of %d" % (
        per_day, tot[0], tot[1], tot[2], tot[3], 100 * tot[1] / max(1, tot[1] + tot[2]), tot[4] / max(1, tot[0]), tot[5], 100 * tot[5] / 200, 100 * dd, neg_months, len(by)))
    return lines


def main(only=None):
    cache = pickle.load(open(os.path.join(WORK, os.environ.get("ASSEMBLE_CACHE", "assemble_cache.pkl")), "rb"))
    out = {}
    for name, (conds, cdef) in RULES.items():
        if only and not name.startswith(only):
            continue
        out[name] = run(name, conds, cdef, cache)
    if only and out.get(next(iter(out), None)):
        print("| year-month | trades | win | loss | draw | sum net % | P&L (seed 200) |\n|---|---|---|---|---|---|---|")
        print("\n".join(out[next(iter(out))]))


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else None)
