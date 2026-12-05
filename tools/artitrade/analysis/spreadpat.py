"""2026-12-05 (owner: "after my buys the price plunges or surges - what common pattern does the SPREAD show BEFORE it?"):
data = the app's own best bid / ask observations (AI_RESEARCH_V040.best_book_observations_v058: 78-80 coins, a quote every ~2 s, two exports: 12-05 08:26-09:57 and 13:46-15:18 KST).
At every sample time t (each coin, every 30 s) the BEFORE window [t-120 s, t] gives: spread now / the coin's median spread, mean and max spread of the window, the change against the window before, number of quote updates, how the spread
widened (ask moved up vs bid moved down), the 60 s drift and the window's own range (volatility control). The OUTCOME is the next 5 minutes of the mid price: SURGE = max rise >= +1 %, PLUNGE = max fall <= -1 %.
Output per feature: P(event) in the top / bottom tenth against the base rate (lift), separately for the two periods (a real pattern keeps its sign), and the same inside volatility groups (spread widens with volatility itself),
and, among the big movers only, whether the feature separates UP from DOWN. Args: paths of the two AI_RESEARCH databases."""
import sys, sqlite3, statistics, collections, bisect, math


def load(paths):
    periods = []
    for p in paths:
        cx = sqlite3.connect("file:%s?mode=ro&immutable=1" % p, uri=True)
        by = collections.defaultdict(list)
        for s, t, b, a in cx.execute("select symbol,quote_ms,bid,ask from best_book_observations_v058 where bid>0 and ask>=bid order by symbol,quote_ms"):
            by[s].append((t, b, a))
        periods.append(by)
    return periods


def build(by):
    med = {s: statistics.median(200 * (a - b) / (a + b) for _, b, a in v) for s, v in by.items()}
    recs = []
    for s, v in by.items():
        if len(v) < 200 or med[s] <= 0:
            continue
        ts = [x[0] for x in v]
        mid = [(x[1] + x[2]) / 2 for x in v]
        sp = [200 * (x[2] - x[1]) / (x[2] + x[1]) for x in v]
        t = ts[0] + 300000
        while t < ts[-1] - 300000:
            i = bisect.bisect_right(ts, t) - 1
            i0 = bisect.bisect_left(ts, t - 120000); ip = bisect.bisect_left(ts, t - 240000); i60 = bisect.bisect_right(ts, t - 60000) - 1
            j = bisect.bisect_right(ts, t + 300000)
            if i - i0 >= 8 and i0 - ip >= 8 and j - i >= 8:
                w = range(i0, i + 1)
                m0 = mid[i]
                out_up = max(mid[i:j]) / m0 - 1
                out_dn = min(mid[i:j]) / m0 - 1
                widen_ask = (v[i][2] - v[i0][2]) / m0 * 100          # ask moved up (sellers stepped back)
                widen_bid = (v[i0][1] - v[i][1]) / m0 * 100          # bid moved down (buyers stepped back)
                f = {
                    "spread now (x coin median)": sp[i] / med[s],
                    "spread mean of window (x median)": statistics.mean(sp[k] for k in w) / med[s],
                    "spread max of window (x median)": max(sp[k] for k in w) / med[s],
                    "spread change vs the window before (x median)": (statistics.mean(sp[k] for k in w) - statistics.mean(sp[k] for k in range(ip, i0))) / med[s],
                    "quote updates in window (x previous window)": (i - i0 + 1) / max(1, i0 - ip),
                    "ask moved up (%)": widen_ask,
                    "bid moved down (%)": widen_bid,
                    "spread wide because ask up minus bid down (%)": widen_ask - widen_bid,
                    "60 s drift of the mid (%)": 100 * (m0 / mid[i60] - 1) if i60 >= 0 else 0.0,
                }
                rng = (max(mid[k] for k in w) - min(mid[k] for k in w)) / m0 * 100
                recs.append((t, s, f, rng, out_up * 100, out_dn * 100))
            t += 30000
    return recs


def quant(vals, q):
    vs = sorted(vals)
    return vs[min(len(vs) - 1, int(q * len(vs)))]


def main(paths):
    periods = [build(b) for b in load(paths)]
    names = list(periods[0][0][2].keys())
    for k, recs in enumerate(periods):
        up = sum(1 for r in recs if r[4] >= 1.0); dn = sum(1 for r in recs if r[5] <= -1.0)
        print("period %d: %d windows, SURGE (>= +1 %% within 5 min) %.1f %%, PLUNGE (<= -1 %%) %.1f %%, both %.1f %%" % (k + 1, len(recs), 100 * up / len(recs), 100 * dn / len(recs), 100 * sum(1 for r in recs if r[4] >= 1.0 and r[5] <= -1.0) / len(recs)))
    print()
    print("lift = P(event | feature in the top tenth) / P(event); lift_lo = same for the bottom tenth.  Columns: period 1 | period 2 (a real effect has the same sign in both)")
    for ev, idx, test in (("SURGE (+1 % in 5 min)", 4, lambda x: x >= 1.0), ("PLUNGE (-1 % in 5 min)", 5, lambda x: x <= -1.0)):
        print("== %s" % ev)
        for n in names:
            line = "   %-48s" % n
            for recs in periods:
                base = sum(1 for r in recs if test(r[idx])) / len(recs)
                vals = [r[2][n] for r in recs]
                hi, lo = quant(vals, 0.9), quant(vals, 0.1)
                top = [r for r in recs if r[2][n] >= hi]; bot = [r for r in recs if r[2][n] <= lo]
                p_hi = sum(1 for r in top if test(r[idx])) / max(1, len(top)); p_lo = sum(1 for r in bot if test(r[idx])) / max(1, len(bot))
                line += " | top %.2f / bottom %.2f" % (p_hi / base if base else float("nan"), p_lo / base if base else float("nan"))
            print(line)
    print()
    print("Inside the same pre-window volatility (terciles of the window's own range): lift of the top tenth of 'spread max of window (x median)' and 'spread change'")
    for n in ("spread max of window (x median)", "spread change vs the window before (x median)"):
        for ev, idx, test in (("SURGE", 4, lambda x: x >= 1.0), ("PLUNGE", 5, lambda x: x <= -1.0)):
            line = "   %-46s %-6s" % (n, ev)
            for recs in periods:
                rs = sorted(recs, key=lambda r: r[3]); t3 = len(rs) // 3
                cells = []
                for grp in (rs[:t3], rs[t3:2 * t3], rs[2 * t3:]):
                    base = sum(1 for r in grp if test(r[idx])) / len(grp)
                    hi = quant([r[2][n] for r in grp], 0.9)
                    top = [r for r in grp if r[2][n] >= hi]
                    p = sum(1 for r in top if test(r[idx])) / max(1, len(top))
                    cells.append("%.2f" % (p / base if base else float("nan")))
                line += " | calm/mid/volatile lift " + "/".join(cells)
            print(line)
    print()
    print("Among the BIG MOVERS only (a surge or a plunge happened, not both): does a feature tell UP from DOWN?  share of surges in the top / bottom tenth (all movers: share %)")
    for k, recs in enumerate(periods):
        mov = [r for r in recs if (r[4] >= 1.0) != (r[5] <= -1.0)]
        share = sum(1 for r in mov if r[4] >= 1.0) / len(mov)
        line = "   period %d (%d movers, surge share %.2f):" % (k + 1, len(mov), share)
        for n in names:
            vals = [r[2][n] for r in mov]; hi, lo = quant(vals, 0.9), quant(vals, 0.1)
            a = [r for r in mov if r[2][n] >= hi]; b = [r for r in mov if r[2][n] <= lo]
            line += "\n      %-48s top %.2f  bottom %.2f" % (n, sum(1 for r in a if r[4] >= 1.0) / max(1, len(a)), sum(1 for r in b if r[4] >= 1.0) / max(1, len(b)))
        print(line)


if __name__ == "__main__":
    main(sys.argv[1:])
