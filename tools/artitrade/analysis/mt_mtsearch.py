import json,itertools,numpy as np,pandas as pd
r=json.load(open('mtfeat.json')); df=pd.DataFrame([{k:v for k,v in x.items() if k!='res'}|{('r_'+k):v for k,v in x['res'].items()} for x in r])
CUT=1765411200  # 2025-12-11 UTC
df['train']=df.t<CUT; print(len(df),df.train.sum(),(~df.train).sum())
feat=['lbdist','dd24','dd72','ret1h','ret4h','ret24h','atr','volsurge','breg','b24','hour']
def st(x,col): 
    return (len(x),round(200000*x[col].sum()),round(100*(x[col]>0).mean(),1),round(100*x[col].mean(),2),round(100*x[col].min(),1)) if len(x) else (0,0,0,0,0)
for col in ('r_base','r_v1','r_v1s10'):
    print(col,"전체 train",st(df[df.train],col),"test",st(df[~df.train],col))
res=[]
for col in ('r_base','r_v1','r_v1s10'):
    for f in feat:
        qs=np.nanquantile(df[df.train][f],[.1,.2,.3,.4,.5,.6,.7,.8,.9])
        for q in qs:
            for side in ('<=','>='):
                m=(df[f]<=q) if side=='<=' else (df[f]>=q)
                a=df[m&df.train]; b=df[m&~df.train]
                if len(a)>=150 and len(b)>=100: res.append((200000*a[col].sum(),col,f,side,round(q,4),st(a,col),st(b,col)))
res.sort(key=lambda x:-x[0])
print("단일 조건 상위(학습 순손익 기준, 검증 같이)")
for x in res[:12]: print(x[1:],)
good=[x for x in res if x[5][1]>0 and x[6][1]>0]; print("학습·검증 모두 순손익 양수인 단일 조건",len(good))
for x in sorted(good,key=lambda x:-(x[5][1]+x[6][1]))[:10]: print(x[1:])
