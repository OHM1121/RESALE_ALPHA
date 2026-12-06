"""2026-12-06 (owner: 'find the condition'): TWO-condition entry filters on top of capcond.py (same features, same protocol). Every pair of the 138 single conditions (AND) is tested: kept when, on the first two thirds of the entry dates, n >= 120, each of the two thirds has n >= 40 and a mean net % per trade > 0; judged on the last third (n >= 30, mean > 0). Null: the net results are shuffled inside each month (40 times) and the same kept / passed counts are made (selection caution: ~9,500 pairs per strategy).
Env ARTITRADE_ANALYSIS_WORK = ana3y. Usage: python3 -I capcond2.py"""
import os, sys, pickle, itertools
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
os.environ.setdefault("ARTITRADE_ANALYSIS_WORK", "/tmp/claude-0/ana3y"); os.environ.setdefault("ARTITRADE_ANALYSIS_WORK2", os.environ["ARTITRADE_ANALYSIS_WORK"])
import numpy as np
import pandas as pd
import capcond as K

W = K.W


def prep(df):
    conds = K.conditions(df); masks = []; names = []
    for name, m in conds:
        m = np.nan_to_num(m.astype(float)).astype(bool)
        if m.sum() >= 60: masks.append(m); names.append(name)
    t = np.sort(df["t0"].values); k = len(t); cuts = [(0, t[k // 3]), (t[k // 3], t[2 * k // 3]), (t[2 * k // 3], 10 ** 12)]
    ix = [(df["t0"].values >= lo) & (df["t0"].values < hi) for lo, hi in cuts]
    return masks, names, ix


def scan(masks, ix, r):
    keep = []; passed = []
    M = np.array(masks); n = len(masks)
    for a in range(n):
        for b in range(a + 1, n):
            m = M[a] & M[b]
            c = [int((m & x).sum()) for x in ix]
            if sum(c) < 120 or c[0] < 40 or c[1] < 40: continue
            r0 = r[m & ix[0]].mean(); r1 = r[m & ix[1]].mean()
            if r0 > 0 and r1 > 0:
                keep.append((a, b)); 
                if c[2] >= 30 and r[m & ix[2]].mean() > 0: passed.append((a, b))
    return keep, passed


def main():
    rng = np.random.default_rng(7)
    for kind, name in (("MA", "코인 MA 30분"), ("MT", "코인 마켓트렌드 30분")):
        df, _ = pickle.load(open(os.path.join(W, "capcond_%s.pkl" % kind), "rb"))
        masks, names, ix = prep(df); r = df["r"].values
        keep, passed = scan(masks, ix, r)
        print("\n### %s: 조건 %d개, 두 조건 조합 %d개 중 앞 2구간 모두 플러스 %d개, 마지막 구간까지 플러스 %d개" % (name, len(masks), len(masks) * (len(masks) - 1) // 2, len(keep), len(passed)), flush=True)
        mon = pd.to_datetime(df["t0"], unit="s").dt.to_period("M").values; nk = []; npss = []
        for _ in range(40):
            rr = r.copy()
            for mth in np.unique(mon):
                j = np.flatnonzero(mon == mth); rr[j] = rng.permutation(rr[j])
            k2, p2 = scan(masks, ix, rr); nk.append(len(k2)); npss.append(len(p2))
        print("   우연(결과를 월별로 섞은 40번): 앞 2구간 플러스 평균 %.1f개 (최대 %d), 마지막까지 플러스 평균 %.1f개 (최대 %d)" % (np.mean(nk), max(nk), np.mean(npss), max(npss)), flush=True)
        rows = []
        for a, b in passed:
            m = masks[a] & masks[b]; th = [r[m & x].mean() for x in ix]; ns = [int((m & x).sum()) for x in ix]
            g = r[m & (r > 0)].sum(); L = -r[m & (r < 0)].sum()
            rows.append((names[a] + " AND " + names[b], int(m.sum()), r[m].mean(), g / L if L else 99, th, ns))
        rows.sort(key=lambda x: -x[4][2])
        for nm, n_, mean, pf, th, ns in rows[:8]:
            print("   - %s: %d건, 평균 %+.2f%%, 이익/손실 합 %.2f, 3구간 %s (%s건)" % (nm, n_, mean, pf, ["%+.2f%%" % v for v in th], ns), flush=True)


if __name__ == "__main__":
    main()
