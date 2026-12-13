src=open('filler_pre_r35.py').read().split("f=make2()")[0]
exec(src)
import json
S=json.load(open('swap_long_stream2.json')); SH=json.load(open('short_stream.json')); f=make2()
def sim(streams,seed=2e6,frac=.20,cap=5,comp=False,preempt=True):
    """swap_engine Book.enter rule: a 스와핑 entry takes min(20 % of the equity, the cash left) and is skipped only below 5,000원; the 채움 sleeve (fixed size) is skipped when its full size does not fit."""
    ev=sorted(streams,key=lambda e:(e[0],0 if e[3]!='F' else 1)); eq=seed; openp=[]; trades=[]
    def settle(upto):
        nonlocal eq
        openp.sort(key=lambda p:p[0])
        while openp and openp[0][0]<=upto:
            p=openp.pop(0); pnl=p[1]*p[2]; eq+=pnl; trades.append((p[3],p[5],p[0],pnl,p[2]))
    def want(sl): return frac*eq if (comp and sl!='F') else frac*seed
    def cash(): return eq-sum(p[1] for p in openp)
    def room(m,sl):
        sz=want(sl)
        if len(openp)>=cap: return "CAP"
        if any(p[4]==m for p in openp): return "SAME"
        if sl=='F':
            return "CASH" if cash()<sz-1e-6 else None
        return "CASH" if min(sz,cash())<5000 or cash()<sz-1e-6 else None      # yield first while the full size does not fit
    for ev_ in ev:
        a,b,r,s,m=ev_[:5]; settle(a); why=room(m,s)
        if why and s!='F' and preempt:
            while why:
                fs=[p for p in openp if p[3]=='F' and (p[4]==m if why=="SAME" else True)]
                if not fs: break
                v=fs[0] if why=="SAME" else min(fs,key=lambda p:markret(p[4],p[6],a))
                openp.remove(v); rr=markret(v[4],v[6],a); pnl=v[1]*rr; eq+=pnl; trades.append(('F',v[5],a,pnl,rr))
                why=room(m,s)
        if why and s!='F' and why=="CASH" and cash()>=5000 and len(openp)<cap and not any(p[4]==m for p in openp):
            why=None                                                        # no filler left to yield: the app takes what cash is left
        if why: continue
        sz=want(s) if s=='F' else min(want(s),cash())
        openp.append((b,sz,r,s,m,a,(ev_[5] if len(ev_)>5 else None)))
    for p in sorted(openp,key=lambda p:p[0]): pnl=p[1]*p[2]; eq+=pnl; trades.append((p[3],p[5],p[0],pnl,p[2]))
    return trades,eq
KST=dt.timezone(dt.timedelta(hours=9))
def yr(ts): return dt.datetime.fromtimestamp(ts,dt.timezone.utc).year
def build(year):
    fy=[x for x in f if yr(x[0])==year]
    sy=[(a,b,n,'P',m) for m,a,b,k,n in S if yr(a)==year]+[(a,b,n,'S',m) for m,a,b,k,n,fp in SH if yr(a)==year]
    return sy,fy
print("\n연도별 (고정 400,000원 / 복리), 스와핑(롱+숏)만 vs + 채움(양보, 5칸)")
for year in (2024,2025,2026):
    sy,fy=build(year)
    row=[]
    for comp in (False,True):
        t0_,e0=sim(sy,comp=comp); t1_,e1=sim(sy+fy,comp=comp)
        row.append((round(e0-2e6),round(e1-2e6)))
    print(year,"고정",row[0],"복리",row[1],flush=True)
sy,fy=build(2026)
NM={'P':"스와핑 롱",'S':"스와핑 숏",'F':"채움"}
for comp in (False,True):
    for name,streams in (("스와핑(롱+숏)만",sy),("스와핑(롱+숏) + 채움",sy+fy)):
        tr,eq=sim(streams,comp=comp)
        print("\n==",name,"복리" if comp else "고정 400,000원","최종 자산",round(eq),"순손익",round(eq-2e6),flush=True)
        by={}
        for s_,a,b,pnl,r in tr:
            mk=dt.datetime.fromtimestamp(a,KST).strftime('%m')
            by.setdefault(mk,{}).setdefault(s_,[]).append((pnl,r))
        for mk in sorted(by):
            allp=[x for v in by[mk].values() for x in v]
            parts=["%s %d건 %d%% %+d원"%(NM[s_],len(v),100*sum(1 for p,_ in v if p>0)/len(v),sum(p for p,_ in v)) for s_,v in sorted(by[mk].items())]
            print(mk+"월 %d건 승률 %d%% %+d원 (%+.2f%%) | "%(len(allp),100*sum(1 for p,_ in allp if p>0)/len(allp),sum(p for p,_ in allp),100*sum(p for p,_ in allp)/2e6)+" ; ".join(parts))
