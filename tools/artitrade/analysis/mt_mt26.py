import json,sys,os,numpy as np,pandas as pd,datetime as dt
sys.path.insert(0,'/home/user/resale_alpha/tools/artitrade/analysis')
import mt_stops as ms, mt_features as mf, scenario_study as ss
r=json.load(open('mtfeat2.json')); CUT26=1767225600  # 2026-01-01 UTC
rows=[x for x in r if x['t']>=CUT26]
df=pd.DataFrame([{k:v for k,v in x.items() if k!='res'}|{'r_all48':x['res']['all48']} for x in rows])
core=(df.b24<=-0.02759)&(df.lbdist>=0.043); B=core&(df.dd72<=-0.137)
cache={}; ent={ (e['market'],e['entry_epoch']):e for e in json.load(open('entries_all.json')) if e['strategy']=='MT'}
def exit_time(x):
    e=ent[(x['m'],x['t'])]; m=x['m']
    if m not in cache: cache[m]=mf.loadfull('upbit/5m/%s.csv'%m)
    t,O,H,L,C,V=cache[m]; i0=int(np.searchsorted(t,e['entry_epoch'])); frame=e['frame']; hold=ss.HOLD['MT'][frame]; entry=e['entry']
    M={"30m":30,"60m":60,"day":1440}[frame]; nb={"30m":200,"60m":90,"day":90}[frame]; w=nb*M//5; lb=None
    if i0>=w:
        cand=L[i0-w:i0].min(); lb=cand if cand<=entry else None
    n=i0+int(hold*12)+2
    v=ms.sim3(H[:n].tolist(),L[:n].tolist(),C[:n].tolist(),t[:n].tolist(),i0,entry,frame,'MT',hold,lb,M,.15,48,'plus3',1.0,1.0)
    return int(t[ms.LASTI[0]]),v
def run(mask,label,frames=None,size=.10,seed=2e6,cap=10):
    s=[x for x,mm in zip(rows,mask) if mm and (frames is None or x['frame'] in frames)]
    tr=[]
    for x in s:
        et,v=exit_time(x); tr.append((x['t'],et,v,x['frame'],x['m']))
    tr.sort()
    # fixed
    fx=[v for _,_,v,_,_ in tr]; fixed=200000*sum(fx)
    # compounding (realized equity, size = share of equity at entry, cap open positions)
    eq=seed; openp=[]; events=[]; taken=0; hist=[]
    import heapq
    for (a,b,v,fr,m) in tr:
        openp.sort(key=lambda p:p[0]); 
        while openp and openp[0][0]<=a:
            ex,cost,ret,_=openp.pop(0); eq+=cost*ret; hist.append((ex,eq))
        if len(openp)>=cap or any(p[3]==m for p in openp): continue
        cost=size*eq; openp.append((b,cost,v,m)); taken+=1
    for ex,cost,ret,_ in sorted(openp): eq+=cost*ret; hist.append((ex,eq))
    peak=seed; mdd=0
    for _,e in hist: peak=max(peak,e); mdd=min(mdd,e/peak-1)
    mon={}
    for ex,e in hist: mon[dt.datetime.fromtimestamp(ex,dt.timezone(dt.timedelta(hours=9))).strftime('%m')]=e
    p0=seed; pm=[]
    for k in sorted(mon): pm.append(round(mon[k]-p0)); p0=mon[k]
    w=[v for v in fx if v>0]; l=[v for v in fx if v<=0]
    print(label,"| 2026 전체 거래",len(fx),"승률 %.1f%%"%(100*len(w)/len(fx)),"평균 이득 %.2f%% 평균 손실 %.2f%% 최악 %.1f%%"%(100*np.mean(w),100*np.mean(l),100*min(fx)),"| 고정 200,000원씩 %+d원"%round(fixed),"| 복리(2,000,000원, 건당 10%%, 동시 %d개 한도) 체결 %d건 최종 %d원 %+.1f%% 낙폭 %.1f%%"%(cap,taken,round(eq),100*(eq/seed-1),100*mdd),"월별손익",dict(zip(sorted(mon),pm)))
run(core,"A 둘 다"); run(core,"A 30분봉만",{'30m'}); run(B,"B 둘 다"); run(B,"B 30분봉만",{'30m'})
