import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
WORK = os.environ.get("ARTITRADE_ANALYSIS_WORK", os.getcwd())     # scratch folder for downloaded candles / pickles (never inside the repository)
os.chdir(WORK)
import sys,json,statistics,collections,datetime as dt
pass
import load
D='stock/ARTITRADE_D.sqlite3'
t14=lambda s:dt.datetime.strptime(s[:14],'%Y%m%d%H%M%S')
P=load.q(D,"select p.*,n.intent_json ij from positions p join nl1118_reference_positions n on n.position_id=p.id order by p.id")
def merged(code,a,b):
    m={}
    for r in load.q(D,"select ts,open,high,low,close,volume,0 tc from bars where code=? and frame='1m' and ts>=? and ts<=?",(code,a,b)): m[r['ts']]=dict(r)
    for r in load.q(D,"select ts,open,high,low,close,volume,tick_count tc from venue_minute_bars where code=? and ts>=? and ts<=?",(code,a,b)):
        o=m.get(r['ts'])
        if o: o['high']=max(o['high'],r['high']);o['low']=min(o['low'],r['low']);o['tc']=max(o['tc'],r['tc']);o['volume']=max(o['volume'],r['volume'])
        else: m[r['ts']]=dict(r)
    return [m[k] for k in sorted(m)]
rows=[]
for p in P:
    e=float(p['entry_price']);ets=p['entry_ts'];et=t14(ets)
    ex=load.q(D,"select ts,price,reason from executions where position_id=? and side='SELL' order by id",(p['id'],))
    last=ex[-1] if ex else None
    inv=e*p['entry_qty']+(p['entry_fee'] or 0)
    net=((p['sell_proceeds'] or 0)-(p['sell_costs'] or 0)-inv) if p['status']=='CLOSED' else None
    reason=last['reason'][:22] if last else 'OPEN'
    grp={'NL1118_PRE_FIRST_RETU':'RTE','NL1118_REFERENCE_HARD':'HARD'}.get(reason,'OTHER')
    mins=(t14(last['ts'])-et).total_seconds()/60 if last else None
    pre=merged(p['code'],(et-dt.timedelta(minutes=45)).strftime('%Y%m%d%H%M%S'),ets)
    post=merged(p['code'],ets,(et+dt.timedelta(minutes=30)).strftime('%Y%m%d%H%M%S'))
    def px(minutes_back):
        tgt=(et-dt.timedelta(minutes=minutes_back)).strftime('%Y%m%d%H%M%S')
        c=[r for r in pre if r['ts']<=tgt]
        return c[-1]['close'] if c else None
    d5=(e/px(5)-1)*100 if px(5) else None; d15=(e/px(15)-1)*100 if px(15) else None; d30=(e/px(30)-1)*100 if px(30) else None
    fillbar=[r for r in pre+post if r['ts'][:12]==ets[:12]]
    fb=fillbar[0] if fillbar else None
    # first minute after fill whose high>entry (bounce) 
    bounce=None;maxup=0
    for r in post:
        if r['ts']>ets[:12]+'59' and r['high']>e:
            bounce=(t14(r['ts'])-et).total_seconds()/60;break
    up30=max([(r['high']/e-1)*100 for r in post if r['ts']>ets] or [0])
    # time since evening session start
    h=int(ets[8:10])*60+int(ets[10:12])
    rows.append(dict(id=p['id'],name=p['name'],tf=p['tf'],ets=ets,hm=h,mins_to_exit=mins,grp=grp,reason=reason,net=net,inv=inv,d5=d5,d15=d15,d30=d30,fvol=fb['volume'] if fb else None,ftc=fb['tc'] if fb else None,
        fill_low_eq=(fb['low']<=e) if fb else None,bounce=bounce,up30=up30,seen=json.loads(p['ij']).get('seen_above_entry')))
import pickle;pickle.dump(rows,open('entryq.pkl','wb'))
for r in rows: print(r['id'],r['name'][:5],r['ets'][8:12],r['grp'],'exit %s min'%(('%.0f'%r['mins_to_exit']) if r['mins_to_exit'] is not None else '-'),'net %s'%(('%.0f'%r['net']) if r['net'] is not None else '-'),'d5 %s d15 %s d30 %s'%tuple(('%+.1f'%v if v is not None else '-') for v in (r['d5'],r['d15'],r['d30'])),'fillvol',r['fvol'],'ticks',r['ftc'],'bounce',r['bounce'],'up30 %+.1f'%r['up30'])
