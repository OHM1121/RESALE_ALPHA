"""2026-12-06 (owner: 'yes' - liquidity filter): same account as capfinal.py (5,000,000 won, 1/5 per entry, <= 5 positions, <= 2 entries a day, 30 % of a positive month profit withdrawn, Upbit KRW BTC 50-day line) but a signal only counts when its coin is among the K most liquid of the 60 on the signal day, ranked by the coin's median daily turnover of the last 30 days (shorts: Binance perpetual quote volume; longs: Upbit KRW turnover). K = 60 (no filter), 30, 20, 10; fixed in advance, not tuned. Env ARTITRADE_ANALYSIS_WORK = ana3y."""
import os, sys, statistics, collections, datetime as dt
import numpy as np
import pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
os.environ.setdefault("ARTITRADE_ANALYSIS_WORK", "/tmp/claude-0/ana3y")
os.environ.setdefault("ARTITRADE_ANALYSIS_WORK2", os.environ["ARTITRADE_ANALYSIS_WORK"])
import capmasters as M
import capshort2 as S
import capcompound as C
import capwithdraw as WD
import capfinal as F

SEED = F.SEED


def rank_tables():
    ad = M.daily_all(); perp = S.load_perp()
    def ranks(series_by_coin):
        df = pd.DataFrame(series_by_coin)
        med = df.rolling(30, min_periods=20).median()
        return med.rank(axis=1, ascending=False)
    long_v = {m[4:]: D.set_index("d")["v"] for m, (D, c) in ad.items()}
    perp_v = {coin: D.set_index("d")["v"] for coin, (D, ft, fr) in perp.items()}
    return ranks(long_v), ranks(perp_v)


def main():
    rl, rs = rank_tables()
    tr = sorted(F.run("2024-01-01"), key=lambda x: x["t0"])
    first = (2024, 1)
    print("| 필터 | 신호 | 진입 | 총 자산 | 수익률 | 2024 순수익 | 2025 순수익 | 2026 순수익 | 11월 3개 합 | 11월 몫 | 손실 난 달 | 최대 하락 |\n|---|---|---|---|---|---|---|---|---|---|---|---|")
    for K in (60, 30, 20, 10):
        kept = []
        for x in tr:
            day = x["t0"] // 86400 - 1
            coin = x["m"][4:] if x["side"] == "롱" else x["m"]
            tab = rl if x["side"] == "롱" else rs
            try:
                rk = tab.at[day, coin]
            except KeyError:
                rk = np.nan
            if K == 60 or (not np.isnan(rk) and rk <= K):
                kept.append(x)
        taken, log, total, pool, acct, ent, cl = WD.simulate(kept, keep=0.70, frac=0.2, slots=5, first=first, last=(2026, 11))
        yp = collections.defaultdict(float)
        for (y, m), v in log.items():
            yp[y] += v[0]
        nov = sum(v[0] for (y, m), v in log.items() if m == 11); allp = sum(v[0] for v in log.values())
        neg = sum(1 for v in log.values() if v[0] < 0)
        peak = SEED; mdd = 0.0
        for k, (P, a, o, b, p) in log.items():
            w = b + p; peak = max(peak, w); mdd = max(mdd, (peak - w) / peak)
        print("| 거래대금 상위 %s | %d건 | %d건 | %s원 | %+.1f%% | %s원 | %s원 | %s원 | %s원 | %s | %d개월 | %.1f%% |" % ("전체 60 (필터 없음)" if K == 60 else str(K), len(kept), len(taken), format(round(total), ","), 100 * (total / SEED - 1), format(round(yp[2024]), "+,"), format(round(yp[2025]), "+,"), format(round(yp[2026]), "+,"), format(round(nov), "+,"), "%.0f%%" % (100 * nov / allp) if allp > 0 else "-", neg, 100 * mdd))
        if K in (20,):
            for key in sorted(log):
                if key[1] == 11:
                    print("   (상위 20) %d년 11월 순수익 %s원" % (key[0], format(round(log[key][0]), "+,")))
            print("   (상위 20) 2026-11 진입:", ", ".join("%s %+.1f%%" % (o["m"], o["r"]) for o in taken if dt.datetime.fromtimestamp(o["t0"], dt.timezone.utc).strftime("%Y-%m") == "2026-11"))


if __name__ == "__main__":
    main()
