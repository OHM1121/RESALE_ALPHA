exec(open('lim.py').read().split("res=[]")[0])
def go(**kw):
    out=[]
    for lo,hi in (("2021-01-01","2024-01-01"),("2024-01-01","2025-01-01"),("2025-01-01","2026-01-01"),("2026-01-01","2026-12-01"),("2024-01-01","2026-12-01")):
        t,e=cp.run(data,F,lo=lo,hi=hi,**kw); r=cp.report(t,e,5e6,lo,hi); out.append((lo[:4]+"~"+hi[:7],r['return_pct'],r['net_won'],r['losing_months'],r['max_drop_pct'],r['trades'],r['win_pct'],r['worst_trade_pct']))
    return out
base=dict(T1=.10,X=.03,D=30,size=.125,maxp=8,newd=10,rank='d5',liq=3e9)
for thru in (0,.004):
    for lim in (.02,.04):
        print("thru",thru,"lim",lim)
        for r in go(lim=lim,thru=thru,**base): print("  ",r)
