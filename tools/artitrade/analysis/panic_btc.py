exec(open('hold.py').read().split("def go")[0])
import datetime as dt, itertools
bt=pd.DataFrame(d2['KRW-BTC'],columns=['d','o','h','l','c','v','val']).set_index('d')
bt['ma50']=bt.c.rolling(50).mean(); bt['ma200']=bt.c.rolling(200).mean()
bt['g50']=bt.c/bt.ma50-1; bt['g200']=bt.c/bt.ma200-1; bt['r7']=bt.c/bt.c.shift(7)-1; bt['r1']=bt.c/bt.c.shift(1)-1; bt['dd90']=bt.c/bt.h.rolling(90).max()-1; bt['r30']=bt.c/bt.c.shift(30)-1
kw=dict(d5=-.20,K=3,t3=.7,liq=1e9,lim=.05,thru=.004,newd=80,rank='d5',T1=.20,X=.02,D=14)
t,e=cp.run(d2,F2,seed=2e6,size=.01,maxp=80,lo="2021-01-01",hi="2027-01-01",**kw)
tr=[x for x in t if x['why']!='open']
rows=[]
for x in tr:
    d=(dt.date.fromisoformat(x['in'])-dt.timedelta(days=1)).isoformat()
    if d in bt.index: rows.append({**x,'d':d,**{k:float(bt.loc[d,k]) for k in ('g50','g200','r7','r1','dd90','r30')}})
df=pd.DataFrame(rows).dropna(); df['y']=df['in'].str[:4].astype(int); df['train']=df.y<=2023
print("패닉 전체 거래",len(df),"연도별",df.groupby('y').size().to_dict())
def tab(f,edges):
    df['b']=pd.cut(df[f],edges)
    g=df.groupby(['b'],observed=True).agg(n=('ret','size'),mean=('ret',lambda x:round(100*x.mean(),2)),win=('ret',lambda x:round(100*(x>0).mean())))
    gt=df[df.train].groupby('b',observed=True).agg(ntr=('ret','size'),mtr=('ret',lambda x:round(100*x.mean(),2)))
    ge=df[~df.train].groupby('b',observed=True).agg(nte=('ret','size'),mte=('ret',lambda x:round(100*x.mean(),2)))
    print("==",f); print(g.join(gt).join(ge).to_string())
tab('g50',[-1,-.25,-.15,-.10,-.05,0,.05,1]); tab('g200',[-1,-.4,-.3,-.2,-.1,0,1]); tab('r7',[-1,-.15,-.08,-.03,0,.05,.12,1]); tab('dd90',[-1,-.5,-.4,-.3,-.2,-.1,0.01]); tab('r1',[-1,-.05,-.02,0,.02,.05,1])
df.to_pickle('panicbtc.pkl')
