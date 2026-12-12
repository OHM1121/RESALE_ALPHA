import json,numpy as np,pandas as pd,random
def load(path):
    r=json.load(open(path)); d=pd.DataFrame([{k:v for k,v in x.items() if k!='res'}|{('r_'+k):v for k,v in x['res'].items()} for x in r]); d['y']=pd.to_datetime(d.t,unit='s').dt.year; return d[d.y.isin([2024,2025,2026])].reset_index(drop=True)
def boot(s,col):
    d=s.groupby(pd.to_datetime(s.t,unit='s').dt.date)[col].sum()*200000; ks=list(d.index); random.seed(1); bs=sorted(sum(d[random.choice(ks)] for _ in ks) for _ in range(800)); return round(bs[20]),len(ks)
def search(df,core,prev,label,minn=20):
    feats=['b24','ret1h','dd24','dd72','lbdist','volsurge','ret4h','ret24h','hour','atr','breg']; yv=df.y.values
    conds=[]
    for f in feats:
        for q in np.nanquantile(df[core][f],[.15,.3,.45,.6,.75,.9]):
            for side in ('<=','>='): conds.append((f,side,float(q),((df[f]<=q) if side=='<=' else (df[f]>=q)).values))
    out=[]
    for col in [c for c in df.columns if c.startswith('r_')]:
        x=df[col].values
        for a in conds:
            m=core&a[3]; ys=[(int((m&(yv==y)).sum()),200000*x[m&(yv==y)].sum()) for y in (2024,2025,2026)]
            if all(n>=minn for n,_ in ys) and all(v>0 for _,v in ys) and sum(v for _,v in ys)>prev: out.append((sum(v for _,v in ys),a[:3],col,[(n,round(v)) for n,v in ys],int(m.sum()),round(100*(x[m]>0).mean(),1),round(100*x[m].mean(),3),round(100*x[m].min(),1),a[3]))
    out.sort(key=lambda o:-o[0]); print(label,"이전 최고 합계",round(prev),"| 이를 넘는 규칙",len(out))
    for o in out[:6]:
        s=df[core&o[8]]; print([round(o[0])]+list(o[1:8]),"부트스트랩 하한/일수",boot(s,o[2]))
    return out
ma=load('mafeat.json'); atrq=0.0021608554658513303
core=((ma.breg<=-.09)&(ma.atr>=atrq)&(ma.b24>=0.000278)).values
print("MA 현재(3조건) 건수",int(core.sum()))
o1=search(ma,core,1381327,"MA 4번째 조건")
mt=load('mtfeat2.json'); coremt=((mt.b24<=-0.02759)&(mt.lbdist>=0.043)).values
print("MT 핵심 건수",int(coremt.sum()))
o2=search(mt,coremt,837789,"MT 3번째 조건",minn=15)
