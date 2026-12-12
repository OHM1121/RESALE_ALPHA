exec(open('plan.py').read().split("def sim3(")[0])
import datetime as dt, collections
def collect(sizes,cap,y,seed=2e6):
    lo,hi=YR3[y]; ev=sorted(e for k in SN for e in SN[k] if lo<=e[0]<hi and sizes.get(k,0)>0)
    eq=seed; openp=[]; taken=[]
    def close(p):
        nonlocal eq
        ex,cost,ret,m,s,a=p; eq+=cost*ret; taken.append((a,ex,s,m,cost*ret))
    for e in ev:
        a_,b_,v,s,m=e[:5]; openp.sort(key=lambda p:p[0])
        while openp and openp[0][0]<=a_: close(openp.pop(0))
        if len(openp)>=cap or any(p[3]==m for p in openp): continue
        cst=sizes[s]*seed
        if sum(p[1] for p in openp)+cst>eq+1e-6: continue
        openp.append((b_,cst,v,m,s,a_))
    for p in sorted(openp,key=lambda p:p[0]): close(p)
    return taken
KST=dt.timezone(dt.timedelta(hours=9))
taken=collect(dict(MT=.10,PANIC=.10,REL=.15),12,2026)
by=collections.defaultdict(list)
for a,ex,s,m,p in taken: by[dt.datetime.fromtimestamp(a,KST).strftime('%m')].append((s,p))
cum=2e6; print("마켓패닉 2026 (진입 월 기준)")
for k in sorted(by):
    v=by[k]; n=len(v); w=sum(p>0 for _,p in v); pnl=sum(p for _,p in v); cum+=pnl
    per={s:(sum(1 for x,_ in v if x==s),round(sum(p for x,p in v if x==s))) for s in ('MT','PANIC','REL')}
    print(k,n,"승률 %.0f%%"%(100*w/n),round(pnl),round(cum),per)
tot=sum(p for *_,p in taken); print("합계",len(taken),"승률 %.1f%%"%(100*sum(p>0 for *_,p in taken)/len(taken)),round(tot))
# coin MA as built (30m/60m gate, implemented exit), entry month, 200,000원 per entry
import json, pandas as pd
r=json.load(open('magate.json')); df=pd.DataFrame([{k:v for k,v in x.items() if k!='res'}|{'impl':x['res']['impl']} for x in r])
m=(df.breg<=-0.10255)&(df.b24h>=0.0)&(df.rng24h>=0.00814)&(df.lbdist<=0.15)&(df.frame.isin(['30m','60m']))
d=df[m].copy(); d['dt']=pd.to_datetime(d.t,unit='s',utc=True).dt.tz_convert('Asia/Seoul'); d=d[d.dt>='2026-01-01']; d['mo']=d.dt.dt.strftime('%m')
print("코인 MA(1.5.8 게이트, 건당 200,000원, 진입 월 기준)")
for k,g in d.groupby('mo'): print(k,len(g),"승률 %.0f%%"%(100*(g.impl>0).mean()),round(200000*g.impl.sum()))
print("합계",len(d),"승률 %.1f%%"%(100*(d.impl>0).mean()),round(200000*d.impl.sum()))
