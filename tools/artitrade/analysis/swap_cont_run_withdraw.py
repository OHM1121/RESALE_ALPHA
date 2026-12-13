src=open('cont_run.py').read().split("for rsimax in (None,10):")[0]
exec(src.split("# what the rule changes")[0]+src[src.index("def all_streams"):])
def sim_w(streams,seed=2e6,frac=.20,cap=5,withdraw=True,fixed_f=True):
    ev=sorted(streams,key=lambda e:(e[0],0 if e[3]!='F' else 1)); eq=seed; openp=[]; mp={}; pool=0.0; fin=set(); trades=[]; out_total=0.0
    def mk(ts): d=dt.datetime.fromtimestamp(ts,dt.timezone.utc); return d.year*12+d.month
    def settle(upto):
        nonlocal eq
        openp.sort(key=lambda p:p[0])
        while openp and openp[0][0]<=upto:
            p=openp.pop(0); pnl=p[1]*p[2]; eq+=pnl; mp[mk(p[0])]=mp.get(mk(p[0]),0)+pnl; trades.append((p[3],p[5],p[0],pnl,p[2]))
    def finalize(upto_month):
        nonlocal eq,pool,out_total
        for k in sorted(k for k in mp if k<upto_month and k not in fin):
            fin.add(k); v=mp[k]
            if not withdraw: continue
            if v>0: w=0.2*v; eq-=w; pool+=w; out_total+=w
            elif v<0:
                back=min(pool,-v); eq+=back; pool-=back
    def want(sl): return frac*eq if sl!='F' else frac*seed
    def cash(): return eq-sum(p[1] for p in openp)
    def room(m,sl):
        sz=want(sl)
        if len(openp)>=cap: return "CAP"
        if any(p[4]==m for p in openp): return "SAME"
        if sl=='F': return "CASH" if cash()<sz-1e-6 else None
        return "CASH" if min(sz,cash())<5000 or cash()<sz-1e-6 else None
    for ev_ in ev:
        a,b,r,s,m=ev_[:5]; settle(a); finalize(mk(a)); why=room(m,s)
        if why and s!='F':
            while why:
                fs=[p for p in openp if p[3]=='F' and (p[4]==m if why=="SAME" else True)]
                if not fs: break
                v=fs[0] if why=="SAME" else min(fs,key=lambda p:markret(p[4],p[6],a))
                openp.remove(v); rr=markret(v[4],v[6],a); pnl=v[1]*rr; eq+=pnl; mp[mk(a)]=mp.get(mk(a),0)+pnl; trades.append(('F',v[5],a,pnl,rr)); why=room(m,s)
            if why=="CASH" and cash()>=5000 and len(openp)<cap and not any(p[4]==m for p in openp): why=None
        if why: continue
        sz=want(s) if s=='F' else min(want(s),cash())
        openp.append((b,sz,r,s,m,a,(ev_[5] if len(ev_)>5 else None)))
    settle(10**12); finalize(10**9)
    return trades,eq,pool
for rsimax in (None,10):
    sy=all_streams(rsimax)
    for name,streams in (("스와핑만",sy),("스와핑+채움",sy+f)):
        for wd in (True,):
            tr,eq,pool=sim_w(streams,withdraw=wd)
            cv=curve(tr)
            tot=eq+pool
            sw_n=len([t for t in tr if t[0]!='F']); f_n=len([t for t in tr if t[0]=='F'])
            print("롱 RSI 상한",rsimax,name,"월 20%% 인출 반영: 계좌 %d원 + 인출 누계 %d원 = 총 %d원 (순이익 %+d원) | 스와핑 %d건 채움 %d건"%(eq,pool,tot,tot-2e6,sw_n,f_n),flush=True)
