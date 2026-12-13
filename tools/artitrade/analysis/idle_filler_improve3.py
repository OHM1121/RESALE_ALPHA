exec(open('filler_improve2.py').read().split("rows=[]")[0])
VOL={m:arr[m][:,4] for m in arr}
r3={m:np.full(n_bars,np.nan) for m in arr}
for m in arr: r3[m][3:]=CL[m][3:]/CL[m][:-3]-1
def sigs3(cg,cs,vm,N):
    out=[]
    for i in np.nonzero(bret<=-0.02)[0]:
        if i+2>=n_bars: continue
        cand=[]
        for m in coins:
            r=ret[m][i]
            if math.isnan(r) or r>bret[i]: continue
            if cg and not (CL[m][i]>=OP[m][i]): continue
            if cs is not None and not (r3[m][i]>=cs): continue
            if vm is not None:
                base=np.nanmean(VOL[m][max(0,i-36):i])
                if not (base>0 and VOL[m][i]>=vm*base): continue
            cand.append((r,m))
        cand.sort()
        for r,m in cand[:N]: out.append((i,m))
    return out
rows=[]
for cg,cs,vm,N in itertools.product((False,True),(None,-0.005,-0.01,0.0),(None,2.0,4.0),(3,5)):
    sg=sigs3(cg,cs,vm,N)
    if len(sg)<200: continue
    sm=streams_for(sg)
    for T,Hh in ((0.03,24),(0.04,24),(0.03,12),(0.05,24)):
        stm=sm[(T,Hh,None)]; g=gains(stm)
        rows.append(((cg,cs,vm,N,T,Hh),len(sg),len(stm),g))
json.dump(rows,open('filler_improve3.json','w'),default=float)
bg=[881116,546838,139409]
print("조합",len(rows))
ok=[r for r in rows if all(v>0 for v in r[3])]; ok.sort(key=lambda r:-sum(r[3]))
for r in ok[:12]: print(sum(r[3]),r)
dom=[r for r in rows if all(a>=b for a,b in zip(r[3],bg))]
print("세 해 모두 기준 이상",len(dom))
for r in sorted(dom,key=lambda r:-sum(r[3]))[:8]: print(sum(r[3]),r)
print("walk-forward 2024+2025로 고른 상위의 2026")
for r in sorted(rows,key=lambda r:-(r[3][0]+r[3][1]))[:6]: print(r[3][0]+r[3][1],"2026",r[3][2],r[0])
