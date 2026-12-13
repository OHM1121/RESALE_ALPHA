exec(open('intra.py').read())
tf=5; bt,arr=prep(tf); n_bars=len(bt); coins=[m for m in arr if m!="KRW-BTC"]
C={m:arr[m][:,3] for m in arr}; n=12
ret={m:np.full(n_bars,np.nan) for m in arr}
for m in arr: ret[m][n:]=C[m][n:]/C[m][:-n]-1
bret=ret["KRW-BTC"]; idxs=np.nonzero(bret<=-0.02)[0]; sigs=[]
for i in idxs:
    if i+2>=n_bars: continue
    cand=[(ret[m][i],m) for m in coins if not math.isnan(ret[m][i]) and ret[m][i]<=bret[i]]
    cand.sort()
    for r,m in cand[:3]: sigs.append((i,m))
print("signals",len(sigs),flush=True)
def sim(sigs,depth,valid,T=0.03,Hh=24,tslip=True,eslip=SLIP):
    H=int(Hh*60/tf); res=[]
    for i,m in sigs:
        a=arr[m]; j0=i+1
        if j0+1>=len(bt) or math.isnan(a[j0,0]): continue
        o=a[j0,0]
        if depth<=0: j=j0; e=o*(1+eslip)
        else:
            lvl=o*(1-depth); j=None
            for q in range(valid):
                jj=j0+q
                if jj+1>=len(bt) or math.isnan(a[jj,2]): break
                if a[jj,2]<=lvl*(1-0.001): j=jj; break
            if j is None: continue
            e=lvl                                   # R35: a resting limit fills AT its limit
        hi=a[j:j+H+1,1]; cl=a[j:j+H+1,3]; px=None; kx=None
        for q in range(len(hi)):
            if q==0 and depth>0: continue
            if hi[q]>=e*(1+T): px=e*(1+T)*(1-(0.0 if tslip else SLIP)); kx=j+q; break
        if px is None:
            kx=min(j+H,len(bt)-1); c=a[kx,3]
            if math.isnan(c): continue
            px=c*(1-SLIP)
        res.append((bt[j],bt[kx],m,px*(1-FEE)/e*(1-FEE)-1))
    return res
rows=[]
for name,kw in (("이전: 시장가 매수 + 목표 매도에도 슬리피지",dict(depth=0,valid=1,tslip=False)),
                ("R35: 시장가 매수 + 목표 매도 슬리피지 없음",dict(depth=0,valid=1))):
    tr=sim(sigs,**kw); net,tk=portfolio(tr); print(name,len(tr),round(net),stat(tk,t0,Y25),stat(tk,Y25,Y26),stat(tk,Y26,t1+1),flush=True)
for depth in (0.002,0.004,0.006,0.01,0.015):
    for valid in (1,3,6,12,36):
        tr=sim(sigs,depth,valid); net,tk=portfolio(tr)
        rows.append((depth,valid,len(tr),round(net),stat(tk,t0,Y25),stat(tk,Y25,Y26),stat(tk,Y26,t1+1)))
        print("지정가 깊이",depth,"유효 봉",valid,rows[-1][2:],flush=True)
json.dump(rows,open("fill_limit.json","w"),default=float)
