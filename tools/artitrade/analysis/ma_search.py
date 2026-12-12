import json,itertools,numpy as np,pandas as pd,datetime as dt
r=json.load(open('mafeat.json')); df=pd.DataFrame([{k:v for k,v in x.items() if k!='res'}|{('r_'+k):v for k,v in x['res'].items()} for x in r])
df['y']=pd.to_datetime(df.t,unit='s').dt.year; df=df[df.y.isin([2024,2025,2026])]
exits=[c for c in df.columns if c.startswith('r_')]
print(len(df),df.groupby('y').size().to_dict())
def yearly(m,col):
    s=df[m]; return [(int((s.y==y).sum()),round(200000*s[s.y==y][col].sum())) for y in (2024,2025,2026)]
print("기준(필터 없음) 연도별 (건수,순손익)")
for c in exits: print(c,yearly(df.index==df.index,c))
feats=['b24','ret1h','dd24','dd72','lbdist','atr','volsurge','breg','ret4h','ret24h']
conds=[]
for f in feats:
    for q in np.nanquantile(df[f],[.2,.4,.6,.8]):
        for side in ('<=','>='): conds.append((f,side,float(q),((df[f]<=q) if side=='<=' else (df[f]>=q)).values))
yv=df.y.values; out=[]
def ev(mask,col,desc):
    x=df[col].values; ys=[(int((mask&(yv==y)).sum()),200000*x[mask&(yv==y)].sum()) for y in (2024,2025,2026)]
    if all(n>=25 for n,_ in ys) and all(v>0 for _,v in ys): out.append((min(v for _,v in ys),sum(v for _,v in ys),desc,col,[(n,round(v)) for n,v in ys],round(100*(x[mask]>0).mean(),1),round(100*x[mask].min(),1)))
for col in exits:
    for a in conds: ev(a[3],col,(a[:3],))
    for i,a in enumerate(conds):
        for b in conds[i+1:]:
            if a[0]!=b[0]: ev(a[3]&b[3],col,(a[:3],b[:3]))
out.sort(key=lambda x:-x[0]); print("3개 연도 모두 순손익 양수(각 연도 25건 이상) 조건 수",len(out))
for o in out[:10]: print(o)
