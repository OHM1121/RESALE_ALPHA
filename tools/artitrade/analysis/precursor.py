"""2026-12-05 (owner: "direction does not matter; find ONE advance signal, not necessarily the spread, that tells a big surge / plunge is coming").
Data: public Upbit 5-minute candles with value and coin volume, 80 liquid KRW coins, ~30 days (fetchedgev.py output <WORK>/edge/5mv). At every 5-minute bar close t (information up to t only) in a QUIET state
(the last 3 bars' high-low range <= 0.6 % of the close, so the move has not started) we ask: does the price move >= T % (high or low versus the close at t) within the next H minutes? T/H follow the owner's frames:
5-min strategies 2 %, 30-min 3 %, 60-min 4 % (we test T in 2/3/4 and H in 5/10/30/60 min). ONE-variable precursors, each tested as 'top tenth / bottom tenth lift' on the first, second and third ten days separately
(a usable signal has the same sign and lift >= 1.5 in all three). Output is the table + the best single signals. Env ARTITRADE_ANALYSIS_WORK (default cwd)."""
import os, sys, json, glob
import numpy as np
import pandas as pd

WORK = os.environ.get("ARTITRADE_ANALYSIS_WORK", os.getcwd())
QUIET = 0.6
TS = (2.0, 3.0, 4.0)
HB = {5: 1, 10: 2, 30: 6, 60: 12}


def coin_frame(path, btc):
    d = json.load(open(path))
    df = pd.DataFrame(d, columns=["t", "o", "h", "l", "c", "val", "vol"])
    df["t"] = pd.to_datetime(df["t"], unit="s", utc=True)
    df = df.set_index("t")
    df = df[~df.index.duplicated()].asfreq("5min")
    df["c"] = df["c"].ffill()
    for k in ("o", "h", "l"):
        df[k] = df[k].fillna(df["c"])
    df[["val", "vol"]] = df[["val", "vol"]].fillna(0.0)
    c = df["c"]
    rng = (df["h"] - df["l"]) / c * 100
    f = pd.DataFrame(index=df.index)
    f["quiet_range3"] = rng.rolling(3).max()
    # volume signals
    vmed = df["val"].rolling(288).median()
    f["value_last_vs_day_median"] = df["val"] / vmed.replace(0, np.nan)
    f["value_last3_vs_day_median"] = df["val"].rolling(3).mean() / vmed.replace(0, np.nan)
    f["value_last12_vs_day_median"] = df["val"].rolling(12).mean() / vmed.replace(0, np.nan)
    f["value_now_vs_prev_hour"] = df["val"].rolling(3).mean() / df["val"].shift(3).rolling(12).mean().replace(0, np.nan)
    # range / compression
    f["range_last6_vs_day"] = rng.rolling(6).mean() / rng.rolling(288).mean().replace(0, np.nan)
    f["range_last12_vs_day"] = rng.rolling(12).mean() / rng.rolling(288).mean().replace(0, np.nan)
    f["range_last3"] = rng.rolling(3).mean()
    f["range_day_mean"] = rng.rolling(288).mean()
    f["range_last1"] = rng
    ma = c.rolling(20).mean(); sd = c.rolling(20).std()
    bw = (4 * sd / ma * 100)
    f["bollinger_width_pct"] = bw
    f["bollinger_width_rank_day"] = bw.rolling(288).rank(pct=True)
    f["narrowest_of_last_12_bars"] = (rng <= rng.rolling(12).min()).astype(float)
    # recent history of big moves (volatility clustering)
    big = (rng >= 2.0).astype(float)
    f["big_bars_last_hour"] = big.rolling(12).sum()
    f["big_bars_last_day"] = big.rolling(288).sum()
    idx = np.arange(len(big))
    lastpos = pd.Series(np.where(big.values > 0, idx, np.nan), index=big.index).ffill()
    f["bars_since_last_2pct_bar"] = idx - lastpos
    # price location / drift
    f["ret_1h"] = (c / c.shift(12) - 1) * 100
    f["ret_4h"] = (c / c.shift(48) - 1) * 100
    f["ret_24h"] = (c / c.shift(288) - 1) * 100
    f["abs_ret_1h"] = f["ret_1h"].abs()
    f["abs_ret_24h"] = f["ret_24h"].abs()
    hi24 = df["h"].rolling(288).max(); lo24 = df["l"].rolling(288).min()
    f["pos_in_24h_range"] = (c - lo24) / (hi24 - lo24).replace(0, np.nan)
    f["dist_to_24h_high_pct"] = (hi24 / c - 1) * 100
    f["dist_to_24h_low_pct"] = (c / lo24 - 1) * 100
    f["round_number_dist_pct"] = np.nan
    # liquidity / tick
    f["tick_pct_proxy"] = np.nan
    f["value_day_krw_log"] = np.log10(df["val"].rolling(288).sum().replace(0, np.nan))
    f["price_log"] = np.log10(c)
    # time
    kst = df.index.tz_convert("Asia/Seoul")
    f["hour_kst"] = kst.hour + kst.minute / 60
    f["minute_in_hour"] = kst.minute.astype(float)
    f["is_weekend"] = (kst.dayofweek >= 5).astype(float)
    # trend alignment
    f["ma20_slope_pct"] = (ma / ma.shift(3) - 1) * 100
    f["close_vs_ma20_pct"] = (c / ma - 1) * 100
    f["close_vs_ma60_pct"] = (c / c.rolling(60).mean() - 1) * 100
    f["last_bar_body_pct"] = (df["c"] - df["o"]) / df["o"] * 100
    f["last_bar_upper_wick_pct"] = (df["h"] - np.maximum(df["o"], df["c"])) / c * 100
    f["last_bar_lower_wick_pct"] = (np.minimum(df["o"], df["c"]) - df["l"]) / c * 100
    # market (BTC) context
    if btc is not None:
        bc = btc["c"].reindex(df.index).ffill()
        f["btc_ret_1h"] = (bc / bc.shift(12) - 1) * 100
        f["btc_abs_ret_1h"] = f["btc_ret_1h"].abs()
        f["btc_range_last6"] = ((btc["h"] - btc["l"]) / btc["c"] * 100).reindex(df.index).rolling(6).mean()
    # targets: from close at t, next H bars
    for name, b in HB.items():
        hmax = df["h"][::-1].rolling(b, min_periods=b).max()[::-1].shift(-1)
        lmin = df["l"][::-1].rolling(b, min_periods=b).min()[::-1].shift(-1)
        f["up_%d" % name] = (hmax / c - 1) * 100
        f["dn_%d" % name] = (lmin / c - 1) * 100
    f["coin"] = os.path.basename(path)[:-5]
    return f


def main():
    files = sorted(glob.glob(os.path.join(WORK, "edge", "5mv", "*.json")))
    btcp = [p for p in files if p.endswith("KRW-BTC.json")]
    btc = None
    if btcp:
        d = json.load(open(btcp[0]))
        b = pd.DataFrame(d, columns=["t", "o", "h", "l", "c", "val", "vol"])
        b["t"] = pd.to_datetime(b["t"], unit="s", utc=True)
        btc = b.set_index("t")[~b.set_index("t").index.duplicated()].asfreq("5min").ffill()
    parts = [coin_frame(p, btc) for p in files]
    allf = pd.concat(parts).dropna(subset=["quiet_range3", "up_60", "value_last_vs_day_median", "range_day_mean", "ret_24h"])
    allf = allf[allf["quiet_range3"] <= QUIET]
    # drop the 'not computed' columns
    allf = allf.dropna(axis=1, how="all")
    t0, t1 = allf.index.min(), allf.index.max()
    cut = [t0 + (t1 - t0) * k / 3 for k in (1, 2)]
    allf["period"] = np.where(allf.index < cut[0], 0, np.where(allf.index < cut[1], 1, 2))
    print("quiet windows: %d (coins %d) from %s to %s; thirds: %s" % (len(allf), allf["coin"].nunique(), t0, t1, [int((allf["period"] == k).sum()) for k in range(3)]))
    feats = [c for c in allf.columns if c not in ("coin", "period", "quiet_range3") and not c.startswith(("up_", "dn_"))]
    results = []
    for Hm, b in HB.items():
        for T in TS:
            ev = ((allf["up_%d" % Hm] >= T) | (allf["dn_%d" % Hm] <= -T)).values
            base = [ev[allf["period"].values == k].mean() for k in range(3)]
            if min(base) < 0.0005:
                continue
            for n in feats:
                x = allf[n].values
                lifts = []; lifts_lo = []; ns = []
                for k in range(3):
                    m = (allf["period"].values == k) & ~np.isnan(x)
                    xv = x[m]; ev_k = ev[m]
                    if len(xv) < 2000:
                        lifts.append(np.nan); lifts_lo.append(np.nan); continue
                    hi = np.quantile(xv, 0.9); lo = np.quantile(xv, 0.1)
                    top = xv >= hi; bot = xv <= lo
                    lifts.append(ev_k[top].mean() / base[k]); lifts_lo.append(ev_k[bot].mean() / base[k])
                    if k == 2:
                        ns = [int(ev_k[top].sum()), int(ev_k[bot].sum())]
                results.append((Hm, T, n, lifts, lifts_lo, base, ns))
    print()
    print("Event = price moves >= T %% (either direction) within H minutes after a QUIET 3-bar window (range <= %.1f %%). base = event rate per third of the period (%%).\n" % QUIET)
    for Hm in HB:
        for T in TS:
            print("-- H=%d min, T=%.0f %%: base rate %s" % (Hm, T, " | ".join("%.2f" % (100 * x) for x in next((r[5] for r in results if r[0] == Hm and r[1] == T), [0, 0, 0]))))
    print()
    print("Signals with the SAME direction and lift >= 1.5 (top tenth) or <= 0.67 (bottom tenth) in all three thirds:")
    seen = []
    for r in results:
        Hm, T, n, hi, lo, base, ns = r
        if all(x >= 1.5 for x in hi):
            seen.append((min(hi), "TOP", r))
        elif all(x >= 1.5 for x in lo):
            seen.append((min(lo), "BOTTOM", r))
    for s, side, r in sorted(seen, key=lambda z: -z[0])[:60]:
        Hm, T, n, hi, lo, base, ns = r
        print("   H=%2d T>=%.0f%% %-6s tenth of %-34s lifts %s  (event rate in that tenth, last third: %d events)" % (Hm, T, side, n, " ".join("%.2f" % x for x in (hi if side == "TOP" else lo)), ns[0] if side == "TOP" else ns[1]))
    if not seen:
        print("   none")
    allf.to_pickle(os.path.join(WORK, "precursor_quiet.pkl"))


if __name__ == "__main__":
    main()
