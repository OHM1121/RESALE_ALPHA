import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
WORK = os.environ.get("ARTITRADE_ANALYSIS_WORK", os.getcwd())     # scratch folder for downloaded candles / pickles (never inside the repository)
os.chdir(WORK)
import sys,random,statistics,json
pass
import sim
from sim import *
random.seed(7)
def run(p,c,ts,g,s,H):
    """first of: low<=entry(1-s) | high>=entry(1+g) | time H | original exit (actual)"""
    w=window(p,c,ts,p['entry_t'],min(p['exit_t'],p['entry_t']+H*3600 if H else p['exit_t']))
    e=p['entry']
    for r in w:
        if s and r[3]<=e*(1-s/100): return -s-FEE
        if g and r[2]>=e*(1+g/100): return g-FEE
    if H and p['exit_t']>p['entry_t']+H*3600:
        i=bisect.bisect_right(ts,p['entry_t']+H*3600)-1
        if i>=0: return (c[i][4]/e-1)*100-FEE
    return p['ret']
def boot(d,n=2000):
    m=[]
    for _ in range(n):
        xs=[random.choice(d) for _ in d]; m.append(statistics.mean(xs))
    m.sort(); return m[int(.025*n)],m[int(.975*n)]
def grid(name,fn):
    xs=[p for p in P if fn(p)]
    data=[(p,)+prep(p) for p in xs if prep(p)]
    data.sort(key=lambda d:d[0]['entry_t'])
    base=[p['ret'] for p,_,_ in data]
    print('==',name,'n',len(data),'actual %+.2f'%statistics.mean(base))
    best=[]
    for g in (None,1,1.5,2,3,5):
        for s in (None,1,1.5,2,3,4):
            for H in (None,2,4,12,24):
                if g is None and s is None and H is None: continue
                vals=[run(p,c,ts,g,s,H) for p,c,ts in data]
                diff=[v-b for v,b in zip(vals,base)]
                h=len(vals)//2
                best.append((statistics.mean(vals),g,s,H,statistics.mean(vals[:h]),statistics.mean(vals[h:]),statistics.mean(base[:h]),statistics.mean(base[h:]),boot(diff)))
    best.sort(key=lambda b:-b[0])
    for b in best[:8]:
        print('  EV %+.2f  g=%s s=%s H=%s | 1st half %+.2f (actual %+.2f) 2nd half %+.2f (actual %+.2f) | gain vs actual 95%%CI [%+.2f,%+.2f]'%(b[0],b[1],b[2],b[3],b[4],b[6],b[5],b[7],b[8][0],b[8][1]))
    return best
if __name__=='__main__':
    for name in ('MA 5분','기준봉 5분','기준봉 30분'):
        grid(name,GROUPS[name])
    grid('MA 전체',lambda p:p['src']=='coin_ma')
