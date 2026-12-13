exec(open('hold.py').read().split("def go")[0])
import inspect, types
src=inspect.getsource(cp.run).replace("e = o_ * (1 + slip)","e = o_ * (1 + (0.0 if lim > 0 else slip))")
assert "0.0 if lim > 0" in src
ns=dict(cp.__dict__); exec(src,ns); run0=ns['run']
base2={k:v for k,v in base.items() if k!='X'}
def ev(fn,T1,X,D,lim,lo="2024-01-01",hi="2026-12-01"):
    kw=dict(T1=T1,X=X,D=D,lim=lim,**{k:v for k,v in base2.items() if k not in('lim','T1','D')})
    t,e=fn(d2,F2,seed=2e6,lo=lo,hi=hi,**kw); b=cp.report(t,e,2e6,"","")
    ys=[]
    for a,z in (("2024-01-01","2025-01-01"),("2025-01-01","2026-01-01"),("2026-01-01","2026-12-01")):
        t2,e2=fn(d2,F2,seed=2e6,lo=a,hi=z,**kw); ys.append(cp.report(t2,e2,2e6,a,z)['net_won'])
    return b['net_won'],b['return_pct'],b['max_drop_pct'],b['losing_months'],b['trades'],b['win_pct'],ys
for name,p in (("이전 최선",(.20,.02,14,.05)),("직전",(.15,.03,14,.04))):
    print(name,p,"지정가에도 슬리피지 0.5%",ev(cp.run,*p)); print(name,p,"지정가 슬리피지 0",ev(run0,*p))
import itertools
res=[]
for T1,X,D,lim in itertools.product((.12,.15,.18,.20,.25),(.02,.03,.04,.05),(10,14,17,21),(.03,.04,.05,.06)):
    r=ev(run0,T1,X,D,lim); res.append(((T1,X,D,lim),)+r)
ok=[r for r in res if r[3]>=-14.4 and r[4]<=5 and all(y>0 for y in r[7])]; ok.sort(key=lambda r:-r[1])
print("격자",len(res),"조건 만족",len(ok))
for r in ok[:5]: print(r)
