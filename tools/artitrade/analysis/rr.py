import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
WORK = os.environ.get("ARTITRADE_ANALYSIS_WORK", os.getcwd())     # scratch folder for downloaded candles / pickles (never inside the repository)
os.chdir(WORK)
import sys,json,statistics,pickle,collections
pass
import load
P=[p for p in load.all_coin() if not (p['src']=='coin_ma' and len(p['sells'])>20)]
ma={int(r['position_id']):json.loads(r['state_json']) for r in load.q('coin/ma_epoch_v067/upbit_paper.sqlite3',"select position_id,state_json from ma_v067_positions")}
ref={int(r['position_id']):json.loads(r['intent_json']) for r in load.q('coin/base/upbit_paper.sqlite3',"select position_id,intent_json from nl1118_reference_positions")}
tr={r['id']:json.loads(r['payload']) for r in load.q('coin/trend/market_trend_wallet_v054.sqlite3',"select id,payload from positions")}
rows=[];miss=collections.Counter()
for p in P:
    e=p['entry'];tgt=stop=None;st=None
    if p['src']=='coin_ma':
        s=ma.get(p['id'])
        if s:
            ints=s.get('exit_intents') or []
            tgt=float(ints[0]['price']) if ints else None
            hs=s.get('hard_stop');nl=s.get('nl1120_stop_price')
            cand=[float(x) for x in (hs,) if x]
            stop_h=float(hs) if hs else None
            stop_l=float(nl) if nl not in (None,'') else None
            stop=stop_l if (stop_l and stop_l<e) else stop_h
            st='lookback' if (stop_l and stop_l<e) else 'hard'
    elif p['src']=='coin_ref':
        s=ref.get(p['id'])
        if s: tgt=s.get('first');stop=s.get('stop');st='hard'
    else:
        s=tr.get(p['id'])
        if s:
            tgt=s.get('target1');nl=s.get('nl1120_stop_price');hs=s.get('nl1118_stop')
            nlv=float(nl) if nl not in (None,'') else None
            stop=nlv if (nlv and nlv<e) else hs;st='lookback' if (nlv and nlv<e) else 'hard'
    if not tgt or not stop or stop>=e: miss[(p['src'],p['tf'])]+=1;continue
    reward=(tgt/e-1)*100;risk=(1-stop/e)*100
    rows.append(dict(src=p['src'],tf=p['tf'],id=p['id'],reward=reward,risk=risk,rr=reward/risk,ret=p['ret'],net=p['net'],invested=p['invested'],stype=st,final=p['final_reason'],
        w=any(('UP_FIRST' in r) or ('TP1' in r) or ('AFTER_FIRST' in r) or ('AFTER_SECOND' in r) for r in p['reasons'])))
print(len(rows),'with rr; missing',dict(miss))
pickle.dump(rows,open('rr.pkl','wb'))
