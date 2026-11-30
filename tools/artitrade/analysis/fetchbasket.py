import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
WORK = os.environ.get("ARTITRADE_ANALYSIS_WORK", os.getcwd())     # scratch folder for downloaded candles / pickles (never inside the repository)
os.chdir(WORK)
import json,time,urllib.request,urllib.parse,datetime as dt,os,threading,sys
from concurrent.futures import ThreadPoolExecutor
pass
UTC=dt.timezone.utc;os.makedirs('basket',exist_ok=True);lock=threading.Lock();last=[0.0]
syms=sorted(f[:-5] for f in os.listdir('days'))
def get(params):
    for _ in range(5):
        with lock:
            w=0.12-(time.monotonic()-last[0])
            if w>0: time.sleep(w)
            last[0]=time.monotonic()
        try: return json.load(urllib.request.urlopen('https://api.upbit.com/v1/candles/minutes/60?'+urllib.parse.urlencode(params),timeout=20))
        except Exception: time.sleep(1)
def f(m):
    k='basket/%s.json'%m
    if os.path.exists(k): return
    rows=[];to=int(time.time())
    for _ in range(2):
        r=get({'market':m,'count':200,'to':dt.datetime.fromtimestamp(to,UTC).strftime('%Y-%m-%dT%H:%M:%SZ')}) or []
        rows+=r
        if not r: break
        to=min(int(dt.datetime.fromisoformat(x['candle_date_time_utc']).replace(tzinfo=UTC).timestamp()) for x in r)
    json.dump(sorted([[int(dt.datetime.fromisoformat(x['candle_date_time_utc']).replace(tzinfo=UTC).timestamp()),x['opening_price'],x['high_price'],x['low_price'],x['trade_price'],x['candle_acc_trade_price']] for x in rows]),open(k,'w'))
with ThreadPoolExecutor(8) as ex: list(ex.map(f,syms))
print(len(os.listdir('basket')),'symbols')
