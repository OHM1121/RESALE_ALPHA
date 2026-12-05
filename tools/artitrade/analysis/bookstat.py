"""2026-12-05: do order-book patterns (spread, depth imbalance) from bookwatch.py predict the next minutes? For every snapshot of a coin: forward MID change after 1 / 3 / 5 / 10 minutes (the mid of the later snapshot of the same coin);
features: spread %, imbalance5 = (bid5 - ask5) / (bid5 + ask5) of the 5 best levels' KRW value, imbalance15, relative spread (spread / the coin's median spread), depth5 / depth15 ratio.
Spearman correlation per feature, mean forward change of the lowest / highest fifth, the same split into first / second half of the recording, and what a taker round trip costs (the spread + 0.10 % fee), so the effect can be compared with the cost.
Env: ARTITRADE_ANALYSIS_WORK (book/*.jsonl)."""
import os, sys, json, glob, math, statistics, collections
WORK = os.environ.get("ARTITRADE_ANALYSIS_WORK", os.getcwd())


def rank(a):
    order = sorted(range(len(a)), key=lambda i: a[i]); r = [0.0] * len(a)
    for k, i in enumerate(order):
        r[i] = k
    return r


def spearman(x, y):
    if len(x) < 50:
        return float("nan")
    rx, ry = rank(x), rank(y)
    mx, my = statistics.mean(rx), statistics.mean(ry)
    num = sum((a - mx) * (b - my) for a, b in zip(rx, ry))
    den = math.sqrt(sum((a - mx) ** 2 for a in rx) * sum((b - my) ** 2 for b in ry))
    return num / den if den else float("nan")


def main():
    rows = []
    for f in sorted(glob.glob(os.path.join(WORK, "book", "*.jsonl"))):
        for line in open(f):
            try:
                rows.append(json.loads(line))
            except ValueError:
                pass
    by = collections.defaultdict(list)
    for r in rows:
        by[r["m"]].append(r)
    t_all = sorted(r["t"] for r in rows)
    mid_t = t_all[len(t_all) // 2]
    print("snapshots %d, coins %d, span %.0f minutes" % (len(rows), len(by), (t_all[-1] - t_all[0]) / 60000))
    recs = []
    medsp = {m: statistics.median(x["sp"] for x in v) for m, v in by.items()}
    for m, v in by.items():
        v.sort(key=lambda x: x["t"])
        ts = [x["t"] for x in v]
        mids = [(x["b1"] + x["a1"]) / 2 for x in v]
        import bisect
        for i, x in enumerate(v):
            fw = {}
            for h in (1, 3, 5, 10):
                j = bisect.bisect_left(ts, x["t"] + h * 60000)
                if j >= len(v) or abs(ts[j] - (x["t"] + h * 60000)) > 15000:
                    fw = None; break
                fw[h] = 100 * (mids[j] / mids[i] - 1)
            if fw is None or x["a5"] + x["b5"] == 0:
                continue
            recs.append((x["t"], m, {"spread %": x["sp"], "rel spread (x median)": x["sp"] / medsp[m] if medsp[m] else 1.0, "imbalance5": x["im5"],
                                     "imbalance15": (x["b15"] - x["a15"]) / (x["b15"] + x["a15"]) if x["b15"] + x["a15"] else 0, "bid5/ask5 log ratio": math.log((x["b5"] + 1) / (x["a5"] + 1)),
                                     "depth5 share of depth15": (x["b5"] + x["a5"]) / (x["b15"] + x["a15"]) if x["b15"] + x["a15"] else 0}, fw, x["sp"]))
    print("usable observations %d (autocorrelated: snapshots 5 s apart, so far fewer independent ones)" % len(recs))
    cost = statistics.mean(r[4] for r in recs) + 0.10
    print("average taker round trip cost = spread %.3f %% + 0.10 %% fee = %.3f %%; average |mid change| after 5 min = %.3f %%" % (cost - 0.10, cost, statistics.mean(abs(r[3][5]) for r in recs)))
    for name in recs[0][2]:
        print("== %s" % name)
        for h in (1, 3, 5, 10):
            pts = [(r[2][name], r[3][h], r[0] < mid_t) for r in recs]
            c1 = spearman([p[0] for p in pts if p[2]][::5], [p[1] for p in pts if p[2]][::5]); c2 = spearman([p[0] for p in pts if not p[2]][::5], [p[1] for p in pts if not p[2]][::5])
            order = sorted(pts, key=lambda p: p[0]); k = len(order) // 5
            lo, hi = order[:k], order[-k:]
            print("   +%2d min: corr 1st half %+.3f 2nd half %+.3f | lowest fifth %+.4f %% | highest fifth %+.4f %% | spread of the two %+.4f %% (cost of a round trip %.3f %%)" % (
                h, c1, c2, statistics.mean(p[1] for p in lo), statistics.mean(p[1] for p in hi), statistics.mean(p[1] for p in hi) - statistics.mean(p[1] for p in lo), cost))


if __name__ == "__main__":
    main()
