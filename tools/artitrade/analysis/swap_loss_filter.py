src=open('swap_filler_m26d.py').read().split('print("\\n연도별')[0]
exec(src)
import itertools
FE=json.load(open('loss_feat_long.json'))
def ep_(d): return int(dt.datetime.fromisoformat(d).replace(tzinfo=dt.timezone.utc).timestamp())
FM={(f['m'],ep_(f['day'])+86400):f for f in FE}
SHf={}
def lstream(rmax,rsimax,dmin,prio):
    out=[]
    for m,a,b,k,n in S:
        f=FM.get((m,a))
        if f is None: continue
        if rmax is not None and f['coin_r5']>rmax: continue
        if rsimax is not None and f['rsi']>rsimax: continue
        if dmin is not None and f['down']<dmin: continue
        out.append((a,b,n,'P',m,f['rsi'] if prio else 0.0))
    return out
def acct(year,rmax,rsimax,dmin,prio,comp=True):
    ls=[x for x in lstream(rmax,rsimax,dmin,prio) if yr(x[0])==year]
    ls.sort(key=lambda x:(x[0],x[5]))
    sy=[(a,b,n,'P',m) for a,b,n,_,m,_r in ls]+[(a,b,n,'S',m) for m,a,b,k,n,fp in SH if yr(a)==year]
    sy.sort(key=lambda x:(x[0],0 if x[3]=='P' else 1))
    fy=[x for x in f if yr(x[0])==year]
    t0_,e0=sim(sy,comp=comp); t1_,e1=sim(sy+fy,comp=comp)
    return round(e0-2e6),round(e1-2e6)
YEARS=(2024,2025,2026)
rows=[]
for rmax,rsimax,dmin,prio in itertools.product((None,-0.06,-0.09,-0.12,-0.15),(None,15,10,5),(None,10,20),(False,True)):
    g=[acct(y,rmax,rsimax,dmin,prio) for y in YEARS]
    rows.append(((rmax,rsimax,dmin,prio),g))
json.dump(rows,open('loss_filter.json','w'),default=float)
base=[r for r in rows if r[0]==(None,None,None,False)][0]
print("기준(스와핑만 / +채움) 연도별",base[1],"합계 +채움",sum(x[1] for x in base[1]))
for name,key in (("+채움 3년 합계",lambda r:-sum(x[1] for x in r[1])),):
    print(name)
    for r in sorted(rows,key=key)[:10]: print(sum(x[1] for x in r[1]),r)
dom=[r for r in rows if all(r[1][i][1]>=base[1][i][1] for i in range(3))]
print("세 해 모두 기준 이상",len(dom))
for r in sorted(dom,key=lambda r:-sum(x[1] for x in r[1]))[:8]: print(sum(x[1] for x in r[1]),r)
