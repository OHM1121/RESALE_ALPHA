"""Strategy signal + Fibonacci entry / exit points (study 2026-11-30, owner request "내 전략 + 피보나치 매수·매도 타점 결합").
Needs fib.pkl (fib.py) and candles/ (fetch.py). Every arm uses the SAME simple exit family on 1-minute candles of the position window, so arms are comparable
with each other (not with the live trailing exit): stop-first on ties, fee 0.05 % a side."""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
WORK = os.environ.get("ARTITRADE_ANALYSIS_WORK", os.getcwd())
os.chdir(WORK)
import json, pickle, statistics, collections, random
rows = pickle.load(open('fib.pkl', 'rb'))
FIB = [0.0, 0.236, 0.382, 0.5, 0.618, 0.786, 1.0]
FEE = 0.1
HOURS = 24

def group(r):
    s, t = r['src'], r['tf']
    if s == 'coin_ref' and t == '5m': return '기준봉 5분'
    if s == 'coin_ma' and t in ('30m', '60m'): return 'MA 30·60'
    if s == 'coin_trend': return '마켓트렌드'
    if s == 'coin_ma' and t == '5m': return '(중단) MA 5분'
    if s == 'coin_ref': return '(중단) 기준봉 30·60'
    return '기타'

def path(r):
    return json.load(open('candles/%s_%s.json' % (r['src'], r['id'])))

def walk(c, t0, entry, tgt_px, stop_px, hours=HOURS):
    """exit return % from a fill at `entry` at time t0 (candle rows t,o,h,l,c,v); stop first on ties"""
    last = entry
    for t, o, h, l, cl, v in c:
        if t <= t0: continue
        if t > t0 + hours * 3600: break
        if l <= stop_px: return (stop_px / entry - 1) * 100 - FEE
        if h >= tgt_px: return (tgt_px / entry - 1) * 100 - FEE
        last = cl
    return (last / entry - 1) * 100 - FEE

def fill(c, t0, level, wait_h):
    """first time the price trades at or below `level` within wait_h hours after t0 (limit buy). None if never."""
    for t, o, h, l, cl, v in c:
        if t <= t0: continue
        if t > t0 + wait_h * 3600: return None
        if l <= level: return t
    return None

def levels(r):
    H, L = r['H'], r['L']
    return sorted(L + f * (H - L) for f in FIB)

def summary(label, vals, n_all=None, base=None):
    if not vals: return
    m = statistics.mean(vals)
    s = '   %-34s n=%3d 건당 평균 %+5.2f%% 이긴 %3.0f%%' % (label, len(vals), m, 100 * sum(1 for x in vals if x > 0) / len(vals))
    if n_all and n_all != len(vals): s += ' (체결 %d/%d)' % (len(vals), n_all)
    if base is not None: s += ' [같은 건 기본 %+5.2f%%]' % base
    print(s)

def boot(diffs, k=2000):
    random.seed(7)
    ms = sorted(statistics.mean(random.choices(diffs, k=len(diffs))) for _ in range(k))
    return ms[int(k * .025)], ms[int(k * .975)]

if __name__ == '__main__':
    G = collections.defaultdict(list)
    for r in rows:
        if r['risk'] is None or r['reward'] is None: continue
        G[group(r)].append(r)
        G['(전부)'].append(r)
    order = ['기준봉 5분', 'MA 30·60', '마켓트렌드', '(중단) MA 5분', '(중단) 기준봉 30·60', '(전부)']
    # ---- 1. buy zone as a filter on the actual result
    print('=== 1. 피보나치 매수구간 필터 (실제 매매 결과, 되돌림 깊이 = 30일 고점에서 얼마나 내려왔나) ===')
    for g in order:
        S = G[g]
        zone = [r for r in S if 0.382 <= 1 - r['pos'] <= 0.786]
        shallow = [r for r in S if 1 - r['pos'] < 0.382]
        deep = [r for r in S if 1 - r['pos'] > 0.786]
        print(g, len(S))
        for lab, X in (('얕음 <0.382', shallow), ('황금구간 0.382~0.786', zone), ('깊음 >0.786', deep)):
            if X: print('   %-22s n=%3d 평균 %+5.2f%% 이긴 %3.0f%% 합계 %+9.0f원' % (lab, len(X), statistics.mean(r['ret'] for r in X), 100 * sum(1 for r in X if r['net'] > 0) / len(X), sum(r['net'] for r in X)))
    # ---- 2. pullback limit entry at a Fibonacci support below the signal price
    print('\n=== 2. 신호가 나오면 바로 사지 않고 아래 피보 지지선에 지정가로 기다려 산다 (최대 6시간, 목표·손절 폭은 계획 그대로) ===')
    for wait in (6,):
        for g in order:
            S = G[g]
            if not S: continue
            print(g, len(S))
            base_all = []
            arms = collections.defaultdict(list)
            arms_base = collections.defaultdict(list)
            for r in S:
                c = path(r); e = r['entry_px'] if 'entry_px' in r else r['entry']; t0 = r['entry_t']
                tgt, stp = r['reward'], r['risk']
                b = walk(c, t0, e, e * (1 + tgt / 100), e * (1 - stp / 100)); base_all.append(b)
                lv = levels(r)
                for name, lo, hi in (('가장 가까운 아래 레벨(0.5~6% 아래)', 0.5, 6), ('0.5~3% 아래만', 0.5, 3)):
                    cand = [x for x in lv if lo <= (1 - x / e) * 100 <= hi]
                    if not cand: continue
                    x = max(cand)
                    tf = fill(c, t0, x, wait)
                    if tf is None: arms[name].append(None); continue
                    arms[name].append(walk(c, tf, x, x * (1 + tgt / 100), x * (1 - stp / 100)))
                    arms_base[name].append(b)
            summary('기본(바로 매수)', base_all)
            for name, v in arms.items():
                filled = [x for x in v if x is not None]
                if not filled: print('   %-34s 체결 0/%d' % (name, len(v))); continue
                summary(name + ' 체결분', filled, len(v), statistics.mean(arms_base[name]))
                # opportunity view: unfilled counted as 0 (money stays in cash) vs baseline of the SAME candidates
                allv = [x if x is not None else 0.0 for x in v]
                bb = []
                for r, x in zip([r for r in S if True], v): pass
    # ---- 3. exits at Fibonacci extension / next retracement with the planned stop
    print('\n=== 3. 매도 타점: 계획 목표 대신 피보 확장(스윙 폭의 배수) 또는 다음 되돌림 레벨, 손절은 계획 그대로 ===')
    for g in order:
        S = G[g]
        if not S: continue
        print(g, len(S))
        out = collections.defaultdict(list); basev = []
        for r in S:
            c = path(r); e = r['entry']; t0 = r['entry_t']; tgt, stp = r['reward'], r['risk']
            H, L = r['H'], r['L']; sw = H - L
            sx = e * (1 - stp / 100)
            b = walk(c, t0, e, e * (1 + tgt / 100), sx); basev.append(b)
            up = [x for x in levels(r) if (x / e - 1) * 100 >= 1.0]
            if up: out['다음 되돌림 레벨'].append((walk(c, t0, e, min(up[0], e * 1.15), sx), b))
            for k in (0.236, 0.382, 0.618):
                out['확장 진입가+스윙×%.3f' % k].append((walk(c, t0, e, min(e + k * sw, e * 1.15), sx), b))
        summary('기본(계획 목표·손절)', basev)
        for name, v in out.items():
            summary(name, [x for x, _ in v], None, statistics.mean(y for _, y in v))
