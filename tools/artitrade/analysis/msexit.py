import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
WORK = os.environ.get("ARTITRADE_ANALYSIS_WORK", os.getcwd())     # scratch folder for downloaded candles / pickles (never inside the repository)
os.chdir(WORK)
import pickle,statistics,collections,bisect,sys
R=pickle.load(open('ms2.pkl','rb'))
def key(r):
    s,t=r['src'],r['tf']
    if s=='coin_ma': return 'MA 5분' if t=='5m' else 'MA 30·60분'
    if s=='coin_ref': return '기준봉 5분' if t=='5m' else ('기준봉 30분' if t=='30m' else '기준봉 60분·일')
    return '마켓트렌드 30분' if t=='30m' else '마켓트렌드 60분·일'
FEE=0.0005
def price_at(r,t):
    m=t//60*60
    for k in range(0,30):
        v=r['px'].get(m-60*k)
        if v: return v
    return None
def cf(r,trig_fn):
    """first score event after entry that satisfies trig_fn(score, entry_score) -> counterfactual net change in won (None if not triggered before exit)"""
    for t,s in r['path']:
        if trig_fn(s,r['se']):
            if t>=r['exit_t']: return None
            p=price_at(r,t)
            if not p: return None
            later=[(st,sp,sq) for st,sp,sq in r['sells'] if st>t]
            if not later: return 0.0,t,p
            rem=sum(sq for _,_,sq in later)
            actual=sum((sp-r['entry'])*sq-sp*sq*FEE for _,sp,sq in later)
            new=(p-r['entry'])*rem-p*rem*FEE
            return new-actual,t,p
    return None
def table(label,rules):
    print('======',label)
    for gname in ('MA 5분','MA 30·60분','기준봉 5분','기준봉 30분','기준봉 60분·일','마켓트렌드 30분','마켓트렌드 60분·일'):
        S=[r for r in R if key(r)==gname]
        out=[]
        for rn,fn in rules:
            ch=[];n=0
            for r in S:
                x=cf(r,fn)
                if x is not None: n+=1;ch.append(x[0])
            out.append((rn,n,sum(ch),sum(1 for c in ch if c>0),sum(1 for c in ch if c<0)))
        print(gname,'(n=%d, 실제 합계 %+.0f원)'%(len(S),sum(r['net'] for r in S)))
        for rn,n,tot,up,dn in out: print('   %-22s 발동 %3d건 (이득 %3d / 손해 %3d)  손익 변화 %+9.0f원'%(rn,n,up,dn,tot))
table('절대점수 기준 청산',[('점수<=0',lambda s,e:s<=0),('점수<=-5',lambda s,e:s<=-5),('점수<=-10',lambda s,e:s<=-10),('점수<=-15',lambda s,e:s<=-15),('점수<=-20',lambda s,e:s<=-20),('점수<=-25',lambda s,e:s<=-25)])
table('진입 때 점수보다 하락폭 기준',[('진입점수 -10',lambda s,e:s<=e-10),('진입점수 -15',lambda s,e:s<=e-15),('진입점수 -20',lambda s,e:s<=e-20)])
