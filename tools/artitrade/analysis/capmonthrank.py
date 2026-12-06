"""2026-12-06 (owner: 'the best strategy is not the one with the largest total; first priority = earns every month if possible AND the profit is not much lower than candidate 1 + 4 (#1 of the earlier list)').
Pair account of candidates 1 + 4 (417 signals, Upbit line, 5,000,000 won, 1/5 per entry, <= 5 positions, <= 2 entries a day, compounding with 30 % of a positive month withdrawn, 2024-01 .. 2026-11; month = exit month) with entry filters; metrics: months with a profit / no trade / a loss (of 35), losing-month sum, net profit and its share of the unfiltered pair (5,013,344 won), by year. Filters: skip isolated signals (long same-side signals that day <= a, short <= b), optionally also short narrow-breadth days (<= 8 coins up >= 5 %) or the top 20 % RSI(2). Ranking = fewest losing months among those with >= 80 % of the unfiltered profit. Needs bigloss_df.pkl. Env ARTITRADE_ANALYSIS_WORK = ana3y."""
import os, sys, collections
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
os.environ.setdefault("ARTITRADE_ANALYSIS_WORK", "/tmp/claude-0/ana3y")
os.environ.setdefault("ARTITRADE_ANALYSIS_WORK2", os.environ["ARTITRADE_ANALYSIS_WORK"])
import numpy as np
import pandas as pd
import capmonthloss as L
import capmonthloss2 as L2

SEED = L.SEED


def metrics(d):
    taken, log, total = L.sim(L.to_trades(d))
    pos = sum(1 for v in log.values() if v[0] > 0); neg = sum(1 for v in log.values() if v[0] < 0); zero = len(log) - pos - neg
    yn = collections.Counter(k[0] for k, v in log.items() if v[0] < 0); yp = collections.defaultdict(float)
    for k, v in log.items():
        yp[k[0]] += v[0]
    peak = SEED; mdd = 0.0
    for k, v in log.items():
        w = v[2] + v[3]; peak = max(peak, w); mdd = max(mdd, (peak - w) / peak)
    return dict(n=len(taken), total=total, net=total - SEED, pos=pos, neg=neg, zero=zero, negsum=sum(v[0] for v in log.values() if v[0] < 0), yn=yn, yp=yp, mdd=mdd, log=log)


def main():
    df = L.load(); b = metrics(df)
    print("기준(통합, 필터 없음): 순수익 %s원, 이익 난 달 %d / 거래 없는 달 %d / 손실 난 달 %d (35개월), 손실 달 합 %s원" % (format(round(b["net"]), ","), b["pos"], b["zero"], b["neg"], format(round(b["negsum"]), ",")))
    cl = df["cluster"].values; side = df["side"].values
    extra = {"없음": np.zeros(len(df), bool), "숏 시장 폭 8개 이하 제외": ((side == "숏") & (df["breadth"].values <= 8)), "2일 RSI 상위 20% 제외": np.array([(v >= np.nanpercentile(df.loc[df["side"] == s, "rsi2"].values, 80)) if not np.isnan(v) else False for v, s in zip(df["rsi2"].values, side)])}
    rows = []
    for a in range(0, 7):
        for bshort in range(0, 5):
            base_rm = ((side == "롱") & (cl <= a) & (a > 0)) | ((side == "숏") & (cl <= bshort) & (bshort > 0))
            for en, em in extra.items():
                rm = base_rm | em
                if rm.sum() == 0 and en == "없음":
                    continue
                m = metrics(df[~rm])
                rows.append(dict(a=a, b=bshort, extra=en, removed=int(rm.sum()), **m))
    ok = [r for r in rows if r["net"] >= 0.8 * b["net"]]
    ok.sort(key=lambda r: (r["neg"], -r["net"]))
    print("\n기준 순수익의 80%% 이상(≥ %s원)을 지키면서 손실 난 달이 적은 순 (%d개 중):" % (format(round(0.8 * b["net"]), ","), len(ok)))
    print("| 순위 | 규칙 | 제외 신호 | 진입 | 순수익 | 기준 대비 | 이익 난 달 | 거래 없는 달 | 손실 난 달 | 손실 달 합 | 연도별 손실 난 달 | 최대 하락 |\n|---|---|---|---|---|---|---|---|---|---|---|---|")
    for i, r in enumerate(ok[:8], 1):
        print("| %d | 롱 같은 날 신호 %s, 숏 %s 이하 제외%s | %d건 | %d건 | %s원 | %.0f%% | %d | %d | %d | %s원 | %d / %d / %d | %.1f%% |" % (i, "%d개" % r["a"] if r["a"] else "-", "%d개" % r["b"] if r["b"] else "-", "" if r["extra"] == "없음" else " + " + r["extra"], r["removed"], r["n"], format(round(r["net"]), ","), 100 * r["net"] / b["net"], r["pos"], r["zero"], r["neg"], format(round(r["negsum"]), ","), r["yn"][2024], r["yn"][2025], r["yn"][2026], 100 * r["mdd"]))
    print("(기준: 이익 난 달 %d / 거래 없는 달 %d / 손실 난 달 %d, 연도별 손실 %d / %d / %d)" % (b["pos"], b["zero"], b["neg"], b["yn"][2024], b["yn"][2025], b["yn"][2026]))
    import pickle
    pickle.dump([{k: v for k, v in r.items() if k != "log"} for r in rows], open("/tmp/claude-0/ana3y/monthrank.pkl", "wb"))
    if ok:
        best = ok[0]
        rm = ((side == "롱") & (cl <= best["a"]) & (best["a"] > 0)) | ((side == "숏") & (cl <= best["b"]) & (best["b"] > 0)) | extra[best["extra"]]
        m = metrics(df[~rm])
        print("\n1순위 월별:")
        print("| 월 | 순수익 | 기준 월 순수익 |\n|---|---|---|")
        for k, v in m["log"].items():
            print("| %d년 %d월 | %s원 | %s원 |" % (k[0], k[1], format(round(v[0]), "+,"), format(round(b["log"][k][0]), "+,")))


if __name__ == "__main__":
    b = None
    main()
