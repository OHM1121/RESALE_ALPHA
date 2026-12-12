exec(open('masearch.py').read().split("feats=[")[0])
import random
atrq=0.0021608554658513303
m3=((df.breg<=-.09)&(df.atr>=atrq)&(df.b24>=0.000278))
def rep(name,m,col):
    s=df[m.values]; x=s[col]; d=s.groupby(pd.to_datetime(s.t,unit='s').dt.date)[col].sum()*200000; ks=list(d.index); random.seed(1); bs=sorted(sum(d[random.choice(ks)] for _ in ks) for _ in range(1500))
    print(name,col,"n",len(s),"승률 {:.1f}% 평균이득 {:.2f}% 평균손실 {:.2f}% 최악 {:.1f}% 건당 {:.3f}% 합계 {}".format(100*(x>0).mean(),100*x[x>0].mean(),100*x[x<=0].mean(),100*x.min(),100*x.mean(),round(200000*x.sum())))
    print("  연도별(건수,승률,순손익)",[(int((s.y==y).sum()),round(100*(s[s.y==y][col]>0).mean()),round(200000*s[s.y==y][col].sum())) for y in (2024,2025,2026)],"프레임",{f:(len(g),round(200000*g[col].sum())) for f,g in s.groupby('frame')})
    mo=s.groupby(pd.to_datetime(s.t,unit='s').dt.strftime('%Y-%m'))[col].sum()*200000
    print("  부트스트랩 95%: {} ~ {} ({}일), 손실월 {}/{}".format(round(bs[37]),round(bs[1462]),len(ks),int((mo<0).sum()),len(mo)))
for col in ('r_v1','r_all96'): rep("BTC50일선-9%↓ + ATR≥0.216% + BTC24h≥0%",m3,col)
# threshold plateau
for th in (-0.01,0.0,0.005,0.01,0.015):
    m=((df.breg<=-.09)&(df.atr>=atrq)&(df.b24>=th)); print("BTC24h>=%.1f%%"%(th*100),[ (int((m&(df.y==y)).sum()),round(200000*df[m&(df.y==y)]['r_v1'].sum())) for y in (2024,2025,2026)],"all96",[round(200000*df[m&(df.y==y)]['r_all96'].sum()) for y in (2024,2025,2026)])
