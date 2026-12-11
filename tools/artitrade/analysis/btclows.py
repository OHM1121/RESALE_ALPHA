"""2026-12-11 (owner: 'what patterns precede a BTC short / long low'). Swing lows of BTCUSDT (zigzag): short = 5m bars, rise >= 1.2 % after the low; long = 1h bars, rise >= 2.5 %.
A low is CONFIRMED when the price rises X % above the lowest low since the last confirmed high (and a high is confirmed when the price then falls X % from its peak: symmetric zigzag, so lows are not double counted).
Features are read at the CLOSE of the low bar (nothing after it). Per feature: coverage = lows with it / all lows; base = share of ALL bars with it; lift = coverage / base; precision = feature bars that are lows.
Usage: btclows.py <work dir with BTC_5m.npy BTC_1h.npy> [out.json]"""
import sys, json, itertools, numpy as np
W = sys.argv[1]


def zigzag_lows(h, l, x):
    lows, mode, lo, loi, hi, hii = [], 0, l[0], 0, h[0], 0
    last_high = None
    for i in range(1, len(h)):
        if mode == 0:                                   # down leg: track the lowest low
            if l[i] < lo:
                lo, loi = l[i], i
            elif loi < i and h[i] >= lo * (1 + x):
                lows.append((loi, i, last_high)); mode, hi, hii = 1, h[i], i
        else:                                           # up leg: track the peak
            if h[i] > hi:
                hi, hii = h[i], i
            if l[i] <= hi * (1 - x):
                last_high = hii; mode, lo, loi = 0, l[i], i
    return lows


def rsi(c, p=14):
    d = np.diff(c, prepend=c[0]); up = np.where(d > 0, d, 0.0); dn = np.where(d < 0, -d, 0.0)
    au = np.zeros(len(c)); ad = np.zeros(len(c)); au[p] = up[1:p + 1].mean(); ad[p] = dn[1:p + 1].mean()
    for i in range(p + 1, len(c)):
        au[i] = (au[i - 1] * (p - 1) + up[i]) / p; ad[i] = (ad[i - 1] * (p - 1) + dn[i]) / p
    r = 100 - 100 / (1 + au / np.maximum(ad, 1e-12)); r[:p] = np.nan
    return r


def roll(a, n, fn):
    from numpy.lib.stride_tricks import sliding_window_view as sw
    out = np.full(len(a), np.nan); out[n - 1:] = fn(sw(a, n), axis=1); return out


def features(a, bars_day, win):
    t, o, h, l, c, v = a.T
    n = len(c); r = rsi(c)
    ma = roll(c, 20, np.mean); sd = roll(c, 20, np.std); bbl = ma - 2 * sd
    vr = v / np.concatenate([[np.nan], roll(v, 20, np.mean)[:-1]])
    rng = np.maximum(h - l, 1e-9); wick = (np.minimum(o, c) - l) / rng
    tr = np.maximum(h - l, np.maximum(abs(h - np.roll(c, 1)), abs(l - np.roll(c, 1)))); atr = roll(tr, 14, np.mean)
    red3 = (c < o) & (np.roll(c, 1) < np.roll(o, 1)) & (np.roll(c, 2) < np.roll(o, 2))
    lowprev = np.concatenate([[np.nan], roll(l, bars_day, np.min)[:-1]])          # lowest low of the previous 24 h
    lowprev7 = np.concatenate([[np.nan], roll(l, bars_day * 7, np.min)[:-1]])
    hi_s = roll(h, win["short"], np.max); hi_l = roll(h, win["long"], np.max)
    ma_s = roll(c, win["ma"], np.mean)
    div = np.zeros(n, bool)
    for i in range(60, n):
        seg = l[i - 40:i - 5]; j = i - 40 + int(np.argmin(seg))
        div[i] = l[i] < l[j] and r[i] > r[j]
    F = {
        "RSI14<=30": r <= 30, "RSI14<=25": r <= 25, "close<lowerBB(20,2)": c < bbl, "volume>=2x20avg": vr >= 2, "volume>=3x20avg": vr >= 3,
        "lower wick>=50%": wick >= .5, "bullish close (c>o)": c > o, "3 red bars in a row": red3, "range>=2xATR14": (h - l) >= 2 * atr,
        "new 24h low": l <= lowprev, "new 7d low": l <= lowprev7, "RSI bullish divergence": div,
        "drop>=%.1f%% from %s high" % (win["s_pct"] * 100, win["s_name"]): (hi_s - c) / hi_s >= win["s_pct"],
        "drop>=%.0f%% from %s high" % (win["l_pct"] * 100, win["l_name"]): (hi_l - c) / hi_l >= win["l_pct"],
        "close>=%.0f%% below MA%d" % (win["ma_pct"] * 100, win["ma"]): (ma_s - c) / ma_s >= win["ma_pct"],
    }
    for k in F: F[k] = np.nan_to_num(F[k].astype(float)).astype(bool)
    return F


def study(name, a, x, bars_day, win):
    t, o, h, l, c, v = a.T
    L = zigzag_lows(h, l, x); idx = np.array([i for i, _, _ in L]); warm = bars_day * 7 + 60
    idx = idx[idx >= warm]; F = features(a, bars_day, win); ok = np.arange(len(c)) >= warm
    mid = idx[len(idx) // 2]; half = np.arange(len(c)) < mid
    res = {"name": name, "bars": int(len(c)), "from": int(t[0]), "to": int(t[-1]), "lows": int(len(idx)), "single": {}, "pairs": []}
    legs = [(l[i], hh) for i, _, hh in L if i >= warm and hh is not None]
    drops = [(h[hh] - l[i]) / h[hh] * 100 for i, _, hh in L if i >= warm and hh is not None]
    dur = [(i - hh) for i, _, hh in L if i >= warm and hh is not None]
    res["leg_drop_pct_median"] = float(np.median(drops)); res["leg_bars_median"] = float(np.median(dur))
    isl = np.zeros(len(c), bool); isl[idx] = True
    def stat(m):
        cov = m[idx].mean(); base = m[ok].mean(); nb = int((m & ok).sum()); prec = float((m & isl)[ok].sum() / max(nb, 1))
        c1 = m[idx[idx < mid]].mean(); c2 = m[idx[idx >= mid]].mean()
        return dict(cov=float(cov), base=float(base), lift=float(cov / max(base, 1e-9)), prec=prec, n=int(m[idx].sum()), cov_h1=float(c1), cov_h2=float(c2))
    for k, m in F.items(): res["single"][k] = stat(m)
    names = list(F)
    for p, q in itertools.combinations(names, 2):
        s = stat(F[p] & F[q]); s["rule"] = p + " + " + q; res["pairs"].append(s)
    anyset = np.zeros(len(c), bool)
    for k in names: anyset |= F[k]
    res["any_feature"] = stat(anyset)
    cnt = sum(F[k].astype(int) for k in names)
    for m_ in (2, 3, 4): res["ge%d_features" % m_] = stat(cnt >= m_)
    return res


if __name__ == "__main__":
    a5 = np.load(W + "/BTC_5m.npy")[:, :6]; a1 = np.load(W + "/BTC_1h.npy")[:, :6]
    s = study("SHORT 5m x=1.2%", a5, 0.012, 288, dict(short=12, s_pct=.012, s_name="1h", long=288, l_pct=.03, l_name="24h", ma=50, ma_pct=.01))
    g = study("LONG 1h x=2.5%", a1, 0.025, 24, dict(short=24, s_pct=.025, s_name="24h", long=720, l_pct=.10, l_name="30d", ma=50, ma_pct=.03))
    json.dump([s, g], open(sys.argv[2] if len(sys.argv) > 2 else W + "/btclows.json", "w"))
    for r in (s, g):
        print(r["name"], "bars", r["bars"], "lows", r["lows"], "leg drop median %.2f%% / %d bars" % (r["leg_drop_pct_median"], r["leg_bars_median"]))
