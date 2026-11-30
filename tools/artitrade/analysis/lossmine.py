"""Pre-entry patterns with a high loss rate, per strategy (study 2026-11-30, second part). Loss = result worse than LOSS_PCT (default -0.5 %, so fee-sized return-to-entry exits of -0.1 % are NOT counted as losses). For every feature known BEFORE the buy, split the
strategy's trades at the median (and at the 1/3 and 2/3 points), keep a split only when both sides have n >= 8, the loss-rate gap is >= 25 points, Fisher p < 0.05
and BOTH chronological halves point the same way. Because ~25 features x 3 cut points are tried per strategy, expect ~2-4 false hits at p < 0.05: list the survivors
as candidates and say so. Needs coinpat.pkl (coinpat.py)."""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
os.chdir(os.environ.get("ARTITRADE_ANALYSIS_WORK", os.getcwd()))
import pickle, math, statistics, collections
LOSS_PCT = -0.5

def is_loss(r):
    return r['ret'] < LOSS_PCT
R = pickle.load(open('coinpat.pkl', 'rb'))
FE = ['r15m', 'r60m', 'r240m', 'r6h', 'r24h', 'dist_hi24', 'dist_lo24', 'pos24', 'red6', 'volratio', 'range24h', 'vol1m60', 'btc1h', 'btc4h', 'btc24h', 'hour', 'tick_pct', 'stale_h',
      'tgt_pct', 'score', 'ref_body_pct', 'ref_close_location', 'ref_lower_wick_fraction', 'ref_prior5_return_pct', 'ref_range_pct', 'atr10']

def fisher(a, b, c, d):
    """two-sided Fisher exact p for [[a,b],[c,d]]"""
    n = a + b + c + d; r1 = a + b; c1 = a + c
    def pm(x): return math.comb(r1, x) * math.comb(n - r1, c1 - x) / math.comb(n, c1)
    p0 = pm(a); lo = max(0, c1 - (n - r1)); hi = min(r1, c1)
    return min(1.0, sum(pm(x) for x in range(lo, hi + 1) if pm(x) <= p0 + 1e-12))

def groups():
    g = collections.OrderedDict()
    g['기준봉 5분'] = [r for r in R if r['src'] == 'coin_ref' and r['tf'] == '5m']
    g['MA 30·60'] = [r for r in R if r['src'] == 'coin_ma' and r['tf'] in ('30m', '60m')]
    g['마켓트렌드'] = [r for r in R if r['src'] == 'coin_trend']
    g['지금 돌리는 코인 3개 합'] = g['기준봉 5분'] + g['MA 30·60'] + g['마켓트렌드']
    g['(중단) MA 5분'] = [r for r in R if r['src'] == 'coin_ma' and r['tf'] == '5m']
    g['(중단) 기준봉 30·60'] = [r for r in R if r['src'] == 'coin_ref' and r['tf'] in ('30m', '60m')]
    return g

def mine(S, label, FE=FE):
    S = sorted(S, key=lambda r: r['entry_t']); half = len(S) // 2
    base = sum(1 for r in S if is_loss(r)) / len(S)
    hits = []
    for k in FE:
        vals = [r[k] for r in S if r.get(k) is not None and r[k] == r[k]]
        if len(vals) < 20: continue
        vs = sorted(vals)
        cuts = {vs[len(vs) // 2], vs[len(vs) // 3], vs[2 * len(vs) // 3]}
        for cut in sorted(cuts):
            for op in ('>=', '<'):
                A = [r for r in S if r.get(k) is not None and r[k] == r[k] and ((r[k] >= cut) if op == '>=' else (r[k] < cut))]
                B = [r for r in S if r.get(k) is not None and r[k] == r[k] and r not in A]
                if len(A) < 8 or len(B) < 8: continue
                la = sum(1 for r in A if is_loss(r)) / len(A); lb = sum(1 for r in B if is_loss(r)) / len(B)
                if la - lb < 0.25: continue
                p = fisher(sum(1 for r in A if is_loss(r)), sum(1 for r in A if not is_loss(r)), sum(1 for r in B if is_loss(r)), sum(1 for r in B if not is_loss(r)))
                if p >= 0.05: continue
                ok = True
                for H in (S[:half], S[half:]):
                    ha = [r for r in H if r in A]; hb = [r for r in H if r in B]
                    if len(ha) < 3 or len(hb) < 3: ok = False; break
                    if sum(1 for r in ha if is_loss(r)) / len(ha) <= sum(1 for r in hb if is_loss(r)) / len(hb): ok = False; break
                hits.append((p, k, op, cut, len(A), la, statistics.mean(r['ret'] for r in A), len(B), lb, statistics.mean(r['ret'] for r in B), ok))
    hits.sort()
    print('%s n=%d 전체 손실 비율 %.0f%%' % (label, len(S), 100 * base))
    seen = set()
    for p, k, op, cut, na, la, ma, nb, lb, mb, ok in hits:
        if k in seen: continue
        seen.add(k)
        print('   %-22s %s %8.3f : 해당 n=%2d 손실 %3.0f%% 평균 %+5.2f%% | 나머지 n=%2d 손실 %3.0f%% 평균 %+5.2f%% | p=%.3f 전·후반 %s' % (k, op, cut, na, 100 * la, ma, nb, 100 * lb, mb, p, '일치' if ok else '불일치'))
    if not hits: print('   (조건을 통과한 패턴 없음)')



def stock_at_rows():
    """Stock AT: posfeat.pkl features joined with the realised result of the same position."""
    import load, datetime as dt
    D = 'stock/ARTITRADE_D.sqlite3'
    P = {p['id']: p for p in load.q(D, "select * from positions where status='CLOSED'")}
    out = []
    for f in pickle.load(open('posfeat.pkl', 'rb')):
        p = P.get(f['id'])
        if not p: continue
        e = p['entry_price']; cost = e * p['entry_qty'] + (p['entry_fee'] or 0)
        net = (p['sell_proceeds'] or 0) - (p['sell_costs'] or 0) - cost
        row = dict(f); row['net'] = net; row['ret'] = net / cost * 100
        row['entry_t'] = dt.datetime.strptime(p['entry_ts'][:14], '%Y%m%d%H%M%S').timestamp()
        row['mscore'] = f.get('mscore'); out.append(row)
    return out

def stock_features(S):
    skip = {'id', 'name', 'tf', 'entry_ts', 'e', 'net', 'ret', 'entry_t', 'mae', 'score_pos', 'trend', 'e_vs20', 'e_vs60'}
    return sorted({k for r in S for k, v in r.items() if k not in skip and isinstance(v, (int, float))})

if __name__ == '__main__':
    for label, S in groups().items(): mine(S, label)
    if os.path.exists('posfeat.pkl'):
        S = stock_at_rows(); mine(S, '주식 기준봉(AT)', stock_features(S))
