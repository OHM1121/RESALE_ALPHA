exec(open('intra.py').read())
import random
def signals(tf,w,x,reg,N=3,delay=0):
    bt,arr=prep(tf); n_bars=len(bt); n=max(1,int(w*60/tf))
    below=np.array([regime_below(t) for t in bt],dtype=object); isb=np.array([v is True for v in below]); isa=np.array([v is False for v in below])
    coins=[m for m in arr if m!="KRW-BTC"]; C={m:arr[m][:,3] for m in arr}
    ret={m:np.full(n_bars,np.nan) for m in arr}
    for m in arr: ret[m][n:]=C[m][n:]/C[m][:-n]-1
    bret=ret["KRW-BTC"]; rm=np.ones(n_bars,bool) if reg=="any" else (isb if reg=="below" else isa)
    sigs=[]
    for i in np.nonzero((bret<=x)&rm)[0]:
        if i+2+delay>=n_bars: continue
        cand=sorted((ret[m][i],m) for m in coins if not math.isnan(ret[m][i]) and ret[m][i]<=bret[i])
        for r,m in cand[:N]: sigs.append((i+delay,m))
    return bt,arr,sigs
def evaluate(tf,w,x,reg,ent,T,Hh,stop,delay=0,slip=None,drop_recent=False,N=3):
    global SLIP
    old=SLIP
    if slip is not None: SLIP=slip
    bt,arr,sigs=signals(tf,w,x,reg,N,delay)
    if drop_recent:
        keep={m for m in arr if np.isfinite(arr[m][:,0]).sum()>0.7*len(bt)}
        sigs=[s for s in sigs if s[1] in keep]
    tr=sim_trades(sigs,bt,arr,ent,T,Hh,stop,tf); net,taken=portfolio(tr); SLIP=old
    return bt,tr,net,taken
def line(nm,taken):
    return "%-34s n=%d net=%d | 2024 %s 2025 %s 2026 %s"%(nm,len(taken),round(sum(p for t,p in taken)),stat(taken,t0,Y25),stat(taken,Y25,Y26),stat(taken,Y26,t1+1))
base=(5,1,-0.02,"any",0.0,0.03,24,None)
bt,tr,net,taken=evaluate(*base); print(line("base",taken))
for nm,kw in (("delay +1 bar",dict(delay=1)),("delay +3 bars",dict(delay=3)),("slip 0.3%",dict(slip=0.003)),("slip 0.5%",dict(slip=0.005)),("only coins with data >70%",dict(drop_recent=True)),("N=1 per signal",dict(N=1))):
    print(line(nm,evaluate(*base,**kw)[3]))
print("-- neighbours")
for x in (-0.015,-0.02,-0.025,-0.03):
    for T in (0.02,0.03,0.05):
        for H in (12,24,48):
            print(line("x%s T%s H%s"%(x,T,H),evaluate(5,1,x,"any",0.0,T,H,None)[3]))
# bootstrap by day, top-2 removal
bd=collections.defaultdict(float)
for t,p in taken: bd[int(t//86400)]+=p
days=list(bd); random.seed(3); bs=sorted(sum(bd[random.choice(days)] for _ in days) for _ in range(2000))
ps=sorted((p for t,p in taken),reverse=True)
print("trades",len(taken),"wins",sum(p>0 for p in ps),"avg win",round(np.mean([p for p in ps if p>0])),"avg loss",round(np.mean([p for p in ps if p<=0])),"days",len(days),"boot95",round(bs[50]),round(bs[1950]),"minus top2",round(sum(ps[2:])),"worst",round(ps[-1]))
