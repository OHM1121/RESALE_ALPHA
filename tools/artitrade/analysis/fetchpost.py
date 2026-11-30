import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
WORK = os.environ.get("ARTITRADE_ANALYSIS_WORK", os.getcwd())     # scratch folder for downloaded candles / pickles (never inside the repository)
os.chdir(WORK)
import json,time,urllib.request,urllib.parse,datetime as dt,os,sys,threading
from concurrent.futures import ThreadPoolExecutor
pass
import load
P=[p for p in load.all_coin() if 'MARKET_SCORE_MINUS_10' in p['final_reason']]
print(len(P),'positions')
UTC=dt.timezone(dt.timedelta(0));os.makedirs('post',exist_ok=True);lock=threading.Lock();last=[0.0]
def get(path,params):
    for _ in range(5):
        with lock:
            w=0.12-(time.monotonic()-last[0])
            if w>0: time.sleep(w)
            last[0]=time.monotonic()
        try: return json.load(urllib.request.urlopen('https://api.upbit.com/v1/candles/'+path+'?'+urllib.parse.urlencode(params),timeout=20))
        except Exception: time.sleep(1)
iso=lambda t:dt.datetime.fromtimestamp(t,UTC).strftime('%Y-%m-%dT%H:%M:%SZ')
def f(p):
    k='post/%s_%s.json'%(p['src'],p['id'])
    if os.path.exists(k): return
    end=min(int(p['exit_t'])+72*3600,int(time.time()))
    m=get('minutes/60',{'market':p['symbol'],'count':74,'to':iso(end)}) or []
    json.dump(sorted([[int(dt.datetime.fromisoformat(r['candle_date_time_utc']).replace(tzinfo=UTC).timestamp()),r['opening_price'],r['high_price'],r['low_price'],r['trade_price']] for r in m]),open(k,'w'))
with ThreadPoolExecutor(6) as ex: list(ex.map(f,P))
print(len(os.listdir('post')))
