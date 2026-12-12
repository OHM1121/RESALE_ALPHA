exec(open('shortbear.py').read().split("res=[]")[0])
import datetime as dt
def ts(d): return int(dt.datetime.fromisoformat(d).replace(tzinfo=dt.timezone.utc).timestamp())
def stream(name,T,S,D,rank='rsi2'):
    ev=[]
    for m,df in data.items():
        idx=np.nonzero(fam(name,df).fillna(False).values)[0]; free=-1
        for i in idx:
            if i<free or i+1+D>=len(df): continue
            r,k=strade(df,i,T,S,D); ev.append((ts(df.index[i+1]),ts(df.index[min(len(df)-1,i+1+k)]),r,'SHORT',m,float(df[rank].iloc[i]))); free=i+1+k
    return ev
YR={2022:('2022-01-01','2023-01-01'),2024:('2024-01-01','2025-01-01'),2025:('2025-01-01','2026-01-01'),2026:('2026-01-01','2027-01-01')}
def sim(events,size,cap,seed=2e6,fixed=True):
    ev=sorted(events,key=lambda e:(e[0],-e[5] if len(e)>5 else 0)); eq=seed; openp=[]; peak=seed; mdd=0; n=0
    for e in ev:
        a,b,v,s,m=e[:5]; openp.sort()
        while openp and openp[0][0]<=a:
            ex,cost,ret,_=openp.pop(0); eq+=cost*ret; peak=max(peak,eq); mdd=min(mdd,eq/peak-1)
        if len(openp)>=cap or any(p[3]==m for p in openp): continue
        cst=size*seed if fixed else size*eq
        if sum(p[1] for p in openp)+cst>eq+1e-6: continue
        openp.append((b,cst,v,m)); n+=1
    for ex,cost,ret,_ in sorted(openp): eq+=cost*ret; peak=max(peak,eq); mdd=min(mdd,eq/peak-1)
    return round(100*(eq/seed-1),1),round(100*mdd,1),n
for name,T,S,D in (('fade',None,.15,20),('fade3',None,.15,20),('fade',None,.15,10),('fade3',None,.15,10)):
    ev=stream(name,T,S,D)
    for size,cap in ((.10,10),(.125,8),(.20,5)):
        out={}
        for y,(lo,hi) in YR.items():
            e=[x for x in ev if ts(lo)<=x[0]<ts(hi)]; out[y]=sim(e,size,cap)
        print(name,D,"크기",size,"동시",cap,out)
