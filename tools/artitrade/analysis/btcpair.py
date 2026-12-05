"""2026-12-05 (owner: "all coins bought at different times; when BTC surges they ALL reach the first target at once, when BTC falls they ALL lose at once").
Test on the ledger: for every closed coin position (326 positions of the 12-04 export) the BTC move over the position's OWN holding window (BTC 5-min closes, public Upbit, entry -> exit), the position's result,
(1) correlation of result and BTC move, mean result when BTC rose / fell / was flat during the hold, win share; (2) clustering: exits within the same 30 minutes, how many positions share a window and whether their results have the same sign;
(3) beta of the result to the BTC move. Env ARTITRADE_LEDGER_ROOT, ARTITRADE_ANALYSIS_WORK (edge/5mv/KRW-BTC.json)."""
import os, sys, json, bisect, statistics, collections, datetime as dt
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import load as L

btc = json.load(open(os.path.join(L.WORK, "edge", "5mv", "KRW-BTC.json")))
bt = [r[0] for r in btc]; bc = [r[4] for r in btc]


def px(t):
    i = bisect.bisect_right(bt, t) - 1
    return bc[i] if i >= 0 else None


def corr(x, y):
    mx, my = statistics.mean(x), statistics.mean(y)
    sx = sum((a - mx) ** 2 for a in x) ** 0.5; sy = sum((b - my) ** 2 for b in y) ** 0.5
    return sum((a - mx) * (b - my) for a, b in zip(x, y)) / (sx * sy) if sx and sy else float("nan")


def main():
    P = [p for p in L.all_coin() if not (p["src"] == "coin_ma" and len(p["sells"]) > 20)]
    rows = []
    for p in P:
        a = px(p["entry_t"]); b = px(p["exit_t"])
        if a is None or b is None or p["exit_t"] <= p["entry_t"]:
            continue
        rows.append((p, 100 * (b / a - 1)))
    print("positions with a BTC window: %d of %d" % (len(rows), len(P)))
    x = [r[1] for r in rows]; y = [r[0]["ret"] for r in rows]
    print("correlation(result of the position, BTC move during its own hold) = %.2f" % corr(x, y))
    xs = sorted(x)
    n = len(xs)
    print("BTC move during hold: median %+.2f%%, 10%% %+.2f%%, 90%% %+.2f%%" % (statistics.median(x), xs[n // 10], xs[9 * n // 10]))
    beta = sum((a - statistics.mean(x)) * (b - statistics.mean(y)) for a, b in zip(x, y)) / sum((a - statistics.mean(x)) ** 2 for a in x)
    print("slope: result moves %.2f%% for every 1%% of BTC move" % beta)
    print()
    print("| BTC move during the hold | positions | win share | mean result | mean of winners | mean of losers |")
    print("|---|---|---|---|---|---|")
    for lab, lo, hi in (("fell > 1 %", -99, -1), ("fell 0.3-1 %", -1, -0.3), ("flat (+-0.3 %)", -0.3, 0.3), ("rose 0.3-1 %", 0.3, 1), ("rose > 1 %", 1, 99)):
        g = [r for r in rows if lo <= r[1] < hi]
        if not g:
            continue
        w = [r[0]["ret"] for r in g if r[0]["ret"] > 0]; l = [r[0]["ret"] for r in g if r[0]["ret"] <= 0]
        print("| %s | %d | %.0f %% | %+.2f %% | %s | %s |" % (lab, len(g), 100 * len(w) / len(g), statistics.mean(r[0]["ret"] for r in g), ("%+.2f %%" % statistics.mean(w)) if w else "-", ("%+.2f %%" % statistics.mean(l)) if l else "-"))
    print()
    # clustering of exits
    ex = sorted((r[0]["exit_t"], r[0]["ret"], r[0]["symbol"], r[0]["src"]) for r in rows)
    clusters = []
    cur = [ex[0]]
    for e in ex[1:]:
        if e[0] - cur[-1][0] <= 1800:
            cur.append(e)
        else:
            clusters.append(cur); cur = [e]
    clusters.append(cur)
    big = [c for c in clusters if len(c) >= 4]
    print("exits grouped when the next exit is within 30 min of the previous: %d groups; groups with >= 4 exits: %d (they hold %d of %d positions)" % (len(clusters), len(big), sum(len(c) for c in big), len(ex)))
    same = 0
    for c in big:
        pos = sum(1 for e in c if e[1] > 0); sh = max(pos, len(c) - pos) / len(c)
        same += sh
    print("in those groups the share of positions on the majority side (all up or all down): %.0f %% on average (50 %% = independent coin flips)" % (100 * same / max(1, len(big))))
    print()
    print("the 12 largest exit groups (KST): size, win count, mean result, BTC move over the group's time span")
    for c in sorted(big, key=lambda c: -len(c))[:12]:
        t0 = c[0][0]; t1 = c[-1][0]
        a = px(t0 - 3600); b = px(t1)
        pos = sum(1 for e in c if e[1] > 0)
        print("   %s - %s  %2d exits, %2d wins, mean %+.2f %%, BTC %+.2f %% (1 h before the first exit to the last exit)" % (dt.datetime.fromtimestamp(t0, L.KST).strftime("%m-%d %H:%M"), dt.datetime.fromtimestamp(t1, L.KST).strftime("%H:%M"), len(c), pos, statistics.mean(e[1] for e in c), 100 * (b / a - 1)))


if __name__ == "__main__":
    main()
