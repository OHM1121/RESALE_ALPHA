import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
WORK = os.environ.get("ARTITRADE_ANALYSIS_WORK", os.getcwd())     # scratch folder for downloaded candles / pickles (never inside the repository)
os.chdir(WORK)
import sys,json,statistics,datetime as dt,collections
pass
import load
KST=dt.timezone(dt.timedelta(hours=9))
P=[p for p in load.all_coin() if not (p['src']=='coin_ma' and len(p['sells'])>20)]
days={}
def atr10(sym,entry_t):
    if sym not in days: days[sym]=json.load(open('days/%s.json'%sym))
    d=sorted(days[sym])
    day0=dt.datetime.fromtimestamp(entry_t,KST).replace(hour=0,minute=0,second=0,microsecond=0)
    # Upbit day starts 09:00 KST; the day containing entry started at 09:00 of that day (or previous day if before 09:00)
    e=dt.datetime.fromtimestamp(entry_t,KST)
    start=e.replace(hour=9,minute=0,second=0,microsecond=0)
    if e<start: start-=dt.timedelta(days=1)
    prior=[x for x in d if x[0][:19]<start.strftime('%Y-%m-%dT%H:%M:%S')][-10:]
    if len(prior)<8: return None
    return statistics.mean((x[2]-x[3])/x[4]*100 for x in prior)
rows=[]
for p in P:
    try: c=json.load(open('candles/%s_%s.json'%(p['src'],p['id'])))
    except: continue
    lim=p['entry_t']+72*3600
    lows=[r[3] for r in c if p['entry_t']<=r[0]<=lim]
    mae=(min(lows)/p['entry']-1)*100 if lows else None
    p['atr']=atr10(p['symbol'],p['entry_t']);p['mae']=mae
    rows.append(p)
print(len(rows),'with atr',sum(1 for r in rows if r['atr'] is not None))
def summ(lab,s):
    if not s: print(lab,0);return
    n=[r['net'] for r in s];w=[r for r in s if r['net']>0]
    print('%-22s n=%3d  수익 %3d (%.0f%%)  평균 %+.2f%%  합계 %+10.0f원  MAE72<=-10%%: %d (%.0f%%)'%(lab,len(s),len(w),100*len(w)/len(s),statistics.mean(r['ret'] for r in s),sum(n),sum(1 for r in s if r['mae'] is not None and r['mae']<=-10),100*sum(1 for r in s if r['mae'] is not None and r['mae']<=-10)/len(s)))
R=[r for r in rows if r['atr'] is not None]
summ('코인 전체',R)
for lo,hi in ((0,5),(5,8),(8,10),(10,12),(12,15),(15,99)):
    summ('ATR10 %d~%d%%'%(lo,hi),[r for r in R if lo<=r['atr']<hi])
summ('ATR10>=10%',[r for r in R if r['atr']>=10]);summ('ATR10<10%',[r for r in R if r['atr']<10])
print('--- 전략별')
for key in sorted({(r['src'],r['tf']) for r in R}):
    s=[r for r in R if (r['src'],r['tf'])==key]
    a=[r for r in s if r['atr']>=10];b=[r for r in s if r['atr']<10]
    if len(s)>=6:
        print(key,'n',len(s),'| ATR>=10: n=%d 평균 %+.2f%% 수익%d | <10: n=%d 평균 %+.2f%% 수익%d'%(len(a),statistics.mean([r['ret'] for r in a]) if a else float('nan'),sum(1 for r in a if r['net']>0),len(b),statistics.mean([r['ret'] for r in b]) if b else float('nan'),sum(1 for r in b if r['net']>0)))
import pickle;pickle.dump([{k:v for k,v in r.items() if k in('src','id','tf','symbol','entry_t','ret','net','atr','mae','final_reason')} for r in rows],open('coinatr.pkl','wb'))
