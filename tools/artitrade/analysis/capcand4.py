"""2026-12-06 (owner: 'make a long strategy active while BTC > 50-day, few fills allowed, profitable like candidate 1 -> candidate 4; test candidate 1 for chance too; then run candidates 1 and 4 together').
Selection rule fixed BEFORE looking (same as candidate 1's): among the 384 long configs of capproof.GRID (BTC > 50-day regime), robust = >= 50 signals and all three chronological thirds positive; candidate 4 = the robust config with the largest SMALLEST-third mean.
Modes: real | null N (shuffled worlds, same search, statistic = best smallest-third mean / robust count / best profit) | holdout | swap (monthly table of candidates 1 + 4).
Env ARTITRADE_ANALYSIS_WORK = the 2-year dir."""
import os, sys, statistics, collections, pickle, datetime as dt
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
os.environ.setdefault("ARTITRADE_ANALYSIS_WORK", "/tmp/claude-0/ana2y")
import capmasters as M
import capnew2 as N
import capproof as P

SEED = P.SEED


def thirds(tr):
    allt = sorted(x["t0"] for x in tr); k = len(allt)
    return [statistics.mean([x["r"] for x in tr if lo <= x["t0"] < hi] or [-99]) for lo, hi in ((0, allt[k // 3]), (allt[k // 3], allt[2 * k // 3]), (allt[2 * k // 3], 10 ** 12))]


def evaluate(W, with_book=True):
    rows = []
    for cfg in P.GRID:
        tr = W.run(cfg)
        if len(tr) < 50:
            continue
        th = thirds(tr)
        if min(th) <= 0:
            continue
        tk = N.book(tr)
        rows.append(dict(cfg=cfg, n=len(tr), th=th, mn=min(th), mean=statistics.mean(x["r"] for x in tr), win=100 * sum(1 for x in tr if x["r"] > 0) / len(tr), entries=len(tk), pnl=sum(x["pnl"] for x in tk) / 200 * SEED, tr=tr, tk=tk))
    return rows


def _null(seed):
    ad = M.daily_all()
    W = P.World(P.shuffled(ad, seed))
    rows = [r for r in evaluate(W) if r["entries"] <= 100]
    if not rows:
        return (seed, 0, 0.0, 0.0)
    return (seed, len(rows), max(r["mn"] for r in rows), max(r["pnl"] for r in rows))


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else "real"
    ad = M.daily_all(); W = P.World(ad)
    rows = [r for r in evaluate(W) if r["entries"] <= 100]
    rows.sort(key=lambda r: -r["mn"])
    if mode == "real":
        print("robust long configs (BTC > 50-day, entries <= 100):", len(rows))
        print("| RSI(2)< | 코인 추세 | 급락코인수≥ | 지정가 아래 | 청산 | 신호 | 승률 | 평균 | 세 구간 평균 | 진입 | 2년 손익 |")
        for r in rows[:10]:
            c = r["cfg"]
            print("| %s | %s | %s | %s %% | %s | %d | %.0f %% | %+.2f %% | %+.2f / %+.2f / %+.2f | %d건 | %s원 |" % (c[0], c[1], c[2], c[3], c[4], r["n"], r["win"], r["mean"], *r["th"], r["entries"], format(round(r["pnl"]), "+,")))
        pickle.dump([(r["cfg"], r["mn"], r["pnl"]) for r in rows], open("/tmp/claude-0/ana2y/capcand4_real.pkl", "wb"))
    elif mode == "null":
        import multiprocessing as mp
        n_ = int(sys.argv[2])
        with mp.Pool(4) as p:
            res = p.map(_null, list(range(3000, 3000 + n_)))
        pickle.dump(res, open("/tmp/claude-0/ana2y/capcand4_null.pkl", "wb"))
        print("done", len(res))
    elif mode == "swap":
        best = rows[0]; c = best["cfg"]
        print("candidate 4 =", c)
        sh = P.short_sleeve()
        P.table(best["tk"], sh, "candidate 4 %s + candidate 1" % (c,))
    elif mode == "holdout":
        pass


if __name__ == "__main__":
    main()
