"""0.10.0 research (owner items 5-7): when (KST hour) and under which BTC context did every coin strategy win / lose?
Reuses coinpat.pkl (213 coin positions of the 11-10..11-30 export: pre-entry features, outcome group, return) and pre/btc_h1.json.
python3 -I tools/artitrade/analysis/coinhour.py   (run from the analysis work folder; needs coinpat.pkl from coinpat.py and pre/btc_h1.json from fetchpre.py)"""
import json, pickle, math, random, statistics, datetime as dt, collections, sys
KST = dt.timezone(dt.timedelta(hours=9))
rows = pickle.load(open('coinpat.pkl', 'rb'))
btc = json.load(open('pre/btc_h1.json'))          # [t, o, h, l, c, v] 1h
random.seed(7)

def rsi(closes, n=14):
    if len(closes) < n + 1: return None
    g = [max(0, closes[i] - closes[i-1]) for i in range(1, len(closes))]
    l = [max(0, closes[i-1] - closes[i]) for i in range(1, len(closes))]
    ag, al = sum(g[:n]) / n, sum(l[:n]) / n
    for i in range(n, len(g)):
        ag = (ag * (n-1) + g[i]) / n; al = (al * (n-1) + l[i]) / n
    return 100.0 if al == 0 else 100 - 100 / (1 + ag / al)

def btc_ctx(t):
    h = [x for x in btc if x[0] + 3600 <= t]
    if len(h) < 40: return {}
    cl = [x[4] for x in h]
    r_now = rsi(cl)
    r_hist = [rsi(cl[:i]) for i in range(len(cl) - 12, len(cl) + 1)]
    r_hist = [x for x in r_hist if x is not None]
    return {'btc_rsi': r_now,
            'btc_rsi_min12': min(r_hist) if r_hist else None,
            'btc_dn_rebound': (min(r_hist) <= 30 and r_now is not None and r_now > min(r_hist) + 5) if r_hist and r_now is not None else None,
            'btc_over70': r_now is not None and r_now >= 70}

for r in rows:
    r.update(btc_ctx(r['entry_t']))
    r['bucket'] = ['00-04', '04-08', '08-12', '12-16', '16-20', '20-24'][r['hour'] // 4]
    r['strategy'] = '%s %s' % ({'coin_ma': 'MA', 'coin_ref': '기준봉'}.get(r['src'], r['src']), r['tf'])

def stat(sub):
    n = len(sub)
    if not n: return None
    prof = sum(1 for x in sub if x['net'] > 0)
    w = sum(1 for x in sub if x['grp'] == 'W')
    big = sum(1 for x in sub if x['ret'] <= -3)
    return dict(n=n, profit=100 * prof / n, w=100 * w / n, big=100 * big / n, avg=statistics.mean(x['ret'] for x in sub), net=sum(x['net'] for x in sub))

def perm_p(a, b, f, reps=4000):
    """two-sided permutation p of the difference in mean(f) between groups a and b"""
    if len(a) < 5 or len(b) < 5: return None
    va = [f(x) for x in a]; vb = [f(x) for x in b]
    obs = abs(statistics.mean(va) - statistics.mean(vb)); pool = va + vb; k = len(va); c = 0
    for _ in range(reps):
        random.shuffle(pool)
        if abs(statistics.mean(pool[:k]) - statistics.mean(pool[k:])) >= obs: c += 1
    return (c + 1) / (reps + 1)

def show(title, groups):
    print('\n' + title)
    print('| 구분 | 건수 | 이익으로 끝난 비율 | 1차목표 도달 | -3% 이하 손실 비율 | 평균수익률 | 손익합 |')
    print('|---|---|---|---|---|---|---|')
    for name, sub in groups:
        s = stat(sub)
        if s: print('| %s | %d | %.0f%% | %.0f%% | %.0f%% | %+.2f%% | %+d |' % (name, s['n'], s['profit'], s['w'], s['big'], s['avg'], s['net']))

order = ['00-04', '04-08', '08-12', '12-16', '16-20', '20-24']
print('N coin positions', len(rows), '; strategies', collections.Counter(r['strategy'] for r in rows))
show('A. 전체 코인 전략, 매수 시각(한국시간 4시간대)', [(b, [r for r in rows if r['bucket'] == b]) for b in order])
for st in sorted(set(r['strategy'] for r in rows)):
    sub = [r for r in rows if r['strategy'] == st]
    if len(sub) >= 10: show('B. %s (n=%d)' % (st, len(sub)), [(b, [r for r in sub if r['bucket'] == b]) for b in order])
# best / worst bucket vs rest with permutation p (pooled)
res = []
for b in order:
    a = [r for r in rows if r['bucket'] == b]; o = [r for r in rows if r['bucket'] != b]
    res.append((b, len(a), stat(a)['profit'] if a else None, stat(o)['profit'], perm_p(a, o, lambda x: 1.0 if x['net'] > 0 else 0.0)))
print('\nC. 시간대 vs 나머지 (이익 비율, 순열검정 p; 6개 시간대를 동시에 본 것이므로 p<0.01만 믿을 것)')
for b, n, p1, p2, p in res: print('  %s n=%s profit %s vs %.0f%% p=%s' % (b, n, ('%.0f%%' % p1) if p1 is not None else '-', p2, p))
# first / second half
half = sorted(rows, key=lambda r: r['entry_t']); mid = len(half) // 2
for nm, part in (('앞 절반', half[:mid]), ('뒤 절반', half[mid:])):
    show('D. %s 시간대' % nm, [(b, [r for r in part if r['bucket'] == b]) for b in order])
# BTC context
def sel(f): return [r for r in rows if f(r)]
show('E. 매수 직전 비트코인(1시간봉) 흐름', [
    ('BTC 24시간 하락(<0)', sel(lambda r: r.get('btc24h') is not None and r['btc24h'] < 0)),
    ('BTC 24시간 상승(>=0)', sel(lambda r: r.get('btc24h') is not None and r['btc24h'] >= 0)),
    ('BTC 4시간 하락(<0)', sel(lambda r: r.get('btc4h') is not None and r['btc4h'] < 0)),
    ('BTC 4시간 상승(>=0)', sel(lambda r: r.get('btc4h') is not None and r['btc4h'] >= 0)),
    ('BTC RSI14<=30 찍고 +5 이상 반등(하락 후 재상승)', sel(lambda r: r.get('btc_dn_rebound'))),
    ('위 패턴 아님', sel(lambda r: r.get('btc_dn_rebound') is False)),
    ('BTC RSI14>=70(과매수)', sel(lambda r: r.get('btc_over70'))),
    ('BTC RSI14<70', sel(lambda r: r.get('btc_over70') is False)),
])
ref = [r for r in rows if r['src'] == 'coin_ref' and r.get('ref_prior5_return_pct') is not None]
show('F. 기준봉 전략: 기준봉 직전 5봉 상승률', [('직전5봉 >= +8%', [r for r in ref if r['ref_prior5_return_pct'] >= 8]),
                                           ('+3~+8%', [r for r in ref if 3 <= r['ref_prior5_return_pct'] < 8]),
                                           ('< +3%', [r for r in ref if r['ref_prior5_return_pct'] < 3])])

# G. the owner's hypothesis: BTC fell to RSI14 <= 30 within 12 h and has re-risen (+5): permutation p and chronological halves
pat = [r for r in rows if r.get('btc_dn_rebound')]; rest = [r for r in rows if r.get('btc_dn_rebound') is False]
print('\nG. BTC 하락 후 재상승 패턴 vs 나머지: 이익비율 %.0f%% (n=%d) vs %.0f%% (n=%d), 순열검정 p=%s' % (
    stat(pat)['profit'], len(pat), stat(rest)['profit'], len(rest), perm_p(pat, rest, lambda x: 1.0 if x['net'] > 0 else 0.0)))
for nm, part in (('앞 절반', half[:mid]), ('뒤 절반', half[mid:])):
    a = [r for r in part if r.get('btc_dn_rebound')]; b = [r for r in part if r.get('btc_dn_rebound') is False]
    print('  %s: 패턴 n=%d 이익 %s / 나머지 n=%d 이익 %s' % (nm, len(a), ('%.0f%%' % stat(a)['profit']) if a else '-', len(b), ('%.0f%%' % stat(b)['profit']) if b else '-'))
by_day = collections.Counter(dt.datetime.fromtimestamp(r['entry_t'], KST).strftime('%m-%d') for r in pat)
print('  패턴 매수의 날짜 분포(집중도):', dict(by_day))
for st in sorted(set(r['strategy'] for r in rows)):
    a = [r for r in pat if r['strategy'] == st]; b = [r for r in rest if r['strategy'] == st]
    if len(a) >= 4: print('  %s: 패턴 n=%d 이익 %.0f%% / 나머지 n=%d 이익 %.0f%%' % (st, len(a), stat(a)['profit'], len(b), stat(b)['profit'] if b else float('nan')))
