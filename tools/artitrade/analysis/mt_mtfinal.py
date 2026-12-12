exec(open('mtsearch.py').read().split("res=[]")[0])
import datetime as dt, random
for name,m in (("BTC24h<=-2.76% & 손절거리>=4.3%",(df.b24<=-0.02759)&(df.lbdist>=0.043)),("BTC24h<=-2.76% & 72h고점대비<=-13.7%",(df.b24<=-0.02759)&(df.dd72<=-0.137))):
  for col in ('r_v1','r_base'):
    s=df[m].copy(); s['y']=pd.to_datetime(s.t,unit='s').dt.year; tot=200000*s[col].sum()
    print(name,col,"n",len(s),"순손익",round(tot),"승률 %.1f%%"%(100*(s[col]>0).mean()),"평균 %.2f%%"%(100*s[col].mean()),"평균이득 %.2f%% 평균손실 %.2f%% 최악 %.1f%%"%(100*s[s[col]>0][col].mean(),100*s[s[col]<=0][col].mean(),100*s[col].min()))
    print("   연도별",{int(y):(len(g),round(200000*g[col].sum())) for y,g in s.groupby('y')},"프레임별",{f:(len(g),round(200000*g[col].sum())) for f,g in s.groupby('frame')})
    days=s.groupby(pd.to_datetime(s.t,unit='s').dt.date)[col].sum()*200000; ks=list(days.index); random.seed(1); bs=sorted(sum(days[random.choice(ks)] for _ in ks) for _ in range(1500)); print("   일 단위 부트스트랩 95%%: %d ~ %d"%(bs[37],bs[1462]),"서로 다른 날",len(ks))
