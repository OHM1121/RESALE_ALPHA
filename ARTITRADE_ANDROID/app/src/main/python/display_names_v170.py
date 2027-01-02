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
_SSTATE = {"loaded": False, "dirty": 0, "official": {}, "day": "", "last_try": 0.0, "thread": None, "error": ""}
import re as _re
_CODE = _re.compile(r"^[0-9][0-9A-Z]{5}$")       # 005930, 0126Z0 (0.4.4: the first letter is a digit - "KOSDAQ" or a six-letter coin is not a stock)
OFFICIAL_MARKETS = ("0", "10", "8")              # KOSPI, KOSDAQ, ETF (ka10099)
OFFICIAL_RETRY_S = 600.0


def _spath(root):
    return os.path.join(str(root), "stock", "stock_names.json")


def _is_code(x):
    x = str(x or "").strip()
    return bool(_CODE.match(x)) or bool(_re.match(r"^A?[0-9]{6}$", x))


def _bare(code):
    c = str(code or "").strip()
    return c[1:] if len(c) == 7 and c[0] == "A" else c


def _load_stock(root):
    if _SSTATE["loaded"]:
        return
    for path, keep in ((_spath(root), _SNAMES), (_opath(root), None)):
        try:
            with open(path, "r", encoding="utf8") as f:
                data = json.load(f)
            if keep is not None:
                keep.update({str(k): str(v) for k, v in data.items() if v})
            elif isinstance(data.get("names"), dict):
                _SSTATE["official"] = {str(k): str(v) for k, v in data["names"].items() if v}
                _SSTATE["day"] = str(data.get("day") or "")
        except Exception:
            pass
    _SSTATE["loaded"] = True


def _opath(root):
    return os.path.join(str(root), "stock", "stock_names_official.json")


def _write(path, data):
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf8") as f:
            json.dump(data, f, ensure_ascii=False)
        os.replace(tmp, path)
    except Exception:
        pass


def stock_name(code):
    """The official list first, then the name learned from a ledger row ('' when unknown)."""
    c = _bare(code)
    return _SSTATE["official"].get(c) or _SNAMES.get(c) or ""


def fetch_official(post, root, day, gate=None):
    """Code -> name of every listed KOSPI / KOSDAQ / ETF issue (Kiwoom ka10099, read-only inquiry). All markets or nothing: a partial list is not stored."""
    got = {}
    for market in OFFICIAL_MARKETS:
        cont, key = "N", ""
        for _page in range(50):
            if gate is not None:
                gate()
            data = post("ka10099", "/api/dostk/stkinfo", {"mrkt_tp": market}, cont, key)
            rows = data.get("list") if isinstance(data, dict) else None
            if not isinstance(rows, list):
                raise RuntimeError("ka10099 list field missing")
            for r in rows:
                c, n = _bare((r or {}).get("code")), str((r or {}).get("name") or "").strip()
                if _is_code(c) and n and not _is_code(n):
                    got[c] = n
            cont, key = str(data.get("_page_cont_yn", "N")).upper(), str(data.get("_page_next_key") or "")
            if cont != "Y" or not key:
                break
        else:
            raise RuntimeError("ka10099 pagination exceeded limit")
    if not got:
        raise RuntimeError("ka10099 empty")
    _SSTATE["official"], _SSTATE["day"], _SSTATE["error"] = got, day, ""
    _write(_opath(root), {"day": day, "names": got})
    return len(got)


def _official_due(now):
    """Once a day, outside 08:30-15:40 so that it never competes with the trading inquiries; at once when there is no list at all."""
    if not _SSTATE["official"]:
        return True
    return _SSTATE["day"] != time.strftime("%Y-%m-%d", now) and not (830 <= now.tm_hour * 100 + now.tm_min < 1540)


def _ensure_official(api, root):
    if api is None:
        return
    t, now = _SSTATE["thread"], time.time()
    kst = time.gmtime(now + 9 * 3600)
    if (t is not None and t.is_alive()) or now - _SSTATE["last_try"] < OFFICIAL_RETRY_S or not _official_due(kst):
        return
    _SSTATE["last_try"] = now

    def work():
        try:
            import kiwoom_rate_gate_v148 as g
            fetch_official(api.post, root, time.strftime("%Y-%m-%d", kst), g.wait)
        except Exception as exc:
            _SSTATE["error"] = type(exc).__name__ + ":" + str(exc)[:80]
    t = threading.Thread(target=work, name="stock-names", daemon=True)
    _SSTATE["thread"] = t
    t.start()


def _code_of(d):
    for k in ("code", "symbol", "stock_code", "ticker"):
        v = d.get(k)
        if isinstance(v, str) and _is_code(v):
            return _bare(v)
    return ""


def apply_stock(out, root):
    """Fill the stock NAME where a row carries only the ticker code (display only).

    Names are learned from the stock ledgers only; they are filled on every row outside the coin ledgers."""
    try:
        if not isinstance(out, dict):
            return out
        _load_stock(root)
        learned = []

        def learn(d):
            c = _code_of(d)
            n = str(d.get("name") or d.get("stock_name") or d.get("korean_name") or "").strip()
            if c and n and not _is_code(n) and _SNAMES.get(c) != n:
                _SNAMES[c] = n
                learned.append(c)
        _walk(out.get("stock"), learn)

        def fill(d):
            c = _code_of(d)
            if not c:
                return
            n = str(d.get("name") or "").strip()
            if not n or _is_code(n):
                n = stock_name(c)
                if n:
                    d["name"] = n
        for key, node in out.items():
            if key != "coin":
                _walk(node, fill)
        if learned:
            _write(_spath(root), _SNAMES)
    except Exception:
        pass
    return out


def finish(raw, root, api=None):
    """0.4.4: the LAST step of the screen records. The stock MarketTrend ledger, its waiting rows and the post-sale rows are attached by later
    wrappers of `hub_records`, after the name step inside it - those rows reached the screen with the ticker code only."""
    try:
        _ensure_official(api, root)
        out = json.loads(raw) if isinstance(raw, str) else raw
        if not isinstance(out, dict) or not out:
            return raw
        apply(out, root)
        apply_stock(out, root)
        return json.dumps(out, ensure_ascii=False, default=str, separators=(",", ":")) if isinstance(raw, str) else out
    except Exception:
        return raw
