import json, itertools, datetime as dt, collections, math, sys
import numpy as np
raw=json.load(open('daily_all.json'))
def day(s): return int(dt.datetime.strptime(s[:10],"%Y-%m-%d").replace(tzinfo=dt.timezone.utc).timestamp()//86400)
data={m:[(day(r[0]),)+tuple(r[1:]) for r in rows] for m,rows in raw.items() if len(rows)>=300}
idx={m:{r[0]:k for k,r in enumerate(rows)} for m,rows in data.items()}
btc=data["KRW-BTC"]; bidx=idx["KRW-BTC"]
bc=np.array([r[4] for r in btc]); bma50=np.array([np.nan]*49+[bc[i-49:i+1].mean() for i in range(49,len(bc))])
FEE=0.0005; SLIP=0.003
D0,D1=day("2021-06-01"),max(r[0] for r in btc)
YR={"2021":(day("2021-01-01"),day("2022-01-01")),"2022":(day("2022-01-01"),day("2023-01-01")),"2023":(day("2023-01-01"),day("2024-01-01")),"2024":(day("2024-01-01"),day("2025-01-01")),"2025":(day("2025-01-01"),day("2026-01-01")),"2026":(day("2026-01-01"),D1+1)}
# signals[day] = list of (coin_r1, coin, btc_r1, ratio)
sig=collections.defaultdict(list); btcinfo={}
for d in range(D0,D1):
    k=bidx.get(d)
    if k is None or k<51: continue
    btcinfo[d]=(bc[k]/bc[k-1]-1, bc[k]>bma50[k])
for m,rows in data.items():
    if m=="KRW-BTC": continue
    for k in range(60,len(rows)):
        d=rows[k][0]
        if d<D0 or d not in btcinfo or k+1>=len(rows) or rows[k+1][0]!=d+1: continue
        if rows[k][6]<1e9: continue
        r1=rows[k][4]/rows[k-1][4]-1
        sig[d].append((r1,m,k))
def run(lo,hi,x,reg,gap,N,ent,T,H,stop,size=200000,cap=5,seed=2e6):
    cash=seed; pos=[]; trades=[]
    for d in range(lo,hi):
        # exits
        keep=[]
        for p in pos:
            rows=data[p["m"]]; k=idx[p["m"]].get(d)
            if k is None: keep.append(p); continue
            o,h,l,c=rows[k][1:5]; p["days"]+=1; px=None
            if stop is not None and l<=p["e"]*(1+stop): px=min(o,p["e"]*(1+stop))*(1-SLIP)
            elif h>=p["e"]*(1+T): px=p["e"]*(1+T)*(1-SLIP)
            elif p["days"]>=H: px=c*(1-SLIP)
            if px is None: keep.append(p); continue
            g=p["qty"]*px*(1-FEE); cash+=g; trades.append((p["in"],d,g/p["cost"]-1,g-p["cost"]))
        pos=keep
        bi=btcinfo.get(d-1)
        if bi is None: continue
        b1,above=bi
        if b1>x: continue
        if reg=="above" and not above: continue
        if reg=="below" and above: continue
        cands=[s for s in sig.get(d-1,[]) if s[0]<=b1-gap]
        cands.sort()
        n=0
        for r1,m,k in cands:
            if n>=N or len(pos)>=cap: break
            if any(p["m"]==m for p in pos): continue
            rows=data[m]; kk=idx[m].get(d)
            if kk is None: continue
            o,h,l,c=rows[kk][1:5]
            if ent>0:
                lvl=o*(1-ent)
                if l>lvl*(1-0.004): continue
                e=min(o,lvl)*(1+SLIP)
            else: e=o*(1+SLIP)
            if cash<size: break
            cash-=size; pos.append({"m":m,"e":e,"qty":size*(1-FEE)/e,"cost":size,"days":0,"in":d}); n+=1
            # entry-day exit check (stop/target on the entry day)
            if stop is not None and l<=e*(1+stop):
                px=min(o,e*(1+stop))*(1-SLIP) if False else e*(1+stop)*(1-SLIP); p=pos.pop(); cash+=p["qty"]*px*(1-FEE); trades.append((d,d,p["qty"]*px*(1-FEE)/size-1,p["qty"]*px*(1-FEE)-size))
    for p in pos:
        c=data[p["m"]][-1][4]*(1-SLIP); trades.append((p["in"],"open",p["qty"]*c*(1-FEE)/p["cost"]-1,p["qty"]*c*(1-FEE)-p["cost"]))
    return trades
def stats(tr):
    if not tr: return (0,0,0.0,0.0)
    r=np.array([t[2] for t in tr]); pn=sum(t[3] for t in tr)
    t=r.mean()/(r.std(ddof=1)/math.sqrt(len(r))) if len(r)>2 and r.std()>0 else 0
    return (len(tr),round(pn),round(100*r.mean(),2),round(float(t),2))
TR=(day("2021-06-01"),day("2024-01-01")); TE=(day("2024-01-01"),D1)
grid=list(itertools.product((-0.02,-0.03,-0.04),("any","above","below"),(0.0,0.02),(2,4),(0.0,0.01),(0.03,0.05,0.08),(2,3,5),(None,-0.08)))
res=[]
for i,(x,reg,gap,N,ent,T,H,stop) in enumerate(grid):
    a=stats(run(*TR,x,reg,gap,N,ent,T,H,stop)); b=stats(run(*TE,x,reg,gap,N,ent,T,H,stop))
    res.append(((x,reg,gap,N,ent,T,H,stop),a,b))
json.dump(res,open('filler_grid.json','w'))
pos=[r for r in res if r[1][1]>0 and r[2][1]>0 and r[1][0]>=30 and r[2][0]>=30]
print("settings",len(res),"positive in train AND test",len(pos))
for r in sorted(pos,key=lambda r:-r[1][1])[:8]: print("train-best",r)
for r in sorted(pos,key=lambda r:-r[2][1])[:5]: print("test-best",r)
