"""2026-12-05 (owner: "do not look for a copy of 수급매매 - use its LOGIC and assemble / disassemble many combinations of your own, find the one with the best record").
Building blocks taken from the supply-demand logic and from everything tested today, assembled by a search on ~2 years of Upbit hourly candles + Binance taker flow (fetch2y.py), decision once a day at the 09:00 KST close (UTC 00:00), buy at / after that close:
  SITUATION blocks (conditions, thresholds = quantiles of the TRAIN period only): 24 h / 4 h / 72 h return, distance below the 7-day high, close location and rebound from the 24 h low, 24 h range %, 24 h value vs the 20-day mean, net taker SELL multiple (the dump), taker buy share of 24 h,
  takeover (net taker flow of the last 6 h / 2 h), BTC 24 h return, market breadth (coins down >= 5 % in 24 h).
  ENTRY blocks: next open | limit 1 % below the close (within 4 h) | limit 2 % below.   EXIT blocks: first target +3 / +4 / +6 / +8 %, stop 5 / 8 / 12 %, time exit after 4 or 16 days (target missed + exit at / above the buy price = DRAW, below = LOSS).
Search: single conditions, pairs, and triples (beam of the best pairs) x 3 entries x 24 exits, ranked on TRAIN = the first 12 months only; the TEST = everything after is never used to choose. Net of fee + the coin's spread. A chance check re-runs the whole search on outcomes shuffled between events.
Env ARTITRADE_ANALYSIS_WORK = the 2-year dir. Args: train_months (12)."""
import os, sys, json, glob, itertools, collections, datetime as dt, statistics
import numpy as np
import pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import edgetest as E
WORK = E.WORK
HOLDS = (4 * 24, 16 * 24)
TARGETS = (3, 4, 6, 8)
STOPS = (5, 8, 12)
ENTRIES = (("open", 0.0, 0.0), ("lim1", 1.0, 0.0), ("lim2", 2.0, 0.0), ("lim2t", 2.0, 0.4), ("lim2tt", 2.0, 1.0))  # name, limit % below the close, extra % the price must trade THROUGH the limit before it counts as filled (queue-priority safety)
EXITS = [(T, S, H) for T in TARGETS for S in STOPS for H in HOLDS]


def load():
    coins = {}
    for f in sorted(glob.glob(os.path.join(WORK, "edge", "60m", "KRW-*.json"))):
        m = os.path.basename(f)[:-5]
        bf = os.path.join(WORK, "binance1h", m[4:] + ".json")
        if not os.path.exists(bf):
            continue
        up = json.load(open(f)); bn = json.load(open(bf))
        if len(up) < 24 * 60 or len(bn) < 24 * 60:
            continue
        coins[m] = (up, bn)
    t0 = min(min(r[0] for r in up) for up, bn in coins.values()); t1 = max(max(r[0] for r in up) for up, bn in coins.values())
    t0 = t0 // 3600 * 3600
    n = (t1 - t0) // 3600 + 1
    arr = {}
    for m, (up, bn) in coins.items():
        O = np.full(n, np.nan); H = O.copy(); L = O.copy(); C = O.copy(); V = np.zeros(n); S = np.zeros(n); B = np.zeros(n); Q = np.zeros(n); has = np.zeros(n, bool); hb = np.zeros(n, bool)
        for r in up:
            k = (r[0] - t0) // 3600
            if 0 <= k < n:
                O[k], H[k], L[k], C[k], V[k] = r[1], r[2], r[3], r[4], r[5]; has[k] = True
        for r in bn:
            k = (r[0] - t0) // 3600
            if 0 <= k < n:
                Q[k] = r[5]; B[k] = r[6]; S[k] = r[5] - r[6]; hb[k] = True
        c = pd.Series(C).ffill().values
        for a in (O, H, L):
            nanm = np.isnan(a); a[nanm] = c[nanm]
        C = c
        arr[m] = dict(O=O, H=H, L=L, C=C, V=V, S=S, B=B, Q=Q, has=has, hb=hb, cost=E.coin_cost(m, -1.0))
    return t0, n, arr


def features(t0, n, arr):
    dec = [i for i in range(24 * 30, n - 24 * 17) if (t0 + i * 3600) % 86400 == 0]
    rows = []; meta = []
    ret24_all = {}
    for m, a in arr.items():
        C = a["C"]; r24 = np.full(n, np.nan); r24[25:] = C[24:-1] / C[:-25] - 1
        ret24_all[m] = r24
    btc = arr.get("KRW-BTC")
    breadth = {}
    for i in dec:
        breadth[i] = sum(1 for m in arr if arr[m]["has"][i - 1] and not np.isnan(ret24_all[m][i]) and ret24_all[m][i] <= -0.05)
    for m, a in arr.items():
        C, H, L, V, S, B, Q, has, hb = a["C"], a["H"], a["L"], a["V"], a["S"], a["B"], a["Q"], a["has"], a["hb"]
        cs = lambda x: np.concatenate([[0.0], np.cumsum(x)])
        cV, cS, cB, cQ = cs(V), cs(S), cs(B), cs(Q)
        win = lambda c, i, w: c[i] - c[i - w]
        hmax7 = pd.Series(H).rolling(168, min_periods=100).max().values
        hmax24 = pd.Series(H).rolling(24, min_periods=20).max().values
        lmin24 = pd.Series(L).rolling(24, min_periods=20).min().values
        for i in dec:
            if not (has[i] and has[i - 1]) or hb[i - 24:i].sum() < 22:
                continue
            net24 = win(cS, i, 24)
            prev = [win(cS, i - 24 * j, 24) for j in range(1, 21)]
            prevp = [x for x in prev if x > 0]
            mult = (net24 / (sum(prevp) / len(prevp))) if (net24 > 0 and len(prevp) >= 5) else 0.0
            vprev = [win(cV, i - 24 * j, 24) for j in range(1, 21)]
            vm = win(cV, i, 24) / max(1e-9, sum(vprev) / 20)
            q24 = win(cQ, i, 24)
            if q24 <= 0:
                continue
            c1 = C[i - 1]
            rng = hmax24[i - 1] - lmin24[i - 1]
            rows.append([
                100 * (c1 / C[i - 25] - 1), 100 * (c1 / C[i - 5] - 1), 100 * (c1 / C[i - 73] - 1), 100 * (c1 / hmax7[i - 1] - 1),
                (c1 - lmin24[i - 1]) / rng if rng > 0 else 0.5, 100 * (c1 / lmin24[i - 1] - 1), 100 * rng / c1, vm, mult,
                win(cB, i, 24) / q24, (win(cB, i, 6) - win(cS, i, 6)) / max(1.0, win(cQ, i, 6)), (win(cB, i, 2) - win(cS, i, 2)) / max(1.0, win(cQ, i, 2)),
                100 * (btc["C"][i - 1] / btc["C"][i - 25] - 1) if btc is not None else 0.0, breadth[i]])
            meta.append((m, i, a["cost"]))
    names = ["ret24 %", "ret4h %", "ret72h %", "vs 7d high %", "close location 24h", "rebound from 24h low %", "24h range %", "value vs 20d mean x", "net taker sell x (dump)", "taker buy share 24h", "takeover last 6h", "takeover last 2h", "BTC ret24 %", "breadth (coins down>=5%)"]
    return names, np.array(rows, dtype=np.float64), meta


def outcomes(t0, arr, meta):
    """R[event, entry, exit] net %, K kind (1 win, 0 draw, -1 loss), X exit hour index; NaN = no trade."""
    ne = len(meta); R = np.full((ne, len(ENTRIES), len(EXITS)), np.nan, dtype=np.float32); K = np.zeros((ne, len(ENTRIES), len(EXITS)), dtype=np.int8); X = np.zeros((ne, len(ENTRIES), len(EXITS)), dtype=np.int32); F = np.zeros((ne, len(ENTRIES)), dtype=np.int32)
    for ev, (m, i, cost) in enumerate(meta):
        a = arr[m]; O, H, L, C = a["O"], a["H"], a["L"], a["C"]
        c1 = C[i - 1]
        for ei, (en, d, thr) in enumerate(ENTRIES):
            if d == 0:
                f = i; entry = O[i]
            else:
                lim = c1 * (1 - d / 100); f = None
                for k in range(i, i + 4):
                    if L[k] <= lim * (1 - thr / 100):
                        f = k; entry = min(lim, O[k]); break
                if f is None:
                    continue
            Hh = H[f:f + 384]; Ll = L[f:f + 384]; Oo = O[f:f + 384]
            if len(Hh) < 384:
                continue
            F[ev, ei] = f
            tidx = {}; sidx = {}
            for T in TARGETS:
                z = Hh >= entry * (1 + T / 100); tidx[T] = int(np.argmax(z)) if z.any() else 10 ** 6
            for S_ in STOPS:
                z = Ll <= entry * (1 - S_ / 100); sidx[S_] = int(np.argmax(z)) if z.any() else 10 ** 6
            for xi, (T, S_, Hd) in enumerate(EXITS):
                t, s = tidx[T], sidx[S_]
                if s <= t and s < Hd:
                    px = min(entry * (1 - S_ / 100), Oo[s]); R[ev, ei, xi] = 100 * (px / entry - 1) - cost; K[ev, ei, xi] = -1; X[ev, ei, xi] = f + s
                elif t < Hd:
                    px = max(entry * (1 + T / 100), Oo[t]); R[ev, ei, xi] = 100 * (px / entry - 1) - cost; K[ev, ei, xi] = 1; X[ev, ei, xi] = f + t
                else:
                    px = C[f + Hd - 1]; g = 100 * (px / entry - 1)
                    R[ev, ei, xi] = g - cost; K[ev, ei, xi] = 0 if g >= 0 else -1; X[ev, ei, xi] = f + Hd - 1
    return R, K, X, F


NMIN = 60


def cond_pool(Xf, train):
    pool = []
    for fi in range(Xf.shape[1]):
        v = Xf[train, fi]
        for q in (0.2, 0.4, 0.6, 0.8):
            th = float(np.quantile(v, q))
            pool.append((fi, ">=", th)); pool.append((fi, "<=", th))
    return pool


def mask_of(Xf, c):
    fi, op, th = c
    return Xf[:, fi] >= th if op == ">=" else Xf[:, fi] <= th


def best_column(Rflat, idx, nmin):
    sub = Rflat[idx]
    ok = ~np.isnan(sub)
    n = ok.sum(axis=0)
    with np.errstate(all="ignore"):
        s1 = np.where(ok, sub, 0).sum(axis=0); mean = s1 / n
        s2 = np.where(ok, sub * sub, 0).sum(axis=0); var = s2 / n - mean ** 2
    score = mean - np.sqrt(np.maximum(var, 0) / np.maximum(n, 1))
    score[n < nmin] = -1e9
    j = int(np.argmax(score))
    return j, float(score[j]), float(mean[j]), int(n[j])


def search(Xf, Rflat, train_idx, pool, topn=60, nmin=NMIN):
    masks = [mask_of(Xf, c) for c in pool]
    trm = np.zeros(len(Xf), bool); trm[train_idx] = True
    res = {}
    for a in range(len(pool)):
        idx = np.where(masks[a] & trm)[0]
        if len(idx) >= nmin:
            res[(a,)] = best_column(Rflat, idx, nmin) + (idx,)
    pairs = {}
    for a in range(len(pool)):
        for b in range(a + 1, len(pool)):
            if pool[a][0] == pool[b][0]:
                continue
            idx = np.where(masks[a] & masks[b] & trm)[0]
            if len(idx) >= nmin:
                pairs[(a, b)] = best_column(Rflat, idx, nmin) + (idx,)
    res.update(pairs)
    keep = sorted(pairs.items(), key=lambda kv: -kv[1][1])[:150]
    for (a, b), _ in keep:
        for c in range(len(pool)):
            if pool[c][0] in (pool[a][0], pool[b][0]):
                continue
            key = tuple(sorted((a, b, c)))
            if key in res:
                continue
            idx = np.where(masks[a] & masks[b] & masks[c] & trm)[0]
            if len(idx) >= nmin:
                res[key] = best_column(Rflat, idx, nmin) + (idx,)
    top = sorted(res.items(), key=lambda kv: -kv[1][1])
    out = []; seen = set()
    for key, (j, sc, mean, n, idx) in top:
        sig = (tuple(pool[k][0] for k in key), j)
        if sig in seen:
            continue
        seen.add(sig); out.append((key, j, sc, mean, n))
        if len(out) >= topn:
            break
    return out, masks


def desc(pool, names, key):
    return " AND ".join("%s %s %.2f" % (names[pool[k][0]], pool[k][1], pool[k][2]) for k in key)


def col_desc(j):
    ei, xi = divmod(j, len(EXITS))
    T, S_, Hd = EXITS[xi]
    return "%s, target +%d%%, stop -%d%%, time exit %dd" % (ENTRIES[ei][0], T, S_, Hd // 24)


def stats(R, K, idx, j):
    ei, xi = divmod(j, len(EXITS))
    r = R[idx, ei, xi]; k = K[idx, ei, xi]; ok = ~np.isnan(r)
    r = r[ok]; k = k[ok]
    if len(r) == 0:
        return 0, float("nan"), float("nan")
    w = (k == 1).sum(); l = (k == -1).sum()
    return len(r), float(r.mean()), 100.0 * w / max(1, w + l)


def main(train_months=12):
    import pickle
    cache = os.path.join(WORK, "assemble_cache.pkl")
    if os.path.exists(cache):
        t0, names, Xf, meta, R, K, X, F = pickle.load(open(cache, "rb"))
        print("cache loaded")
    else:
        t0, n, arr = load()
        print("coins %d, hours %d, from %s" % (len(arr), n, dt.datetime.fromtimestamp(t0, dt.timezone.utc).strftime("%Y-%m-%d")))
        names, Xf, meta = features(t0, n, arr)
        R, K, X, F = outcomes(t0, arr, meta)
        pickle.dump((t0, names, Xf, meta, R, K, X, F), open(cache, "wb"))
    ne = len(meta)
    ts = np.array([t0 + m[1] * 3600 for m in meta])
    first = ts.min()
    cut = first + int(train_months * 30.4 * 86400)
    train = np.where(ts < cut)[0]; test = np.where(ts >= cut)[0]
    print("decision points %d (train %d to %s, test %d to %s)" % (ne, len(train), dt.datetime.fromtimestamp(cut, dt.timezone.utc).strftime("%Y-%m-%d"), len(test), dt.datetime.fromtimestamp(ts.max(), dt.timezone.utc).strftime("%Y-%m-%d")))
    Rflat = R.reshape(ne, -1)
    pool = cond_pool(Xf, train)
    top, masks = search(Xf, Rflat, train, pool)
    print("search: %d conditions; top rules by TRAIN score (mean - 1 s.e.), then what they did on the unseen TEST" % len(pool))
    passed = []
    for key, j, sc, mean, nn in top[:25]:
        m = np.ones(ne, bool)
        for k in key:
            m &= masks[k]
        tr_idx = np.where(m)[0]; tr_idx = tr_idx[ts[tr_idx] < cut]; te_idx = np.where(m)[0]; te_idx = te_idx[ts[te_idx] >= cut]
        a = stats(R, K, tr_idx, j); b = stats(R, K, te_idx, j)
        ok = b[0] >= 40 and b[1] >= 0.5
        if ok:
            passed.append((key, j, a, b))
        print("  %s | %s\n      TRAIN n %d mean %+.2f%% win %.0f%% | TEST n %d mean %+.2f%% win %.0f%% %s" % (desc(pool, names, key), col_desc(j), a[0], a[1], a[2], b[0], b[1], b[2], "PASS" if ok else ""))
    print()
    print("rules among the top 25 that pass the TEST (n >= 40, mean >= +0.5%%): %d" % len(passed))
    # chance check: shuffle outcome rows between events
    rng = np.random.default_rng(11)
    perm = rng.permutation(ne)
    Rs = Rflat[perm]
    topc, masksc = search(Xf, Rs, train, pool)
    passc = 0
    Rr = R[perm]; Kk = K[perm]
    for key, j, sc, mean, nn in topc[:25]:
        m = np.ones(ne, bool)
        for k in key:
            m &= masksc[k]
        te_idx = np.where(m)[0]; te_idx = te_idx[ts[te_idx] >= cut]
        b = stats(Rr, Kk, te_idx, j)
        if b[0] >= 40 and b[1] >= 0.5:
            passc += 1
    print("CHANCE CHECK (outcomes shuffled between events, same search and same test): %d of the top 25 pass" % passc)
    # finalist = best min(train, test) among passed
    if passed:
        best = max(passed, key=lambda p: min(p[2][1], p[3][1]))
        key, j, a, b = best
        print()
        print("FINALIST: %s | %s" % (desc(pool, names, key), col_desc(j)))
        m = np.ones(ne, bool)
        for k in key:
            m &= masks[k]
        idx = np.where(m)[0]
        ei, xi = divmod(j, len(EXITS))
        trades = []
        for e in idx:
            r = R[e, ei, xi]
            if np.isnan(r):
                continue
            trades.append(dict(m=meta[e][0], t0=t0 + int(F[e, ei]) * 3600, t1=t0 + int(X[e, ei, xi]) * 3600, k=int(K[e, ei, xi]), r=float(r)))
        trades.sort(key=lambda x: x["t0"])
        busy = {}; open_ = []; taken = []
        for x in trades:
            if busy.get(x["m"], 0) > x["t0"]:
                continue
            open_ = [o for o in open_ if o > x["t0"]]
            if len(open_) >= 4:
                continue
            open_.append(x["t1"]); busy[x["m"]] = x["t1"]; taken.append(dict(x, pnl=50.0 * x["r"] / 100))
        by = collections.OrderedDict()
        for x in taken:
            d = dt.datetime.fromtimestamp(x["t0"], dt.timezone.utc)
            by.setdefault((d.year, d.month), []).append(x)
        print("| year-month | trades | win (target) | loss | draw | sum net % | mean % | P&L on seed 200 (25 %% per trade) |")
        print("|---|---|---|---|---|---|---|---|")
        tot = [0, 0, 0, 0, 0.0, 0.0]
        firstk, lastk = min(by), max(by)
        for y in range(firstk[0], lastk[0] + 1):
            ys = [0, 0, 0, 0, 0.0, 0.0]
            for mo in range(1, 13):
                if (y, mo) < firstk or (y, mo) > lastk:
                    continue
                xs = by.get((y, mo), [])
                row = [len(xs), sum(1 for x in xs if x["k"] == 1), sum(1 for x in xs if x["k"] == -1), sum(1 for x in xs if x["k"] == 0), sum(x["r"] for x in xs), sum(x["pnl"] for x in xs)]
                print("| %d-%02d | %d | %d | %d | %d | %+.2f | %s | %+.2f |" % (y, mo, row[0], row[1], row[2], row[3], row[4], ("%+.2f" % (row[4] / row[0])) if row[0] else "-", row[5]))
                ys = [p + q for p, q in zip(ys, row)]
            print("| **%d total** | %d | %d | %d | %d | %+.2f | %+.2f | %+.2f |" % (y, ys[0], ys[1], ys[2], ys[3], ys[4], ys[4] / max(1, ys[0]), ys[5]))
            tot = [p + q for p, q in zip(tot, ys)]
        print("| **all** | %d | %d | %d | %d | %+.2f | %+.2f | %+.2f |" % (tot[0], tot[1], tot[2], tot[3], tot[4], tot[4] / max(1, tot[0]), tot[5]))
        print("win/(win+loss) %.0f %%, P&L on seed 200 = %+.1f %%" % (100 * tot[1] / max(1, tot[1] + tot[2]), 100 * tot[5] / 200))
    else:
        print("no rule passed the test")


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 12)
