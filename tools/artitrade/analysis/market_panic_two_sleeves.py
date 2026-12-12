import sys, json, datetime as dt, collections
sys.path.insert(0,'/home/user/resale_alpha/ARTITRADE_ANDROID/app/src/main/python')
import market_panic_engine_v159 as E
raw=json.load(open('daily_all.json'))
def day(s): return int(dt.datetime.strptime(s[:10],"%Y-%m-%d").replace(tzinfo=dt.timezone.utc).timestamp()//86400)
data={m:[(day(r[0]),)+tuple(r[1:]) for r in rows] for m,rows in raw.items() if len(rows)>=500}
last=max(r[0] for rows in data.values() for r in rows)
idx={m:{r[0]:k for k,r in enumerate(rows)} for m,rows in data.items()}
iso=lambda n,f="%Y-%m":dt.datetime.fromtimestamp(n*86400,dt.timezone.utc).strftime(f)
def room_fixed(state,sleeve,market):
    if len(state["open"])>=E.CAP: return False,"CAP"
    if any(p["market"]==market for p in state["open"]): return False,"HELD"
    cost=200000
    if sum(p["cost"] for p in state["open"])+cost>E.equity(state)+1e-6: return False,"CASH"
    return True,cost
orig_room=E.room
def run(mode,d0,d1):
    E.room=room_fixed if mode=="fixed" else orig_room
    st=E.new_state(); evs=[]
    for d in range(d0,d1):
        bars={};opens={}
        for m,rows in data.items():
            k=idx[m].get(d)
            if k is None: continue
            bars[m]=rows[max(0,k-E.HISTORY_DAYS+1):k+1]
            k2=idx[m].get(d+1)
            if k2 is not None: opens[m]=rows[k2][1]
        for e in E.scan(st,d,bars,opens): e["_d"]=d; evs.append(e)
    return st,evs

YR={"2024":(day("2024-01-01"),day("2025-01-01")),"2025":(day("2025-01-01"),day("2026-01-01")),"2026":(day("2026-01-01"),last)}
out={}
for y,(a,b) in YR.items():
    for mode in ("comp","fixed"):
        st,evs=run(mode,a,b)
        en=[e for e in evs if e["type"]=="ENTRY"]; ex=[e for e in evs if e["type"]=="EXIT"]
        months=collections.OrderedDict(); cum=E.SEED
        ms=sorted({iso(d) for d in range(a,b)})
        for m in ms:
            ents=[e for e in en if iso(e["day"])==m]; exs=[e for e in ex if iso(e["day"])==m]
            pnl=sum(e["pnl"] for e in exs)
            months[m]={"entries":len(ents),"closed":len(exs),"wins":sum(e["pnl"]>0 for e in exs),"pnl":pnl,"start":cum,"ret":100.0*pnl/cum}; cum+=pnl
        out[(y,mode)]={"months":months,"entries":len(en),"closed":len(ex),"wins":sum(e["pnl"]>0 for e in ex),"realized":st["realized"],"open":len(st["open"]),"openmtm":0}
        print(y,mode,"entries",len(en),"closed",len(ex),"wins",sum(e["pnl"]>0 for e in ex),"realized",st["realized"],"open",len(st["open"]),flush=True)
json.dump({"%s|%s"%k:v for k,v in out.items()},open("two_result.json","w"))
for mode in ("comp","fixed"):
    print("== 2026",mode)
    for m,x in out[("2026",mode)]["months"].items(): print(m,x["entries"],x["closed"],x["wins"],x["pnl"],round(x["ret"],2),x["start"])
