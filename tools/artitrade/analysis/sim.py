import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
WORK = os.environ.get("ARTITRADE_ANALYSIS_WORK", os.getcwd())     # scratch folder for downloaded candles / pickles (never inside the repository)
os.chdir(WORK)
import sys,json,os,statistics,collections,bisect
pass
import load
P=[p for p in load.all_coin() if not (p['src']=='coin_ma' and len(p['sells'])>20)]
FEE=0.10
def candles(p):
    f='candles/%s_%s.json'%(p['src'],p['id'])
    if not os.path.exists(f): return None
    return json.load(open(f))
def prep(p):
    c=candles(p)
    if not c: return None
    ts=[r[0] for r in c]
    return c,ts
GROUPS={'MA 5분':lambda p:p['src']=='coin_ma' and p['tf']=='5m','MA 30/60분':lambda p:p['src']=='coin_ma' and p['tf']!='5m',
 '기준봉 5분':lambda p:p['src']=='coin_ref' and p['tf']=='5m','기준봉 30분':lambda p:p['src']=='coin_ref' and p['tf']=='30m','기준봉 60분/일':lambda p:p['src']=='coin_ref' and p['tf'] in('60m','day'),
 '마켓트렌드 30분':lambda p:p['src']=='coin_trend' and p['tf']=='30m','마켓트렌드 60분/일':lambda p:p['src']=='coin_trend' and p['tf']!='30m'}
def window(p,c,ts,a,b):
    i=bisect.bisect_left(ts,a); j=bisect.bisect_right(ts,b)
    return c[i:j]
def mfe_mae(p,c,ts):
    w=window(p,c,ts,p['entry_t']-60,p['exit_t'])
    if not w: return None
    hi=max(r[2] for r in w); lo=min(r[3] for r in w)
    return (hi/p['entry']-1)*100,(lo/p['entry']-1)*100
def target_overlay(p,c,ts,g):
    w=window(p,c,ts,p['entry_t'],p['exit_t'])
    for r in w:
        if r[2]>=p['entry']*(1+g/100): return g-FEE,True
    return p['ret'],False
def hold_overlay(p,c,ts,Hh):
    if p['exit_t']<=p['entry_t']+Hh*3600: return p['ret'],False
    i=bisect.bisect_right(ts,p['entry_t']+Hh*3600)-1
    if i<0: return p['ret'],False
    return (c[i][4]/p['entry']-1)*100-FEE,True
def report():
    out={}
    for name,fn in GROUPS.items():
        xs=[p for p in P if fn(p)]
        data=[]
        for p in xs:
            pr=prep(p)
            if pr: data.append((p,)+pr)
        if not data: continue
        res={'n':len(xs),'n_path':len(data),'actual_mean':statistics.mean(p['ret'] for p,_,_ in data),'actual_win':100*sum(1 for p,_,_ in data if p['ret']>0)/len(data)}
        mm=[mfe_mae(p,c,ts) for p,c,ts in data]; mm=[m for m in mm if m]
        mf=sorted(m[0] for m in mm); ma=sorted(m[1] for m in mm)
        pct=lambda a,q:a[min(len(a)-1,int(len(a)*q))]
        res['mfe']=[round(pct(mf,.25),2),round(pct(mf,.5),2),round(pct(mf,.75),2),round(pct(mf,.9),2)]
        res['mae']=[round(pct(ma,.1),2),round(pct(ma,.25),2),round(pct(ma,.5),2)]
        res['target']={}
        for g in (1,1.5,2,2.5,3,4,5,6,8,10):
            rr=[target_overlay(p,c,ts,g) for p,c,ts in data]
            res['target'][g]=(round(statistics.mean(r for r,_ in rr),3),round(100*sum(1 for _,h in rr if h)/len(rr)))
        res['hold']={}
        for H in (1,2,4,8,12,24,48,80):
            rr=[hold_overlay(p,c,ts,H) for p,c,ts in data]
            res['hold'][H]=(round(statistics.mean(r for r,_ in rr),3),round(100*sum(1 for _,h in rr if h)/len(rr)))
        out[name]=res
    return out
if __name__=='__main__':
    r=report()
    json.dump(r,open('sim_result.json','w'),ensure_ascii=False,indent=1)
    for k,v in r.items():
        print('==',k,'n',v['n'],'path',v['n_path'],'actual mean %.2f%% win %.0f%%'%(v['actual_mean'],v['actual_win']),'MFE q25/50/75/90',v['mfe'],'MAE q10/25/50',v['mae'])
        print('  target g%:',' '.join('%s:%+.2f(%d%%hit)'%(g,a,b) for g,(a,b) in v['target'].items()))
        print('  hold H h :',' '.join('%s:%+.2f(%d%%cut)'%(g,a,b) for g,(a,b) in v['hold'].items()))
