"""1.4.5 (#275, owner 2026-12-08): Android entry of the 즉시매수 button of a supply-demand (수급매매) buy-wait row.

One official read-only inquiry (ka10004, the order book of THIS moment; for the NXT session the `_NX` code) replaces the stream message that a quiet stock does not send;
`Preplanner.immediate_buy` compares the best ask with the condition price of the recorded ladder and buys now against the displayed size if it can. PAPER only: no broker
order is sent. The answer is JSON {"ok","reason","message",...} that the screen shows in plain words.
"""
from __future__ import annotations

import datetime as dt
import json

VERSION = "GMO_IMMEDIATE_BUY_V145"
KST = dt.timezone(dt.timedelta(hours=9))
REST_API = "ka10004"
REST_PATH = "/api/dostk/mrkcond"


def _answer(ok, reason, message, code=""):
    return json.dumps({"ok": bool(ok), "reason": reason, "message": message, "code": code, "version": VERSION}, ensure_ascii=False)


def fetch_book(runner, code, venue, now=None):
    """{'ask','bid','ask_qty'} of this moment or None; a malformed / empty / not-today answer is None (nothing is invented)."""
    api = getattr(runner, "api", None)
    if api is None:
        return None
    import kiwoom_rate_gate_v148 as _gate
    _gate.wait()                                           # 1.4.8: shared quote / chart pace
    data = api.post(REST_API, REST_PATH, {"stk_cd": code + "_NX" if venue == "NXT" else code})
    if not isinstance(data, dict):
        return None
    data = dict(data)
    returned = str(data.get("stk_cd") or code).strip()
    if returned.endswith("_NX"):
        returned = returned[:-3]
    if returned.startswith("A") and len(returned) == 7:
        returned = returned[1:]
    data["stk_cd"] = returned
    import rest_book_confirm_v0580 as rb
    snap = rb.parse_book(data, code, now or dt.datetime.now(KST))
    if snap is None:
        return None
    return {"ask": int(snap["ask"]), "bid": int(snap["bid"]), "ask_qty": int(snap["ask_qty"])}


def _planner(runtime=None):
    if runtime is None:
        import android_live_bridge as bridge
        runtime = getattr(bridge, "_RUNTIME", None)
    runner = getattr(runtime, "stock_runner", None)
    service = getattr(runner, "gmo", None)
    return runner, getattr(service, "_v097_planner", None)


def request(payload, runtime=None, fetch=fetch_book):
    """JSON {"code": "006140"} -> JSON answer; never raises."""
    code = ""
    try:
        data = json.loads(payload) if isinstance(payload, str) else dict(payload or {})
        code = str(data.get("code") or "").strip()
        if code.startswith("A") and len(code) == 7:
            code = code[1:]
        if len(code) != 6 or not code.isdigit():
            return _answer(False, "BAD_CODE", "종목 코드를 확인할 수 없습니다", code)
        runner, planner = _planner(runtime)
        if planner is None:
            return _answer(False, "ENGINE_NOT_READY", "수급매매 엔진이 아직 준비되지 않았습니다. 잠시 뒤 다시 눌러 주세요", code)
        import gmo_d1_preplan_v097 as pre
        at = planner.clock()
        venue = "NXT" if pre._valid_phase("NXT", at) else "KRX" if pre._valid_phase("KRX", at) else None
        book = None
        if venue is not None:
            try:
                book = fetch(runner, code, venue)
            except Exception:
                book = None
        result = planner.immediate_buy(code, book, at)
        result["version"] = VERSION
        return json.dumps(result, ensure_ascii=False)
    except Exception as exc:
        return _answer(False, "ERROR", "즉시매수 중 오류: " + type(exc).__name__, code)
