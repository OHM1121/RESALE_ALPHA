head=open('two2.py').read().split("YR={")[0]
exec(head)
sys.argv=['x']
exec(open('stress.py').read().split("def signals(")[0])
import pickle, datetime as dt
YRS={"2024":(day("2024-01-01"),day("2025-01-01")),"2025":(day("2025-01-01"),day("2026-01-01")),"2026":(day("2026-01-01"),last)}
import os
if os.path.exists('panic_streams.pkl'): PAN=pickle.load(open('panic_streams.pkl','rb'))
else:
    PAN={}
    for y,(a,b) in YRS.items():
        st,evs=run("fixed",a,b); ents={e["id"]:e for e in evs if e["type"]=="ENTRY"}; pan=[]
        for e in evs:
            if e["type"]!="EXIT" or e["id"] not in ents: continue
            en=ents[e["id"]]; pan.append((en["day"]*86400,(e["day"]+1)*86400,e["net_pct"]/100.0,'P' if en["side"]=="PANIC" else 'R',en["market"]))
        PAN[y]=pan
    pickle.dump(PAN,open('panic_streams.pkl','wb'))
# daily closes of the filler coins for the 5-day return
DC={m:{r[0]:r[4] for r in rows} for m,rows in data.items()}
def d5_at(m,ts):
    d=int(ts//86400); c=DC.get(m)
    if not c: return None
    a=c.get(d-1); b=c.get(d-6)
    return None if (a is None or b is None) else a/b-1
bt,arr=prep(5); n_bars=len(bt); n=12
below=np.array([regime_below(t) for t in bt],dtype=object)
coins=[m for m in arr if m!="KRW-BTC"]; C={m:arr[m][:,3] for m in arr}
ret={m:np.full(n_bars,np.nan) for m in arr}
for m in arr: ret[m][n:]=C[m][n:]/C[m][:-n]-1
bret=ret["KRW-BTC"]; X=-0.02
base_idx=np.nonzero(bret<=X)[0]
def make(N=3,rank="deep",excl=None,minextra=None,T=0.03,H=24):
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
            cand.append((r if rank=="deep" else -r,m))
        cand.sort()
        for r,m in cand[:N]: sigs.append((i,m))
    tr=sim_trades(sigs,bt,arr,0.0,T,H,None,5)
    return [(a,b,r,'F',m) for a,b,m,r in tr]
def combined(streams,seed=2e6,size=200000,cap=12,res=0,fcap=None):
    ev=sorted(streams,key=lambda e:(e[0],0 if e[3]!='F' else 1)); eq=seed; openp=[]; got=collections.Counter(); skipped=collections.Counter(); pnl=collections.Counter()
    for a,b,r,s,m in ev:
        openp.sort(key=lambda p:p[0])
        while openp and openp[0][0]<=a:
            ex,cost,rr,ss,mm=openp.pop(0); eq+=cost*rr; pnl[ss]+=cost*rr
        nf=sum(1 for p in openp if p[3]=='F')
        if len(openp)>=cap or any(p[4]==m for p in openp) or sum(p[1] for p in openp)+size>eq-(res if s=='F' else 0)+1e-6 or (s=='F' and fcap is not None and nf>=fcap): skipped[s]+=1; continue
        openp.append((b,size,r,s,m)); got[s]+=1
    for ex,cost,rr,ss,mm in sorted(openp,key=lambda p:p[0]): eq+=cost*rr; pnl[ss]+=cost*rr
    return round(eq-seed),dict(got),dict(skipped),{k:round(v) for k,v in pnl.items()}
def report(nm,f,fcap=None):
    out=[]; tot=0; base=0
    for y,(a,b) in YRS.items():
        fy=[x for x in f if dt.datetime.fromtimestamp(x[0],dt.timezone.utc).year==int(y)]
        r0=combined(PAN[y]); r1=combined(PAN[y]+fy,fcap=fcap); tot+=r1[0]-r0[0]; base+=r0[0]
        out.append("%s %+d (F %d, P skip %d)"%(y,r1[0]-r0[0],r1[3].get('F',0),r1[2].get('P',0)))
    print("%-34s total %+d | "%(nm,tot)+" | ".join(out),flush=True)
report("base (deepest 3, no filter)",make())
for ex in (-0.08,-0.10,-0.12,-0.15,-0.20):
    report("exclude coins with 5d<=%.2f"%ex,make(excl=ex))
report("rank shallow first",make(rank="shallow"))
report("rank shallow + exclude -0.15",make(rank="shallow",excl=-0.15))
for fc in (1,2,3):
    report("filler cap %d + exclude -0.12"%fc,make(excl=-0.12),fcap=fc)
for N in (1,2):
    report("N=%d + exclude -0.12"%N,make(N=N,excl=-0.12))
