"""Fibonacci entry / exit points vs a plain control (same trades, same exit family). Entry: limit at the nearest Fibonacci level 0.5-6 % below the signal
price (wait 6 h, unfilled = no trade = 0) vs a limit at a fixed distance (-1 / -2 / -3 %) that is not a Fibonacci level. Exit: Fibonacci extension / next
level target vs fixed % targets. Paired differences per trade with a bootstrap interval and the two chronological halves. Needs fib.pkl + candles/ (see fibint.py)."""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import fibint as F
import statistics, collections, random
from fibint import rows, group, path, walk, fill, levels

def pair(diffs):
    if not diffs: return None
    m = statistics.mean(diffs); lo, hi = F.boot(diffs) if len(diffs) > 4 else (float('nan'), float('nan'))
    return m, lo, hi

def halves(items, key):
    items = sorted(items, key=lambda r: r['entry_t']); h = len(items) // 2
    return items[:h], items[h:]

def report(title, pairs):
    """pairs: list of (trade, arm_value, base_value) per trade of the candidate set"""
    d = [a - b for _, a, b in pairs]
    if not d: return
    m, lo, hi = pair(d)
    pairs = sorted(pairs, key=lambda p: p[0]['entry_t']); h = len(pairs) // 2
    d1 = statistics.mean(a - b for _, a, b in pairs[:h]) if h else float('nan')
    d2 = statistics.mean(a - b for _, a, b in pairs[h:]) if len(pairs) - h else float('nan')
    print('   %-36s n=%3d 평균 %+5.2f%% → %+5.2f%% 차이 %+5.2f%%p (구간 %+5.2f ~ %+5.2f) 전반 %+5.2f 후반 %+5.2f' % (
        title, len(pairs), statistics.mean(b for _, a, b in pairs), statistics.mean(a for _, a, b in pairs), m, lo, hi, d1, d2))

G = collections.defaultdict(list)
for r in rows:
    if r['risk'] is None or r['reward'] is None: continue
    g = group(r)
    G[g].append(r)
    if g in ('기준봉 5분', 'MA 30·60', '마켓트렌드'): G['지금 돌리는 3개 합'].append(r)
    G['(전부)'].append(r)
order = ['기준봉 5분', 'MA 30·60', '마켓트렌드', '지금 돌리는 3개 합', '(중단) MA 5분', '(중단) 기준봉 30·60', '(전부)']

print('=== A. 매수 타점: 신호 시점에 바로 매수  vs  아래 지정가 (못 사면 거래 없음=0%) ===')
for g in order:
    S = G[g]
    if not S: continue
    print(g, len(S))
    arms = {'피보 레벨(0.5~6% 아래) 지정가': None, '고정 -1% 지정가': 1.0, '고정 -2% 지정가': 2.0, '고정 -3% 지정가': 3.0}
    for name, dist in arms.items():
        pr = []; filled = 0
        for r in S:
            c = path(r); e = r['entry']; t0 = r['entry_t']; tg, st = r['reward'], r['risk']
            base = walk(c, t0, e, e * (1 + tg / 100), e * (1 - st / 100))
            if dist is None:
                cand = [x for x in levels(r) if 0.5 <= (1 - x / e) * 100 <= 6]
                if not cand: pr.append((r, base, base)); continue          # no Fibonacci level in range: buy at the signal as before
                x = max(cand)
            else:
                x = e * (1 - dist / 100)
            tf = fill(c, t0, x, 6)
            if tf is None: pr.append((r, 0.0, base)); continue
            filled += 1
            pr.append((r, walk(c, tf, x, x * (1 + tg / 100), x * (1 - st / 100)), base))
        report(name + ' (체결 %d)' % filled, pr)

print('\n=== B. 매수 타점(신호가에 바로 사되, 피보 레벨 근처일 때만): 신호가가 피보 레벨 위 0~1% 이내(지지선 바로 위)인 건 vs 아닌 건 ===')
for g in order:
    S = G[g]
    if not S: continue
    near = [r for r in S if any(0 <= (r['entry'] / x - 1) * 100 <= 1.0 for x in levels(r))]
    far = [r for r in S if r not in near]
    f = lambda X: (len(X), statistics.mean(r['ret'] for r in X) if X else float('nan'), 100 * sum(1 for r in X if r['net'] > 0) / len(X) if X else float('nan'))
    print('%-22s 레벨 바로 위 n=%3d 평균 %+5.2f%% 이긴 %3.0f%% | 그 외 n=%3d 평균 %+5.2f%% 이긴 %3.0f%%' % ((g,) + f(near) + f(far)))

print('\n=== C. 매도 타점: 피보 목표  vs  같은 거리의 고정 % 목표 (손절은 계획 그대로, 24시간) ===')
for g in order:
    S = G[g]
    if not S: continue
    print(g, len(S))
    for name in ('다음 되돌림 레벨', '확장 +0.236 스윙', '확장 +0.382 스윙', '고정 +3%', '고정 +5%', '고정 +8%', '고정 +12%'):
        pr = []
        for r in S:
            c = path(r); e = r['entry']; t0 = r['entry_t']; tg, st = r['reward'], r['risk']; sx = e * (1 - st / 100)
            base = walk(c, t0, e, e * (1 + tg / 100), sx)
            sw = r['H'] - r['L']
            if name == '다음 되돌림 레벨':
                up = [x for x in levels(r) if (x / e - 1) * 100 >= 1.0]
                if not up: continue
                T = min(up[0], e * 1.15)
            elif name.startswith('확장'):
                k = float(name.split('+')[1].split()[0]); T = min(e + k * sw, e * 1.15)
            else:
                T = e * (1 + float(name.split('+')[1].rstrip('%')) / 100)
            pr.append((r, walk(c, t0, e, T, sx), base))
        report(name, pr)
