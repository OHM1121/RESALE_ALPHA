"""Supply-demand (수급매매, PROJECTGMO) daily backtest: selector rules from projectgmo/selector.py, exits from engine.py (staged, no stop, D+16 open), 2026-03 .. 2026-12."""
import sqlite3, sys, collections, math
root = sys.argv[1]
f = sqlite3.connect("file:" + root + "/PROJECTGMO_V1.0_research.sqlite3?mode=ro", uri=True, timeout=30)
d = sqlite3.connect("file:" + root + "/ARTITRADE_D.sqlite3?mode=ro", uri=True, timeout=30)
flow = collections.defaultdict(dict)
for code, td, p, fo, ins in f.execute("select code, trade_date, personal, foreign_net, institution from gmo_flow"):
    flow[code][td] = (p, fo, ins)
bars = collections.defaultdict(list)
for code, ts, o, h, l, c, v in d.execute("select code, ts, open, high, low, close, volume from bars where frame='day' order by code, ts"):
    if o and h and l and c: bars[code].append((ts[:8], float(o), float(h), float(l), float(c), float(v or 0)))
BUY = 0.0015 + 0.001; SELL = 0.00215 + 0.0005 + 0.001
def score(m, ch, vr):
    vp = 0 if vr is None else (0 if vr < 0.8 else 5 if vr < 1.1 else 15 if vr < 1.5 else 25 if vr < 2.0 else 10)
    pp = 5 if m < 2.5 else 15 if m < 3.5 else 0
    dp = 0 if ch > -.5 else 5 if ch > -2 else 10 if ch > -5 else 15 if ch > -10 else 20
    t = 40 + pp + vp + dp
    return 0.04 if t <= 60 else 0.05 if t <= 80 else 0.07
def signals():
    out = []
    for code, rows in bars.items():
        fl = flow.get(code)
        if not fl: continue
        dates = sorted(fl)
        pos = {td: i for i, td in enumerate(dates)}
        for i in range(20, len(rows) - 1):
            D = rows[i][0]
            if D not in fl: continue
            p, fo, ins = fl[D]
            if not (p < 0 and fo > 0 and ins > 0): continue
            if rows[i][4] >= rows[i - 1][4]: continue
            j = pos[D]; prev = [fl[x][0] for x in dates[max(0, j - 20):j]]
            if len(prev) < 15: continue
            neg = [-x for x in prev if x < 0]
            if len(neg) < 5 or sum(neg) <= 0: continue
            m = (-p) / (sum(neg) / len(neg))
            p5 = (rows[i][4] / rows[i - 5][4] - 1) * 100; p20 = (rows[i][4] / rows[i - 20][4] - 1) * 100
            if p5 > 10 or p20 > 15 or m < 2.5: continue
            ch = (rows[i][4] / rows[i - 1][4] - 1) * 100
            vm = sum(r[5] for r in rows[i - 20:i]) / 20
            vr = rows[i][5] / vm if vm > 0 else None
            out.append((rows[i + 1][0], code, i, score(m, ch, vr)))
    return sorted(out)
def trade(rows, i, tp, stop=None):
    e = rows[i + 1][1] * (1 + BUY); qty = 1.0; pnl = 0.0; stage = 0; peak = e
    for k in range(i + 1, min(len(rows), i + 17)):
        day, o, h, l, c, v = rows[k]
        if k - i >= 16:
            return pnl + qty * (o * (1 - SELL) / e - 1), k
        if stop and stage == 0 and l <= e * (1 - stop):
            px = min(o, e * (1 - stop)); return pnl + qty * (px * (1 - SELL) / e - 1), k
        if stage == 0 and h >= e * (1 + tp):
            pnl += 0.2 * (tp - SELL); qty -= 0.2; stage = 1; peak = h; continue
        if stage == 1:
            peak = max(peak, h)
            if l <= e * 1.02: return pnl + qty * (min(o, e * 1.02) * (1 - SELL) / e - 1), k
            if l <= peak * 0.97: return pnl + qty * (min(o, peak * 0.97) * (1 - SELL) / e - 1), k
            t2 = e * (1 + tp) * 1.03
            if h >= t2: pnl += 0.4 * (t2 * (1 - SELL) / e - 1); qty -= 0.4; stage = 2; continue
        if stage == 2:
            peak = max(peak, h); fl_ = max(e * (1 + tp), peak * 0.95)
            if l <= fl_: return pnl + qty * (min(o, fl_) * (1 - SELL) / e - 1), k
    k = min(len(rows) - 1, i + 16); return pnl + qty * (rows[k][4] * (1 - SELL) / e - 1), k
sig = signals()
print("signals", len(sig), "first", sig[0][0] if sig else None, "last", sig[-1][0] if sig else None)
U = 500000
for name, stop in (("current (no stop)", None), ("stop -5%", 0.05), ("stop -8%", 0.08), ("stop -10%", 0.10)):
    # capital-limited: 4 slots, 25 % each, one per code
    busy = []; taken = []
    for day, code, i, tp in sig:
        busy = [(e, c) for e, c in busy if e > day]
        if len(busy) >= 4 or any(c == code for _, c in busy): continue
        r, k = trade(bars[code], i, tp, stop)
        busy.append((bars[code][k][0], code)); taken.append((day, code, r))
    rs = [t[2] * 100 for t in taken]; h = len(rs) // 2
    allr = [trade(bars[c], i, tp, stop)[0] * 100 for _, c, i, tp in sig]
    print(f"{name}: all signals n {len(allr)} mean {sum(allr)/len(allr):+.2f}% | 4 slots: n {len(rs)} win {sum(r>0 for r in rs)/max(1,len(rs))*100:.0f}% total {sum(rs)*U/100:,.0f} won halves {sum(rs[:h])*U/100:,.0f} / {sum(rs[h:])*U/100:,.0f} worst {min(rs):.1f}%")
