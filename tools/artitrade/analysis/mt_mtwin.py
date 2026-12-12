import json,numpy as np,pandas as pd
r=json.load(open('mtfeat2.json')); df=pd.DataFrame([{k:v for k,v in x.items() if k!='res'}|{('r_'+k):v for k,v in x['res'].items()} for x in r]); CUT=1765411200; df['train']=df.t<CUT
exits=[c for c in df.columns if c.startswith('r_')]
core=(df.b24<=-0.02759)&(df.lbdist>=0.043)
def row(m,col):
    s=df[m]; a=s[s.train]; b=s[~s.train]
    return (len(s),round(100*(s[col]>0).mean(),1),round(200000*s[col].sum()),round(200000*a[col].sum()),round(200000*b[col].sum()),round(100*s[col][s[col]<=0].mean(),2),round(100*s[col].min(),1))
print("핵심 조건(354건): 청산별 (건수, 승률%, 순손익, 학습, 검증, 평균손실%, 최악%)")
for c in exits: print(c,row(core,c))
feats=['ret1h','dd24','dd72','ret4h','ret24h','atr','volsurge','breg','lbdist']
res=[]
for c in exits:
    for f in feats:
        for q in np.nanquantile(df[df.train][f],[.2,.35,.5,.65,.8]):
            for side in ('<=','>='):
                m=core&((df[f]<=q) if side=='<=' else (df[f]>=q))
                if m.sum()>=150:
                    t=row(m,c); res.append((c,f,side,round(float(q),4))+t)
base_net=598985
good=[x for x in res if x[5]>=78 and x[6]>=0.9*base_net and x[7]>0 and x[8]>0]
print("승률 78% 이상, 순손익 기준의 90% 이상, 학습·검증 모두 양수:",len(good),"/",len(res))
for x in sorted(good,key=lambda x:-x[5])[:10]: print(x)
print("--- 승률 상위(순손익 양수·검증 양수)")
for x in sorted([x for x in res if x[6]>0 and x[8]>0],key=lambda x:-x[5])[:8]: print(x)
