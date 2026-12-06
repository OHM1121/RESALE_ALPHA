"""2026-12-06 (owner: 'prove whether it is chance' + 'also test force-closing the open long when the regime flips').
Long sleeve of the swapping book (capswap.py): RSI(2) < thr [+ coin above MA], BTC > 50-day, >= B coins down >= 5 %, limit L % below, exit close > MA5 / MA10, 0.4 % through-fill, capital-limited book, seed 2,000,000 won, 500,000 won per entry.
Tests: (1) hold-out: choose on the first part of the sample, judge on the rest; (2) selection-corrected shuffle test: the SAME search (384 configs, same robustness filter) on worlds where the daily bars are put in a random order (same order for all coins, so the cross-section and BTC regime stay consistent; serial dependence is destroyed) -> distribution of the best profit of the search; (3) day-clustered t statistic of the chosen configs; (4) flush rule: open longs are closed at the next open when BTC closes below its 50-day average.
Env ARTITRADE_ANALYSIS_WORK = the 2-year dir. Usage: python3 -I capproof.py [real|null N|flush]"""
import os, sys, statistics, collections, itertools, pickle, datetime as dt, time
import numpy as np
import pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
os.environ.setdefault("ARTITRADE_ANALYSIS_WORK", "/tmp/claude-0/ana2y")
import capmasters as M
import capnew2 as N

SEED = 2000000
GRID = list(itertools.product((5, 10, 15, 20), ("none", 50, 150), (0, 3, 6, 10), (1, 2, 3, 4), ("ma5", "ma10")))
CFG_A = (5, "none", 0, 4, "ma10"); CFG_B = (20, 150, 6, 1, "ma5")


def engine(dd, o, h, l, c, cost, cand, exitf, lim, through=0.4, hold=10, kill=None):
    n = len(dd); trades = []; free = 0
    for i in cand:
        if i < 1 or i > n - 3 or i < free:
            continue
        j0 = i + 1
        if dd[j0] - dd[i] != 1:
            continue
        lp = c[i] * (1 - lim / 100)
        if l[j0] > lp * (1 - through / 100):
            continue
        e = min(lp, o[j0]); res = None
        for j in range(j0, min(n, j0 + hold)):
            if j > j0 and (exitf[j - 1] or (kill is not None and kill[dd[j - 1]])):
                res = (o[j], j); break
        if res is None:
            j = min(n, j0 + hold) - 1; res = (c[j], j)
        px, j = res
        trades.append(dict(t0=int(dd[j0]) * 86400, t1=int(dd[j]) * 86400, r=100 * (px / e - 1) - cost - 0.1))
        free = j + 1
    return trades


class World:
    def __init__(self, ad):
        btc = ad["KRW-BTC"][0].set_index("d")["c"]; ma50 = btc.rolling(50).mean()
        self.up = {int(d): bool(btc[d] > ma50[d]) for d in btc.index if not np.isnan(ma50[d])}
        self.kill = {int(d): bool(btc[d] < ma50[d]) for d in btc.index if not np.isnan(ma50[d])}
        cnt = collections.Counter()
        for m, (D, cost) in ad.items():
            r = D["c"].pct_change().values
            for d, x in zip(D["d"].values, r):
                if x <= -0.05:
                    cnt[int(d)] += 1
        self.coins = {}
        for m, (D, cost) in ad.items():
            c = D["c"]; dd = D["d"].values.astype(np.int64)
            pre = dict(dd=dd, o=D["o"].values, h=D["h"].values, l=D["l"].values, c=c.values, cost=cost,
                       rsi=M.rsi(c, 2).values, ma5=c.rolling(5).mean().values, ma10=c.rolling(10).mean().values, ma50=c.rolling(50).mean().values, ma150=c.rolling(150).mean().values)
            pre["ex"] = {"ma5": (c.values > pre["ma5"]), "ma10": (c.values > pre["ma10"])}
            pre["ex"] = {k: np.nan_to_num(v.astype(float)).astype(bool) & ~np.isnan(pre["ma5" if k == "ma5" else "ma10"]) for k, v in pre["ex"].items()}
            pre["up"] = np.array([self.up.get(int(d), False) for d in dd]); pre["cnt"] = np.array([cnt.get(int(d), 0) for d in dd])
            self.coins[m] = pre

    def run(self, cfg, kill=False):
        thr, trend, B, lim, ex = cfg; tr = []
        for m, P in self.coins.items():
            ent = P["rsi"] < thr
            if trend != "none":
                ent = ent & (P["c"] > P["ma%d" % trend])
            ent = ent & P["up"] & (P["cnt"] >= B) & ~np.isnan(P["rsi"])
            cand = np.flatnonzero(ent)
            if len(cand) == 0:
                continue
            for t in engine(P["dd"], P["o"], P["h"], P["l"], P["c"], P["cost"], cand, P["ex"][ex], lim, kill=self.kill if kill else None):
                t["m"] = m; tr.append(t)
        return tr


def judge(tr):
    """returns (robust, entries, pnl_won, thirds) with the capswap rules."""
    if len(tr) < 50:
        return None
    allt = sorted(x["t0"] for x in tr); k = len(allt)
    th = [statistics.mean([x["r"] for x in tr if lo <= x["t0"] < hi] or [-99]) for lo, hi in ((0, allt[k // 3]), (allt[k // 3], allt[2 * k // 3]), (allt[2 * k // 3], 10 ** 12))]
    tk = N.book(tr)
    return (min(th) > 0, len(tk), sum(x["pnl"] for x in tk) / 200 * SEED, th)


def search(world):
    out = {}
    for cfg in GRID:
        j = judge(world.run(cfg))
        if j and j[0] and j[1] <= 100:
            out[cfg] = j[2]
    return out


def shuffled(ad, seed):
    rng = np.random.default_rng(seed)
    grid = ad["KRW-BTC"][0]["d"].values.astype(np.int64); n = len(grid)
    pi = rng.permutation(n)
    pos = {int(d): i for i, d in enumerate(grid)}
    out = {}
    for m, (D, cost) in ad.items():
        idx = np.array([pos[int(d)] for d in D["d"].values if int(d) in pos]); Dg = D[D["d"].isin(grid)].reset_index(drop=True)
        fo = np.ones(n); fh = np.ones(n); fl = np.ones(n); fc = np.ones(n)
        o = Dg["o"].values; h = Dg["h"].values; l = Dg["l"].values; c = Dg["c"].values
        for a in range(1, len(Dg)):
            if Dg["d"].values[a] - Dg["d"].values[a - 1] == 1:
                t = idx[a]; fo[t] = o[a] / c[a - 1]; fh[t] = h[a] / o[a]; fl[t] = l[a] / o[a]; fc[t] = c[a] / o[a]
        t0, t1 = idx[0], idx[-1]; L = t1 - t0 + 1
        no = np.empty(L); nh = np.empty(L); nl = np.empty(L); nc = np.empty(L); prev = c[0]
        for a in range(L):
            s = pi[t0 + a]
            oo = prev * fo[s] if a > 0 else prev
            no[a] = oo; nh[a] = oo * fh[s]; nl[a] = oo * fl[s]; nc[a] = oo * fc[s]; prev = nc[a]
        S = pd.DataFrame({"d": grid[t0:t1 + 1], "o": no, "h": nh, "l": nl, "c": nc, "v": 1.0, "k": 24})
        out[m] = (S, cost)
    return out


def _null(seed):
    ad = M.daily_all()
    w = World(shuffled(ad, seed))
    s = search(w)
    return (seed, max(s.values()) if s else 0.0, len(s), s.get(CFG_A), s.get(CFG_B))


def short_sleeve():
    res = pickle.load(open(os.path.join(M.W, "capshort2_trades.pkl"), "rb"))
    tr = sorted(res[(95, "none", "BTC<50d", "u6", 1, None)], key=lambda x: x["t0"])
    open_ = []; perday = collections.Counter(); sh = []
    for x in tr:
        if perday[x["t0"] // 86400] >= 2:
            continue
        open_ = [o for o in open_ if o > x["t0"]]
        if len(open_) >= 4:
            continue
        open_.append(x["t1"]); perday[x["t0"] // 86400] += 1; sh.append(dict(x, pnl=50.0 * x["r"] / 100))
    return sh


def ym(t):
    d = dt.datetime.fromtimestamp(t, dt.timezone.utc); return (d.year, d.month)


def holdout(W):
    out = []
    for lab, split in (("train until 2025-10, test from 2025-11", dt.datetime(2025, 11, 1, tzinfo=dt.timezone.utc)), ("train from 2025-11, test until 2025-10 (reversed)", dt.datetime(2025, 11, 1, tzinfo=dt.timezone.utc))):
        S = int(split.timestamp()); rev = lab.startswith("train from")
        rows = []
        for cfg in GRID:
            tr = W.run(cfg)
            a = [x for x in tr if (x["t0"] >= S if rev else x["t0"] < S)]; b = [x for x in tr if (x["t0"] < S if rev else x["t0"] >= S)]
            if len(a) < 30:
                continue
            allt = sorted(x["t0"] for x in a); k = len(allt)
            th = [statistics.mean([x["r"] for x in a if lo <= x["t0"] < hi] or [-99]) for lo, hi in ((0, allt[k // 3]), (allt[k // 3], allt[2 * k // 3]), (allt[2 * k // 3], 10 ** 12))]
            tk = N.book(a)
            if min(th) <= 0 or len(tk) > 60:
                continue
            tb = N.book(b)
            rows.append((sum(x["pnl"] for x in tk) / 200 * SEED, cfg, len(tk), sum(x["pnl"] for x in tb) / 200 * SEED, len(tb), statistics.mean([x["r"] for x in b]) if b else float("nan")))
        rows.sort(key=lambda r: -r[0])
        print("\n" + lab + ": configs robust in the training part:", len(rows))
        if rows:
            pos = sum(1 for r in rows if r[3] > 0)
            print("test part: %d of %d robust configs earned money; median test result %s원" % (pos, len(rows), format(round(statistics.median(r[3] for r in rows)), ",")))
            print("| 훈련 구간 1등부터 | 훈련 진입 | 훈련 손익 | 시험 진입 | 시험 손익 |")
            for r in rows[:5]:
                print("| %s | %d건 | %s원 | %d건 | %s원 |" % (r[1], r[2], format(round(r[0]), "+,"), r[4], format(round(r[3]), "+,")))


def clustered(W):
    for nm, cfg in (("A", CFG_A), ("B", CFG_B)):
        tr = W.run(cfg); by = collections.defaultdict(list)
        for x in tr:
            by[x["t0"] // 86400].append(x["r"])
        dm = [statistics.mean(v) for v in by.values()]
        mu = statistics.mean(dm); se = statistics.stdev(dm) / len(dm) ** 0.5
        rng = np.random.default_rng(7); bs = [np.mean(rng.choice(dm, len(dm))) for _ in range(5000)]
        print("%s %s: %d signals on %d days, mean per signal day %+.2f %% (t = %.2f), bootstrap 95 %% range %+.2f .. %+.2f %%" % (nm, cfg, len(tr), len(dm), mu, mu / se, np.percentile(bs, 2.5), np.percentile(bs, 97.5)))


def table(tk, sh, label):
    f = lambda v: format(round(v), "+,") + "원"
    lm = collections.defaultdict(float); sm = collections.defaultdict(float); le = collections.Counter(); lx = collections.Counter(); se = collections.Counter(); sx = collections.Counter()
    for x in tk:
        lm[ym(x["t0"])] += x["pnl"] / 200 * SEED; le[ym(x["t0"])] += 1; lx[ym(x["t1"])] += 1
    for x in sh:
        sm[ym(x["t0"])] += x["pnl"] / 200 * SEED; se[ym(x["t0"])] += 1; sx[ym(x["t1"])] += 1
    print("\n" + label)
    print("| 월 | 롱 진입 | 롱 청산 | 롱 손익 | 숏 진입 | 숏 청산 | 숏 손익 | 합친 손익 |\n|---|---|---|---|---|---|---|---|")
    tl = ts = 0; neg = 0
    for y in (2025, 2026):
        yl = ys = 0
        for mo in range(1, 13):
            k = (y, mo)
            if k > (2026, 11):
                continue
            l = lm.get(k, 0.0); s_ = sm.get(k, 0.0); yl += l; ys += s_; neg += (l + s_ < 0)
            print("| %d년 %d월 | %d건 | %d건 | %s | %d건 | %d건 | %s | %s |" % (y, mo, le[k], lx[k], f(l), se[k], sx[k], f(s_), f(l + s_)))
        print("| **%d년** | | | %s | | | %s | **%s** |" % (y, f(yl), f(ys), f(yl + ys))); tl += yl; ts += ys
    print("| **전체** | %d건 | | %s | %d건 | | %s | **%s** |  손실 난 달 %d개월" % (len(tk), f(tl), len(sh), f(ts), f(tl + ts), neg))


def flush(W):
    sh = short_sleeve()
    for nm, cfg in (("A", CFG_A), ("B", CFG_B)):
        for kill in (False, True):
            tk = N.book(W.run(cfg, kill=kill)); table(tk, sh, "long %s %s, force-close when BTC closes below its 50-day average: %s" % (nm, cfg, kill))


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else "real"
    ad = M.daily_all(); W = World(ad)
    if mode == "real":
        t = time.time()
        for nm, cfg in (("A", CFG_A), ("B", CFG_B)):
            j = judge(W.run(cfg)); print(nm, cfg, "robust", j[0], "entries", j[1], "pnl %s원" % format(round(j[2]), ","), ["%+.2f" % x for x in j[3]])
        print("time %.1fs" % (time.time() - t))
        t = time.time(); s = search(W); print("grid robust<=100 entries:", len(s), "best %s원" % format(round(max(s.values())), ","), "grid time %.0fs" % (time.time() - t))
        pickle.dump(s, open("/tmp/claude-0/ana2y/capproof_real.pkl", "wb"))
    elif mode == "holdout":
        holdout(W)
    elif mode == "stats":
        clustered(W)
    elif mode == "flush":
        flush(W)
    elif mode == "null":
        import multiprocessing as mp
        N_ = int(sys.argv[2]); seeds = list(range(1000, 1000 + N_))
        with mp.Pool(4) as p:
            res = p.map(_null, seeds)
        pickle.dump(res, open("/tmp/claude-0/ana2y/capproof_null.pkl", "wb"))
        for r in res:
            print(r)


if __name__ == "__main__":
    main()
