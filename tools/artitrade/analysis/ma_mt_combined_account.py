import json,sys,numpy as np,pandas as pd,datetime as dt
sys.path.insert(0,'/home/user/resale_alpha/tools/artitrade/analysis')
import mt_stops as ms, mt_features as mf, scenario_study as ss
ents={(e['strategy'],e['market'],e['entry_epoch']):e for e in json.load(open('entries_all.json'))}
cache={}
def ex(strategy,x,params):
    e=ents[(strategy,x['m'],x['t'])]; m=x['m']
    if m not in cache: cache[m]=mf.loadfull('upbit/5m/%s.csv'%m)
    t,O,H,L,C,V=cache[m]; i0=int(np.searchsorted(t,e['entry_epoch'])); frame=e['frame']; hold=ss.HOLD[strategy][frame]; entry=e['entry']
    M={"30m":30,"60m":60,"day":1440}[frame]; nb=50 if strategy=='MA' else {"30m":200,"60m":90,"day":90}[frame]; w=nb*M//5; lb=None
    if i0>=w:
        cand=L[i0-w:i0].min(); lb=cand if cand<=entry else None
    n=i0+int(hold*12)+2
    v=ms.sim3(H[:n].tolist(),L[:n].tolist(),C[:n].tolist(),t[:n].tolist(),i0,entry,frame,strategy,hold,lb,M,*params)
    return int(t[ms.LASTI[0]]),v
atrq=0.0021608554658513303
ma=json.load(open('mafeat.json')); mt=json.load(open('mtfeat2.json'))
def sel(rows,f): return [x for x in rows if f(x)]
MA=sel(ma,lambda x:x['breg']<=-.10255 and x['atr']>=atrq and x['b24']>=0.000278 and x['lbdist']<=0.11643784053213248)
MT=sel(mt,lambda x:x['b24']<=-0.02759 and x['lbdist']>=0.043 and x['volsurge']<=2.4449533851456873)
ev=[]
for x in MA:
    et,v=ex('MA',x,(.15,24,'plus3',.15,1.0)); ev.append((x['t'],et,v,'MA',x['m']))
for x in MT:
    et,v=ex('MT',x,(.15,48,'plus3',1.0,1.0)); ev.append((x['t'],et,v,'MT',x['m']))
ev=[e for e in ev if e[0]>=1704067200]  # 2024-01-01
print("MA",sum(e[3]=='MA' for e in ev),"MT",sum(e[3]=='MT' for e in ev),flush=True)
def run(ev,cap,nodup):
    ev=sorted(ev); openp=[]; net={'MA':0,'MT':0}; n={'MA':0,'MT':0}; yr={}
    for a,b,v,s,m in ev:
        openp=[p for p in openp if p[0]>a]
        if nodup and any(p[1]==m for p in openp): continue
        if cap is not None and len(openp)>=cap: continue
        openp.append((b,m)); net[s]+=200000*v; n[s]+=1
        y=dt.datetime.fromtimestamp(a,dt.timezone.utc).year; yr[y]=yr.get(y,0)+200000*v
    return n,{k:round(v) for k,v in net.items()},round(sum(net.values())),{y:round(v) for y,v in sorted(yr.items())}
print("제한 없음(기존 합산)",run(ev,None,False))
for cap,nd in ((None,True),(10,False),(10,True),(15,True),(20,True)):
    print("동시 보유",cap,"중복 코인 금지" if nd else "중복 허용",run(ev,cap,nd))
# overlap stats
cnt=0
import collections
byc=collections.defaultdict(list)
for a,b,v,s,m in sorted(ev): byc[m].append((a,b,s))
dup=0
for m,l in byc.items():
    for i,(a,b,s) in enumerate(l):
        if any(l[j][1]>a and l[j][0]<a for j in range(i)): dup+=1
print("같은 코인을 이미 들고 있을 때 나온 진입",dup,"/",len(ev))
# max concurrency without limits
pts=sorted([(a,1) for a,b,*_ in ev]+[(b,-1) for a,b,*_ in ev]); cur=mx=0
for t,d in pts: cur+=d; mx=max(mx,cur)
print("제한 없을 때 최대 동시 보유",mx)
