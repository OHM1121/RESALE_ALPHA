"""1.7.0 (owner 2026-12-13): trade-history rows show the KOREAN coin name (and, for stocks, the stock NAME instead of the ticker code).

Coin: Upbit public `/v1/market/all` (`korean_name`), cached in memory + `coin/upbit_korean_names.json`; refreshed in a daemon thread at most
once per 6 h, never on the snapshot path (a failed fetch keeps the old cache, an empty cache leaves the row untouched).
`apply(out, root)` only rewrites DISPLAY fields (`name`) of rows in the snapshot - never a ledger, never an order input.
"""
import json
import os
import threading
import time
import urllib.request

_NAMES = {}
_LOCK = threading.Lock()
_STATE = {"loaded": False, "last_try": 0.0, "thread": None}
REFRESH_S = 6 * 3600
URL = "https://api.upbit.com/v1/market/all?is_details=false"


def _path(root):
    return os.path.join(str(root), "coin", "upbit_korean_names.json")


def _load(root):
    try:
        with open(_path(root), "r", encoding="utf8") as f:
            data = json.load(f)
        if isinstance(data, dict):
            with _LOCK:
                _NAMES.update({str(k): str(v) for k, v in data.items() if v})
    except Exception:
        pass
    _STATE["loaded"] = True


def _fetch(root):
    try:
        req = urllib.request.Request(URL, headers={"Accept": "application/json", "User-Agent": "artitrade"})
        with urllib.request.urlopen(req, timeout=10) as r:
            rows = json.loads(r.read().decode("utf8"))
        got = {str(x["market"]): str(x["korean_name"]) for x in rows if str(x.get("market", "")).startswith("KRW-") and x.get("korean_name")}
        if got:
            with _LOCK:
                _NAMES.update(got)
            os.makedirs(os.path.dirname(_path(root)), exist_ok=True)
            tmp = _path(root) + ".tmp"
            with open(tmp, "w", encoding="utf8") as f:
                json.dump(got, f, ensure_ascii=False)
            os.replace(tmp, _path(root))
    except Exception:
        pass


def _ensure(root):
    if not _STATE["loaded"]:
        _load(root)
    now = time.time()
    t = _STATE["thread"]
    if now - _STATE["last_try"] >= REFRESH_S and not (t is not None and t.is_alive()):
        _STATE["last_try"] = now
        t = threading.Thread(target=_fetch, args=(root,), name="korean-names", daemon=True)
        _STATE["thread"] = t
        t.start()


def korean(market):
    """'KRW-NEAR' or 'NEAR' -> '니어프로토콜' ('' when unknown)."""
    m = str(market or "")
    if not m.startswith("KRW-"):
        m = "KRW-" + m
    with _LOCK:
        return _NAMES.get(m, "")


def rename(name, market):
    """Replace the symbol part of a display name with the Korean coin name."""
    ko = korean(market)
    if not ko:
        return name
    sym = str(market)[4:] if str(market).startswith("KRW-") else str(market)
    s = str(name or "")
    if not s or s == market or s == sym:
        return ko
    if s.startswith("KRW-" + sym):
        return ko + s[len("KRW-" + sym):]
    if s.startswith(sym + " ") or s.startswith(sym + "·"):
        return ko + s[len(sym):]
    return s


def _walk(node, fn, depth=0):
    if depth > 6:
        return
    if isinstance(node, list):
        for x in node:
            _walk(x, fn, depth + 1)
    elif isinstance(node, dict):
        fn(node)
        for v in node.values():
            if isinstance(v, (list, dict)):
                _walk(v, fn, depth + 1)


def apply(out, root):
    """Korean coin names on every coin row of the snapshot (display only)."""
    try:
        _ensure(root)
        coin = out.get("coin") if isinstance(out, dict) else None
        if not coin or not _NAMES:
            return out

        def one(d):
            mk = d.get("market") or d.get("code") or d.get("symbol")
            if isinstance(mk, str) and mk.startswith("KRW-"):
                nm = rename(d.get("name"), mk)
                if nm and nm != d.get("name"):
                    d["name"] = nm
        _walk(coin, one)
    except Exception:
        pass
    return out


# ---- stocks: ticker code -> stock NAME (learned from the rows themselves, persisted) ----
_SNAMES = {}
_SSTATE = {"loaded": False, "dirty": 0}
import re as _re
_CODE = _re.compile(r"^[0-9A-Z]{6}$")


def _spath(root):
    return os.path.join(str(root), "stock", "stock_names.json")


def _is_code(x):
    x = str(x or "").strip()
    return bool(_CODE.match(x)) or bool(_re.match(r"^A?[0-9]{6}$", x))


def _bare(code):
    c = str(code or "").strip()
    return c[1:] if len(c) == 7 and c[0] == "A" else c


def apply_stock(out, root):
    """Fill the stock NAME where a row carries only the ticker code (display only)."""
    try:
        stock = out.get("stock") if isinstance(out, dict) else None
        if not stock:
            return out
        if not _SSTATE["loaded"]:
            try:
                with open(_spath(root), "r", encoding="utf8") as f:
                    _SNAMES.update({str(k): str(v) for k, v in json.load(f).items() if v})
            except Exception:
                pass
            _SSTATE["loaded"] = True
        learned = []

        def code_of(d):
            for k in ("code", "symbol", "stock_code", "ticker"):
                v = d.get(k)
                if isinstance(v, str) and _is_code(v):
                    return _bare(v)
            return ""

        def learn(d):
            c = code_of(d)
            n = str(d.get("name") or d.get("stock_name") or d.get("korean_name") or "").strip()
            if c and n and not _is_code(n) and _SNAMES.get(c) != n:
                _SNAMES[c] = n
                learned.append(c)
        _walk(stock, learn)

        def fill(d):
            c = code_of(d)
            if not c:
                return
            n = str(d.get("name") or "").strip()
            if (not n or _is_code(n)) and _SNAMES.get(c):
                d["name"] = _SNAMES[c]
        _walk(stock, fill)
        if learned:
            try:
                os.makedirs(os.path.dirname(_spath(root)), exist_ok=True)
                tmp = _spath(root) + ".tmp"
                with open(tmp, "w", encoding="utf8") as f:
                    json.dump(_SNAMES, f, ensure_ascii=False)
                os.replace(tmp, _spath(root))
            except Exception:
                pass
    except Exception:
        pass
    return out
