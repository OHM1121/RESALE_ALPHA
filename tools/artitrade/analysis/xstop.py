import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
WORK = os.environ.get("ARTITRADE_ANALYSIS_WORK", os.getcwd())     # scratch folder for downloaded candles / pickles (never inside the repository)
os.chdir(WORK)
import sys,json,pickle,statistics
pass
import load
P=[p for p in load.all_coin() if not (p['src']=='coin_ma' and len(p['sells'])>20)]
FEE=0.0005
def key(p):
    s,t=p['src'],p['tf']
    if s=='coin_ma': return 'MA 5분' if t=='5m' else 'MA 30·60분'
    if s=='coin_ref': return '기준봉 5분' if t=='5m' else ('기준봉 30분' if t=='30m' else '기준봉 60분·일')
    return '마켓트렌드 30분' if t=='30m' else ('마켓트렌드 60분' if t=='60m' else '마켓트렌드 일')
C={}
def candles(p):
    k=(p['src'],p['id'])
    if k not in C: C[k]=json.load(open('candles/%s_%s.json'%k))
    return C[k]
def xstop(p,X):
    e=p['entry'];lvl=e*(1-X/100)
    for t,o,h,l,c,v in candles(p):
        if t<=p['entry_t']: continue
        if t>=p['exit_t']: return None
        if l<=lvl:
            px=min(lvl,o)
            later=[(st,sp,sq) for st,sp,sq in p['sells'] if st>t+60-1]
            if not later: return None
            rem=sum(sq for _,_,sq in later);act=sum((sp-e)*sq-sp*sq*FEE for _,sp,sq in later)
            return (px-e)*rem-px*rem*FEE-act
    return None
if __name__=='__main__':
    G=['MA 30·60분','기준봉 5분','마켓트렌드 30분','마켓트렌드 60분','마켓트렌드 일']
    for g in G:
        S=[p for p in P if key(p)==g]
        print(g,'n=%d 실제 %+.0f원'%(len(S),sum(p['net'] for p in S)))
        for X in (3,4,5,6,8,10,12):
            ch=[x for x in (xstop(p,X) for p in S) if x is not None]
            print('   추가 손절 -%d%%: 발동 %2d건 (이득 %2d/손해 %2d) 손익 변화 %+9.0f원'%(X,len(ch),sum(1 for c in ch if c>0),sum(1 for c in ch if c<0),sum(ch)))
