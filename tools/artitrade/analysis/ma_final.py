exec(open('masearch.py').read().split("feats=[")[0])
import random
atrq=0.0021608554658513303
def rep(name,m,col):
    s=df[m.values if hasattr(m,'values') else m]; x=s[col]
    d=s.groupby(pd.to_datetime(s.t,unit='s').dt.date)[col].sum()*200000; ks=list(d.index); random.seed(1); bs=sorted(sum(d[random.choice(ks)] for _ in ks) for _ in range(1500))
    print(name,col,"n",len(s),"승률 {:.1f}% 평균이득 {:.2f}% 평균손실 {:.2f}% 최악 {:.1f}% 건당 {:.3f}%".format(100*(x>0).mean(),100*x[x>0].mean(),100*x[x<=0].mean(),100*x.min(),100*x.mean()))
    print("  연도별(건수,순손익,승률)",[(int((s.y==y).sum()),round(200000*s[s.y==y][col].sum()),round(100*(s[s.y==y][col]>0).mean())) for y in (2024,2025,2026)],"합계",round(200000*x.sum()))
    print("  프레임별",{f:(len(g),round(200000*g[col].sum())) for f,g in s.groupby('frame')},"부트스트랩 95%: {} ~ {} ({}일)".format(round(bs[37]),round(bs[1462]),len(ks)))
    mo=s.groupby(pd.to_datetime(s.t,unit='s').dt.strftime('%Y-%m'))[col].sum()*200000; print("  손실월 {}/{}개월".format(int((mo<0).sum()),len(mo)))
rep("BTC가 50일선보다 13% 이하",df.breg<=-.13,'r_v1')
rep("BTC 50일선 -9% 이하 + 코인 24h 변동성(ATR) 0.216% 이상",(df.breg<=-.09)&(df.atr>=atrq),'r_v1')
rep("BTC 50일선 -9% 이하 + 코인 24h 변동성(ATR) 0.216% 이상 (기존 청산)",(df.breg<=-.09)&(df.atr>=atrq),'r_base')
