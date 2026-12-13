"""1.6.2 (owner 2026-12-13: "1210일 이후로 신규매수가 한건도 없는데 뭐가 문제인거야"): one market that Upbit no longer lists must not stop every batched public request.

What happened (export 2026-12-13 08:45): Upbit delisted KRW-CPOOL on 2026-12-09. The vendor feed keeps every market that a shadow trial / follow-up still watches (7 days after a sale) in its tracked list and asks
Upbit for them in batches (`/v1/orderbook/instruments` 40 markets, `/v1/orderbook` 10 markets). Upbit answers 404 for the WHOLE batch as soon as ONE market in it does not exist, and the vendor client raised on the
first failed batch (`instrument_ticks` threw away even the batches that had succeeded). Result: since 2026-12-10 19:26 no tick size was known for any coin ("호가단위 미수신" in 69 of 69 coins, 0 inspected in every
scan of the coin MA), the REST order-book fallback failed too, and the coin MA (and every strategy that needs a tick size) bought nothing for 3 days (4,407 `UPBIT_PUBLIC_API 404` issues).

This module (installed at start, public read-only requests only, no order, no ledger write):
* wraps `UpbitPublicClient.get`: for the batched paths (`/v1/orderbook/instruments`, `/v1/orderbook`, `/v1/ticker`) a 404 splits the batch in halves until the missing market stands alone; that market is remembered as
  dead (and skipped from then on) and every other market of the batch still gets its answer; any other error is raised as before;
* wraps `UpbitPublicClient.market_list` to remember the markets Upbit lists now, and `UpbitPaperRunner._both_watched_codes` so a market that Upbit no longer lists (or is dead) leaves the tracked list.
`dead_markets()` returns what was found; `coin/upbit_dead_markets.json` shows it to the export.
"""
from __future__ import annotations

import json
import threading
import time
from pathlib import Path

VERSION = "UPBIT_DEAD_MARKET_V162"
BATCH_PATHS = ("/v1/orderbook/instruments", "/v1/orderbook", "/v1/ticker")
_LOCK = threading.Lock()
_DEAD = {}                                 # market -> epoch seconds when it was found dead
_LIVE = {"codes": None}                    # the markets of the last `market_list` answer (None = unknown)
_STATE = {"installed": False, "root": None, "splits": 0}


def configure(root):
    _STATE["root"] = str(root) if root else None
    _write()


def dead_markets():
    with _LOCK:
        return dict(_DEAD)


def reset_for_test():
    with _LOCK:
        _DEAD.clear()
        _LIVE["codes"] = None
        _STATE.update({"installed": False, "root": None, "splits": 0})


def _write():
    root = _STATE.get("root")
    if not root:
        return
    try:
        p = Path(root) / "coin" / "upbit_dead_markets.json"
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = str(p) + ".tmp"
        with _LOCK:
            body = {"version": VERSION, "dead": dict(_DEAD), "splits": _STATE["splits"], "at": int(time.time())}
        Path(tmp).write_text(json.dumps(body, ensure_ascii=False), encoding="utf-8")
        Path(tmp).replace(p)
    except OSError:
        pass


def is_404(exc):
    """requests.HTTPError (response.status_code), urllib HTTPError (code) or a wrapper raised `from` one of them."""
    seen = 0
    while exc is not None and seen < 4:
        if getattr(getattr(exc, "response", None), "status_code", None) == 404 or getattr(exc, "code", None) == 404:
            return True
        exc = getattr(exc, "__cause__", None)
        seen += 1
    return False


def usable(code):
    """False for a market found dead and for a KRW market that the last market list does not contain."""
    code = str(code)
    with _LOCK:
        if code in _DEAD:
            return False
        live = _LIVE["codes"]
    return not (live and code.startswith("KRW-") and code not in live)


MAX_CALLS = 24                             # one dead market among 40 needs about 13 calls; more means the 404 is not about one market


def split_get(call, params, codes, _budget=None):
    """call(params) -> list. A 404 splits the batch until the missing market is alone; it is remembered and skipped.
    Safeguards: a market that the last market list DOES contain is never declared dead (the 404 is something else: it is raised), and a batch that needs more than MAX_CALLS calls raises the first 404."""
    codes = [c for c in codes if c and usable(c)]
    if not codes:
        return []
    if _budget is None:
        _budget = [MAX_CALLS]
    p = dict(params)
    p["markets"] = ",".join(codes)
    _budget[0] -= 1
    try:
        return call(p)
    except Exception as exc:
        if not is_404(exc):
            raise
        if len(codes) == 1:
            with _LOCK:
                live = _LIVE["codes"]
                if live and codes[0].startswith("KRW-") and codes[0] in live:
                    raise                                              # Upbit lists it: not a delisted market
                _DEAD[codes[0]] = int(time.time())
            _write()
            return []
        if _budget[0] <= 0:
            raise
        with _LOCK:
            _STATE["splits"] += 1
        mid = len(codes) // 2
        return split_get(call, params, codes[:mid], _budget) + split_get(call, params, codes[mid:], _budget)


def fetch_batched(get_json, base_url, codes, chunk=100, extra=None):
    """For the repo's own readers: get_json(url) -> list (raises on an HTTP error); the markets go in chunks, a 404 splits like above."""
    import urllib.parse
    out = []
    codes = [c for c in codes if c]
    for i in range(0, len(codes), chunk):
        def call(p):
            time.sleep(0.12)                                              # the public quotation limit is 10 requests a second
            q = {"markets": p["markets"]}
            q.update(extra or {})
            return get_json(base_url + "?" + urllib.parse.urlencode(q, safe=",-"))
        out += split_get(call, {}, codes[i:i + chunk])
    return out


def install(module=None):
    """Idempotent; `module` is the vendor d_upbit module (imported when omitted). Returns True when it was installed now."""
    if _STATE["installed"]:
        return False
    if module is None:
        import d_upbit as module
    client = module.UpbitPublicClient
    runner = module.UpbitPaperRunner
    orig_get = client.get
    orig_list = client.market_list
    orig_watched = runner._both_watched_codes

    def get(self, path, params=None):
        if path in BATCH_PATHS and isinstance(params, dict) and params.get("markets"):
            codes = [c for c in str(params["markets"]).split(",") if c]
            return split_get(lambda p: orig_get(self, path, p), params, codes)
        return orig_get(self, path, params)

    def market_list(self):
        rows = orig_list(self)
        try:
            live = {str(r.get("market")) for r in rows if isinstance(r, dict) and r.get("market")}
            if live:
                with _LOCK:
                    _LIVE["codes"] = live
                    for code in list(_DEAD):                 # a market that is listed again is alive again
                        if code in live:
                            del _DEAD[code]
        except Exception:
            pass
        return rows

    def both_watched_codes(self):
        return [c for c in orig_watched(self) if usable(c)]

    client.get = get
    client.market_list = market_list
    runner._both_watched_codes = both_watched_codes
    _STATE["installed"] = True
    return True
