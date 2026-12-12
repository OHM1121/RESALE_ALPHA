exec(open('hold.py').read().split("def go")[0])
base2={k:v for k,v in base.items() if k!='X'}
res=[]
for T1,X,D,lim in itertools.product((.12,.15,.18,.20,.25),(.02,.03,.04,.05),(10,12,14,17,21),(.03,.04,.05)):
    kw=dict(T1=T1,X=X,D=D,lim=lim,**{k:v for k,v in base2.items() if k!='lim'})
    t,e=cp.run(d2,F2,seed=2e6,lo="2024-01-01",hi="2026-12-01",**kw); b=cp.report(t,e,2e6,"","")
    ys=[]
    for lo,hi in (("2024-01-01","2025-01-01"),("2025-01-01","2026-01-01"),("2026-01-01","2026-12-01")):
        t2,e2=cp.run(d2,F2,seed=2e6,lo=lo,hi=hi,**kw); ys.append(cp.report(t2,e2,2e6,lo,hi)['net_won'])
    t3,e3=cp.run(d2,F2,seed=2e6,lo="2021-01-01",hi="2024-01-01",**kw); a=cp.report(t3,e3,2e6,"","")
    res.append(((T1,X,D,lim),a['return_pct'],b['net_won'],b['return_pct'],b['losing_months'],b['max_drop_pct'],b['trades'],b['win_pct'],ys))
json.dump(res,open('fine.json','w'),default=float)
ok=[r for r in res if r[5]>=-14.4 and r[4]<=5 and all(y>0 for y in r[8])]; ok.sort(key=lambda r:-r[2])
print("격자",len(res),"조건(낙폭 -14.4% 이내·손실월 5 이하·3년 모두 이익)",len(ok))
for r in ok[:8]: print(r)
base_r=[r for r in res if r[0]==(.15,.03,14,.04)][0]; print("현재",base_r)
# neighbourhood robustness of the top pick
top=ok[0][0]; nb=[r for r in res if abs(r[0][0]-top[0])<=.03 and abs(r[0][1]-top[1])<=.01 and abs(r[0][2]-top[2])<=3 and abs(r[0][3]-top[3])<=.01]
print("최고 주변 평균 순손익",round(sum(r[2] for r in nb)/len(nb)),"주변 최저",min(r[2] for r in nb),"주변 수",len(nb))
