import itertools
exec(open('stops.py').read().split("def rule(")[0])
def mkrule(d5,K,t3,liq=1e9):
    def fn(f):
        s=(f['f1']>=.98).astype(int)+(f['f2']<=.65)+(f['f3']<=t3)+(f['f4']<=.1)+((f['f5v']>=4.0)&(f['f5r']<=30))
        return (s>=K)&(f['d5']<=d5)&(f['val']>=liq)
    return fn
exec("def trade3"+open('stops.py').read().split("def trade3")[1].split("def sim3")[0])
def sim3b(fn,ex,lo,hi):
    T1,X,D=ex; tr=[]
    for m,rows in data.items():
        mk=fn(F[m]); free=0
        for i in np.nonzero(mk)[0]:
            if i<free or i>=len(rows)-1 or not (lo<=rows[i][0]<hi): continue
            j,px,why=trade3(rows,int(i),T1,X,None,None,D); e=rows[i][4]
            tr.append({"ret":px/e-1-2*st.FEE,"date":rows[i][0],"why":why,"days":j-i}); free=j+1
    return tr
YEARS=[("2021-01-01","2022-01-01"),("2022-01-01","2023-01-01"),("2023-01-01","2024-01-01"),("2024-01-01","2025-01-01"),("2025-01-01","2026-01-01"),("2026-01-01","2027-01-01")]
st.SLIP=0.005; out=[]; n=0
for d5,K,t3 in itertools.product((-.10,-.15,-.20,-.25),(3,4),(.6,.7)):
    fn=mkrule(d5,K,t3)
    for T1,X,D in itertools.product((.04,.05,.06,.07),(.02,.03,.04),(15,20,30,45,60,90,None)):
        n+=1; ys=[st.stats(sim3b(fn,(T1,X,D),lo,hi)) or {'n':0,'net_won':0} for lo,hi in YEARS]
        z=[y for y in ys if y['n']>=5]
        if len(z)>=5 and all(y['net_won']>0 for y in z) and ys[5]['n']>=5 and ys[5].get('minus_top2',-1)>0:
            out.append((sum(y['net_won'] for y in ys),(d5,K,t3,T1,X,D),ys))
out.sort(key=lambda x:-x[0]); print("시도",n,"조건 충족",len(out))
for s,p,ys in out[:6]: print(round(s),p,[(y['n'],y['net_won']) for y in ys],"worst",min(y.get('worst_pct',0) for y in ys),"2026 -top2",ys[5].get('minus_top2'))
