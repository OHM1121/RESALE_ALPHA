exec(open('dscreen.py').read().split("fam={")[0])
import itertools, mid_trend as mt
for df in data.values(): df['nz']=-df.z
rows=[]
for zt,maf,k,D,(size,maxp),rank in itertools.product((-2.0,-2.5,-3.0),('ma50','ma100'),(3.0,5.0,99.0),(10,14,21,30),((.125,8),(.2,5),(.1,10)),('nz','val')):
    cond=lambda df,zt=zt,maf=maf:(df.z<=zt)&(df.c>df.o)&(df.c>df['ma100' if maf=='ma100' else 'ma50'])
    kw=dict(k=k,D=D,size=size,maxp=maxp,rank=rank,cond=cond,regime=False,newd=5,liq=1e9,slip=.003)
    a=mt.run(data,lo="2021-01-01",hi="2024-01-01",**kw); b=mt.run(data,**kw); rows.append(((zt,maf,k,D,size,maxp,rank),a,b))
ok=[r for r in rows if r[1]['max_drop_pct']>=-25 and r[1]['trades']>=20]; ok.sort(key=lambda r:-r[1]['return_pct'])
print("격자",len(rows),"학습충족",len(ok),"검증 양수",sum(r[2]['return_pct']>0 for r in rows))
for r in ok[:5]: print(r[0],"학습",r[1]['return_pct'],r[1]['max_drop_pct'],r[1]['trades'],"| 검증",r[2]['return_pct'],r[2]['net_won'],"손실월",r[2]['losing_months'],"낙폭",r[2]['max_drop_pct'],"거래",r[2]['trades'])
for r in sorted(rows,key=lambda r:-r[2]['return_pct'])[:3]: print("검증최고",r[0],r[2]['return_pct'],r[2]['losing_months'],r[2]['max_drop_pct'],r[2]['trades'],"학습",r[1]['return_pct'])
