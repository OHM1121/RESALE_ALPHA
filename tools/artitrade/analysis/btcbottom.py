"""2026-12-05 (owner: 'find the BTC bottom - combine indicators, volume, trend lines, moving averages, with real reasoning'). Proper study on ALL of BTC's history (BTCUSDT 1-h klines since 2017-08, resampled to 4-h bars, ~20,500 decisions; train 2017-08 .. 2021-12, test 2022-01 .. now - the test period holds the 2022 bear, the 2024-26 cycle).
Decision at every 4-h close, entry at the next open. 'BOTTOM' (what matters for the alt book): in the next 72 h BTC makes NO lower low than -2 % from the entry AND rises >= +3 % at some point. Strategy check on every decision: target +4 %, stop -3 %, hold <= 5 days (stop first on a tie), fee 0.1 % round trip.
Building blocks (all known at the close): drawdown from the 30 / 90-day high, 24 h / 72 h return, RSI14 and RSI84 (= 14 days) of the 4-h series, distance below the 50-day / 200-day average and the 200-day slope, Bollinger %b (20 and 120 bars), 24 h volume vs the 30-day median, 24 h taker-buy share and its change (the last 8 h versus the 16 h before = takeover),
lower wick of the last bar and rebound from the 24 h low (absorption), 24 h range vs the 30-day median (capitulation range), bullish RSI divergence (price at / below the previous swing low while RSI higher), short-term trend-line break (close above the highest high of the last 12 bars after a -3 % fall),
MA20 reclaim (close crossed above the 20-bar average within 3 bars), 'higher low' (the last 12-bar low above the 30-day low and made >= 12 bars ago). Search = single / pair / triple conditions, chosen on TRAIN, judged on TEST in distinct episodes (>= 2 days apart),
plus a chance check (the outcome series shifted by random multiples of 30 days). Env ARTITRADE_ANALYSIS_WORK (btc_long/BTC_1h.json)."""
import os, sys, json, datetime as dt, collections, statistics
import numpy as np
W = os.environ.get("ARTITRADE_ANALYSIS_WORK", "/tmp/claude-0/ana")
STEP = 4


def load():
    rows = json.load(open(os.path.join(W, "btc_long", "BTC_1h.json")))
    t0 = rows[0][0] // 14400 * 14400
    n = (rows[-1][0] - t0) // 14400 + 1
    O = np.full(n, np.nan); H = np.full(n, -np.inf); L = np.full(n, np.inf); C = np.full(n, np.nan); Q = np.zeros(n); B = np.zeros(n); cnt = np.zeros(n)
    for r in rows:
        k = (r[0] - t0) // 14400
        if np.isnan(O[k]):
            O[k] = r[1]
        H[k] = max(H[k], r[2]); L[k] = min(L[k], r[3]); C[k] = r[4]; Q[k] += r[5]; B[k] += r[6]; cnt[k] += 1
    ok = cnt >= 3
    return t0, O, H, L, C, Q, B, ok


def wilder(c, p):
    out = np.full(len(c), np.nan)
    d = np.diff(c, prepend=c[0])
    up = np.where(d > 0, d, 0.0); dn = np.where(d < 0, -d, 0.0)
    if len(c) <= p:
        return out
    au = up[1:p + 1].mean(); ad = dn[1:p + 1].mean()
    for i in range(p + 1, len(c)):
        au = (au * (p - 1) + up[i]) / p; ad = (ad * (p - 1) + dn[i]) / p
        out[i] = 100 - 100 / (1 + au / ad) if ad > 0 else 100.0
    return out


def rolling(a, w, f):
    import pandas as pd
    s = pd.Series(a)
    return getattr(s.rolling(w, min_periods=max(2, w // 2)), f)().values


def build():
    t0, O, H, L, C, Q, B, ok = load()
    n = len(C)
    rsi14 = wilder(C, 14); rsi84 = wilder(C, 84)
    ma20 = rolling(C, 20, "mean"); ma300 = rolling(C, 300, "mean"); ma1200 = rolling(C, 1200, "mean")
    sd120 = rolling(C, 120, "std"); ma120 = rolling(C, 120, "mean"); sd20 = rolling(C, 20, "std")
    hi180 = rolling(H, 180, "max"); hi540 = rolling(H, 540, "max"); lo180 = rolling(L, 180, "min")
    vol24 = rolling(Q, 6, "sum"); vmed = rolling(vol24, 180, "median")
    b24 = rolling(B, 6, "sum"); bshare24 = b24 / np.maximum(vol24, 1)
    b8 = rolling(B, 2, "sum"); q8 = rolling(Q, 2, "sum"); b16 = np.roll(rolling(B, 4, "sum"), 2); q16 = np.roll(rolling(Q, 4, "sum"), 2)
    take = b8 / np.maximum(q8, 1) - b16 / np.maximum(q16, 1)
    low24 = rolling(L, 6, "min"); hi24 = rolling(H, 6, "max")
    rng24 = (hi24 - low24) / C * 100; rngmed = rolling(rng24, 180, "median")
    wick = (np.minimum(O, C) - L) / np.maximum(H - L, 1e-9)
    feats = collections.OrderedDict()
    feats["fall from 30d high %"] = 100 * (C / hi180 - 1)
    feats["fall from 90d high %"] = 100 * (C / hi540 - 1)
    feats["ret 24h %"] = 100 * (C / np.roll(C, 6) - 1)
    feats["ret 72h %"] = 100 * (C / np.roll(C, 18) - 1)
    feats["RSI14 (4h)"] = rsi14
    feats["RSI84 (4h = 14 days)"] = rsi84
    feats["vs 50d average %"] = 100 * (C / ma300 - 1)
    feats["vs 200d average %"] = 100 * (C / ma1200 - 1)
    feats["200d average slope %/30d"] = 100 * (ma1200 / np.roll(ma1200, 180) - 1)
    feats["Bollinger %b (20)"] = (C - (ma20 - 2 * sd20)) / np.maximum(4 * sd20, 1e-9)
    feats["Bollinger %b (120)"] = (C - (ma120 - 2 * sd120)) / np.maximum(4 * sd120, 1e-9)
    feats["24h volume vs 30d median x"] = vol24 / np.maximum(vmed, 1)
    feats["24h taker buy share"] = bshare24
    feats["takeover (last 8h share - prior 16h share)"] = take
    feats["last bar lower wick share"] = wick
    feats["rebound from 24h low %"] = 100 * (C / low24 - 1)
    feats["24h range vs 30d median x"] = rng24 / np.maximum(rngmed, 1e-9)
    # divergence, trend-line break, MA20 reclaim, higher low
    div = np.zeros(n); brk = np.zeros(n); rec = np.zeros(n); hl = np.zeros(n)
    for i in range(1300, n):
        l2 = low24[i]; seg = L[i - 120:i - 24]
        if len(seg) and l2 <= seg.min() * 1.005:
            j1 = i - 120 + int(np.argmin(seg)); j2 = i - 5 + int(np.argmin(L[i - 5:i + 1]))
            if not np.isnan(rsi14[j1]) and not np.isnan(rsi14[j2]) and rsi14[j2] > rsi14[j1] + 3:
                div[i] = 1
        if C[i] > H[i - 12:i].max() and 100 * (C[i - 1] / C[i - 19] - 1) <= -3:
            brk[i] = 1
        if C[i] > ma20[i] and min(C[i - 3:i] - ma20[i - 3:i]) < 0:
            rec[i] = 1
        m12 = L[i - 11:i + 1].min(); idx = i - 11 + int(np.argmin(L[i - 11:i + 1]))
        if m12 > lo180[i] * 1.0 and (np.argmin(L[i - 179:i + 1]) + i - 179) <= i - 12 and m12 > L[i - 179:i - 11].min():
            hl[i] = 1
    feats["bullish RSI divergence"] = div; feats["trend-line break after a fall"] = brk; feats["MA20 reclaim"] = rec; feats["higher low formed"] = hl
    names = list(feats)
    X = np.column_stack([feats[k] for k in names])
    # outcomes
    nxt = np.roll(O, -1)
    bottom = np.zeros(n, bool); valid = np.zeros(n, bool); res = np.full(n, np.nan); f3 = np.full(n, np.nan); f7 = np.full(n, np.nan); good = np.zeros(n)
    for i in range(1300, n - 43):
        e = nxt[i]
        if not ok[i] or np.isnan(e):
            continue
        valid[i] = True
        mn = L[i + 1:i + 19].min(); mx = H[i + 1:i + 19].max()
        bottom[i] = (mn >= e * 0.98) and (mx >= e * 1.03)
        f3[i] = 100 * (C[i + 18] / e - 1); f7[i] = 100 * (C[i + 42] / e - 1)
        r = None
        for k in range(i + 1, min(i + 31, n)):
            if L[k] <= e * 0.97:
                r = -3.0; break
            if H[k] >= e * 1.04:
                r = 4.0; break
        if r is None:
            r = 100 * (C[min(i + 30, n - 1)] / e - 1)
        res[i] = r - 0.1
    return t0, names, X, valid, bottom, res, f3, f7


def episodes(idx):
    n = 0; last = -10 ** 9
    for i in idx:
        if i - last > 12:
            n += 1
        last = i
    return n


def main():
    t0, names, X, valid, bottom, res, f3, f7 = build()
    n = len(X)
    ts = t0 + np.arange(n) * 14400
    cut = int(dt.datetime(2022, 1, 1, tzinfo=dt.timezone.utc).timestamp())
    train = valid & (ts < cut) & ~np.isnan(X).any(axis=1); test = valid & (ts >= cut) & ~np.isnan(X).any(axis=1)
    print("decisions: train %d (to 2021-12), test %d (2022-01 .. %s)" % (train.sum(), test.sum(), dt.datetime.fromtimestamp(ts[-1], dt.timezone.utc).strftime("%Y-%m-%d")))
    for lab, m in (("train", train), ("test", test)):
        print("  base %s: BOTTOM %.1f %%, strategy mean %+.2f %% (win %.0f %%), fwd 3d %+.2f %%, 7d %+.2f %%" % (lab, 100 * bottom[m].mean(), np.nanmean(res[m]), 100 * (res[m] > 0).mean(), np.nanmean(f3[m]), np.nanmean(f7[m])))
    pool = []
    for fi, nm in enumerate(names):
        v = X[train, fi]
        binary = set(np.unique(v)) <= {0.0, 1.0}
        if binary:
            pool.append((fi, ">=", 1.0))
        else:
            for q in (0.1, 0.25, 0.5, 0.75, 0.9):
                th = float(np.quantile(v, q)); pool.append((fi, ">=", th)); pool.append((fi, "<=", th))
    masks = [(X[:, c[0]] >= c[2]) if c[1] == ">=" else (X[:, c[0]] <= c[2]) for c in pool]
    base_b = bottom[train].mean(); base_r = np.nanmean(res[train])

    def score(m, lab=train, y=bottom, r=res):
        idx = np.where(m & lab)[0]
        if len(idx) < 30:
            return None
        ep = episodes(idx)
        if ep < 20:
            return None
        pb = y[idx].mean(); mr = np.nanmean(r[idx])
        return (pb / base_b) * min(1.0, ep / 60.0) ** 0.5 + 0.3 * (mr - base_r), pb, mr, len(idx), ep

    singles = {}; pairs = {}; triples = {}
    for a in range(len(pool)):
        s = score(masks[a])
        if s:
            singles[(a,)] = s
    for a in range(len(pool)):
        for b in range(a + 1, len(pool)):
            if pool[a][0] == pool[b][0]:
                continue
            s = score(masks[a] & masks[b])
            if s:
                pairs[(a, b)] = s
    for (a, b), _ in sorted(pairs.items(), key=lambda kv: -kv[1][0])[:120]:
        for c in range(len(pool)):
            if pool[c][0] in (pool[a][0], pool[b][0]):
                continue
            key = tuple(sorted((a, b, c)))
            if key in triples:
                continue
            s = score(masks[a] & masks[b] & masks[c])
            if s:
                triples[key] = s
    allr = {**singles, **pairs, **triples}
    top = sorted(allr.items(), key=lambda kv: -kv[1][0])[:40]

    def desc(key):
        return " AND ".join("%s %s %.2f" % (names[pool[k][0]], pool[k][1], pool[k][2]) for k in key)

    def test_stats(key, y=bottom, r=res):
        m = np.ones(n, bool)
        for k in key:
            m &= masks[k]
        idx = np.where(m & test)[0]
        if len(idx) == 0:
            return 0, 0, float("nan"), float("nan"), float("nan"), float("nan")
        return len(idx), episodes(idx), 100 * y[idx].mean(), np.nanmean(r[idx]), np.nanmean(f3[idx]), np.nanmean(f7[idx])
    print("  searched %d single, %d pair, %d triple rules" % (len(singles), len(pairs), len(triples)))
    tb = 100 * bottom[test].mean(); tr_ = np.nanmean(res[test])
    print("TOP rules on TRAIN (BOTTOM%% vs base %.1f %%, strategy mean vs base %+.2f %%) and the unseen TEST (base BOTTOM %.1f %%, strategy %+.2f %%):" % (100 * base_b, base_r, tb, tr_))
    passed = []
    for key, s in top[:20]:
        ts_ = test_stats(key)
        ok_ = ts_[1] >= 15 and ts_[2] >= 1.3 * tb and ts_[3] >= tr_ + 0.5
        if ok_:
            passed.append((key, s, ts_))
        print("  %s\n     TRAIN: n %d (%d episodes) BOTTOM %.0f %% strategy %+.2f %% | TEST: n %d (%d ep.) BOTTOM %.0f %% strategy %+.2f %% fwd3d %+.2f %% fwd7d %+.2f %% %s" % (desc(key), s[3], s[4], 100 * s[1], s[2], ts_[0], ts_[1], ts_[2], ts_[3], ts_[4], ts_[5], "PASS" if ok_ else ""))
    print("passing the test (>= 15 episodes, BOTTOM rate >= 1.3x base, strategy >= base + 0.5 %%): %d of the top 20" % len(passed))
    # chance check: shift the outcome series by random multiples of 30 days
    rng = np.random.default_rng(7); cnts = []
    for rep in range(3):
        sh = int(rng.integers(180, n - 180))
        y2 = np.roll(bottom, sh); r2 = np.roll(res, sh); v2 = np.roll(valid, sh) & ~np.isnan(X).any(axis=1)
        tr2 = v2 & (ts < cut); te2 = v2 & (ts >= cut)
        b0 = y2[tr2].mean(); rb = np.nanmean(r2[tr2])
        sc = {}
        for a in range(len(pool)):
            for b in range(a, len(pool)):
                if b > a and pool[a][0] == pool[b][0]:
                    continue
                m = masks[a] if a == b else masks[a] & masks[b]
                idx = np.where(m & tr2)[0]
                if len(idx) < 30 or episodes(idx) < 20:
                    continue
                sc[(a, b) if a != b else (a,)] = ((y2[idx].mean() / b0) * min(1.0, episodes(idx) / 60.0) ** 0.5 + 0.3 * (np.nanmean(r2[idx]) - rb))
        tb2 = 100 * y2[te2].mean(); tr2m = np.nanmean(r2[te2]); c = 0
        for key, s in sorted(sc.items(), key=lambda kv: -kv[1])[:20]:
            m = np.ones(n, bool)
            for k in key:
                m &= masks[k]
            idx = np.where(m & te2)[0]
            if len(idx) and episodes(idx) >= 15 and 100 * y2[idx].mean() >= 1.3 * tb2 and np.nanmean(r2[idx]) >= tr2m + 0.5:
                c += 1
        cnts.append(c)
    print("CHANCE CHECK (outcomes shifted in time, same search / test): passing of the top 20 = %s" % cnts)
    return passed, top


if __name__ == "__main__":
    main()
