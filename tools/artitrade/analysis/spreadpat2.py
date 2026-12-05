"""2026-12-05 (owner: "look at the spread of the last 2 min AND the last 5 min; did the price then move >= 2 % (5-min strategies) / 3 % (30-min) / 4 % (60-min) within 1, 3, 5, 10 minutes? find the pattern").
Data = the app's own best bid / ask observations (AI_RESEARCH_V040.best_book_observations_v058, a quote every ~2 s) of FIVE separate ~1.5 h recordings (11-29, 11-30, 12-04, 12-05 x2).
Every 30 s per coin: BEFORE features from the last 2 min and last 5 min (spread now / mean / max as a multiple of the coin's own median spread, change against the window before, share of quotes with a wide spread),
control = the price range of the last 5 min (spread widens with volatility itself). OUTCOME for each horizon H in {1,3,5,10} min and threshold T in {2,3,4} %: UP = mid rises >= T within H, DOWN = falls >= T, MOVE = either.
Per feature: P(event | top tenth of the feature) / P(event) = lift, per recording; a real pattern keeps lift > 1 in (nearly) all five. Then the same inside price-range terciles and the direction split among the big movers. Args: AI_RESEARCH dbs."""
import sys, sqlite3, statistics, collections, bisect

HS = (1, 3, 5, 10)
TS = (2.0, 3.0, 4.0)


def load(path):
    cx = sqlite3.connect("file:%s?mode=ro&immutable=1" % path, uri=True)
    by = collections.defaultdict(list)
    for s, t, b, a in cx.execute("select symbol,quote_ms,bid,ask from best_book_observations_v058 where bid>0 and ask>=bid order by symbol,quote_ms"):
        by[s].append((t, b, a))
    return by


def window_stats(sp, ts, lo, hi):
    i0 = bisect.bisect_left(ts, lo)
    i1 = bisect.bisect_right(ts, hi)
    if i1 - i0 < 5:
        return None
    w = sp[i0:i1]
    return statistics.mean(w), max(w), i0, i1


def build(by):
    recs = []
    for s, v in by.items():
        if len(v) < 300:
            continue
        ts = [x[0] for x in v]
        sp = [200 * (x[2] - x[1]) / (x[2] + x[1]) for x in v]
        mid = [(x[1] + x[2]) / 2 for x in v]
        med = statistics.median(sp)
        if med <= 0:
            continue
        t = ts[0] + 600000
        while t < ts[-1] - 600000:
            i = bisect.bisect_right(ts, t) - 1
            w2 = window_stats(sp, ts, t - 120000, t)
            w2b = window_stats(sp, ts, t - 240000, t - 120000)
            w5 = window_stats(sp, ts, t - 300000, t)
            w5b = window_stats(sp, ts, t - 600000, t - 300000)
            if w2 and w2b and w5 and w5b:
                i5 = w5[2]
                m0 = mid[i]
                seg = mid[i5:i + 1]
                rng5 = (max(seg) - min(seg)) / m0 * 100
                wide5 = sum(1 for x in sp[i5:i + 1] if x >= 1.5 * med) / max(1, i + 1 - i5)
                f = {
                    "2min: spread now (x median)": sp[i] / med,
                    "2min: mean spread (x median)": w2[0] / med,
                    "2min: max spread (x median)": w2[1] / med,
                    "2min: change vs the 2 min before (x median)": (w2[0] - w2b[0]) / med,
                    "5min: mean spread (x median)": w5[0] / med,
                    "5min: max spread (x median)": w5[1] / med,
                    "5min: change vs the 5 min before (x median)": (w5[0] - w5b[0]) / med,
                    "5min: share of quotes with spread >= 1.5 x median": wide5,
                }
                out = {}
                for H in HS:
                    j = bisect.bisect_right(ts, t + H * 60000)
                    if j - i < 3 or ts[j - 1] < t + H * 60000 * 0.6:
                        out = None
                        break
                    out[H] = (100 * (max(mid[i:j]) / m0 - 1), 100 * (min(mid[i:j]) / m0 - 1))
                if out:
                    recs.append((s, f, rng5, out))
            t += 30000
    return recs


def q(vals, p):
    vs = sorted(vals)
    return vs[min(len(vs) - 1, int(p * len(vs)))]


def main(paths):
    pers = []
    for p in paths:
        pers.append(build(load(p)))
    names = list(pers[0][0][1].keys())
    print("recordings: %s windows" % [len(x) for x in pers])
    print()
    print("BASE RATE of a move (either direction) per horizon x threshold, per recording (%):")
    for H in HS:
        for T in TS:
            print("   within %2d min >= %.0f %%: %s" % (H, T, "  ".join("%5.2f" % (100 * sum(1 for r in recs if r[3][H][0] >= T or r[3][H][1] <= -T) / len(recs)) for recs in pers)))
    print()
    kinds = (("MOVE", lambda o, T: o[0] >= T or o[1] <= -T), ("UP", lambda o, T: o[0] >= T), ("DOWN", lambda o, T: o[1] <= -T))
    print("LIFT = P(event | feature in the top tenth)/P(event).  columns = recordings (11-29, 11-30, 12-04, 12-05 am, 12-05 pm); '+' = lift>1 in that recording.")
    summary = []
    for kn, test in kinds:
        for H in HS:
            for T in TS:
                bases = []
                for recs in pers:
                    bases.append(sum(1 for r in recs if test(r[3][H], T)) / len(recs))
                if min(bases) == 0:
                    continue
                for n in names:
                    lifts = []; evs = 0
                    for recs, b in zip(pers, bases):
                        vals = [r[1][n] for r in recs]
                        hi = q(vals, 0.9)
                        top = [r for r in recs if r[1][n] >= hi]
                        if not top:
                            lifts.append(0); continue
                        k = sum(1 for r in top if test(r[3][H], T))
                        evs += k
                        lifts.append(k / len(top) / b if b else 0)
                    pos = sum(1 for x in lifts if x > 1.0)
                    summary.append((kn, H, T, n, lifts, pos, evs))
    # report consistent ones only: lift > 1.3 in all five
    print()
    print("CONSISTENT (lift >= 1.3 in all 5 recordings):")
    ok = [s for s in summary if all(x >= 1.3 for x in s[4])]
    for s in sorted(ok, key=lambda s: -min(s[4]))[:40]:
        print("   %-5s within %2d min >= %.0f %%  %-52s lifts %s  top-tenth events %d" % (s[0], s[1], s[2], s[3], " ".join("%.2f" % x for x in s[4]), s[6]))
    if not ok:
        print("   none")
    print()
    print("count of (event, feature) tests with lift > 1 in 5/5 recordings: %d of %d; in >= 4/5: %d" % (sum(1 for s in summary if s[5] == 5), len(summary), sum(1 for s in summary if s[5] >= 4)))
    print()
    print("FIVE-MINUTE strategy (>= 2 %), 30-min (>= 3 %), 60-min (>= 4 %): lifts of the 5-min spread-mean and 2-min spread-max features, MOVE kind (per recording):")
    for T in TS:
        for H in HS:
            for n in ("2min: max spread (x median)", "5min: mean spread (x median)", "2min: change vs the 2 min before (x median)"):
                m = [s for s in summary if s[0] == "MOVE" and s[1] == H and s[2] == T and s[3] == n]
                if m:
                    print("   T>=%.0f%% H=%2d %-46s %s  events %d" % (T, H, n, " ".join("%.2f" % x for x in m[0][4]), m[0][6]))
    print()
    # volatility control: top-tenth of 5-min mean spread INSIDE price-range terciles, MOVE >= 2 % in 5 min
    print("CONTROL: top tenth of '5min: mean spread' vs the rest, inside terciles of the last 5 min price range (all recordings pooled), event MOVE:")
    allr = [r for recs in pers for r in recs]
    rngs = [r[2] for r in allr]
    c1, c2 = q(rngs, 1 / 3), q(rngs, 2 / 3)
    for H, T in ((5, 2.0), (10, 2.0), (10, 3.0), (10, 4.0)):
        for lab, sel in (("calm", lambda r: r[2] <= c1), ("mid", lambda r: c1 < r[2] <= c2), ("wild", lambda r: r[2] > c2)):
            g = [r for r in allr if sel(r)]
            hi = q([r[1]["5min: mean spread (x median)"] for r in g], 0.9)
            top = [r for r in g if r[1]["5min: mean spread (x median)"] >= hi]
            rest = [r for r in g if r[1]["5min: mean spread (x median)"] < hi]
            f = lambda xs: 100 * sum(1 for r in xs if r[3][H][0] >= T or r[3][H][1] <= -T) / max(1, len(xs))
            print("   H=%2d T>=%.0f%% range-%-4s top-tenth spread: %5.2f %% of %5d | others: %5.2f %%" % (H, T, lab, f(top), len(top), f(rest)))
    print()
    print("DIRECTION: among top-tenth 5-min spread windows with a >= 2 %% move within 10 min, share that went UP only / DOWN only / both:")
    for recs, nm in zip(pers, ("11-29", "11-30", "12-04", "12-05am", "12-05pm")):
        vals = [r[1]["5min: mean spread (x median)"] for r in recs]
        hi = q(vals, 0.9)
        top = [r for r in recs if r[1]["5min: mean spread (x median)"] >= hi and (r[3][10][0] >= 2 or r[3][10][1] <= -2)]
        u = sum(1 for r in top if r[3][10][0] >= 2 and r[3][10][1] > -2); d = sum(1 for r in top if r[3][10][1] <= -2 and r[3][10][0] < 2); b = len(top) - u - d
        print("   %-8s events %4d  up-only %.0f %%  down-only %.0f %%  both %.0f %%" % (nm, len(top), 100 * u / max(1, len(top)), 100 * d / max(1, len(top)), 100 * b / max(1, len(top))))


if __name__ == "__main__":
    main(sys.argv[1:])
