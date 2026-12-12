import sys,json,itertools,numpy as np
sys.path.insert(0,'/home/user/resale_alpha/tools/artitrade/analysis')
import mid_trend as mt, pandas as pd
data=mt.prep(json.load(open('daily_all.json')))
for df in data.values():
    d=df.c.diff(); g=d.clip(lower=0).rolling(14).mean(); l=(-d.clip(upper=0)).rolling(14).mean(); df['rsi']=100-100/(1+g/l); df['d7']=df.c/df.c.shift(7)-1; df['ma100']=df.c.rolling(100).mean()
rows=[]
for d7,rsi,tf,reg,k,D,(size,maxp) in itertools.product((-.10,-.15),(30,40),('ma50','ma100'),(True,False),(2.0,3.0,4.0),(10,20,40),((.125,8),(.2,5))):
    cond=lambda df,d7=d7,rsi=rsi,tf=tf:(df.d7<=d7)&(df.rsi<rsi)&(df.c>df[tf])
    kw=dict(k=k,D=D,size=size,maxp=maxp,regime=reg,cond=cond,rank='val',newd=3)
    a=mt.run(data,lo="2021-01-01",hi="2024-01-01",**kw); b=mt.run(data,**kw)
    rows.append(((d7,rsi,tf,reg,k,D,size,maxp),a,b))
ok=[r for r in rows if r[1]['max_drop_pct']>=-25 and r[1]['trades']>=20]; ok.sort(key=lambda r:-r[1]['return_pct'])
print("격자",len(rows),"학습 충족",len(ok),"검증 양수",sum(r[2]['return_pct']>0 for r in rows))
for r in ok[:5]: print(r[0],"학습",r[1]['return_pct'],r[1]['max_drop_pct'],"검증",r[2]['return_pct'],r[2]['net_won'],r[2]['losing_months'],r[2]['max_drop_pct'],r[2]['trades'],r[2]['avg_days'])
b=sorted(rows,key=lambda r:-r[2]['return_pct'])[:3]
for r in b: print("검증최고",r[0],r[2]['return_pct'],r[2]['losing_months'],r[2]['max_drop_pct'],"학습",r[1]['return_pct'])
