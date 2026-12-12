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
YR3={2024:YR[2024],2025:YR[2025],2026:YR[2026]}
def sim2(events,sizes,cap,seed=2e6):
    ev=sorted(events); eq=seed; openp=[]; peak=seed; mdd=0
    for e in ev:
        a_,b_,v,s,m=e[:5]; openp.sort()
        while openp and openp[0][0]<=a_:
            ex,cost,ret,_=openp.pop(0); eq+=cost*ret; peak=max(peak,eq); mdd=min(mdd,eq/peak-1)
        if len(openp)>=cap or any(p[3]==m for p in openp): continue
        cst=sizes[s]*seed
        if sum(p[1] for p in openp)+cst>eq+1e-6: continue
        openp.append((b_,cst,v,m))
    for ex,cost,ret,_ in sorted(openp): eq+=cost*ret; peak=max(peak,eq); mdd=min(mdd,eq/peak-1)
    return round(100*(eq/seed-1),1),round(100*mdd,1)

def pstream(d5,K,lim,T1,X,D,liq=1e9):
    t,e=cp.run(d2,F2,seed=2e6,lo="2024-01-01",hi="2026-12-01",d5=d5,K=K,t3=.7,liq=liq,lim=lim,thru=.004,size=.01,maxp=80,newd=80,rank='d5',T1=T1,X=X,D=D)
    return [(ts(x['in']),ts(x['out']) if x['out']!='open' else ts('2026-12-11'),x['ret'],'PANIC',x['m']) for x in t if x['why']!='open']
PV={'p1':pstream(-.20,3,.05,.20,.02,14),'p2':pstream(-.15,3,.04,.15,.03,14),'p3':pstream(-.20,2,.05,.20,.02,14),'p4':pstream(-.10,3,.04,.15,.03,14),'p5':pstream(-.20,3,.05,.20,.02,14,liq=3e9)}
print({k:len(v) for k,v in PV.items()},flush=True)

import datetime as dt, collections
SN={'MT':[(e[0],e[1],e[2],'MT',e[4]) for e in Bs],'PANIC':PV['p5'],'REL':R}
def sim3(sizes,cap,y,extra=0.0,drop_best=False,seed=2e6):
    lo,hi=YR3[y]; ev=sorted(e for k in SN for e in SN[k] if lo<=e[0]<hi and sizes.get(k,0)>0)
    eq=seed; openp=[]; peak=seed; mdd=0; taken=[]; mon={}; maxc=0; util=[]
    def close(p):
        nonlocal eq,peak,mdd
        ex,cost,ret,m,s=p; pnl=cost*(ret-extra); eq+=pnl; peak=max(peak,eq); mdd=min(mdd,eq/peak-1); mon[dt.datetime.fromtimestamp(ex,dt.timezone(dt.timedelta(hours=9))).strftime('%m')]=eq; taken.append((s,pnl))
    for e in ev:
        a_,b_,v,s,m=e[:5]; openp.sort(key=lambda p:p[0])
        while openp and openp[0][0]<=a_: close(openp.pop(0))
        if len(openp)>=cap or any(p[3]==m for p in openp): continue
        cst=sizes[s]*seed
        if sum(p[1] for p in openp)+cst>eq+1e-6: continue
        openp.append((b_,cst,v,m,s)); maxc=max(maxc,len(openp)); util.append(sum(p[1] for p in openp)/eq)
    for p in sorted(openp,key=lambda p:p[0]): close(p)
    pn=[p for _,p in taken]
    if drop_best and pn:
        b=max(pn); eq-=b
    p0=seed; pm={}
    for k in sorted(mon): pm[k]=round(mon[k]-p0); p0=mon[k]
    byS=collections.defaultdict(lambda:[0,0.0])
    for s_,p in taken: byS[s_][0]+=1; byS[s_][1]+=p
    return dict(ret=round(100*(eq/seed-1),1),mdd=round(100*mdd,1),n=len(taken),maxc=maxc,util=round(100*float(np.mean(util)),0) if util else 0,months=pm,streams={k:(v[0],round(v[1])) for k,v in byS.items()},win=round(100*sum(p>0 for p in pn)/max(1,len(pn)),1))
base=dict(MT=.10,PANIC=.10,REL=.15); cap=12
for y in (2024,2025,2026): print(y,sim3(base,cap,y))
print("--- 스트레스: 거래당 비용 0.3%p 추가 / 최고 이익 1건 제외")
for y in (2025,2026): print(y,sim3(base,cap,y,extra=.003)['ret'],sim3(base,cap,y,drop_best=True)['ret'])
print("--- 크기 민감도(2025, 2026 수익률)")
for dm,dp,dr in ((.05,.10,.15),(.15,.10,.15),(.10,.05,.15),(.10,.15,.15),(.10,.10,.10),(.10,.10,.20),(.10,.10,.25)):
    sz=dict(MT=dm,PANIC=dp,REL=dr); print((dm,dp,dr),[sim3(sz,cap,y)['ret'] for y in (2025,2026)],[sim3(sz,cap,y)['mdd'] for y in (2025,2026)])
