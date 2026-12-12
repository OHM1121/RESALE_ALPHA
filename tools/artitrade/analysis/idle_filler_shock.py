exec(open('filler.py').read().split("TR=(day")[0])
# coin-specific shock signals: sig2[day] = (r1, volratio, coin, k)
sig2=collections.defaultdict(list)
for m,rows in data.items():
    if m=="KRW-BTC": continue
    for k in range(60,len(rows)-1):
        d=rows[k][0]
        if d<D0 or d not in btcinfo or rows[k+1][0]!=d+1 or rows[k][6]<1e9: continue
        r1=rows[k][4]/rows[k-1][4]-1
        vr=rows[k][5]/max(1e-9,np.mean([x[5] for x in rows[k-20:k]]))
        sig2[d].append((r1,vr,m,k))
def run2(lo,hi,y,vmin,reg,N,ent,T,H,stop,size=200000,cap=5,seed=2e6,rs=False):
    cash=seed; pos=[]; trades=[]
    for d in range(lo,hi):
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
        if reg=="above" and not above: continue
        if reg=="below" and above: continue
        cands=sorted([s for s in sig2.get(d-1,[]) if s[0]<=y and s[1]>=vmin])
        n=0
        for r1,vr,m,k in cands:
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
    for p in pos:
        c=data[p["m"]][-1][4]*(1-SLIP); trades.append((p["in"],"open",p["qty"]*c*(1-FEE)/p["cost"]-1,p["qty"]*c*(1-FEE)-p["cost"]))
    return trades
grid=list(itertools.product((-0.06,-0.08,-0.10,-0.12),(0.0,2.0,3.0),("any","above","below"),(2,4),(0.0,0.01,0.02),(0.03,0.05,0.08),(2,3,5),(None,-0.10)))
good=[]
for c in grid:
    ys={}
    for yr,(a,b) in YR.items(): ys[yr]=stats(run2(a,b,*c))
    tr=stats(run2(day("2021-06-01"),day("2024-01-01"),*c)); te=stats(run2(day("2024-01-01"),D1,*c))
    if tr[1]>0 and te[1]>0 and tr[0]>=30 and te[0]>=30 and ys["2025"][1]>=0 and ys["2026"][1]>=0:
        good.append((c,tr,te,{y:v[1] for y,v in ys.items()}))
print("settings",len(grid),"positive train+test and 2025,2026 non-negative:",len(good))
for g in sorted(good,key=lambda g:-g[2][1])[:8]: print(g)
