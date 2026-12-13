src=open('loss_filter.py').read().split("YEARS=(2024,2025,2026)")[0]
exec(src)
def sim_b(streams,mstop=None,consec=None,seed=2e6,frac=.20,cap=5):
    ev=sorted(streams,key=lambda e:(e[0],0 if e[3]!='F' else 1)); eq=seed; openp=[]; mpnl={}; mstart={}; trades=[]; cl=0
    def settle(upto):
        nonlocal eq,cl
        openp.sort(key=lambda p:p[0])
        while openp and openp[0][0]<=upto:
            p=openp.pop(0); pnl=p[1]*p[2]; eq+=pnl
            mk=dt.datetime.fromtimestamp(p[0],dt.timezone.utc).strftime('%y%m'); mpnl[mk]=mpnl.get(mk,0)+pnl
            if p[3]!='F': cl=cl+1 if pnl<0 else 0
    def want(sl): return frac*eq if sl!='F' else frac*seed
    def cash(): return eq-sum(p[1] for p in openp)
    def room(m,sl):
        sz=want(sl)
        if len(openp)>=cap: return "CAP"
        if any(p[4]==m for p in openp): return "SAME"
        if sl=='F': return "CASH" if cash()<sz-1e-6 else None
        return "CASH" if min(sz,cash())<5000 or cash()<sz-1e-6 else None
    for ev_ in ev:
        a,b,r,s,m=ev_[:5]; settle(a)
        if s!='F':
            mk=dt.datetime.fromtimestamp(a,dt.timezone.utc).strftime('%y%m')
            if mstop is not None and mpnl.get(mk,0)<=-mstop*seed: continue
            if consec is not None and cl>=consec: continue
        why=room(m,s)
        if why and s!='F':
            while why:
                fs=[p for p in openp if p[3]=='F' and (p[4]==m if why=="SAME" else True)]
                if not fs: break
                v=fs[0] if why=="SAME" else min(fs,key=lambda p:markret(p[4],p[6],a))
                openp.remove(v); eq+=v[1]*markret(v[4],v[6],a); why=room(m,s)
            if why=="CASH" and cash()>=5000 and len(openp)<cap and not any(p[4]==m for p in openp): why=None
        if why: continue
        sz=want(s) if s=='F' else min(want(s),cash())
        openp.append((b,sz,r,s,m,a,(ev_[5] if len(ev_)>5 else None)))
    for p in sorted(openp,key=lambda p:p[0]): eq+=p[1]*p[2]
    return eq
def run(rsimax,mstop,consec):
    out=[]
    for year in (2024,2025,2026):
        ls=[x for x in lstream(None,rsimax,None,False) if yr(x[0])==year]
        sy=[(a,b,n,'P',m) for a,b,n,_,m,_r in ls]+[(a,b,n,'S',m) for m,a,b,k,n,fp in SH if yr(a)==year]
        sy.sort(key=lambda x:(x[0],0 if x[3]=='P' else 1)); fy=[x for x in f if yr(x[0])==year]
        out.append((round(sim_b(sy,mstop,consec)-2e6),round(sim_b(sy+fy,mstop,consec)-2e6)))
    return out
base=run(10,None,None); print("기준(RSI<=10)",base,sum(x[1] for x in base))
for mstop in (None,0.03,0.05,0.08,0.12):
    for consec in (None,3,4,6):
        if mstop is None and consec is None: continue
        g=run(10,mstop,consec); print("월 손실 한도",mstop,"연속 손실",consec,g,sum(x[1] for x in g),"기준 대비",sum(x[1] for x in g)-sum(x[1] for x in base),flush=True)
