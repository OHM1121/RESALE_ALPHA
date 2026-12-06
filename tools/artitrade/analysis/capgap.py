"""2026-12-06 (owner: 'what if we do not enter when BTC is close to its 50-day line?'). Candidates 1 + 4 (every signal of capbigloss.py, Upbit KRW BTC line), a signal is skipped when BTC's distance from the line on the signal day (long: above, short: below, in %) is below X %; account of capfinal.py (5,000,000 won, 1/5 per entry, <= 5 positions, <= 2 entries a day, compounding with 30 % of a positive month withdrawn, 2024-01..2026-11). X = 0 (no filter), 1, 2, 3, 4, 5 %. Also long only and short only. Env ARTITRADE_ANALYSIS_WORK = ana3y; needs bigloss_df.pkl."""
import os, sys, collections, datetime as dt
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
os.environ.setdefault("ARTITRADE_ANALYSIS_WORK", "/tmp/claude-0/ana3y")
os.environ.setdefault("ARTITRADE_ANALYSIS_WORK2", os.environ["ARTITRADE_ANALYSIS_WORK"])
import numpy as np
import pandas as pd
import capwithdraw as WD
import capfinal as F

SEED = F.SEED


def trades(df):
    out = []
    for x in df.itertuples():
        out.append(dict(t0=x.t0, t1=x.t1, r=x.r, side=x.side, m=x.coin, gap=(x.btc_dist if x.side == "롱" else -x.btc_dist)))
    return sorted(out, key=lambda z: z["t0"])


def run(tr):
    taken, log, total, pool, acct, ent, cl = WD.simulate(tr, keep=0.70, frac=0.2, slots=5, first=(2024, 1), last=(2026, 11))
    yp = collections.defaultdict(float)
    for (y, m), v in log.items():
        yp[y] += v[0]
    peak = SEED; mdd = 0.0
    for k, (P, a, o, b, p) in log.items():
        w = b + p; peak = max(peak, w); mdd = max(mdd, (peak - w) / peak)
    return len(taken), total, yp, sum(1 for v in log.values() if v[0] < 0), mdd


def main():
    df = pd.read_pickle("/tmp/claude-0/ana3y/bigloss_df.pkl")
    for lab, d in (("후보1 + 후보4", df), ("후보1(숏)만", df[df["side"] == "숏"]), ("후보4(롱)만", df[df["side"] == "롱"])):
        tr = trades(d)
        print("\n" + lab)
        print("| BTC 거리 하한 | 남은 신호 | 진입 | 최종 총자산 | 수익률 | 2024 | 2025 | 2026 | 손실 난 달 | 최대 하락 |\n|---|---|---|---|---|---|---|---|---|---|")
        for X in (0, 1, 2, 3, 4, 5):
            kept = [x for x in tr if np.isnan(x["gap"]) or x["gap"] >= X]
            n, total, yp, neg, mdd = run(kept)
            print("| %s | %d건 | %d건 | %s원 | %+.1f%% | %s | %s | %s | %d개월 | %.1f%% |" % ("없음(지금)" if X == 0 else "%d%% 이상일 때만 진입" % X, len(kept), n, format(round(total), ","), 100 * (total / SEED - 1), format(round(yp[2024]), "+,"), format(round(yp[2025]), "+,"), format(round(yp[2026]), "+,"), neg, 100 * mdd))


if __name__ == "__main__":
    main()
