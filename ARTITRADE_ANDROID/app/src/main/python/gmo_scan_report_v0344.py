"""0.3.44 (GEM 20261223_001 P1): supply-demand (수급매매) - why each scanned stock was refused, a state-file save that survives a Windows reader, and unpublished investor flows.

1. `reject_counts(db, day)`: the vendor stores one verdict per stock (`gmo_scan.detail`) and the three investor flows (`gmo_flow`); this counts them step by step in the order the rule tests them.
   The counts of the latest scanned day are added to the snapshot (ledger_summary.json) and written once per finished scan to the GMO log (SCAN_REJECT_SUMMARY_V0344). Read only on the ledger.
2. `_persist`: `os.replace` raises PermissionError [WinError 5] while another reader (history tail, backup, virus scanner) has the state file open. The exception left the tick worker in the
   middle of a tick. Now one saver at a time, short exponential retries (at most 0.31 s); a periodic save that still fails is repeated by the next tick, a forced save still raises.
3. ka10059 answered 0 / 0 / 0 for a large stock at 15:31 (009540, 2026-12-24) = not published yet, and the verdict was final. Such a stock is left INCOMPLETE and asked again in the next pass,
   at most RETRY_ZERO times (funds and new listings really are 0 / 0 / 0), then judged as before.
"""
from __future__ import annotations

import json
import os
import threading
import time

RETRY_ZERO = 2
RETRY_DELAYS = (0.01, 0.02, 0.04, 0.08, 0.16)
CACHE_SECONDS = 60.0
LOG_KIND = "SCAN_REJECT_SUMMARY_V0344"
_INSTALLED = False
_LOCK = threading.Lock()
_ZERO_TRIES = {}
STATS = {"save_retries": 0, "save_deferred": 0, "zero_flow_retries": 0}

STEPS = ("no_flow_published", "individual_not_net_selling", "foreign_not_net_buying", "institution_not_net_buying", "price_not_down",
         "short_flow_history", "sell_multiple_below_2_5", "prior_rise_too_high", "outside_d_close_ranking", "incomplete", "other")


def step_of(status, detail, personal, foreign, institution):
    """The step that refused the stock (None = accepted)."""
    detail = str(detail or "")
    if status != "COMPLETE":
        return "incomplete"
    if detail == "SIGNAL_ACCEPTED":
        return None
    if detail.startswith("OUTSIDE_D_CLOSE_UNIVERSE"):
        return "outside_d_close_ranking"
    if detail == "NO_3PARTY_CANDIDATE" or detail.startswith("individual sell and BOTH"):
        if personal is None:
            return "other"
        if personal == foreign == institution == 0:
            return "no_flow_published"
        if personal >= 0:
            return "individual_not_net_selling"
        return "foreign_not_net_buying" if foreign <= 0 else "institution_not_net_buying"
    if "must decline" in detail:
        return "price_not_down"
    if "PRE-D" in detail:
        return "short_flow_history"
    if "sell multiplier" in detail:
        return "sell_multiple_below_2_5"
    if "growth veto" in detail:
        return "prior_rise_too_high"
    return "other"


def reject_counts(db, day=None):
    if day is None:
        row = db.execute("SELECT MAX(trade_date) FROM gmo_scan").fetchone()
        day = row[0] if row else None
        if not day:
            return None
    day = str(day).replace("-", "")
    rows = db.execute("SELECT s.status,s.detail,f.personal,f.foreign_net,f.institution FROM gmo_scan s LEFT JOIN gmo_flow f"
                      " ON f.code=s.code AND f.trade_date=s.trade_date WHERE s.trade_date=?", (day,)).fetchall()
    counts = dict.fromkeys(STEPS, 0)
    accepted = 0
    for row in rows:
        step = step_of(*tuple(row))
        if step is None:
            accepted += 1
        else:
            counts[step] += 1
    return {"trade_date": day, "scanned": len(rows), "accepted": accepted, "reject_counts_by_reason": counts}


def summary_for(service, now=time.monotonic):
    """Counts of the latest scanned day, computed at most once a minute; logged once per finished scan."""
    cached = getattr(service, "_v0344_summary", None)
    if cached and cached[1] == service.last_scan and now() - cached[0] < CACHE_SECONDS:
        return cached[2]
    with service._db() as db:
        result = reject_counts(db)
    service._v0344_summary = (now(), service.last_scan, result)
    if result and service.last_scan and getattr(service, "_v0344_logged", None) != service.last_scan:
        service._v0344_logged = service.last_scan
        service._log(LOG_KIND, "", json.dumps(result, ensure_ascii=False, separators=(",", ":")))
    return result


def replace_with_retry(src, dst, replace=os.replace, sleep=time.sleep):
    for delay in RETRY_DELAYS:
        try:
            return replace(src, dst)
        except PermissionError:
            STATS["save_retries"] += 1
            sleep(delay)
    return replace(src, dst)


def persist(self, force=False):
    """The vendor `_persist` (same file, same 2 s pace, same fsync) with one saver at a time and a retried replace."""
    with _LOCK:
        now = time.monotonic()
        if not force and now - self._last_save < 2.0:
            return
        data = self.engine.export_state()
        path = self.state_path.with_suffix(".tmp")
        try:
            with path.open("w", encoding="utf-8") as out:
                out.write(data)
                out.flush()
                os.fsync(out.fileno())
            replace_with_retry(path, self.state_path)
        except PermissionError:
            if force:
                raise
            STATS["save_deferred"] += 1                          # `_last_save` unchanged: the next tick saves the same state again
            return
        self._last_save = now


def make_flow(native):
    def _confirmed_flow(self, api, code, event_date):
        readings = native(self, api, code, event_date)
        day = str(event_date).replace("-", "")
        key = (str(code), day)
        if tuple(readings.get(day) or (1,)) == (0, 0, 0):
            if _ZERO_TRIES.get(key, 0) < RETRY_ZERO:
                _ZERO_TRIES[key] = _ZERO_TRIES.get(key, 0) + 1
                STATS["zero_flow_retries"] += 1
                raise ValueError("ka10059 D-day flow is 0/0/0 (not published yet), asked again")
        elif key in _ZERO_TRIES:
            personal, foreign, institution = readings[day]       # the vendor keeps the first answer; replace only an all-zero one
            with self._db() as db:
                db.execute("UPDATE gmo_flow SET personal=?,foreign_net=?,institution=? WHERE code=? AND trade_date=?"
                           " AND personal=0 AND foreign_net=0 AND institution=0", (personal, foreign, institution, str(code), day))
            _ZERO_TRIES.pop(key, None)
        return readings
    return _confirmed_flow


def make_scan(native):
    def _scan_one(self, api, code, name, market, event_date):
        # a finished stock costs no slot of the shared inquiry pace when a pass is repeated
        with self._db() as db:
            row = db.execute("SELECT 1 FROM gmo_scan WHERE trade_date=? AND code=? AND status='COMPLETE' AND selection_version='PROJECTGMO V1.2'",
                             (str(event_date).replace("-", ""), str(code))).fetchone()
        return None if row else native(self, api, code, name, market, event_date)
    return _scan_one


def install():
    global _INSTALLED
    if _INSTALLED:
        return
    from d_gmo_runtime import GMOService
    native_snapshot = GMOService.snapshot

    def snapshot(self):
        out = native_snapshot(self)
        try:
            out["scan_summary"] = summary_for(self)
        except Exception as exc:
            out["scan_summary"] = {"error": type(exc).__name__}
        return out

    GMOService._persist = persist
    GMOService._confirmed_flow = make_flow(GMOService._confirmed_flow)
    GMOService._scan_one = make_scan(GMOService._scan_one)
    GMOService.snapshot = snapshot
    _INSTALLED = True
