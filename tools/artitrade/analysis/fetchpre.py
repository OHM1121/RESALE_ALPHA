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
P=[p for p in load.all_coin() if not (p['src']=='coin_ma' and len(p['sells'])>20)]
UTC=dt.timezone.utc
os.makedirs('pre',exist_ok=True);lock=threading.Lock();last=[0.0]
def get(path,params):
    for _ in range(5):
        with lock:
            w=0.12-(time.monotonic()-last[0])
            if w>0: time.sleep(w)
            last[0]=time.monotonic()
        try: return json.load(urllib.request.urlopen('https://api.upbit.com/v1/candles/'+path+'?'+urllib.parse.urlencode(params),timeout=20))
        except Exception: time.sleep(1)
def conv(rows): return sorted([[int(dt.datetime.fromisoformat(r['candle_date_time_utc']).replace(tzinfo=UTC).timestamp()),r['opening_price'],r['high_price'],r['low_price'],r['trade_price'],r['candle_acc_trade_price']] for r in rows])
iso=lambda t:dt.datetime.fromtimestamp(t,UTC).strftime('%Y-%m-%dT%H:%M:%SZ')
def f(p):
    k='pre/%s_%s.json'%(p['src'],p['id'])
    if os.path.exists(k): return
    t=int(p['entry_t'])
    m1=[]
    for off in (0,200*60):
        r=get('minutes/1',{'market':p['symbol'],'count':200,'to':iso(t-off)}) or []
        m1+=r
    h1=get('minutes/60',{'market':p['symbol'],'count':72,'to':iso(t)}) or []
    json.dump({'m1':conv(m1),'h1':conv(h1)},open(k,'w'))
with ThreadPoolExecutor(8) as ex: list(ex.map(f,P))
# BTC 1h
if not os.path.exists('pre/btc_h1.json'):
    rows=[];to=int(time.time())
    for _ in range(6):
        r=get('minutes/60',{'market':'KRW-BTC','count':200,'to':iso(to)}) or []
        rows+=r
        to=min(int(dt.datetime.fromisoformat(x['candle_date_time_utc']).replace(tzinfo=UTC).timestamp()) for x in r)
    json.dump(conv(rows),open('pre/btc_h1.json','w'))
print(len(os.listdir('pre')))
