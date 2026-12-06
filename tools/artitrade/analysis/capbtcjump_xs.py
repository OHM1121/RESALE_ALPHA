"""2026-12-06 (owner: 'the plain basket is flat - build a strategy that earns after a BTC jump').
Cross-section after a BTC jump: for every event (BTC 24 h return first >= 5 %, 24 h cooldown, one event at a time) and every top-50 coin (previous UTC day) that has a candle, features KNOWN AT THE TRIGGER BAR are related to the coin's later return (entry at the next bar's open, exit at the close 24 h / 72 h after the trigger). Features: r6, r24, r7d (own returns), dist120 (close / 120-bar average - 1), rsi14, volx (value of the last 24 h / mean of the previous 7 days), range24 (high / low of 24 h), beta (to BTC over 30 days), rank (turnover rank), cost (spread).
Measures per feature and horizon: mean rank correlation (IC) across events with its t-value, the net mean of the TOP 20 % and of the BOTTOM 20 % by that feature (long the top / short the bottom, costs: long research cost + 0.10 %, short 0.30 % round trip), thirds of the events. Two data sets with ALIGNED time grids (1h, 60 research coins, 2024-01 ..; 30m, 101 coins, 2024-10 ..). A feature counts as a lead only when the sign of the IC agrees in both data sets.
Env ARTITRADE_ANALYSIS_WORK = ana3y."""
import os, sys, json, glob, datetime as dt, statistics
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
os.environ.setdefault("ARTITRADE_ANALYSIS_WORK", "/tmp/claude-0/ana3y"); os.environ.setdefault("ARTITRADE_ANALYSIS_WORK2", os.environ["ARTITRADE_ANALYSIS_WORK"])
import numpy as np, pandas as pd
import capmasters as M
import capbtcjump as J
import capbtcjump_month as H
import edgetest as E

FEATS = ["r6", "r24", "r7d", "dist120", "rsi14", "volx", "range24", "beta", "rank"]
SHORT_COST = 0.30


def rsi_arr(c, p=14):
    s = pd.Series(c); d = s.diff(); up = d.clip(lower=0); dn = -d.clip(upper=0)
    au = up.ewm(alpha=1 / p, adjust=False).mean(); ad = dn.ewm(alpha=1 / p, adjust=False).mean()
    return (100 - 100 / (1 + au / ad.replace(0, np.nan))).values


def prep_1h():
    T0, n, arr = M.A.load(); coins = [m for m in arr if m != "KRW-BTC"]
    C = {m: np.where(arr[m]["has"] > 0, arr[m]["C"], np.nan) for m in coins}; O = {m: np.where(arr[m]["has"] > 0, arr[m]["O"], np.nan) for m in coins}
    Hh = {m: np.where(arr[m]["has"] > 0, arr[m]["H"], np.nan) for m in coins}; L = {m: np.where(arr[m]["has"] > 0, arr[m]["L"], np.nan) for m in coins}
    V = {m: np.where(arr[m]["has"] > 0, arr[m]["V"], np.nan) for m in coins}
    cb = pd.Series(np.where(arr["KRW-BTC"]["has"] > 0, arr["KRW-BTC"]["C"], np.nan)).ffill().values
    cost = {m: float(arr[m]["cost"]) + 0.1 for m in coins}
    return dict(T0=T0, step=3600, b=1, n=n, C=C, O=O, H=Hh, L=L, V=V, cb=cb, cost=cost, rk=H.ranks(), start=0)


def prep_30m():
    btc = json.load(open(os.path.join(J.W, "c30", "KRW-BTC.json"))); T0 = btc[0][0]; n = (btc[-1][0] - T0) // 1800 + 1
    cb = np.full(n, np.nan)
    for r in btc:
        k = (r[0] - T0) // 1800
        if 0 <= k < n: cb[k] = r[4]
    cb = pd.Series(cb).ffill().values; C = {}; O = {}; Hh = {}; L = {}; V = {}; cost = {}
    for f in sorted(glob.glob(os.path.join(J.W, "c30", "KRW-*.json"))):
        m = os.path.basename(f)[:-5]
        if m == "KRW-BTC": continue
        rows = json.load(open(f))
        if len(rows) <= 400: continue
        arrs = [np.full(n, np.nan) for _ in range(5)]
        for r in rows:
            k = (r[0] - T0) // 1800
            if 0 <= k < n: arrs[0][k] = r[1]; arrs[1][k] = r[2]; arrs[2][k] = r[3]; arrs[3][k] = r[4]; arrs[4][k] = r[5]
        O[m], Hh[m], L[m], C[m], V[m] = arrs; cost[m] = E.coin_cost(m, -1.0) + 0.1
    return dict(T0=T0, step=1800, b=2, n=n, C=C, O=O, H=Hh, L=L, V=V, cb=cb, cost=cost, rk=J.B.load_ranks(), start=int(dt.datetime(2024, 10, 20, tzinfo=dt.timezone.utc).timestamp()))


def panel(D):
    b = D["b"]; n = D["n"]; cb = D["cb"]; coins = list(D["C"]); w24 = 24 * b
    r24b = np.full(n, np.nan); r24b[w24:] = cb[w24:] / cb[:-w24] - 1
    eps = []; last = -10 ** 9
    for i in np.flatnonzero(np.nan_to_num(r24b, nan=-1) >= 0.05):
        if i - last > w24: eps.append(int(i))
        last = int(i)
    feats = {}
    btc_ret = np.diff(cb, prepend=np.nan) / cb
    for m in coins:
        c = D["C"][m]; s = pd.Series(c)
        ma120 = s.rolling(120).mean().values; v = pd.Series(D["V"][m])
        feats[m] = dict(r6=(s / s.shift(6 * b) - 1).values * 100, r24=(s / s.shift(w24) - 1).values * 100, r7d=(s / s.shift(7 * w24) - 1).values * 100, dist120=(c / ma120 - 1) * 100, rsi14=rsi_arr(c),
                        volx=(v.rolling(w24).sum() / (v.shift(w24).rolling(7 * w24).mean() * w24)).values, range24=(pd.Series(D["H"][m]).rolling(w24).max() / pd.Series(D["L"][m]).rolling(w24).min() - 1).values * 100,
                        beta=(pd.Series(np.diff(c, prepend=np.nan) / c).rolling(30 * w24).cov(pd.Series(btc_ret)) / pd.Series(btc_ret).rolling(30 * w24).var()).values)
    ev = []; busy = -1
    for k in eps:
        if k <= busy or k < 8 * w24 or k + 73 * b >= n or D["T0"] + k * D["step"] < D["start"]: continue
        day = (D["T0"] + k * D["step"]) // 86400 - 1; rows = []
        for m in coins:
            try: rk_ = D["rk"].at[day, m]
            except KeyError: continue
            if rk_ > 50: continue
            a = D["O"][m][k + 1]; x24 = D["C"][m][k + 24 * b]; x72 = D["C"][m][k + 72 * b]
            f = {nm: feats[m][nm][k] for nm in FEATS if nm != "rank"}
            if not (np.isfinite(a) and np.isfinite(x24) and np.isfinite(x72)) or not all(np.isfinite(v) for v in f.values()): continue
            f["rank"] = rk_; f["g24"] = 100 * (x24 / a - 1); f["g72"] = 100 * (x72 / a - 1); f["cost"] = D["cost"][m]; rows.append(f)
        if len(rows) >= 15: ev.append((D["T0"] + k * D["step"], pd.DataFrame(rows))); busy = k + 73 * b
    return ev


def analyse(ev, label):
    out = {}
    for h in ("g24", "g72"):
        for ft in FEATS:
            ics = []; top = []; bot = []; spread = []
            for t, df in ev:
                if df[ft].nunique() < 5: continue
                ics.append(df[ft].rank().corr(df[h].rank()))
                q = df[ft].rank(pct=True); hi = df[q >= 0.8]; lo = df[q <= 0.2]
                top.append((hi[h] - hi["cost"]).mean()); bot.append((-lo[h] - SHORT_COST).mean()); spread.append(top[-1] + bot[-1])
            ics = np.array(ics); k = len(ics)
            th = lambda a: [float(np.mean(a[i * len(a) // 3:(i + 1) * len(a) // 3])) for i in range(3)]
            out[(h, ft)] = dict(n=k, ic=float(ics.mean()), t=float(ics.mean() / (ics.std(ddof=1) / np.sqrt(k))), top=float(np.mean(top)), bot=float(np.mean(bot)), th_top=th(top), th_bot=th(bot), toppos=int(sum(1 for v in top if v > 0)), botpos=int(sum(1 for v in bot if v > 0)))
    return out


def main():
    res = {}
    for label, prep in (("1시간봉·연구 코인 60개", prep_1h), ("30분봉·코인 101개", prep_30m)):
        ev = panel(prep()); res[label] = analyse(ev, label); print("%s: 사건 %d번, 사건당 평균 %.0f개 코인" % (label, len(ev), np.mean([len(d) for _, d in ev])), flush=True)
    la, lb = list(res)
    for h, hl in (("g24", "24시간"), ("g72", "72시간")):
        print("\n### 진입 후 %s 보유: 특징별 IC(순위상관)와 상위 20%% 매수 / 하위 20%% 매도 평균 (비용 포함)\n" % hl)
        print("| 특징 | 60코인 IC (t) | 60코인 상위20% 매수 | 60코인 하위20% 매도 | 101코인 IC (t) | 101코인 상위20% 매수 | 101코인 하위20% 매도 | 부호 일치 |\n|---|---|---|---|---|---|---|---|")
        for ft in FEATS:
            a, b = res[la][(h, ft)], res[lb][(h, ft)]
            print("| %s | %+.3f (%+.1f) | %+.2f%% | %+.2f%% | %+.3f (%+.1f) | %+.2f%% | %+.2f%% | %s |" % (ft, a["ic"], a["t"], a["top"], a["bot"], b["ic"], b["t"], b["top"], b["bot"], "예" if a["ic"] * b["ic"] > 0 else "아니오"))
    import pickle
    pickle.dump(res, open(os.path.join(J.W, "capbtcjump_xs.pkl"), "wb"))


if __name__ == "__main__":
    main()
