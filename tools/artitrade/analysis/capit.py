"""2026-12-05: the 'capitulation then first demand' family, tested the way a real strategy must be: grid on the FIRST half of the 5 months, report the SECOND half, net of each coin's own cost.
Crowd logic: after a fall of X % in 24 h the weak holders have panic-sold; the first bar that closes in the upper part of its range, on above-average turnover, is the first sign that buyers stepped in
(supply is exhausted). Signal on a completed 60-minute bar of a coin: ret24 <= -X %, close location in the bar >= L, turnover >= V x its 20-bar average; buy the next open; exit after H hours (or earlier at the stop of
ATR(3) x 2 below the entry = the owner's ATR3 stop). One trade per coin per H hours. Args: max_spread (default 0.20), cost uses edgetest.coin_cost. Env: ARTITRADE_ANALYSIS_WORK."""
import os, sys, json, glob, statistics, itertools, random, collections, datetime as dt
HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import edgetest as E

random.seed(3)
PER_DAY = 24


def trades(max_spread, X, L, V, H, use_stop):
    out = []
    for f in sorted(glob.glob(os.path.join(E.WORK, "edge", "60m", "KRW-*.json"))):
        m = os.path.basename(f)[:-5]
        cost = E.coin_cost(m, -1.0)
        if max_spread is not None and cost - 0.10 > max_spread and m != "KRW-BTC":
            continue
        rows = json.load(open(f))
        if len(rows) < 600:
            continue
        x = E.indicators(rows)
        cool = -1
        for i in range(PER_DAY * 7, len(rows) - H - 2):
            a = x[i]
            if i < cool or a["vr"] is None or a["atr"] is None:
                continue
            r24 = a["c"] / rows[i - PER_DAY][4] - 1
            rng = a["h"] - a["l"]
            loc = (a["c"] - a["l"]) / rng if rng > 0 else 0.5
            if r24 > -X / 100 or loc < L or a["vr"] < V:
                continue
            cool = i + H
            e = rows[i + 1][1]
            res = None
            if use_stop:
                tr = [max(rows[k][2] - rows[k][3], abs(rows[k][2] - rows[k - 1][4]), abs(rows[k][3] - rows[k - 1][4])) for k in range(i - 2, i + 1)]
                stop = e - 2 * sum(tr) / 3
                for k in range(i + 1, i + 1 + H):
                    if rows[k][3] <= stop:
                        res = min(stop, rows[k][1]) / e - 1; break
            if res is None:
                res = rows[i + H][4] / e - 1
            out.append((rows[i][0], m, 100 * res - cost))
    out.sort()
    return out


def summarize(ts):
    if not ts:
        return None
    h = len(ts) // 2
    days = collections.defaultdict(list)
    for t, m, v in ts:
        days[t // 86400].append(v)
    return len(ts), len(days), statistics.mean(v for _, _, v in ts), statistics.mean(v for _, _, v in ts[:h]) if h else float("nan"), statistics.mean(v for _, _, v in ts[h:]) if h else float("nan"), days


def boot(days):
    ks = list(days); ms = []
    for _ in range(800):
        pick = [random.choice(ks) for _ in ks]
        v = [x for k in pick for x in days[k]]
        ms.append(sum(v) / len(v))
    ms.sort()
    return ms[40], ms[759]


def main(max_spread):
    t_mid = None
    print("liquid coins only (spread <= %.2f %%)" % max_spread if max_spread is not None else "all 80 coins")
    grid = list(itertools.product((6, 8, 10, 12), (0.4, 0.6), (1.0, 2.0), (6, 12, 24, 48), (False, True)))
    rows = []
    allts = trades(max_spread, 6, 0.0, 0.0, 6, False)
    t_mid = allts[len(allts) // 2][0] if allts else 0
    for X, L, V, H, st in grid:
        ts = trades(max_spread, X, L, V, H, st)
        first = [t for t in ts if t[0] < t_mid]
        if len(first) < 25:
            continue
        rows.append((statistics.mean(v for _, _, v in first), X, L, V, H, st, len(first), ts))
    rows.sort(key=lambda r: -r[0])
    print("top 8 combinations chosen on the FIRST half, and what they did on the SECOND half (out of sample):")
    for m1, X, L, V, H, st, n1, ts in rows[:8]:
        second = [t for t in ts if t[0] >= t_mid]
        if not second:
            continue
        s = summarize(second); lo, hi = boot(s[5])
        print("  fall >= %d%%, close in upper %.0f%% of the bar, turnover >= %.0fx, hold %2dh, stop %s | 1st half %+.2f%% (n %d) -> 2nd half %+.2f%% (n %d, %d days, 90%% [%+.2f, %+.2f])" % (
            X, 100 * (1 - L), V, H, "ATR3x2" if st else "none", m1, n1, s[2], s[0], s[1], lo, hi))
    print("whole-period view of the 5 most robust (both halves > 0) combinations:")
    robust = []
    for m1, X, L, V, H, st, n1, ts in rows:
        s = summarize(ts)
        if s and s[3] > 0 and s[4] > 0:
            robust.append((min(s[3], s[4]), X, L, V, H, st, s))
    robust.sort(key=lambda r: -r[0])
    for _, X, L, V, H, st, s in robust[:5]:
        lo, hi = boot(s[5])
        print("  fall >= %d%%, close upper %.0f%%, turnover >= %.0fx, hold %2dh, stop %s | n %d, %d days, mean %+.2f%% (halves %+.2f / %+.2f), 90%% [%+.2f, %+.2f]" % (X, 100 * (1 - L), V, H, "ATR3x2" if st else "none", s[0], s[1], s[2], s[3], s[4], lo, hi))
    print("grid size %d, tried-and-kept %d (multiple testing: expect a few 'good' ones by chance)" % (len(grid), len(rows)))


if __name__ == "__main__":
    main(float(sys.argv[1]) if len(sys.argv) > 1 and sys.argv[1] != "all" else None)
