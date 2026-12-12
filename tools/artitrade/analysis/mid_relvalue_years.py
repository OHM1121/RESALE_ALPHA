exec(open('relv.py').read().split("rows=[]")[0])
import collections
out=[]
for zt,reg,k,D,(size,maxp),ma in itertools.product((-2.0,-2.5),(True,False),(3.0,5.0,99.0),(14,21,30),((.125,8),(.1,10)),('ma50','ma100')):
    cond=lambda df,zt=zt,ma=ma:(df.z<=zt)&(df.c>df.o)&(df.c>df[ma])
    kw=dict(k=k,D=D,size=size,maxp=maxp,rank='nz',cond=cond,regime=reg,newd=5,liq=1e9,slip=.003)
    r,tr,eq=mt.run(data,ret_tr=True,**kw); a=mt.run(data,lo="2021-01-01",hi="2024-01-01",**kw)
    by=collections.defaultdict(float)
    for t in tr: by[t['in'][:4]]+=t['pnl']
    out.append(((zt,reg,k,D,size,maxp,ma),a,r,{y:round(v) for y,v in by.items()}))
ok=[o for o in out if all(o[3].get(y,0)>=0 for y in ('2024','2025','2026')) and o[2]['max_drop_pct']>=-15]
print("격자",len(out),"모든 해 이익 & 낙폭 -15% 이내",len(ok))
ok.sort(key=lambda o:-o[2]['return_pct'])
for o in ok[:6]: print(o[0],"학습",o[1]['return_pct'],"| 검증",o[2]['return_pct'],o[2]['net_won'],"손실월",o[2]['losing_months'],"낙폭",o[2]['max_drop_pct'],"거래",o[2]['trades'],o[3])
