import json,sys,numpy as np,itertools
sys.path.insert(0,'/home/user/resale_alpha/tools/artitrade/analysis')
import cheap_wf as w, cheap_tune as ct, cheap_strategy as st
raw=json.load(open('daily_all.json')); data={m:r for m,r in raw.items() if len(r)>=500}
F={m:ct.features(r) for m,r in data.items()}
for m,rows in data.items(): F[m]['val']=np.array([r[6] for r in rows])
def rule(f,liq):
    s=(f['f1']>=.98).astype(int)+(f['f2']<=.65)+(f['f3']<=.6)+(f['f4']<=.1)+((f['f5v']>=4.0)&(f['f5r']<=30))
    m=(s>=3)&(f['d5']<=-.15)
    return m&(f['val']>=liq) if liq else m
def trade3(rows,i,T1,X,S,P,D,MAXH=180):
    e=rows[i][4]; peak=None; hi=e; n=len(rows)
    for j in range(i+1,min(n,i+1+MAXH)):
        o,h,l,c=rows[j][1],rows[j][2],rows[j][3],rows[j][4]
        if peak is None:
            if S is not None and l<=e*(1-S): return j,min(o,e*(1-S))*(1-st.SLIP),"stop"
            if P is not None and l<=hi*(1-P): return j,min(o,hi*(1-P))*(1-st.SLIP),"pstop"
            hi=max(hi,h)
            if h>=e*(1+T1): peak=h
            elif D is not None and j-i>=D: return j,c*(1-st.SLIP),"time"
        else:
            lvl=peak*(1-X)
            if l<=lvl: return j,min(o,lvl)*(1-st.SLIP),"trail"
            peak=max(peak,h)
    j=min(n-1,i+MAXH); return j,rows[j][4],"open" if j==n-1 and j<i+MAXH else "time"
def sim3(ex,liq,lo,hi):
    T1,X,S,P,D=ex; tr=[]
    for m,rows in data.items():
        mk=rule(F[m],liq); free=0
        for i in np.nonzero(mk)[0]:
            if i<free or i>=len(rows)-1 or not (lo<=rows[i][0]<hi): continue
            j,px,why=trade3(rows,int(i),T1,X,S,P,D); e=rows[i][4]
            tr.append({"m":m,"date":rows[i][0],"ret":px/e-1-2*st.FEE,"why":why,"days":j-i}); free=j+1
    return tr
YEARS=[("2021-01-01","2022-01-01"),("2022-01-01","2023-01-01"),("2023-01-01","2024-01-01"),("2024-01-01","2025-01-01"),("2025-01-01","2026-01-01"),("2026-01-01","2027-01-01")]
grid=list(itertools.product((.03,.05,.08),(.03,.05),(None,.08,.10,.12,.15,.20,.25),(None,.10,.15,.20),(None,10,20,45)))
st.SLIP=0.005
res={}
for ex in grid:
    ys=[st.stats(sim3(ex,1e9,lo,hi)) or {'n':0,'net_won':0} for lo,hi in YEARS]
    res[ex]=ys
json.dump({str(k):v for k,v in res.items()},open('stops_stress.json','w'),default=float)
def ok(ys): 
    z=[y for y in ys if y['n']>=5]; return len(z)>=4 and all(y['net_won']>0 for y in z)
good=[(ex,ys) for ex,ys in res.items() if ok(ys)]
print("스트레스(거래대금>=1,000,000,000원, 슬리피지 0.5%)에서 모든 해 이익:",len(good),"/",len(grid))
good.sort(key=lambda x:-sum(y['net_won'] for y in x[1]))
for ex,ys in good[:12]: print(ex,[(y['n'],y['net_won']) for y in ys],"worst",[y.get('worst_pct') for y in ys][-2:],"open26",ys[-1].get('open'),"-top2_26",ys[-1].get('minus_top2'))
# walk-forward: pick using years<=2025 (all positive, max sum) test 2026
c=[(sum(y['net_won'] for y in ys[:5]),ex,ys) for ex,ys in res.items() if all(y['net_won']>0 for y in ys[:5] if y['n']>=5)]
c.sort(key=lambda x:-x[0]); print("WF 2026 pick", [ (ex,ys[5]['n'],ys[5]['net_won'],ys[5].get('minus_top2'),ys[5].get('worst_pct')) for _,ex,ys in c[:3]])
