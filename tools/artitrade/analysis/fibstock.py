"""Stock AT: Fibonacci retracement depth (30 daily bars before the entry day) vs the realised result of the 35 AT positions (study 2026-11-30)."""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
os.chdir(os.environ.get("ARTITRADE_ANALYSIS_WORK", os.getcwd()))
import load, statistics
D = 'stock/ARTITRADE_D.sqlite3'
out = []
for p in load.q(D, "select * from positions where status='CLOSED'"):
    day = p['entry_ts'][:8] + '000000'
    bars = load.q(D, "select high,low from bars where code=? and frame='day' and ts<? order by ts desc limit 30", (p['code'], day))
    if len(bars) < 20: continue
    H = max(b['high'] for b in bars); L = min(b['low'] for b in bars)
    if H <= L: continue
    e = p['entry_price']; depth = (H - e) / (H - L)
    pnl = (p['sell_proceeds'] or 0) - (p['sell_costs'] or 0) - e * p['entry_qty'] - (p['entry_fee'] or 0)
    out.append((depth, pnl / (e * p['entry_qty']) * 100, pnl))
print('주식 AT', len(out))
for lab, lo, hi in (('얕음 <0.382', -9, .382), ('황금 0.382~0.786', .382, .786), ('깊음 >0.786', .786, 9)):
    X = [x for x in out if lo <= x[0] < hi]
    if X: print('  %-18s n=%2d 평균 %+5.2f%% 이긴 %3.0f%% 합계 %+8.0f원' % (lab, len(X), statistics.mean(x[1] for x in X), 100 * sum(1 for x in X if x[2] > 0) / len(X), sum(x[2] for x in X)))
