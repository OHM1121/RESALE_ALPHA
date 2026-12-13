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
sw_tr=[]
FEAT=[]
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
        xi=None
        for j in range(ent,min(len(rows),ent+hold+3)):
            r=sw.exit_rule(side,rows,j,ent)
            if r:
                xi=(min(j+1,len(rows)-1),rows[min(j+1,len(rows)-1)][1]) if r[0]=='NEXT_OPEN' else (j,r[1]); break
        if xi is None: xi=(min(len(rows)-1,ent+hold),rows[min(len(rows)-1,ent+hold)][4])
        net=sw.net_percent(side,fill,xi[1])/100.0
        sma50=sum(bc[bi-49:bi+1])/50
        cl=[r[4] for r in rows[:k+1]]
        FEAT.append(dict(m=m,day=day,exit=rows[xi[0]][0],kind=side,net=net,down=down,rsi=sig[1],btc_dist=bc[bi]/sma50-1,btc_r3=bc[bi]/bc[bi-3]-1,btc_r7=bc[bi]/bc[bi-7]-1,btc_r30=bc[bi]/bc[bi-30]-1,
            coin_r5=cl[-1]/cl[-6]-1,coin_r1=cl[-1]/cl[-2]-1,fill_gap=fill/rows[k][4]-1,hold_ret=xi[1]/fill-1))
        sw_tr.append((m,rows[ent][0],rows[xi[0]][0],side,net))


json.dump(FEAT,open('loss_feat_long.json','w'),default=float); print(len(FEAT))
