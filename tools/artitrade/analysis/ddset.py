import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
WORK = os.environ.get("ARTITRADE_ANALYSIS_WORK", os.getcwd())     # scratch folder for downloaded candles / pickles (never inside the repository)
os.chdir(WORK)
import sys,json,datetime as dt,statistics,collections
pass
import load
D='stock/ARTITRADE_D.sqlite3'
t14=lambda s:dt.datetime.strptime(s[:14],'%Y%m%d%H%M%S')
sig={r['id']:r for r in load.q(D,"select * from signals")}
fw={r['signal_id']:r for r in load.q(D,"select * from candidate_forward where first_limit_touch_price is not null")}
bought={r['signal_id'] if 'signal_id' in r else None for r in []}
rows=[]
for sid,f in fw.items():
    s=sig.get(sid)
    if not s: continue
    try: ft=json.loads(s['features'] or '{}')
    except: ft={}
    tp=f['first_limit_touch_price']
    if not tp or f['post_touch_min'] is None: continue
    dd=(f['post_touch_min']/tp-1)*100; up=(f['post_touch_max']/tp-1)*100
    rows.append(dict(sid=sid,tf=s['tf'],code=s['code'],decision=s['decision'],touch=f['first_limit_touch_ts'],tp=tp,dd=dd,up=up,score=s['score'],ft=ft,
        obs_h=(t14(f['last_ts'])-t14(f['first_limit_touch_ts'])).total_seconds()/3600,tgt=s['target']/tp-1 if tp else None))
print(len(rows))
import pickle;pickle.dump(rows,open('dd.pkl','wb'))
print(collections.Counter(r['decision'] for r in rows))
print('big dd (<=-10)',sum(1 for r in rows if r['dd']<=-10),'of',len(rows))
byday=collections.defaultdict(lambda:[0,0])
for r in rows:
    d=r['touch'][:8];byday[d][0]+=1;byday[d][1]+=1 if r['dd']<=-10 else 0
for d in sorted(byday): print(d,byday[d])
ks=collections.Counter()
for r in rows:
    for k,v in r['ft'].items():
        if isinstance(v,(int,float)): ks[k]+=1
print(ks.most_common(60))
