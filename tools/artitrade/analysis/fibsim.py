import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
WORK = os.environ.get("ARTITRADE_ANALYSIS_WORK", os.getcwd())     # scratch folder for downloaded candles / pickles (never inside the repository)
os.chdir(WORK)
import sys,json,pickle,statistics,collections,random
pass
rows=pickle.load(open('fib.pkl','rb'))
import load
def stopped(r): return (r['src']=='coin_ma' and r['tf']=='5m') or (r['src']=='coin_ref' and r['tf'] in ('30m','60m'))
FIB=[0,0.236,0.382,0.5,0.618,0.786,1.0]
def path(r):
    return json.load(open('candles/%s_%s.json'%(r['src'],r['id'])))
def run(r,tgt_pct,stop_pct,hours=24):
    e=r['entry_px'];tg=e*(1+tgt_pct/100);sp=e*(1-stop_pct/100)
    c=path(r);t0=r['entry_t'];last=e
    for t,o,h,l,cl,v in c:
        if t<=t0: continue
        if t>t0+hours*3600: break
        if l<=sp and h>=tg: return -stop_pct-0.1        # conservative
        if l<=sp: return -stop_pct-0.1
        if h>=tg: return tgt_pct-0.1
        last=cl
    return (last/e-1)*100-0.1
P={(p['src'],p['id']):p for p in load.all_coin() if not (p['src']=='coin_ma' and len(p['sells'])>20)}
res=collections.defaultdict(list)
for r in rows:
    p=P[(r['src'],r['id'])];r['entry_px']=p['entry']
    if r['risk'] is None or r['reward'] is None: continue
    e=p['entry'];H,L=r['H'],r['L']
    lv=sorted(L+f*(H-L) for f in FIB)
    up=[x for x in lv if x/e-1>=0.01]
    dn=[x for x in lv if 0.01<=1-x/e<=0.08]
    base=run(r,r['reward'],r['risk'])
    out={'기본(계획 목표·손절)':base}
    if up:
        t1=(up[0]/e-1)*100;out['목표만 피보 다음 레벨']=run(r,min(t1,15),r['risk'])
        # target as the level >=1.5% 
    if up and dn:
        t1=(up[0]/e-1)*100;s1=(1-dn[-1]/e)*100
        out['목표·손절 모두 피보']=run(r,min(t1,15),s1)
    if dn: out['손절만 피보 아래 레벨']=run(r,r['reward'],(1-dn[-1]/e)*100)
    # fixed pair for fairness: target 2% stop 3%
    out['고정 +2%/-3%']=run(r,2,3)
    res[('전체',)].append(out)
    res[('남은',)].append(out) if not stopped(r) else None
for k,v in res.items():
    print(k[0],len(v))
    keys=['기본(계획 목표·손절)','목표만 피보 다음 레벨','손절만 피보 아래 레벨','목표·손절 모두 피보','고정 +2%/-3%']
    for kk in keys:
        x=[o[kk] for o in v if kk in o]
        base=[o['기본(계획 목표·손절)'] for o in v if kk in o]
        if x: print('   %-22s n=%3d 건당 평균 %+.2f%% (같은 건의 기본 %+.2f%%) 이긴 %.0f%%'%(kk,len(x),statistics.mean(x),statistics.mean(base),100*sum(1 for y in x if y>0)/len(x)))
