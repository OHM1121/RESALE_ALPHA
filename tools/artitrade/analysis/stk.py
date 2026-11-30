import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
WORK = os.environ.get("ARTITRADE_ANALYSIS_WORK", os.getcwd())     # scratch folder for downloaded candles / pickles (never inside the repository)
os.chdir(WORK)
import sys,statistics,datetime as dt
pass
import load
D='stock/ARTITRADE_D.sqlite3'
def t(s): return dt.datetime.strptime(s[:14],'%Y%m%d%H%M%S')
P=load.q(D,"select id,tf,code,name,entry_ts,entry_price,entry_qty,exit_first_target ft,closed_ts from positions where status='CLOSED'")
out=[]
for p in P:
    ex=load.q(D,"select ts,price,reason from executions where position_id=? and side='SELL' order by id desc limit 1",(p['id'],))[0]
    if not ex['reason'].startswith('NL1118_PRE_FIRST_RETURN'): continue
    bars={}
    for r in load.q(D,"select ts,high,low,close from bars where code=? and frame='1m' and ts>?",(p['code'],ex['ts'])): bars[r['ts']]=(r['high'],r['low'],r['close'])
    for r in load.q(D,"select ts,high,low,close from venue_minute_bars where code=? and ts>?",(p['code'],ex['ts'])):
        o=bars.get(r['ts']); 
        bars[r['ts']]=(max(r['high'],o[0]) if o else r['high'],min(r['low'],o[1]) if o else r['low'],r['close'])
    ks=sorted(bars)
    low=None;lowts=None;hit=None;e=p['entry_price']
    for k in ks:
        h,l,c=bars[k]
        if low is None or l<low: low,lowts=l,k
        if h>=p['ft']: hit=k;break
    # low before hit (low updated through hit minute; use min before the hit minute inclusive) 
    out.append(dict(id=p['id'],tf=p['tf'],name=p['name'],e=e,ft=p['ft'],ets=p['entry_ts'],xts=ex['ts'],xp=ex['price'],
        n=len(ks),last=ks[-1] if ks else None,hit=hit,low=low,lowts=lowts,ftpct=(p['ft']/e-1)*100,
        lowpct=((low/e-1)*100 if low else None),xpct=(ex['price']/e-1)*100,lastclose=(bars[ks[-1]][2]/e-1)*100 if ks else None))
import json;json.dump(out,open('stk.json','w'),ensure_ascii=False)
for o in out:
    hh=''
    if o['hit']: hh='%.1fh'%((t(o['hit'])-t(o['xts'])).total_seconds()/3600)
    print(o['id'],o['tf'],o['name'][:6],'entry',o['ets'][4:12],'exit',o['xts'][4:12],'x%+.1f%%'%o['xpct'],'ft%+.1f%%'%o['ftpct'],'low%+.1f%%'%(o['lowpct'] or 0),(o['lowts'] or '')[4:12],'HIT',(o['hit'] or '-')[4:12],hh,'bars',o['n'],'last',(o['last'] or '')[4:12],'lastcl%+.1f%%'%(o['lastclose'] or 0))
