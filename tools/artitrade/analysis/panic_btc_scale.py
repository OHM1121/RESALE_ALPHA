import pandas as pd, numpy as np, datetime as dt, itertools
df=pd.read_pickle('panicbtc.pkl')
def ts(d): return int(dt.datetime.fromisoformat(d).replace(tzinfo=dt.timezone.utc).timestamp())
df['a']=df['in'].map(ts); df['b']=df['out'].map(ts)
def sim(sub,multfn,base=.10,cap=10,seed=2e6,maxsize=.30):
    ev=sorted(sub.itertuples(),key=lambda r:(r.a,r.m)); eq=seed; openp=[]; peak=seed; mdd=0; n=0
    for r in ev:
        m=multfn(r)
        if m<=0: continue
        openp.sort()
        while openp and openp[0][0]<=r.a:
            ex,cost,ret,_=openp.pop(0); eq+=cost*ret; peak=max(peak,eq); mdd=min(mdd,eq/peak-1)
        if len(openp)>=cap or any(p[3]==r.m for p in openp): continue
        cst=min(base*m,maxsize)*seed
        if sum(p[1] for p in openp)+cst>eq+1e-6: continue
        openp.append((r.b,cst,r.ret,r.m)); n+=1
    for ex,cost,ret,_ in sorted(openp): eq+=cost*ret; peak=max(peak,eq); mdd=min(mdd,eq/peak-1)
    return round(100*(eq/seed-1),1),round(100*mdd,1),n
def run(name,fn):
    out=[]
    for y in (2022,2024,2025,2026):
        out.append(sim(df[df.y==y],fn))
    print(name,"| 2022",out[0],"| 2024",out[1],"| 2025",out[2],"| 2026",out[3])
run("기준(모든 거래 10%)",lambda r:1.0)
for hi,lo,skip in itertools.product((1.5,2.0,2.5),(0.5,1.0),(None,-.05)):
    def f(r,hi=hi,lo=lo,skip=skip):
        if skip is not None and r.g50>skip: return 0
        if r.g50<=-.25: return hi
        if r.g50>-.10: return lo
        return 1.0
    run("BTC 50일선 대비: ≤-25%%에 x%.1f, >-10%%에 x%.1f, 건너뜀 %s"%(hi,lo,skip),f)
for hi in (1.5,2.0,2.5):
    run("BTC 90일 고점 대비 ≤-40%%에 x%.1f, 그 외 1.0"%hi,lambda r,hi=hi:hi if r.dd90<=-.40 else 1.0)
    run("BTC 90일 고점 대비 ≤-40%%에 x%.1f, -30%%이하 못 미치면 0.5"%hi,lambda r,hi=hi:hi if r.dd90<=-.40 else (1.0 if r.dd90<=-.30 else 0.5))
    run("BTC 7일 -15~-3%%에 x%.1f, 그 외 0.5"%hi,lambda r,hi=hi:hi if -.15<r.r7<=-.03 else 0.5)
