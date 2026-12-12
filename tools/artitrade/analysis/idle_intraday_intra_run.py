exec(open('intra.py').read())
import time
fam=sys.argv[1]; tfs=[int(x) for x in sys.argv[2].split(",")]
results=[]
t_start=time.time()
for tf in tfs:
    bt,arr=prep(tf); n_bars=len(bt)
    below=np.array([regime_below(t) for t in bt],dtype=object)
    isb=np.array([x is True for x in below]); isa=np.array([x is False for x in below])
    coins=[m for m in arr if m!="KRW-BTC"]
    C={m:arr[m][:,3] for m in arr}
    for w in (1,4):
        n=max(1,int(w*60/tf))
        ret={m:np.full(n_bars,np.nan) for m in arr}
        for m in arr: ret[m][n:]=C[m][n:]/C[m][:-n]-1
        bret=ret["KRW-BTC"]
        V={m:arr[m][:,5] for m in arr}
        if fam=="dip": levels=(-0.008,-0.012,-0.02) if w==1 else (-0.015,-0.025,-0.04)
        else: levels=(-0.03,-0.05,-0.08) if w==1 else (-0.05,-0.08,-0.12)
        for x in levels:
            for reg in ("any","below","above"):
                rm=np.ones(n_bars,bool) if reg=="any" else (isb if reg=="below" else isa)
                if fam=="dip": idxs=np.nonzero((bret<=x)&rm)[0]
                else: idxs=np.nonzero(rm)[0]
                for volmin in ((0.0,) if fam=="dip" else (0.0,3.0)):
                    sigs=[]
                    for i in idxs:
                        if i+2>=n_bars: continue
                        cand=[]
                        for m in coins:
                            r=ret[m][i]
                            if math.isnan(r): continue
                            if fam=="dip":
                                if r<=bret[i]: cand.append((r,m))
                            else:
                                if r<=x and (np.isnan(bret[i]) or bret[i]>-0.01):
                                    if volmin>0:
                                        v0=V[m][i]; base=np.nanmean(V[m][max(0,i-288):i]) if i>20 else np.nan
                                        if not (base>0 and v0/base>=volmin): continue
                                    cand.append((r,m))
                        cand.sort()
                        for r,m in cand[:3]: sigs.append((i,m))
                    if len(sigs)<30: continue
                    for ent,T,Hh,stop in itertools.product((0.0,0.005),(0.015,0.03),(6,24),(None,-0.04)):
                        tr=sim_trades(sigs,bt,arr,ent,T,Hh,stop,tf)
                        if len(tr)<30: continue
                        net,taken=portfolio(tr)
                        a=stat(taken,t0,SPLIT); b=stat(taken,SPLIT,t1+1)
                        y24=stat(taken,t0,Y25); y25=stat(taken,Y25,Y26); y26=stat(taken,Y26,t1+1)
                        results.append({"fam":fam,"tf":tf,"w":w,"x":x,"reg":reg,"vol":volmin,"ent":ent,"T":T,"H":Hh,"stop":stop,"train":a,"test":b,"y24":y24,"y25":y25,"y26":y26,"sigs":len(sigs)})
    print("tf",tf,"done",round(time.time()-t_start),"s settings so far",len(results),flush=True)
json.dump(results,open("intra_%s_%s.json"%(fam,sys.argv[2].replace(",","_")),"w"),default=float)
good=[r for r in results if r["train"][1]>0 and r["test"][1]>0 and r["train"][0]>=30 and r["test"][0]>=30 and r["y25"][1]>=0 and r["y26"][1]>=0]
print("settings",len(results),"positive train+test, 2025 and 2026 non-negative:",len(good))
for r in sorted(good,key=lambda r:-r["test"][1])[:8]: print(r)
