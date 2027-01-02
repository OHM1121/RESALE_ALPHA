"""GMO v0.8.0: D+1 07:50 NXT / 08:50 KRX preparation and three staged PAPER entry intents.

Original completed-D signal, PAPER wallet, fees, fills, risk exits and BUY UUID
authority remain in the frozen projectgmo Engine. There is NO broker-order API.
NXT's early first received trade is not the official KRX opening auction.
Only verified same-venue 0B+0D can consume NXT PAPER liquidity.
"""
from __future__ import annotations
import datetime as dt
import math
import os
import threading
import time
from projectgmo.prices import plus_ticks, up_tick, minus_ticks, down_tick
from buy_execution_recovery_v082 import Intent

KST=dt.timezone(dt.timedelta(hours=9))
_INSTALLED=False
PHASE={"NXT":("075000","080000","085000"),"KRX":("085000","090000","153000")}
# Official 2026 CSAT session: NXT 08:00–08:50 is suspended on this day.
NXT_PREMARKET_CLOSED=frozenset(("2026-11-19","2027-01-04"))
BOOK_TRIGGER_STATUSES=("PREPARED","WAIT_FRESH_KRX_0B_OR_0D","WAIT_OFFICIAL_OPEN_OR_D_CLOSE_TOUCH",
                       "WAIT_BELOW_ALLOWED_CEILING","WAIT_VERIFIED_D_CLOSE","WAITING_SLOT")
ACTIVE=("NEW","OPEN")
# 1.4.5 (#275, owner 2026-12-08: a supply-demand candidate in the buy-wait list was not bought from the NXT open nor after 09:00 and nothing said why): every early
# `return` of the tick path of a plan now writes WHY into the plan (and the buy-wait row shows it), instead of leaving the plan silent (family EVENT_ONLY_VISIBILITY).
WAIT_REASON_LABEL={
    "NXT_ELIGIBILITY_UNVERIFIED":"NXT 거래 가능 종목으로 확인 안 됨",
    "NXT_NOT_SUBSCRIBED":"NXT 시세 구독 안 됨",
    "NXT_BOOK_STALE_OR_MISSING":"NXT 호가 없음·오래됨",
    "NXT_BOOK_INVALID":"NXT 호가 이상",
    "KRX_QUOTE_UNUSABLE":"KRX 시세·호가 없음",
    "PLAN_AFTER_OPEN":"개장 뒤에 만든 계획",
    "ASK_ABOVE_CONDITION":"매도1호가가 조건가보다 높음",
    "NXT_PRINT_PROXY":"NXT 호가 없음 · 체결가로 판단",
}
REST_AUTO_SECONDS=5.0          # 1.4.5 (#276): a waiting plan reads the official book itself every 5 s (one ka10004 per plan) when the stream does not give a fresh one
# 0.4.9 (#164, owner decision 2026-11-27): a PAPER BUY may be filled from two consecutive fresh 0D snapshots (no 0B print needed).
# The gaps are assumptions (order latency lower bound / how long the first snapshot stays relevant) and are logged per fill.
BOOK_CONFIRM_MIN_GAP=1.0
BOOK_CONFIRM_MAX_GAP=60.0

# 0.5.1 (#166, owner decision 2026-11-27): the D+1 entry is a three-rung split BUY decided BEFORE the venue opens (after the EWY change is
# known, before the NXT open) and recorded; the former "first ask + 2 ticks" single aggressive order and its three ceiling scenarios are gone.
#   rung 1 = the buy-condition price, 30 % of the per-stock limit; rung 2 = 1 % below rung 1, 35 %; rung 3 = 2 % below rung 2, 40 %.
# The owner's three shares add up to 105 %: the per-stock limit is never exceeded, so the last rung takes what is left (35 %).
LADDER_ENABLED=True
# 1.4.7 (owner 2026-12-08, HD건설기계: bought 1 share at 81,400 although the condition was 82,100): the split is 60 % / 25 % / 15 % (rung 1 / 2 / 3); the per-stock limit stays seed / simultaneous holdings of the operation settings
LADDER_FRACTIONS=(0.60,0.25,0.15)
LADDER_FRACTIONS_V0510=(0.30,0.35,0.40)       # 1.4.6 and before, kept for the record
LADDER_DROPS=(0.0,0.01,0.02)                  # the 0.5.1 geometry (kept for the record and its tests)
# 1.0.4 / 1.0.5 (#228 / #229, owner 12-04, PJ전자 12-03): the 1 % / 2 %-below-the-PREVIOUS-rung geometry left 70 % of the limit unbought (rungs 4,880 / 4,780 under a stock
# trading at 4,885). 1.0.4 put every rung on the condition price; the owner then set the geometry: rung 2 = 0.5 % and rung 3 = 2 % BELOW THE CONDITION PRICE (not chained).
# Rung 1 (30 %) and every rung at or above the current price are bought at once at the current price (0.5.2); the cheaper rungs rest and fill when a trade comes down to them.
LADDER_DROPS_OWNER_V105=(0.0,0.005,0.02)
LADDER_DROPS_OWNER_V104=(0.0,0.0,0.0)           # 1.0.4 (all rungs on the condition price), kept for the record
LADDER_SUFFIX=("L1","L2","L3","GAP")

def compute_ladder(condition,budget,fee,drops=None,from_condition=False,fractions=None):
    """Rungs [{rung, price, budget_fraction, quantity}] from the buy-condition price and the per-stock limit. Prices are floored to a tick.
    `drops` default = the 0.5.1 geometry (each drop from the PREVIOUS rung); `from_condition=True` (1.0.5): each drop from the condition price."""
    drops=LADDER_DROPS if drops is None else drops
    prices=[int(down_tick(int(condition)))]
    for drop in drops[1:]:
        prices.append(int(down_tick((int(condition) if from_condition else prices[-1])*(1.0-drop))))
    left=1.0;rungs=[]
    for index,(price,fraction) in enumerate(zip(prices,LADDER_FRACTIONS if fractions is None else fractions),1):
        use=round(min(fraction,left),6);left=round(left-use,6)
        qty=int(math.floor(float(budget)*use/(price*(1.0+float(fee))))) if price>0 and use>0 else 0
        rungs.append({"rung":index,"price":price,"budget_fraction":use,"quantity":qty})
    return rungs

def _now():
    return dt.datetime.now(KST)

def _stamp(raw):
    try:
        t=dt.datetime.fromisoformat(str(raw))
        return t if t.tzinfo is not None else None
    except (ValueError,TypeError):
        return None

def _verified(tick,clock):
    # GMO runs on the ONE Kiwoom shared 0B dispatcher. A malformed value
    # from a partial/out-of-order frame must not raise into the dispatcher
    # and starve unrelated AT/CW/MA/Trend tick processing.
    if (not isinstance(tick,(tuple,list)) or len(tick)<9
            or tick[7] not in ("NXT","KRX")):
        return None
    t=_stamp(tick[6])
    if t is None or not __import__('fresh_rule_v0680').print_ok((clock-t).total_seconds()):
        return None
    from d_minute_repair_fast import exchange_stamp_is_fresh
    if not exchange_stamp_is_fresh(tick[8],tick[6]):
        return None
    try:
        price=float(tick[4]);volume=float(tick[5])
    except (TypeError,ValueError,OverflowError):
        return None
    if (not str(tick[0]).strip() or not math.isfinite(price)
            or not math.isfinite(volume) or price<=0 or volume<=0):
        return None
    return t

def _venue_phase(venue,at):
    """One KRX special-session calendar for D+1 PAPER preparation and entry."""
    day=at.date().isoformat()
    if venue=="NXT" and day in NXT_PREMARKET_CLOSED:return None
    if venue=="KRX":
        from krx_session_v041 import SPECIAL_SESSIONS,START,END
        start,end=SPECIAL_SESSIONS.get(day,(START,END))
        def clock(minute):
            return f"{minute//60:02d}{minute%60:02d}00"
        return clock(start-10),clock(start),clock(end)
    return PHASE.get(venue)


def _valid_phase(venue,at,prepare=False):
    phase=_venue_phase(venue,at)
    if not phase:return False
    hhmmss=at.strftime("%H%M%S")
    if prepare:
        return phase[0]<=hhmmss<phase[1]
    return phase[1]<=hhmmss<phase[2]

def _d1_verified(service,signal,at):
    try:
        from d_gmo_runtime import _next_day
        return signal.entry_date==at.date().isoformat() and (
            _next_day(signal.event_date,service.root)==signal.entry_date)
    except (ValueError,TypeError,KeyError,OSError,RuntimeError):
        return False

class Preplanner:
    LADDER_DROPS_ACTIVE=LADDER_DROPS_OWNER_V105
    LADDER_FROM_CONDITION=True
    def __init__(self,service,clock=_now):
        self.service=service
        self.clock=clock
        self.lock=threading.RLock()
        self.plans={}
        self._v082_intents={}
        self._ladders={}
        self.runner=None
        self.rest_fetch=None                        # 1.4.5 (#276): callable(code,venue)->{"ask","bid","ask_qty"} | None; set by install() (official ka10004); None = no automatic book inquiry
        self.status={"loop_at":"","last_error":"","auto_rest_calls":0,"auto_rest_bought_orders":0}
        self._skipped=set()

    def _skip(self,code,venue,at,reason,detail=""):
        """1.4.5: a D+1 candidate of today for which NO plan is made says why, once per (day, code, venue, reason) in the audit log."""
        key=(at.date().isoformat(),str(code),venue,reason)
        if key in self._skipped:return
        self._skipped.add(key)
        try:self.service.engine._log(code,"GMO_D1_NO_PLAN_V145","venue=%s reason=%s %s"%(venue,reason,detail),at.isoformat())
        except Exception:pass

    def _wait(self,plan,at,reason):
        """Remember WHY a plan did nothing on this tick (shown in the buy-wait row); never changes the plan's status or any order."""
        try:
            plan["wait_reason"]=reason
            plan["wait_reason_at"]=at.isoformat(timespec="seconds")
        except Exception:
            pass

    def _key(self,code,venue,at):
        return at.date().isoformat(),str(code),venue

    def _runner(self):
        """The stock runner: set by the subscription hook, else the one of the running app (the hook may not have run yet at 07:50)."""
        runner=self.runner
        if runner is not None:return runner
        try:
            import android_live_bridge as bridge
            return getattr(getattr(bridge,"_RUNTIME",None),"stock_runner",None)
        except Exception:
            return None

    def _nxt_allowed(self,code,at):
        runner=self._runner()
        if runner is None:return False
        try:return bool(runner.nxt_snapshot.allows(code,at.strftime("%Y%m%d")))
        except (AttributeError,ValueError):return False

    def presetup(self,at=None):
        """0.5.3 (owner 2026-11-27): do the D+1 setup in the quiet morning hours, not at the open.

        On a trading day, from 06:00 and before the preparation window of each venue (NXT 07:50, KRX 08:50), once the EWY value is VERIFIED:
        create the plans of the D+1 candidates and their recorded split-buy ladders from the already-completed D data (D close x EWY).
        Nothing is ordered: orders are still placed from the first fresh quote after the open. Idempotent; the normal `prepare` finds the plans.
        """
        at=at or self.clock()
        if not LADDER_ENABLED or at.weekday()>=5 or not self._entry_authorized():return ()
        import night_futures_gate_v0260 as night
        if night.state(at).get("status")!="VERIFIED":return ()
        made=[]
        for venue in ("NXT","KRX"):
            made.extend(self.prepare(venue,at,preset=True))
        return tuple(made)

    def prepare(self,venue,at=None,recovery=False,preset=False):
        at=at or self.clock()
        normal=_valid_phase(venue,at,True)
        # 1.4.5: a restart / late start inside the NXT session is recovered like the KRX one (12-03 had NO NXT plan at all because the engine was not up in 07:50-08:00)
        late=bool(recovery and _valid_phase(venue,at))
        phase_now=_venue_phase(venue,at)
        early=bool(preset and phase_now and "060000"<=at.strftime("%H%M%S")<phase_now[0])
        if not (normal or late or early):return ()
        if not self._entry_authorized():return ()
        service=self.service
        made=[]
        with self.lock,service._lock,service.engine._lock:
            for code,signal in list(service.engine.signals.items()):
                if not _d1_verified(service,signal,at):
                    if signal.entry_date==at.date().isoformat():
                        self._skip(code,venue,at,"D1_NOT_VERIFIED","D=%s D1=%s"%(signal.event_date,signal.entry_date))
                    continue
                existing=service.engine.positions.get(code)
                if existing is not None and (venue=="NXT" or
                    existing.entry_date!=signal.entry_date or existing.stage!="NORMAL" or
                    existing.pending_sell_id or existing.first_profit_triggered or
                    existing.first_filled_qty or existing.second_filled_qty):
                    self._skip(code,venue,at,"POSITION_EXISTS","entry=%s stage=%s"%(existing.entry_date,existing.stage))
                    continue
                if any(f.get("code")==code and str(f.get("time",""))[:10]==signal.entry_date
                       for f in service.engine.fills):
                    self._skip(code,venue,at,"SOLD_TODAY_NO_REBUY")
                    continue
                # NXT membership is an independently cached venue-eligibility
                # fact, NOT a live trade or orderbook. Prepare the entire
                # D-confirmed scenario even if the membership snapshot has
                # not arrived yet; such a plan cannot issue a BUY until
                # self._nxt_allowed() is independently verified at execution.
                nxt_verified=(venue!="NXT" or self._nxt_allowed(code,at))
                key=self._key(code,venue,at)
                prior=self.plans.get(key)
                if prior is not None:
                    if (venue=="NXT" and nxt_verified and
                        prior["status"]=="WAIT_NXT_ELIGIBILITY"):
                        prior["status"]="PREPARED"
                        prior["nxt_eligibility_verified"]=True
                        prior["eligibility_verified_at"]=at.isoformat()
                        made.append(code)
                    continue
                per_stock=float(service.engine.cfg.seed)/max(1,int(service.engine.cfg.max_positions))
                used=sum(float(f.get("paid") or 0) for f in service.engine.buy_fills
                         if f.get("code")==code and str(f.get("time",""))[:10]==signal.entry_date)
                # All three scenario/quantity formulas are ready ten minutes
                # before opening; NO price or exact shares may be invented.
                # Cash, existing positions and reservations are revalidated
                # by the original order engine at the actual market opening.
                cash_snapshot=max(0.0,float(service.engine.cash)-
                                  float(service.engine._reserved_cash()))
                indicative_budget=max(0.0,min(per_stock-used,cash_snapshot))
                scenario_templates=[
                    {"scenario":1,"price_rule":"VERIFIED_OPEN_OR_BELOW",
                     "limit_price":None,"quantity":None},
                    {"scenario":2,"price_rule":"VERIFIED_OPEN_PLUS_1_EXCHANGE_TICK",
                     "limit_price":None,"quantity":None},
                    {"scenario":3,"price_rule":"VERIFIED_OPEN_PLUS_2_EXCHANGE_TICKS",
                     "limit_price":None,"quantity":None}]
                opening_hhmm=_venue_phase(venue,at)[1]
                opening_at=at.replace(hour=int(opening_hhmm[:2]),
                                      minute=int(opening_hhmm[2:4]),
                                      second=0,microsecond=0)
                plan={"code":code,"venue":venue,"event_date":signal.event_date,
                      "entry_date":signal.entry_date,
                      "prepared_at":at.isoformat(timespec="seconds"),
                      "opening_at":opening_at.isoformat(),
                      "max_budget_won":per_stock,"spent_won":used,
                      "indicative_remaining_budget_won":indicative_budget,
                      "buy_fee_rate":float(service.engine.cfg.buy_fee),
                      "scenario_templates":scenario_templates,
                      "quantity_formula":"floor(remaining_authorized_budget / "
                          "(verified_open_plus_2ticks * (1+buy_fee)))",
                      "requires_live_price_at_prepare":False,
                      "opening_quote_required_for_final_price_and_qty":True,
                      "nxt_eligibility_verified":bool(nxt_verified),
                      "status":"PREPARED" if nxt_verified
                                 else "WAIT_NXT_ELIGIBILITY",
                      "scenario":0,"opening_price":None,
                      "opening_source":None,"order_id":None,
                      "late_recovery":bool(late),"venue_schedule":_venue_phase(venue,at),
                      "preset_at":at.isoformat(timespec="seconds") if early else None}
                self.plans[key]=plan
                if LADDER_ENABLED:
                    try:self._ensure_ladder(plan,signal,at)
                    except Exception as exc:plan["ladder_error"]=type(exc).__name__+":"+str(exc)[:100]
                if nxt_verified:made.append(code)
                service.engine._log(code,"GMO_D1_PREPLAN_READY",
                    f"venue={venue} D={signal.event_date} D1={signal.entry_date} "
                    f"budget={per_stock:.0f} eligible={nxt_verified} "
                    f"at={plan['prepared_at']}",at.isoformat())
        return tuple(made)

    def active_codes(self,at=None):
        at=at or self.clock()
        with self.lock:
            return {code for (day,code,_),p in self.plans.items()
                    if day==at.date().isoformat() and
                    p["status"] not in ("COMPLETED","EXPIRED","BLOCKED","SOLD")}

    def _entry_authorized(self):
        """Respect existing account LIVE toggle; PAPER stays the default."""
        try:
            import android_live_bridge as bridge
            runtime=getattr(bridge,"_RUNTIME",None)
        except (ImportError,AttributeError):
            runtime=None
        if runtime is not None and runtime.live_enabled("stock"):
            return bool(runtime.kiwoom.ready())
        # Never downgrade a requested but unavailable LIVE account to PAPER.
        return os.environ.get("ARTITRADE_REAL_MODE")!="1"

    def _paper_only(self):
        # Existing method name preserved for old callers/tests.
        return self._entry_authorized()

    def _open_buy(self,engine,code):
        return next((o for o in engine.orders.values() if o.side=="BUY"
                     and o.code==code and o.state in ACTIVE),None)

    def _clear_nxt(self,at):
        if at.strftime("%H%M%S")<"085000":
            return
        service=self.service;eng=service.engine
        changed=False
        with self.lock,service._lock,eng._lock:
            # Recover even after an app restart that lost transient preplan
            # memory: the ORIGINAL order journal is the cancellation authority.
            for o in tuple(eng.orders.values()):
                if (o.side=="BUY" and o.purpose.startswith("D+1_V097_NXT_")
                    and str(o.time)[:10]<=at.date().isoformat() and o.state in ACTIVE):
                    eng._cancel(o,"NXT 08:50 session ended; KRX preplan separate",at.isoformat())
                    if o.state=="CANCEL_REQUESTED":
                        eng.acknowledge_cancel(o.id,at.isoformat())
                    changed=True
            for (day,code,venue),plan in list(self.plans.items()):
                if venue!="NXT" or day!=at.date().isoformat():
                    continue
                if plan["status"] not in ("COMPLETED","SOLD"):
                    plan["status"]="EXPIRED"
                plan["closed_at"]=at.isoformat()
            if changed:service._persist(True)

    def background(self):
        svc=self.service
        while not svc._stop.is_set():
            at=self.clock()
            try:
                # At 08:50 NXT is closed: finalize any outstanding NXT intent
                # BEFORE preparing the KRX 09:00 budget and scenarios.
                phase=_venue_phase("KRX",at)
                if phase and phase[0]<=at.strftime("%H%M%S")<phase[1]:
                    self._clear_nxt(at)
                self.presetup(at)
                if _valid_phase("NXT",at,True):
                    self.prepare("NXT",at)
                if _valid_phase("KRX",at,True):
                    self.prepare("KRX",at)
                # 1.4.5: a late start inside a session builds the plans without waiting for a tick of that stock (a quiet stock may have none for minutes)
                for venue in ("NXT","KRX"):
                    if _valid_phase(venue,at):self.prepare(venue,at,recovery=True)
                self.retry_ladders(at)
                self.auto_rest_step(at)
                self.status["loop_at"]=at.isoformat(timespec="seconds")
            except Exception as e:
                svc.last_error="GMO_PREPLAN_"+type(e).__name__+": "+str(e)[:120]
                self.status["last_error"]=svc.last_error
            hhmm=at.strftime("%H%M")
            # Apply the same scheduling budget on ordinary and special days.
            current=at.hour*3600+at.minute*60+at.second
            near_start=near_open=False
            for v in ("NXT","KRX"):
                phase=_venue_phase(v,at)
                if not phase:continue
                prep=int(phase[0][:2])*3600+int(phase[0][2:4])*60
                opening=int(phase[1][:2])*3600+int(phase[1][2:4])*60
                near_start |= abs(current-prep)<=60
                near_open |= -180<=current-opening<=120
            svc._stop.wait(.5 if near_start or near_open else 4.0)

    def on_tick(self,tick,venue):
        at=self.clock()
        phase=_venue_phase("KRX",at)
        if venue=="KRX" and phase:
            seconds=at.hour*3600+at.minute*60+at.second
            opening=int(phase[1][:2])*3600+int(phase[1][2:4])*60
            if opening<=seconds<opening+600:self._clear_nxt(at)
        if not self._entry_authorized() or not _valid_phase(venue,at):return
        t=_verified(tick,at)
        if t is None or tick[7]!=venue:return
        code=str(tick[0]);service=self.service
        key=self._key(code,venue,at)
        plan=self.plans.get(key)
        if plan is None and venue in ("KRX","NXT"):
            # Restarted after open: re-arm only the authentic D+1 signal.
            self.prepare(venue,at,recovery=True)
            plan=self.plans.get(key)
        if plan is None or plan["status"] in ("EXPIRED","BLOCKED","SOLD","COMPLETED"):
            return
        phase=_venue_phase(venue,at)
        if not phase:return
        opening=at.replace(hour=int(phase[1][:2]),
                           minute=int(phase[1][2:4]),second=0,microsecond=0)
        if plan["prepared_at"]>=opening.isoformat() and not plan.get("late_recovery"):
            self._wait(plan,at,"PLAN_AFTER_OPEN")
            return
        if venue=="NXT":
            if not self._nxt_allowed(code,at):
                self._wait(plan,at,"NXT_ELIGIBILITY_UNVERIFIED");return
            if plan["status"]=="WAIT_NXT_ELIGIBILITY":
                plan["status"]="PREPARED"
                plan["nxt_eligibility_verified"]=True
                plan["eligibility_verified_at"]=at.isoformat()
            runner=self.runner
            subscribed=any(code+"_NX" in group for group in getattr(runner,"_subscribed_groups",{}).values())
            if not subscribed:
                self._wait(plan,at,"NXT_NOT_SUBSCRIBED");return
            # Pin the opening reference from the FIRST verified 0B even
            # if 0D delivery follows it. Never replace it with a later print.
            opener=plan.get("opening_price")
            if opener is None:
                if at.strftime("%H%M%S")>"080003" and not LADDER_ENABLED:
                    plan["status"]="OPEN_NOT_VERIFIED"
                    return
                # 1.4.5: the split-buy ladder does not use the opening price (its condition is D close x EWY), so a stock whose first NXT print comes after
                # 08:00:03 must NOT be shut out of the whole NXT session (it was: status OPEN_NOT_VERIFIED, no order, no reason).
                opener=int(tick[4])
                plan["opening_price"]=opener
                plan["opening_source"]="FIRST_RECEIVED_NXT_0B_PREARMED" if at.strftime("%H%M%S")<="080003" else "FIRST_RECEIVED_NXT_0B_AFTER_OPEN_LADDER_ONLY"
            with service._lock:
                book=service.priority_books.get((code,"NXT"))
            usable=bool(book) and book[4].tzinfo is not None and __import__('fresh_rule_v0680').book_ok((at-book[4]).total_seconds())
            if usable:
                ask,bid,ask_qty,bid_qty=map(int,book[:4])
                usable=not (ask<=0 or bid<=0 or ask<bid or ask_qty<=0)
                if not usable:self._wait(plan,at,"NXT_BOOK_INVALID")
            else:
                self._wait(plan,at,"NXT_BOOK_STALE_OR_MISSING")
            if not usable:
                # 1.4.5 (#276, 12-08 267270: 139 NXT prints from 08:00:15 but NOT ONE NXT 0D book, ask / size always 0, while every print was at or below the condition
                # price): the plan is not silenced by the missing book any more. The orders of the recorded ladder are placed from the real print and a marketable rung is
                # filled only up to the VOLUME of the real print at or below its limit (`_ladder_step`, labelled NXT_PRINT_VOLUME_PROXY_NO_BOOK; not a broker fill).
                if plan.get("wait_reason") not in ("NXT_BOOK_STALE_OR_MISSING","NXT_BOOK_INVALID"):self._wait(plan,at,"NXT_PRINT_PROXY")
                plan["book_mode"]="NXT_PRINT_PROXY_V145"
                self._step(plan,at,int(tick[4]),0,0,venue,tick=tick,bid=0)
                return
            last=int(tick[4]);qty_depth=max(1,ask_qty)      # 0.5.1 (R15): the whole displayed size (was ask_qty//2)
            self._step(plan,at,last,ask,qty_depth,venue,tick=tick,bid=bid)
        else:
            from d_gmo_runtime import _number
            opener=service.opens.get((code,at.date().isoformat()))
            if opener is not None and int(opener)>0:
                plan["opening_price"]=int(opener)
                plan["opening_source"]="VERIFIED_KRX_OFFICIAL_OPEN"
            # Never infer an official open from the first post-restart tick.
            q=service._quote(tick)
            if q is None:
                self._wait(plan,at,"KRX_QUOTE_UNUSABLE");return
            ask=int(q.ask)
            last=int(q.last)
            # A genuine fresh 0B print may support a clearly labelled
            # volume-bounded PAPER proxy when 0D is missing. Never substitute
            # it for a verified broker ask or a LIVE execution.
            self._step(plan,at,last,ask,max(0,int(q.ask_size)),venue,q=q,tick=tick)

    def _step(self,plan,at,last,ask,depth,venue,q=None,tick=None,bid=None,place_only=False):
        svc=self.service;engine=svc.engine
        code=plan["code"];signal=engine.signals.get(code)
        if not signal or not _d1_verified(svc,signal,at):return
        # This wrapper creates original PAPER wallet intents ONLY. The user's
        # real broker toggles/permissions are not activated here.
        if os.environ.get("ARTITRADE_REAL_MODE")=="1":return
        paper_print=False
        if venue=="KRX" and q is not None and int(depth)<=0 and tick is not None and len(tick)>=9:
            recv=_stamp(tick[6]);exchange=_stamp(tick[8])
            try:
                valid=(recv is not None and exchange is not None and
                    int(tick[5])>0 and int(tick[4])==int(last) and
                    str(tick[0])==code and tick[7]=="KRX" and
                    __import__('fresh_rule_v0680').print_ok(abs((at-recv).total_seconds())) and
                    __import__('fresh_rule_v0680').print_ok(abs((at-exchange).total_seconds())))
            except (TypeError,ValueError,OverflowError):
                valid=False
            paper_print=bool(valid)
        if venue=="KRX" and int(depth)<=0 and int(ask)<=0 and not paper_print:
            plan["status"]="WAIT_FRESH_KRX_0B_OR_0D"
            return
        if LADDER_ENABLED:
            return self._ladder_step(plan,at,last,ask,depth,venue,q,tick,bid,place_only,paper_print)
        # 0.2.6 (owner 2026-11-22): supply-demand has NO opening time block;
        # only its D+1 price ceiling follows the night change (below).
        import night_futures_gate_v0260 as night
        opener=plan.get("opening_price")
        close_value=int(getattr(signal,"event_close",0) or 0)
        # 0.2.6 (owner 2026-11-22): the D+1 price condition is ONE ceiling,
        # D close x (1 + night change), replacing "below open OR below D
        # close". Unverified night value -> the former rule, recorded.
        night_ceiling,night_info=night.gmo_ceiling(close_value,at)
        plan["night_futures"]={k:night_info.get(k) for k in
            ("date","status","change_pct","source","reason","raw_ceiling","ceiling")}
        if night_ceiling is not None and int(night_ceiling)>0:
            reference=int(night_ceiling)
            caps=(reference,reference,reference)
            plan["entry_reference_source"]="EWY_ADJUSTED_D_CLOSE"
        elif opener is not None and int(opener)>0:
            reference=int(opener)
            caps=(reference,plus_ticks(reference,1),plus_ticks(reference,2))
            plan["entry_reference_source"]="VERIFIED_KRX_OFFICIAL_OPEN"
            # Original D+1 trading policy is OR. The strict-below D close
            # condition must not disappear just because an official open
            # was verified below the D close.
            if venue=="KRX" and close_value>0:
                strict_cap=int(minus_ticks(close_value,1))
                if strict_cap>caps[2]:
                    caps=(caps[0],caps[1],strict_cap)
                    plan["entry_reference_source"]="VERIFIED_D_CLOSE_STRICT_BELOW"
        elif venue=="KRX":
            reference=close_value
            if reference<=0:
                plan["status"]="WAIT_VERIFIED_D_CLOSE"
                return
            strict_cap=int(minus_ticks(reference,1))
            if touch_ref:=max(int(last),int(ask)):
                if touch_ref>strict_cap:
                    plan["status"]="WAIT_OFFICIAL_OPEN_OR_D_CLOSE_TOUCH"
                    return
            caps=(strict_cap,strict_cap,strict_cap)
            plan["entry_reference_source"]="VERIFIED_D_CLOSE_ONLY"
        else:return
        # Only a real same-venue verified 0B exchange timestamp may drive
        # the recovery command. A missing/expired quote leaves the original
        # plan waiting; no backfilled print or fake order acknowledgement.
        proof=None
        if tick is not None and len(tick)>=9:
            stamp=_stamp(tick[8])
            if stamp is not None and __import__('fresh_rule_v0680').print_ok(abs((at-stamp).total_seconds())):
                best_bid=(bid if bid is not None else getattr(q,"bid",0))
                proof={"symbol":code,"exchange_ms":int(stamp.timestamp()*1000),
                       "ask":int(ask),"bid":int(best_bid or 0),
                       "ask_size":max(0,int(depth))}
        if paper_print:
            plan["entry_quote_proof"]="KRX_0B_VOLUME_BOUNDED_PAPER_PROXY_NOT_BROKER"
            plan["v082_recovery"]={"action":"PAPER_ONLY_PRINT_PROXY",
                "broker_ack_verified":False,"volume_source":"VERIFIED_KRX_0B"}
        if proof is not None and not paper_print:
            intent_key=(plan["entry_date"],code,venue)
            intent=self._v082_intents.get(intent_key)
            if intent is None:
                try:
                    per=float(engine.cfg.seed)/max(1,int(engine.cfg.max_positions))
                    # v082 validates its own 2-tick ceiling. For the D
                    # close OR branch it must use an anchor whose two-tick
                    # ceiling is no HIGHER than D close minus one tick.
                    # Otherwise the previously verified cheaper opening
                    # incorrectly suppresses a separately eligible D close.
                    intent_anchor=int(reference)
                    if plan.get("entry_reference_source")=="EWY_ADJUSTED_D_CLOSE":
                        # Intent allows anchor + 2 ticks; keep that <= ceiling.
                        intent_anchor=max(1,int(minus_ticks(reference,2)))
                    elif venue=="KRX" and plan.get("entry_reference_source")=="VERIFIED_D_CLOSE_STRICT_BELOW":
                        intent_anchor=max(1,int(minus_ticks(close_value,3)))
                    intent=Intent("gmo","stock",code,
                        plan["entry_date"]+":"+venue,str(intent_anchor),str(per),
                        str(engine.cfg.buy_fee))
                    self._v082_intents[intent_key]=intent
                except (ValueError,TypeError,ArithmeticError):
                    intent=None
            if intent is not None:
                observed=intent.quote(proof,int(at.timestamp()*1000))
                plan["v082_recovery"]=dict(intent.status(),
                    action=observed.get("action"),
                    quote_reason=observed.get("reason"),
                    original_order_owner="GMO_ORIGINAL_WALLET_EXPLICIT_REAL_OR_PAPER")
                if observed.get("action")=="WAIT":
                    plan["status"]="WAIT_VERIFIED_RECOVERY_BOOK"
                    return
        # Resolve pre-created rule templates only from the original verified
        # opening reference; preflight NEVER substitutes a prior close.
        for template,price in zip(plan.get("scenario_templates",()),caps):
            template["limit_price"]=int(price)
        # A verified same-session trade PRINT is not an executable ASK.
        # Only the original paper_match_krx_print_proxy can consume it,
        # capped at <=10% of actual print volume. Never route to broker.
        touch=max(int(last),int(ask) if int(ask)>0 else int(last))
        scenario=next((i+1 for i,cap in enumerate(caps) if touch<=cap),0)
        if not scenario:
            plan["status"]="WAIT_BELOW_ALLOWED_CEILING"
            return
        cap=caps[scenario-1]
        changed=False
        with self.lock,svc._lock,engine._lock:
            if any(f.get("code")==code and str(f.get("time",""))[:10]<=plan["entry_date"]
                   for f in engine.fills):
                plan["status"]="SOLD";return
            pos=engine.positions.get(code)
            if pos and (pos.entry_date!=plan["entry_date"] or
                        pos.stage!="NORMAL" or pos.exit_stage or pos.pending_sell_id or
                        pos.first_profit_triggered or pos.first_filled_qty or pos.second_filled_qty):
                plan["status"]="BLOCKED";return
            active=self._open_buy(engine,code)
            if active is not None and not active.purpose.startswith("D+1_V097_"+venue+"_"):
                # Respect old pending or unresolved orders. Never double-submit.
                return
            if active is None:
                other_pending=sum(1 for o in engine._active_buys()
                                  if o.code not in engine.positions)
                if pos is None and len(engine.positions)+other_pending>=engine.cfg.max_positions:
                    plan["status"]="WAITING_SLOT";return
                per=float(engine.cfg.seed)/max(1,int(engine.cfg.max_positions))
                spent=float(pos.cost_basis) if pos is not None else 0.0
                reserved_own=0.0
                available=max(0.0,engine.cash-engine._reserved_cash())
                budget=min(max(0.0,per-spent),available)
                # Reserve against the WORST permitted +2 tick price from onset.
                worst=caps[2]
                qty=math.floor(budget/(worst*(1+engine.cfg.buy_fee)))
                plan["finalized_max_quantity_at_plus2_ticks"]=int(qty)
                plan["finalized_budget_at_open_won"]=float(budget)
                for item in plan.get("scenario_templates",()):
                    item["quantity"]=int(qty)
                if qty<1:
                    plan["status"]="COMPLETED" if pos else "INSUFFICIENT_BUDGET"
                    return
                if code+"|"+signal.entry_date in engine.used and pos is None:
                    prior_own=any(o.code==code and o.side=="BUY" and
                        o.purpose.startswith("D+1_V097_NXT_") and
                        o.state=="CANCELED" and str(o.time)[:10]==signal.entry_date
                        for o in engine.orders.values())
                    if not (venue=="KRX" and prior_own):
                        plan["status"]="BLOCKED";return
                engine._v097_managed_codes.add(code)
                # Scenario 1 is an IMMEDIATE aggressive +2-tick limit, not
                # a best-ask-sized passive order. Original 0B/0D matcher
                # still fills only proved actual PAPER liquidity at or below
                # the limit, then keeps the SAME intent for residual shares.
                active=engine._order(code,"BUY",f"D+1_V097_{venue}_S{scenario}",
                                      int(reference),int(caps[2]),int(qty),at.isoformat())
                if proof is not None:
                    intent=self._v082_intents.get((plan["entry_date"],code,venue))
                    if intent is not None:
                        try:
                            intent.submit(str(active.id),str(qty),proof["exchange_ms"])
                            intent.acknowledge(str(active.id))
                        except (RuntimeError,ValueError,ArithmeticError) as issue:
                            plan["v082_order_audit"]=(type(issue).__name__+
                                ":"+str(issue)[:100])
                engine.used.add(code+"|"+signal.entry_date)
                changed=True
            elif scenario>int(plan.get("scenario") or 0):
                # Replace only a still-active PAPER intent's limit; never create
                # simultaneous scenario orders or exceed the fixed +2 cap.
                active.limit=max(int(active.limit),int(cap))
                active.purpose=f"D+1_V097_{venue}_S{scenario}"
                engine._log(code,"GMO_D1_SCENARIO_ESCALATED",
                            f"order={active.id} S{scenario} limit={active.limit}",at.isoformat())
                changed=True
            plan.update(status="ORDER_PENDING",scenario=max(int(plan.get("scenario") or 0),scenario),
                        limit_price=int(active.limit),order_id=active.id,
                        ceiling_2ticks=int(caps[2]),requested_qty=int(active.requested))
            before=int(active.filled)
            if venue=="NXT" and depth>0 and ask<=active.limit and last<=active.limit:
                # PAPER only; live NXT 0B trade AND same-venue fresh 0D depth.
                px=min(int(active.limit),up_tick(ask*(1+engine.cfg.paper_buy_slip)))
                remaining=active.requested-active.filled
                available=math.floor(engine.cash/(px*(1+engine.cfg.buy_fee)))
                unspent=max(0.0,float(engine.cfg.seed)/max(1,int(engine.cfg.max_positions))-
                            (pos.cost_basis if pos else 0.0))
                per_left=math.floor(unspent/(px*(1+engine.cfg.buy_fee)))
                qty=min(depth,remaining,available,per_left)
                if qty>0:
                    engine.fill(active.id,int(qty),float(px),at.isoformat())
            elif venue=="KRX" and q is not None and not place_only and not self._tick_already_matched(code,tick):
                # Original KRX PAPER matcher uses actual 0B+0D or bounded genuine
                # 0B trade proxy. Never call the broker adapter.
                engine.paper_match(q)
                if int(getattr(q,"ask_size",0))<=0 and paper_print:
                    # This is an explicitly labelled PAPER approximation from
                    # a fresh real 0B print, NOT a broker order/fill or 0D.
                    engine.paper_match_krx_print_proxy(q,int(tick[5]),
                        buy_missing_book=True,sell_missing_book=False)
            actual=engine.orders.get(active.id)
            if actual is not None:
                plan["v082_actual_order_status"]={
                    "original_order_id":str(actual.id),
                    "original_state":str(actual.state),
                    "is_native_wallet_order":True,"broker_ack_verified":False,
                    "original_requested_qty":int(actual.requested),
                    "original_filled_qty":int(actual.filled),
                    "original_unfilled_qty":max(0,int(actual.requested)-int(actual.filled)),
                    "aggressive_ceiling_2ticks":int(caps[2])}
            if actual is not None and actual.filled>before:
                changed=True
                plan["filled_qty"]=int(actual.filled)
                plan["status"]="PARTIALLY_FILLED" if actual.state!="FILLED" else "FILLED"
            if actual is not None and actual.state=="FILLED":
                pos=engine.positions.get(code)
                if pos is not None and pos.cost_basis >=float(engine.cfg.seed)/max(1,int(engine.cfg.max_positions))-caps[2]:
                    plan["status"]="COMPLETED"
            if changed:
                svc._persist(True)

    # ------------------------------------------------------------------ 0.5.1 (#166) three-rung split BUY
    def _ensure_ladder(self,plan,signal,at):
        """The split-buy plan of a D+1 entry: computed once after the EWY change is known and before the NXT open, then recorded.

        Condition price = D close x (1 + EWY change) floored to a tick (`night_futures_gate_v0260.gmo_ceiling`). When the EWY value is still
        unverified at the NXT open (08:00) or later, the D-close-only rule (D close minus one tick) is used and the reason is recorded; the
        official-open branch of the former rule cannot be known before the open.
        """
        ladder=plan.get("ladder")
        if ladder:return ladder
        key=(plan["entry_date"],plan["code"])
        shared=self._ladders.get(key)
        if shared:
            plan["ladder"]=shared
            return shared
        close_value=int(getattr(signal,"event_close",0) or 0) if signal is not None else 0
        if close_value<=0:return None
        import night_futures_gate_v0260 as night
        ceiling,info=night.gmo_ceiling(close_value,at)
        if ceiling is not None and int(ceiling)>0:
            condition=int(ceiling);basis="EWY_ADJUSTED_D_CLOSE"
        else:
            if at.strftime("%H%M%S")<"080000":return None            # wait for the EWY value until the NXT open
            condition=int(minus_ticks(close_value,1));basis="D_CLOSE_STRICT_BELOW_EWY_UNVERIFIED"
        engine=self.service.engine
        per=float(engine.cfg.seed)/max(1,int(engine.cfg.max_positions))
        rungs=compute_ladder(condition,per,engine.cfg.buy_fee,self.LADDER_DROPS_ACTIVE,self.LADDER_FROM_CONDITION)
        ladder={"version":"LADDER_V0510","computed_at":at.isoformat(timespec="seconds"),"basis":basis,
                "condition_price":int(condition),"d_close":close_value,"ewy_status":info.get("status"),
                "ewy_change_pct":info.get("change_pct"),"per_stock_limit_won":per,
                "fractions":list(LADDER_FRACTIONS),"drops_from_previous_rung":list(self.LADDER_DROPS_ACTIVE),"drops_from_condition":bool(self.LADDER_FROM_CONDITION),"rungs":rungs}
        self._ladders[key]=ladder
        plan["ladder"]=ladder
        plan["entry_reference_source"]=basis
        text=" ".join("L%d=%d/%d(%d%%)"%(r["rung"],r["price"],r["quantity"],round(100*r["budget_fraction"])) for r in rungs)
        engine._log(plan["code"],"GMO_D1_LADDER_V0510",
            f"basis={basis} condition={condition} d_close={close_value} ewy={info.get('change_pct')} "
            f"limit={per:.0f} {text} computed_at={ladder['computed_at']}",at.isoformat())
        return ladder

    def retry_ladders(self,at=None):
        """Until the NXT open, plans whose EWY value was not known yet get their ladder as soon as it is."""
        at=at or self.clock()
        with self.lock:
            waiting=[p for (day,code,venue),p in self.plans.items()
                     if day==at.date().isoformat() and not p.get("ladder")
                     and p["status"] not in ("COMPLETED","EXPIRED","BLOCKED","SOLD")]
        for plan in waiting:
            signal=self.service.engine.signals.get(plan["code"])
            if signal is not None:self._ensure_ladder(plan,signal,at)

    def _ladder_orders(self,engine,code,entry_date):
        out=[o for o in engine.orders.values()
             if o.side=="BUY" and o.code==code and str(o.purpose).startswith("D+1_V097_")
             and str(o.time)[:10]==entry_date and str(o.purpose).rsplit("_",1)[-1] in LADDER_SUFFIX]
        return sorted(out,key=lambda o:o.id)

    @staticmethod
    def exit_started(position):
        return bool(position is not None and (position.exit_stage or position.pending_sell_id or position.first_profit_triggered
                                              or position.first_filled_qty or position.second_filled_qty))

    def _ladder_stop_buying(self,engine,code,entry,at,reason):
        """Owner 2026-11-27: when only part of the split buy was bought and a sell comes first, the rest is NEVER bought afterwards."""
        for order in self._ladder_orders(engine,code,entry):
            if order.state in ("NEW","OPEN"):
                engine._cancel(order,reason,at.isoformat())
                if order.state=="CANCEL_REQUESTED":
                    engine.acknowledge_cancel(order.id,at.isoformat())

    @staticmethod
    def is_resting_rung(order):
        """A split-buy rung placed BELOW the price of that moment: it is bought only when the traded price comes down to it."""
        return (str(order.purpose).rsplit("_",1)[-1] in ("L1","L2","L3") and int(order.limit)<int(order.reference))

    def _ladder_complete(self,engine,plan):
        ladder=plan.get("ladder")
        if not ladder:return False
        orders=self._ladder_orders(engine,plan["code"],plan["entry_date"])
        gap=[o for o in orders if str(o.purpose).endswith("_GAP")]
        if gap:return all(o.state=="FILLED" for o in gap)
        return all(sum(int(o.filled) for o in orders if str(o.purpose).endswith("_L%d"%r["rung"]))>=int(r["quantity"])
                   for r in ladder["rungs"] if r["quantity"]>0)

    def _plan_orders(self,engine,plan):
        ids=plan.get("order_ids")
        if ids:return [engine.orders[i] for i in ids if i in engine.orders]
        order=engine.orders.get(plan.get("order_id"))
        return [order] if order is not None else []

    def _fill_rung(self,order,qty,price,at,basis):
        """One PAPER fill of a ladder order at `price` (never above its limit); labelled, not a broker fill."""
        engine=self.service.engine
        qty=int(min(int(qty),int(order.requested)-int(order.filled),
                    math.floor(engine.cash/(float(price)*(1+engine.cfg.buy_fee)))))
        if qty<1 or order.state not in ACTIVE or not engine._d1_buy_window_ok(order,at.isoformat()):return 0
        before=int(order.filled)
        engine.fill(order.id,qty,float(price),at.isoformat())
        gained=int(order.filled)-before
        if gained>0:
            engine._log(order.code,"PAPER_LADDER_FILL_V0510",
                f"{order.purpose} {gained}@{int(price)} basis={basis}; NOT BROKER FILL",at.isoformat())
        return gained

    def _ladder_place(self,plan,engine,ladder,earlier,venue,at,ask,last,pos):
        """Create the orders of this venue. Returns the new orders, or None (status explains why not)."""
        code=plan["code"];entry=plan["entry_date"]
        # Real process: a new order only after the earlier one is confirmed cancelled (or filled); never two live orders for one share.
        if any(o.state=="CANCEL_REQUESTED" for o in earlier):
            plan["status"]="WAIT_CANCEL_CONFIRMATION";return None
        if not earlier and code+"|"+entry in engine.used and pos is None:
            plan["status"]="BLOCKED";return None
        other_pending=len({o.code for o in engine._active_buys() if o.code not in engine.positions and o.code!=code})
        if pos is None and not earlier and len(engine.positions)+other_pending>=engine.cfg.max_positions:
            plan["status"]="WAITING_SLOT";return None
        fee=float(engine.cfg.buy_fee)
        per=float(engine.cfg.seed)/max(1,int(engine.cfg.max_positions))
        available=max(0.0,engine.cash-engine._reserved_cash())
        now_price=int(ask) if int(ask)>0 else int(last)
        condition=int(ladder["condition_price"])
        made=[]
        gap_before=any(str(o.purpose).endswith("_GAP") for o in earlier)
        rungs=[r for r in ladder["rungs"] if r["quantity"]>0]
        lowest=min((r["price"] for r in rungs),default=0)
        if gap_before or (not earlier and now_price>0 and lowest>0 and now_price<lowest):
            # Gap down below EVERY rung: the split plan is discarded and the whole per-stock amount is bought at the current price.
            spent=float(pos.cost_basis) if pos is not None else 0.0
            filled=sum(int(o.filled) for o in earlier)
            budget=min(max(0.0,per-spent),available)
            qty=int(math.floor(budget/(now_price*(1+fee)))) if now_price>0 else 0
            if gap_before:
                requested=sum(int(o.requested) for o in earlier)
                qty=max(0,min(qty,requested-filled))
            if now_price<=0 or now_price>condition or qty<1:
                plan["status"]="WAIT_PRICE_WITHIN_CONDITION" if qty>=1 else "INSUFFICIENT_BUDGET";return None
            order=engine._order(code,"BUY",f"D+1_V097_{venue}_GAP",now_price,now_price,qty,at.isoformat())
            made.append(order)
            plan["ladder_discarded"]="GAP_BELOW_ALL_RUNGS"
            plan["ladder_discarded_at"]=at.isoformat()
            engine._log(code,"GMO_D1_LADDER_DISCARDED_V0510",
                f"current={now_price} below the lowest rung {lowest}; buy {qty} at the current price (limit {now_price})",at.isoformat())
        else:
            for rung in rungs:
                tag="L%d"%rung["rung"]
                have=sum(int(o.filled) for o in earlier if str(o.purpose).endswith("_"+tag))
                price=int(rung["price"])
                if now_price>0 and price>=now_price:
                    # The start price is already at or below this rung (owner 2026-11-27: rung 1 = 4,900, start 4,700): buy the rung's
                    # share of the per-stock limit NOW at the current price (more shares than at the rung price); the lower rungs stay.
                    use=now_price
                    want=int(math.floor(per*float(rung["budget_fraction"])/(use*(1+fee))))-have
                    engine._log(code,"GMO_D1_LADDER_RUNG_AT_CURRENT_PRICE_V0510",
                        f"{tag} rung price {price} >= current {use}: {int(round(100*float(rung['budget_fraction'])))}% of the limit bought at the current price",at.isoformat())
                else:
                    use=price
                    want=int(rung["quantity"])-have
                qty=min(want,int(math.floor(available/(use*(1+fee)))))
                if qty<1:continue
                available-=qty*use*(1+fee)
                # `reference` = the price seen when the order was placed (kept in the order): a limit below it is a RESTING rung.
                made.append(engine._order(code,"BUY",f"D+1_V097_{venue}_{tag}",max(now_price,1),use,qty,at.isoformat()))
        if not made:
            plan["status"]="COMPLETED" if earlier else "INSUFFICIENT_BUDGET";return None
        engine._v097_managed_codes.add(code)
        engine.used.add(code+"|"+entry)
        plan.update(status="ORDER_PENDING",order_ids=[o.id for o in made],order_id=made[0].id,
                    limit_price=max(int(o.limit) for o in made),requested_qty=sum(int(o.requested) for o in made))
        return made

    def _ladder_step(self,plan,at,last,ask,depth,venue,q,tick,bid,place_only,paper_print,immediate=False):
        """0.5.1: place the recorded split-buy orders from the first fresh quote of the venue and fill them like a real order would."""
        svc=self.service;engine=svc.engine
        code=plan["code"];signal=engine.signals.get(code)
        ladder=self._ensure_ladder(plan,signal,at)
        if ladder is None:
            plan["status"]="WAIT_EWY_UNTIL_NXT_OPEN";return
        entry=plan["entry_date"];prefix="D+1_V097_"+venue+"_"
        changed=False
        with self.lock,svc._lock,engine._lock:
            if any(f.get("code")==code and str(f.get("time",""))[:10]<=entry for f in engine.fills):
                self._ladder_stop_buying(engine,code,entry,at,"position sold before the split buy was complete: no top-up")
                plan["status"]="SOLD";svc._persist(True);return
            pos=engine.positions.get(code)
            if pos and (pos.entry_date!=entry or pos.stage!="NORMAL" or pos.exit_stage or pos.pending_sell_id or
                        pos.first_profit_triggered or pos.first_filled_qty or pos.second_filled_qty):
                self._ladder_stop_buying(engine,code,entry,at,"exit started before the split buy was complete: no top-up")
                plan["status"]="BLOCKED";svc._persist(True);return
            everything=self._ladder_orders(engine,code,entry)
            mine=[o for o in everything if o.purpose.startswith(prefix)]
            if mine and not plan.get("order_ids"):
                plan["order_ids"]=[o.id for o in mine];plan["order_id"]=mine[0].id
            if not mine:
                created=self._ladder_place(plan,engine,ladder,everything,venue,at,ask,last,pos)
                if created is None:return
                mine=created;changed=True
            filled_before=sum(int(o.filled) for o in mine)
            if not place_only:
                live=lambda: [o for o in mine if o.state in ACTIVE and int(o.filled)<int(o.requested)]
                # 2026-12-17 work order #1: when L1 limit is unfilled and live ask is 1-2 ticks above it, requote within +2 ticks of condition price.
                cond_cap=int(plus_ticks(int(ladder["condition_price"]),2))
                mkt_ask=int(ask) if int(ask)>0 else int(last)
                if mkt_ask>0:
                    for o in live():
                        if str(o.purpose).endswith("_L1") and int(o.filled)==0 and int(o.limit)<mkt_ask<=min(int(plus_ticks(int(o.limit),2)),cond_cap):
                            need_extra=(mkt_ask-int(o.limit))*int(o.requested)*(1.0+float(engine.cfg.buy_fee))
                            if engine.cash-engine._reserved_cash()>=need_extra:
                                old_lim=int(o.limit)
                                o.limit=mkt_ask
                                o.reference=max(int(o.reference),mkt_ask)
                                plan["limit_price"]=max(int(plan.get("limit_price") or 0),mkt_ask)
                                engine._log(code,"GMO_L1_REQUOTE_2TICKS",f"order={o.id} {old_lim}->{mkt_ask} cond_cap={cond_cap}",at.isoformat())
                                changed=True
                if venue=="KRX" and not immediate:
                    if q is not None and not self._tick_already_matched(code,tick):
                        engine.paper_match(q)               # a rung at or above the displayed ask: fresh 0D + fresh 0B (unchanged matcher)
                        if int(getattr(q,"ask_size",0))<=0 and paper_print:
                            engine.paper_match_krx_print_proxy(q,int(tick[5]),buy_missing_book=True,sell_missing_book=False)
                elif venue=="NXT" and int(depth)<=0 and tick is not None and int(last)>0 and not immediate:
                    left=int(tick[5]) if len(tick)>5 else 0     # 1.4.5: no 0D book: a marketable rung is bought only up to the volume of the real print at or below its limit
                    for o in live():
                        if left<1:break
                        if not self.is_resting_rung(o) and int(last)<=int(o.limit):
                            left-=self._fill_rung(o,min(left,int(o.requested)-int(o.filled)),int(o.limit),at,"NXT_PRINT_VOLUME_PROXY_NO_BOOK")
                elif depth>0 and int(ask)>0:
                    left=int(depth)                          # NXT: same-venue fresh 0D size, whole displayed size
                    for o in live():
                        if left<1:break
                        if (immediate or not self.is_resting_rung(o)) and int(ask)<=int(o.limit) and int(last)<=int(o.limit):   # immediate: a rung already at or above the ask is marketable NOW, even one that was placed resting earlier
                            left-=self._fill_rung(o,min(left,int(o.requested)-int(o.filled)),int(ask),at,
                                                  "IMMEDIATE_BUY_DISPLAYED_ASK" if immediate else "NXT_DISPLAYED_ASK")
                if tick is not None and int(last)>0:
                    # A resting rung is bought when the traded price comes down to it (owner rule), at the rung's own price. A rung that
                    # was marketable when it was placed (limit at or above the price of that moment) is matched against the displayed book above.
                    for o in live():
                        if self.is_resting_rung(o) and int(last)<=int(o.limit):
                            self._fill_rung(o,int(o.requested)-int(o.filled),int(o.limit),at,"PRICE_REACHED_RUNG")
            if sum(int(o.filled) for o in mine)>filled_before:changed=True
            everything=self._ladder_orders(engine,code,entry)
            ladder_rungs={("L%d"%r["rung"]):int(r["quantity"]) for r in ladder["rungs"] if r["quantity"]>0}
            total=sum(int(o.filled) for o in everything)
            if total>int(plan.get("filled_qty") or 0):
                plan["filled_qty"]=total
                plan["status"]="PARTIALLY_FILLED"
            gap=[o for o in mine if str(o.purpose).endswith("_GAP")]
            if gap:
                done=all(o.state=="FILLED" for o in gap)
            else:
                done=all(sum(int(o.filled) for o in everything if str(o.purpose).endswith("_"+tag))>=need
                         for tag,need in ladder_rungs.items())
            if done and total>0:plan["status"]="COMPLETED"
            if changed:svc._persist(True)

    def _tick_already_matched(self,code,tick):
        """0.4.7: the original `on_live_tick` has already run the PAPER matcher for this very tick.

        The simulation found that one 0B print matched the same displayed ask size twice (the original matcher, then this
        preplan step): a 3-share book filled 6 shares. One tick now consumes the displayed liquidity once."""
        return tick is not None and getattr(self,"_consumed_tick",None)==(str(code),str(tick[6]))

    def on_book(self,code,at=None):
        """0.4.6 (#161): place the D+1 PAPER buy order from a FRESH valid 0D book without waiting for a 0B print.

        The order is only the original +2-tick limit intent (no cash moves, no fill here). Fills still come only
        from the unchanged tick path (`on_live_tick` -> `paper_match` with a fresh 0B print and a fresh 0D book).
        Reason: the preplan was driven only by 0B prints, and the feed delivered about 10 prints per hour for a symbol
        whose ask stayed below the D+1 ceiling from 09:00, so the order never existed (11-26 case).
        """
        at=at or self.clock()
        if not self._entry_authorized() or not _valid_phase("KRX",at):return False
        key=self._key(code,"KRX",at)
        plan=self.plans.get(key)
        if plan is None:
            # 1.4.5: a quiet stock sends a book but no print for minutes: the book message builds the plan too (12-08: plan only at 09:03:57, the first print)
            self.prepare("KRX",at,recovery=True)
            plan=self.plans.get(key)
        if plan is None or plan.get("order_id") or plan["status"] not in BOOK_TRIGGER_STATUSES:return False
        phase=_venue_phase("KRX",at)
        if not phase:return False
        opening=at.replace(hour=int(phase[1][:2]),minute=int(phase[1][2:4]),second=0,microsecond=0)
        if plan["prepared_at"]>=opening.isoformat() and not plan.get("late_recovery"):return False
        service=self.service
        with service._lock:
            book=getattr(service,"last_book",{}).get(code) or service.priority_books.get((code,"KRX"))
        if not book or book[4].tzinfo is None or not __import__('fresh_rule_v0680').book_ok((at-book[4]).total_seconds()):return False
        ask,bid,ask_qty,_bid_qty=map(int,book[:4])
        if ask<=0 or bid<=0 or ask<bid or ask_qty<=0:return False
        opener=service.opens.get((code,at.date().isoformat()))
        if opener is not None and int(opener)>0:
            plan["opening_price"]=int(opener)
            plan["opening_source"]="VERIFIED_KRX_OFFICIAL_OPEN"
        self._step(plan,at,0,ask,ask_qty,"KRX",q=None,tick=None,bid=bid,place_only=True)
        if plan.get("order_id"):
            plan["order_trigger"]="FRESH_0D_BOOK_NO_0B_WAIT_V0460"
            return True
        return False

    def immediate_buy(self,code,book,at=None,auto=False):
        """1.4.5 (#275, owner 2026-12-08): the 즉시매수 button of a supply-demand buy-wait row.

        The request is handled at once on its own thread (nothing waits behind the engine's cycle): with a book read for this very moment (`book` = {"ask","bid","ask_qty"};
        the caller reads it with one official ka10004 inquiry, a quiet stock has no stream message) the current executable price is compared with the CONDITION price of the
        recorded ladder (D close x EWY, `ladder["condition_price"]`). Buyable (best ask <= condition): the recorded ladder orders are placed and the rungs at or above the ask are
        filled NOW against the displayed ask size, like the NXT / book-confirmed path (rung 1 = 30 % of the per-stock limit at the ask, the lower rungs keep resting). Not buyable:
        nothing is placed and the answer says why in plain words. PAPER only (real mode places nothing). Returns a dict with ok / reason / message and the numbers compared."""
        at=at or self.clock();code=str(code or "").strip()
        def answer(ok,reason,message,**more):
            out={"ok":bool(ok),"code":code,"reason":reason,"message":message,"at":at.isoformat(timespec="seconds")}
            out.update(more);return out
        if os.environ.get("ARTITRADE_REAL_MODE")=="1":return answer(False,"REAL_MODE","실거래 모드에서는 모의 즉시매수를 쓰지 않습니다")
        if not self._entry_authorized():return answer(False,"NOT_AUTHORIZED","매수 권한이 없습니다 (모의 매수만 허용)")
        venue="NXT" if _valid_phase("NXT",at) else "KRX" if _valid_phase("KRX",at) else None
        if venue is None:
            return answer(False,"VENUE_CLOSED","지금은 거래 시간이 아닙니다 (NXT 08:00~08:50, KRX 09:00~15:30)")
        svc=self.service;engine=svc.engine
        signal=engine.signals.get(code)
        if not signal or not _d1_verified(svc,signal,at):
            return answer(False,"NOT_D1_CANDIDATE","오늘 매수할 수급매매 후보(D+1)가 아닙니다")
        plan=self.plans.get(self._key(code,venue,at))
        if plan is None:
            self.prepare(venue,at,recovery=True)
            plan=self.plans.get(self._key(code,venue,at))
        if plan is None:
            return answer(False,"NO_PLAN","오늘 매수 계획을 만들 수 없습니다 (이미 매수했거나 다른 사정이 있습니다)")
        if plan["status"] in ("COMPLETED","SOLD","BLOCKED","EXPIRED"):
            return answer(False,"PLAN_"+plan["status"],{"COMPLETED":"이미 계획한 수량을 모두 샀습니다","SOLD":"매도가 먼저 일어나 더 사지 않습니다",
                "BLOCKED":"이 종목은 오늘 이미 주문이 있어 막혀 있습니다","EXPIRED":"매수 시간이 지났습니다"}[plan["status"]])
        if venue=="NXT":
            if not self._nxt_allowed(code,at):
                return answer(False,"NXT_NOT_ELIGIBLE","키움 NXT 거래 가능 목록에서 이 종목이 확인되지 않아 NXT에서는 살 수 없습니다 (09:00 KRX부터 가능)")
            if plan["status"]=="WAIT_NXT_ELIGIBILITY":
                plan["status"]="PREPARED";plan["nxt_eligibility_verified"]=True;plan["eligibility_verified_at"]=at.isoformat()
        ladder=self._ensure_ladder(plan,signal,at)
        if ladder is None:
            return answer(False,"EWY_WAIT","매수 조건가를 아직 계산하지 못했습니다 (EWY 확인 대기, NXT 개장 후 계산)")
        condition=int(ladder["condition_price"])
        try:
            ask,bid,ask_qty=int(book["ask"]),int(book["bid"]),int(book["ask_qty"])
        except (TypeError,KeyError,ValueError):
            return answer(False,"NO_BOOK","호가를 읽지 못했습니다. 잠시 뒤 다시 눌러 주세요",condition_price=condition)
        if ask<=0 or bid<=0 or ask<bid or ask_qty<=0:
            return answer(False,"NO_BOOK","호가가 비어 있거나 이상합니다 (매도호가 %s, 매수호가 %s, 매도잔량 %s)"%(ask,bid,ask_qty),condition_price=condition)
        numbers={"condition_price":condition,"ask":ask,"bid":bid,"ask_qty":ask_qty,"venue":venue}
        if ask>condition:
            self._wait(plan,at,"ASK_ABOVE_CONDITION")
            return answer(False,"ASK_ABOVE_CONDITION","지금은 살 수 없습니다: 매도1호가 {:,}원이 조건가 {:,}원보다 높습니다".format(ask,condition),**numbers)
        before=sum(int(o.filled) for o in self._ladder_orders(engine,code,plan["entry_date"]))
        spent_before=sum(float(f.get("paid") or 0) for f in engine.buy_fills if f.get("code")==code and str(f.get("time",""))[:10]==plan["entry_date"])
        # the book of this moment stands in for the 0D message that a quiet stock does not send; the order is the recorded ladder, never a new price rule
        self._ladder_step(plan,at,ask,ask,ask_qty,venue,None,None,bid,False,False,immediate=True)
        if auto:self.status["auto_rest_bought_orders"]+=1 if sum(int(o.filled) for o in self._ladder_orders(engine,code,plan["entry_date"]))>before else 0
        after=sum(int(o.filled) for o in self._ladder_orders(engine,code,plan["entry_date"]))
        spent=sum(float(f.get("paid") or 0) for f in engine.buy_fills if f.get("code")==code and str(f.get("time",""))[:10]==plan["entry_date"])-spent_before
        got=after-before
        plan.pop("wait_reason",None)
        if got>0:
            plan["order_trigger"]="AUTO_REST_BOOK_V145" if auto else "IMMEDIATE_BUY_BUTTON_V145"
            engine._log(code,"GMO_AUTO_REST_BUY_V145" if auto else "GMO_IMMEDIATE_BUY_V145","venue=%s bought=%d ask=%d condition=%d ask_qty=%d"%(venue,got,ask,condition,ask_qty),at.isoformat())
            return answer(True,"BOUGHT","즉시매수 완료: {:,}주를 {:,}원에 샀습니다 (조건가 {:,}원, 매도1호가 {:,}원, 약 {:,}원)".format(got,ask,condition,ask,int(round(spent))),bought_qty=got,**numbers)
        status=plan.get("status","")
        if status=="ORDER_PENDING":
            return answer(False,"RESTING_ONLY","주문은 냈지만 지금 체결할 수 있는 수량이 없습니다 (낮은 호가에 걸어 둔 분할 주문만 남음)",**numbers)
        return answer(False,"NOT_FILLED","체결되지 않았습니다. 상태: %s"%(status or "확인 필요"),**numbers)

    def auto_rest_step(self,at=None):
        """1.4.5 (#276, 12-08 267270): a waiting plan reads the OFFICIAL book itself every REST_AUTO_SECONDS when the stream does not deliver one (a quiet stock sends a 0D book
        about every 100 s while the paper fill wants one that is 3 s old, and in the NXT premarket this stock sent none at all). The book of that moment goes through the same
        `immediate_buy` rules as the button (best ask <= condition price, recorded ladder, displayed size, paper only). Returns the number of inquiries made."""
        fetch=self.rest_fetch
        if fetch is None or os.environ.get("ARTITRADE_REAL_MODE")=="1":return 0
        at=at or self.clock()
        venue="NXT" if _valid_phase("NXT",at) else "KRX" if _valid_phase("KRX",at) else None
        if venue is None:return 0
        mono=time.monotonic();made=0
        for (day,code,v),plan in list(self.plans.items()):
            if day!=at.date().isoformat() or v!=venue:continue
            if plan["status"] in ("COMPLETED","EXPIRED","BLOCKED","SOLD","WAIT_NXT_ELIGIBILITY"):continue
            if mono-float(plan.get("rest_mono") or -1e9)<REST_AUTO_SECONDS:continue
            plan["rest_mono"]=mono
            try:book=fetch(code,venue)
            except Exception:book=None
            self.status["auto_rest_calls"]+=1;made+=1
            if book is None:
                self._wait(plan,at,"NXT_BOOK_STALE_OR_MISSING" if venue=="NXT" else "KRX_QUOTE_UNUSABLE")
                continue
            self.immediate_buy(code,book,at,auto=True)
        return made

    def confirm_book(self,code,placed=False,at=None):
        """0.4.9 (#164, owner 2026-11-27): fill the PAPER D+1 BUY from the displayed ask when it is STILL THERE on a later snapshot.

        A displayed quantity can be phantom (cancelled before an order reaches the exchange). The order is placed from one fresh 0D
        snapshot (B1); the NEXT fresh valid snapshot (B2, 1-60 s later) is the "still there at execution time" check: both asks must be
        within the order limit and the shares filled are min(B1 size left, B2 size, remaining, affordable) at the higher of the two asks
        (+ the paper slippage, capped at the limit). The shares are consumed from B2 (0.4.8 rule) and B2 then becomes the new reference.
        PAPER only (never real mode), regular KRX session, the D+1 window guard of the engine, labelled PAPER_BOOK_CONFIRMED_FILL_V0490
        and NOT a broker fill. The print path (`paper_match` with a fresh 0B) is unchanged and still fills as before.
        """
        at=at or self.clock()
        if os.environ.get("ARTITRADE_REAL_MODE")=="1" or not self._entry_authorized() or not _valid_phase("KRX",at):return False
        service=self.service;engine=service.engine
        with service._lock:
            book=getattr(service,"last_book",{}).get(code)
        key=self._key(code,"KRX",at)
        if not book or book[4].tzinfo is None or not __import__('fresh_rule_v0680').book_ok((at-book[4]).total_seconds()):
            with self.lock:                                               # a book message came, but no fresh valid book exists:
                plan=self.plans.get(key)                                  # the quantity shown before is gone
                if plan is not None:plan["_book_ref"]=None
            return False
        ask,bid,ask_qty,_bq=map(int,book[:4]);seen=book[4]
        if ask<=0 or bid<=0 or ask<bid or ask_qty<=0:return False
        with self.lock:
            plan=self.plans.get(key)
            if plan is None or not plan.get("order_id"):return False
            orders=[o for o in self._plan_orders(engine,plan)
                    if o.side=="BUY" and o.state in ACTIVE and int(o.filled)<int(o.requested)
                    and str(o.purpose).startswith("D+1_V097_KRX_") and not self.is_resting_rung(o)]
            if not orders:return False
            first=plan.get("_book_ref")
            top=max(int(o.limit) for o in orders)
            if first is not None and seen<=first[2]:
                # A book message arrived but no newer valid snapshot exists: the shown quantity vanished (zero / crossed / invalid).
                plan["_book_ref"]=None
                return False
            plan["_book_ref"]=(ask,ask_qty,seen) if ask<=top else None
            if placed or first is None or ask>top:return False           # this snapshot only becomes the reference
            ask1,qty1,seen1=first
            gap=(seen-seen1).total_seconds()
            if not BOOK_CONFIRM_MIN_GAP<=gap<=BOOK_CONFIRM_MAX_GAP:return False
            taken=getattr(engine,"_v0480_taken",None) or {}
            rec=taken.get(code)
            left=min(int(qty1)-(int(rec[1]) if rec and rec[0]==seen1 else 0),ask_qty)
            gained_total=0
            with engine._lock:
                for order in sorted(orders,key=lambda o:o.id):
                    limit=int(order.limit)
                    if left<1:break
                    if ask1>limit or ask>limit or not engine._d1_buy_window_ok(order,seen.isoformat()):continue
                    price=min(limit,up_tick(max(ask1,ask)*(1+engine.cfg.paper_buy_slip)))
                    qty=min(left,int(order.requested)-int(order.filled),math.floor(engine.cash/(price*(1+engine.cfg.buy_fee))))
                    if qty<=0:continue
                    before=int(order.filled)
                    engine.fill(order.id,int(qty),float(price),seen.isoformat())
                    gained=int(order.filled)-before
                    if gained<=0:continue
                    left-=gained;gained_total+=gained
                    engine._log(code,"PAPER_BOOK_CONFIRMED_FILL_V0490",
                        f"{order.purpose} BUY {gained}@{price}; ask {ask1}->{ask} size {qty1}->{ask_qty} gap {gap:.1f}s; NOT BROKER FILL",seen.isoformat())
                if gained_total<=0:return False
                mark=getattr(engine,"_v0480_take",None)
                if mark is not None:mark(code,seen,gained_total)
                plan["_book_ref"]=(ask,max(0,ask_qty-gained_total),seen)
                plan["filled_qty"]=sum(int(o.filled) for o in self._ladder_orders(engine,code,plan["entry_date"]) or orders)
                plan["fill_basis_v0490"]="BOOK_CONFIRMED_TWO_SNAPSHOTS"
                plan["status"]="PARTIALLY_FILLED" if any(o.state!="FILLED" for o in orders) else "FILLED"
                pos=engine.positions.get(code)
                if plan.get("ladder") and all(o.state=="FILLED" for o in orders) and self._ladder_complete(engine,plan):
                    plan["status"]="COMPLETED"
                elif (not plan.get("ladder")) and all(o.state=="FILLED" for o in orders) and pos is not None and \
                        pos.cost_basis>=float(engine.cfg.seed)/max(1,int(engine.cfg.max_positions))-max(int(o.limit) for o in orders):
                    plan["status"]="COMPLETED"
        service._persist(True)
        return True

    def snapshot(self):
        with self.lock:
            return [dict(p) for p in self.plans.values()]

def consume_book_once(svc,eng):
    """0.4.8 (#163): the displayed top-of-book size of ONE 0D snapshot is liquidity that can be taken once.

    The original `paper_match` fills `min(displayed size, remaining)` for every fresh print that finds the same last book (the quote
    builder keeps a book usable for 3 s). The simulation (ui_tests/test_v0480_book_liquidity_once.py) shows a 5-share book filled 30
    shares by six prints. Per code and book receive time this wrapper subtracts what earlier prints already took from the snapshot, on
    both sides (BUY ask, SELL bid). A NEW 0D snapshot (new receive time) brings new liquidity. Only the size handed to `paper_match`
    changes; no price, no order, no print is created and `paper_match_krx_print_proxy` (used when no size is shown) is untouched.
    """
    if getattr(eng,"_v0480_book_once",False):return
    import dataclasses
    original=eng.paper_match
    taken={}
    def totals(code):
        buy=sell=0
        for o in list(eng.orders.values()):
            if o.code!=code:continue
            if o.side=="BUY":buy+=int(o.filled)
            else:sell+=int(o.filled)
        return buy,sell
    def hide_resting(q,call):
        """0.5.1: a resting split-buy rung is bought by the price-reached rule only; neither the displayed-book matcher nor the print proxy may fill it."""
        with eng._lock:
            held=getattr(eng,"positions",{}).get(q.code)
            exited=bool(held is not None and (held.exit_stage or held.pending_sell_id or held.first_profit_triggered
                                              or held.first_filled_qty or held.second_filled_qty))
            hidden=[o for o in eng.orders.values()
                    if o.side=="BUY" and o.code==q.code and o.state in ("NEW","OPEN")
                    and str(o.purpose).rsplit("_",1)[-1] in ("L1","L2","L3","GAP")
                    and (exited or (str(o.purpose).rsplit("_",1)[-1]!="GAP" and int(o.limit)<int(o.reference)))]
            prior=[(o,o.state) for o in hidden]
            for o in hidden:o.state="CANCEL_REQUESTED"
            try:
                return call()
            finally:
                for o,state in prior:
                    if o.state=="CANCEL_REQUESTED":o.state=state
    def original_without_resting(q):
        return hide_resting(q,lambda:original(q))
    def paper_match_once(q):
        try:
            book=svc.last_book.get(q.code)
            epoch=book[4] if book else None
        except Exception:
            epoch=None
        if epoch is None or (int(q.ask_size)<=0 and int(q.bid_size)<=0):
            return original_without_resting(q)
        rec=taken.get(q.code)
        if rec is None or rec[0]!=epoch:
            rec=[epoch,0,0]
            taken[q.code]=rec
        ask_left=max(0,int(q.ask_size)-rec[1]) if int(q.ask_size)>0 else int(q.ask_size)
        bid_left=max(0,int(q.bid_size)-rec[2]) if int(q.bid_size)>0 else int(q.bid_size)
        shown=q if (ask_left,bid_left)==(int(q.ask_size),int(q.bid_size)) else dataclasses.replace(q,ask_size=ask_left,bid_size=bid_left)
        before=totals(q.code)
        out=original_without_resting(shown)
        after=totals(q.code)
        rec[1]+=max(0,after[0]-before[0])
        rec[2]+=max(0,after[1]-before[1])
        return out
    def take(code,epoch,shares):
        rec=taken.get(code)
        if rec is None or rec[0]!=epoch:
            rec=[epoch,0,0]
            taken[code]=rec
        rec[1]+=max(0,int(shares))
    eng._v0480_taken=taken
    eng._v0480_take=take
    original_proxy=getattr(eng,"paper_match_krx_print_proxy",None)
    if original_proxy is not None:
        def proxy_without_resting(q,trade_volume,**kw):
            return hide_resting(q,lambda:original_proxy(q,trade_volume,**kw))
        eng.paper_match_krx_print_proxy=proxy_without_resting
    eng.paper_match=paper_match_once
    eng._v0480_original=original
    eng._v0480_book_once=True


def install(core):
    global _INSTALLED
    if _INSTALLED:return
    import d_gmo_runtime,d_live,gmo_partial_entry_v094
    service_class=d_gmo_runtime.GMOService
    original_start=service_class.start
    original_priority=service_class.priority_watchlist
    original_priority_tick=service_class.on_priority_tick
    original_live_tick=service_class.on_live_tick
    original_snapshot=service_class.snapshot
    original_book_message=service_class.on_book_message
    original_subscriptions=d_live.LivePaperRunner._desired_subscriptions
    original_topup=gmo_partial_entry_v094.topup_verified_d1_gmo

    def start(self,*args,**kwargs):
        out=original_start(self,*args,**kwargs)
        if getattr(self,"_v097_planner",None) is None:
            p=Preplanner(self)
            self._v097_planner=p
            def rest_fetch(code,venue,planner=p):
                import gmo_immediate_buy_v145 as ib
                return ib.fetch_book(planner._runner(),code,venue)
            p.rest_fetch=rest_fetch
            eng=self.engine
            old_open=eng.open_entry
            old_resume=eng.resume_legacy_partial_buy
            old_window=eng._d1_buy_window_ok
            eng._v097_managed_codes={
                o.code for o in eng.orders.values()
                if o.side=="BUY" and o.purpose.startswith("D+1_V097_")
            }
            def deny_native_open(code,entry_date,*a,**k):
                signal=eng.signals.get(code)
                if signal and signal.entry_date==entry_date:
                    raise ValueError("V097_PREPLANNED_D1_ENTRY_OWNER")
                return old_open(code,entry_date,*a,**k)
            def deny_legacy_rearm(code,*a,**k):
                if code in eng._v097_managed_codes:return None
                return old_resume(code,*a,**k)
            def nxt_session_window(order,at):
                purpose=str(order.purpose)
                if purpose.startswith("D+1_V097_NXT_"):
                    stamp=_stamp(at)
                    return bool(stamp and stamp.date().isoformat()==order.time[:10] and
                                _valid_phase("NXT",stamp))
                if purpose.startswith("D+1_V097_KRX_"):
                    stamp=_stamp(at)
                    from krx_session_v041 import SPECIAL_SESSIONS
                    if stamp and stamp.date().isoformat() in SPECIAL_SESSIONS:
                        # Only the managed original PAPER order's opening
                        # hour changes; no synthetic trade/book may fill it.
                        return (stamp.date().isoformat()==order.time[:10]
                                and _valid_phase("KRX",stamp))
                return old_window(order,at)
            consume_book_once(self,eng)
            try:
                import real_parity_v0500
                real_parity_v0500.real_price_cfg(eng)
            except Exception:
                pass
            eng.open_entry=deny_native_open
            eng.resume_legacy_partial_buy=deny_legacy_rearm
            eng._d1_buy_window_ok=nxt_session_window
            t=threading.Thread(target=p.background,name="GMO_V097_D1_PREPLANS",daemon=True)
            t.start()
        return out

    def priority(self,at=None):
        codes=set(original_priority(self,at))
        p=getattr(self,"_v097_planner",None)
        if p is not None:codes.update(p.active_codes(at))
        return codes

    def priority_tick(self,tick):
        out=original_priority_tick(self,tick)
        p=getattr(self,"_v097_planner",None)
        if p is not None and len(tick)>=8 and tick[7]=="NXT":
            p.on_tick(tick,"NXT")
        return out

    def live_tick(self,tick):
        # The original routine still owns all SELL state transitions and PAPER
        # order matching. New KRX buy is placed only AFTER the verified open.
        filled_before=len(self.engine.buy_fills)
        out=original_live_tick(self,tick)
        p=getattr(self,"_v097_planner",None)
        if p is not None and len(tick)>=8 and tick[7]=="KRX":
            p._consumed_tick=((str(tick[0]),str(tick[6])) if len(self.engine.buy_fills)>filled_before else None)
            p.on_tick(tick,"KRX")
        return out

    def snapshot(self):
        out=original_snapshot(self)
        p=getattr(self,"_v097_planner",None)
        if p is None:return out
        plans=p.snapshot()
        out["d1_preplans_v097"]=plans
        out["d1_planner_v145"]=dict(p.status)
        by_code={x["code"]:x for x in plans if x["status"]!="EXPIRED"}
        for row in out.get("pending") or []:
            q=by_code.get(row.get("code"))
            if q:
                row["status"]="D+1 가상매수 "+q["venue"]+" "+q["status"]+" · S"+str(q["scenario"])
                if q.get("wait_reason") and not q.get("order_id"):
                    row["status"]+=" · 사유: "+WAIT_REASON_LABEL.get(q["wait_reason"],q["wait_reason"])
                    row["preplan_wait_reason"]=q["wait_reason"]
                    row["preplan_wait_reason_at"]=q.get("wait_reason_at")
                row["limit_price"]=q.get("limit_price")
                row["preplan_status"]=q["status"]
                row["preplan_venue"]=q["venue"]
                row["preplan_ready_at"]=q["prepared_at"]
                row["preplan_max_budget_won"]=q["max_budget_won"]
                row["preplan_scenarios"]="시가 / 시가+1호가 / 시가+2호가"
        for row in out.get("positions") or []:
            q=by_code.get(row.get("code"))
            if q:
                row["preplan_status"]=q["status"]
                row["preplan_scenario"]=q["scenario"]
                row["preplan_limit_price"]=q.get("limit_price")
        return out

    def subscriptions(self,at=None):
        # V097 formerly replaced EVERY other strategy's shared Kiwoom 0B/0D
        # subscriptions with GMO-only names during the 07:58 NXT prewarm.
        # V093 is the SOLE venue/entitlement/priority selector for all five
        # strategies, but its ordinary NXT clock opens at 08:00 and would
        # return [] if called at 07:58. Prewarm the SAME original selector
        # using the exact scheduled venue opening clock (never an executable
        # trade timestamp). This preserves both early GMO pre-subscriptions
        # AND AT/CW/MA/Trend/held exit pins within the hard 200-symbol cap.
        now=at or d_live.now_kst()
        p=getattr(self.gmo,"_v097_planner",None)
        if p is not None:p.runner=self
        if (now.date().isoformat() not in NXT_PREMARKET_CLOSED and
                "075800"<=now.strftime("%H%M%S")<"080000"):
            opening=now.replace(hour=8,minute=0,second=0,microsecond=0)
            return original_subscriptions(self,opening)
        # Ensure 09:58 special-day prewarm also uses the SHARED owner.
        # This clock is for selection only, never a real price or order.
        phase=_venue_phase("KRX",now)
        if phase:
            opening_seconds=int(phase[1][:2])*3600+int(phase[1][2:4])*60
            now_seconds=now.hour*3600+now.minute*60+now.second
            if opening_seconds-120<=now_seconds<opening_seconds:
                opening=now.replace(hour=int(phase[1][:2]),
                                    minute=int(phase[1][2:4]),
                                    second=0,microsecond=0)
                return original_subscriptions(self,opening)
        return original_subscriptions(self,at)

    def no_extra_topup(engine,q):
        if q.code in getattr(engine,"_v097_managed_codes",set()):
            return None
        return original_topup(engine,q)

    # Only the GMO service has entry responsibility; shared Kiwoom transport,
    # historical ledgers and other four strategy policies are untouched.
    service_class.start=start
    service_class.priority_watchlist=priority
    service_class.on_priority_tick=priority_tick
    service_class.on_live_tick=live_tick
    book_state={"at":0.0,"codes":{}}

    def book_message(self,message,market_map):
        """0.4.6 (#161): after the original 0D handling, let a plan place its PAPER order from the fresh valid book."""
        out=original_book_message(self,message,market_map)
        try:
            planner=getattr(self,"_v097_planner",None)
            if planner is None or not planner.plans or not isinstance(message,dict):return out
            now=time.monotonic()
            if now-book_state["at"]<0.25:return out
            book_state["at"]=now
            waiting=planner.active_codes()
            if not waiting:return out
            for row in message.get("data") or ():
                if not isinstance(row,dict) or str(row.get("type"))!="0D":continue
                raw=str(row.get("item") or "")
                if "_" in raw:continue
                code="".join(ch for ch in raw if ch.isdigit())[:6]
                if code not in waiting or now-book_state["codes"].get(code,0.0)<1.0:continue
                book_state["codes"][code]=now
                placed=planner.on_book(code)
                planner.confirm_book(code,placed=bool(placed))
        except Exception:
            pass
        return out
    service_class.on_book_message=book_message
    service_class.snapshot=snapshot
    d_live.LivePaperRunner._desired_subscriptions=subscriptions
    gmo_partial_entry_v094.topup_verified_d1_gmo=no_extra_topup
    _INSTALLED=True
