"""2026-12-06 (owner: 'take every trade of candidates 1 and 4 (2024-2026) that lost 6 % or more, find what they have in common, and find the condition filter that hurts the profitable trades least').
All signals/trades of both sleeves on the Upbit KRW BTC 50-day line (capcompound.raw), net returns after costs and funding; big loser = net return <= -6 %. Features known at the signal close (the day before entry): signal-day gain, 3- and 7-day gain, 30-day gain, RSI(2), turnover multiple, liquidity rank, close position in the day's range, the coin's 14-day average daily range (volatility), market breadth (long: coins down >= 5 %, short: coins up >= 5 %), distance of Upbit BTC from its 50-day average, BTC 7-day change, number of same-side signals that day (cluster size), age of the data series, weekday of entry; shorts also the signal-day funding.
Filter search: every single condition 'feature >= cut' / '<= cut' at the 10 / 20 / ... / 90 % quantiles of the pool; measure removed big losers, removed winners (r > 0), the change of the sum of returns; train 2024-2025 / test 2026; permutation test of the best filter (shuffled outcomes). Env ARTITRADE_ANALYSIS_WORK = ana3y."""
import os, sys, bisect, statistics, collections, datetime as dt
import numpy as np
import pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
os.environ.setdefault("ARTITRADE_ANALYSIS_WORK", "/tmp/claude-0/ana3y")
os.environ.setdefault("ARTITRADE_ANALYSIS_WORK2", os.environ["ARTITRADE_ANALYSIS_WORK"])
import capmasters as M
import capshort2 as S
import capcompound as C


def sig_features():
    ad = M.daily_all(); perp = S.load_perp()
    k = ad["KRW-BTC"][0].set_index("d")["c"]; kma = k.rolling(50).mean()
    btc_dist = 100 * (k / kma - 1); btc7 = 100 * (k / k.shift(7) - 1)
    def table(src, is_long):
        out = {}; vmed = {}
        for coin, val in src.items():
            D = val[0]
            vmed[coin] = D.set_index("d")["v"].rolling(30).median().shift(1)
        rank = pd.DataFrame(vmed).rank(axis=1, ascending=False)
        rets = {coin: val[0].set_index("d")["c"].pct_change() for coin, val in src.items()}
        rdf = pd.DataFrame(rets)
        breadth = (rdf <= -0.05).sum(axis=1) if is_long else (rdf >= 0.05).sum(axis=1)
        for coin, val in src.items():
            D = val[0].reset_index(drop=True); d = D["d"].values; o = D["o"].values; h = D["h"].values; l = D["l"].values; c = D["c"].values; v = D["v"].values
            rs = M.rsi(D["c"], 2).values; v30 = D["v"].rolling(30).median().shift(1).values
            rng = (D["h"] - D["l"]) / D["c"]; rng14 = rng.rolling(14).mean().values
            first = d[0]
            for i in range(31, len(D)):
                if d[i] - d[i - 1] != 1 or d[i - 7] != d[i] - 7:
                    continue
                f = dict(ret1=100 * (c[i] / c[i - 1] - 1), ret3=100 * (c[i] / c[i - 3] - 1), ret7=100 * (c[i] / c[i - 7] - 1), prior30=100 * (c[i - 1] / c[i - 31] - 1) if d[i - 31] == d[i] - 31 else np.nan,
                         rsi2=rs[i], volx=v[i] / v30[i] if v30[i] else np.nan, rank=rank.at[d[i], coin] if d[i] in rank.index else np.nan,
                         closepos=(c[i] - l[i]) / (h[i] - l[i]) if h[i] > l[i] else np.nan, vol14=100 * rng14[i], breadth=breadth.get(d[i], np.nan),
                         btc_dist=btc_dist.get(d[i], np.nan), btc7=btc7.get(d[i], np.nan), age=int(d[i] - first))
                if not is_long:
                    ft, fr = val[1], val[2]
                    fi = bisect.bisect_right(ft, d[i] * 86400); fj = bisect.bisect_right(ft, (d[i] + 1) * 86400)
                    f["fund"] = 100 * sum(fr[fi:fj])
                out[(coin, int(d[i]))] = f
        return out
    return table({m: v for m, v in ad.items()}, True), table(perp, False)


def build():
    C.START = int(dt.datetime(2024, 1, 1, tzinfo=dt.timezone.utc).timestamp())
    tr = C.raw("U")
    tl, ts = sig_features()
    rows = []; cluster = collections.Counter()
    for x in tr:
        cluster[(x["side"], x["t0"] // 86400)] += 1
    for x in tr:
        day = x["t0"] // 86400 - 1
        f = (tl if x["side"] == "롱" else ts).get((x["m"], day))
        if not f:
            f = {}                      # fix 2026-12-06: a trade without features (series too short) stays in the table with NaN features
        g = dict(f); g.update(side=x["side"], coin=x["m"], t0=x["t0"], t1=x["t1"], r=x["r"], year=dt.datetime.fromtimestamp(x["t0"], dt.timezone.utc).year,
                 cluster=cluster[(x["side"], x["t0"] // 86400)], dow=dt.datetime.fromtimestamp(x["t0"], dt.timezone.utc).weekday())
        rows.append(g)
    return pd.DataFrame(rows)


FEATS = ["ret1", "ret3", "ret7", "prior30", "rsi2", "volx", "rank", "closepos", "vol14", "breadth", "btc_dist", "btc7", "cluster", "age", "dow", "fund"]


def analyse(df, label):
    big = df["r"] <= -6
    print("\n=== %s: 거래 %d건, 큰 손실(-6%% 이하) %d건 (%.0f%%), 이익 거래 %d건, 큰 손실 합계 %+.1f%%p, 이익 합계 %+.1f%%p, 전체 합계 %+.1f%%p ===" % (label, len(df), big.sum(), 100 * big.mean(), (df["r"] > 0).sum(), df.loc[big, "r"].sum(), df.loc[df["r"] > 0, "r"].sum(), df["r"].sum()))
    print("| 특징 | 큰 손실 평균 | 나머지 평균 | 큰 손실의 위치(전체 중 백분위) |\n|---|---|---|---|")
    for f in FEATS:
        if f not in df or df[f].notna().sum() < 10:
            continue
        a = df.loc[big, f].dropna(); b = df.loc[~big, f].dropna()
        if len(a) < 3:
            continue
        pct = 100 * np.mean([(df[f].dropna() <= v).mean() for v in a])
        print("| %s | %.2f | %.2f | %.0f%% |" % (f, a.mean(), b.mean(), pct))


def filters(df, label, min_cover=0.0):
    big = (df["r"] <= -6).values; r = df["r"].values; res = []
    for f in FEATS:
        if f not in df or df[f].notna().sum() < 30:
            continue
        x = df[f].values
        for q in (10, 20, 30, 40, 50, 60, 70, 80, 90):
            cut = np.nanpercentile(x, q)
            for side, m in ((">=", x >= cut), ("<=", x <= cut)):
                m = np.where(np.isnan(x), False, m)
                nb = int((m & big).sum()); nw = int((m & (r > 0)).sum()); rem = r[m]
                if nb < 3:
                    continue
                res.append(dict(feat=f, op=side, cut=cut, removed=int(m.sum()), big=nb, wins=nw, win_sum=float(r[m & (r > 0)].sum()), net=float(-rem.sum()), big_sum=float(r[m & big].sum())))
    return res


def main():
    df = build()
    df.to_pickle("/tmp/claude-0/ana3y/bigloss_df.pkl")
    print("전체 거래 %d건 (롱 %d건, 숏 %d건)" % (len(df), (df["side"] == "롱").sum(), (df["side"] == "숏").sum()))
    big = df[df["r"] <= -6]
    print("큰 손실(-6%% 이하): %d건 — 롱 %d건, 숏 %d건; 연도별 %s" % (len(big), (big["side"] == "롱").sum(), (big["side"] == "숏").sum(), big.groupby("year").size().to_dict()))
    print("\n큰 손실 거래 목록:")
    print("| 진입일 | 구분 | 코인 | 수익률 | 신호일 상승 | 7일 상승 | 변동폭(14일 평균) | 유동성 순위 | 거래량 배수 | 클러스터(같은 날 신호 수) |\n|---|---|---|---|---|---|---|---|---|---|")
    for _, x in big.sort_values("r").iterrows():
        print("| %s | %s | %s | %+.1f%% | %+.0f%% | %+.0f%% | %.1f%% | %s | %s | %d건 |" % (dt.datetime.fromtimestamp(x["t0"], dt.timezone.utc).strftime("%Y-%m-%d"), x["side"], x["coin"], x["r"], x["ret1"], x["ret7"], x["vol14"], "%d위" % x["rank"] if not np.isnan(x["rank"]) else "-", "%.1f배" % x["volx"] if not np.isnan(x["volx"]) else "-", x["cluster"]))
    for lab, d in (("후보1+후보4 전체", df), ("후보1(숏)", df[df["side"] == "숏"]), ("후보4(롱)", df[df["side"] == "롱"])):
        analyse(d, lab)


if __name__ == "__main__":
    main()
