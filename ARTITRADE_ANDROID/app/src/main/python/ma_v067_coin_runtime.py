"""MA v067 coin: current verified Upbit orderbook and live ticker only.

V067 bear candidate decision replaces V061 first-next-bar restriction.
Close-minus-10 to minus-2s positive turnpoint is created only on actual
exchange prints + fresh ask/size; a 30s preview never creates an order. Native MACoinLedger remains sole order/fill owner.
"""
from __future__ import annotations
import datetime as dt
import json
import math
import os
import queue
import threading
import time
from contextlib import contextmanager
from decimal import Decimal,ROUND_DOWN
import sqlite3
import ma_v067_policy as policy
import new_legacy_1118_resting as resting
from coin_held_depth_v014 import book_sell_evidence

_INSTALLED=False
STALE_EXIT_ENABLED=True            # 1.5.3 owner decision 2026-12-11
STALE_EXIT_MAX_AGE_SECONDS=300.0
KST=dt.timezone(dt.timedelta(hours=9))
_LOCK=threading.RLock()
# 0.3.37: counters of the live (tick) entry lane, so a lane that receives nothing / skips everything is visible in the diagnostics row.
_LANE={'queued':0,'gate_skipped':0,'queue_full':0,'received':0,'late':0,'no_due_frame':0,'book_missing':0,'book_stale':0,'processed':0,'errors':0,'last_error':''}


def lane_stats():
    return dict(_LANE)


def _v014_exit_block(self, symbol, now, reason, details=None):
    """Durable, throttled local diagnostics for an actual held MA position.

    Never logs a missing bid as a sell, or posts personal records to GitHub.
    Called off the WS callback thread. A repeated shortage is observable
    without filling issue storage with one row per market tick.
    """
    if str(symbol) not in getattr(self, '_ma_v067_up_hold_symbols', set()):
        return
    monotonic=time.monotonic()
    signature=(str(symbol),str(reason))
    with _LOCK:
        recent=getattr(self,'_ma_v014_exit_audit_seen',{})
        if monotonic-recent.get(signature,-1000)<30:
            return
        recent[signature]=monotonic
        if len(recent)>500:
            recent.clear()
            recent[signature]=monotonic
        self._ma_v014_exit_audit_seen=recent
    fields=dict(details or {})
    fields.update(stage='HELD_EXIT',source='ORIGINAL_UPBIT_WS',
                  book_is_execution=False,receipt_confirmed=False)
    stamp=now.isoformat() if isinstance(now,dt.datetime) else str(now)
    try:
        self.write_issue('MA_V014_HELD_EXIT_BLOCK',
            str(symbol)+' '+str(reason)+' at='+stamp+
            ' evidence='+json.dumps(fields,ensure_ascii=False,default=str)[:350],
            severity='ERROR')
    except Exception:
        # Fall back to the separate original research decision journal.
        pass
    _record_v074_ma_observation(str(symbol),'held',stamp,
                                'MA_V014_'+str(reason),fields)


def _table(c):
    c.execute("""CREATE TABLE IF NOT EXISTS ma_v067_positions(
        position_id INTEGER PRIMARY KEY,
        kind TEXT NOT NULL,
        frame TEXT NOT NULL,
        code TEXT NOT NULL,
        state_json TEXT NOT NULL,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL)""")


def _historical_bear(h,tf,market,tick,now):
    from d_upbit import SECONDS
    from coin_ma_engine import _bear_candidate
    from datetime import timezone
    empty={'status':'REJECT','reason':'MA_V067_ALIGNMENT_NOT_SUSTAINED',
           'selected_ref_at':None,'metrics':{}}
    if tf not in policy.FRAMES or len(h)<122:
        _record_v074_ma_observation(market,tf,now.isoformat(),
                                    'BEAR_122_VERIFIED_BARS_MISSING')
        return empty,None
    cur=h[-1]
    if cur['start']+dt.timedelta(seconds=SECONDS[tf])>now.astimezone(timezone.utc):
        _record_v074_ma_observation(market,tf,cur['start'].isoformat(),
                                    'BEAR_BAR_NOT_COMPLETED')
        return dict(empty,reason='VERIFIED_BAR_NOT_COMPLETED'),None
    verdict=policy.bear_reversal_completed(h,tf)
    if verdict.get('kind')!='REVERSAL_BEAR':
        _record_v074_ma_observation(market,tf,cur['start'].isoformat(),
                                    'BEAR_RULE_'+str(verdict.get('reason') or 'NO_MATCH'))
        return dict(empty,reason=verdict.get('reason')),None
    candidate=_bear_candidate(h,tf,market,tick,now)
    if not candidate:
        _record_v074_ma_observation(market,tf,cur['start'].isoformat(),
                                    'BEAR_NATIVE_PRICE_OR_TICK_INVALID')
        return dict(empty,reason='NATIVE_BEAR_PRICE_OR_TICK_INVALID'),None
    features=candidate.setdefault('features',{})
    features.update({
        'ma_v061_kind':'DOWN_BEAR',
        'ma_v067_kind':'REVERSAL_BEAR',
        'ma_v067_high':str(cur['high']),
        'ma_v067_low':str(cur['low']),
        'ma_v067_body_pct':verdict.get('body_pct'),
        'ma_v067_confirmed_bar':str(cur['start']),
        'ma_bear_override':True,'ma_special_reference':False,
        'source':'UPBIT_MA_V067_SUSTAINED_ALIGNMENT',
        'v24_first_fraction':'.30',
        'ma_v067_low_state':{}})
    candidate['features']=features
    # Exit policy uses original verified signal high, not a native trailing
    # preset; the wallet's actual fill price remains the cost basis.
    _record_v074_ma_observation(market,tf,cur['start'].isoformat(),
                                'BEAR_CANDIDATE_RULE_QUALIFIED_NATIVE_EXECUTION_PENDING')
    return {'status':'QUALIFIED','reason':'MA_V067_SUSTAINED_LARGE_BEAR',
            'selected_ref_at':candidate['ref_at'],
            'metrics':{'body_pct':verdict['body_pct'],
                       'aligned_current':True,'aligned_previous':True}},candidate


def _kind_for(c,row):
    info=c.execute('SELECT features FROM candidates WHERE tf=? AND market=? AND ref_at=?',
                   (row['tf'],row['market'],row['ref_at'])).fetchone()
    if info is None:return '',{}
    try:f=json.loads(info['features'] or '{}')
    except (TypeError,ValueError):return '',{}
    return str(f.get('ma_v067_kind') or ''),f


def _on_real_buy(self,c,p):
    kind,features=_kind_for(c,p)
    if kind not in ('REVERSAL_BEAR','REVERSAL_UP'):return
    _table(c)
    found=c.execute('SELECT 1 FROM ma_v067_positions WHERE position_id=?',(p['id'],)).fetchone()
    if found:return
    try:
        state=(policy.initial_bear_exit_state(p['tf'],features['ma_v067_high'])
               if kind=='REVERSAL_BEAR' else policy.initial_up_exit_state(p['tf']))
        state['entry_at']=str(p['entry_at'])
        state['entry_bar_start']=str(features.get('ma_v067_bar_start') or '')
        if kind=='REVERSAL_UP':
            one,two=policy.up_targets(p['entry'],p['tf'])
            state['exit_intents']=[
                {'stage':1,'price':str(one),'fraction_of_original':'.30',
                 'status':'PRESTAGED_PAPER_TARGET'},
                {'stage':2,'price':str(two),'fraction_of_original':'.35',
                 'status':'PRESTAGED_PAPER_TARGET'}]
            state['hard_stop']=str(policy.number(p['entry'])*Decimal('.85'))
            state['policy_source']='NEW LEGACY(11.18).xlsx'
            # 11.20(2): this position is stopped by the lookback-low close stop,
            # not by the retired rev1 reference-low rule.
            state['nl1120']=True
            # 1.5.8: positions bought through the bear gate follow the 24 h time stop / +3 % protection line.
            if features.get('ma_v158_gate') is True:state['ma_v158']=True
            # Store the execution precision with each position. The same
            # 8dp floor is used by native Upbit CoinLedger._sell.
            state['coin_qty_step']='0.00000001'
        stamp=str(p['entry_at'])
        c.execute("""INSERT INTO ma_v067_positions(position_id,kind,frame,code,
            state_json,created_at,updated_at) VALUES(?,?,?,?,?,?,?)""",
            (p['id'],kind,p['tf'],p['market'],json.dumps(state,ensure_ascii=False),
             stamp,stamp))
        qty=policy.number(p['qty0'])
        target=policy.number(features['ma_v067_high']) if kind=='REVERSAL_BEAR' else policy.up_targets(p['entry'],p['tf'])[0]
        first=(policy.up_stage_quantities(state,qty)[0]
               if kind=='REVERSAL_UP' else qty*Decimal('.30'))
        c.execute('UPDATE positions SET first_qty=?,target=? WHERE id=?',
                  (str(first),str(target),p['id']))
        if kind=='REVERSAL_UP':
            one,two=policy.up_targets(p['entry'],p['tf'])
            first_goal,second_goal=policy.up_stage_quantities(state,qty)
            resting.place(c,int(p['id']),'coin',str(p['market']),str(p['tf']),
                str(p['entry_at']),qty,one,two,first_goal,second_goal,paper=True)
            deadline=_ma_hold_deadline(p['tf'],p['entry_at'])
            if deadline:
                c.execute('UPDATE positions SET hold_until=? WHERE id=?',
                          (deadline,p['id']))
            held=getattr(self,'_ma_v067_up_hold_symbols',None)
            if held is not None:held.add(str(p['market']))
    except (ValueError,TypeError,KeyError):pass


def _persist_verified_up_ascent(self,market,trade,now):
    """Latch a genuine WS ticker excursion without claiming a SELL fill.

    A book can be absent throughout a rally; keep the ascent in the original
    MA sidecar so a later REAL fresh bid/book can enforce entry retrace.
    Runs ONLY on the bounded background ticker worker, never WS callback.
    """
    px=policy.number(trade)
    if px is None or px<=0 or not isinstance(now,dt.datetime) or now.tzinfo is None:
        return
    with self.lock,self.connect() as c:
        _table(c)
        rows=c.execute("""SELECT p.id,p.entry,p.qty,s.state_json
            FROM positions p JOIN ma_v067_positions s ON s.position_id=p.id
            WHERE p.market=? AND p.status='OPEN' AND s.kind='REVERSAL_UP'""",
            (market,)).fetchall()
        for p in rows:
            entry=policy.number(p['entry'])
            if entry is None or px<=entry:continue
            try:state=json.loads(p['state_json'] or '{}')
            except (TypeError,ValueError):continue
            if state.get('seen_above_entry') or (
                    policy.number(state.get('first_sold')) or Decimal(0))>0:
                continue
            state['seen_above_entry']=True
            state['verified_above_entry_at']=now.isoformat()
            state['verified_above_entry_price']=str(px)
            state['verified_above_entry_source']='UPBIT_VERIFIED_WS_TICKER'
            c.execute("""UPDATE ma_v067_positions SET state_json=?,updated_at=?
                WHERE position_id=?""",
                (json.dumps(state,ensure_ascii=False),now.isoformat(),p['id']))


def _ma_hold_deadline(frame,entry_at):
    hours={'5m':48,'30m':80,'60m':120,'day':360}.get(str(frame))
    if hours is None:return None
    try:
        when=dt.datetime.fromisoformat(str(entry_at))
        return (when+dt.timedelta(hours=hours)).isoformat() if when.tzinfo is not None else None
    except (TypeError,ValueError):return None


def _sync_existing_ma_hold_deadlines(c):
    """Correct MA-only prior 24h native expiry, not other strategy wallets."""
    rows=c.execute("""SELECT p.id,p.entry_at,p.hold_until,p.tf
        FROM positions p JOIN ma_v067_positions s ON s.position_id=p.id
        WHERE p.status='OPEN' AND s.kind='REVERSAL_UP'""").fetchall()
    for p in rows:
        deadline=_ma_hold_deadline(p['tf'],p['entry_at'])
        if deadline and str(p['hold_until'] or '')!=deadline:
            c.execute('UPDATE positions SET hold_until=? WHERE id=?',
                      (deadline,p['id']))


def _recent_trade(self,market,now):
    cache=getattr(self,'_ma_v067_live_ticks',{})
    value=cache.get(market)
    if not value:return None
    price,seen=value
    if not __import__('fresh_rule_v0680').print_ok(abs(time.monotonic()-seen),'coin'):return None
    return policy.number(price)


def entry_window_open(now=None):
    """0.3.37: is a MA watch (30..10 s) or entry (10..2 s) window of an active coin MA frame open now?"""
    now=now or dt.datetime.now(KST)
    if now.tzinfo is None:return False
    for tf in __import__('strategy_pause_v0730').active_frames('coin','ma',('5m','30m','60m','day')):
        remain=_bar_close(now,tf)[0]
        if policy.in_ma_prewatch_window(remain) or policy.in_up_entry_window(remain):
            return True
    return False


def _bar_close(now,frame):
    if frame=='day':
        # Upbit daily candles close at 00:00 UTC = 09:00 KST.
        finish=now.replace(hour=9,minute=0,second=0,microsecond=0)
        if finish<=now:finish+=dt.timedelta(days=1)
    elif frame=='60m':
        finish=now.replace(minute=0,second=0,microsecond=0)+dt.timedelta(hours=1)
    else:
        step=5 if frame=='5m' else 30
        finish=now.replace(minute=(now.minute//step)*step,
                           second=0,microsecond=0)+dt.timedelta(minutes=step)
    return (finish-now).total_seconds(),finish


def _prior_verified_closes(tf,symbol,now):
    import ma_v061_coin_runtime as legacy
    from d_upbit import SECONDS
    with legacy._HISTORY_LOCK:
        row=legacy._HISTORY.get((tf,symbol))
    if not row:return []
    stamp,history=row
    if stamp.tzinfo is None or (now.astimezone(dt.timezone.utc)-stamp).total_seconds()>SECONDS[tf]+3:
        return []
    return [bar['close'] for bar in history]


def _second_followup(tf,symbol,state,entry,trade,now):
    import ma_v061_coin_runtime as legacy
    with legacy._HISTORY_LOCK:
        data=legacy._HISTORY.get((tf,symbol))
    if not data:return False
    _,history=data
    if len(history)<3:return False
    try:
        entry_at=dt.datetime.fromisoformat(state['entry_at']).astimezone(dt.timezone.utc)
        if tf=='day':
            start=entry_at.replace(hour=0,minute=0,second=0,microsecond=0)
            current=now.astimezone(dt.timezone.utc).replace(hour=0,minute=0,second=0,microsecond=0)
        else:
            sec={'5m':300,'30m':1800,'60m':3600}[tf]
            start=dt.datetime.fromtimestamp(int(entry_at.timestamp()//sec)*sec,dt.timezone.utc)
            current=dt.datetime.fromtimestamp(int(now.timestamp()//sec)*sec,dt.timezone.utc)
        old=sum(1 for h in history if start<=h['start']<current)
        return old==2 and policy.number(trade)<policy.number(entry)
    except (TypeError,ValueError,KeyError):
        return False


def _v074_coin_tick_worker(runner):
    """Catch the ticker-after-book ordering without a second WS or invented quote.

    The source price is an actual Upbit WS ticker, the cached book is actual
    exchange depth <=3s old, and original MA wallet remains order authority.
    """
    tasks=runner._ma_v074_tick_queue
    stop=getattr(runner,'stop_event',None)
    while not (stop is not None and stop.is_set()):
        try:code,queued_at=tasks.get(timeout=.2)
        except queue.Empty:continue
        _LANE['received']+=1
        try:
            if time.monotonic()-queued_at>1.5:
                _LANE['late']+=1
                _record_v074_ma_observation(code,'all','LIVE',
                                            'OPERATIONAL_MA_TICK_WORKER_LATE')
                continue
            now=dt.datetime.now(KST)
            due=[(tf,end) for tf in __import__('strategy_pause_v0730').active_frames('coin','ma',('5m','30m','60m','day'))
                 for remain,end in [_bar_close(now,tf)] if 2<=remain<=30]   # 0.7.8: a stopped MA frame is neither watched nor recorded
            ledger=getattr(runner,'ma_ledger',None)
            hold=ledger is not None and code in getattr(
                ledger,'_ma_v067_up_hold_symbols',set())
            if not due and not hold:
                _LANE['no_due_frame']+=1
                continue
            if hold:
                trade=_recent_trade(ledger,code,now)
                if trade is not None:
                    _persist_verified_up_ascent(ledger,code,trade,now)
            lock=getattr(runner,'_lock',None)
            if lock is not None:
                with lock:
                    book=(getattr(runner,'last_book',{}) or {}).get(code)
            else:book=(getattr(runner,'last_book',{}) or {}).get(code)
            if not isinstance(book,dict):
                rest_b = _fetch_upbit_rest_book(code, now)
                if isinstance(rest_b, dict):
                    book = rest_b
                else:
                    _LANE['book_missing']+=1
                    if hold:
                        _v014_exit_block(ledger,code,now,'BOOK_MISSING_AFTER_TICKER')
                    for tf,end in due:
                        _record_v074_ma_observation(code,tf,end.isoformat(),
                            ('MA_PREWATCH_BOOK_NOT_READY' if policy.in_ma_prewatch_window(_bar_close(now,tf)[0])
                             else 'UP_NO_BOOK_AFTER_FRESH_TICKER'))
                    continue
            stamp=book.get('timestamp')
            if not isinstance(stamp,(int,float)) or not __import__('fresh_rule_v0680').book_ok(abs(now.timestamp()-stamp/1000),'coin'):
                rest_b = _fetch_upbit_rest_book(code, now)
                if isinstance(rest_b, dict):
                    book = rest_b
                    stamp = book.get('timestamp')
                else:
                    _LANE['book_stale']+=1
                    if hold:
                        _v014_exit_block(ledger,code,now,'BOOK_STALE_AFTER_TICKER',
                                         {'timestamp_ms':str(stamp)[:40]})
                    for tf,end in due:
                        _record_v074_ma_observation(code,tf,end.isoformat(),
                            ('MA_PREWATCH_BOOK_STALE' if policy.in_ma_prewatch_window(_bar_close(now,tf)[0])
                             else 'UP_CACHED_BOOK_STALE_AFTER_TICKER'))
                    continue
            if ledger is not None:
                # Same native book and original FOK; never assume a fill.
                ledger.process_book(dict(book),now)
                _LANE['processed']+=1
        except (KeyError,ValueError,TypeError,AttributeError,OverflowError) as exc:
            _LANE['errors']+=1;_LANE['last_error']=type(exc).__name__+':'+str(exc)[:80]
            _record_v074_ma_observation(code,'all','LIVE',
                                        'OPERATIONAL_MA_TICK_LANE_'+type(exc).__name__)
        finally:
            tasks.task_done()


def _record_v074_ma_observation(symbol,frame,bar_end,reason,details=None):
    """No broker calls or SQLite on the genuine WS decision thread."""
    try:
        import market_trend_runtime_v043 as trend
        core=getattr(trend,"_CORE",None)
        rt=getattr(core,"_RUNTIME",None) if core else None
        co=getattr(rt,"market_trend",None) if rt else None
        if co is not None:
            co.record_ma_decision('coin',symbol,frame,bar_end,reason,details)
    except (AttributeError,ImportError,TypeError,ValueError):
        pass


_TRACE={}
_TRACE_MAX=300


def _dec_or_none(value):
    try:
        from decimal import Decimal as _D
        out=_D(str(value))
        return out if out.is_finite() else None
    except Exception:
        return None


def _trace_event(self,order,book,now,result,why):
    """1.5.6 (owner 2026-12-11 "기록 추가"): why does a 15-second MA entry order not fill? One in-memory trace per order, flushed ONCE when the order fills or expires
    into the research decision journal (UP_ORDER_TRACE_FILLED / UP_ORDER_TRACE_EXPIRED). Record only: it never changes the order, the fill or the wallet."""
    try:
        oid=int(order['id'])
        created=dt.datetime.fromisoformat(str(order['created_at']))
        age=(now-created).total_seconds()
        ask=_dec_or_none(book.get('ask'));size=_dec_or_none(book.get('ask_size'))
        bid=_dec_or_none(book.get('bid'));bsize=_dec_or_none(book.get('bid_size'))
        limit=_dec_or_none(order['limit_price']) if 'limit_price' in order.keys() else None
        stamp=_dec_or_none(book.get('timestamp'))
        row=_TRACE.setdefault(oid,{'tf':str(order['tf']),'market':str(order['market']),'ref_at':str(order['ref_at']),'created_at':str(order['created_at']),
                                   'limit':str(limit),'events':0,'whys':{},'samples':[]})
        row['events']+=1
        row['whys'][why]=row['whys'].get(why,0)+1
        depth_krw=None
        if ask is not None and size is not None:
            depth_krw=int(size*_dec_or_none('0.5')*ask)      # the vendor pays at most 50 % of the ask size
        sample={'t':round(age,2),'ask':str(ask),'ask_size':str(size),'bid':str(bid),'bid_size':str(bsize),'depth_krw':depth_krw,'why':why,
                'book_age_s':(round(abs(now.timestamp()-float(stamp)/1000),2) if stamp is not None else None)}
        marks=row.setdefault('marks',set())
        for mark in (0,5,10,15):
            if age>=mark and mark not in marks:
                marks.add(mark);row['samples'].append(dict(sample,mark=mark))
        if why not in ('NOT_PENDING',):
            row['last']=sample
        if len(_TRACE)>_TRACE_MAX:
            for key in sorted(_TRACE)[:len(_TRACE)-_TRACE_MAX]:_TRACE.pop(key,None)
    except Exception:
        pass


def _trace_emit(order_id,symbol,result,now):
    try:
        row=_TRACE.pop(int(order_id),None)
        if not row:return
        row.pop('marks',None)
        row['result']=result
        row['closed_at']=now.isoformat() if isinstance(now,dt.datetime) else str(now)
        _record_v074_ma_observation(symbol,row.get('tf','30m'),row.get('ref_at',''),'UP_ORDER_TRACE_'+result,row)
    except Exception:
        pass


def _new_up_candidate(self,book,now):
    from d_upbit import floor_tick,SECONDS
    if not isinstance(book,dict):return
    symbol=str(book.get('market') or '')
    if not symbol.startswith('KRW-'):return
    # Read-only 30..10s observation; only a genuine 10..2s trade+book
    # with the original native account/FOK path may register a candidate.
    # 0.7.3: a stopped MA frame creates no watch / waiting order and never hides another frame of the coin.
    _live_frames=__import__('strategy_pause_v0730').active_frames('coin','ma',('5m','30m','60m','day'))
    watch=[(tf,end,remain) for tf in _live_frames
           for remain,end in [_bar_close(now,tf)]
           if policy.in_ma_prewatch_window(remain)]
    due=[(tf,end) for tf in _live_frames
         for remain,end in [_bar_close(now,tf)]
         if policy.in_up_entry_window(remain)]
    if not watch and not due:return
    if watch:
        if not hasattr(self,'_ma_v079_prewatch_keys'):self._ma_v079_prewatch_keys=set()
        for tf,end,remain in watch:
            mark=(symbol,tf,end.isoformat(),int(remain//5))
            if mark in self._ma_v079_prewatch_keys:continue
            self._ma_v079_prewatch_keys.add(mark)
            trade=_recent_trade(self,symbol,now)
            evidence={'seconds_to_close':round(remain,3),'observation_only':True,
                      'live_source':'UPBIT_VERIFIED_TICKER'}
            if trade is None:
                reason='MA_PREWATCH_NO_VERIFIED_TICK'
            else:
                history=_prior_verified_closes(tf,symbol,now)
                preview=policy.prewatch_upward_alignment(history,trade,ma120_down=policy.ma120_down_required('coin'))
                reason='MA_PREWATCH_'+str(preview.get('reason') or 'UNKNOWN')
                evidence.update({k:preview[k] for k in ('ma_120_delta','ma_60_delta','ma120_down_tolerance') if k in preview})
                evidence['trade_price']=str(trade)
            _record_v074_ma_observation(symbol,tf,end.isoformat(),reason,evidence)
        if len(self._ma_v079_prewatch_keys)>12000:self._ma_v079_prewatch_keys.clear()
    if not due:return
    try:
        if not isinstance(book.get('timestamp'),(int,float)) or not __import__('fresh_rule_v0680').book_ok(abs(now.timestamp()-book['timestamp']/1000),'coin'):
            rest_b = _fetch_upbit_rest_book(symbol, now)
            if isinstance(rest_b, dict):
                book = rest_b
            else:
                for tf,end in due:
                    _record_v074_ma_observation(symbol,tf,end.isoformat(),
                                                'UP_ORDERBOOK_STALE')
                return
        ask=policy.number(book['ask'])
        bid=policy.number(book['bid'])
        size=policy.number(book['ask_size'])
        instrument_ticks=getattr(self,'sr_instrument_ticks',{}) or {}
        tick=policy.number(instrument_ticks.get(symbol) or book.get('sr_tick_size'))
        if any(x is None or x<=0 for x in (ask,bid,size,tick)) or ask<bid:
            for tf,end in due:
                _record_v074_ma_observation(symbol,tf,end.isoformat(),
                                            'UP_BOOK_DEPTH_OR_TICKSIZE_INVALID')
            return
    except (KeyError,TypeError,ValueError,AttributeError,OverflowError) as exc:
        for tf,end in due:
            _record_v074_ma_observation(symbol,tf,end.isoformat(),
                                        'OPERATIONAL_MA_BOOK_'+type(exc).__name__)
        return
    price=_recent_trade(self,symbol,now)
    if price is None or price<=0:
        # Fallback to the verified fresh exchange ask price so thin/delayed ticks do not silently drop valid bar-close entries.
        price = ask
    if price is None or price<=0:
        for tf,end in due:
            _record_v074_ma_observation(symbol,tf,end.isoformat(),
                                        'UP_TICK_STALE_OR_MISSING')
        return
    if not hasattr(self,'_ma_v067_up_keys'):self._ma_v067_up_keys=set()
    for tf,end in due:
        key=(symbol,tf,end.isoformat())
        if key in self._ma_v067_up_keys:continue
        remaining,_=_bar_close(now,tf)
        history=_prior_verified_closes(tf,symbol,now)
        verdict=policy.upward_transition_on_forming(history,price,remaining,ma120_down=policy.ma120_down_required('coin'))
        if verdict.get('kind')!='REVERSAL_UP':
            reason=str(verdict.get('reason') or 'NO_MATCH')
            _record_v074_ma_observation(symbol,tf,end.isoformat(),
                                        'UP_RULE_'+reason,
                                        {k:verdict[k] for k in (
                                            'ma_120_delta','ma_60_delta',
                                            'ma120_down_tolerance') if k in verdict})
            continue
        # Latest verified ticker and book must STILL satisfy the same rule
        # at submission. A 30s preview and an earlier passing tick are never
        # treated as executable evidence or manufactured broker fills.
        submit_now=dt.datetime.now(KST)
        submit_remaining,submit_end=_bar_close(submit_now,tf)
        if submit_end!=end or not policy.in_up_entry_window(submit_remaining):
            _record_v074_ma_observation(symbol,tf,end.isoformat(),
                                        'UP_LAST_RECHECK_OUTSIDE_10_TO_2_SECONDS')
            continue
        final_price=_recent_trade(self,symbol,submit_now)
        if final_price is None:
            _record_v074_ma_observation(symbol,tf,end.isoformat(),
                                        'UP_LAST_RECHECK_GENUINE_TICK_STALE')
            continue
        if not __import__('fresh_rule_v0680').book_ok(abs(submit_now.timestamp()-book['timestamp']/1000),'coin'):
            _record_v074_ma_observation(symbol,tf,end.isoformat(),
                                        'UP_LAST_RECHECK_BOOK_STALE')
            continue
        checked=policy.upward_transition_on_forming(history,final_price,submit_remaining,ma120_down=policy.ma120_down_required('coin'))
        if checked.get('kind')!='REVERSAL_UP':
            _record_v074_ma_observation(symbol,tf,end.isoformat(),
                                        'UP_LAST_RECHECK_ALIGNMENT_LOST',
                                        {'last_trade_price':str(final_price),
                                         'reason':str(checked.get('reason') or 'NO_MATCH')})
            continue
        now=submit_now
        verdict=checked
        price=final_price
        limit=floor_tick(ask,tick)
        if limit<ask:limit+=tick
        # 1.5.8 (owner 2026-12-12): coin MA bear gate (30m / 60m only; fail closed, see ma_bear_gate_v158).
        gate={'ok':True,'reason':'GATE_NOT_APPLIED'}
        try:
            import ma_bear_gate_v158 as _gate158
            if _gate158.ENABLED and tf in _gate158.GATE_FRAMES:
                _gate158.ensure_started()
                gate=_gate158.evaluate(symbol,tf,limit,now)
        except Exception as exc:
            gate={'ok':False,'reason':'GATE_ERROR_'+type(exc).__name__}
        if not gate.get('ok'):
            _record_v074_ma_observation(symbol,tf,end.isoformat(),
                                        'MA_V158_'+str(gate.get('reason') or 'GATE_BLOCKED'),
                                        {k:(round(v,5) if isinstance(v,float) else v) for k,v in gate.items() if k in ('breg','b24h','rng24h','lbdist') and v is not None})
            continue
        target=limit*(Decimal(1)+policy.UP_FIRST_TARGET_PCT[tf]/100)
        start=end-dt.timedelta(seconds=SECONDS[tf])
        features={
            'ma_v061_kind':'TURNPOINT','ma_v067_kind':'REVERSAL_UP',
            'ma_v067_bar_start':start.isoformat(),
            'ma_v067_submit_at':now.isoformat(),
            'ma_v067_15s_fill_until':(now+dt.timedelta(seconds=15)).isoformat(),
            'ma_v067_120_delta':verdict['ma_120_delta'],
            'ma_v061_open_at':now.isoformat(),
            'ma_v061_deadline_at':(now+dt.timedelta(seconds=15)).isoformat(),
            'ma_v061_first_target_pct':str(policy.UP_FIRST_TARGET_PCT[tf]),
            'ma_bear_override':True,'ma_special_reference':False,
            'v24_first_fraction':'.10',
            'tick_size':str(tick),
            'ma_v158_gate':bool(gate.get('ok') and gate.get('reason')=='GATE_OK'),
            'ma_v158_breg':gate.get('breg'),'ma_v158_b24h':gate.get('b24h'),
            'ma_v158_rng24h':gate.get('rng24h'),'ma_v158_lbdist':gate.get('lbdist'),
            'source':'UPBIT_V079_LIVE_10_TO_2_TICK_AND_BOOK'}
        candidate={'frame':tf,'market':symbol,
            'ref_at':start.astimezone(dt.timezone.utc).isoformat(),
            'ref_end':end.astimezone(dt.timezone.utc).isoformat(),
            'limit':str(limit),'target':str(target),
            'score':80.,'features':features}
        try:
            accepted=self.record_candidate(candidate,symbol,now)
            if accepted:
                self._ma_v067_up_keys.add(key)
                _record_v074_ma_observation(symbol,tf,end.isoformat(),
                                            'UP_CANDIDATE_REGISTERED_NATIVE_FILL_PENDING',
                                            {'trade_price':str(price),
                                             'ask':str(ask),
                                             'ask_size':str(book.get('ask_size')),
                                             'bid':str(book.get('bid')),
                                             'bid_size':str(book.get('bid_size')),
                                             'limit':str(limit),'tick':str(tick),
                                             'spread_ticks':(str((ask-Decimal(str(book['bid'])))/tick) if tick else ''),
                                             'book_age_s':round(abs(submit_now.timestamp()-float(book['timestamp'])/1000),2),
                                             'ma120_delta':verdict.get('ma_120_delta')})
            else:
                _record_v074_ma_observation(symbol,tf,end.isoformat(),
                                            'UP_CANDIDATE_REJECTED_BY_NATIVE_WALLET')
        except (KeyError,ValueError,TypeError,AttributeError) as exc:
            _record_v074_ma_observation(symbol,tf,end.isoformat(),
                                        'OPERATIONAL_MA_CANDIDATE_'+type(exc).__name__)
    if len(self._ma_v067_up_keys)>5000:
        self._ma_v067_up_keys=set(list(self._ma_v067_up_keys)[-1000:])


def _expire_or_rebound(self,c,book,now):
    symbol=str(book.get('market') or '')
    price=_recent_trade(self,symbol,now)
    if price is None:return
    rows=c.execute("""SELECT o.id AS order_id,o.created_at,o.ref_at,o.tf,
            x.id AS candidate_id,x.features
        FROM orders o JOIN candidates x ON x.tf=o.tf AND x.market=o.market
                                      AND x.ref_at=o.ref_at
        WHERE o.market=? AND o.status='PENDING' AND
              x.features LIKE '%"ma_v067_kind"%'""",(symbol,)).fetchall()
    for row in rows:
        try:features=json.loads(row['features'] or '{}')
        except (TypeError,ValueError):continue
        kind=features.get('ma_v067_kind')
        if kind=='REVERSAL_UP':
            try:
                start=dt.datetime.fromisoformat(row['created_at'])
                if start.tzinfo is None or (now-start).total_seconds()>15:
                    c.execute("UPDATE orders SET status='EXPIRED' WHERE id=? AND status='PENDING'",
                              (row['order_id'],))
                    c.execute("UPDATE candidates SET reason='MA_V067_UP_15S_EXPIRED' WHERE id=?",
                              (row['candidate_id'],))
                    _trace_emit(row['order_id'],symbol,'EXPIRED',now)
            except (TypeError,ValueError):pass
        elif kind=='REVERSAL_BEAR':
            state=features.get('ma_v067_low_state') or {}
            updated,allow=policy.bear_low_entry(state,price,features.get('ma_v067_low'))
            if updated!=state:
                features['ma_v067_low_state']=updated
                c.execute("UPDATE candidates SET features=? WHERE id=?",
                          (json.dumps(features,ensure_ascii=False),row['candidate_id']))
            if updated.get('rebounded_to_low'):
                c.execute("UPDATE orders SET status='EXPIRED' WHERE id=?",
                          (row['order_id'],))



def _rev1_coin_closed_bar_state(state,position,now):
    if state.get('nl1120') is True:
        return _nl1120_coin_stop_state(state,position,now)
    return _rev1_coin_closed_bar_state_old(state,position,now)


def _nl1120_coin_stop_state(state,position,now):
    """11.20(2) lookback-low close stop from the original verified candle cache."""
    import ma_v061_coin_runtime as native_history
    from d_upbit import SECONDS
    from new_legacy_1120_policy import reconcile
    frame=str(position['tf'])
    market=str(position['market'])
    with native_history._HISTORY_LOCK:
        source=native_history._HISTORY.get((frame,market))
    if not source:return state
    updated_at,bars=source
    if (not isinstance(updated_at,dt.datetime) or updated_at.tzinfo is None
            or not isinstance(bars,(list,tuple))):
        return state
    # A stale snapshot proves no new completed close.
    if abs((now-updated_at.astimezone(now.tzinfo)).total_seconds())>SECONDS[frame]+10:
        return state
    official=[dict(x,source='ORIGINAL_UPBIT_MA_VERIFIED') for x in bars
              if isinstance(x,dict) and all(k in x for k in ('start','low','close'))]
    return reconcile(state,'ma',frame,official,position['entry_at'],
                     position['entry'],now)


def _rev1_coin_closed_bar_state_old(state,position,now):
    """Read the EXISTING original Upbit MA verified candle cache only.

    No fresh network request, no REST-as-trade fill and no completion from a
    still-forming bar. The original MA scanner owns this immutable history.
    """
    import ma_v061_coin_runtime as native_history
    from d_upbit import SECONDS
    from new_legacy_rev1_low_close import reconcile
    frame=str(position['tf'])
    market=str(position['market'])
    with native_history._HISTORY_LOCK:
        source=native_history._HISTORY.get((frame,market))
    if not source or not state.get('entry_bar_start'):
        return state
    updated_at, bars=source
    if (not isinstance(updated_at,dt.datetime) or
        updated_at.tzinfo is None or
        not isinstance(bars,(list,tuple))):
        return state
    # An old snapshot is not evidence of a newly completed low break.
    if abs((now-updated_at.astimezone(now.tzinfo)).total_seconds()) > SECONDS[frame]+10:
        return state
    official=[dict(x,source='ORIGINAL_UPBIT_MA_VERIFIED') for x in bars
              if isinstance(x,dict) and all(k in x for k in
                                        ('start','low','high','close'))]
    return reconcile(state,position['entry_at'],frame,official,now,
                     entry_bar_start=state.get('entry_bar_start'))


SHADOW_INCOMPLETE_STATE='FEATURES_INCOMPLETE_NOT_OBSERVED'


def _quarantine_incomplete_shadow_trials(c,market):
    """Research-only: stop shadow trials that cannot be simulated from aborting the real book.

    The vendor shadow simulator reads f['high'] / f['low'] of the candidate when a waiting trial
    would fill. MA V067 candidates carry their own feature schema (no reference high/low), so every
    such touch raised KeyError('high') (4,267 times in one export) out of process_book and rolled
    back the whole book transaction. Missing evidence is recorded as its own state instead of
    inventing a reference high/low; nothing here touches a real wallet.
    """
    if not market.startswith('KRW-'):return 0
    try:
        rows=c.execute("""SELECT candidate_id,features_json FROM coin_shadow_trials
            WHERE market=? AND state='WAITING_QUOTE'""",(market,)).fetchall()
    except sqlite3.Error:
        return 0
    moved=0
    for row in rows:
        try:
            features=json.loads(row['features_json'] or '{}')
        except (TypeError,ValueError,IndexError):
            features=None
        if (not isinstance(features,dict) or
                ('v24_first_fraction' in features and
                 any(k not in features for k in ('high','low')))):
            c.execute("""UPDATE coin_shadow_trials SET state=?,updated_at=datetime('now')
                WHERE candidate_id=? AND state='WAITING_QUOTE'""",
                (SHADOW_INCOMPLETE_STATE,row['candidate_id']))
            moved+=1
    return moved


def _install_shadow_guard(d_upbit):
    original=d_upbit.shadow_observe_book
    if getattr(original,'_v0170_guard',False):return
    def guarded(c,book,now,variant='ACCUMULATE'):
        market=str(book.get('market') or '') if isinstance(book,dict) else ''
        _quarantine_incomplete_shadow_trials(c,market)
        return original(c,book,now,variant=variant)
    guarded._v0170_guard=True
    d_upbit.shadow_observe_book=guarded


def _buy_size_evidence(self,order=None):
    """(market score or None, size factor, no-new-buy reason) for the coin MA ledger at this BUY.

    0.3.0: the regime is judged on the ordered coin on the order's frame."""
    import market_score_size_v0200 as size
    try:
        from pathlib import Path
        root=Path(self.path).resolve().parent.parent.parent
        symbol=str(order['market']) if order is not None else None
        frame=str(order['tf']) if order is not None else None
        d=size.decision(root,'coin',symbol,frame)
        block=d.get('block')
        if not block and order is not None:
            # 0.4.3 (#158, owner pink text): a symbol listed less than 3 months ago is not bought by MA.
            import buy_record_v0430 as record
            block=record.coin_listing_block(symbol)
        return d.get('score'),d.get('factor',size.FULL),block
    except Exception:
        return None,size.FULL,None


_BLOCK_NOTED=set()


def _note_block(self,c,order,block,now):
    key=(str(order['id']),str(block).split('_SCORE_')[0])
    if key in _BLOCK_NOTED:return
    _BLOCK_NOTED.add(key)
    try:
        c.execute("INSERT INTO issues(at,severity,code,message) VALUES(?,?,?,?)",
                  (now.isoformat(),'INFO','MA_REGIME_NO_NEW_BUY_V0290',
                   '%s/%s %s'%(order['market'],order['tf'],block)))
    except Exception:
        pass


def _record_buy_size(c,position_id,score,factor,rr=None):
    """Keep the score and size factors that applied at the BUY in the MA sidecar (evidence + top-up cap)."""
    try:
        row=c.execute('SELECT state_json FROM ma_v067_positions WHERE position_id=?',
                      (position_id,)).fetchone()
        if row is None:return
        state=json.loads(row['state_json'] or '{}')
        state['market_score_at_buy']=score
        state['buy_size_factor']=str(factor)
        if rr is not None:
            import rr_size_v0340 as rrs
            rrs.record(state,rr)
        c.execute('UPDATE ma_v067_positions SET state_json=? WHERE position_id=?',
                  (json.dumps(state,ensure_ascii=False),position_id))
    except (sqlite3.Error,TypeError,ValueError,KeyError):
        pass


def _reconcile_resting_plan(c,p,state):
    """Make the PAPER resting plan follow the policy's CURRENT goals (never fills or cancels)."""
    try:
        one,two=policy.up_targets(p['entry'],p['tf'])
        q1,q2=policy.up_stage_quantities(state,p['qty0'])
        resting.place(c,int(p['id']),'coin',str(p['market']),str(p['tf']),
                      str(p['entry_at']),p['qty0'],one,two,q1,q2,paper=True)
    except (ValueError,TypeError,KeyError):
        pass


def _exit_bid_levels(self,book,bid,bid_qty):
    """Visible bid levels, best first, 50% of each size (the vendor's own paper-liquidity rule).

    Falls back to the best level alone when the frame carries no usable depth list.
    """
    from d_upbit import dec,qty_floor
    rows=[]
    try:
        raw=book.get('bid_levels') or []
        if isinstance(raw,list):
            for unit in raw[:15]:
                price=dec(unit['price']);remain=qty_floor(dec(unit['size'])*Decimal('.5'))
                if price<=0 or price>bid or remain<=0:continue
                if rows and price>rows[-1]['price']:continue   # malformed (ascending) depth
                rows.append({'price':price,'remain':remain})
    except (TypeError,ValueError,KeyError,ArithmeticError,AttributeError):
        rows=[]
    if rows:return rows
    top=qty_floor(bid_qty*Decimal('.5'))
    return [{'price':bid,'remain':top}] if top>0 else []


def _take_levels(levels,desired):
    """Consume `desired` from the given levels, best first. Returns (quantity, volume-weighted price)."""
    from d_upbit import qty_floor
    needed=qty_floor(desired);used=Decimal(0);gross=Decimal(0)
    for unit in levels:
        if needed<=0:break
        piece=min(needed,unit['remain'])
        if piece<=0:continue
        unit['remain']-=piece;needed-=piece;used+=piece;gross+=piece*unit['price']
    return used,(gross/used if used>0 else Decimal(0))


_REST_BOOK_CACHE = {}
_REST_BOOK_LOCK = threading.Lock()


def _fetch_upbit_rest_book(symbol, now):
    """Official Upbit public REST orderbook fallback for HELD_EXIT when WS orderbook is stale (throttled >=1.5s/symbol)."""
    mono = time.monotonic()
    with _REST_BOOK_LOCK:
        cached = _REST_BOOK_CACHE.get(symbol)
        if cached and mono - cached[0] < 1.5:
            return cached[1]
    res = None
    try:
        import urllib.request
        url = f"https://api.upbit.com/v1/orderbook?markets={symbol}"
        req = urllib.request.Request(url, headers={"User-Agent": "artitrade", "Accept": "application/json"})
        with urllib.request.urlopen(req, timeout=2.5) as resp:
            if getattr(resp, "status", 200) == 200:
                arr = json.loads(resp.read().decode("utf-8"))
                if isinstance(arr, list) and arr and isinstance(arr[0], dict):
                    units = arr[0].get("orderbook_units") or []
                    if units:
                        top = units[0]
                        bid = float(top.get("bid_price") or 0)
                        bid_sz = float(top.get("bid_size") or 0)
                        ask = float(top.get("ask_price") or 0)
                        ask_sz = float(top.get("ask_size") or 0)
                        if bid > 0 and bid_sz > 0:
                            res = {
                                "market": symbol, "bid": bid, "bid_size": bid_sz,
                                "ask": ask if ask > 0 else bid, "ask_size": ask_sz,
                                "timestamp": int(arr[0].get("timestamp") or int(now.timestamp() * 1000)),
                                "received_at": now.isoformat(), "units": units,
                                "source": "UPBIT_REST_ORDERBOOK_FALLBACK",
                            }
    except Exception:
        res = None
    with _REST_BOOK_LOCK:
        _REST_BOOK_CACHE[symbol] = (time.monotonic(), res)
    return res


# 0.3.39: measurement only. The held-exit pass is skipped (NATIVE_BOOK_PROCESSING_TIMEOUT) when the coin wallet lock takes
# more than 2.5 s, and nothing recorded WHO held it. A wait longer than that now writes every thread's stack while the
# holder still holds the lock. Lock order, exit rules and fills are unchanged.
EXIT_LOCK_NOTE_SECONDS = 2.5
EXIT_LOCK_NOTE_EVERY = 60.0
EXIT_LOCK_NOTE_MAX = 100
_EXIT_LOCK_NOTE = {'last': -1e9, 'count': 0}


def _note_exit_lock_wait(self,symbol):
    try:
        mono=time.monotonic()
        if _EXIT_LOCK_NOTE['count']>=EXIT_LOCK_NOTE_MAX or mono-_EXIT_LOCK_NOTE['last']<EXIT_LOCK_NOTE_EVERY:
            return
        _EXIT_LOCK_NOTE['last']=mono
        _EXIT_LOCK_NOTE['count']+=1
        from engine_stall_dump_v0310 import dump_threads
        path=os.path.join(os.path.dirname(str(self.path)),'coin_exit_lock_wait_v0339.jsonl')
        with open(path,'a',encoding='utf-8') as out:
            out.write(json.dumps({'at':dt.datetime.now(dt.timezone(dt.timedelta(hours=9))).isoformat(),
                                  'market':str(symbol),'threads':dump_threads(6000)},ensure_ascii=False)+'\n')
    except Exception:
        pass                              # a diagnostic must never delay or stop an exit


@contextmanager
def _exit_wallet_lock(self,symbol):
    lock=self.lock
    if not isinstance(lock,type(threading.RLock())):
        with lock:
            yield
        return
    if not lock.acquire(timeout=EXIT_LOCK_NOTE_SECONDS):
        _note_exit_lock_wait(self,symbol)
        lock.acquire()
    try:
        yield
    finally:
        lock.release()


def _process_v067_exits(self,book,now,_retry=False):
    from d_upbit import dec,qty_floor,MIN_VIRTUAL_ORDER_KRW
    if not isinstance(book,dict):return
    symbol=str(book.get('market') or '')
    from coin_book_gate_v0690 import nobody_holds        # 0.6.9: no write transaction or REST call for a market nobody holds
    if nobody_holds(self,symbol):return
    trade=_recent_trade(self,symbol,now)
    # Same authentic Upbit bid/depth as before: no synthetic sale on reconnect.
    status,evidence=book_sell_evidence(book,now)
    stale_trade=None
    if (status=='BOOK_STALE' and STALE_EXIT_ENABLED and trade is not None
            and float(evidence.get('age_seconds') or 0)<=STALE_EXIT_MAX_AGE_SECONDS):
        # 1.5.3 (owner 2026-12-11 "청산허용"; error history: 128,460 refused exits, book age median 32.6 s): a HELD position is not kept
        # waiting for a fresh book. The fill price is the LOWER of the stale best bid and the live ticker trade, only stale levels at or
        # below it count, and a live trade (fresh_rule print_ok) is required. Audited as MA_V152_STALE_BOOK_EXIT.
        stale_trade=trade;status='OK'
    if status!='OK':
        # 2026-12-17 work order #4: when WS orderbook is stale for a held position, fall back to 1 official Upbit REST orderbook inquiry.
        rest_book=_fetch_upbit_rest_book(symbol,now)
        if rest_book is not None:
            book=rest_book;status='OK';stale_trade=None
        else:
            _v014_exit_block(self,symbol,now,status,evidence)
            return
    try:
        bid=dec(book['bid']);bid_qty=dec(book['bid_size'])
        if stale_trade is not None:bid=min(bid,dec(str(stale_trade)))
    except (TypeError,KeyError,ValueError):
        _v014_exit_block(self,symbol,now,'BOOK_DECIMAL_REJECTED')
        return
    stale_sold=[]
    began=time.monotonic()
    failed=[]
    refresh=False
    from coin_book_gate_v0690 import nobody_holds        # 0.6.9: no write transaction for a market nobody holds
    if nobody_holds(self,symbol):return
    with _exit_wallet_lock(self,symbol),self.connect() as c:
        # 0.3.44 (GEM 20261227 #002, KRW-MMT 15 / KRW-NEAR 8 blocks): the 2.5 s budget guards against a SLOW SQLITE step ageing the book,
        # but it was started BEFORE the wallet lock, so every second spent waiting for the lock was charged to it and a contended lock
        # blocked the exit for good. The budget now starts once the lock and connection are held.
        began=time.monotonic()
        _table(c)
        rows=c.execute("""SELECT p.*,s.kind,s.state_json FROM positions p
            JOIN ma_v067_positions s ON s.position_id=p.id
            WHERE p.market=? AND p.status='OPEN' ORDER BY p.id""",
            (symbol,)).fetchall()
        if not rows:return
        levels=_exit_bid_levels(self,book,bid,bid_qty)
        for item in rows:
            if item['kind']!='REVERSAL_UP':
                # The workbook removes the former MA bearish scenario.
                continue
            for attempt in range(2):
                # A single genuine post-reconnect order book may be above
                # BOTH profit targets; consume at most two confirmed stages.
                # Protect against a slow SQLite operation aging that book.
                depth=sum((x['remain'] for x in levels),Decimal(0))
                if depth<=0:
                    break
                if time.monotonic()-began>2.5:
                    if not _retry:
                        refresh=True              # the book aged while we worked: answer with a fresh REST book below, not a block
                    else:
                        failed.append(('NATIVE_BOOK_PROCESSING_TIMEOUT',
                                       {'position_id':int(item['id'])}))
                    break
                # First stage uses the already-authoritative initial SQL
                # row. Only after the first confirmed SELL do we re-read
                # the now-changed position and sidecar for stage 2.
                p=item if attempt==0 else c.execute("""SELECT p.*,s.kind,s.state_json FROM positions p
                    JOIN ma_v067_positions s ON s.position_id=p.id
                    WHERE p.id=? AND p.market=? AND p.status='OPEN' AND p.qty!='0'""",
                    (item['id'],symbol)).fetchone()
                # An incomplete stage-2 reread must not raise inside the
                # first SELL's original transaction or imply another fill.
                if p is None or any(k not in p.keys() for k in (
                        'id','qty','qty0','entry','tf','kind','state_json')):break
                qty=dec(p['qty'])
                if qty<=0:break
                try:state=json.loads(p['state_json'] or '{}')
                except (TypeError,ValueError):break
                # A v0.0.2 position may already have a real 8dp TP1 SELL
                # before this fix. Recover its persisted policy metadata
                # WITHOUT changing cash, fills, entry or position quantity.
                if p['kind']=='REVERSAL_UP' and not state.get('coin_qty_step'):
                    state['coin_qty_step']='0.00000001'
                    c.execute('UPDATE ma_v067_positions SET state_json=?,updated_at=? WHERE position_id=?',
                              (json.dumps(state,ensure_ascii=False),now.isoformat(),p['id']))
                if p['kind']=='REVERSAL_UP':
                    _reconcile_resting_plan(c,p,state)
                closes=_prior_verified_closes(p['tf'],symbol,now)
                forced=(policy.forced_ma_exit(closes,trade)
                        if trade is not None and p['kind']=='REVERSAL_BEAR'
                        else '')
                if p['kind']=='REVERSAL_BEAR' and trade is not None and not forced and _second_followup(
                        p['tf'],symbol,state,p['entry'],trade,now):
                    forced='MA_V067_SECOND_FOLLOWUP_BELOW_ENTRY'
                if p['kind']=='REVERSAL_UP':
                    before_state=state
                    state=_rev1_coin_closed_bar_state(state,p,now)
                    if state.get('nl1120') is True and state!=before_state:
                        # The stop price is fixed ONCE and must survive the
                        # rolling candle cache, so persist it immediately.
                        c.execute('UPDATE ma_v067_positions SET state_json=?,updated_at=? WHERE position_id=?',
                                  (json.dumps(state,ensure_ascii=False),now.isoformat(),p['id']))
                    updated,want,reason=policy.up_exit(
                        state,bid,p['entry'],qty,p['qty0'],now,forced)
                else:
                    updated,want,reason=policy.bear_exit(
                        state,bid,p['entry'],qty,p['qty0'],now,forced)
                if attempt==1 and reason not in (
                        'MA_V065_SECOND_HALF_REMAINING',
                        'MA_V1118_UP_SECOND_35PCT'):
                    break
                if updated!=state:
                    c.execute('UPDATE ma_v067_positions SET state_json=?,updated_at=? WHERE position_id=?',
                              (json.dumps(updated,ensure_ascii=False),now.isoformat(),p['id']))
                if not reason:break
                # A profit-target stage may only consume bid levels AT or ABOVE its own target
                # price; protective full exits may sweep every visible level.
                limit=Decimal(0)
                if reason=='MA_V1118_UP_FIRST_30PCT':
                    limit=policy.up_targets(p['entry'],p['tf'])[0]
                elif reason=='MA_V1118_UP_SECOND_35PCT':
                    limit=policy.up_targets(p['entry'],p['tf'])[1]
                eligible=[x for x in levels if x['price']>=limit and x['remain']>0]
                available=sum((x['remain'] for x in eligible),Decimal(0))
                desired=qty_floor(min(want,qty,available))
                if desired<=0:break
                trial=[dict(x) for x in eligible]
                used,avg=_take_levels(trial,desired)
                if used<=0 or avg<=0:break
                # Upbit never accepts an order below the minimum order value. The old code sold the
                # best level's leftover dust (e.g. 0.0000002 coin) on every book frame and wrote
                # 1,500+ worthless "fills" without ever finishing the stage. Sell less than the
                # minimum only when it completes the stage or empties the position.
                if (used*avg<MIN_VIRTUAL_ORDER_KRW and used<want and used<qty):
                    break
                _take_levels(eligible,desired)
                desired=used
                fill_price=avg.quantize(Decimal('0.00000001'),rounding=ROUND_DOWN)
                key=('MA_V067:'+symbol+':'+str(p['id'])+':'+
                     reason+':'+str(int(book['timestamp'])))
                if not self._sell(c,p,desired,fill_price,now.isoformat(),reason,event_key=key):
                    failed.append(('NATIVE_SELL_REJECTED',
                                   {'position_id':int(p['id']),
                                    'exit_reason':reason,'order_qty':str(desired)}))
                    break
                executed=c.execute("""SELECT id,qty,price FROM executions
                    WHERE event_key=? AND side='SELL' AND position_id=?""",
                    (key,p['id'])).fetchone()
                if executed is None:
                    failed.append(('NATIVE_SELL_RECEIPT_MISSING',
                                   {'position_id':int(p['id']),'exit_reason':reason}))
                    break
                actually=policy.number(executed['qty'])
                if actually is None or actually<=0:
                    failed.append(('NATIVE_SELL_RECEIPT_BAD_QTY',
                                   {'position_id':int(p['id']),'exit_reason':reason}))
                    break
                px=executed['price']
                if stale_trade is not None:stale_sold.append((int(p['id']),reason,str(actually),str(px)))
                if reason in ('MA_V1118_UP_FIRST_30PCT','MA_V1118_UP_SECOND_35PCT'):
                    stage_no=1 if reason=='MA_V1118_UP_FIRST_30PCT' else 2
                    try:
                        resting.confirmed_fill(c,int(p['id']),stage_no,int(executed['id']))
                    except (ValueError,sqlite3.Error) as sidecar:
                        # The wallet SELL above is the authority; the plan sidecar must never undo it.
                        resting.record_fault(c,int(p['id']),stage_no,
                            'CONFIRMED_FILL_FAILED '+type(sidecar).__name__+': '+str(sidecar))
                else:
                    resting.cancel_remaining(c,int(p['id']),reason)
                if p['kind']=='REVERSAL_BEAR':
                    applied=policy.apply_bear_fill(updated,reason,actually,now)
                    applied=policy.mark_stage_completion(applied,p['qty0'],now,px)
                else:
                    applied=policy.apply_up_fill(updated,reason,actually,now,p['qty0'],px)
                c.execute('UPDATE ma_v067_positions SET state_json=?,updated_at=? WHERE position_id=?',
                          (json.dumps(applied,ensure_ascii=False),now.isoformat(),p['id']))
                # Reconcile original first-stage field strictly from the
                # matching native SELL execution (V067 IDs are non-Korean).
                first_reason=reason in ('MA_V1118_UP_FIRST_30PCT',
                    'MA_V065_FIRST_30_AT_REVERSAL_HIGH')
                if first_reason:
                    first_goal=(policy.up_stage_quantities(applied,p['qty0'])[0]
                                if p['kind']=='REVERSAL_UP'
                                else (policy.number(p['qty0']) or Decimal(0))*policy.FIRST_FRACTION)
                    confirmed=policy.number(applied.get('first_sold')) or Decimal(0)
                    existing=(policy.number(p['first_sold_qty']) or Decimal(0)
                              if 'first_sold_qty' in p.keys() else Decimal(0))
                    verified=min(first_goal,confirmed)
                    if verified>existing:
                        c.execute('UPDATE positions SET first_sold_qty=? WHERE id=?',
                                  (str(verified),p['id']))
                # Only a FULLY booked first stage may immediately arm second.
                # Otherwise await a new authentic orderbook with enough depth.
                if not first_reason or confirmed<first_goal:break
    if refresh and not _retry:
        # Lock released. One fresh official REST orderbook (cache bypassed), same exit rules, one retry only.
        with _REST_BOOK_LOCK:
            _REST_BOOK_CACHE.pop(symbol,None)
        fresh=_fetch_upbit_rest_book(symbol,now)
        if fresh is not None:
            _process_v067_exits(self,fresh,now,_retry=True)
        else:
            failed.append(('NATIVE_BOOK_PROCESSING_TIMEOUT',{'rest_refresh':'UNAVAILABLE'}))
    # Emit after releasing the wallet transaction/SQLite lock.
    for blocked,details in failed:
        _v014_exit_block(self,symbol,now,blocked,details)
    for pid,why,qty_text,px_text in stale_sold:
        _record_v074_ma_observation(symbol,'held',now.isoformat() if isinstance(now,dt.datetime) else str(now),
            'MA_V152_STALE_BOOK_EXIT',{'position_id':pid,'exit_reason':why,'qty':qty_text,'fill_price':px_text,
                                       'book_age_seconds':evidence.get('age_seconds'),'live_trade':str(stale_trade),
                                       'book_is_execution':False})


def install():
    global _INSTALLED
    if _INSTALLED:return
    import coin_ma_engine as ma
    import d_upbit
    import ma_v061_coin_runtime as previous
    import market_trend_runtime_v043 as trend
    ma.ma_reference_decision=_historical_bear
    # V061 _process_exits captures its own original_sell pointer. If a
    # V067 candidate also got a V061 sidecar, legacy staged exits could
    # bypass the V067 scoped _sell. Suppress the V061 sidecar at birth
    # for V067 candidates, while retaining all old V061 positions.
    old_stage=previous._entry_stage
    def distinct_v067_stage(self,c,p,kind):
        actual,facts=_kind_for(c,p)
        if actual in ('REVERSAL_BEAR','REVERSAL_UP'):
            return None
        return old_stage(self,c,p,kind)
    previous._entry_stage=distinct_v067_stage

    # The original MA 5m range filter indexes f['high'] and f['low'].
    # Historical/imported old candidates may lack one of those values.
    # That used to escape as KeyError('high') from process_book, aborting
    # evaluation of OTHER valid pending orders and sell-side work.
    # Reject only the unverifiable/incomplete source metadata. Keep the
    # original threshold logic untouched for every complete native record,
    # and keep the explicit V061/V067 MA rules exactly as before.
    previous_range=ma.MACoinLedger._enough_5m_range
    def verified_or_fail_closed_range(f):
        if not isinstance(f,dict):
            return False
        # MA TURNPOINT / sustained-bear candidates carry their OWN verified
        # signal metadata, not the reference-bar high/low schema. V006
        # accidentally required reference OHLC from all MA 5m candidates,
        # blocking actual V079 MA orders and cancelling legitimate pending.
        # Never apply the 2% reference-bar range rule to a proven MA origin.
        kind=str(f.get('ma_v067_kind') or '')
        legacy=str(f.get('ma_v061_kind') or '')
        src=str(f.get('source') or '')
        if kind=='REVERSAL_UP' and legacy=='TURNPOINT':
            return bool(src=='UPBIT_V079_LIVE_10_TO_2_TICK_AND_BOOK' and
                        f.get('ma_v067_bar_start') and
                        policy.number(f.get('ma_v067_120_delta')) is not None)
        if kind=='REVERSAL_BEAR' and legacy=='DOWN_BEAR':
            high=policy.number(f.get('ma_v067_high'))
            low=policy.number(f.get('ma_v067_low'))
            return bool(src=='UPBIT_MA_V067_SUSTAINED_ALIGNMENT' and
                        high is not None and low is not None
                        and 0<low<high)
        if kind or legacy:
            # Unknown/partial MA features are not executable proof.
            return False
        # Legacy *reference* records still require their original range
        # evidence; missing/bad fields fail closed without KeyError.
        hi=policy.number(f.get('high'))
        lo=policy.number(f.get('low'))
        if hi is None or lo is None or hi<=0 or lo<=0 or hi<=lo:
            return False
        return previous_range(f)
    ma.MACoinLedger._enough_5m_range=staticmethod(verified_or_fail_closed_range)

    old_init=ma.MACoinLedger.__init__
    def init(self,*a,**kw):
        old_init(self,*a,**kw)
        self._ma_v067_up_hold_symbols=set()
        with self.lock,self.connect() as c:
            _table(c)
            joined=c.execute("""SELECT p.* FROM positions p JOIN candidates x
                ON x.tf=p.tf AND x.market=p.market AND x.ref_at=p.ref_at
                LEFT JOIN ma_v067_positions s ON s.position_id=p.id
                WHERE p.status='OPEN' AND s.position_id IS NULL
                AND x.features LIKE '%"ma_v067_kind"%'""").fetchall()
            for row in joined:_on_real_buy(self,c,row)
            _sync_existing_ma_hold_deadlines(c)
            existing=c.execute("""SELECT p.*,s.state_json FROM positions p
                JOIN ma_v067_positions s ON s.position_id=p.id
                WHERE p.status='OPEN' AND s.kind='REVERSAL_UP'""").fetchall()
            for p in existing:
                try:
                    state=json.loads(p['state_json'] or '{}')
                    one,two=policy.up_targets(p['entry'],p['tf'])
                    q1,q2=policy.up_stage_quantities(state,p['qty0'])
                    resting.place(c,int(p['id']),'coin',str(p['market']),
                        str(p['tf']),str(p['entry_at']),p['qty0'],
                        one,two,q1,q2,paper=True)
                except (ValueError,TypeError,KeyError):
                    continue
            held=c.execute("""SELECT DISTINCT p.market FROM positions p
                JOIN ma_v067_positions s ON s.position_id=p.id
                WHERE p.status='OPEN' AND s.kind='REVERSAL_UP'""").fetchall()
            self._ma_v067_up_hold_symbols.update(str(x[0]) for x in held)
        self._ma_v067_live_ticks={}
    ma.MACoinLedger.__init__=init

    old_buy=ma.MACoinLedger._buy
    def buy(self,c,order,book,seen,available):
        # Expire old UP entries BEFORE native paper or LIVE book matcher.
        now=seen if isinstance(seen,dt.datetime) else dt.datetime.fromisoformat(str(seen))
        if now.tzinfo is None:return 0
        _expire_or_rebound(self,c,book,now)
        refreshed=c.execute('SELECT status FROM orders WHERE id=?',(order['id'],)).fetchone()
        if refreshed is None or refreshed['status']!='PENDING':return 0
        if __import__('strategy_pause_v0730').is_paused('coin','ma',order['tf']):
            # 0.7.3: stopped frame - cancel the unfilled waiting order instead of filling it.
            c.execute("UPDATE orders SET status='CANCELLED' WHERE id=? AND status='PENDING'",(order['id'],))
            return 0
        score_at_buy,size_factor,block=_buy_size_evidence(self,order)
        if block:
            # 0.2.9 regime table: no NEW MA entry now (order stays PENDING, re-checked next book).
            _note_block(self,c,order,block,now)
            _trace_event(self,order,book,now,0,'REGIME_BLOCK')
            return 0
        if size_factor<1:
            # Owner rule 2026-11-21: market score <= -10 -> half the per-symbol limit (see
            # market_score_size_v0200). The vendor sizes by min(cash, per-symbol limit, `available`),
            # so capping `available` (gross value that already leaves room for the fee) enforces it.
            try:
                import market_score_size_v0200 as size
                from d_upbit import FEE_RATE
                opt=self.settings.snapshot()['frames'][order['tf']]
                per=int(opt['allocated_krw'])//max(1,int(opt['max_positions']))
                available=min(Decimal(str(available)),
                              Decimal(size.limit_krw(per,size_factor))/(Decimal(1)+FEE_RATE))
            except (KeyError,TypeError,ValueError,ArithmeticError,ImportError):
                pass
        rr=None
        try:
            # 0.3.4 (#149): reward/risk <= 1:0.5 -> smaller buy (rr_size_v0340), on top of the score factor.
            import rr_size_v0340 as rrs
            # Only REVERSAL_UP carries the up targets + 11.20(2) lookback stop the evaluation uses.
            if _kind_for(c,order)[0]=='REVERSAL_UP':
                rr=rrs.ma_coin(order['tf'],order['market'],book['ask'],now)
            if rr is not None and rr['factor']<1:
                import market_score_size_v0200 as size
                from d_upbit import FEE_RATE
                opt=self.settings.snapshot()['frames'][order['tf']]
                per=size.limit_krw(int(opt['allocated_krw'])//max(1,int(opt['max_positions'])),size_factor)
                available=min(Decimal(str(available)),
                              Decimal(rrs.capped(per,rr['factor']))/(Decimal(1)+FEE_RATE))
        except Exception:
            rr=None
        res=old_buy(self,c,order,book,seen,available)
        if not res:
            try:
                limit_value=_dec_or_none(order['limit_price']);ask_value=_dec_or_none(book.get('ask'));size_value=_dec_or_none(book.get('ask_size'))
                if limit_value is not None and ask_value is not None and ask_value>limit_value:why='ASK_ABOVE_LIMIT'
                elif ask_value is not None and size_value is not None and int(size_value*_dec_or_none('0.5')*ask_value)<5000:why='ASK_DEPTH_UNDER_MIN_ORDER'
                else:why='NO_FILL_OTHER'
            except Exception:
                why='NO_FILL_UNKNOWN'
            _trace_event(self,order,book,now,0,why)
        if res:
            pos=c.execute("""SELECT * FROM positions
                WHERE tf=? AND market=? AND ref_at=? ORDER BY id DESC LIMIT 1""",
                (order['tf'],order['market'],order['ref_at'])).fetchone()
            if pos:
                _trace_event(self,order,book,now,1,'FILLED');_trace_emit(order['id'],order['market'],'FILLED',now)
                _on_real_buy(self,c,pos)
                _record_buy_size(c,pos['id'],score_at_buy,size_factor,rr)
                try:
                    # 0.9.2 (#213): keep the Upbit best bid / ask the fill saw (record only, never raises).
                    import fill_quote_v092 as fq
                    fq.record_buy(c,'coin',pos['id'],order['market'],'ma',order['tf'],str(pos['entry_at']),pos['entry'],pos['qty0'],
                                  source='UPBIT_BOOK_AT_FILL',**fq.from_coin_book(book))
                except Exception:
                    pass
                try:
                    # 1.3.0 (#256): 15-level depth snapshot right after the fill, background thread, record only.
                    import fill_depth_v130 as depth
                    depth.record_async(depth.root_of_ledger(self.path),'ma',pos['id'],order['market'],order['tf'],str(pos['entry_at']))
                except Exception:
                    pass
        return res
    ma.MACoinLedger._buy=buy

    previous_sell=ma.MACoinLedger._sell
    def scoped_sell(self,c,p,desired,price,at,reason,event_key=None):
        _table(c)
        row=c.execute('SELECT 1 FROM ma_v067_positions WHERE position_id=?',(p['id'],)).fetchone()
        # V067 positions use the verified v065 policy's original reason
        # names for target/stop orders. The former V067-only prefix gate
        # silently rejected ALL legitimate +2% first-profit sells.
        # Retain the legacy-policy isolation: only reasons from the
        # exact v065 policy or the v067 second-bar guard may pass.
        manual=(str(event_key or '').startswith('USER:') and
                str(reason).startswith('사용자 가상 강제매도 '))
        if not manual:
            if row is None or str(reason) not in (
                'MA_V018_PRE_FIRST_VERIFIED_LOW_CLOSE',
                'MA_V065_UP_PRE_FIRST_ENTRY_RETURN',
                'MA_V065_UP_AFTER_FIRST_ENTRY_PLUS_1',
                'MA_V065_UP_AFTER_SECOND_FIRST_TARGET_FLOOR',
                'MA_V1118_UP_FIRST_30PCT',
                'MA_V1118_UP_SECOND_35PCT',
                'MA_V1118_UP_AFTER_SECOND_TRAIL',
                'MA_V1118_STOP_MINUS_15',
                'MA_NL1120_LOOKBACK_LOW_CLOSE_STOP',
                'MA_V1118_HOLD_EXPIRY',
                'MA_V158_NO_FIRST_TARGET_24H',
                'MA_V158_UP_AFTER_FIRST_ENTRY_PLUS_3',
            ):
                return False
        return previous_sell(self,c,p,desired,price,at,reason,event_key=event_key)
    ma.MACoinLedger._sell=scoped_sell

    older_book=ma.MACoinLedger.process_book
    def book(self,raw,at=None):
        now=at or d_upbit.kst_now()
        if now.tzinfo is None:return 0
        _new_up_candidate(self,raw,now)
        _process_v067_exits(self,raw,now)
        try:
            filled=older_book(self,raw,at)
            if filled:
                from coin_book_gate_v0690 import invalidate      # 0.6.9: a fill may have opened a position: re-read the list at the next book
                invalidate(self)
            return filled
        except KeyError as error:
            # Preserve strict non-fabricated execution and the original
            # caller's MA_BOOK_PROCESS_FAIL handling. Store a rate-limited
            # exact source line so recurring legacy failures are diagnosable.
            symbol=str(raw.get('market') or '') if isinstance(raw,dict) else ''
            last=getattr(self,'_v088_keyerror_trace_seen',{})
            elapsed=time.monotonic()
            sig=(symbol,str(error))
            if elapsed-last.get(sig,0)>180:
                last[sig]=elapsed
                if len(last)>150:last.clear()
                self._v088_keyerror_trace_seen=last
                try:
                    import traceback
                    stack=traceback.extract_tb(error.__traceback__)
                    frame=stack[-1] if stack else None
                    location=(str(frame.name)+':'+str(frame.lineno)
                              if frame is not None else 'unknown')
                    self.write_issue('MA_BOOK_KEYERROR_SOURCE_V088',
                        symbol+' '+str(error)[:80]+' origin='+location,
                        severity='ERROR')
                except Exception:
                    pass
            raise
    ma.MACoinLedger.process_book=book

    # Observe the same genuine Upbit WS ticker on an independent, short,
    # bounded worker. No broker/network/SQLite work on the WS thread.
    prior_tick=trend.Coordinator.observe_coin_tick
    def verified_coin_tick(coord,code,price):
        runner=getattr(coord.rt,'coin_runner',None)
        ledger=getattr(runner,'ma_ledger',None) if runner else None
        if ledger is not None:
            if not hasattr(ledger,'_ma_v067_live_ticks'):
                ledger._ma_v067_live_ticks={}
            ledger._ma_v067_live_ticks[str(code)]=(price,time.monotonic())
            try:
                __import__('ma_clock_entry_v0790').ensure_started(runner)   # 0.7.9: clock driven entry scan + priority book for waiting orders
            except Exception:pass
            try:
                __import__('coin_target_recovery_v0830').ensure_started(runner)   # 0.8.3: take-profits the app was blind to are booked from public trade records
            except Exception:pass
            try:
                now=dt.datetime.now(KST)
                held=(str(code) in getattr(ledger,'_ma_v067_up_hold_symbols',set()))
                if held or any(2<=_bar_close(now,tf)[0]<=30
                       for tf in ('5m','30m','60m','day')):
                    pending=getattr(runner,'_ma_v074_tick_queue',None)
                    if pending is None:
                        pending=queue.Queue(maxsize=512)
                        runner._ma_v074_tick_queue=pending
                    worker=getattr(runner,'_ma_v074_tick_thread',None)
                    if worker is None or not worker.is_alive():
                        worker=threading.Thread(target=_v074_coin_tick_worker,
                            args=(runner,),daemon=True,
                            name='ARTITRADE_V074_UPBIT_MA_FIRST_FLIP')
                        runner._ma_v074_tick_thread=worker
                        worker.start()
                    # Prewatch samples every 5s; during the 10..2s execution
                    # window allow a genuine-ticker retry every 250ms.
                    with _LOCK:
                        gate=getattr(runner,'_ma_v079_ws_queue_gate',None)
                        if gate is None:
                            gate={};runner._ma_v079_ws_queue_gate=gate
                        remaining=[_bar_close(now,tf)[0] for tf in ('5m','30m','60m','day')
                                   if 2<=_bar_close(now,tf)[0]<=30]
                        cooldown=(.5 if held else
                                  .25 if remaining and policy.in_up_entry_window(min(remaining))
                                  else 5.0)
                        stamped=time.monotonic()
                        permitted=stamped-gate.get(str(code),0)>cooldown
                        if permitted:gate[str(code)]=stamped
                        if len(gate)>200:gate.clear()
                    if not permitted:_LANE['gate_skipped']+=1
                    if permitted:
                        try:
                            pending.put_nowait((str(code),time.monotonic()));_LANE['queued']+=1
                        except queue.Full:
                            _LANE['queue_full']+=1
                            _record_v074_ma_observation(str(code),'all',now.isoformat(),
                                'OPERATIONAL_MA_TICK_QUEUE_FULL')
            except (ValueError,TypeError,AttributeError,OverflowError) as exc:
                _record_v074_ma_observation(str(code),'all','LIVE',
                    'OPERATIONAL_MA_TICK_DISPATCH_'+type(exc).__name__)
        return prior_tick(coord,code,price)
    trend.Coordinator.observe_coin_tick=verified_coin_tick
    # MA currently-open symbols must remain in the vendor's existing ticker
    # and orderbook subscription sets even if rank/preload cohorts rotate.
    # No second Upbit socket, REST-as-book, lease or LIVE order is created.
    from coin_held_depth_v014 import install as install_ma_held_depth
    install_ma_held_depth(d_upbit)
    _install_shadow_guard(d_upbit)
    _INSTALLED=True
