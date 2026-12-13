src=open('loss_filter.py').read().split("YEARS=(2024,2025,2026)")[0]
exec(src)
import statistics as st
# what the rule changes
L=[x for x in FE if x['kind']=='LONG']; FL=[x for x in FE if x['kind']=='FLUSH']
def desc(v): return "%d건 평균 %+.2f%% 승률 %d%%"%(len(v),100*st.mean(x['net'] for x in v),100*sum(1 for x in v if x['net']>0)/len(v))
print("후보4 롱 신호 전체",desc(L)); print("  RSI(2) ≤10 유지",desc([x for x in L if x['rsi']<=10])); print("  RSI(2) 10~20 제외",desc([x for x in L if x['rsi']>10]))
print("후보6 신호",desc(FL))
for y in ("2024","2025","2026"):
    a=[x for x in L if x['day'][:4]==y]; k=[x for x in a if x['rsi']<=10]
    print(y,"후보4 신호",len(a),"→ 유지",len(k))
def all_streams(rsimax):
    ls=lstream(None,rsimax,None,False); ls.sort(key=lambda x:(x[0],x[5]))
    sy=[(a,b,n,'P',m) for a,b,n,_,m,_r in ls]+[(a,b,n,'S',m) for m,a,b,k,n,fp in SH]
    sy.sort(key=lambda x:(x[0],0 if x[3]=='P' else 1)); return sy
def curve(trades,seed=2e6):
    ev=sorted((t[2],t[3]) for t in trades); eq=seed; out=[]
    for t,p in ev: eq+=p; out.append((t,eq))
    return out
def eq_at(cv,ts):
    last=2e6
    for t,e in cv:
        if t<=ts: last=e
        else: break
    return last
KS=lambda y,m=1,d=1: int(dt.datetime(y,m,d,tzinfo=dt.timezone.utc).timestamp())
for rsimax in (None,10):
    sy=all_streams(rsimax)
    for name,streams in (("스와핑만",sy),("스와핑+채움",sy+f)):
        # restrict to the 2024-01-01 .. 2026-12-11 window already in the streams
        tr,eq=sim(streams,comp=True)
        cv=curve(tr)
        sw_tr=[t for t in tr if t[0]!='F']; f_tr=[t for t in tr if t[0]=='F']
        pts=[eq_at(cv,KS(2025,1,1)),eq_at(cv,KS(2026,1,1)),eq_at(cv,KS(2026,12,12))]
        print("\n롱 RSI 상한",rsimax,name,"→ 최종 자산 %d원 (순이익 %+d원, %+.1f%%)"%(eq,eq-2e6,100*(eq/2e6-1)),"| 2024말 %d / 2025말 %d / 2026.12.11 %d"%tuple(pts))
        print("   연도별 순이익: 2024 %+d / 2025 %+d / 2026 %+d"%(pts[0]-2e6,pts[1]-pts[0],pts[2]-pts[1]),"| 스와핑 거래 %d건 채움 거래 %d건 채움 손익 %+d"%(len(sw_tr),len(f_tr),sum(t[3] for t in f_tr)))
        # monthly worst drawdown
        peak=2e6; mdd=0
        for t,e in cv: peak=max(peak,e); mdd=min(mdd,e/peak-1)
        print("   최대 낙폭 %.1f%%"%(100*mdd))
