import glob, os, sys, math, itertools, collections, datetime as dt, json
import numpy as np, pandas as pd
FEE=0.0005; SLIP=0.001; SIZE=200000; CAP=5
files=sorted(f for f in glob.glob('upbit/5m/*.csv'))
raw={}
for f in files:
    m=os.path.basename(f)[:-4]
    a=np.loadtxt(f,delimiter=',')
    if a.ndim<2 or len(a)<50000: continue
    raw[m]=a
btc=raw["KRW-BTC"]; t0=btc[0,0]; t1=btc[-1,0]
print("coins",len(raw),"from",dt.datetime.utcfromtimestamp(t0),"to",dt.datetime.utcfromtimestamp(t1),flush=True)
def agg(a,tf):
    g=(a[:,0]//(tf*60)).astype(np.int64)
    df=pd.DataFrame({"g":g,"o":a[:,1],"h":a[:,2],"l":a[:,3],"c":a[:,4],"v":a[:,5],"val":a[:,6]})
    r=df.groupby("g").agg(o=("o","first"),h=("h","max"),l=("l","min"),c=("c","last"),v=("v","sum"),val=("val","sum"))
    return r.index.values*(tf*60), r[["o","h","l","c","v","val"]].values
# BTC daily close for the regime
bd=pd.DataFrame({"d":(btc[:,0]//86400).astype(int),"c":btc[:,4]}).groupby("d").c.last()
bma=bd.rolling(50).mean(); breg_below=(bd<bma).to_dict(); 
def regime_below(ts):  # the last COMPLETED day before ts
    d=int(ts//86400)-1
    return breg_below.get(d)
SPLIT=dt.datetime(2025,6,1,tzinfo=dt.timezone.utc).timestamp(); Y25=dt.datetime(2025,1,1,tzinfo=dt.timezone.utc).timestamp(); Y26=dt.datetime(2026,1,1,tzinfo=dt.timezone.utc).timestamp()
def prep(tf):
    bars={m:agg(a,tf) for m,a in raw.items()}
    bt,bv=bars["KRW-BTC"]
    out={}
    for m,(t,v) in bars.items():
        # align to BTC bar times
        pos=np.searchsorted(t,bt); ok=(pos<len(t))&(t[np.minimum(pos,len(t)-1)]==bt)
        arr=np.full((len(bt),6),np.nan); arr[ok]=v[pos[ok]]
        out[m]=arr
    return bt,out
def sim_trades(sigs,bt,arr,ent,T,Hh,stop,tf):
    H=int(Hh*60/tf); res=[]
    for i,m in sigs:                      # signal at close of bar i, entry at bar i+1
        a=arr[m]; j=i+1
        if j+1>=len(bt) or math.isnan(a[j,0]): continue
        o=a[j,0]
        if ent>0:
            lvl=o*(1-ent)
            if not a[j,2]<=lvl*(1-0.001): continue
            e=min(o,lvl)*(1+SLIP)
        else: e=o*(1+SLIP)
        px=None; k_exit=None
        hi=a[j:j+H+1,1]; lo=a[j:j+H+1,2]; cl=a[j:j+H+1,3]
        for q in range(len(hi)):
            if stop is not None and lo[q]<=e*(1+stop): px=e*(1+stop)*(1-SLIP); k_exit=j+q; break
            if q==0 and ent>0: continue                      # a resting limit fills somewhere inside the bar: a target touch in the SAME bar is not counted (order unknown)
            if hi[q]>=e*(1+T): px=e*(1+T)*(1-SLIP); k_exit=j+q; break
        if px is None:
            k_exit=min(j+H,len(bt)-1); c=a[k_exit,3]
            if math.isnan(c): continue
            px=c*(1-SLIP)
        res.append((bt[j],bt[k_exit],m,px*(1-FEE)/(e)*(1-FEE)-1))
    return res
def portfolio(trades):
    ev=sorted(trades); openp=[]; cash=2e6; net=0.0; taken=[]
    for a,b,m,r in ev:
        openp.sort()
        while openp and openp[0][0]<=a:
            x=openp.pop(0); net+=x[1]; 
        if len(openp)>=CAP or any(p[2]==m for p in openp): continue
        openp.append((b,SIZE*r,m,a)); taken.append((a,SIZE*r))
    for x in openp: net+=x[1]
    return net,taken
def stat(taken,lo,hi):
    xs=[p for t,p in taken if lo<=t<hi]; return (len(xs),round(sum(xs)))
