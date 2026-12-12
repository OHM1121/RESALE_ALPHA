import json,sys,itertools,numpy as np
sys.path.insert(0,'/home/user/resale_alpha/tools/artitrade/analysis')
import cheap_portfolio as cp, cheap_tune as ct
raw=json.load(open('daily_all.json')); data={m:r for m,r in raw.items() if len(r)>=500}; F={m:ct.features(r) for m,r in data.items()}
for m,rows in data.items(): F[m]['val']=np.array([r[6] for r in rows])
res=[]
for lim,(T1,X),D,(size,maxp),newd,rank in itertools.product((0,.02,.04,.06),((.07,.02),(.08,.03),(.10,.03)),(20,30,45),((.125,8),(.1,10)),(5,10),("d5","f3")):
    kw=dict(lim=lim,T1=T1,X=X,D=D,size=size,maxp=maxp,newd=newd,rank=rank,liq=3e9)
    t,e=cp.run(data,F,lo="2021-01-01",hi="2024-01-01",**kw); a=cp.report(t,e,5e6,"","")
    t2,e2=cp.run(data,F,lo="2024-01-01",hi="2026-12-01",**kw); b=cp.report(t2,e2,5e6,"","")
    res.append((kw,a,b))
ok=[r for r in res if r[1]['max_drop_pct']>=-25 and r[1]['trades']>=20]; ok.sort(key=lambda r:-r[1]['return_pct'])
print("격자",len(res),"학습충족",len(ok),"검증 양수",sum(r[2]['return_pct']>0 for r in res))
for r in ok[:5]: print(r[0],"학습",r[1]['return_pct'],r[1]['max_drop_pct'],"| 검증",r[2]['return_pct'],r[2]['net_won'],"손실월",r[2]['losing_months'],"낙폭",r[2]['max_drop_pct'],"거래",r[2]['trades'])
for r in sorted(res,key=lambda r:-r[2]['return_pct'])[:3]: print("검증최고",r[0],r[2]['return_pct'],r[2]['losing_months'],r[2]['max_drop_pct'],"학습",r[1]['return_pct'])
