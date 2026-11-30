import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
WORK = os.environ.get("ARTITRADE_ANALYSIS_WORK", os.getcwd())     # scratch folder for downloaded candles / pickles (never inside the repository)
os.chdir(WORK)
import sys,json,pickle,statistics,collections,random
pass
import load
exec(open(os.path.join(HERE,'msexit.py'),encoding='utf-8').read().split("def table")[0])
ma={int(r['position_id']):json.loads(r['state_json']) for r in load.q('coin/ma_epoch_v067/upbit_paper.sqlite3',"select position_id,state_json from ma_v067_positions")}
tr={r['id']:json.loads(r['payload']) for r in load.q('coin/trend/market_trend_wallet_v054.sqlite3',"select id,payload from positions")}
ref={int(r['position_id']):json.loads(r['intent_json']) for r in load.q('coin/base/upbit_paper.sqlite3',"select position_id,intent_json from nl1118_reference_positions")}
for r in R:
    s=ma.get(r['id']) if r['src']=='coin_ma' else tr.get(r['id']) if r['src']=='coin_trend' else ref.get(r['id'])
    r['trend']=((s or {}).get('entry_ctx') or {}).get('trend')
G=['MA 5분','MA 30·60분','기준봉 5분','기준봉 30분','기준봉 60분·일','마켓트렌드 30분','마켓트렌드 60분·일']
print('#### A. 전략 × 추세 × 진입 점수 부호')
def line(lab,S):
    if not S: return
    print('     %-22s n=%3d 이긴 %3.0f%% 평균 %+5.2f%% 합계 %+9.0f원'%(lab,len(S),100*sum(1 for r in S if r['net']>0)/len(S),statistics.mean(r['ret'] for r in S),sum(r['net'] for r in S)))
for g in G:
    S=[r for r in R if key(r)==g];print(g,len(S),dict(collections.Counter(r['trend'] for r in S)))
    for tdn in ('UP','SIDEWAYS','DOWN'):
        T=[r for r in S if r['trend']==tdn]
        if not T: continue
        print('   추세',tdn,len(T))
        line('점수 음수(<0)',[r for r in T if r['se']<0]);line('점수 양수(>=0)',[r for r in T if r['se']>=0])
print('#### 전체(코인 213) 추세×점수 부호')
for tdn in ('UP','SIDEWAYS','DOWN'):
    T=[r for r in R if r['trend']==tdn];print(tdn,len(T));line('점수 음수',[r for r in T if r['se']<0]);line('점수 양수',[r for r in T if r['se']>=0])
pickle.dump(R,open('ms3.pkl','wb'))
