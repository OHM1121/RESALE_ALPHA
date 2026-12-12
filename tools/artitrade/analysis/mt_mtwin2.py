exec(open('mtwin.py').read().split("print(\"핵심")[0])
import random
for name,m,col in (("핵심+전량 첫목표 매도·48h",core,'r_all48'),("핵심+72h고점대비<=-13.7%·전량 첫목표·48h",core&(df.dd72<=-0.137),'r_all48')):
    s=df[m].copy(); s['y']=pd.to_datetime(s.t,unit='s').dt.year; x=s[col]
    print(name,"n",len(s),"승률 %.1f%%"%(100*(x>0).mean()),"순손익",round(200000*x.sum()),"평균이득 %.2f%% 평균손실 %.2f%% 최악 %.1f%%"%(100*x[x>0].mean(),100*x[x<=0].mean(),100*x.min()))
    print("   연도별",{int(y):(len(g),round(100*(g[col]>0).mean(),1),round(200000*g[col].sum())) for y,g in s.groupby('y')},"프레임",{f:(len(g),round(200000*g[col].sum())) for f,g in s.groupby('frame')})
    d=s.groupby(pd.to_datetime(s.t,unit='s').dt.date)[col].sum()*200000; ks=list(d.index); random.seed(1); bs=sorted(sum(d[random.choice(ks)] for _ in ks) for _ in range(1500)); print("   부트스트랩 95%%: %d ~ %d, 서로 다른 날 %d"%(bs[37],bs[1462],len(ks)))
