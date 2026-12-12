exec(open('hold.py').read().split("def go")[0])
import importlib.util, collections
sys.path.insert(0,'/home/user/resale_alpha/ARTITRADE_ANDROID/app/src/main/python')
import swap_engine_v133 as sw
rowsd={m:[(r[0],r[1],r[2],r[3],r[4]) for r in rows] for m,rows in d2.items()}
val={m:{r[0]:r[6] for r in rows} for m,rows in d2.items()}
btc=rowsd['KRW-BTC']; bc=[r[4] for r in btc]; bdays=[r[0] for r in btc]
rs={m:sw.rsi2([r[4] for r in rows]) for m,rows in rowsd.items()}
idx={m:{r[0]:k for k,r in enumerate(rows)} for m,rows in rowsd.items()}
def universe(day):
    sc=[]
    for m,rows in rowsd.items():
        k=idx[m].get(day)
        if k is None or k<160: continue
        v=sum(val[m].get(rows[j][0],0) for j in range(k-29,k+1))/30; sc.append((v,m))
    return {m for _,m in sorted(sc,reverse=True)[:50]}
sw_tr=[]   # (coin, entry day, exit day, kind)
for bi,day in enumerate(bdays):
    if not ('2024-01-01'<=day<'2026-12-01') or bi<50: continue
    up=sw.regime_up(bc,bi); uni=universe(day)
    down=0
    for m in uni:
        k=idx[m].get(day)
        if k and k>=1 and rowsd[m][k][4]/rowsd[m][k-1][4]-1<=-.05: down+=1
    if down<6: continue
    for m in uni:
        if m=='KRW-BTC' and False: continue
        k=idx[m].get(day)
        if k is None or k<160: continue
        rows=rowsd[m]
        sig=sw.long_signal(rows,k,up,down) if up else sw.flush_signal(rows,k,up,down)
        if not sig or k+1>=len(rows): continue
        side='LONG' if up else 'FLUSH'; fill=sw.fill_price(side,sig[0],rows[k+1])
        if fill is None: continue
        ent=k+1; hold=sw.hold_of(side); out=None
        for j in range(ent,min(len(rows),ent+hold+3)):
            r=sw.exit_rule(side,rows,j,ent)
            if r: out=rows[min(j+1,len(rows)-1)][0] if r[0]=='NEXT_OPEN' else rows[j][0]; break
        sw_tr.append((m,rows[ent][0],out or rows[min(len(rows)-1,ent+hold)][0],side))
print("스와핑식 롱 진입(보유 칸 제한 없음)",len(sw_tr),collections.Counter(t[3] for t in sw_tr))
t,e=cp.run(d2,F2,seed=2e6,lo="2024-01-01",hi="2026-12-01",T1=.15,D=14,**base)
A=[(x['m'],x['in'],x['out']) for x in t if x['why']!='open']
print("내 전략(A, +15%/14일) 거래",len(A))
def ov(a,b): return a[0]==b[0] and a[1]<=b[2] and b[1]<=a[2]
hit=[a for a in A if any(ov(a,b) for b in sw_tr)]
print("내 전략 거래 중 스와핑식 롱과 같은 코인·기간이 겹치는 거래",len(hit),"/",len(A),"= %.0f%%"%(100*len(hit)/len(A)))
same_day=[a for a in A if any(a[0]==b[0] and abs((dt.date.fromisoformat(a[1])-dt.date.fromisoformat(b[1])).days)<=1 for b in sw_tr)] if False else None
import datetime as dt
sd=[a for a in A if any(a[0]==b[0] and abs((dt.date.fromisoformat(a[1])-dt.date.fromisoformat(b[1])).days)<=1 for b in sw_tr)]
print("같은 코인을 ±1일 안에 같이 진입",len(sd),"/",len(A))
coinsA={a[0] for a in A}; coinsS={b[0] for b in sw_tr}
print("내 전략 코인",len(coinsA),"스와핑식 롱 코인",len(coinsS),"공통",len(coinsA&coinsS))
byy=collections.Counter(); byyh=collections.Counter()
for a in A:
    byy[a[1][:4]]+=1
    if a in hit: byyh[a[1][:4]]+=1
print("연도별 겹침",{y:(byyh[y],byy[y]) for y in sorted(byy)})
print("스와핑식 롱 연도별 진입",dict(sorted(collections.Counter(b[1][:4] for b in sw_tr).items())),"종류",dict(collections.Counter((b[1][:4],b[3]) for b in sw_tr)))
