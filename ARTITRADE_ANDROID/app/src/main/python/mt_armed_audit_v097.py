"""0.9.7: evidence for stock MarketTrend watches that never become a BUY.

Owner report (12-03): a fitting stock was seen but not bought and nothing said why.
Data (11-30 export): 144 of 154 armed (RSI20<=30) watches had no execution row at all, because
`_entry_window` leaves through bare `continue` for "no fresh print", "no completed bar",
"first close above middle not found / already passed" and "slope outside (-15,+20)".

This module changes NO entry, order or exit rule. After each stock `_preclose_candidates` cycle (throttled)
it re-reads, read-only, every WATCHING key and writes ONE evidence row per (code, frame, bar, reason)
through the existing `_record_entry_block` queue (execution_decisions_v074.sqlite3). Reasons:
  MT_ARMED_NO_FRESH_PRINT / MT_ARMED_NO_COMPLETED_BAR / MT_ARMED_NO_CLOSE_ABOVE_MIDDLE /
  MT_ARMED_FIRST_CROSS_PASSED / MT_ARMED_SLOPE_FAIL / MT_ARMED_WATCH_EXPIRED / MT_ARMED_QUALIFIED
(QUALIFIED = every rule passed; if no BUY follows, a later NL1118_* block row or the held position explains it.)
"""
from __future__ import annotations
import datetime as dt
import time

_INSTALLED=False
MIN_INTERVAL_SEC=20.0
MAX_ROWS_PER_PASS=40


def classify(closed,watch_started,expires_at,now,fresh_print,closed_bar_entry_condition,first_close_above_middle_end):
    """Pure decision mirror of market_trend_1118_runtime._entry_window (read-only)."""
    if not fresh_print:return "MT_ARMED_NO_FRESH_PRINT"
    if not closed:return "MT_ARMED_NO_COMPLETED_BAR"
    if now>=expires_at:return "MT_ARMED_WATCH_EXPIRED"
    first_end=first_close_above_middle_end(closed,watch_started)
    if first_end is None:return "MT_ARMED_NO_CLOSE_ABOVE_MIDDLE"
    if first_end!=closed[-1]["end"]:return "MT_ARMED_FIRST_CROSS_PASSED"
    closes=[float(r["close"]) for r in closed]
    if closed_bar_entry_condition(closes,closed[-1]["end"],watch_started) is None:
        return "MT_ARMED_SLOPE_FAIL"
    return "MT_ARMED_QUALIFIED"


def audit(self,market,now=None):
    if market!="stock" or not hasattr(self,"_nl1118_watches"):return 0
    import market_trend_1118_runtime as m
    import fresh_rule_v0680 as fresh
    from new_legacy_1120_policy import first_close_above_middle_end
    now=now or dt.datetime.now(m.mt.KST)
    with self.lock:
        history={k:list(v) for k,v in self._history.items() if k[0]==market and k[2] in m.TREND_FRAMES}
        quotes=dict(self._quotes[market])
    wrote=0
    for key,watch in list(self._nl1118_watches.items()):
        if wrote>=MAX_ROWS_PER_PASS:break
        if key[0]!=market or not isinstance(watch,dict) or watch.get("status")!="WATCHING":continue
        _,code,frame=key
        try:
            started=dt.datetime.fromisoformat(watch["observed_at"])
            expires=dt.datetime.fromisoformat(watch["expires_at"])
        except (KeyError,TypeError,ValueError):continue
        quote=quotes.get(code)
        fresh_print=False
        try:
            if isinstance(quote,tuple) and len(quote)>=2:
                fresh_print=bool(fresh.print_ok(time.monotonic()-float(quote[1]),market,3))
        except Exception:fresh_print=False
        closed=m._confirmed_recent(history.get(key,()),now,market,frame)
        reason=classify(closed,started,expires,now,fresh_print,m.closed_bar_entry_condition,first_close_above_middle_end)
        bar=closed[-1]["end"].isoformat() if closed else now.strftime("%Y-%m-%dT%H:%M")
        rsi=watch.get("rsi20")
        self._record_entry_block(market,code,frame,bar,reason,rsi)  # deduplicated per (code,frame,bar,reason)
        wrote+=1
    return wrote


def install():
    global _INSTALLED
    if _INSTALLED:return
    import market_trend_runtime_v043 as runtime
    original=runtime.Coordinator._preclose_candidates
    def wrapped(self,market,now,*a,**k):
        result=original(self,market,now,*a,**k)
        try:
            if market=="stock":
                t=time.monotonic()
                if t-getattr(self,"_v097_mt_audit_t",0.0)>=MIN_INTERVAL_SEC:
                    self._v097_mt_audit_t=t
                    self._v097_mt_audit_rows=audit(self,market,now)
        except Exception as exc:
            self._v097_mt_audit_error=repr(exc)[:200]
        return result
    wrapped._v097=True
    wrapped.__wrapped__=original
    runtime.Coordinator._preclose_candidates=wrapped
    _INSTALLED=True
