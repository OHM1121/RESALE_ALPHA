import glob,sys,numpy as np,pandas as pd,json
D='/tmp/claude-0/s/653224966286/scratchpad/upbit/5m/'
COST=0.002   # round trip: fee 0.1 % + slippage 0.1 %
TR=(pd.Timestamp('2023-12-01',tz='UTC'),pd.Timestamp('2024-12-01',tz='UTC')); TE=(pd.Timestamp('2024-12-01',tz='UTC'),pd.Timestamp('2026-12-01',tz='UTC'))
def load():
    out={}
    for f in sorted(glob.glob(D+'KRW-*.csv')):
        m=f.split('/')[-1][:-4]
        if m in('KRW-USDT',): continue
        df=pd.read_csv(f,header=None,names=['t','o','h','l','c','v','val']); df['t']=pd.to_datetime(df['t'],unit='s',utc=True); df=df.set_index('t')
        h=df.resample('1h').agg({'o':'first','h':'max','l':'min','c':'last','v':'sum','val':'sum'}).dropna(subset=['o'])
        out[m]=h
    return out
H=load(); print("coins",len(H),flush=True)
btc=H['KRW-BTC']
def events(fam,params,hold):
    rows=[]
    for m,h in H.items():
        if len(h)<500: continue
        c=h['c'];o=h['o'];hi=h['h'];v=h['val']
        if fam=='breakout':
            n,vk=params; sig=(c>hi.shift(1).rolling(n).max())&(v>vk*v.shift(1).rolling(n).mean())&(c>o)
        elif fam=='mom':
            n,thr=params; sig=(c/c.shift(n)-1>thr)&(v>2*v.shift(1).rolling(24).mean())
        elif fam=='tod':   # buy at a given UTC hour
            sig=pd.Series(h.index.hour==params[0],index=h.index)
        elif fam=='trendpull': # strong uptrend, shallow 3-bar dip then resume: close>EMA48 and ret48>5% and last bar green after 2 red
            n,thr=params; sig=(c/c.shift(n)-1>thr)&(c>c.ewm(span=48).mean())&(c>o)&(c.shift(1)<o.shift(1))&(c.shift(2)<o.shift(2))
        elif fam=='squeeze': # range compression then expansion
            n,k=params; rng=(hi.rolling(n).max()-h['l'].rolling(n).min())/c; sig=(rng.shift(1)<rng.rolling(200).quantile(.2).shift(1))&(c>hi.shift(1).rolling(n).max())
        else: continue
        sig=sig.fillna(False).values; idx=np.nonzero(sig)[0]; idx=idx[(idx+1+hold)<len(h)]
        oo=o.values; cc=c.values
        for i in idx: rows.append((h.index[i],m,cc[i+1+hold]/oo[i+1]-1-COST))
    return pd.DataFrame(rows,columns=['t','m','r'])
def stat(df,per):
    d=df[(df.t>=per[0])&(df.t<per[1])]
    if len(d)<30: return None
    day=d.groupby(d.t.dt.date).r.mean()
    return len(d),round(100*d.r.mean(),3),round(float(day.mean()/(day.std()/np.sqrt(len(day)))) if len(day)>2 else 0,2),round(100*(d.r>0).mean(),1)
res=[]
cfg=[('breakout',(24,3),),('breakout',(24,5),),('breakout',(48,3),),('breakout',(72,4),),('mom',(24,.05),),('mom',(24,.08),),('mom',(6,.04),),('trendpull',(48,.05),),('trendpull',(24,.04),),('squeeze',(24,0),),('squeeze',(48,0),)]
for fam,params in cfg:
    for hold in (3,6,12,24,48):
        e=events(fam,params,hold); a=stat(e,TR); b=stat(e,TE)
        res.append((fam,params,hold,a,b)); print(fam,params,hold,"train",a,"test",b,flush=True)
for hr in range(0,24,3):
    for hold in (3,6,12):
        e=events('tod',(hr,),hold); print('tod UTC',hr,hold,"train",stat(e,TR),"test",stat(e,TE),flush=True)
