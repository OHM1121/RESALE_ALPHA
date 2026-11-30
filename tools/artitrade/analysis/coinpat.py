import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
WORK = os.environ.get("ARTITRADE_ANALYSIS_WORK", os.getcwd())     # scratch folder for downloaded candles / pickles (never inside the repository)
os.chdir(WORK)
import sys,json,statistics,datetime as dt,collections,math,pickle,sqlite3
pass
import load
KST=dt.timezone(dt.timedelta(hours=9))
P=[p for p in load.all_coin() if not (p['src']=='coin_ma' and len(p['sells'])>20)]
btc=json.load(open('pre/btc_h1.json'))
A={(r['src'],r['id']):r for r in pickle.load(open('coinatr.pkl','rb'))}
DBS={'coin_ma':'coin/ma_epoch_v067/upbit_paper.sqlite3','coin_ref':'coin/base/upbit_paper.sqlite3'}
def tick(p):
    for lim,t in ((1,0.0001),(10,0.001),(100,0.01),(1000,0.1),(10000,1),(100000,10),(500000,50),(1000000,100),(2000000,500),(10**12,1000)):
        if p<lim: return t
def first_reached(p):
    return any(('UP_FIRST' in r) or ('TP1' in r) or ('AFTER_FIRST' in r) or ('AFTER_SECOND' in r) or ('TP2' in r) or ('UP_SECOND' in r) for r in p['reasons'])
def group(p):
    fr=p['final_reason'];w=first_reached(p)
    if w: return 'W'
    if 'MARKET_SCORE_MINUS_10' in fr: return 'M'
    if any(s in fr for s in ('LOOKBACK_LOW_CLOSE_STOP','REFERENCE_HARD_STOP','STOP_15PCT','REV1_PRE_FIRST')): return 'S'
    return 'O'
rows=[]
for p in P:
    try: d=json.load(open('pre/%s_%s.json'%(p['src'],p['id'])))
    except: continue
    m1=d['m1'];h1=d['h1'];t=int(p['entry_t']);e=p['entry']
    m1=[x for x in m1 if x[0]<=t];h1=[x for x in h1 if x[0]+3600<=t+1]    # completed hours only (+ partial current hour handled below)
    def at(mins):
        c=[x for x in m1 if x[0]<=t-mins*60]
        return c[-1][4] if c else None
    f={}
    for n in (15,60,240):
        v=at(n);f['r%dm'%n]=(e/v-1)*100 if v else None
    if len(h1)>=24:
        hi=max(x[2] for x in h1[-24:]);lo=min(x[3] for x in h1[-24:])
        f['dist_hi24']=(e/hi-1)*100;f['dist_lo24']=(e/lo-1)*100;f['pos24']=(e-lo)/(hi-lo) if hi>lo else None
        f['r24h']=(e/h1[-24][4]-1)*100 if h1[-24][4] else None
        f['r6h']=(e/h1[-6][1]-1)*100
        f['red6']=sum(1 for x in h1[-6:] if x[4]<x[1])
        vols=[x[5] for x in h1[-25:-1]]
        recent=[x[5] for x in m1[-60:]]
        f['volratio']=(sum(recent)/(statistics.mean(vols) if vols and statistics.mean(vols)>0 else float('nan'))) if recent else None
        f['range24h']=(hi-lo)/lo*100
    rec=m1[-60:]
    if len(rec)>=30: f['vol1m60']=statistics.mean((x[2]-x[3])/x[4]*100 for x in rec if x[4])
    # BTC
    bh=[x for x in btc if x[0]+3600<=t]
    if len(bh)>24:
        f['btc1h']=(bh[-1][4]/bh[-2][4]-1)*100;f['btc4h']=(bh[-1][4]/bh[-5][4]-1)*100;f['btc24h']=(bh[-1][4]/bh[-25][4]-1)*100
    f['hour']=dt.datetime.fromtimestamp(t,KST).hour;f['tick_pct']=tick(e)/e*100
    # ref staleness
    try:
        db=DBS.get(p['src'])
        if db:
            r=load.q(db,"select ref_at,target from positions where id=?",(p['id'],))[0]
            ra=dt.datetime.fromisoformat(r['ref_at']).timestamp()
            frame={'5m':300,'30m':1800,'60m':3600,'day':86400}[p['tf']]
            f['stale_h']=(t-(ra+frame))/3600;f['tgt_pct']=(float(r['target'])/e-1)*100
            ev=load.q(db,"select score,features_json from coin_trade_entry_evidence where position_id=?",(p['id'],))
            if ev:
                f['score']=float(ev[0]['score']) if ev[0]['score'] not in (None,'None') else None
                ft=json.loads(ev[0]['features_json'] or '{}')
                for k in ('body_pct','close_location','lower_wick_fraction','prior5_return_pct','range_pct'): f['ref_'+k]=ft.get(k)
    except Exception as ex: pass
    a=A.get((p['src'],p['id']))
    f['atr10']=a['atr'] if a else None
    f.update(src=p['src'],tf=p['tf'],id=p['id'],sym=p['symbol'],grp=group(p),ret=p['ret'],net=p['net'],final=p['final_reason'],hold=(p['exit_t']-p['entry_t'])/3600,entry_t=t)
    rows.append(f)
pickle.dump(rows,open('coinpat.pkl','wb'))
print(len(rows),collections.Counter((r['src'],r['tf'],r['grp']) for r in rows))
