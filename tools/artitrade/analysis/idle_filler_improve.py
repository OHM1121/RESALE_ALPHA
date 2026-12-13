src=open('swap_filler_m26b.py').read().split('print("\\n연도별')[0]
exec(src)
import multiprocessing as mp
OPEN=np.array([arr[m][:,0] for m in coins]); HI={m:arr[m][:,1] for m in arr}; LO={m:arr[m][:,2] for m in arr}; OP={m:arr[m][:,0] for m in arr}; CL={m:arr[m][:,3] for m in arr}
btcC=CL["KRW-BTC"]; btcO=OP["KRW-BTC"]
bret3=np.full(n_bars,np.nan); bret3[3:]=btcC[3:]/btcC[:-3]-1
HMAX=48*12
def signals(x,N,floor,conf):
    out=[]
    for i in np.nonzero(bret<=x)[0]:
        if i+2>=n_bars: continue
        if conf=="slow" and not (bret3[i]>=-0.003): continue
        if conf=="green" and not (btcC[i]>=btcO[i]): continue
        cand=[]
        for m in coins:
            r=ret[m][i]
            if math.isnan(r) or r>bret[i]: continue
            if floor is not None and r<floor: continue
            cand.append((r,m))
        cand.sort()
        for r,m in cand[:N]: out.append((i,m))
    return out
TS=(0.02,0.03,0.04,0.05); HS=(12,24,48); STOPS=(None,-0.06)
def streams_for(sigs):
    res={(T,Hh,st):[] for T in TS for Hh in HS for st in STOPS}
    for i,m in sigs:
        j=i+1; o=OP[m][j]
        if math.isnan(o) or j+1>=n_bars: continue
        e=o*(1+SLIP); hmax=min(j+HMAX,n_bars-1)
        hi=HI[m][j:hmax+1]; lo=LO[m][j:hmax+1]
        if np.isnan(hi).any() or np.isnan(lo).any():
            hi=np.nan_to_num(hi,nan=0.0); lo=np.nan_to_num(lo,nan=1e18)
        cmax=np.maximum.accumulate(hi); cmin=np.minimum.accumulate(lo)
        for T in TS:
            tq=int(np.searchsorted(cmax,e*(1+T),side='left'))
            for st in STOPS:
                sq=None
                if st is not None:
                    sq=int(np.searchsorted(-cmin,-(e*(1+st)),side='left'))     # first q with low <= stop
                for Hh in HS:
                    Hn=min(int(Hh*12),len(hi)-1)
                    tqq=tq if tq<=Hn else None; sqq=sq if (sq is not None and sq<=Hn) else None
                    if sqq is not None and (tqq is None or sqq<=tqq): px=e*(1+st)*(1-SLIP); k=j+sqq
                    elif tqq is not None: px=e*(1+T); k=j+tqq
                    else:
                        c=CL[m][j+Hn]
                        if math.isnan(c): continue
                        px=c*(1-SLIP); k=j+Hn
                    res[(T,Hh,st)].append((bt[j],bt[k],px*(1-FEE)/e*(1-FEE)-1,'F',m,e))
    return res
YEARS=(2024,2025,2026)
BASEY={}
for y in YEARS:
    sy=[(a,b,n,'P',m) for m,a,b,k,n in S if yr(a)==y]+[(a,b,n,'S',m) for m,a,b,k,n,fp in SH if yr(a)==y]
    BASEY[y]=(sy,sim(sy)[1]-2e6)
def evaluate(streams):
    g=[]
    for y in YEARS:
        fy=[x for x in streams if yr(x[0])==y]
        sy,e0=BASEY[y]
        g.append(round(sim(sy+fy)[1]-2e6-e0))
    return g
def work(key):
    x,N,floor,conf=key
    sigs=signals(x,N,floor,conf)
    out=[]
    for (T,Hh,st),stm in streams_for(sigs).items():
        out.append(((x,N,floor,conf,T,Hh,st),len(sigs),len(stm),evaluate(stm)))
    return out
if __name__=="__main__":
    keys=[(x,N,fl,cf) for x in (-0.015,-0.02,-0.025,-0.03) for N in (2,3,5) for fl in (None,-0.08) for cf in ("none","slow","green")]
    with mp.Pool(4) as p: res=[r for part in p.imap_unordered(work,keys) for r in part]
    json.dump(res,open('filler_improve.json','w'),default=float)
    base=[r for r in res if r[0]==(-0.02,3,None,"none",0.03,24,None)][0]
    print("기준(이전 최고)",base,"합계",sum(base[3]))
    ok=[r for r in res if all(v>0 for v in r[3])]; ok.sort(key=lambda r:-sum(r[3]))
    print("조합",len(res),"3년 모두 +",len(ok))
    for r in ok[:12]: print(sum(r[3]),r)
