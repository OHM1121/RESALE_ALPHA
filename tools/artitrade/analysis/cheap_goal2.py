exec(open('relv.py').read().split("rows=[]")[0])
import collections, cheap_portfolio as cp, cheap_tune as ct
YR=(("2024-01-01","2025-01-01"),("2025-01-01","2026-01-01"),("2026-01-01","2026-12-01"))
res=[]
for zt,ma,k,D,(size,maxp),reg in itertools.product((-2.0,-2.5),('ma50','ma100'),(99.0,5.0),(14,30),((.25,4),(.33,3),(.5,2),(.125,8)),(True,False)):
    cond=lambda df,zt=zt,ma=ma:(df.z<=zt)&(df.c>df.o)&(df.c>df[ma])
    ys=[]
    for lo,hi in YR:
        r=mt.run(data,seed=2e6,lo=lo,hi=hi,k=k,D=D,size=size,maxp=maxp,rank='nz',cond=cond,regime=reg,newd=5,liq=1e9,slip=.003); ys.append((r['net_won'],r['losing_months'],r['max_drop_pct']))
    res.append(("rel",(zt,ma,k,D,size,maxp,reg),ys))
raw=json.load(open('daily_all.json')); d2={m:r for m,r in raw.items() if len(r)>=500}; F2={m:ct.features(r) for m,r in d2.items()}
for m,rows in d2.items(): F2[m]['val']=np.array([r[6] for r in rows])
for d5,lim,(size,maxp),(T1,D) in itertools.product((-.15,-.20),(.04,.06),((.25,4),(.33,3),(.5,2)),((.10,30),(.07,20))):
    ys=[]
    for lo,hi in YR:
        t,e=cp.run(d2,F2,seed=2e6,lo=lo,hi=hi,d5=d5,K=3,t3=.7,liq=1e9,lim=lim,thru=.004,size=size,maxp=maxp,newd=10,rank='d5',T1=T1,X=.03,D=D); r=cp.report(t,e,2e6,lo,hi); ys.append((r['net_won'],r['losing_months'],r['max_drop_pct']))
    res.append(("cheap",(d5,lim,size,maxp,T1,D),ys))
res.sort(key=lambda r:-min(y[0] for y in r[2]))
print("격자",len(res))
for r in res[:6]: print(r[0],r[1],r[2])
print("3개 연도 모두 1,200,000원 이상:",sum(all(y[0]>=1.2e6 for y in r[2]) for r in res))
for fam in ("rel","cheap"):
    sub=[r for r in res if r[0]==fam]; print(fam,"연도별 최고",[max(r[2][i][0] for r in sub) for i in range(3)])
