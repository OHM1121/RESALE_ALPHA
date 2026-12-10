"""1.4.8: ONE shared pace for every Kiwoom quote / chart inquiry made by ARTITRADE code (ka10001 ka10004 ka10032 ka10080 ka10081).

Kiwoom notice 2026-12-09: the flow limit of the domestic-stock quote / chart TR category is temporarily 3 calls per second (restore date not announced).
Before 1.4.8 every module paced itself (book confirm 0.5 s, history 1.0 / 0.35 s, chart pages 1.0 s ...) but nothing limited the SUM, so together they could pass 3 per second.
Budget here: one call per MIN_GAP seconds over all modules together (0.4 s = 2.5 per second, headroom under 3 for the vendor's own calls).
`wait()` blocks (background workers); `try_acquire()` never blocks and returns False when the slot is not free (fail-closed callers). Orders / balance TR are not paced here.
"""
import threading
import time

MIN_GAP = 0.4
MAX_WAIT = 5.0               # a blocking caller never waits longer than this for its slot (then goes on: the broker answers with its own limit error, which every caller already handles)
_STATE = {"lock": threading.Lock(), "next": 0.0, "waited": 0, "denied": 0, "granted": 0}


def wait(sleep=time.sleep, clock=time.monotonic):
    with _STATE["lock"]:
        moment = clock()
        start = max(moment, _STATE["next"])
        delay = min(start - moment, MAX_WAIT)
        _STATE["next"] = moment + delay + MIN_GAP
        _STATE["granted"] += 1
        if delay > 0:
            _STATE["waited"] += 1
    if delay > 0:
        sleep(delay)
    return delay


def try_acquire(clock=time.monotonic):
    with _STATE["lock"]:
        moment = clock()
        if moment < _STATE["next"]:
            _STATE["denied"] += 1
            return False
        _STATE["next"] = moment + MIN_GAP
        _STATE["granted"] += 1
        return True


def stats():
    with _STATE["lock"]:
        return {k: _STATE[k] for k in ("waited", "denied", "granted")}
