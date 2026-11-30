import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
WORK = os.environ.get("ARTITRADE_ANALYSIS_WORK", os.getcwd())     # scratch folder for downloaded candles / pickles (never inside the repository)
os.chdir(WORK)
import json,time,urllib.request,urllib.parse,os,sys,threading,datetime as dt
from concurrent.futures import ThreadPoolExecutor
pass
import load
P=[p for p in load.all_coin() if not (p['src']=='coin_ma' and len(p['sells'])>20)]
syms=sorted({p['symbol'] for p in P});print(len(syms),'symbols')
os.makedirs('days',exist_ok=True);lock=threading.Lock();last=[0.0]
def get(m):
    for _ in range(5):
        with lock:
            w=0.12-(time.monotonic()-last[0])
            if w>0: time.sleep(w)
            last[0]=time.monotonic()
        try: return json.load(urllib.request.urlopen('https://api.upbit.com/v1/candles/days?'+urllib.parse.urlencode({'market':m,'count':60}),timeout=20))
        except Exception: time.sleep(1)
def f(m):
    k='days/%s.json'%m
    if os.path.exists(k): return
    r=get(m)
    if r: json.dump([[x['candle_date_time_kst'],x['opening_price'],x['high_price'],x['low_price'],x['trade_price']] for x in r],open(k,'w'))
with ThreadPoolExecutor(8) as ex: list(ex.map(f,syms))
print(len(os.listdir('days')))
