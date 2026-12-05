"""2026-12-05 (owner: "stop short, profit big, win rate >= 55 %"): for each coin strategy group, every (stop, target) pair on the REAL entries (barrier overlay on 1-minute candles, same rules as sim2.py: stop first inside one minute,
fee 0.10 % round trip, a position that touches neither barrier keeps its ACTUAL result). Prints the win rate and the mean per trade of every pair, the best pair, and the best pair that reaches a 55 % win rate; halves are chronological.
Run:  ARTITRADE_LEDGER_ROOT=<export folder> ARTITRADE_ANALYSIS_WORK=<folder with candles/> python3 -I stoptarget.py"""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import statistics
import sim
from sim import GROUPS, P, prep, window, FEE

STOPS = (0.5, 1, 1.5, 2, 3, 4, 6, 10, None)
TARGETS = (1, 1.5, 2, 3, 4, 6, 8, None)


def run(p, c, ts, s, g):
    w = window(p, c, ts, p['entry_t'], p['exit_t'])
    e = p['entry']
    for r in w:
        if s and r[3] <= e * (1 - s / 100):
            return -s - FEE
        if g and r[2] >= e * (1 + g / 100):
            return g - FEE
    return p['ret']


def table(name, fn):
    data = [(p,) + prep(p) for p in P if fn(p) and prep(p)]
    data.sort(key=lambda d: d[0]['entry_t'])
    if len(data) < 8:
        print('==', name, 'n', len(data), '(too few)')
        return
    h = len(data) // 2
    base = [p['ret'] for p, _, _ in data]
    print('== %s  n %d  now: win %.0f%% mean %+.2f%% (halves %+.2f / %+.2f)' % (name, len(data), 100 * sum(1 for x in base if x > 0) / len(base), statistics.mean(base), statistics.mean(base[:h]), statistics.mean(base[h:])))
    cells = []
    for s in STOPS:
        for g in TARGETS:
            if s is None and g is None:
                continue
            v = [run(p, c, ts, s, g) for p, c, ts in data]
            cells.append((s, g, 100 * sum(1 for x in v if x > 0) / len(v), statistics.mean(v), statistics.mean(v[:h]), statistics.mean(v[h:])))
    best = sorted(cells, key=lambda c: -c[3])[:3]
    for c in best:
        print('   best EV  stop %s target %s: win %.0f%% mean %+.2f%% (halves %+.2f / %+.2f)' % c)
    w55 = [c for c in cells if c[2] >= 55]
    w55.sort(key=lambda c: -c[3])
    for c in w55[:3]:
        print('   win>=55%% stop %s target %s: win %.0f%% mean %+.2f%% (halves %+.2f / %+.2f)' % c)
    tight = [c for c in cells if c[0] is not None and c[0] <= 2 and c[1] is not None and c[1] >= 2 * c[0]]
    tight.sort(key=lambda c: -c[3])
    for c in tight[:2]:
        print('   tight stop / big target (target >= 2 x stop, stop <= 2 %%) stop %s target %s: win %.0f%% mean %+.2f%% (halves %+.2f / %+.2f)' % c)


if __name__ == '__main__':
    for name, fn in GROUPS.items():
        table(name, fn)
    table('전 코인 합계', lambda p: True)
