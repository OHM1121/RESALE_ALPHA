"""Coin MA 30m backtest (rules copied from tools/artitrade/analysis/capbt30.py: entry ma_events, exit trade) on today's top-60 coins, 2024-12 .. now; variants of the hold time."""
import json, sys, pathlib, collections, datetime as dt
import numpy as np, pandas as pd
D = pathlib.Path(sys.argv[1])
T1, T2X, F1, F2 = 0.03, 0.02, 0.30, 0.35
COST = 0.30
def ma_events(c):
    s = pd.Series(c); m = {k: s.rolling(k).mean().values for k in (5, 10, 20, 60, 120)}
    n = len(c); shape = np.zeros(n, bool)
    for i in range(121, n):
        shape[i] = all(m[k][i] > m[k][i - 1] for k in (5, 10, 20, 60)) and all(m[k][i] < m[120][i] for k in (5, 10, 20, 60))
    return [i for i in range(122, n) if shape[i] and not shape[i - 1]]
def trade(o, h, l, c, i, lb_stop, hold, stop=0.85):
    n = len(c); first = i + 1
    if first >= n - 2: return None
    e = c[i]; trail = 0.03
    t1 = e * (1 + T1); t2 = t1 * (1 + T2X); stage = 0; pnl = 0.0; qty = 1.0; peak = e
    ignore_lb = lb_stop is None or lb_stop >= e
    for k in range(first, min(n, first + hold + 1)):
        if k >= first + hold:
            pnl += qty * (o[k] / e - 1); return 100 * pnl - COST, k
        if l[k] <= stop * e:
            pnl += qty * (min(stop * e, o[k]) / e - 1); return 100 * pnl - COST, k
        if stage == 1 and l[k] <= 1.01 * e:
            pnl += qty * (min(1.01 * e, o[k]) / e - 1); return 100 * pnl - COST, k
        if stage == 2:
            peak = max(peak, h[k]); lev = max(peak * (1 - trail), t1)
            if l[k] <= lev:
                pnl += qty * (min(lev, o[k]) / e - 1); return 100 * pnl - COST, k
        if stage == 0 and h[k] >= t1:
            pnl += F1 * (t1 / e - 1); qty -= F1; stage = 1
        if stage == 1 and h[k] >= t2:
            pnl += F2 * (t2 / e - 1); qty -= F2; stage = 2; peak = max(peak, h[k])
        if not ignore_lb and c[k] < lb_stop:
            pnl += qty * (c[k] / e - 1); return 100 * pnl - COST, k
    k = min(n - 1, first + hold); pnl += qty * (c[k] / e - 1); return 100 * pnl - COST, k
coins = {}
for f in sorted(D.glob("KRW-*.json")):
    rows = json.loads(f.read_text())
    if len(rows) > 400 and f.stem != "KRW-BTC": coins[f.stem] = rows
print("coins", len(coins))
START = dt.datetime(2024, 12, 15, tzinfo=dt.timezone.utc).timestamp()
U = 200000
res = {}
for name, hold in (("current 80h", 160), ("time 18h", 36), ("time 24h", 48), ("time 48h", 96)):
    tr = []
    for m, rows in coins.items():
        t = np.array([r[0] for r in rows]); o, h, l, c = (np.array([r[k] for r in rows], float) for k in (1, 2, 3, 4))
        free = -1
        for i in ma_events(c):
            if t[i] < START or i <= free: continue
            lb = float(np.min(l[i - 49:i + 1]))
            out = trade(o, h, l, c, i, lb, hold)
            if out is None: continue
            r, kx = out; free = kx; tr.append((int(t[i]), m, r))
    tr.sort(); res[name] = tr
    rs = [x[2] for x in tr]; hh = len(rs) // 2
    mm = collections.defaultdict(float)
    for x in tr: mm[dt.datetime.fromtimestamp(x[0], dt.timezone.utc).strftime("%Y-%m")] += x[2] * U / 100
    print(f"{name}: n {len(rs)} win {sum(r>0 for r in rs)/len(rs)*100:.0f}% mean {np.mean(rs):+.2f}% total {sum(rs)*U/100:,.0f} won halves {sum(rs[:hh])*U/100:,.0f} / {sum(rs[hh:])*U/100:,.0f} losing months {sum(v<0 for v in mm.values())}/{len(mm)}")
import pickle; pickle.dump(res, open(D.parent / "ma30_runs.pkl", "wb"))
