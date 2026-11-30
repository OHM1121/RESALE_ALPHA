"""Coin MarketTrend win rate by period and by volatility group (owner question 2026-11-30: win rate ~85 % before the freshness-rule update, much lower after).
Periods follow the app history: A = entries 11-21..22 (0.2.x), B = 11-24..26 (0.3.x), C = from 11-29 (after 0.6.8 11-28 ~16:00 "one freshness rule" and 0.6.9 11-28 ~23:00
coin MarketTrend entry fix). Needs coinpat.pkl + ms4.pkl (coinpat.py, msexit.py). Prints win rate per period, per ATR10 group, the mix-expected win rate and Fisher p."""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
os.chdir(os.environ.get("ARTITRADE_ANALYSIS_WORK", os.getcwd()))
import pickle, math, statistics, collections, datetime as dt
KST = dt.timezone(dt.timedelta(hours=9))
ATR_CUT = 9.0
PERIODS = [('A 11-21~22', dt.datetime(2026, 11, 23, tzinfo=KST)), ('B 11-24~26', dt.datetime(2026, 11, 28, 16, 0, tzinfo=KST)), ('C 11-29~ (0.6.8 / 0.6.9 이후)', dt.datetime(2099, 1, 1, tzinfo=KST))]

def fisher(a, b, c, d):
    n = a + b + c + d; r1 = a + b; c1 = a + c
    pm = lambda x: math.comb(r1, x) * math.comb(n - r1, c1 - x) / math.comb(n, c1)
    p0 = pm(a)
    return min(1.0, sum(pm(x) for x in range(max(0, c1 - (n - r1)), min(r1, c1) + 1) if pm(x) <= p0 + 1e-12))

def period(r):
    d = dt.datetime.fromtimestamp(r['entry_t'], KST)
    return next(name for name, end in PERIODS if d < end)

if __name__ == '__main__':
    R = [r for r in pickle.load(open('coinpat.pkl', 'rb')) if r['src'] == 'coin_trend']
    win = lambda S: sum(1 for r in S if r['net'] > 0)
    G = collections.defaultdict(list)
    for r in R: G[period(r)].append(r)
    lo = [r for r in R if r['atr10'] is not None and r['atr10'] < ATR_CUT]; hi = [r for r in R if r['atr10'] is not None and r['atr10'] >= ATR_CUT]
    print('ATR10 < %.0f%%: %d건 이김 %d | >= %.0f%%: %d건 이김 %d | Fisher p=%.4f' % (ATR_CUT, len(lo), win(lo), ATR_CUT, len(hi), win(hi), fisher(win(lo), len(lo) - win(lo), win(hi), len(hi) - win(hi))))
    rate_lo, rate_hi = win(lo) / len(lo), win(hi) / len(hi)
    for k in sorted(G):
        S = G[k]; l = [r for r in S if r['atr10'] < ATR_CUT]; h = [r for r in S if r['atr10'] >= ATR_CUT]
        exp = (len(l) * rate_lo + len(h) * rate_hi) / len(S)
        print('%-28s n=%2d 이김 %2d (%3.0f%%) | ATR<9 %2d건 이김 %2d, ATR>=9 %2d건 이김 %2d | ATR 중앙값 %.1f%% | 섞임으로 예상한 승률 %.0f%% | 평균 %+.2f%% 합계 %+.0f원' % (
            k, len(S), win(S), 100 * win(S) / len(S), len(l), win(l), len(h), win(h), statistics.median(r['atr10'] for r in S), 100 * exp, statistics.mean(r['ret'] for r in S), sum(r['net'] for r in S)))
    AB = G['A 11-21~22'] + G['B 11-24~26']; C = G['C 11-29~ (0.6.8 / 0.6.9 이후)']
    print('A+B vs C 승률 Fisher p=%.3f' % fisher(win(AB), len(AB) - win(AB), win(C), len(C) - win(C)))
    for k in sorted(G):
        S = G[k]
        for lab, X in (('ATR<9', [r for r in S if r['atr10'] < ATR_CUT]), ('ATR>=9', [r for r in S if r['atr10'] >= ATR_CUT])):
            if X: print('   %-28s %-7s n=%2d 이김 %2d 평균 %+.2f%%' % (k, lab, len(X), win(X), statistics.mean(r['ret'] for r in X)))
