import json,os,sys,datetime as dt,bisect,collections
sys.path.insert(0,'/home/user/resale_alpha/ARTITRADE_ANDROID/app/src/main/python')
import swap_engine_v133 as sw
perp={};fund={}
for f in os.listdir('perp1d'):
    o=json.load(open('perp1d/'+f)); rows=sorted(set((int(r[0])//86400,r[1],r[2],r[3],r[4]) for r in o["rows"]))
    perp[f[:-5]]=rows; fund[f[:-5]]=sorted(o["fund"])
# Upbit BTC regime line
exec(open('hold.py').read().split("def go")[0])
btc=[(r[0],r[4]) for r in d2['KRW-BTC']]
def dnum(s): return int(dt.datetime.fromisoformat(s).replace(tzinfo=dt.timezone.utc).timestamp()//86400)
bd=[dnum(s) for s,_ in btc]; bc=[c for _,c in btc]
def up_at(day):
    i=bisect.bisect_right(bd,day)-1
    if i<50 or bd[i]!=day: return None
    return sw.regime_up(bc,i)
idx={m:{r[0]:k for k,r in enumerate(rows)} for m,rows in perp.items()}
def fsum(m,t0,t1):
    return sum(r for t,r in fund[m] if t0<=t<t1)
out=[];sig_days=0;sigs=0
d0=dnum('2024-01-01');d1=dnum('2026-12-01')
for day in range(d0,d1):
    up=up_at(day)
    if up is not False: continue
    upb=0
    for m,rows in perp.items():
        k=idx[m].get(day)
        if k and k>=1 and rows[k][4]/rows[k-1][4]-1>=.05: upb+=1
    if upb<6: continue
    sig_days+=1; held=set()
    for m in sorted(perp):
        rows=perp[m]; k=idx[m].get(day)
        if k is None or len(rows)<20 or k+1>=len(rows) or rows[k+1][0]!=day+1: continue
        s=sw.short_signal(rows,k,False,upb)
        if not s: continue
        sigs+=1
        fill=sw.fill_price('SHORT',s[0],rows[k+1])
        if fill is None: continue
        ent=k+1; xi=None
        for j in range(ent,min(len(rows),ent+sw.HOLD+3)):
            r=sw.exit_rule('SHORT',rows,j,ent)
            if r:
                xi=(min(j+1,len(rows)-1),rows[min(j+1,len(rows)-1)][1]) if r[0]=='NEXT_OPEN' else (j,r[1]); break
        if xi is None: xi=(min(len(rows)-1,ent+sw.HOLD),rows[min(len(rows)-1,ent+sw.HOLD)][4])
        t_in=rows[ent][0]*86400+43200; t_out=rows[xi[0]][0]*86400+86400
        fp=100.0*fsum(m,t_in,t_out)
        net=sw.net_percent('SHORT',fill,xi[1],funding_pct=fp)/100.0
        out.append((m,rows[ent][0]*86400,rows[xi[0]][0]*86400+86400,'SHORT',net,fp))
print("signal days",sig_days,"signals",sigs,"filled",len(out),"mean net %.2f%%"%(100*sum(o[4] for o in out)/max(1,len(out))),"mean funding %.2f%%"%(sum(o[5] for o in out)/max(1,len(out))))
print(collections.Counter(dt.datetime.fromtimestamp(o[1],dt.timezone.utc).year for o in out))
json.dump(out,open('short_stream.json','w'))
