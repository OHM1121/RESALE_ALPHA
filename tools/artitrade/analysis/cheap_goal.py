exec(open('lim.py').read().split("res=[]")[0])
YR=(("2024-01-01","2025-01-01"),("2025-01-01","2026-01-01"),("2026-01-01","2026-12-01"))
out=[]
for d5,K,t3,liq,lim,(size,maxp),(T1,X,D) in itertools.product((-.10,-.15,-.20),(2,3),(.7,.8,.9),(1e9,3e9),(.02,.04,.06),((.125,8),(.1,10),(.05,20)),((.10,.03,30),(.07,.03,20),(.05,.03,14))):
    kw=dict(d5=d5,K=K,t3=t3,liq=liq,lim=lim,thru=.004,size=size,maxp=maxp,newd=10,rank='d5',T1=T1,X=X,D=D)
    ys=[]
    for lo,hi in YR:
        t,e=cp.run(data,F,seed=2e6,lo=lo,hi=hi,**kw); r=cp.report(t,e,2e6,lo,hi); ys.append((r['net_won'],r['losing_months'],r['max_drop_pct'],r['trades']))
    out.append((kw,ys))
json.dump([(k,y) for k,y in out],open('goal.json','w'),default=float)
best=sorted(out,key=lambda o:-min(y[0] for y in o[1]))[:6]
print("격자",len(out))
for kw,ys in best: print({k:v for k,v in kw.items() if k in('d5','K','t3','liq','lim','size','maxp','T1','D')},ys)
print("연 1,200,000원 이상을 3개 연도 모두 달성:",sum(all(y[0]>=1.2e6 for y in o[1]) for o in out),"| 2024만:",sum(o[1][0][0]>=1.2e6 for o in out),"2025만:",sum(o[1][1][0]>=1.2e6 for o in out),"2026만:",sum(o[1][2][0]>=1.2e6 for o in out))
