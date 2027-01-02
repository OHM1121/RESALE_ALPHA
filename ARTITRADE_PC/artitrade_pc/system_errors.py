"""Error history model = renderErrors / marketErrors / errorForMarket / appendErrorItems / errorListValues of the phone, plus the 오류 ZIP export
(exportScopedErrorToFolder: engine make_bundle(kind=errors) with the native fault report, progress file, cancel marker and per-part SHA-256 check)."""
import datetime as _dt, hashlib, json, os, pathlib, re, time
from . import paths
from . import model as M

KST = _dt.timezone(_dt.timedelta(hours=9))
STOCK_WORDS = ("stock", "kiwoom", "gmo", "close", "cw", "0b", "0d"); COIN_WORDS = ("coin", "upbit", "myorder", "myasset")

def _text(r): return json.dumps(r, ensure_ascii=False, default=str).lower()
def error_for_market(row, market):
    """errorForMarket: a row that names neither market belongs to both."""
    if not isinstance(row, dict): return False
    x = _text(row); stock = any(w in x for w in STOCK_WORDS); coin = any(w in x for w in COIN_WORDS)
    if not stock and not coin: return True
    return stock if market == "stock" else coin

NOTICES = ("AT_CLOSE_SHARED_WS_ENABLED", "network_environment_v0330", "UPBIT_MARKET_COVERAGE", "UPBIT_TOP35_CHANGE")
def is_notice(row):
    """A routine line of the engine, not an error: kept in the files, not on the error screen (owner 2027-01-02)."""
    s, t = str(row.get("stage") or ""), str(row.get("message") or row.get("detail") or "")
    return s in NOTICES or (s.startswith(("LEDGER_REPAIR_PASS", "COIN_LEDGER_REPAIR_PASS")) and "repaired 0" in t)

def _items(bucket):
    items = (bucket or {}).get("items") if isinstance(bucket, dict) else None
    return [i for i in (items or []) if isinstance(i, dict)]

def market_errors(records, snapshot, market, runtime_faults):
    """marketErrors: ledger error buckets of the market + trend audit rows + entry-failure audit + app faults (filtered by market) + engine errors (filtered), de-duplicated by content.
    market: 'stock' | 'coin' | 'all' (통합: both lists, de-duplicated)."""
    if market == "all":
        seen, out = set(), []
        for m in ("stock", "coin"):
            for r in market_errors(records, snapshot, m, runtime_faults):
                k = json.dumps(r, sort_keys=True, ensure_ascii=False, default=str)
                if k not in seen: seen.add(k); out.append(r)
        return out
    rec = records or {}; raw = []
    tree = rec.get(market) or {}
    for strat in (("shared", "at", "cw") if market == "stock" else ("shared", "general", "ma")):
        raw += _items(((tree.get(strat) or {}).get("errors")))
    audits = ((rec.get("market_trend_audit_errors") or {}).get(market)) or []
    raw += [a for a in audits if isinstance(a, dict)]
    entry = ((rec.get("entry_failure_audit") or {}).get(market)) or []
    raw += [a for a in entry if isinstance(a, dict)]
    raw += [r for r in (runtime_faults or []) if error_for_market(r, market)]
    raw += [r for r in ((snapshot or {}).get("errors") or []) if error_for_market(r, market)]
    seen, out = set(), []
    for r in raw:
        if not isinstance(r, dict): continue
        k = json.dumps(r, sort_keys=True, ensure_ascii=False, default=str)
        if k not in seen: seen.add(k); out.append(r)
    return out

def format_kst(v):
    """formatKst(TradeExplanation.kst): '미기록' when unknown."""
    ms = M.to_ms(v)
    if not ms:
        s = str(v or "").strip()
        return "미기록"
    return _dt.datetime.fromtimestamp(ms / 1000, KST).strftime("%Y-%m-%d %H:%M:%S") + " KST"

def list_values(row):
    """errorListValues: the four sortable / filterable columns."""
    return {"stage": str(row.get("stage") or row.get("error_type") or row.get("code") or row.get("event") or "오류"),
            "reason": str(row.get("message") or row.get("detail") or row.get("detail_json") or ""),
            "when": format_kst(row.get("at") or row.get("ts")),
            "status": str(row.get("status") or row.get("result") or row.get("level") or "ERROR")}

def kpis(rows):
    """The three counters of the header strip (same keyword rules as the phone)."""
    auth = feed = order = 0
    for r in rows:
        x = _text(r)
        if any(w in x for w in ("auth", "token", "key", "oauth")): auth += 1
        if any(w in x for w in ("websocket", "feed", "0b", "0d")): feed += 1
        if any(w in x for w in ("order", "fill", "체결", "주문")): order += 1
    return {"all": len(rows), "auth": auth, "feed": feed, "order": order}

class ColumnQuery:
    """ColumnQueryV036 (sort / filter / hide / reorder of presentation columns; never touches the rows)."""
    def __init__(self, *columns):
        self.order = []; [self.order.append(c) for c in columns if c and c not in self.order]; self.hidden = set(); self.filters = {}; self.sort_column = ""; self.descending = False
    def visible(self): return [c for c in self.order if c not in self.hidden]
    def move(self, key, direction):
        if key not in self.order or direction == 0: return
        i = self.order.index(key); j = max(0, min(len(self.order) - 1, i + (-1 if direction < 0 else 1)))
        if i != j: self.order[i], self.order[j] = self.order[j], self.order[i]
    def hide(self, key, hide=True):
        if key not in self.order: return
        if hide and len(self.visible()) <= 1: return
        (self.hidden.add if hide else self.hidden.discard)(key)
    def sort(self, key):
        if key not in self.order: return
        if self.sort_column == key: self.descending = not self.descending
        else: self.sort_column, self.descending = key, False
    def set_filter(self, key, raw):
        if key not in self.order: return
        f = (raw or "").strip()
        if f: self.filters[key] = f
        else: self.filters.pop(key, None)
    def matches(self, values):
        for k, exp in self.filters.items():
            left = str(values.get(k, "")).strip(); exp = exp.strip()
            if exp.startswith("="):
                if left.lower() != exp[1:].strip().lower(): return False
            elif exp.lower() not in left.lower(): return False
        return True
    @staticmethod
    def _number(t):
        t = (t or "").strip().replace(",", "").replace("₩", "").replace("원", "").replace("%p", "").replace("%", "").replace("점", "")
        return float(t) if re.fullmatch(r"[+-]?[0-9]+(\.[0-9]+)?", t) else None
    @classmethod
    def compare(cls, a, b):
        x, y = cls._number(a), cls._number(b)
        if x is not None and y is not None: return (x > y) - (x < y)
        a, b = str(a).strip().lower(), str(b).strip().lower(); return (a > b) - (a < b)
    def apply(self, rows, values_fn):
        """filterAndSortHistory: format every row once, filter, then sort stably."""
        import functools
        prepared = [(r, values_fn(r)) for r in rows]; prepared = [(r, v) for r, v in prepared if self.matches(v)]
        if self.sort_column:
            prepared.sort(key=functools.cmp_to_key(lambda a, b: self.compare(a[1].get(self.sort_column, ""), b[1].get(self.sort_column, ""))), reverse=self.descending)
        return [r for r, _ in prepared]

# ---------------------------------------------------------------- export (오류 ZIP)
PART_BYTES = 29 * 1024 * 1024
_PART_NAME = re.compile(r"ARTITRADE_[A-Z]+_ERROR_HISTORY_[A-Za-z0-9_]+_PART_[0-9]{3}_OF_[0-9]{3}\.zip")
class ExportCancelled(Exception): pass

def cancel_marker(): return paths.state_dir() / "scoped_error_export_v082.cancel"
def progress_file(): return paths.state_dir() / "export_progress_errors.json"
def read_progress():
    try: return json.loads(progress_file().read_text(encoding="utf-8"))
    except (OSError, ValueError): return {}
def request_cancel():
    m = cancel_marker(); m.parent.mkdir(parents=True, exist_ok=True); m.write_bytes(b"\x01")

def native_report(scope, faults, health_sample="", last_exit_ms=0):
    """The ARTITRADE_ERROR_HISTORY_V088 block the phone hands to the bundle: runtime faults + last memory sample + last checked process exit."""
    return {"schema": "ARTITRADE_ERROR_HISTORY_V088", "scope": scope, "exported_at_ms": int(time.time() * 1000), "runtime_faults": list(faults), "last_memory_sample": health_sample, "last_checked_exit_ms": int(last_exit_ms)}

def export_errors(out_dir, scope, faults, health_sample="", last_exit_ms=0, make_bundle=None):
    """exportScopedErrorToFolder without the Android folder copy: the engine writes the split ZIP parts straight into out_dir. Every part is name-checked, size-checked (<= 29 MB) and
    its SHA-256 compared with the manifest the engine returned. scope: stock | coin | all. Returns the engine info dict (ok, parts, files, source_files...)."""
    if scope not in ("stock", "coin", "all"): raise ValueError("EXPORT_SCOPE_INVALID")
    import importlib
    out = pathlib.Path(out_dir); out.mkdir(parents=True, exist_ok=True)
    cm = cancel_marker()
    try: cm.unlink()
    except OSError: pass
    pf = progress_file(); pf.parent.mkdir(parents=True, exist_ok=True)
    try: pf.unlink()
    except OSError: pass
    make = make_bundle or importlib.import_module("android_research_bundle").make_bundle
    report = native_report(scope, faults, health_sample, last_exit_ms)
    try: raw = make(str(paths.ledger_dir()), str(out), scope, PART_BYTES, str(pf), "errors", json.dumps(report, ensure_ascii=False), str(cm))
    except Exception as e:
        if "CANCELLED" in str(e).upper(): raise ExportCancelled(str(e))
        raise
    info = json.loads(raw) if isinstance(raw, str) else raw
    if not info.get("ok") or int(info.get("parts", 0)) <= 0: raise IOError("오류이력 ZIP 생성 검증 실패 · 범위=" + scope)
    files = info.get("files") or []
    if len(files) != int(info.get("parts", 0)): raise IOError("분할 파일 목록과 실제 개수 불일치")
    for it in files:
        name = it["name"]
        if not _PART_NAME.fullmatch(name): raise PermissionError("안전하지 않은 출력 파일명")
        f = out / name
        if not f.is_file() or f.stat().st_size != int(it["bytes"]) or f.stat().st_size > PART_BYTES: raise IOError("29MB 한도 또는 원본 파일 크기 검사 실패")
        h = hashlib.sha256()
        with open(f, "rb") as fh:
            for chunk in iter(lambda: fh.read(1 << 20), b""): h.update(chunk)
        if it.get("sha256") and h.hexdigest().lower() != str(it["sha256"]).lower(): raise IOError("ZIP SHA-256 불일치")
    return info
