exec(open('filler_improve.py').read().split("if __name__")[0])
import itertools
bret24=np.full(n_bars,np.nan); bret24[288:]=btcC[288:]/btcC[:-288]-1
isb=np.array([x is True for x in below]); isa=np.array([x is False for x in below])
def sim2(streams,fcap=None,seed=2e6,frac=.20,cap=5):
    ev=sorted(streams,key=lambda e:(e[0],0 if e[3]!='F' else 1)); eq=seed; openp=[]
    def settle(upto):
        nonlocal eq
        openp.sort(key=lambda p:p[0])
        while openp and openp[0][0]<=upto:
            p=openp.pop(0); eq+=p[1]*p[2]
    for ev_ in ev:
        a,b,r,s,m=ev_[:5]; settle(a); sz=frac*seed
        def room():
            if len(openp)>=cap: return "CAP"
            if any(p[4]==m for p in openp): return "SAME"
            if sum(p[1] for p in openp)+sz>eq+1e-6: return "CASH"
            if s=='F' and fcap is not None and sum(1 for p in openp if p[3]=='F')>=fcap: return "FCAP"
            return None
        why=room()
        if why and s!='F':
            while why:
                fs=[p for p in openp if p[3]=='F' and (p[4]==m if why=="SAME" else True)]
                if not fs: break
                v=fs[0] if why=="SAME" else min(fs,key=lambda p:markret(p[4],p[6],a))
                openp.remove(v); eq+=v[1]*markret(v[4],v[6],a); why=room()
        if why: continue
        openp.append((b,sz,r,s,m,a,(ev_[5] if len(ev_)>5 else None)))
    for p in sorted(openp,key=lambda p:p[0]): eq+=p[1]*p[2]
    return eq
BASE2={y:(BASEY[y][0],sim2(BASEY[y][0])-2e6) for y in YEARS}
def gains(streams,fcap=None):
    return [round(sim2(BASE2[y][0]+[x for x in streams if yr(x[0])==y],fcap=fcap)-2e6-BASE2[y][1]) for y in YEARS]
def sigs_for(g24,reg):
    out=[]
    for i in np.nonzero(bret<=-0.02)[0]:
        if i+2>=n_bars: continue
        if g24 is not None and not (bret24[i]>g24 or math.isnan(bret24[i])): continue
        if reg=="below" and not isb[i]: continue
        if reg=="above" and not isa[i]: continue
        cand=[(ret[m][i],m) for m in coins if not math.isnan(ret[m][i]) and ret[m][i]<=bret[i]]
        cand.sort()
        for r,m in cand[:3]: out.append((i,m))
    return out
def cool(stream,K):
    if K==0: return stream
    out=[];until=0
    for x in sorted(stream):
        if x[0]<until: continue
        out.append(x)
    return out
def with_cooldown(stream,K):
    """pause new entries for K hours after any filler exit that lost money (exit time b, return r<0)."""
    if K==0: return stream
    out=[]; losses=sorted((x[1],x[2]) for x in stream if x[2]<0); import bisect; lt=[t for t,_ in losses]
    for x in sorted(stream):
        k=bisect.bisect_right(lt,x[0])
        last=lt[k-1] if k>0 else None
        if last is not None and x[0]-last<K*3600: continue
        out.append(x)
    return out
def daycap(stream,D):
    if D is None: return stream
    cnt=collections.Counter(); out=[]
    for x in sorted(stream):
        d=int(x[0]//86400)
        if cnt[d]>=D: continue
        cnt[d]+=1; out.append(x)
    return out
rows=[]
for g24,reg in itertools.product((None,-0.04,-0.06,-0.09),("any","below","above")):
    sg=sigs_for(g24,reg); stm=streams_for(sg)[(0.03,24,None)]
    for D,K,fc in itertools.product((None,3,6),(0,6,12),(None,3,5)):
        s2=with_cooldown(daycap(stm,D),K)
        g=gains(s2,fcap=fc)
        rows.append(((g24,reg,D,K,fc),len(s2),g))
json.dump(rows,open('filler_improve2.json','w'),default=float)
base=[r for r in rows if r[0]==(None,"any",None,0,None)][0]
print("기준",base[2],sum(base[2]))
ok=[r for r in rows if all(v>0 for v in r[2])]; ok.sort(key=lambda r:-sum(r[2]))
print("조합",len(rows),"3년 모두 +",len(ok))
for r in ok[:12]: print(sum(r[2]),r)
dom=[r for r in rows if all(a>=b for a,b in zip(r[2],base[2]))]
print("세 해 모두 기준 이상",len(dom))
for r in sorted(dom,key=lambda r:-sum(r[2]))[:6]: print(sum(r[2]),r)
