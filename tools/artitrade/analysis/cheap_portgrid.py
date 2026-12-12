import json,sys,itertools,numpy as np
sys.path.insert(0,'/home/user/resale_alpha/tools/artitrade/analysis')
import cheap_portfolio as cp, cheap_tune as ct
raw=json.load(open('daily_all.json')); data={m:r for m,r in raw.items() if len(r)>=500}; F={m:ct.features(r) for m,r in data.items()}
for m,rows in data.items(): F[m]['val']=np.array([r[6] for r in rows])
res=[]
for (size,maxp),newd,rank,(T1,X,D),liq in itertools.product(((.25,4),(.125,8),(.10,10),(.05,20)),(2,5),("f3","d5","val"),((.07,.02,30),(.05,.03,45),(.05,.03,10),(.08,.03,30)),(1e9,3e9)):
    kw=dict(size=size,maxp=maxp,newd=newd,rank=rank,T1=T1,X=X,D=D,liq=liq)
    t,e=cp.run(data,F,lo="2021-01-01",hi="2024-01-01",**kw); a=cp.report(t,e,5e6,"","")
    t2,e2=cp.run(data,F,lo="2024-01-01",hi="2026-12-01",**kw); b=cp.report(t2,e2,5e6,"","")
    res.append((a['return_pct'],a['max_drop_pct'],kw,a,b))
json.dump([(r[2],r[3],r[4]) for r in res],open('portgrid.json','w'),default=float)
ok=[r for r in res if r[1]>=-25 and r[3]['trades']>=30]; ok.sort(key=lambda r:-r[0])
print("격자",len(res),"학습(2021-2023) 조건 충족",len(ok))
for r in ok[:6]: print(r[2],"학습",r[3]['return_pct'],r[3]['max_drop_pct'],"| 검증(2024-01~2026-11)",r[4]['return_pct'],"%",r[4]['net_won'],"원 손실월",r[4]['losing_months'],"낙폭",r[4]['max_drop_pct'],"거래",r[4]['trades'])
pos=[r for r in res if r[4]['return_pct']>0]; print("검증 구간 양수인 조합",len(pos),"/",len(res)); pos.sort(key=lambda r:-r[4]['return_pct'])
for r in pos[:3]: print(r[2],"검증",r[4]['return_pct'],r[4]['losing_months'],r[4]['max_drop_pct'],"학습",r[3]['return_pct'])
