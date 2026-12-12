import json,sys,numpy as np
sys.path.insert(0,'/home/user/resale_alpha/tools/artitrade/analysis')
import cheap_wf as w, cheap_tune as ct, cheap_strategy as st
raw=json.load(open('daily_all.json')); data={m:r for m,r in raw.items() if len(r)>=500}
F={m:ct.features(r) for m,r in data.items()}
B=w.breadth(F,data)
for m,rows in data.items(): F[m]['br']=np.array([B.get(r[0],(0,0))[0] if B.get(r[0],(0,0))[1]>=20 else np.nan for r in rows])
def mk(rule):
    return w.__dict__['main'].__code__ and None
def rulefn(t1,t2,t3,t4,t5v,t5r,K,ex):
    def fn(f):
        s=(f['f1']>=t1).astype(int)+(f['f2']<=t2)+(f['f3']<=t3)+(f['f4']<=t4)+((f['f5v']>=t5v)&(f['f5r']<=t5r)); m=s>=K
        if ex=='d5': m=m&(f['d5']<=-.15)
        return m
    return fn
YEARS=[("2021-01-01","2022-01-01"),("2022-01-01","2023-01-01"),("2023-01-01","2024-01-01"),("2024-01-01","2025-01-01"),("2025-01-01","2026-01-01"),("2026-01-01","2027-01-01")]
wide=[(T1,X,S,D) for T1 in (.03,.05,.08,.12) for X in (.03,.05,.08,.12) for S in (None,.10,.15,.25) for D in (None,20,45)]
rules={"A consensus K3+d5":(.98,.65,.6,.1,4.0,30,3,'d5'),"B original K4":(.95,.65,.7,.2,2.5,30,4,'none'),"C K3 none":(.98,.65,.6,.1,4.0,30,3,'none')}
out={}
for name,r in rules.items():
    fn=rulefn(*r); tab={}
    for ex in wide:
        tab[ex]=[ (st.stats(w.sim2(data,F,fn,ex,lo,hi)) or {'n':0,'net_won':0}) for lo,hi in YEARS]
    out[name]=tab
    # fold robust pick: min-year net over prior years with n>=5, tie by sum
    print("==",name)
    for fi in (3,4,5):
        best=None
        for ex,ys in tab.items():
            prior=[y for y in ys[:fi] if y['n']>=5]
            if len(prior)<2: continue
            score=(min(y['net_won'] for y in prior), sum(y['net_won'] for y in prior))
            if best is None or score>best[0]: best=(score,ex)
        ex=best[1]; y=tab[ex][fi]; print(" test",YEARS[fi][0][:4],"pick",ex,"prior min/sum",best[0],"-> test n",y['n'],"net",y['net_won'],"win",y.get('win_pct'),"-top1",y.get('minus_top1'),"open",y.get('open'),"worst",y.get('worst_pct'))
    # exits that are positive in EVERY year with n>=5
    good=[(ex,ys) for ex,ys in tab.items() if all(y['net_won']>0 for y in ys if y['n']>=5) and sum(y['n']>=5 for y in ys)>=4]
    print(" 모든 해 이익인 청산 조합:",len(good),"/",len(wide))
    good.sort(key=lambda x:-sum(y['net_won'] for y in x[1]))
    for ex,ys in good[:5]: print("  ",ex,[ (y['n'],y['net_won']) for y in ys])
json.dump({k:{str(e):v for e,v in t.items()} for k,t in out.items()},open('robust2.json','w'),default=float)
