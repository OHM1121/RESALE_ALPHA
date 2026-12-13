exec(open('filler_fix.py').read().split("report(\"base")[0])
def sim_trades2(sigs,T=0.03,Hh=24,tf=5):
    H=int(Hh*60/tf); res=[]
    for i,m in sigs:
        a=arr[m]; j=i+1
        if j+1>=len(bt) or math.isnan(a[j,0]): continue
        e=a[j,0]*(1+SLIP); px=None
        hi=a[j:j+H+1,1]
        for q in range(len(hi)):
            if hi[q]>=e*(1+T): px=e*(1+T); k_exit=j+q; break   # R35: the target sell is a resting limit order
        if px is None:
            k_exit=min(j+H,len(bt)-1); c=a[k_exit,3]
            if math.isnan(c): continue
            px=c*(1-SLIP)
        res.append((bt[j],bt[k_exit],m,px*(1-FEE)/e*(1-FEE)-1,e))
    return res
def make2(N=3,excl=None):
    sigs=[]
    for i in base_idx:
        if i+2>=n_bars: continue
        cand=[]
        for m in coins:
            r=ret[m][i]
            if math.isnan(r) or r>bret[i]: continue
            if excl is not None:
                d5=d5_at(m,bt[i]+300)
                if d5 is not None and d5<=excl: continue
            cand.append((r,m))
        cand.sort()
        for r,m in cand[:N]: sigs.append((i,m))
    return [(a,b,r,'F',m,e) for a,b,m,r,e in sim_trades2(sigs)]
def markret(m,e,t):
    k=int(np.searchsorted(bt,t,side='right'))-1
    if k<0: return -0.002
    c=arr[m][k,3]
    if math.isnan(c): return -0.002
    return c*(1-SLIP)*(1-FEE)/e*(1-FEE)-1
def combined2(streams,seed=2e6,size=200000,cap=12,policy="oldest",allow_pre=True):
    ev=sorted(streams,key=lambda e:(e[0],0 if e[3]!='F' else 1)); eq=seed; openp=[]; pnl=collections.Counter(); got=collections.Counter(); skipped=collections.Counter(); pre=0
    def settle(upto):
        nonlocal eq
        openp.sort(key=lambda p:p[0])
        while openp and openp[0][0]<=upto:
            p=openp.pop(0); eq+=p[1]*p[2]; pnl[p[3]]+=p[1]*p[2]
    def room(m):
        if len(openp)>=cap: return "CAP"
        if any(p[4]==m for p in openp): return "SAME"
        if sum(p[1] for p in openp)+size>eq+1e-6: return "CASH"
        return None
    for ev_ in ev:
        a,b,r,s,m=ev_[:5]
        settle(a)
        why=room(m)
        if why and s!='F' and allow_pre:
            while why:
                fs=[p for p in openp if p[3]=='F' and (p[4]==m if why=="SAME" else True)]
                if not fs: break
                if why=="SAME": victim=fs[0]
                elif policy=="oldest": victim=min(fs,key=lambda p:p[5])
                elif policy=="worst": victim=min(fs,key=lambda p:markret(p[4],p[6],a))
                else: victim=max(fs,key=lambda p:markret(p[4],p[6],a))
                openp.remove(victim); rr=markret(victim[4],victim[6],a); eq+=victim[1]*rr; pnl['F']+=victim[1]*rr; pre+=1
                why=room(m)
        if why: skipped[s]+=1; continue
        e_entry=ev_[5] if len(ev_)>5 else None
        openp.append((b,size,r,s,m,a,e_entry)); got[s]+=1
    for p in sorted(openp,key=lambda p:p[0]): eq+=p[1]*p[2]; pnl[p[3]]+=p[1]*p[2]
    return round(eq-seed),dict(got),dict(skipped),{k:round(v) for k,v in pnl.items()},pre
def rep(nm,f,**kw):
    out=[];tot=0
    for y in YRS:
        fy=[x for x in f if dt.datetime.fromtimestamp(x[0],dt.timezone.utc).year==int(y)]
        r0=combined2(PAN[y],allow_pre=False); r1=combined2(PAN[y]+fy,**kw); tot+=r1[0]-r0[0]
        out.append("%s %+d (F %d, P skip %d, preempted %d)"%(y,r1[0]-r0[0],r1[3].get('F',0),r1[2].get('P',0)+r1[2].get('R',0),r1[4]))
    print("%-30s total %+d | "%(nm,tot)+" | ".join(out),flush=True)
f=make2()
rep("no preemption",f,allow_pre=False)
for pol in ("oldest","worst","best"): rep("preempt "+pol,f,policy=pol)
f2=make2(excl=-0.15)
for pol in ("oldest","worst"): rep("preempt %s + excl -0.15"%pol,f2,policy=pol)
f3=make2(N=2)
rep("N=2 preempt worst",f3,policy="worst")
