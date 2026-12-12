exec(open('hold.py').read().split("def go")[0])
import pandas as pd
btcdf=pd.DataFrame(d2['KRW-BTC'],columns=['d','o','h','l','c','v','val']).set_index('d'); bma=btcdf.c.rolling(50).mean(); bup=(btcdf.c>bma)
for m,rows in d2.items():
    df=pd.DataFrame(rows,columns=['d','o','h','l','c','v','val']).set_index('d'); F2[m]['ma50r']=(df.c/df.c.rolling(50).mean()-1).values
    F2[m]['bup']=bup.reindex(df.index).fillna(False).values.astype(float)
kw0=dict(T1=.20,X=.02,D=14,lim=.05,**{k:v for k,v in base.items() if k not in('X','lim')})
def ev(name,extra):
    out=[]
    for lo,hi in (("2021-01-01","2024-01-01"),("2024-01-01","2026-12-01"),("2024-01-01","2025-01-01"),("2025-01-01","2026-01-01"),("2026-01-01","2026-12-01")):
        t,e=cp.run(d2,F2,seed=2e6,lo=lo,hi=hi,extra=extra,**kw0); r=cp.report(t,e,2e6,lo,hi); out.append(r)
    print(name,"| 학습 %.1f%% | 검증 %d원 %.1f%% 손실월 %d 낙폭 %.1f%% 거래 %d 승률 %.1f%% | 연도별 %s"%(out[0]['return_pct'],out[1]['net_won'],out[1]['return_pct'],out[1]['losing_months'],out[1]['max_drop_pct'],out[1]['trades'],out[1]['win_pct'],[o['net_won'] for o in out[2:]]),flush=True)
ev("기준(필터 없음)",None)
ev("코인 50일선 아래",lambda f:f['ma50r']<0)
ev("코인 50일선 위",lambda f:f['ma50r']>=0)
for th in (-.10,-.20,-.30): ev("코인 50일선 대비 %d%% 이하"%(th*100),lambda f,th=th:f['ma50r']<=th)
for th in (-.10,-.20): ev("코인 50일선 대비 %d%% 초과(덜 빠짐)"%(th*100),lambda f,th=th:f['ma50r']>th)
ev("BTC 50일선 위",lambda f:f['bup']==1)
ev("BTC 50일선 아래",lambda f:f['bup']==0)
ev("BTC 50일선 아래 + 코인 50일선 아래",lambda f:(f['bup']==0)&(f['ma50r']<0))
ev("BTC 50일선 위 + 코인 50일선 아래",lambda f:(f['bup']==1)&(f['ma50r']<0))
