import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
WORK = os.environ.get("ARTITRADE_ANALYSIS_WORK", os.getcwd())     # scratch folder for downloaded candles / pickles (never inside the repository)
os.chdir(WORK)
import sys,json,sqlite3,bisect,statistics,collections,pickle,datetime as dt
pass
import load
c=sqlite3.connect('file:'+os.environ.get('ARTITRADE_LEDGER_ROOT','/tmp/artitrade_ledger')+'/market_research_v033.sqlite3?mode=ro&immutable=1',uri=True)
S=[(t,s) for t,s in c.execute("select ts,score from score_events where market='coin' order by ts")]
ST=[t for t,_ in S]
def score_at(t,maxage=900):
    i=bisect.bisect_right(ST,t)-1
    if i<0 or t-ST[i]>maxage: return None
    return S[i][1]
P=[p for p in load.all_coin() if not (p['src']=='coin_ma' and len(p['sells'])>20)]
rows=[]
for p in P:
    se=score_at(int(p['entry_t']))
    if se is None: continue
    cd=json.load(open('candles/%s_%s.json'%(p['src'],p['id'])))
    px={x[0]//60*60:x[4] for x in cd}
    # score path after entry until exit
    path=[(t,s) for t,s in S if p['entry_t']<t<=p['exit_t']]
    rows.append(dict(src=p['src'],tf=p['tf'],id=p['id'],sym=p['symbol'],entry_t=int(p['entry_t']),exit_t=int(p['exit_t']),entry=p['entry'],ret=p['ret'],net=p['net'],invested=p['invested'],
        se=se,sx=score_at(int(p['exit_t'])),smin=min([s for _,s in path],default=se),smax=max([s for _,s in path],default=se),path=path,px=px,
        w=any(('UP_FIRST' in r) or ('TP1' in r) or ('AFTER_FIRST' in r) or ('AFTER_SECOND' in r) for r in p['reasons']),final=p['final_reason'],sells=p['sells']))
pickle.dump(rows,open('ms2.pkl','wb'))
print(len(rows),'positions with a score at entry of',len(P))
print('score range at entry',min(r['se'] for r in rows),max(r['se'] for r in rows))
