src=open('loss_filter.py').read().split("YEARS=(2024,2025,2026)")[0]
exec(src)
def monthly(year,rsimax,comp=True):
    ls=[x for x in lstream(None,rsimax,None,False) if yr(x[0])==year]
    sy=[(a,b,n,'P',m) for a,b,n,_,m,_r in ls]+[(a,b,n,'S',m) for m,a,b,k,n,fp in SH if yr(a)==year]
    sy.sort(key=lambda x:(x[0],0 if x[3]=='P' else 1)); fy=[x for x in f if yr(x[0])==year]
    out={}
    for name,st in (("스와핑",sy),("스와핑+채움",sy+fy)):
        tr,eq=sim(st,comp=comp); by={}
        for s_,a,b,pnl,r in tr:
            mk=dt.datetime.fromtimestamp(a,KST).strftime('%y-%m'); by.setdefault(mk,[]).append((s_,pnl))
        out[name]=(round(eq-2e6),by)
    return out
for rsimax in (None,10):
    print("\n== 롱 진입 RSI(2) 상한",rsimax)
    for year in (2024,2025,2026):
        o=monthly(year,rsimax)
        lm=lambda by:sum(1 for v in by.values() if sum(p for _,p in v)<0)
        print(year,"스와핑 %+d (손실월 %d)"%(o["스와핑"][0],lm(o["스와핑"][1])),"| +채움 %+d (손실월 %d)"%(o["스와핑+채움"][0],lm(o["스와핑+채움"][1])))
    o=monthly(2026,rsimax)
    for mk in sorted(o["스와핑+채움"][1]):
        v=o["스와핑+채움"][1][mk]; w=o["스와핑"][1].get(mk,[])
        print(mk,"스와핑 %d건 %+d원"%(len(w),sum(p for _,p in w)),"| +채움 %d건 승률 %d%% %+d원"%(len(v),100*sum(1 for _,p in v if p>0)/len(v),sum(p for _,p in v)))
