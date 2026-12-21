"""Closing bet (종가베팅) daily-bar proxy backtest on research_bars 'day' (124 codes, 2024-06 .. 2026-12-18). Entry at the signal day's close; exits next sessions."""
import sqlite3, sys, collections, itertools
db = sys.argv[1]
c = sqlite3.connect("file:" + db + "?mode=ro", uri=True, timeout=30)
bars = collections.defaultdict(list)
for code, ts, o, h, l, cl in c.execute("select code, ts, open, high, low, close from research_bars where frame='day' order by code, ts"):
    if o and h and l and cl: bars[code].append((ts, float(o), float(h), float(l), float(cl)))
COST = 0.23
def signals(rows):
    out = []
    for i in range(20, len(rows) - 2):
        ts, o, h, l, cl = rows[i]
        rng = h - l
        if rng <= 0: continue
        sma20 = sum(r[4] for r in rows[i - 19:i + 1]) / 20
        lw = (min(o, cl) - l) / rng; pos = (cl - l) / rng
        if lw >= 0.35 and pos >= 0.65 and (l / sma20 - 1) * 100 <= -0.5 and (cl / l - 1) * 100 >= 2.0 and cl > o:
            out.append(i)
    return out
def trade(rows, i, tgt, stop, sessions):
    e = rows[i][4]; T = e * (1 + tgt / 100); S = e * (1 - stop / 100) if stop else None
    for k in range(i + 1, min(len(rows), i + 1 + sessions)):
        ts, o, h, l, cl = rows[k]
        if o >= T: return (o / e - 1) * 100 - COST
        if S and o <= S: return (o / e - 1) * 100 - COST
        if S and l <= S: return -stop - COST          # conservative: stop before target inside one bar
        if h >= T: return tgt - COST
    k = min(len(rows) - 1, i + sessions)
    return (rows[k][4] / e - 1) * 100 - COST
sig = [(rows[i][0], code, i) for code, rows in bars.items() for i in signals(rows)]
sig.sort()
print("signals", len(sig), "days", len({s[0] for s in sig}), "codes", len(bars))
U = 400000
for tgt, stop, ses in itertools.product((1.2, 2.0, 3.0), (2.0, 3.0, 0), (2, 3)):
    rs = [trade(bars[code], i, tgt, stop, ses) for _, code, i in sig]
    h = len(rs) // 2
    tot = sum(rs) * U / 100
    print(f"target {tgt}% stop {stop or 'none'}% sessions {ses}: n {len(rs)} win {sum(r>0 for r in rs)/len(rs)*100:.0f}% mean {sum(rs)/len(rs):+.2f}% total {tot:,.0f} won halves {sum(rs[:h])*U/100:,.0f} / {sum(rs[h:])*U/100:,.0f}")
