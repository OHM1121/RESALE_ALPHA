"""2026-12-05 (owner: 'BTC relation + many indicators + lessons of my own fills + the famous traders' methods, no half-hearted analysis').
Classic systems of well-known traders tested on ONE common basis: ~2 years of Upbit daily bars (UTC day = 09:00 KST, built from the hourly candles of fetch2y.py) of 60 coins, long only, signal at the close, entry at the next open (or the system's own intraday trigger),
stops / targets on the daily high / low (stop first on a tie), fee + the coin's spread as cost, one position per coin, three chronological thirds, and four BTC regime filters (none / BTC close > its 200-day average / > 50-day average / BTC 20-day return > 0).
Systems (rule sources checked in this session where marked [src]):
  T1 / T2 Turtle (Richard Dennis): close breaks the highest high of 20 / 55 days, exit on the 10 / 20-day low, stop 2 x ATR20 (known public rules, not re-fetched).
  MIN Minervini trend template [src: TradingView screeners]: C > MA50 > MA150 > MA200, MA200 rising 20 d, C >= 1.3 x 52w low, within 25 % of the 52w high, breakout of the 20-day high on value >= 1.4 x 50-day average; stop -8 %, exit C < MA50.
  RSI2 Connors [src: StockCharts ChartSchool]: C > MA200, RSI(2) < 10, exit C > MA5, max 10 days.
  HG Raschke Holy Grail [src: TradingView / therighttrader]: ADX14 > 30 and +DI > -DI, the bar touches the 20-EMA and closes above it; stop below the pullback low, target the prior 20-day high, max 30 days.
  LW Larry Williams volatility breakout [src: LuxAlgo]: buy when the day trades k x yesterday's range above the open (k 0.5 / 0.6), close above the 20-day average, sell at the close.   NR7 Crabel: yesterday the narrowest range of 7 days, buy the break of its high, sell at the close, stop = its low.
  WSP Wyckoff spring [src: practitioner scripts, volume rule disputed]: 60-day base (range <= 35 %), a low that pierces the base low by <= 4 % and closes back above it on >= 1.5 x volume, stop below the spring low, target the base middle, 15 days.
  WS2 Weinstein stage 2: the close crosses above a rising 150-day average on >= 1.5 x volume, exit below it.   TD9 DeMark setup: nine closes in a row below the close four bars earlier, exit C > MA5 or 10 days, stop -10 %.
  XSR / XSM cross-section (Liu-Tsyvinski-Wu style, weekly): buy the 5 coins with the lowest 7-day return (reversal) / the highest 28-day return (momentum), hold 7 days.
Env ARTITRADE_ANALYSIS_WORK = the 2-year dir."""
import os, sys, json, statistics, collections, datetime as dt
import numpy as np
import pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import capassemble as A
W = A.WORK


def daily_all():
    t0, n, arr = A.load()
    out = {}
    for m, a in arr.items():
        days = (t0 + np.arange(n) * 3600) // 86400
        df = pd.DataFrame({"d": days, "o": a["O"], "h": a["H"], "l": a["L"], "c": a["C"], "v": a["V"], "has": a["has"].astype(int)})
        g = df.groupby("d")
        D = pd.DataFrame({"o": g["o"].first(), "h": g["h"].max(), "l": g["l"].min(), "c": g["c"].last(), "v": g["v"].sum(), "k": g["has"].sum()})
        D = D[D["k"] >= 20]
        D = D.reset_index()
        out[m] = (D, a["cost"])
    return out


def rsi(c, p):
    d = c.diff(); up = d.clip(lower=0); dn = -d.clip(upper=0)
    au = up.ewm(alpha=1 / p, adjust=False).mean(); ad = dn.ewm(alpha=1 / p, adjust=False).mean()
    return 100 - 100 / (1 + au / ad.replace(0, np.nan))


def adx(D, p=14):
    h, l, c = D["h"], D["l"], D["c"]
    up = h.diff(); dn = -l.diff()
    pdm = np.where((up > dn) & (up > 0), up, 0.0); mdm = np.where((dn > up) & (dn > 0), dn, 0.0)
    tr = pd.concat([h - l, (h - c.shift()).abs(), (l - c.shift()).abs()], axis=1).max(axis=1)
    atr = tr.ewm(alpha=1 / p, adjust=False).mean()
    pdi = 100 * pd.Series(pdm, index=D.index).ewm(alpha=1 / p, adjust=False).mean() / atr
    mdi = 100 * pd.Series(mdm, index=D.index).ewm(alpha=1 / p, adjust=False).mean() / atr
    dx = 100 * (pdi - mdi).abs() / (pdi + mdi).replace(0, np.nan)
    return dx.ewm(alpha=1 / p, adjust=False).mean(), pdi, mdi


def prep(D):
    D = D.copy()
    c, h, l, v = D["c"], D["h"], D["l"], D["v"]
    for p in (5, 20, 50, 150, 200):
        D["ma%d" % p] = c.rolling(p).mean()
    D["ema20"] = c.ewm(span=20, adjust=False).mean()
    D["rsi2"] = rsi(c, 2)
    D["adx"], D["pdi"], D["mdi"] = adx(D)
    tr = pd.concat([h - l, (h - c.shift()).abs(), (l - c.shift()).abs()], axis=1).max(axis=1)
    D["atr20"] = tr.rolling(20).mean()
    D["vavg50"] = v.rolling(50).mean(); D["vavg20"] = v.rolling(20).mean()
    D["hh20"] = h.shift(1).rolling(20).max(); D["hh55"] = h.shift(1).rolling(55).max()
    D["ll10"] = l.shift(1).rolling(10).min(); D["ll20"] = l.shift(1).rolling(20).min()
    D["lo252"] = l.rolling(252, min_periods=200).min(); D["hi252"] = h.rolling(252, min_periods=200).max()
    D["rng"] = h - l
    return D


def engine(D, cost, entry, exitf, stopfn, target_fn, max_hold, btc_ok):
    o = D["o"].values; h = D["h"].values; l = D["l"].values; c = D["c"].values; dd = D["d"].values
    n = len(D); trades = []; free = 0
    for i in range(1, n - 2):
        if i < free or not entry[i] or not btc_ok[i]:
            continue
        j0 = i + 1
        if dd[j0] - dd[i] != 1:
            continue
        e = o[j0]
        if not e or e <= 0:
            continue
        stop = stopfn(i, e) if stopfn else None; tgt = target_fn(i, e) if target_fn else None
        res = None
        for j in range(j0, min(n, j0 + max_hold)):
            if j > j0 and exitf is not None and exitf[j - 1]:
                res = (o[j], j, "signal"); break
            if stop is not None and l[j] <= stop:
                res = (min(stop, o[j]), j, "stop"); break
            if tgt is not None and h[j] >= tgt:
                res = (max(tgt, o[j]) if j > j0 else tgt, j, "target"); break
        if res is None:
            j = min(n, j0 + max_hold) - 1
            res = (c[j], j, "time")
        px, j, why = res
        trades.append(dict(t0=int(dd[j0]) * 86400, t1=int(dd[j]) * 86400, r=100 * (px / e - 1) - cost, why=why))
        free = j + 1
    return trades


def intraday(D, cost, trig, exit_mode, btc_ok, stopfn=None):
    """entry inside day i at trig[i] (NaN = none), sold at the close, optional stop (conservative: stop first when the low is under it)."""
    o = D["o"].values; h = D["h"].values; l = D["l"].values; c = D["c"].values; dd = D["d"].values
    out = []
    for i in range(2, len(D)):
        t = trig[i]
        if np.isnan(t) or not btc_ok[i] or h[i] < t:
            continue
        e = max(t, o[i])
        stop = stopfn(i) if stopfn else None
        px = c[i]
        if stop is not None and l[i] <= stop:
            px = min(stop, e)
        out.append(dict(t0=int(dd[i]) * 86400, t1=int(dd[i]) * 86400, r=100 * (px / e - 1) - cost, why="day"))
    return out


def systems(D, cost, btc_ok):
    D = prep(D)
    c = D["c"].values; o = D["o"].values; h = D["h"].values; l = D["l"].values; v = D["v"].values
    res = {}
    n = len(D)
    tf = lambda x: np.nan_to_num(np.asarray(x, dtype=float), nan=0.0)
    atr = D["atr20"].values
    # Turtle
    e1 = (D["c"] > D["hh20"]).values; x1 = (D["c"] < D["ll10"]).values
    res["T1 Turtle 20/10"] = engine(D, cost, e1, x1, lambda i, e: e - 2 * atr[i], None, 150, btc_ok)
    e2 = (D["c"] > D["hh55"]).values; x2 = (D["c"] < D["ll20"]).values
    res["T2 Turtle 55/20"] = engine(D, cost, e2, x2, lambda i, e: e - 2 * atr[i], None, 200, btc_ok)
    # Minervini
    tt = ((D["c"] > D["ma150"]) & (D["c"] > D["ma200"]) & (D["ma150"] > D["ma200"]) & (D["ma50"] > D["ma150"]) & (D["c"] > D["ma50"]) & (D["ma200"] > D["ma200"].shift(20)) & (D["c"] >= 1.3 * D["lo252"]) & (D["c"] >= 0.75 * D["hi252"]))
    emin = (tt & (D["c"] > D["hh20"]) & (D["v"] >= 1.4 * D["vavg50"])).values
    res["MIN Minervini template+breakout"] = engine(D, cost, emin, (D["c"] < D["ma50"]).values, lambda i, e: e * 0.92, None, 120, btc_ok)
    # Connors RSI2
    er = ((D["c"] > D["ma200"]) & (D["rsi2"] < 10)).values
    res["RSI2 Connors"] = engine(D, cost, er, (D["c"] > D["ma5"]).values, None, None, 10, btc_ok)
    er2 = ((D["rsi2"] < 10) & (D["c"] > D["ma50"])).values
    res["RSI2 (above 50d avg)"] = engine(D, cost, er2, (D["c"] > D["ma5"]).values, lambda i, e: e * 0.9, None, 10, btc_ok)
    # Holy grail
    eh = ((D["adx"] > 30) & (D["pdi"] > D["mdi"]) & (D["l"] <= D["ema20"]) & (D["c"] > D["ema20"])).values
    res["HG Raschke Holy Grail"] = engine(D, cost, eh, None, lambda i, e: min(l[i], e * 0.97) if l[i] < e else e * 0.97, lambda i, e: max(D["hh20"].values[i], e * 1.03) if not np.isnan(D["hh20"].values[i]) else e * 1.05, 30, btc_ok)
    # LW volatility breakout
    ma20 = D["ma20"].values
    for k in (0.5, 0.6):
        trig = np.full(n, np.nan)
        for i in range(2, n):
            if c[i - 1] > ma20[i - 1] if not np.isnan(ma20[i - 1]) else False:
                trig[i] = o[i] + k * (h[i - 1] - l[i - 1])
        res["LW volatility breakout k=%.1f" % k] = intraday(D, cost, trig, "close", btc_ok)
    # NR7
    rng = D["rng"].values; trig = np.full(n, np.nan)
    for i in range(8, n):
        if rng[i - 1] == min(rng[i - 7:i]):
            trig[i] = h[i - 1]
    res["NR7 Crabel"] = intraday(D, cost, trig, "close", btc_ok, stopfn=None)
    # Wyckoff spring
    ew = np.zeros(n, bool)
    for i in range(65, n):
        base_hi = h[i - 60:i - 1].max(); base_lo = l[i - 60:i - 1].min()
        if base_lo > 0 and base_hi / base_lo - 1 <= 0.35 and l[i] < base_lo and l[i] >= base_lo * 0.96 and c[i] > base_lo and v[i] >= 1.5 * D["vavg20"].values[i]:
            ew[i] = True
    base_mid = lambda i: (h[i - 60:i - 1].max() + l[i - 60:i - 1].min()) / 2
    res["WSP Wyckoff spring"] = engine(D, cost, ew, None, lambda i, e: l[i] * 0.99, lambda i, e: max(base_mid(i), e * 1.03), 15, btc_ok)
    # Weinstein
    ma150 = D["ma150"].values
    ews = np.zeros(n, bool)
    for i in range(160, n):
        if c[i - 1] <= ma150[i - 1] and c[i] > ma150[i] and ma150[i] > ma150[i - 10] and v[i] >= 1.5 * D["vavg20"].values[i]:
            ews[i] = True
    res["WS2 Weinstein stage 2"] = engine(D, cost, ews, (D["c"] < D["ma150"]).values, lambda i, e: e * 0.88, None, 200, btc_ok)
    # TD setup 9
    etd = np.zeros(n, bool)
    for i in range(13, n):
        if all(c[i - k] < c[i - k - 4] for k in range(9)):
            etd[i] = True
    res["TD9 DeMark setup"] = engine(D, cost, etd, (D["c"] > D["ma5"]).values, lambda i, e: e * 0.9, None, 10, btc_ok)
    return res


def xs(all_daily, btc_ok_by_day, mode):
    days = sorted({int(d) for D, c in all_daily.values() for d in D["d"].values})
    idx = {m: {int(d): k for k, d in enumerate(D["d"].values)} for m, (D, c) in all_daily.items()}
    trades = []
    for d in days[60::7]:
        if not btc_ok_by_day.get(d, True):
            continue
        cand = []
        for m, (D, cost) in all_daily.items():
            k = idx[m].get(d)
            if k is None or k < 30 or k + 9 >= len(D) or int(D["d"].values[k + 8]) - d != 8:
                continue
            c = D["c"].values
            r7 = c[k] / c[k - 7] - 1; r28 = c[k] / c[k - 28] - 1
            cand.append((r7 if mode == "rev" else -r28, m, k, cost))
        if len(cand) < 20:
            continue
        cand.sort()
        for _, m, k, cost in cand[:5]:
            D = all_daily[m][0]
            o = D["o"].values; c = D["c"].values
            trades.append(dict(t0=(d + 1) * 86400, t1=(d + 8) * 86400, r=100 * (c[k + 7] / o[k + 1] - 1) - cost, why="week"))
    return trades


def summarize(tr):
    if not tr:
        return None
    r = [x["r"] for x in tr]
    w = [x for x in r if x > 0]; ls = [x for x in r if x <= 0]
    pf = sum(w) / abs(sum(ls)) if ls and sum(ls) != 0 else float("inf")
    return len(r), 100 * len(w) / len(r), statistics.mean(r), pf


def main():
    ad = daily_all()
    btc = ad["KRW-BTC"][0].set_index("d")
    bc = btc["c"]
    ma200 = bc.rolling(200).mean(); ma50 = bc.rolling(50).mean(); r20 = bc / bc.shift(20) - 1
    filt = {"none": lambda d: True, "BTC>200d": lambda d: bool(bc.get(d, np.nan) > ma200.get(d, np.nan)), "BTC>50d": lambda d: bool(bc.get(d, np.nan) > ma50.get(d, np.nan)), "BTC 20d>0": lambda d: bool(r20.get(d, np.nan) > 0)}
    allres = {}
    for fname, f in filt.items():
        ok_by_day = {int(d): f(int(d)) for d in btc.index}
        for m, (D, cost) in ad.items():
            ok = np.array([ok_by_day.get(int(d), False) if fname != "none" else True for d in D["d"].values])
            for sname, tr in systems(D, cost, ok).items():
                allres.setdefault((sname, fname), []).extend(tr)
        for sname, mode in (("XSR reversal weekly", "rev"), ("XSM momentum weekly", "mom")):
            allres[(sname, fname)] = xs(ad, ok_by_day, mode)
    t_all = sorted(x["t0"] for v in allres.values() for x in v)
    cuts = (t_all[len(t_all) // 3], t_all[2 * len(t_all) // 3])
    print("trades by system and BTC filter (net of cost): n | win % | mean % | profit factor | mean by third (first / second / third) | mean by year")
    rows = []
    for (sname, fname), tr in sorted(allres.items()):
        s = summarize(tr)
        if not s or s[0] < 30:
            continue
        th = [statistics.mean([x["r"] for x in tr if (x["t0"] < cuts[0]) == (k == 0) and ((cuts[0] <= x["t0"] < cuts[1]) == (k == 1)) and ((x["t0"] >= cuts[1]) == (k == 2))] or [float("nan")]) for k in range(3)]
        yr = collections.defaultdict(list)
        for x in tr:
            yr[dt.datetime.fromtimestamp(x["t0"], dt.timezone.utc).year].append(x["r"])
        rows.append((s[2], sname, fname, s, th, {y: statistics.mean(v) for y, v in sorted(yr.items())}))
    for mean, sname, fname, s, th, yr in sorted(rows, key=lambda r: -r[0]):
        print("  %-32s %-9s n %5d win %3.0f%% mean %+.2f%% PF %.2f | thirds %+.2f / %+.2f / %+.2f | %s" % (sname, fname, s[0], s[1], s[2], s[3], th[0], th[1], th[2], " ".join("%d %+.2f" % kv for kv in yr.items())))
    import pickle
    pickle.dump(allres, open(os.path.join(W, "capmasters_trades.pkl"), "wb"))


if __name__ == "__main__":
    main()
