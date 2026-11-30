"""How much to cut the buy limit in which situation (owner request 2026-11-30: "손실 최소화 전제, 어떤 상황에서 어떤 전략 한도를 얼마나").
For every operating strategy and every pre-entry situation: return on invested money inside the situation vs outside, and what a cut to factor f would have changed,
split into (a) the exposure effect that ANY equal-sized cut would give (the trap of the 0.2.0 / 0.3.4 rules: losing less only because less is invested) and
(b) the excess over it (= the situation really is worse). Needs ms4.pkl (msexit.py), coinpat.pkl (coinpat.py), posfeat.pkl (posfeat.py)."""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
os.chdir(os.environ.get("ARTITRADE_ANALYSIS_WORK", os.getcwd()))
import pickle, statistics, random, collections
import lossmine

def coin_rows():
    ms = {(r['src'], r['id']): r for r in pickle.load(open('ms4.pkl', 'rb'))}
    out = []
    for c in pickle.load(open('coinpat.pkl', 'rb')):
        m = ms.get((c['src'], c['id']))
        if not m: continue
        r = dict(m); r['atr10'] = c.get('atr10'); out.append(r)
    return out

def strategy(r):
    if r['src'] == 'coin_ref' and r['tf'] == '5m': return '코인 기준봉 5분'
    if r['src'] == 'coin_ma' and r['tf'] in ('30m', '60m'): return '코인 MA 30·60'
    if r['src'] == 'coin_trend': return '코인 마켓트렌드'
    return None

SITUATIONS = [
    ('ATR10 ≥ 10%', lambda r: r.get('atr10') is not None and r['atr10'] >= 10),
    ('횡보 추세 + 점수 음수', lambda r: r.get('trend') == 'SIDEWAYS' and r['se'] < 0),
    ('하락 추세 + 점수 양수', lambda r: r.get('trend') == 'DOWN' and r['se'] >= 0),
    ('코인 일봉 장기하락 + 점수 음수', lambda r: r.get('dt') == 'DOWN' and r['se'] < 0),
    ('ATR10 ≥ 10% 이면서 점수 음수', lambda r: r.get('atr10') is not None and r['atr10'] >= 10 and r['se'] < 0),
]

def boot_diff(a, b, k=3000):
    random.seed(11)
    ds = sorted(statistics.mean(random.choices(a, k=len(a))) - statistics.mean(random.choices(b, k=len(b))) for _ in range(k))
    return ds[int(k * .025)], ds[int(k * .975)]

def evaluate(name, S, sit):
    A = [r for r in S if sit[1](r)]; B = [r for r in S if not sit[1](r)]
    if len(A) < 5 or len(B) < 5: return None
    inv_a = sum(r['invested'] for r in A); inv_all = sum(r['invested'] for r in S)
    ra = 100 * sum(r['net'] for r in A) / inv_a; rb = 100 * sum(r['net'] for r in B) / (inv_all - inv_a)
    lo, hi = boot_diff([r['ret'] for r in A], [r['ret'] for r in B])
    S2 = sorted(S, key=lambda r: r['entry_t']); h = len(S2) // 2
    halves = []
    for H in (S2[:h], S2[h:]):
        a = [r for r in H if sit[1](r)]; b = [r for r in H if not sit[1](r)]
        halves.append((statistics.mean(r['ret'] for r in a) - statistics.mean(r['ret'] for r in b)) if len(a) >= 3 and len(b) >= 3 else None)
    return dict(n=len(A), nb=len(B), share=inv_a / inv_all, ra=ra, rb=rb, lo=lo, hi=hi, halves=halves,
                net_a=sum(r['net'] for r in A), net_all=sum(r['net'] for r in S), worst=min(r['ret'] for r in A))

def table(label, S):
    print('\n##', label, 'n=%d 합계 %+.0f원' % (len(S), sum(r['net'] for r in S)))
    for sit in SITUATIONS:
        e = evaluate(label, S, sit)
        if not e: continue
        ok = e['lo'] < 0 and e['hi'] < 0
        hv = '/'.join('n/a' if x is None else '%+.2f' % x for x in e['halves'])
        print('  %-22s 해당 %2d건(투입 %3.0f%%) 수익률 %+5.2f%% vs 나머지 %2d건 %+5.2f%% | 차이 구간 %+5.2f~%+5.2f %s | 전/후반 %s' % (
            sit[0], e['n'], 100 * e['share'], e['ra'], e['nb'], e['rb'], e['lo'], e['hi'], '(유의)' if ok else '', hv))
        for f in (0.5, 0.25, 0.0):
            saved = -(1 - f) * e['net_a']                 # P&L change when the situation's buys are cut to f
            uniform = -(1 - f) * e['share'] * e['net_all']   # what an equal-sized cut of ALL trades would change
            print('      한도 %3.0f%%로 줄이면 손익 %+8.0f원  (같은 금액을 전체에서 똑같이 줄였을 때 %+8.0f원 → 상황 선택 효과 %+8.0f원)' % (100 * f, saved, uniform, saved - uniform))

if __name__ == '__main__':
    rows = [dict(r, strat=strategy(r)) for r in coin_rows() if strategy(r)]
    for g in ('코인 마켓트렌드', '코인 기준봉 5분', '코인 MA 30·60'):
        table(g, [r for r in rows if r['strat'] == g])
    table('코인 3개 합', rows)
    S = lossmine.stock_at_rows()
    for r in S:
        r['se'] = -1; r['invested'] = r['e'] * 1.0
    # stock: invested from positions
    import load
    D = 'stock/ARTITRADE_D.sqlite3'
    P = {p['id']: p for p in load.q(D, "select * from positions where status='CLOSED'")}
    for r in S: r['invested'] = P[r['id']]['entry_price'] * P[r['id']]['entry_qty']
    print('\n## 주식 AT n=%d 합계 %+.0f원 (시장점수는 저녁 신선도 문제로 제외, ATR만)' % (len(S), sum(r['net'] for r in S)))
    sit = SITUATIONS[0]; e = evaluate('주식 AT', S, sit)
    if e:
        print('  %-22s 해당 %2d건(투입 %3.0f%%) 수익률 %+5.2f%% vs 나머지 %2d건 %+5.2f%% | 차이 구간 %+5.2f~%+5.2f | 전/후반 %s' % (sit[0], e['n'], 100 * e['share'], e['ra'], e['nb'], e['rb'], e['lo'], e['hi'], e['halves']))
        for f in (0.5, 0.25, 0.0):
            saved = -(1 - f) * e['net_a']; uniform = -(1 - f) * e['share'] * e['net_all']
            print('      한도 %3.0f%%로 줄이면 손익 %+8.0f원  (균등 축소 %+8.0f원 → 선택 효과 %+8.0f원)' % (100 * f, saved, uniform, saved - uniform))
