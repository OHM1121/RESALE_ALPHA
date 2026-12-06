"""2026-12-06 (owner, unasked-analysis rule: 'what do the small coins that surged have in common, 2024-2026, which pattern preceded the surge, and what followed?').
(A) SURGE STUDY: every coin-day of the 60 Binance perpetuals (2024-01 .. 2026-11, daily bars, UTC day = 09:00 KST) with a daily gain >= +15 % (and >= +25 %): liquidity rank on that day (median daily turnover of the previous 30 days, 1 = most liquid), age of the perpetual in the data, volume multiple (turnover / previous 30-day median), 30-day gain before, where the day closed inside its range, BTC regime (BTCUSDT vs its 50-day average), breadth (number of the 60 coins up >= 5 % that day), funding paid that day; then what followed: next day, next 5 days, lowest low / highest high of the next 5 days relative to the surge close.
(B) the short trades of candidate 1 (Upbit line, capfinal raw trades): winners vs losers with the same features. Env ARTITRADE_ANALYSIS_WORK = ana3y."""
import os, sys, statistics, collections, datetime as dt, bisect
import numpy as np
import pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
os.environ.setdefault("ARTITRADE_ANALYSIS_WORK", "/tmp/claude-0/ana3y")
os.environ.setdefault("ARTITRADE_ANALYSIS_WORK2", os.environ["ARTITRADE_ANALYSIS_WORK"])
import capshort2 as S
import capfinal as F


def build():
    perp = S.load_perp()
    coins = sorted(perp)
    first_day = {c: int(perp[c][0]["d"].iloc[0]) for c in coins}
    start = min(first_day.values())
    vmed = pd.DataFrame({c: perp[c][0].set_index("d")["v"].rolling(30).median().shift(1) for c in coins})
    rank = vmed.rank(axis=1, ascending=False)
    btc = perp["BTC"][0].set_index("d")["c"]; bma = btc.rolling(50).mean()
    rets = {c: perp[c][0].set_index("d")["c"].pct_change() for c in coins}
    breadth = pd.DataFrame(rets).ge(0.05).sum(axis=1)
    rows = []
    for c in coins:
        D, ft, fr = perp[c]
        D = D.reset_index(drop=True)
        d = D["d"].values; o = D["o"].values; h = D["h"].values; l = D["l"].values; cl = D["c"].values; v = D["v"].values
        v30 = D["v"].rolling(30).median().shift(1).values
        for i in range(31, len(D) - 6):
            if d[i] - d[i - 1] != 1 or d[i + 5] - d[i] != 5:
                continue
            r = cl[i] / cl[i - 1] - 1
            if r < 0.15:
                continue
            fi = bisect.bisect_right(ft, d[i] * 86400); fj = bisect.bisect_right(ft, (d[i] + 1) * 86400)
            rows.append(dict(coin=c, day=int(d[i]), ret=100 * r, rank=rank.at[d[i], c] if d[i] in rank.index else np.nan,
                             age=int(d[i] - first_day[c]), newlist=first_day[c] > start + 5,
                             volx=v[i] / v30[i] if v30[i] and not np.isnan(v30[i]) else np.nan,
                             prior30=100 * (cl[i - 1] / cl[i - 31] - 1), closepos=(cl[i] - l[i]) / (h[i] - l[i]) if h[i] > l[i] else np.nan,
                             btc_below=bool(btc.get(d[i], np.nan) < bma.get(d[i], np.nan)), btc_ret=100 * (btc.get(d[i], np.nan) / btc.get(d[i] - 1, np.nan) - 1),
                             breadth=int(breadth.get(d[i], 0)), fund=100 * sum(fr[fi:fj]),
                             n1=100 * (cl[i + 1] / cl[i] - 1), n5=100 * (cl[i + 5] / cl[i] - 1),
                             low5=100 * (min(l[i + 1:i + 6]) / cl[i] - 1), high5=100 * (max(h[i + 1:i + 6]) / cl[i] - 1)))
    return pd.DataFrame(rows), rank


def show(df, title, mask_list):
    print("\n" + title)
    print("| 구분 | 급등 건수 | 다음날 평균 | 5일 뒤 평균 | 5일 뒤 −10% 이하 비율 | 5일 안 최저점(평균) | 5일 안 최고점(평균) |\n|---|---|---|---|---|---|---|")
    for name, m in mask_list:
        x = df[m]
        if len(x) < 5:
            print("| %s | %d건 | - | - | - | - | - |" % (name, len(x))); continue
        print("| %s | %d건 | %+.1f%% | %+.1f%% | %.0f%% | %+.1f%% | %+.1f%% |" % (name, len(x), x["n1"].mean(), x["n5"].mean(), 100 * (x["n5"] <= -10).mean(), x["low5"].mean(), x["high5"].mean()))


def main():
    df, rank = build()
    print("급등(하루 +15%% 이상) 총 %d건, 코인 %d개, 기간 2024-01~2026-11" % (len(df), df["coin"].nunique()))
    big = df["ret"] >= 25
    top20 = df["rank"] <= 20; mid = (df["rank"] > 20) & (df["rank"] <= 40); low = df["rank"] > 40
    show(df, "(A1) 유동성별 (하루 +15% 이상)", [("거래대금 상위 20위", top20), ("21~40위", mid), ("41~60위(소형)", low), ("전체", df["ret"] >= 15)])
    show(df, "(A2) 급등 크기별", [("+15~25%", (df["ret"] < 25)), ("+25% 이상", big), ("+25% 이상 & 소형(41~60위)", big & low)])
    show(df, "(A3) 신규 상장 여부 (자료 시작 후 새로 생긴 선물)", [("기존 코인", ~df["newlist"]), ("신규 상장(첫 90일 이내)", df["newlist"] & (df["age"] <= 90)), ("신규 상장(90일 이후)", df["newlist"] & (df["age"] > 90))])
    show(df, "(A4) 거래량 배수 (그날 거래대금 / 직전 30일 중앙값)", [("2배 미만", df["volx"] < 2), ("2~5배", (df["volx"] >= 2) & (df["volx"] < 5)), ("5배 이상", df["volx"] >= 5)])
    show(df, "(A5) 그날 종가 위치 (고가 대비)", [("고가 근처 마감(상위 20% 구간)", df["closepos"] >= 0.8), ("중간", (df["closepos"] < 0.8) & (df["closepos"] >= 0.5)), ("윗꼬리(하위 50% 구간)", df["closepos"] < 0.5)])
    show(df, "(A6) BTC 상태", [("BTC가 50일선 아래", df["btc_below"]), ("BTC가 50일선 위", ~df["btc_below"])])
    show(df, "(A7) 급등 직전 30일 흐름", [("직전 30일 -20% 이하(바닥에서 급등)", df["prior30"] <= -20), ("직전 30일 -20~+20%", (df["prior30"] > -20) & (df["prior30"] < 20)), ("직전 30일 +20% 이상(이미 오른 뒤)", df["prior30"] >= 20)])
    show(df, "(A8) 시장 전체 급등 폭 (그날 +5% 이상인 코인 수)", [("0~5개", df["breadth"] <= 5), ("6~12개", (df["breadth"] >= 6) & (df["breadth"] <= 12)), ("13개 이상", df["breadth"] >= 13)])
    show(df, "(A9) 펀딩비(그날 합계)", [("펀딩 0.05% 미만", df["fund"] < 0.05), ("펀딩 0.05% 이상(롱 쏠림)", df["fund"] >= 0.05)])
    print("\n연도별 소형(41~60위)·+25% 이상 급등 건수:", {y: int((big & low & (pd.to_datetime(df['day'] * 86400, unit='s').dt.year == y)).sum()) for y in (2024, 2025, 2026)})
    # (B) trades
    tr = [x for x in F.run("2024-01-01") if x["side"] == "숏"]
    day_rows = {(r.coin, r.day): r for r in df.itertuples()}
    print("\n(B) 후보1 숏 거래 %d건 중 큰 이익(+15%% 이상)·큰 손실(−5%% 이하) 비교" % len(tr))
    rows = []
    for x in tr:
        key = (x["m"], x["t0"] // 86400 - 1)
        r = day_rows.get(key)
        rows.append((x["r"], x["m"], key[1], r))
    top = sorted(rows, key=lambda z: -z[0])[:12]
    print("| 진입일 | 코인 | 수익률 | 신호일 급등 | 유동성 순위 | 거래량 배수 | 직전 30일 | 신호 후 5일 |\n|---|---|---|---|---|---|---|---|")
    for rr, m, day, r in top:
        dd = dt.datetime.fromtimestamp((day + 1) * 86400, dt.timezone.utc).strftime("%Y-%m-%d")
        print("| %s | %s | %+.1f%% | %s | %s | %s | %s | %s |" % (dd, m, rr, "%+.0f%%" % r.ret if r else "(+15% 미만)", "%d위" % r.rank if r and not np.isnan(r.rank) else "-", "%.1f배" % r.volx if r and not np.isnan(r.volx) else "-", "%+.0f%%" % r.prior30 if r else "-", "%+.1f%%" % r.n5 if r else "-"))


if __name__ == "__main__":
    main()
