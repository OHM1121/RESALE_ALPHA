import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
WORK = os.environ.get("ARTITRADE_ANALYSIS_WORK", os.getcwd())     # scratch folder for downloaded candles / pickles (never inside the repository)
os.chdir(WORK)
import pickle,statistics,random,collections,sys
R=pickle.load(open('coinpat.pkl','rb'))
FE=['r15m','r60m','r240m','r6h','r24h','dist_hi24','dist_lo24','pos24','red6','volratio','range24h','vol1m60','btc1h','btc4h','btc24h','hour','tick_pct','stale_h','tgt_pct','score','ref_body_pct','ref_close_location','ref_lower_wick_fraction','ref_prior5_return_pct','ref_range_pct','atr10']
def auc(a,b): return sum((x>y)+0.5*(x==y) for x in a for y in b)/(len(a)*len(b))
def perm(a,b,n=5000,seed=1):
    random.seed(seed);obs=abs(statistics.mean(a)-statistics.mean(b));pool=a+b;c=0
    for _ in range(n):
        random.shuffle(pool)
        if abs(statistics.mean(pool[:len(a)])-statistics.mean(pool[len(a):]))>=obs:c+=1
    return (c+1)/(n+1)
def cmp(lab,A,B,names=('W','S')):
    print('=== %s : %s n=%d vs %s n=%d'%(lab,names[0],len(A),names[1],len(B)))
    out=[]
    for k in FE:
        a=[r[k] for r in A if r.get(k) is not None and r[k]==r[k]];b=[r[k] for r in B if r.get(k) is not None and r[k]==r[k]]
        if len(a)<5 or len(b)<5: continue
        u=auc(a,b);out.append((abs(u-0.5),k,u,statistics.median(a),statistics.median(b),perm(a,b),len(a),len(b)))
    out.sort(reverse=True)
    for _,k,u,ma,mb,p,na,nb in out[:12]: print('  %-22s AUC(%s higher) %.2f  median %s %.2f vs %s %.2f  p=%.3f (n %d/%d)'%(k,names[0],u,names[0],ma,names[1],mb,p,na,nb))
    return out
ma=[r for r in R if r['src']=='coin_ma' and r['tf']=='5m']
cmp('MA 5분',[r for r in ma if r['grp']=='W'],[r for r in ma if r['grp']=='S'])
ref=[r for r in R if r['src']=='coin_ref']
cmp('기준봉 전체',[r for r in ref if r['grp']=='W'],[r for r in ref if r['grp'] in('S','M')],('W','S+M'))
cmp('기준봉 5분',[r for r in ref if r['tf']=='5m' and r['grp']=='W'],[r for r in ref if r['tf']=='5m' and r['grp'] in('S','M')],('W','S+M'))
cmp('기준봉 30/60분',[r for r in ref if r['tf'] in('30m','60m') and r['grp']=='W'],[r for r in ref if r['tf'] in('30m','60m') and r['grp'] in('S','M')],('W','S+M'))
tr=[r for r in R if r['src']=='coin_trend']
cmp('마켓트렌드',[r for r in tr if r['grp']=='W'],[r for r in tr if r['grp']=='S'])
# pooled, stratified by (src,tf): percentile rank within stratum
strata=collections.defaultdict(list)
for r in R: strata[(r['src'],r['tf'])].append(r)
for k in FE:
    for s in strata.values():
        vals=sorted(r[k] for r in s if r.get(k) is not None and r[k]==r[k])
        for r in s:
            v=r.get(k)
            r['_'+k]=(vals.index(v)+0.5*vals.count(v))/len(vals) if vals and v is not None and v==v and len(vals)>=8 else None
class V: pass
P=[dict(r,**{k:r['_'+k] for k in FE}) for r in R]
cmp('전체(전략 내 백분위)',[r for r in P if r['grp']=='W'],[r for r in P if r['grp']=='S'])
cmp('전체 W vs (S+M) 백분위',[r for r in P if r['grp']=='W'],[r for r in P if r['grp'] in('S','M')],('W','S+M'))
