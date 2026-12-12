exec(open('mtsearch.py').read().split("res=[]")[0])
for col in ('r_base','r_v1'):
    d=df.copy(); d['R']=d[col]/d.lbdist.clip(lower=.02,upper=.15)
    for name,sub in (("전체",d),("lbdist<3%",d[d.lbdist<.03]),("3~6%",d[(d.lbdist>=.03)&(d.lbdist<.06)]),("6~10%",d[(d.lbdist>=.06)&(d.lbdist<.10)]),("10%+",d[d.lbdist>=.10])):
        a=sub[sub.train]; b=sub[~sub.train]
        print(col,name,"train n%d 평균R %.3f 승률 %.0f%% | test n%d 평균R %.3f 승률 %.0f%%"%(len(a),a.R.mean(),100*(a[col]>0).mean(),len(b),b.R.mean(),100*(b[col]>0).mean()))
