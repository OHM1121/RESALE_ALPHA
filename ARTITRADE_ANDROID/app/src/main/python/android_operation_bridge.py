"""Android operating-account adapter for ARTITRADE.

Only operating capital and maximum-holding controls are changed here.
Strategy thresholds/state transitions are untouched.

Account structure follows the latest extracted EXEs exactly:
- stock AT/reference: 5m / 30m / 60m / day independent wallets
- stock MA: 5m / 30m / 60m / day independent accounts
- stock CLOSE: one account
- stock GMO: one account
- coin reference: 5m / 30m / 60m / day independent wallets
- coin MA: 5m / 30m / 60m / day independent wallets
"""
from __future__ import annotations
import json, os, threading
from datetime import datetime, timezone, timedelta
from dataclasses import replace
from pathlib import Path

import android_live_bridge as core
import strategy_pause_v0730 as pause

FRAMES=('5m','30m','60m','day')
DEFAULT_SEED=2_000_000
DEFAULT_MAX=4
# 0.4.4: 유니파이드 전략 (slots fixed by its rules: spot 8 + perpetual 6) and 뉴스매매 have a seed of their own in 계좌 설정
UNIFIED_DEFAULT={'seed':8_000_000,'max_positions':14}
NEWS_DEFAULT={'seed':2_000_000,'max_positions':5}
# 실전 (owner 2027-01-02) '계좌 내 모든 시드 활용': a strategy marked all_cash runs with the cash of the real account instead of its typed seed.
# The typed seed stays in the settings file and counts again when the mark is taken off; what it runs with now is kept in CASH_FILE.
CASH_FILE='LIVE_CASH_SEEDS.json'
CASH_KEYS={'ma':'stock','trend':'stock','close':'stock','gmo':'stock','news':'stock','unified':'coin'}
# 실전: MA and 마켓트렌드 have one seed and one number of positions like every other strategy, no time frames (strategy_pause_v0730.SIGNALS). The first values are the sums of what the owner ran in the paper program.
LIVE=pause.LIVE
LIVE_DEFAULT={'ma':{'seed':2_000_000,'max_positions':10},'trend':{'seed':6_000_000,'max_positions':19}}
SETTINGS_LOCK=threading.RLock()


def _now_kst():
    return datetime.now(timezone(timedelta(hours=9))).isoformat(timespec='seconds')


def _frame_defaults():
    return {tf:{'seed':DEFAULT_SEED,'max_positions':DEFAULT_MAX} for tf in FRAMES}


def _defaults():
    return {
      'stock':{
        'at':{'frames':_frame_defaults()},
        'ma':dict(LIVE_DEFAULT['ma']) if LIVE else {'frames':_frame_defaults()},
        'close':{'seed':DEFAULT_SEED,'max_positions':DEFAULT_MAX},
        'gmo':{'seed':DEFAULT_SEED,'max_positions':DEFAULT_MAX},
        'trend':dict(LIVE_DEFAULT['trend']) if LIVE else {'frames':_frame_defaults()},
        'news':dict(NEWS_DEFAULT),
      },
      'coin':{
        'unified':dict(UNIFIED_DEFAULT),
        'general':{'frames':_frame_defaults()},
        'ma':{'frames':_frame_defaults()},
        'trend':{'frames':_frame_defaults()},
      },
    }


def _path(rt=None):
    r=rt or getattr(core,'_RUNTIME',None)
    base=Path(r.root if r is not None else Path.home()/'.artitrade_android')
    return base/'ANDROID_OPERATION_V074.json'


def _read_pair(raw, where):
    if not isinstance(raw,dict):raw={}
    try:
        seed=int(raw.get('seed',DEFAULT_SEED))
        maxp=int(raw.get('max_positions',DEFAULT_MAX))
    except (TypeError,ValueError) as exc:
        raise ValueError(where+' 운용값은 정수여야 합니다') from exc
    if not 10_000<=seed<=2_000_000_000:
        raise ValueError(where+' 시드는 1만원~20억원 범위여야 합니다')
    if not 1<=maxp<=100:
        raise ValueError(where+' 최대보유는 1~100 범위여야 합니다')
    return {'seed':seed,'max_positions':maxp}


def _frames(raw, where):
    # Migration: v0.7.4/v0.7.5 stored one seed/max pair for the whole strategy.
    if not isinstance(raw,dict):raw={}
    raw_frames=raw.get('frames')
    if not isinstance(raw_frames,dict):
        one=_read_pair(raw,where)
        return {tf:dict(one) for tf in FRAMES}
    return {tf:_read_pair(raw_frames.get(tf,{}),where+'/'+tf) for tf in FRAMES}


def _signals_pair(stock,sid):
    raw=stock.get(sid) or (LIVE_DEFAULT[sid] if LIVE else {})
    return _read_pair(raw,'stock/'+sid) if LIVE else {'frames':_frames(raw,'stock/'+sid)}


def _each(cfg):
    """One seed of 실전 in the shape the wallets want: the same numbers in every row (the rows of 마켓트렌드 are one wallet, MA buys with one of them)."""
    return cfg if 'frames' in cfg else {'frames':{tf:{'seed':cfg['seed'],'max_positions':cfg['max_positions']} for tf in FRAMES}}


def _validate(data):
    if not isinstance(data,dict):data={}
    stock=data.get('stock',{}) if isinstance(data.get('stock',{}),dict) else {}
    coin=data.get('coin',{}) if isinstance(data.get('coin',{}),dict) else {}
    out={
      'stock':{
        'at':{'frames':_frames(stock.get('at',{}),'stock/at')},
        'ma':_signals_pair(stock,'ma'),
        'close':_read_pair(stock.get('close',{}),'stock/close'),
        'gmo':_read_pair(stock.get('gmo',{}),'stock/gmo'),
        'trend':_signals_pair(stock,'trend'),
        'news':_read_pair(stock.get('news') or NEWS_DEFAULT,'stock/news'),
      },
      'coin':{
        'unified':dict(_read_pair(coin.get('unified') or UNIFIED_DEFAULT,'coin/unified'),max_positions=UNIFIED_DEFAULT['max_positions']),
        'general':{'frames':_frames(coin.get('general',{}),'coin/general')},
        'ma':{'frames':_frames(coin.get('ma',{}),'coin/ma')},
        'trend':{'frames':_frames(coin.get('trend',{}),'coin/trend')},
      },
    }
    for sid,market in CASH_KEYS.items():
        raw=(stock if market=='stock' else coin).get(sid)
        if isinstance(raw,dict) and raw.get('all_cash') is True:out[market][sid]['all_cash']=True
    return out


def _load(rt=None):
    p=_path(rt)
    if not p.exists():return _defaults()
    # Never silently replace user capital/position limits after a partial
    # write, invalid JSON, permission failure, or unrecognized saved schema.
    try:
        raw=json.loads(p.read_text(encoding='utf-8'))
        if not isinstance(raw,dict) or not isinstance(raw.get('stock'),dict) or not isinstance(raw.get('coin'),dict):
            raise ValueError('operating settings must contain stock and coin')
        return _validate(raw)
    except (OSError,UnicodeError,ValueError,TypeError) as error:
        raise ValueError('OPERATION_SETTINGS_INVALID_PRESERVED: '+type(error).__name__) from error


def _save(rt,data):
    checked=_validate(data);p=_path(rt);p.parent.mkdir(parents=True,exist_ok=True)
    tmp=p.with_suffix('.tmp')
    tmp.write_text(json.dumps(checked,ensure_ascii=False,indent=2),encoding='utf-8')
    os.replace(tmp,p)
    return checked


def _apply_at(rt,cfg):
    import d_v19_portfolio as v19
    frames=cfg['frames']
    v19.MAX_POSITIONS_BY_TF={tf:int(frames[tf]['max_positions']) for tf in FRAMES}
    v19.MAX_SYMBOL_WON_BY_TF={
        tf:max(10_000,int(frames[tf]['seed'])//max(1,int(frames[tf]['max_positions'])))
        for tf in FRAMES
    }
    store=rt.stock_runner.store
    with store.lock,store.connect() as c:
        tables={r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
        if 'v19_accounts' not in tables:
            return {'applied':True,'wallet':'engine_constants_only','frames':frames}
        c.execute('''CREATE TABLE IF NOT EXISTS v19_seed_allocations(
           tf TEXT PRIMARY KEY,target_seed INTEGER NOT NULL,changed_at TEXT NOT NULL)''')
        c.execute('''CREATE TABLE IF NOT EXISTS v19_seed_adjustment_audit(
           id INTEGER PRIMARY KEY AUTOINCREMENT,tf TEXT NOT NULL,at TEXT NOT NULL,
           before_seed INTEGER NOT NULL,after_seed INTEGER NOT NULL,delta INTEGER NOT NULL,
           cash_before INTEGER NOT NULL,cash_after INTEGER NOT NULL,reason TEXT NOT NULL)''')
        rows={r['tf']:r for r in c.execute('SELECT tf,cash FROM v19_accounts').fetchall()}
        changes=[]
        for tf in FRAMES:
            r=rows.get(tf)
            if r is None:raise ValueError('기준봉 '+tf+' 계좌가 없습니다')
            old=c.execute('SELECT target_seed FROM v19_seed_allocations WHERE tf=?',(tf,)).fetchone()
            prev=int(old[0]) if old else DEFAULT_SEED
            target=int(frames[tf]['seed'])
            before=int(r['cash']);delta=target-prev;after=before+delta
            if after<0:raise ValueError('기준봉 '+tf+' 계좌 잔여현금 부족: 시드 감소 불가')
            changes.append((tf,prev,target,before,delta,after))
        now=_now_kst()
        for tf,prev,target,before,delta,after in changes:
            if delta:
                c.execute('UPDATE v19_accounts SET cash=?,last_update=? WHERE tf=?',(after,now,tf))
                c.execute('INSERT INTO v19_seed_adjustment_audit(tf,at,before_seed,after_seed,delta,cash_before,cash_after,reason) VALUES(?,?,?,?,?,?,?,?)',
                          (tf,now,prev,target,delta,before,after,'ANDROID_USER_SEED_CHANGE'))
            c.execute('INSERT INTO v19_seed_allocations(tf,target_seed,changed_at) VALUES(?,?,?) ON CONFLICT(tf) DO UPDATE SET target_seed=excluded.target_seed,changed_at=excluded.changed_at',
                      (tf,target,now))
    return {'applied':True,'frames':frames,'per_symbol_limit':dict(v19.MAX_SYMBOL_WON_BY_TF)}


def _apply_stock_ma(rt,cfg):
    frames=cfg['frames']
    values={}
    for tf in FRAMES:
        values[tf+'_seed']=int(frames[tf]['seed'])
        values[tf+'_max_positions']=int(frames[tf]['max_positions'])
    rt.stock_runner.ma.settings(values)
    return {'applied':True,'frames':frames}


def _compound_root(rt):
    return _path(rt).parent


def _apply_gmo(rt,cfg):
    import wallet_compound_v151 as wc
    gmo=rt.stock_runner.gmo;seed=int(cfg['seed']);maxp=int(cfg['max_positions'])
    root=_compound_root(rt)
    with gmo._lock:
        eng=gmo.engine
        base_now=wc.base_of(root,'stock.gmo',eng.cfg.seed)         # 1.5.1: the engine seed carries seed + realized profit; the configured part is remembered
        delta=float(seed)-float(base_now)
        if float(eng.cash)+delta<-0.00001:
            raise ValueError('수급매매 잔여현금 부족: 시드 감소 불가')
        if abs(delta)>0.001:eng.cash+=delta
        extra=wc.extra_won(getattr(eng,'realized',0.0))
        eng.cfg=replace(eng.cfg,seed=float(seed+extra),max_positions=maxp,fraction_per_position=1.0/maxp)
        wc.remember(root,'stock.gmo',seed,extra)
        gmo._persist(True)
    return {'applied':True,'seed':seed,'max_positions':maxp,'compound_extra':extra}


def refresh_compounding(rt):
    """1.5.1: re-read each wallet's realized net profit and move its buy limit (never the cash). Returns what changed."""
    import wallet_compound_v151 as wc
    changed={}
    try:
        gmo=rt.stock_runner.gmo;root=_compound_root(rt)
        with gmo._lock:
            eng=gmo.engine
            base=wc.base_of(root,'stock.gmo',eng.cfg.seed)
            extra=wc.extra_won(getattr(eng,'realized',0.0))
            if int(eng.cfg.seed)!=base+extra:
                eng.cfg=replace(eng.cfg,seed=float(base+extra))
                wc.remember(root,'stock.gmo',base,extra)
                gmo._persist(True)
                changed['stock.gmo']={'base_seed':base,'extra':extra,'per_symbol_limit':(base+extra)//max(1,int(eng.cfg.max_positions))}
    except Exception as exc:
        changed['error']=type(exc).__name__+': '+str(exc)[:160]
    try:
        cur=((getattr(rt,'close_store',None) and rt.close_store.settings()) or {}).get('CLOSE',{})
        if cur:
            want=wc.per_symbol_limit(int(cur['seed']),_close_realized(rt),int(cur['max_positions']))
            if int(cur.get('max_symbol_won',0))!=want:
                rt.close_store.update_setting('CLOSE',int(cur['seed']),int(cur['max_positions']),want,int(cur.get('enabled',1)))
                changed['stock.close']={'per_symbol_limit':want}
    except Exception as exc:
        changed['error_close']=type(exc).__name__+': '+str(exc)[:160]
    try:
        cma=getattr(rt,'coin_ma_ledger',None)
        if cma is not None and hasattr(cma,'snapshot') and hasattr(cma,'save_allocation'):
            root=_compound_root(rt)
            snap=cma.snapshot() or {}
            accts={str(a.get('tf') or ''):a for a in (snap.get('accounts') or []) if isinstance(a,dict)}
            frames_payload={}; touched=False
            for tf in FRAMES:
                a=accts.get(tf)
                if not a: continue
                cur_alloc=int(float(a.get('allocated_krw') or a.get('seed') or 0))
                maxp=max(1,int(a.get('max_positions') or 1))
                realized=float(a.get('realized_pnl') or 0.0)
                if cur_alloc<=0: continue
                base=wc.base_of(root,f'coin.ma.{tf}',cur_alloc)
                extra=wc.extra_won(realized)
                want_alloc=base+extra
                frames_payload[tf]={'allocated_krw':want_alloc,'max_positions':maxp}
                if cur_alloc!=want_alloc:
                    wc.remember(root,f'coin.ma.{tf}',base,extra)
                    touched=True
            if touched and frames_payload:
                cma.save_allocation({'frames':frames_payload})
                changed['coin.ma']={tf:v['allocated_krw'] for tf,v in frames_payload.items()}
    except Exception as exc:
        changed['error_coin_ma']=type(exc).__name__+': '+str(exc)[:160]
    return changed


def _close_realized(rt):
    try:return int((rt.close_store.wallets().get('CLOSE') or {}).get('realized') or 0)
    except Exception:return 0


def _apply_close(rt,cfg):
    import wallet_compound_v151 as wc
    old=(rt.close_store.settings() or {}).get('CLOSE',{})
    seed=int(cfg['seed']);maxp=int(cfg['max_positions'])
    # 1.5.1: the wallet seed stays the configured seed (cash untouched); only the per-symbol limit follows seed + realized net profit
    rt.close_store.update_setting('CLOSE',seed,maxp,wc.per_symbol_limit(seed,_close_realized(rt),maxp),int(old.get('enabled',1)))
    return {'applied':True,'seed':seed,'max_positions':maxp,'compound_extra':wc.extra_won(_close_realized(rt))}


def _apply_coin(ledger,cfg):
    frames=cfg['frames']
    payload={'frames':{
        tf:{'allocated_krw':int(frames[tf]['seed']),'max_positions':int(frames[tf]['max_positions'])}
        for tf in FRAMES
    }}
    ledger.save_allocation(payload)
    return {'applied':True,'frames':frames}


def _cash_won(rt):
    try:raw=json.loads((_path(rt).parent/CASH_FILE).read_text(encoding='utf-8'))
    except (OSError,ValueError):return {}
    return {k:int(v) for k,v in raw.items() if k in CASH_KEYS and isinstance(v,int)} if isinstance(raw,dict) else {}


def _keep_cash_won(rt,wons):
    p=_path(rt).parent/CASH_FILE;tmp=p.with_suffix('.tmp')
    tmp.write_text(json.dumps(wons),encoding='utf-8');os.replace(tmp,p)


def _wallet(rt,sid):
    """(seed, idle cash, realized) of one 실전 wallet as the engine holds it now."""
    if sid=='ma':
        w=rt.stock_runner.ma.snapshot()['wallets'][pause.SIGNALS['ma'][0]];return int(w['seed']),int(w['cash']),int(w['realized'] or 0)
    if sid=='trend':
        with rt.market_trend.standalone_wallet._connect('stock') as c:
            rows=[r for r in c.execute('SELECT tf,seed,cash,realized FROM accounts').fetchall() if r['tf'] in pause.SIGNALS['trend']]
            return int(rows[0]['seed']),int(rows[0]['cash']),sum(int(r['realized']) for r in rows)
    if sid=='close':
        w=rt.close_store.wallets()['CLOSE'];return int(w['seed']),int(w['cash']),int(w['realized'] or 0)
    if sid=='gmo':
        import wallet_compound_v151 as wc
        eng=rt.stock_runner.gmo.engine
        return wc.base_of(_compound_root(rt),'stock.gmo',eng.cfg.seed),int(eng.cash),int(getattr(eng,'realized',0) or 0)
    return 0,0,0


def _with_cash(rt,data,wons):
    """The settings the engine runs with, {strategy: the won its order sizes are made from}, [strategies back at their typed seed].
    wons: {strategy: cash in the real account + what it has at work}. No wallet goes below what is invested in it, so a strategy whose mark was taken off returns to its typed seed as it sells."""
    out,base,back=json.loads(json.dumps(data)),{},[]
    fit=lambda v:max(10_000,min(2_000_000_000,int(v)))
    for sid,won in wons.items():
        market=CASH_KEYS[sid];node=out[market][sid];marked=bool(node.get('all_cash'))
        if sid=='unified':
            if marked:node['money'],base[sid]=fit(won),fit(won)
            else:
                import unified_v042 as unified
                least=unified.least_seed(rt.root);node['seed']=max(node['seed'],least)
                if node['seed']==data[market][sid]['seed']:back.append(sid)
            continue
        seed,cash,real=_wallet(rt,sid)
        if marked:node['seed']=won+max(0,-real) if sid in pause.SIGNALS else won-real      # what was earned or lost is in the wallet's cash already; MA and 마켓트렌드 size from the seed alone
        node['seed']=fit(max(node['seed'],seed-cash))
        if marked:base[sid]=node['seed']+(0 if sid in pause.SIGNALS else max(0,real))
        elif node['seed']==data[market][sid]['seed']:back.append(sid)
    return out,base,back


def follow_cash(wons):
    """Called by the real-order part about once a minute with {strategy: won} for the marked strategies. Small changes are left alone. Returns {strategy: {'won': size basis}}."""
    rt=getattr(core,'_RUNTIME',None)
    if rt is None:return {}
    with SETTINGS_LOCK:
        data,old=_load(rt),_cash_won(rt);new=dict(old)
        for sid,won in wons.items():
            if sid in CASH_KEYS and (sid not in old or abs(won-old[sid])>=max(10_000,old[sid]//100)):new[sid]=int(won)
        if not new:return {}
        run,base,back=_with_cash(rt,data,new)
        todo=[sid for sid in new if new[sid]!=old.get(sid) or not data[CASH_KEYS[sid]][sid].get('all_cash')]
        out=_apply_runtime(rt,run,{CASH_KEYS[sid]+'.'+sid for sid in todo}) if todo else {'strategies':{}}
        bad={name.split('.')[1]:r.get('error') for name,r in out['strategies'].items() if not r.get('applied')}
        keep={sid:won for sid,won in new.items() if sid not in back and (sid not in bad or sid in old)}
        for sid in bad:
            if sid in old:keep[sid]=old[sid]
        if keep!=old:_keep_cash_won(rt,keep)
        return {sid:{'won':b,**({'error':bad[sid]} if sid in bad else {})} for sid,b in base.items()}


def _apply_unified(rt,cfg):
    import unified_v042 as unified
    root=getattr(rt,'root',None)
    if root is None:return {'applied':True,'wallet':'no_root'}
    if cfg.get('money'):return dict(unified.set_seed(root,int(cfg['money']),whole=True),applied=True)
    return dict(unified.set_seed(root,int(cfg['seed'])),applied=True)


def _apply_news(rt,cfg):
    import news_risk_guard as guard          # read at every order; positions already held are never touched
    guard.SEED_KRW,guard.MAX_SLOTS=int(cfg['seed']),int(cfg['max_positions'])
    return {'applied':True,'seed':guard.SEED_KRW,'max_positions':guard.MAX_SLOTS}


def _apply_runtime(rt,data,only=None):
    result={'ok':True,'strategies':{}}
    jobs=[
      ('stock.at',lambda:_apply_at(rt,data['stock']['at'])),
      ('stock.ma',lambda:_apply_stock_ma(rt,_each(data['stock']['ma']))),
      ('stock.close',lambda:_apply_close(rt,data['stock']['close'])),
      ('stock.gmo',lambda:_apply_gmo(rt,data['stock']['gmo'])),
      ('stock.news',lambda:_apply_news(rt,data['stock']['news'])),
      ('coin.unified',lambda:_apply_unified(rt,data['coin']['unified'])),
      ('coin.general',lambda:_apply_coin(rt.coin_ledger,data['coin']['general'])),
      ('coin.ma',lambda:_apply_coin(rt.coin_ma_ledger,data['coin']['ma'])),
      ('stock.trend',lambda:rt.market_trend.standalone_wallet.apply_settings('stock',_each(data['stock']['trend'])['frames'])),
      ('coin.trend',lambda:rt.market_trend.standalone_wallet.apply_settings('coin',data['coin']['trend']['frames'])),
    ]
    for name,fn in jobs:
        if only is not None and name not in only:continue
        try:result['strategies'][name]=fn()
        except Exception as exc:
            result['ok']=False
            result['strategies'][name]={'applied':False,'error':type(exc).__name__+': '+str(exc)[:240]}
    return result


_COMPOUND={'thread':None}


def start_compounding(rt,period=30.0):
    """1.5.1: one light daemon thread; every `period` seconds each wallet's buy limit follows its realized net profit (limits only, never cash)."""
    import threading,time
    if _COMPOUND['thread'] is not None and _COMPOUND['thread'].is_alive():return False
    def loop():
        while getattr(core,'_RUNTIME',None) is rt:
            time.sleep(period)
            try:refresh_compounding(rt)
            except Exception:pass
    t=threading.Thread(target=loop,name='ARTITRADE_V151_COMPOUND',daemon=True);t.start();_COMPOUND['thread']=t
    return True


def apply_saved():
    rt=getattr(core,'_RUNTIME',None)
    if rt is None:return json.dumps({'ok':False,'error':'RUNTIME_NOT_STARTED'},ensure_ascii=False)
    try:data=_load(rt)
    except (ValueError,OSError) as error:
        return json.dumps({'ok':False,'error':'OPERATION_SETTINGS_INVALID_PRESERVED',
                           'message':str(error)},ensure_ascii=False)
    with SETTINGS_LOCK:out=_apply_runtime(rt,_with_cash(rt,data,_cash_won(rt))[0])
    start_compounding(rt)
    if out['ok']:
        # Normalize an older valid format only after all six wallets accept it.
        _save(rt,data)
    else:
        out['error']='OPERATION_PARTIAL_APPLY_NOT_PERSISTED'
    out['settings']=data
    return json.dumps(out,ensure_ascii=False,default=str)


def _unmark(rt,data):
    """Taking the all-cash mark off means less money at risk: it counts even when another wallet refused its new seed."""
    try:saved=_load(rt)
    except (ValueError,OSError):return
    gone=[(m,sid) for sid,m in CASH_KEYS.items() if saved[m][sid].get('all_cash') and not data[m][sid].get('all_cash')]
    for m,sid in gone:saved[m][sid].pop('all_cash')
    if gone:_save(rt,saved)


def apply(raw):
    rt=getattr(core,'_RUNTIME',None)
    if rt is None:return json.dumps({'ok':False,'error':'RUNTIME_NOT_STARTED'},ensure_ascii=False)
    try:
        data=_validate(json.loads(str(raw) or '{}'))
    except (ValueError,TypeError) as error:
        return json.dumps({'ok':False,'error':'OPERATION_INPUT_INVALID',
                           'message':str(error)},ensure_ascii=False)
    with SETTINGS_LOCK:
        out=_apply_runtime(rt,_with_cash(rt,data,_cash_won(rt))[0])
        if out['ok']:
            # A failed wallet update must not become a persistent request.
            _save(rt,data)
        else:
            _unmark(rt,data)
    if not out['ok']:
        out['error']='OPERATION_PARTIAL_APPLY_NOT_PERSISTED'
    out['settings']=data
    return json.dumps(out,ensure_ascii=False,default=str)


def snapshot():
    rt=getattr(core,'_RUNTIME',None)
    data=_load(rt)
    return json.dumps({'ok':True,'schema':'PER_ACCOUNT_V076','settings':data,'runtime_started':rt is not None},ensure_ascii=False)
