import sys,json,numpy as np,pandas as pd
sys.path.insert(0,'/home/user/resale_alpha/tools/artitrade/analysis')
import mid_trend as mt
data=mt.prep(json.load(open('daily_all.json')),minbars=300)
btc=data['KRW-BTC']; COST=0.004
def feat(m,df):
    c=df.c;o=df.o;v=df.val
    d=c.diff(); g=d.clip(lower=0).rolling(14).mean(); l=(-d.clip(upper=0)).rolling(14).mean(); df['rsi']=100-100/(1+g/l)
    b=btc.c.reindex(df.index); df['b7']=b/b.shift(7)-1; df['c7']=c/c.shift(7)-1
    ratio=c/b; df['z']=(ratio-ratio.rolling(60).mean())/ratio.rolling(60).std()
    df['ma20']=c.rolling(20).mean(); df['ma100']=c.rolling(100).mean(); df['v20']=v.rolling(20).mean(); df['vol30']=c.pct_change().rolling(30).std()
    df['wd']=pd.to_datetime(df.index).dayofweek
    return df
for m,df in data.items(): feat(m,df)
fam={
 'A resilience (BTC -8%/7d, coin beats BTC by 8%, above MA20)':lambda df:(df.b7<=-.08)&(df.c7>=df.b7+.08)&(df.c>df.ma20),
 'B relative z<=-2, green day':lambda df:(df.z<=-2)&(df.c>df.o),
 'B2 relative z<=-2.5, green day, above MA100':lambda df:(df.z<=-2.5)&(df.c>df.o)&(df.c>df.ma100),
 'E volume dry-up pullback (below MA20, vol<50%, above MA100, RSI<45)':lambda df:(df.c<df.ma20)&(df.val<.5*df.v20)&(df.c>df.ma100)&(df.rsi<45),
 'H accumulation day (vol 3x, +4%, above MA50)':lambda df:(df.val>3*df.v20)&(df.c/df.o-1>=.04)&(df.c>df.ma50),
 'L low-vol uptrend (vol30 lowest quintile per coin, above MA50, RSI<50)':lambda df:(df.vol30<df.vol30.rolling(250).quantile(.2))&(df.c>df.ma50)&(df.rsi<50),
}
for wd in range(7): fam['C weekday %d'%wd]=(lambda w:(lambda df:df.wd==w))(wd)
TR=('2021-01-01','2024-01-01'); TE=('2024-01-01','2026-12-01')
def ev(f,hold):
    rows=[]
    for m,df in data.items():
        if m=='KRW-BTC' and False: continue
        s=f(df).fillna(False).values; idx=np.nonzero(s)[0]; idx=idx[idx+1+hold<len(df)]
        o=df.o.values; c=df.c.values; val=df.val.values; ix=df.index
        for i in idx:
            if val[i]>=1e9: rows.append((ix[i],m,c[i+hold]/o[i+1]-1-COST))
    return pd.DataFrame(rows,columns=['d','m','r'])
def st(e,per):
    x=e[(e.d>=per[0])&(e.d<per[1])]
    if len(x)<30: return None
    day=x.groupby('d').r.mean(); return (len(x),round(100*x.r.mean(),2),round(float(day.mean()/(day.std()/np.sqrt(len(day)))) if len(day)>2 else 0,1),round(100*(x.r>0).mean()))
for name,f in fam.items():
    for hold in ((1,) if name.startswith('C') else (3,7,14)):
        e=ev(f,hold); a=st(e,TR); b=st(e,TE); print(name[:60],hold,"train",a,"test",b,flush=True)
