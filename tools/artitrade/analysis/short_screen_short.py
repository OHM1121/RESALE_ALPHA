exec(open('screen.py').read().split("res=[]")[0])
COSTS=0.0021
btcd=btc['c'].resample('1D').last(); ma50=btcd.rolling(50).mean(); bear=(btcd<ma50).reindex(btc.index,method='ffill').fillna(False)
def sev(fam,params,hold,reg):
    rows=[]
    for m,h in H.items():
        if len(h)<500 or m=='KRW-BTC' and False: continue
        c=h['c'];o=h['o'];lo=h['l'];v=h['val']
        if fam=='breakdown': n,vk=params; sig=(c<lo.shift(1).rolling(n).min())&(v>vk*v.shift(1).rolling(n).mean())&(c<o)
        elif fam=='momdown': n,thr=params; sig=(c/c.shift(n)-1<-thr)&(v>2*v.shift(1).rolling(24).mean())
        elif fam=='bounce_fade': n,thr=params; sig=(c/c.shift(n)-1>thr)&(c<c.rolling(168).mean())&(c<o)   # failed bounce below the 1-week mean
        sig=sig.fillna(False)
        if reg: sig=sig&bear.reindex(h.index).fillna(False)
        idx=np.nonzero(sig.values)[0]; idx=idx[(idx+1+hold)<len(h)]; oo=o.values; cc=c.values
        for i in idx: rows.append((h.index[i],m,-(cc[i+1+hold]/oo[i+1]-1)-COSTS))
    return pd.DataFrame(rows,columns=['t','m','r'])
for fam,params in (('breakdown',(24,3)),('breakdown',(48,3)),('momdown',(24,.05)),('momdown',(6,.04)),('bounce_fade',(6,.04)),('bounce_fade',(12,.06))):
    for hold in (3,6,12,24):
        for reg in (True,):
            e=sev(fam,params,hold,reg); print(fam,params,hold,"bear-only train",stat(e,TR),"test",stat(e,TE),flush=True)
