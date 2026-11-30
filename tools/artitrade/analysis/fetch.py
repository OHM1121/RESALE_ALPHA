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
os.makedirs('candles',exist_ok=True)
lock=threading.Lock(); last=[0.0]
def get(params):
    for _ in range(5):
        with lock:
            w=0.12-(time.monotonic()-last[0])
            if w>0: time.sleep(w)
            last[0]=time.monotonic()
        try:
            return json.load(urllib.request.urlopen('https://api.upbit.com/v1/candles/minutes/1?'+urllib.parse.urlencode(params),timeout=20))
        except Exception as e:
            time.sleep(1.0)
    return None
def fetch(p):
    key='candles/%s_%s.json'%(p['src'],p['id'])
    if os.path.exists(key): return
    start=p['entry_t']-120; end=p['exit_t']+12*3600
    rows=[]; to=end
    while to>start:
        page=get({'market':p['symbol'],'count':200,'to':dt.datetime.fromtimestamp(to,UTC).strftime('%Y-%m-%dT%H:%M:%SZ')})
        if not page: break
        rows+=page
        oldest=min(dt.datetime.fromisoformat(r['candle_date_time_utc']).replace(tzinfo=UTC).timestamp() for r in page)
        if oldest>=to: break
        to=oldest
    out=[[int(dt.datetime.fromisoformat(r['candle_date_time_utc']).replace(tzinfo=UTC).timestamp()),r['opening_price'],r['high_price'],r['low_price'],r['trade_price'],r['candle_acc_trade_volume']] for r in rows]
    out.sort()
    json.dump(out,open(key,'w'))
with ThreadPoolExecutor(10) as ex: list(ex.map(fetch,P))
print('done',len(os.listdir('candles')))
