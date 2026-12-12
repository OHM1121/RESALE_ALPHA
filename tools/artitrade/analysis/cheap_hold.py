exec(open('stats3.py').read().split("# B relative value")[0])
raw=json.load(open('daily_all.json')); d2={m:r_ for m,r_ in raw.items() if len(r_)>=500}; F2={m:ct.features(r_) for m,r_ in d2.items()}
for m,rows in d2.items(): F2[m]['val']=np.array([r_[6] for r_ in rows])
base=dict(d5=-.20,K=3,t3=.7,liq=1e9,lim=.04,thru=.004,size=.10,maxp=10,newd=10,rank='d5',X=.03)
def go(T1,D,lo,hi):
    t,e=cp.run(d2,F2,seed=2e6,lo=lo,hi=hi,T1=T1,D=D,**base); return cp.report(t,e,2e6,lo,hi)
rows=[]
for T1 in (.07,.10,.15):
    for D in (10,14,20,30,45,60,90,150):
        a=go(T1,D,"2021-01-01","2024-01-01"); b=go(T1,D,"2024-01-01","2026-12-01")
        ys=[go(T1,D,lo,hi)['net_won'] for lo,hi in (("2024-01-01","2025-01-01"),("2025-01-01","2026-01-01"),("2026-01-01","2026-12-01"))]
        rows.append((T1,D,a['return_pct'],b['net_won'],b['return_pct'],b['losing_months'],b['max_drop_pct'],b['trades'],b['win_pct'],ys)); print(rows[-1],flush=True)
