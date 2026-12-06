"""2026-12-06 (owner: 'apply the liquidity limit our program uses'). The program scans the top 50 coins by 24h KRW trading value among all Upbit KRW markets (coin_universe_v0800). Rank of a coin on the signal day = rank of the previous completed UTC day (09:00 KST) turnover among all KRW markets listed today (fetchallkrw.py, survivorship) ; a signal is kept only if its coin ranks <= K (50). Applied to both sleeves (shorts: the coin's Upbit rank; the virtual-short universe of the program is the Bybit top 50 by perpetual turnover, not reproducible here). After the limit the 'lone signal' rule uses the number of same-side signals that day AMONG THE ELIGIBLE coins. Pair account of capmonthloss.py (417 signals, 5,000,000 won, 1/5, <= 5 positions, compounding, 30 % of a positive month withdrawn, 2024-01..2026-11). Env ARTITRADE_ANALYSIS_WORK = ana3y."""
import os, sys, json, glob, collections, datetime as dt
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
os.environ.setdefault("ARTITRADE_ANALYSIS_WORK", "/tmp/claude-0/ana3y")
os.environ.setdefault("ARTITRADE_ANALYSIS_WORK2", os.environ["ARTITRADE_ANALYSIS_WORK"])
import numpy as np
import pandas as pd
import capmonthloss as L
import capmonthrank as R

SEED = L.SEED


def ranks():
    cols = {}
    for f in sorted(glob.glob("/tmp/claude-0/ana3y/dayall/KRW-*.json")):
        rows = json.load(open(f))
        if rows:
            cols[os.path.basename(f)[:-5]] = pd.Series({int(d): float(v) for d, v in rows})
    t = pd.DataFrame(cols).sort_index()
    return t.rank(axis=1, ascending=False), t.shape


def figures(d):
    m = R.metrics(d)
    taken, log, total = L.sim(L.to_trades(d))
    gp = sum(o["pnl"] for o in taken if o["pnl"] > 0); gl = sum(o["pnl"] for o in taken if o["pnl"] < 0)
    m.update(gp=gp, gl=gl)
    return m


def main():
    rk, shape = ranks()
    print("KRW markets with data: %d, days %d" % (shape[1], shape[0]))
    df = L.load()
    def rank_of(x):
        coin = x.coin if x.side == "롱" else "KRW-" + x.coin
        day = x.t0 // 86400 - 1
        try:
            return rk.at[day, coin]
        except KeyError:
            return np.nan
    df["urank"] = [rank_of(x) for x in df.itertuples()]
    print("신호 중 업비트 순위를 찾지 못한 건:", int(df["urank"].isna().sum()))
    print("신호 업비트 순위 분포: 상위 50 이내 %d건, 51위 이후 %d건" % ((df["urank"] <= 50).sum(), (df["urank"] > 50).sum()))
    K = 50
    elig = df[df["urank"] <= K].copy()
    cnt = elig.groupby(["side", elig["t0"] // 86400]).size()
    elig["cluster2"] = [cnt[(s, t // 86400)] for s, t in zip(elig["side"], elig["t0"])]
    base = figures(df); lim = figures(elig)
    lone = elig[elig["cluster2"] > 1]; limlone = figures(lone)
    f = lambda v: format(round(v), ",") + "원"
    s = lambda v: format(round(v), "+,") + "원"
    print("\n| 구성 | 신호 | 진입 | 순수익 | 최종 총자산 | 이익 난 달 | 거래 없는 달 | 손실 난 달 | 손실 달 합 | 연도별 손실 난 달 | 최대 하락 |\n|---|---|---|---|---|---|---|---|---|---|---|")
    for name, d, m in (("제한 없음(60개 연구 코인)", df, base), ("프로그램 제한: 거래대금 상위 50개", elig, lim), ("상위 50개 + 혼자 나온 신호 제외", lone, limlone)):
        print("| %s | %d건 | %d건 | %s | %s | %d | %d | %d | %s | %d / %d / %d | %.1f%% |" % (name, len(d), m["n"], s(m["net"]), f(m["total"]), m["pos"], m["zero"], m["neg"], s(m["negsum"]), m["yn"][2024], m["yn"][2025], m["yn"][2026], 100 * m["mdd"]))
    print("\n(상위 50개 안에서 혼자 나온 신호 제외의 효과, R26) 이익 거래 합 %s -> %s (이익 감소 %s), 손실 거래 합 %s -> %s (손실 감소 %s), 순수익 변화 %s" % (s(lim["gp"]), s(limlone["gp"]), s(limlone["gp"] - lim["gp"]), s(lim["gl"]), s(limlone["gl"]), s(limlone["gl"] - lim["gl"]), s((limlone["gp"] + limlone["gl"]) - (lim["gp"] + lim["gl"]))))
    rem = df[df["urank"] > K]
    print("51위 이후 신호(제한으로 제외) %d건: 이익 신호 %d건 %+.1f%%p, 손실 신호 %d건 %+.1f%%p, 큰 손실 %d건" % (len(rem), (rem["r"] > 0).sum(), rem.loc[rem["r"] > 0, "r"].sum(), (rem["r"] <= 0).sum(), rem.loc[rem["r"] <= 0, "r"].sum(), (rem["r"] <= -6).sum()))
    print("\n월별 (상위 50개 + 혼자 나온 신호 제외):")
    print("| 월 | 순수익 | 상위 50개만(혼자 신호 포함) |\n|---|---|---|")
    for k, v in limlone["log"].items():
        print("| %d년 %d월 | %s | %s |" % (k[0], k[1], s(v[0]), s(lim["log"][k][0])))


if __name__ == "__main__":
    main()
