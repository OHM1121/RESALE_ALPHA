"""Stock MA 5m backtest: entry = coin MA rule (MA5/10/20/60 rising, all below MA120, first bar), entry at the signal close; exits like the live ledger (first +2 % 30 %, second +2 % more 35 %, trail 3 %, back to entry +1 % after the first, 50-bar low close stop, -15 % stop), held at most to the end of the next session. all_venue_bars 5m."""
import sqlite3, sys, collections, datetime as dt
import numpy as np, pandas as pd
c = sqlite3.connect("file:" + sys.argv[1] + "?mode=ro", uri=True, timeout=30)
COST = 0.23
def events(cl):
    s = pd.Series(cl); m = {k: s.rolling(k).mean().values for k in (5, 10, 20, 60, 120)}
    n = len(cl); sh = np.zeros(n, bool)
    for i in range(121, n):
        sh[i] = all(m[k][i] > m[k][i - 1] for k in (5, 10, 20, 60)) and all(m[k][i] < m[120][i] for k in (5, 10, 20, 60))
    return [i for i in range(122, n) if sh[i] and not sh[i - 1]]
def trade(ts, o, h, l, cl, i, first_t, lb):
    e = cl[i]; t1 = e * (1 + first_t); t2 = t1 * 1.02; stage = 0; pnl = 0.0; qty = 1.0; peak = e
    day0 = ts[i] // 1000000; days = sorted({x // 1000000 for x in ts[i:i + 400]}); end_day = days[1] if len(days) > 1 else day0
    for k in range(i + 1, len(cl)):
        if ts[k] // 1000000 > end_day:
            pnl += qty * (o[k] / e - 1); return 100 * pnl - COST, k
        if l[k] <= 0.85 * e: pnl += qty * (min(0.85 * e, o[k]) / e - 1); return 100 * pnl - COST, k
        if stage == 1 and l[k] <= 1.01 * e: pnl += qty * (min(1.01 * e, o[k]) / e - 1); return 100 * pnl - COST, k
        if stage == 2:
            peak = max(peak, h[k]); lev = max(peak * 0.97, t1)
            if l[k] <= lev: pnl += qty * (min(lev, o[k]) / e - 1); return 100 * pnl - COST, k
        if stage == 0 and h[k] >= t1: pnl += 0.30 * (t1 / e - 1); qty -= 0.30; stage = 1
        if stage == 1 and h[k] >= t2: pnl += 0.35 * (t2 / e - 1); qty -= 0.35; stage = 2; peak = max(peak, h[k])
        if lb < e and cl[k] < lb: pnl += qty * (cl[k] / e - 1); return 100 * pnl - COST, k
    return None
codes = [r[0] for r in c.execute("select distinct code from bars_all where frame='5m'")]
res = collections.defaultdict(list)
for code in codes:
    rows = c.execute("select ts, open, high, low, close from bars_all where frame='5m' and code=? order by ts", (code,)).fetchall()
    rows = [r for r in rows if r[1] and r[2] and r[3] and r[4]]
    if len(rows) < 500: continue
    ts = np.array([int(str(r[0])[:12]) for r in rows]); o, h, l, cl = (np.array([float(r[k]) for r in rows]) for k in (1, 2, 3, 4))
    for ft in (0.02, 0.03):
        free = -1
        for i in events(cl):
            if i <= free: continue
            out = trade(ts, o, h, l, cl, i, ft, float(np.min(l[i - 49:i + 1])))
            if out is None: continue
            r, k = out; free = k; res[ft].append((int(ts[i]), code, r))
U = 200000
for ft, tr in res.items():
    tr.sort(); rs = [x[2] for x in tr]; hh = len(rs) // 2
    print(f"first target {ft*100:.0f}%: n {len(rs)} win {sum(r>0 for r in rs)/len(rs)*100:.0f}% mean {np.mean(rs):+.3f}% median {np.median(rs):+.3f}% total (200,000 won each) {sum(rs)*U/100:,.0f} won halves {sum(rs[:hh])*U/100:,.0f} / {sum(rs[hh:])*U/100:,.0f} span {tr[0][0]}..{tr[-1][0]}")
