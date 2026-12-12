exec(open('masearch.py').read().split("feats=[")[0])
atrq=0.0021608554658513303; yv=df.y.values
core=((df.breg<=-.09)&(df.atr>=atrq)).values
base=200000*df['r_v1'].values[core].sum(); print("기준 합계",round(base),"n",int(core.sum()))
feats=['b24','ret1h','dd24','dd72','lbdist','volsurge','ret4h','ret24h','hour','atr','breg']
conds=[]
for f in feats:
    for q in np.nanquantile(df[core][f],[.1,.2,.3,.4,.5,.6,.7,.8,.9]):
        for side in ('<=','>='): conds.append((f,side,float(q),((df[f]<=q) if side=='<=' else (df[f]>=q)).values))
out=[]
for col in [c for c in df.columns if c.startswith('r_')]:
    x=df[col].values
    for a in conds:
        m=core&a[3]; ys=[(int((m&(yv==y)).sum()),200000*x[m&(yv==y)].sum()) for y in (2024,2025,2026)]
        if all(n>=25 for n,_ in ys) and all(v>0 for _,v in ys): out.append((sum(v for _,v in ys),min(v for _,v in ys),a[:3],col,[(n,round(v)) for n,v in ys],round(100*(x[m]>0).mean(),1),round(100*x[m].mean(),3),round(100*x[m].min(),1)))
out.sort(key=lambda o:-o[0]); print("3번째 조건까지 모든 해 양수:",len(out),"| 기준 합계보다 큰 것:",sum(o[0]>base for o in out))
for o in out[:8]: print([round(o[0]),round(o[1])]+list(o[2:]))
print("--- 건당 수익률 상위(합계 기준 ≥ 60%)")
for o in sorted([o for o in out if o[0]>=0.6*base],key=lambda o:-o[6])[:5]: print([round(o[0]),round(o[1])]+list(o[2:]))
