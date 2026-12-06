"""Second part of capbigloss.py: single-condition filter search on the pickled trade table (bigloss_df.pkl), train 2024-2025 / test 2026, permutation test, account effect. See capbigloss.py for the definitions."""
import os, sys, statistics, collections, datetime as dt
import numpy as np
import pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
os.environ.setdefault("ARTITRADE_ANALYSIS_WORK", "/tmp/claude-0/ana3y")
os.environ.setdefault("ARTITRADE_ANALYSIS_WORK2", os.environ["ARTITRADE_ANALYSIS_WORK"])
import capbigloss as B

FEATS = [f for f in B.FEATS]


def masks(df):
    out = []
    for f in FEATS:
        if f not in df or df[f].notna().sum() < 30:
            continue
        x = df[f].values
        for q in (10, 20, 30, 40, 50, 60, 70, 80, 90):
            cut = np.nanpercentile(x, q)
            for op in (">=", "<="):
                m = (x >= cut) if op == ">=" else (x <= cut)
                m = np.where(np.isnan(x), False, m)
                out.append((f, op, cut, q, m))
    return out


def score(m, r, big, max_frac=0.30):
    n = int(m.sum())
    if n < 8 or n > max_frac * len(r):
        return None
    nb = int((m & big).sum()); nw = int((m & (r > 0)).sum())
    return dict(removed=n, big=nb, wins=nw, win_sum=float(r[m & (r > 0)].sum()), loss_sum=float(r[m & (r <= 0)].sum()), net=float(-r[m].sum()))


def search(df, label, top=6):
    r = df["r"].values; big = r <= -6; M = masks(df); res = []
    for f, op, cut, q, m in M:
        s = score(m, r, big)
        if s and s["big"] >= 4:
            s.update(feat=f, op=op, cut=cut, q=q); res.append(s)
    res.sort(key=lambda s: -s["net"])
    print("\n=== %s: %d trades, big losers %d, sum of returns %+.1f%%p ===" % (label, len(r), big.sum(), r.sum()))
    print("| 조건 | 제외 거래 | 그중 큰 손실 | 그중 이익 거래 | 잃는 이익 합 | 피하는 손실 합 | 수익률 합 변화 |\n|---|---|---|---|---|---|---|")
    for s in res[:top]:
        print("| %s %s %.2f (%d%% 분위) | %d건 | %d건 (전체의 %.0f%%) | %d건 | %.1f%%p | %.1f%%p | %+.1f%%p |" % (s["feat"], s["op"], s["cut"], s["q"], s["removed"], s["big"], 100 * s["big"] / big.sum(), s["wins"], s["win_sum"], -s["loss_sum"], s["net"]))
    # efficiency: most loss avoided per profit lost
    eff = [s for s in res if s["big"] >= 4 and s["win_sum"] > 0]
    eff.sort(key=lambda s: -(-s["loss_sum"]) / max(s["win_sum"], 1e-9))
    print("이익 거래를 가장 덜 건드리는 순 (피하는 손실 ÷ 잃는 이익):")
    for s in eff[:4]:
        print("  %s %s %.2f: 제외 %d건, 큰 손실 %d건, 피하는 손실 %.1f%%p, 잃는 이익 %.1f%%p (배율 %.2f)" % (s["feat"], s["op"], s["cut"], s["removed"], s["big"], -s["loss_sum"], s["win_sum"], -s["loss_sum"] / s["win_sum"]))
    # train / test
    yr = df["year"].values; tr = yr <= 2025; te = ~tr
    best = res[0] if res else None
    return res, M


def perm(df, label, n=1000, seed=3):
    r = df["r"].values; M = masks(df); rng = np.random.default_rng(seed)
    def best_net(rv):
        big = rv <= -6; b = -1e9
        for f, op, cut, q, m in M:
            s = score(m, rv, big)
            if s and s["big"] >= 4 and s["net"] > b:
                b = s["net"]
        return b
    real = best_net(r); null = [best_net(rng.permutation(r)) for _ in range(n)]
    print("%s: 실제 최고 개선 %+.1f%%p, 결과를 섞은 %d번의 최고 개선 중앙값 %+.1f%%p, 95%% %+.1f%%p, 실제 이상인 비율 %.1f%%" % (label, real, n, np.median(null), np.percentile(null, 95), 100 * np.mean(np.array(null) >= real)))


def holdout(df, label):
    tr = df[df["year"] <= 2025]; te = df[df["year"] == 2026]
    res, M = search(tr, label + " [훈련 2024~2025]", top=3)
    if not res:
        return
    s = res[0]; x = te[s["feat"]].values
    m = (x >= s["cut"]) if s["op"] == ">=" else (x <= s["cut"]); m = np.where(np.isnan(x), False, m)
    r = te["r"].values
    print("  → 훈련에서 고른 1등 (%s %s %.2f)를 2026년에 적용: 제외 %d건, 그중 큰 손실 %d건, 이익 거래 %d건(이익 합 %.1f%%p), 수익률 합 변화 %+.1f%%p" % (s["feat"], s["op"], s["cut"], m.sum(), int((m & (r <= -6)).sum()), int((m & (r > 0)).sum()), r[m & (r > 0)].sum(), -r[m].sum()))


def main():
    df = pd.read_pickle("/tmp/claude-0/ana3y/bigloss_df.pkl")
    for lab, d in (("후보1+후보4", df), ("후보1(숏)", df[df["side"] == "숏"].reset_index(drop=True)), ("후보4(롱)", df[df["side"] == "롱"].reset_index(drop=True))):
        search(d, lab)
        perm(d, lab, n=400)
        holdout(d, lab)


if __name__ == "__main__":
    main()
