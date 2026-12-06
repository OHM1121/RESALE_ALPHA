"""2026-12-06 (building the swapping strategy into the program): the lone-signal rule of ENTRY_EDGE §48 counted FILLED trades per entry day and side (`cluster` of capbigloss.py), which uses the next day's fill - information a live program does not have when it places the order. This script counts the QUALIFIED SIGNALS of the signal close instead (what the program can know) and reruns the §48 account (5,000,000 won, 1/5 per entry, <= 5 positions, <= 2 entries a day, 30 % of a positive month withdrawn). Needs bigloss_df.pkl (capbigloss.py). Env ARTITRADE_ANALYSIS_WORK = ana3y."""
import os, sys, collections
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
os.environ.setdefault("ARTITRADE_ANALYSIS_WORK", "/tmp/claude-0/ana3y"); os.environ.setdefault("ARTITRADE_ANALYSIS_WORK2", os.environ["ARTITRADE_ANALYSIS_WORK"])
import numpy as np
import capcompound as C, capproof as P, capproof1 as P1, capmasters as M, capshort2 as S
import capmonthloss as L
import capmonthrank as R
import capbigloss as BG
import capfinal as F


def signal_counts():
    ad = M.daily_all(); perp = S.load_perp()
    k = ad["KRW-BTC"][0].set_index("d")["c"]; kma = k.rolling(50).mean()
    reg = {int(d): bool(k[d] > kma[d]) for d in k.index if not np.isnan(kma[d])}
    W = P.World(ad); W.up = reg
    cnt = collections.Counter()
    for m, pc in W.coins.items():
        up = np.array([reg.get(int(d), False) for d in pc["dd"]])
        ent = (pc["rsi"] < 20) & (pc["c"] > pc["ma150"]) & up & (pc["cnt"] >= 6) & ~np.isnan(pc["rsi"])
        for i in np.flatnonzero(ent):
            cnt[("롱", int(pc["dd"][i]))] += 1
    Pp = P1.prepare(perp)
    for coin, pc in Pp.items():
        ok = np.array([(not reg[int(d)]) if int(d) in reg else False for d in pc["dd"]])
        ent = (pc["rsi"] > 95) & ~np.isnan(pc["rsi"]) & ok & pc["brd"]
        for i in np.flatnonzero(ent):
            cnt[("숏", int(pc["dd"][i]))] += 1
    return cnt


def main():
    df = L.load(); b = R.metrics(df)
    cnt = signal_counts()
    df = df.copy()
    df["sigclust"] = [cnt.get((s, int(t) // 86400 - 1), 0) for s, t in zip(df["side"], df["t0"])]
    print("기준(필터 없음): 진입 %d건, 순수익 %s원, 손실 난 달 %d" % (b["n"], format(round(b["net"]), ","), b["neg"]))
    for name, col in (("체결된 건수 기준(§48)", "cluster"), ("신호 건수 기준(프로그램이 아는 값)", "sigclust")):
        rm = df[col].values <= 1
        m = R.metrics(df[~rm])
        print("%s: 제외 %d건, 진입 %d건, 순수익 %s원 (기준의 %.0f%%), 이익 난 달 %d / 거래 없는 달 %d / 손실 난 달 %d, 손실 달 합 %s원, 연도별 손실 난 달 %s, 최대 하락 %.1f%%" % (name, int(rm.sum()), m["n"], format(round(m["net"]), ","), 100 * m["net"] / b["net"], m["pos"], m["zero"], m["neg"], format(round(m["negsum"]), ","), dict(m["yn"]), 100 * m["mdd"]))
        for y in (2024, 2025, 2026):
            print("   %d년 순수익 %s원 (기준 %s원)" % (y, format(round(m["yp"][y]), ","), format(round(b["yp"][y]), ",")))
    df.to_pickle(os.path.join(os.environ["ARTITRADE_ANALYSIS_WORK"], "capsig_df.pkl"))


if __name__ == "__main__":
    main()
