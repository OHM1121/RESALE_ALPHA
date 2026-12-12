exec(open('mt26.py').read().split("def run(")[0].replace("CUT26=1767225600","CUT26=0"))
import itertools, datetime as dt, collections
sys_path=None
# MT streams (all years): entries passing core / B with exit time (all48)
rows_all=[x for x in r]
dfa=pd.DataFrame([{k:v for k,v in x.items() if k!='res'} for x in rows_all]); core=(dfa.b24<=-0.02759)&(dfa.lbdist>=0.043); Bm=core&(dfa.dd72<=-0.137)
def mt_stream(mask):
    out=[]
    for x,mm in zip(rows_all,mask):
        if not mm: continue
        et,v=exit_time(x); out.append((x['t'],et,v,'MT',x['m']))
    return out
A=mt_stream(core.values); Bs=mt_stream(Bm.values)
print("MT 스트림",len(A),len(Bs),flush=True)
# panic limit + relvalue streams (daily)
exec(open('hold.py').read().split("def go")[0].replace("exec(open('stats3.py')","exec(open('stats3.py')"))
def ts(d): return int(dt.datetime.fromisoformat(d).replace(tzinfo=dt.timezone.utc).timestamp())
tp,_=cp.run(d2,F2,seed=2e6,lo="2024-01-01",hi="2026-12-01",T1=.20,X=.02,D=14,lim=.05,**{k:v for k,v in base.items() if k not in('X','lim')})
P=[(ts(x['in']),ts(x['out']) if x['out']!='open' else ts('2026-12-11'),x['ret'],'PANIC',x['m']) for x in tp if x['why']!='open']
cond=lambda df:(df.z<=-2.0)&(df.c>df.o)&(df.c>df.ma50)
rr,trv,_e=mt.run(data,ret_tr=True,k=99.0,D=30,size=.125,maxp=8,rank='nz',cond=cond,regime=False,newd=5,liq=1e9,slip=.003,lo="2024-01-01",hi="2026-12-01")
R=[(ts(x['in']),ts(x['out']),x['ret'],'REL',x['m']) for x in trv]
print("스트림 크기",len(P),len(R),flush=True)
YR={2024:(ts('2024-01-01'),ts('2025-01-01')),2025:(ts('2025-01-01'),ts('2026-01-01')),2026:(ts('2026-01-01'),ts('2027-01-01'))}
def sim(events,size,cap,seed=2e6):
    ev=sorted(events); eq=seed; openp=[]; peak=seed; mdd=0
    for (a,b,v,s,m) in ev:
        openp.sort()
        while openp and openp[0][0]<=a:
            ex,cost,ret,_=openp.pop(0); eq+=cost*ret; peak=max(peak,eq); mdd=min(mdd,eq/peak-1)
        if len(openp)>=cap or any(p[3]==m for p in openp): continue
        cst=min(size*seed,size*eq)
        if sum(p[1] for p in openp)+cst>eq+1e-6: continue
        openp.append((b,cst,v,m))
    for ex,cost,ret,_ in sorted(openp): eq+=cost*ret; peak=max(peak,eq); mdd=min(mdd,eq/peak-1)
    return eq/seed-1,mdd
streams={'MT-A':A,'MT-B':Bs,'PANIC':P,'REL':R}
combos=[('MT-A',),('MT-B',),('PANIC',),('REL',),('MT-A','PANIC'),('MT-B','PANIC'),('MT-A','REL'),('MT-A','PANIC','REL'),('MT-B','PANIC','REL')]
res=[]
for cb in combos:
    for size,cap in itertools.product((.10,.15,.20,.25,.33,.5),(4,6,8,10,15)):
        ys=[]
        for y,(lo,hi) in YR.items():
            ev=[e for k in cb for e in streams[k] if lo<=e[0]<hi]; ys.append(sim(ev,size,cap))
        res.append((min(y[0] for y in ys),cb,size,cap,[round(100*y[0],1) for y in ys],round(100*min(y[1] for y in ys),1)))
res.sort(key=lambda x:-x[0]); print("최소 연수익 상위")
for x in res[:10]: print(x)
print("3년 모두 50% 이상:",sum(x[0]>=0.5 for x in res),"/",len(res))
