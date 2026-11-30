import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
WORK = os.environ.get("ARTITRADE_ANALYSIS_WORK", os.getcwd())     # scratch folder for downloaded candles / pickles (never inside the repository)
os.chdir(WORK)
import sys,json,statistics,collections,datetime as dt,math
pass
import load
D='stock/ARTITRADE_D.sqlite3'
t14=lambda s:dt.datetime.strptime(s[:14],'%Y%m%d%H%M%S')
P=load.q(D,"select p.*,n.intent_json ij from positions p join nl1118_reference_positions n on n.position_id=p.id order by p.id")
def mae(p,hours=72):
    e=p['entry_price'];lim=(t14(p['entry_ts'])+dt.timedelta(hours=hours)).strftime('%Y%m%d%H%M%S')
    lows=[r['low'] for r in load.q(D,"select low from bars where code=? and frame='1m' and ts>? and ts<=?",(p['code'],p['entry_ts'],lim))]
    lows+=[r['low'] for r in load.q(D,"select low from venue_minute_bars where code=? and ts>? and ts<=?",(p['code'],p['entry_ts'],lim))]
    return (min(lows)/e-1)*100 if lows else None
out=[]
for p in P:
    s=load.q(D,"select * from signals where tf=? and code=? and ref_ts=? and decision='BOUGHT'",(p['tf'],p['code'],p['ref_ts']))
    ft=json.loads(s[0]['features']) if s and s[0]['features'] else {}
    ij=json.loads(p['ij']);ctx=ij.get('entry_ctx',{})
    e=p['entry_price']
    day=load.q(D,"select ts,open,high,low,close,volume from bars where code=? and frame='day' and ts<? order by ts desc limit 25",(p['code'],p['entry_ts'][:8]+'999999'))
    # daily bars up to entry day (the entry-day bar may be partial/non-existent)
    ed=p['entry_ts'][:8]
    hist=[d for d in day if d['ts'][:8]<ed]            # strictly prior days
    prevc=hist[0]['close'] if hist else None
    hi20=max(d['high'] for d in hist[:20]) if hist else None
    lo20=min(d['low'] for d in hist[:20]) if hist else None
    r1=(hist[0]['close']/hist[1]['close']-1)*100 if len(hist)>1 else None
    r5=(hist[0]['close']/hist[5]['close']-1)*100 if len(hist)>5 else None
    r10=(hist[0]['close']/hist[10]['close']-1)*100 if len(hist)>10 else None
    atr=statistics.mean((d['high']-d['low'])/d['close']*100 for d in hist[:10]) if len(hist)>=10 else None
    # entry-day move before entry (1m/5m path)
    f=dict(id=p['id'],name=p['name'],tf=p['tf'],entry_ts=p['entry_ts'],e=e,mae=mae(p),
       hour=int(p['entry_ts'][8:10])+int(p['entry_ts'][10:12])/60,
       refrange=(p['ref_high']-p['ref_low'])/e*100,
       prevclose_gap=(e/prevc-1)*100 if prevc else None, hi20_dist=(e/hi20-1)*100 if hi20 else None, lo20_dist=(e/lo20-1)*100 if lo20 else None,
       r1=r1,r5=r5,r10=r10,atr10=atr,
       score_pos=ij.get('score_positive_at_buy'),mscore=(ctx.get('market_score') or {}).get('score'),trend=ctx.get('trend'),
       ma20=((ctx.get('ma') or {}).get('20') or {}).get('slope_pct'),ma60=((ctx.get('ma') or {}).get('60') or {}).get('slope_pct'),
       e_vs20=((ctx.get('ma') or {}).get('20') or {}).get('entry_vs_ma'),e_vs60=((ctx.get('ma') or {}).get('60') or {}).get('entry_vs_ma'),
       rr=(ctx.get('rr') or {}).get('ratio'),loss_pct=(ctx.get('rr') or {}).get('loss_pct'),sig_score=s[0]['score'] if s else None)
    for k in ['rvol_prev10','body_pct','close_location','lower_wick_fraction','prior5_return_pct','range_pct','target_upside_pct','seller_exhaustion_proxy','volume_interest_proxy','tail_risk_proxy_penalty','expected_hold_days_proxy']:
        f[k]=ft.get(k)
    out.append(f)
import pickle;pickle.dump(out,open('posfeat.pkl','wb'))
for f in out:
    print(f['id'],f['name'][:6],f['tf'],'MAE72 %s'%('%.1f'%f['mae'] if f['mae'] is not None else None),'hr %.1f'%f['hour'],'gap %s r1 %s r5 %s r10 %s hi20 %s lo20 %s atr %s'%tuple('%.1f'%v if v is not None else '-' for v in (f['prevclose_gap'],f['r1'],f['r5'],f['r10'],f['hi20_dist'],f['lo20_dist'],f['atr10'])),'rvol %s mscore %s trend %s'%(f['rvol_prev10'],f['mscore'],f['trend']))
