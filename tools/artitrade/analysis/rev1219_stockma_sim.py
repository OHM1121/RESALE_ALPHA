"""주식 MA 30m (the only stock MA frame running) replay with the current rule: REVERSAL_UP with the MA120 slope DOWN required (stock), first forming bar;
exits -15 %, hold 80 h, close below the 50-bar lookback low, first 3 % (30 %), after it entry +1 %, second x1.02 (35 %), then first-target floor / 3 % trail.
30-minute bars of every venue (08:00-20:00) from the program DB, 2026-10-01 .. 2026-12-18 (bars before October are too few). Seed 2,000,000 won, 10 slots, size (seed + realised) / 10,
fee 0.015 % + tax 0.2 % on sales, 0.05 % slippage on market fills; inside a bar the low is checked before the high."""
import sqlite3, sys, collections, datetime as dt
import numpy as np
db = sqlite3.connect("file:" + sys.argv[1] + "/all_venue_bars_v0440.sqlite3?mode=ro", uri=True, timeout=30)
FEE, TAX, SLIP = 0.00015, 0.002, 0.0005
bars = collections.defaultdict(list)
for c, ts, o, h, l, cl in db.execute("select code, ts, open, high, low, close from bars_all where frame='30m' and ts>='20260801' order by code, ts"):
    if o and cl: bars[c].append((ts, float(o), float(h), float(l), float(cl)))
def sma(c, k): s = np.cumsum(np.insert(c, 0, 0.0)); out = np.full(len(c), np.nan); out[k - 1:] = (s[k:] - s[:-k]) / k; return out
cand = []; data = {}
for c, rows in bars.items():
    if len(rows) < 200: continue
    t = [r[0] for r in rows]; o, h, l, cl = (np.array([r[k] for r in rows]) for k in (1, 2, 3, 4)); data[c] = (t, o, h, l, cl)
    m = {k: sma(cl, k) for k in (5, 10, 20, 60, 120)}
    q = np.zeros(len(cl), bool)
    for i in range(121, len(cl)):
        q[i] = m[120][i] < m[120][i - 1] and all(m[k][i] > m[k][i - 1] and m[k][i] < m[120][i] for k in (5, 10, 20, 60))
    for i in range(122, len(cl)):
        if q[i] and not q[i - 1] and t[i] >= "20261001" and "0900" <= t[i][8:12] < "1530": cand.append((t[i], c, i, float(l[i - 50:i].min())))
cand.sort()
def hours(a, b): return (dt.datetime.strptime(b[:12], "%Y%m%d%H%M") - dt.datetime.strptime(a[:12], "%Y%m%d%H%M")).total_seconds() / 3600
cash = 2000000.0; real = 0.0; pos = []; tr = []
def close(p, px, ts, why):
    global cash, real
    v = p["q"] * px * (1 - FEE - TAX); p["proc"] += v; cash += v; p["q"] = 0; pnl = p["proc"] - p["cost"]; real += pnl
    tr.append(dict(c=p["c"], pnl=pnl, pct=(p["proc"] / p["cost"] - 1) * 100, why=why, ts=ts))
def part(p, frac, px):
    global cash
    q = p["q0"] * frac; v = q * px * (1 - FEE - TAX); p["q"] -= q; p["proc"] += v; cash += v
def step(lim):
    for p in list(pos):
        t, o, h, l, cl = data[p["c"]]
        while p["k"] < len(cl) and t[p["k"]] < lim and p["q"] > 0:
            k = p["k"]; e = p["e"]; t1 = e * 1.03; t2 = t1 * 1.02
            if hours(p["ts0"], t[k]) >= 80: close(p, o[k] * (1 - SLIP), t[k], "HOLD"); break
            if l[k] <= .85 * e: close(p, min(o[k], .85 * e) * (1 - SLIP), t[k], "STOP15"); break
            if p["st"] == 1 and l[k] <= e * 1.01: close(p, min(o[k], e * 1.01) * (1 - SLIP), t[k], "AFTER1"); break
            if p["st"] == 2:
                lev = max(t1, p["pk"] * .97)
                if l[k] <= lev: close(p, min(o[k], lev) * (1 - SLIP), t[k], "TRAIL"); break
                p["pk"] = max(p["pk"], h[k])
            if p["st"] == 0 and h[k] >= t1: part(p, .30, t1); p["st"] = 1
            if p["st"] == 1 and h[k] >= t2: part(p, .35, t2); p["st"] = 2; p["pk"] = h[k]
            if cl[k] < p["lb"]: close(p, cl[k] * (1 - SLIP), t[k], "LB_CLOSE"); break
            p["k"] += 1
        if p["q"] <= 0: pos.remove(p)
for ts, c, i, lb in cand:
    step(ts + "1")
    if len(pos) >= 10 or any(p["c"] == c for p in pos): continue
    e = data[c][4][i] * (1 + SLIP); size = min(cash, (2000000.0 + real) / 10)
    q = size * (1 - FEE) / e; cash -= size
    pos.append(dict(c=c, i=i, k=i + 1, e=e, q=q, q0=q, cost=size, proc=0.0, st=0, pk=0.0, lb=lb, ts0=ts))
step("99999999")
ov = sum(p["proc"] + p["q"] * data[p["c"]][4][-1] - p["cost"] for p in pos)
mm = collections.defaultdict(float)
for x in tr: mm[x["ts"][:6]] += x["pnl"]
print(f"signals {len(cand)} trades {len(tr)} win {sum(x['pnl']>0 for x in tr)/max(1,len(tr))*100:.0f}% realised {real:,.0f} won open {ov:,.0f} won months { {k: round(v) for k, v in sorted(mm.items())} } exits {dict(collections.Counter(x['why'] for x in tr))} avg {np.mean([x['pct'] for x in tr]):.2f}%")
