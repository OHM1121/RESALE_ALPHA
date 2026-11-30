import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
WORK = os.environ.get("ARTITRADE_ANALYSIS_WORK", os.getcwd())     # scratch folder for downloaded candles / pickles (never inside the repository)
os.chdir(WORK)
import sys,json,pickle,statistics,collections,datetime as dt
pass
exec(open(os.path.join(HERE,'msexit.py'),encoding='utf-8').read().split("def table")[0])
R=pickle.load(open('ms4.pkl','rb'))
rr={ (r['src'],r['id']):r for r in pickle.load(open('rr.pkl','rb'))}
import load
KST=dt.timezone(dt.timedelta(hours=9))
P={(p['src'],p['id']):p for p in load.all_coin() if not (p['src']=='coin_ma' and len(p['sells'])>20)}
D={}
def swing(sym,t,n=30):
    if sym not in D: D[sym]=json.load(open('d200/%s.json'%sym))
    e=dt.datetime.fromtimestamp(t,KST);start=e.replace(hour=9,minute=0,second=0,microsecond=0)
    if e<start: start-=dt.timedelta(days=1)
    cut=start.strftime('%Y-%m-%dT%H:%M:%S')
    c=[x for x in D[sym] if x[0]<cut][-n:]
    if len(c)<n: return None
    return max(x[2] for x in c),min(x[3] for x in c)
rows=[]
for r in R:
    p=P[(r['src'],r['id'])];s=swing(p['symbol'],r['entry_t'])
    if not s: continue
    H,L=s
    if H<=L: continue
    e=p['entry'];d=(e-L)/(H-L)         # 0 = at 30d low, 1 = at 30d high
    r['H'],r['L'],r['pos']=H,L,d
    k=(r['src'],r['id']);q=rr.get(k)
    r['risk']=q['risk'] if q else None;r['reward']=q['reward'] if q else None
    rows.append(r)
print('피보 분석 대상',len(rows))
# fibonacci position: retracement depth from high = 1-pos
bands=[('고점 근처(깊이<0.236)',0,0.236),('0.236~0.382',0.236,0.382),('0.382~0.5',0.382,0.5),('0.5~0.618',0.5,0.618),('0.618~0.786',0.618,0.786),('0.786~1.0',0.786,1.0),('30일 저점 아래',1.0,99)]
def line(lab,S):
    if S: print('   %-22s n=%3d 이긴 %3.0f%% 1차도달 %3.0f%% 평균 %+5.2f%% 합계 %+9.0f원'%(lab,len(S),100*sum(1 for r in S if r['net']>0)/len(S),100*sum(1 for r in S if r.get('w'))/len(S),statistics.mean(r['ret'] for r in S),sum(r['net'] for r in S)))
def stopped(r): return (r['src']=='coin_ma' and r['tf']=='5m') or (r['src']=='coin_ref' and r['tf'] in ('30m','60m'))
W={(k):v['w'] for k,v in rr.items()}
for r in rows: r['w']=W.get((r['src'],r['id']))
for lab,S0 in (('코인 전체',rows),('남은 전략',[r for r in rows if not stopped(r)])):
    print(lab,len(S0))
    for bl,lo,hi in bands:
        line(bl,[r for r in S0 if lo<=1-r['pos']<hi] if hi<99 else [r for r in S0 if r['pos']<0])
pickle.dump(rows,open('fib.pkl','wb'))
