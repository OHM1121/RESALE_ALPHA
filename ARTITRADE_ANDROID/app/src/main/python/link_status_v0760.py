"""0.7.6 (owner 2026-11-29): which link is the problem - the phone's internet, the Upbit API or the Kiwoom API? Shown as three symbols on the integrated dashboard and the integrated holdings screen, and
written to the error history when it changes ("LINK_DOWN cause=..."), so an export says WHAT stopped the feed.

Rules (read-only, no price / order / ledger is touched):
  upbit  : last live coin quote age < 30 s ok, < 90 s slow, else down
  kiwoom : outside the stock session (weekday 08:00-20:00 KST) closed; inside it ok while the Kiwoom socket is confirmed, else down
  internet: ok while every open feed is ok; when a feed is not ok a neutral TLS handshake (google / cloudflare) decides: handshake fine -> ok, none -> bad
  cause  : internet bad -> "internet" (the API states are then unknown, they cannot be judged); otherwise the API that is down; nothing down -> "none"
  bybit  : (1.4.5, owner 12-07: the swapping short leg and the virtual shorts read Bybit) a tiny public request (server time) every 30 s: answered within 2.5 s ok,
           slower slow, failed down; shown as a fourth mark, never part of `cause` (the Upbit / Kiwoom rules above are unchanged); unknown while the internet is bad
"""
from __future__ import annotations

import json
import threading
import time

VERSION = "LINK_STATUS_V0760"
UPBIT_OK_SECONDS = 30.0
UPBIT_DOWN_SECONDS = 90.0
NEUTRAL_HOSTS = ("www.google.com", "www.cloudflare.com")
PROBE_EVERY_SECONDS = 30.0
BYBIT_EVERY_SECONDS = 30.0
BYBIT_OK_SECONDS = 2.5
_STATE = {"thread": None, "last": None, "since": None, "probe_at": -1e9, "internet": "ok", "bybit_at": -1e9, "bybit": "unk", "bybit_last": None}


def classify_upbit(age):
    if age is None:
        return "down"
    return "ok" if age < UPBIT_OK_SECONDS else "slow" if age < UPBIT_DOWN_SECONDS else "down"


def stock_session_phase(now=None):
    """KRX + NXT session phase in KST:
    'open'  : weekday 08:00-08:50 (pre), 09:00-15:30 (regular), 15:40-20:00 (after)
    'break' : weekday 08:50-09:00, 15:30-15:40 (inter-session pause; not an outage, not closed)
    'closed': weekday <08:00 or >=20:00, weekends
    """
    from datetime import datetime, timedelta, timezone
    now = now or datetime.now(timezone(timedelta(hours=9)))
    if now.weekday() >= 5:
        return "closed"
    hm = now.hour * 60 + now.minute
    if hm < 8 * 60 or hm >= 20 * 60:
        return "closed"
    if (8 * 60 + 50 <= hm < 9 * 60) or (15 * 60 + 30 <= hm < 15 * 60 + 40):
        return "break"
    return "open"


def stock_session_open(now=None):
    return stock_session_phase(now) == "open"


def classify_kiwoom(connected, session_open):
    if session_open == "break":
        return "break"
    if not session_open or session_open == "closed":
        return "closed"
    return "ok" if connected else "down"


def combine(internet, upbit, kiwoom):
    """-> (displayed states, cause)"""
    if internet == "bad":
        return {"internet": "bad", "upbit": "unk" if upbit in ("slow", "down") else upbit, "kiwoom": "unk" if kiwoom == "down" else kiwoom}, "internet"
    down = [name for name, state in (("upbit", upbit), ("kiwoom", kiwoom)) if state == "down"]
    cause = "both" if len(down) == 2 else down[0] if down else "none"
    return {"internet": "ok", "upbit": upbit, "kiwoom": kiwoom}, cause


def neutral_internet_ok(tls=None):
    if tls is None:
        import net_diag_v0720 as diag
        tls = diag.probe_tls
    return any(str(tls(host, host, False, 5.0)).startswith("ok") for host in NEUTRAL_HOSTS)


def classify_bybit(elapsed):
    """None = the request failed."""
    if elapsed is None:
        return "down"
    return "ok" if elapsed < BYBIT_OK_SECONDS else "slow"


def probe_upbit_rest(get=None, clock=time.monotonic):
    """1.7.0: ONE public Upbit REST call - tells a server/network fault ('rest=ok') from the app's own live feed standing still while the server answers ('rest=ok' + upbit down).
    Returns 'ok:<ms>' / 'err:<kind>'; evidence only, it never changes the shown state."""
    try:
        t0 = clock()
        if get is None:
            import urllib.request
            def get(url):
                with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "artitrade"}), timeout=4) as r:
                    return r.status
        code = get("https://api.upbit.com/v1/ticker?markets=KRW-BTC")
        return ("ok:%d" % int((clock() - t0) * 1000)) if int(code) == 200 else "err:http%s" % code
    except Exception as exc:
        return "err:%s" % type(exc).__name__


def probe_bybit(get=None, clock=time.monotonic):
    """ok / slow / down by one tiny public Bybit request (server time); never raises, never sends an order or a key."""
    try:
        if get is None:
            import bybit_public_v108 as B
            get = lambda: B.get_json("/v5/market/time", timeout=5.0)
        started = clock()
        get()
        return classify_bybit(clock() - started)
    except Exception:
        return classify_bybit(None)


def build_state(upbit_age, kiwoom_connected, session_open, internet_probe, now_ms=None, bybit="unk"):
    upbit = classify_upbit(upbit_age)
    kiwoom = classify_kiwoom(kiwoom_connected, session_open)
    needs_probe = upbit in ("slow", "down") or kiwoom == "down"
    internet = "bad" if needs_probe and not internet_probe() else "ok"
    shown, cause = combine(internet, upbit, kiwoom)
    shown["bybit"] = "unk" if internet == "bad" and bybit in ("slow", "down") else bybit       # cannot be judged while the phone has no internet
    shown.update({"cause": cause, "upbit_age_s": None if upbit_age is None else int(upbit_age), "at": int((now_ms if now_ms is not None else time.time() * 1000))})
    return shown


def event_for(prev_cause, state, down_for_s=0):
    """Text for the error history when the cause changes, else ''."""
    cause = state["cause"]
    if cause == prev_cause:
        return ""
    if prev_cause in (None, "none") and cause != "none":
        return "LINK_DOWN cause=%s internet=%s upbit=%s kiwoom=%s upbit_age_s=%s upbit_rest=%s" % (cause, state["internet"], state["upbit"], state["kiwoom"], state.get("upbit_age_s"), state.get("upbit_rest", "-"))
    if cause == "none":
        return "LINK_RECOVERED was=%s down_min=%d" % (prev_cause, int(down_for_s // 60))
    return "LINK_CAUSE_CHANGED %s->%s internet=%s upbit=%s kiwoom=%s" % (prev_cause, cause, state["internet"], state["upbit"], state["kiwoom"])


def sample(runtime=None):
    """(upbit_age_seconds, kiwoom_connected) from the running engines; never raises."""
    try:
        if runtime is None:
            import android_live_bridge as core
            runtime = getattr(core, "_RUNTIME", None)
        coin = getattr(runtime, "coin_runner", None)
        stock = getattr(runtime, "stock_runner", None)
        last = float(getattr(coin, "last_live", 0.0) or 0.0)
        age = (time.monotonic() - last) if last > 0 else None
        connected = bool(getattr(stock, "_confirmed_ws_session", False)) if stock is not None else False
        return age, connected
    except Exception:
        return None, False


def _publish_java(json_text, event):
    from com.chaquo.python import Python
    from java import jclass
    jclass("com.artitrade.mobile.LinkStatusBridgeV0760").publish(Python.getPlatform().getApplication(), json_text, event or "")


def _publish_pause_java():
    import strategy_pause_v0730 as pause
    from com.chaquo.python import Python
    from java import jclass
    pause._auto_configure()
    jclass("com.artitrade.mobile.MaWaitBridgeV0770").publishPause(Python.getPlatform().getApplication(),
                                                               json.dumps({"ok": True, "state": pause.snapshot()}, ensure_ascii=False))


def step(clock, sampler, probe, session_open, publish, report, publish_pause=lambda: None, bybit_probe=None):
    """One monitor cycle; returns the published state."""
    age, connected = sampler()
    opened = stock_session_phase() if session_open is stock_session_open else session_open()
    state = {}
    now = clock()
    due = now - _STATE["probe_at"] >= PROBE_EVERY_SECONDS

    def cached_probe():
        if due:
            _STATE["probe_at"] = now
            _STATE["internet"] = "ok" if probe() else "bad"
        return _STATE["internet"] == "ok"

    if bybit_probe is not None and now - _STATE["bybit_at"] >= BYBIT_EVERY_SECONDS:
        _STATE["bybit_at"] = now
        _STATE["bybit"] = bybit_probe()
    state = build_state(age, connected, opened, cached_probe, bybit=_STATE["bybit"])
    if state.get("upbit") in ("slow", "down") and now - _STATE.get("upbit_rest_at", -1e9) >= 60.0:
        _STATE["upbit_rest_at"] = now
        try:
            _STATE["upbit_rest"] = probe_upbit_rest()
        except Exception:
            _STATE["upbit_rest"] = "err:probe"
    if state.get("upbit") in ("slow", "down"):
        state["upbit_rest"] = _STATE.get("upbit_rest", "-")
    prev = _STATE["last"]
    if prev is None and age is None and state["cause"] == "upbit":      # 0.4.4: just started, the socket has never been up yet: not a broken link until a minute has passed
        if now - _STATE.setdefault("first_at", now) < 60.0:
            publish(json.dumps(state, ensure_ascii=False), "")
            return state
    if prev in (None, "none") and state["cause"] != "none":
        _STATE["since"] = now
    event = event_for(prev, state, (now - _STATE["since"]) if _STATE["since"] is not None else 0)
    if prev is None and state["cause"] == "none":
        event = ""                                      # first sample while healthy: nothing to record
    _STATE["last"] = state["cause"]
    publish(json.dumps(state, ensure_ascii=False), event)
    if bybit_probe is not None and report:
        previous = _STATE["bybit_last"]
        _STATE["bybit_last"] = state["bybit"]
        if previous is not None and previous != state["bybit"]:
            try:
                report("LINK_STATE_V0760", "BYBIT_LINK_CHANGED %s->%s internet=%s" % (previous, state["bybit"], state["internet"]))
            except Exception:
                pass
    try:
        publish_pause()                                   # 0.7.7: the waiting lists hide stopped strategies without the dialog being opened
    except Exception:
        pass
    if event and report:
        try:
            report("LINK_STATE_V0760", event)
        except Exception:
            pass
    return state


def _loop(runtime_stop, report, clock=time.monotonic, sleep=None, sampler=sample, probe=neutral_internet_ok, session_open=stock_session_open, publish=_publish_java, publish_pause=_publish_pause_java, bybit_probe=probe_bybit):
    wait = sleep or runtime_stop.wait
    while not runtime_stop.is_set():
        try:
            step(clock, sampler, probe, session_open, publish, report, publish_pause, bybit_probe)
        except Exception:
            pass
        if wait(3.0):
            break


def start(stop_event, report):
    thread = _STATE.get("thread")
    if thread is not None and thread.is_alive():
        return False
    thread = threading.Thread(target=_loop, args=(stop_event, report), name="artitrade-link-status-v0760", daemon=True)
    _STATE["thread"] = thread
    thread.start()
    return True


def reset_for_test():
    _STATE.pop("first_at", None); _STATE.update({"thread": None, "last": None, "since": None, "probe_at": -1e9, "internet": "ok", "bybit_at": -1e9, "bybit": "unk", "bybit_last": None})
