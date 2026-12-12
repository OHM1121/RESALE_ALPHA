exec(open('mtsearch.py').read().split("res=[]")[0])
feats=['b24','ret1h','dd24','dd72','lbdist','atr','volsurge','breg','ret4h','ret24h']
conds=[]
for f in feats:
    for q in np.nanquantile(df[df.train][f],[.2,.4,.6,.8]):
        for side in ('<=','>='): conds.append((f,side,float(q),((df[f]<=q) if side=='<=' else (df[f]>=q)).values))
tr=df.train.values; out=[]
for col in ('r_base','r_v1','r_v1s10'):
    x=df[col].values
    for i,a in enumerate(conds):
        for b in conds[i+1:]:
            if a[0]==b[0]: continue
            m=a[3]&b[3]; ma=m&tr; mb=m&~tr
            if ma.sum()>=100 and mb.sum()>=60: out.append((200000*x[ma].sum(),200000*x[mb].sum(),col,a[:3],b[:3],int(ma.sum()),int(mb.sum()),round(100*(x[ma]>0).mean()),round(100*(x[mb]>0).mean()),round(100*x[mb].min(),1)))
print("조합 수",len(out))
both=[o for o in out if o[0]>0 and o[1]>0]; print("학습·검증 모두 순손익 양수",len(both))
for o in sorted(out,key=lambda o:-o[0])[:8]: print("학습상위",[round(o[0]),round(o[1])]+list(o[2:]))
print("--- 학습·검증 합계 상위(양수 조합 중)")
for o in sorted(both,key=lambda o:-(o[0]+o[1]))[:10]: print([round(o[0]),round(o[1])]+list(o[2:]))
