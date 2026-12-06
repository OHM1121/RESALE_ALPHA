"""2026-12-06 (owner, with a screenshot of the app's MA screen: +52,430 won, 7 closed trades all won, 10 held: 'under some CONDITION the entry itself is not bad - find the condition; a condition may be the market state, like the swapping strategy').
The entries of the coin MA 30m and MarketTrend 30m of capbt30 / capnet (same candles, rules, top-50 gate, costs, 2024-12-06 .. 2026-12-01) are described by features KNOWN AT THE SIGNAL BAR (nothing after it):
  BTC: daily regime (previous UTC day close above / below its 50-day average), distance to that line, 24 h and 7 d return; market: share of the 101 coins up over 24 h, median 24 h return;
  coin: 6 h / 24 h / 7 d return, distance from its MA120, RSI(14), range of the last 24 h, volume of the last 24 h against the previous 7 days, KST hour, weekday, turnover rank, spread cost; cluster = number of signals of the strategy in the same bar.
Search: every feature x cut {20, 40, 60, 80 % quantile} x {<=, >=} plus the two BTC regime states. A condition is kept when, on the FIRST TWO THIRDS of the entry dates, n >= 120 and the mean net % per trade is > 0 in each of the two thirds; it is then judged on the LAST THIRD (untouched). Null: the net results are shuffled inside each month (features kept) 200 times and the same kept-count is made: how many conditions pass by chance.
R26 on the account: for the kept conditions that also pass the last third, the account of capnet.simulate is run with only the entries that satisfy the condition and compared with the plain account; profit given up / loss avoided are the baseline account's own won results of the removed entries.
Env ARTITRADE_ANALYSIS_WORK = ana3y."""
import os, sys, json, glob, pickle, statistics, collections, datetime as dt
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
os.environ.setdefault("ARTITRADE_ANALYSIS_WORK", "/tmp/claude-0/ana3y"); os.environ.setdefault("ARTITRADE_ANALYSIS_WORK2", os.environ["ARTITRADE_ANALYSIS_WORK"])
import numpy as np
import pandas as pd
import capbt30 as B
import capnet as N

W = B.W; STEP = 1800


def rsi_arr(c, p=14):
    s = pd.Series(c); d = s.diff(); up = d.clip(lower=0); dn = -d.clip(upper=0)
    au = up.ewm(alpha=1.0 / p, adjust=False).mean(); ad = dn.ewm(alpha=1.0 / p, adjust=False).mean()
    return (100 - 100 / (1 + au / ad.replace(0, np.nan))).values


def load_all():
    files = sorted(glob.glob(os.path.join(W, "c30", "KRW-*.json")))
    btc = json.load(open(os.path.join(W, "c30", "KRW-BTC.json")))
    T0 = btc[0][0]; n = len(btc)
    C = {}; V = {}; H = {}; L = {}
    for f in files:
        m = os.path.basename(f)[:-5]; rows = json.load(open(f))
        if len(rows) <= 400:
            continue
        c = np.full(n, np.nan); v = np.full(n, np.nan); h = np.full(n, np.nan); l = np.full(n, np.nan)
        for r in rows:
            k = (r[0] - T0) // STEP
            if 0 <= k < n:
                c[k] = r[4]; v[k] = r[5]; h[k] = r[2]; l[k] = r[3]
        C[m] = c; V[m] = v; H[m] = h; L[m] = l
    return T0, n, C, V, H, L


def build_features():
    T0, n, C, V, H, L = load_all()
    t = T0 + np.arange(n) * STEP
    btc = pd.Series(C["KRW-BTC"])
    # daily regime from the 30m closes: last bar of each UTC day
    day = t // 86400
    dclose = pd.Series(C["KRW-BTC"], index=day).groupby(level=0).last()
    dma = dclose.rolling(50).mean()
    reg_d = (dclose > dma); dist_d = (dclose / dma - 1) * 100
    prev = lambda ser: pd.Series(day).map(lambda d: ser.get(d - 1, np.nan)).values
    f = {"btc_up50d": prev(reg_d.astype(float).where(dma.notna())), "btc_dist50d": prev(dist_d),
         "btc_r24": (btc / btc.shift(48) - 1).values * 100, "btc_r7d": (btc / btc.shift(336) - 1).values * 100}
    R24 = {m: c / pd.Series(c).shift(48).values - 1 for m, c in C.items()}
    mat = np.vstack([R24[m] for m in C])
    f["mkt_up24"] = np.nanmean(np.where(np.isnan(mat), np.nan, (mat > 0).astype(float)), axis=0) * 100
    f["mkt_med24"] = np.nanmedian(mat, axis=0) * 100
    coin = {}
    for m, c in C.items():
        s = pd.Series(c); ma120 = s.rolling(120).mean().values
        rng = (pd.Series(H[m]).rolling(48).max() / pd.Series(L[m]).rolling(48).min() - 1).values * 100
        v = pd.Series(V[m]); vx = (v.rolling(48).sum() / (v.shift(48).rolling(336).mean() * 48)).values
        coin[m] = dict(r6=(s / s.shift(12) - 1).values * 100, r24=(s / s.shift(48) - 1).values * 100, r7d=(s / s.shift(336) - 1).values * 100, dist120=(s / ma120 - 1).values * 100, rsi14=rsi_arr(c, 14), range24=rng, volx=vx)
    return T0, n, f, coin


def trade_table(res, T0, f, coin, kind):
    import capbt30 as B2
    rk = B2.load_ranks()
    rows = []
    cnt = collections.Counter(x["t0"] for x in res)
    for x in res:
        k = (x["t0"] - T0) // STEP - (1 if kind == "MT" else 0)
        m = x["m"]; cm = coin[m]
        if k < 340:
            continue
        d = dt.datetime.fromtimestamp(x["t0"] + 9 * 3600, dt.timezone.utc)
        try:
            rank = rk.at[x["t0"] // 86400 - 1, m]
        except KeyError:
            rank = np.nan
        row = dict(t0=x["t0"], t1=x["t1"], m=m, r=x["r"], cost=x["cost"], hour=d.hour, wday=d.weekday(), rank=rank, cluster=cnt[x["t0"]],
                   btc_up50d=f["btc_up50d"][k], btc_dist50d=f["btc_dist50d"][k], btc_r24=f["btc_r24"][k], btc_r7d=f["btc_r7d"][k], mkt_up24=f["mkt_up24"][k], mkt_med24=f["mkt_med24"][k])
        for key in ("r6", "r24", "r7d", "dist120", "rsi14", "range24", "volx"):
            row["c_" + key] = cm[key][k]
        rows.append(row)
    return pd.DataFrame(rows)


FEATS = ["btc_dist50d", "btc_r24", "btc_r7d", "mkt_up24", "mkt_med24", "c_r6", "c_r24", "c_r7d", "c_dist120", "c_rsi14", "c_range24", "c_volx", "hour", "wday", "rank", "cost", "cluster"]


def conditions(df):
    conds = [("BTC 일봉 50일선 위", df["btc_up50d"].values == 1.0), ("BTC 일봉 50일선 아래", df["btc_up50d"].values == 0.0)]
    for ft in FEATS:
        v = df[ft].values.astype(float)
        for q in (20, 40, 60, 80):
            cut = np.nanpercentile(v, q)
            conds.append(("%s <= %.3g (하위 %d%%)" % (ft, cut, q), v <= cut)); conds.append(("%s >= %.3g (상위 %d%%)" % (ft, 100 - 0 if False else cut, 100 - q), v >= cut))
    return conds


def evaluate(df, conds, cuts):
    r = df["r"].values; t = df["t0"].values; out = []
    th_idx = [(t >= lo) & (t < hi) for lo, hi in cuts]
    for name, mask in conds:
        m = np.nan_to_num(mask.astype(float)).astype(bool)
        if m.sum() < 40:
            out.append(None); continue
        ths = [(r[m & ix].mean() if (m & ix).sum() >= 20 else np.nan) for ix in th_idx]
        ns = [int((m & ix).sum()) for ix in th_idx]
        g = r[m & (r > 0)].sum(); L = -r[m & (r < 0)].sum()
        out.append(dict(name=name, n=int(m.sum()), mean=float(r[m].mean()), pf=float(g / L) if L else 99.0, th=ths, ns=ns))
    return out


def main():
    T0, n, f, coin = build_features()
    res = pickle.load(open(os.path.join(W, "capnet_trades.pkl"), "rb"))
    tabs = {"MA": trade_table(res["MA"], T0, f, coin, "MA"), "MT": trade_table(res["MT"], T0, f, coin, "MT")}
    rng = np.random.default_rng(1)
    for kind, name in (("MA", "코인 MA 30분"), ("MT", "코인 마켓트렌드 30분")):
        df = tabs[kind]; t = np.sort(df["t0"].values); k = len(t)
        cuts = [(0, t[k // 3]), (t[k // 3], t[2 * k // 3]), (t[2 * k // 3], 10 ** 12)]
        conds = conditions(df); ev = evaluate(df, conds, cuts)
        print("\n### %s: 진입 %d건, 전체 평균 %+.2f%%, 3구간 평균 %s" % (name, len(df), df["r"].mean(), ["%+.2f%%" % df[(df.t0 >= lo) & (df.t0 < hi)]["r"].mean() for lo, hi in cuts]))
        for lab, mk in (("BTC 일봉 50일선 위", df["btc_up50d"] == 1.0), ("BTC 일봉 50일선 아래", df["btc_up50d"] == 0.0)):
            s = df[mk]; print("   %s: %d건, 평균 %+.2f%%, 3구간 %s" % (lab, len(s), s["r"].mean(), ["%+.2f%%(%d건)" % (s[(s.t0 >= lo) & (s.t0 < hi)]["r"].mean(), ((s.t0 >= lo) & (s.t0 < hi)).sum()) for lo, hi in cuts]))
        keep = [e for e in ev if e and e["n"] >= 120 and all((not np.isnan(v)) and v > 0 for v in e["th"][:2]) and e["ns"][0] >= 40 and e["ns"][1] >= 40]
        passed = [e for e in keep if (not np.isnan(e["th"][2])) and e["th"][2] > 0 and e["ns"][2] >= 30]
        print("   조건 %d개 중 앞 2구간 모두 플러스(표본 충분) %d개, 그중 마지막 구간(검증)도 플러스 %d개" % (len([e for e in ev if e]), len(keep), len(passed)))
        # null: shuffle r inside each month
        mon = pd.to_datetime(df["t0"], unit="s").dt.to_period("M").values; cnt_k = []; cnt_p = []
        for _ in range(200):
            d2 = df.copy(); rr = d2["r"].values.copy()
            for mth in np.unique(mon):
                ix = np.flatnonzero(mon == mth); rr[ix] = rng.permutation(rr[ix])
            d2["r"] = rr; e2 = evaluate(d2, conds, cuts)
            kk = [e for e in e2 if e and e["n"] >= 120 and all((not np.isnan(v)) and v > 0 for v in e["th"][:2]) and e["ns"][0] >= 40 and e["ns"][1] >= 40]
            cnt_k.append(len(kk)); cnt_p.append(sum(1 for e in kk if (not np.isnan(e["th"][2])) and e["th"][2] > 0 and e["ns"][2] >= 30))
        print("   우연(월별로 결과를 섞은 200번): 앞 2구간 플러스 평균 %.1f개 (최대 %d), 마지막 구간까지 플러스 평균 %.1f개 (최대 %d)" % (np.mean(cnt_k), max(cnt_k), np.mean(cnt_p), max(cnt_p)))
        passed.sort(key=lambda e: -(e["th"][2]))
        print("   앞 2구간·마지막 구간 모두 플러스인 조건 (상위 12):")
        for e in passed[:12]:
            print("   - %s: %d건, 평균 %+.2f%%, 이익/손실 합 %.2f, 3구간 %s (%s건)" % (e["name"], e["n"], e["mean"], e["pf"], ["%+.2f%%" % v for v in e["th"]], e["ns"]))
        # best by mean overall for context
        top = sorted([e for e in ev if e and e["n"] >= 300], key=lambda e: -e["mean"])[:5]
        print("   참고: 표본 300건 이상 중 전체 평균이 가장 높은 조건 5개:")
        for e in top:
            print("   · %s: %d건, 평균 %+.2f%%, 3구간 %s" % (e["name"], e["n"], e["mean"], ["%+.2f%%" % v for v in e["th"]]))
        pickle.dump((df, passed), open(os.path.join(W, "capcond_%s.pkl" % kind), "wb"))


if __name__ == "__main__":
    main()
