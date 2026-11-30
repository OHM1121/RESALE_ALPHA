import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
WORK = os.environ.get("ARTITRADE_ANALYSIS_WORK", os.getcwd())     # scratch folder for downloaded candles / pickles (never inside the repository)
os.chdir(WORK)
import sqlite3,json,datetime as dt,collections
ROOT=os.environ.get('ARTITRADE_LEDGER_ROOT','/tmp/artitrade_ledger/').rstrip('/')+'/'
KST=dt.timezone(dt.timedelta(hours=9))
def q(db,sql,a=()):
    c=sqlite3.connect('file:%s?mode=ro&immutable=1'%(ROOT+db),uri=True); c.row_factory=sqlite3.Row
    return [dict(r) for r in c.execute(sql,a)]
def ts(s):
    return dt.datetime.fromisoformat(s).timestamp()
def coin_ledger(db,label,pos_table_extra=None):
    out=[]
    pos=q(db,"select * from positions where status='CLOSED'")
    for p in pos:
        ex=q(db,"select at,side,qty,price,fees,net_pnl,reason from executions where position_id=? order by at,id",(p['id'],))
        sells=[e for e in ex if e['side']=='SELL']
        if not sells: continue
        entry=float(p['entry']); qty0=float(p['qty0'])
        invested=entry*qty0+float(p['entry_fee'] or 0)
        net=sum(float(e['net_pnl'] or 0) for e in sells)
        out.append(dict(src=label,id=p['id'],tf=p['tf'],symbol=p['market'],entry_t=ts(p['entry_at']),entry=entry,qty0=qty0,invested=invested,
            exit_t=max(ts(e['at']) for e in sells),net=net,ret=net/invested*100,
            final_reason=sorted(sells,key=lambda e:e['at'])[-1]['reason'],reasons=[e['reason'] for e in sells],
            sells=[(ts(e['at']),float(e['price']),float(e['qty'])) for e in sells]))
    return out
def trend_positions():
    out=[]
    db='coin/trend/market_trend_wallet_v054.sqlite3'
    for p in q(db,"select * from positions where status='CLOSED'"):
        ex=q(db,"select at,side,qty,price,fees,net_pnl,reason from executions where position_id=? order by at,id",(p['id'],))
        sells=[e for e in ex if e['side']=='SELL']
        if not sells: continue
        entry=float(p['entry']); qty0=float(p['qty0']); invested=entry*qty0+float(p['entry_fee'] or 0)
        net=sum(float(e['net_pnl'] or 0) for e in sells)
        pl=json.loads(p['payload'] or '{}')
        out.append(dict(src='coin_trend',id=p['id'],tf=p['tf'],symbol=p['symbol'],entry_t=ts(p['entry_at']),entry=entry,qty0=qty0,invested=invested,exit_t=max(ts(e['at']) for e in sells),net=net,ret=net/invested*100,
            final_reason=sorted(sells,key=lambda e:e['at'])[-1]['reason'],reasons=[e['reason'] for e in sells],sells=[(ts(e['at']),float(e['price']),float(e['qty'])) for e in sells],
            rsi_first=pl.get('rsi_first_observed'),payload=pl))
    return out
def all_coin():
    return coin_ledger('coin/ma_epoch_v067/upbit_paper.sqlite3','coin_ma')+coin_ledger('coin/base/upbit_paper.sqlite3','coin_ref')+trend_positions()
if __name__=='__main__':
    P=all_coin()
    # drop fragmented PIEVERSE (id50 ma) 
    P=[p for p in P if not (p['src']=='coin_ma' and len(p['sells'])>20)]
    c=collections.Counter((p['src'],p['tf']) for p in P); print(c)
    tot=sum((p['exit_t']-p['entry_t'])/60 for p in P); print('positions',len(P),'hold minutes',round(tot))
    import statistics
    for k in sorted(c):
        xs=[p for p in P if (p['src'],p['tf'])==k]
        h=[(p['exit_t']-p['entry_t'])/3600 for p in xs]; r=[p['ret'] for p in xs]
        print(k,len(xs),'hold h med %.1f mean %.1f max %.1f'%(statistics.median(h),statistics.mean(h),max(h)),'ret mean %.2f med %.2f win %.0f%%'%(statistics.mean(r),statistics.median(r),100*sum(1 for x in r if x>0)/len(r)))
