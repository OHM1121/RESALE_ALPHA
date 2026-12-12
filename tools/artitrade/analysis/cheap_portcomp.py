exec(open('lim.py').read().split("res=[]")[0])
kw=dict(T1=.10,X=.03,D=30,size=.125,maxp=8,newd=10,rank='d5',liq=3e9,lim=.04,thru=.004)
for comp in (False,True):
    t,e=cp.run(data,F,seed=200.0,comp=comp,lo="2026-01-01",hi="2026-12-01",**kw)
    r=cp.report(t,e,200.0,"",""); last={}
    for d,v in e: last[d[:7]]=v
    print("복리" if comp else "고정",r['final_equity'],r['return_pct'],r['losing_months'],r['max_drop_pct'],r['trades'],{k:round(v,1) for k,v in last.items()})
