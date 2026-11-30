import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
WORK = os.environ.get("ARTITRADE_ANALYSIS_WORK", os.getcwd())     # scratch folder for downloaded candles / pickles (never inside the repository)
os.chdir(WORK)
import sys,json,math,datetime as dt,statistics
pass
import load
D='stock/ARTITRADE_D.sqlite3'
FS,SS=.30,.35
SECOND={'5m':.02,'30m':.02,'60m':.025,'day':.03};TRAIL={'5m':.025,'30m':.03,'60m':.03,'day':.04}
SELL_COST=0.00215
t14=lambda s:dt.datetime.strptime(s[:14],'%Y%m%d%H%M%S')
def bars(code,after):
    b={}
    for r in load.q(D,"select ts,open,high,low,close from bars where code=? and frame='1m' and ts>=?",(code,after)): b[r['ts']]=[r['open'],r['high'],r['low'],r['close']]
    for r in load.q(D,"select ts,open,high,low,close from venue_minute_bars where code=? and ts>=?",(code,after)):
        o=b.get(r['ts'])
        if o: o[1]=max(o[1],r['high']);o[2]=min(o[2],r['low'])
        else: b[r['ts']]=[r['open'],r['high'],r['low'],r['close']]
    return [(k,)+tuple(b[k]) for k in sorted(b)]
def pos_list():
    out=[]
    for p in load.q(D,"select p.*,n.intent_json ij from positions p join nl1118_reference_positions n on n.position_id=p.id where p.status='CLOSED'"):
        ij=json.loads(p['ij']);out.append((p,ij))
    return out
def sim(p,ij,mode,grace=0,arm=0.0,stop_pct=None,cache={}):
    e=float(p['entry_price']);q0=int(p['entry_qty']);first=ij['first'];stop=ij['stop'];frame=p['tf']
    second=ij['second'];trail=ij['trail']
    if stop_pct: stop=max(stop,e*(1-stop_pct))
    k=(p['code'],p['entry_ts'])
    if k not in cache: cache[k]=bars(p['code'],p['entry_ts'])
    bs=cache[k]
    q1=max(1,min(q0,math.ceil(q0*FS)));q2=max(0,min(q0-q1,math.ceil(q0*SS)))
    qty=q0;stage=0;cash=-(e*q0+(p['entry_fee'] or 0));seen=False;armed=False;peak=e;et=t14(p['entry_ts']);reason=None;lastt=None
    def sell(price,n):
        nonlocal cash,qty
        cash+=price*n*(1-SELL_COST);qty-=n
    for ts,o,h,l,c in bs:
        if ts<=p['entry_ts']: continue
        lastt=ts;mins=(t14(ts)-et).total_seconds()/60
        # hard stop first (conservative)
        if l<=stop:
            sell(min(stop,o),qty);reason='HARD';break
        if stage==0:
            ruleon=(mode!='none') and mins>=grace
            if mode in ('at','grace','grace2'):
                # any tick above entry arms (bar high > entry)
                if h>e and (mode!='grace2' or mins>=grace): seen=True
                if ruleon and seen and l<=e and not (o<=e and False):
                    # ordering ambiguity: if bar opens above entry or high came first -> exit at entry (or open if gap below)
                    if seen: sell(min(e,o) if o<e else e,qty);reason='RTE';break
            elif mode=='arm':
                if h>=e*(1+arm): armed=True
                if armed and l<=e: sell(min(e,o),qty);reason='RTE';break
            if h>=first:
                sell(max(first,o) if o>first else first,q1);stage=1;reason='TP1'
                if l<=e*1.01 and False: pass
        if stage==1:
            lvl=e*1.01
            if reason=='TP1' and h>=first: # same bar as TP1: check stop after
                if l<=lvl and l<first: pass
            if l<=lvl and not (ts and False):
                sell(min(lvl,o) if o<lvl else lvl,qty);reason='AF1';break
            if h>=second:
                n=min(q2,qty);sell(max(second,o) if o>second else second,n);stage=2;peak=max(h,second)
        elif stage==2:
            peak=max(peak,h)
            if l<=first: sell(min(first,o),qty);reason='FLOOR';break
            if l<=peak*(1-trail): sell(peak*(1-trail),qty);reason='TRAIL';break
    mark=False
    if qty>0:
        last=bs[-1][4] if bs else e
        cash+=last*qty*(1-SELL_COST);qty=0;mark=True;reason=(reason or '')+'|OPEN'
    inv=e*q0+(p['entry_fee'] or 0)
    return cash/inv*100,cash,reason,mark
if __name__=='__main__':
    P=pos_list()
    # validation vs ledger
    act=[];simA=[]
    for p,ij in P:
        inv=p['entry_price']*p['entry_qty']+(p['entry_fee'] or 0)
        a=((p['sell_proceeds'] or 0)-(p['sell_costs'] or 0)-inv)/inv*100
        s,c,r,m=sim(p,ij,'at')
        ex=load.q(D,"select reason from executions where position_id=? and side='SELL' order by id desc limit 1",(p['id'],))[0]['reason'][:24]
        act.append(a);simA.append(s);print(p['id'],p['tf'],'actual %+.2f%% %s | simA %+.2f%% %s'%(a,ex,s,r))
    print('actual mean %.2f sim mean %.2f'%(statistics.mean(act),statistics.mean(simA)))
