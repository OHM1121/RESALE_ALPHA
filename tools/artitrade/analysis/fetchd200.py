import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
WORK = os.environ.get("ARTITRADE_ANALYSIS_WORK", os.getcwd())     # scratch folder for downloaded candles / pickles (never inside the repository)
os.chdir(WORK)
import json,time,urllib.request,urllib.parse,os,sys,threading
from concurrent.futures import ThreadPoolExecutor
os.makedirs('d200',exist_ok=True);lock=threading.Lock();last=[0.0]
syms=sorted(f[:-5] for f in os.listdir('days'))
if 'KRW-BTC' not in syms: syms.append('KRW-BTC')
def get(m):
    for _ in range(5):
        with lock:
            w=0.12-(time.monotonic()-last[0])
            if w>0: time.sleep(w)
            last[0]=time.monotonic()
        try: return json.load(urllib.request.urlopen('https://api.upbit.com/v1/candles/days?'+urllib.parse.urlencode({'market':m,'count':200}),timeout=20))
        except Exception: time.sleep(1)
def f(m):
    k='d200/%s.json'%m
    if os.path.exists(k): return
    r=get(m)
    if r: json.dump(sorted([[x['candle_date_time_kst'],x['opening_price'],x['high_price'],x['low_price'],x['trade_price']] for x in r]),open(k,'w'))
with ThreadPoolExecutor(8) as ex: list(ex.map(f,syms))
print(len(os.listdir('d200')))
