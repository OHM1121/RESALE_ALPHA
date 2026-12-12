head=open('two2.py').read().split("YR={")[0]
exec(head)
sys.argv=['x']
exec(open('stress.py').read().split("base=(5,1")[0])
import datetime as dt
FILLER=dict(tf=5,w=1,x=-0.02,reg="any",ent=0.0,T=0.03,Hh=24,stop=None)
bt_,tr_,net_,taken_=evaluate(FILLER["tf"],FILLER["w"],FILLER["x"],FILLER["reg"],FILLER["ent"],FILLER["T"],FILLER["Hh"],FILLER["stop"])
filler=[(a,b,r,'F',m) for a,b,m,r in tr_]
YRS={"2024":(day("2024-01-01"),day("2025-01-01")),"2025":(day("2025-01-01"),day("2026-01-01")),"2026":(day("2026-01-01"),last)}
def combined(streams,seed=2e6,size=200000,cap=12,res=0):
    ev=sorted(streams,key=lambda e:(e[0],0 if e[3]!='F' else 1)); eq=seed; openp=[]; got=collections.Counter(); skipped=collections.Counter(); pnl=collections.Counter()
    for a,b,r,s,m in ev:
        openp.sort(key=lambda p:p[0])
        while openp and openp[0][0]<=a:
            ex,cost,rr,ss,mm=openp.pop(0); eq+=cost*rr; pnl[ss]+=cost*rr
        if len(openp)>=cap or any(p[4]==m for p in openp) or sum(p[1] for p in openp)+size>eq-(res if s=='F' else 0)+1e-6: skipped[s]+=1; continue
        openp.append((b,size,r,s,m)); got[s]+=1
    for ex,cost,rr,ss,mm in sorted(openp,key=lambda p:p[0]): eq+=cost*rr; pnl[ss]+=cost*rr
    return round(eq-seed),dict(got),dict(skipped),{k:round(v) for k,v in pnl.items()}
for y,(a,b) in YRS.items():
    st,evs=run("fixed",a,b)
    ents={e["id"]:e for e in evs if e["type"]=="ENTRY"}
    pan=[]
    for e in evs:
        if e["type"]!="EXIT" or e["id"] not in ents: continue
        en=ents[e["id"]]; pan.append((en["day"]*86400,(e["day"]+1)*86400,e["net_pct"]/100.0,'P' if en["side"]=="PANIC" else 'R',en["market"]))
    f=[x for x in filler if dt.datetime.fromtimestamp(x[0],dt.timezone.utc).year==int(y)]
    r0=combined(pan); out=["panic-only %d"%r0[0]]
    for res in (0,600000,1000000,1400000):
        r1=combined(pan+f,res=res); out.append("res %d: %d (F %d, P skipped %d)"%(res,r1[0],r1[3].get('F',0),r1[2].get('P',0)))
    print(y," | ".join(out),flush=True)
