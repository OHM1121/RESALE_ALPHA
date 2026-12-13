"""PC port of RuntimeCrashStore + FaultLogPolicy: the bounded runtime fault ring buffer (30 rows, newest first).
Identical faults (same stage, exception type and the first 200 characters of the message) are merged into ONE row that moves to the front and keeps
`count`, `first_at` and the latest `at` / `stack` / `app_version`, so a repeating benign fault can never push every other diagnostic out of the buffer.
API secrets are redacted before anything is written. Storage: pc_state/runtime_faults.json (atomic write, UTF-8)."""
import json, os, re, threading, time, traceback
from . import paths, PC_HOST_VERSION

MAX_ROWS = 30
IDENTITY_MESSAGE_CHARS = 200
_REDACT = re.compile(r"(?i)(appkey|secretkey|access[_ -]?key|authorization|bearer)\s*[:=]\s*[^\s,}]+")

def signature(stage, type_, message):
    m = message or ""
    if len(m) > IDENTITY_MESSAGE_CHARS: m = m[:IDENTITY_MESSAGE_CHARS]
    return (stage or "") + "\u001f" + (type_ or "") + "\u001f" + m

def merge(old, now_ms, app_version, stage, type_, message, stack):
    """FaultLogPolicy.merge: returns the new buffer, newest first."""
    stage, type_, message = stage or "", type_ or "", message or ""
    sig = signature(stage, type_, message); source = list(old or []); same = -1
    for i, c in enumerate(source):
        if isinstance(c, dict) and sig == signature(c.get("stage", ""), c.get("type", ""), c.get("message", "")): same = i; break
    count, first_at = 1, now_ms
    if same >= 0:
        prev = source[same]; count = max(1, int(prev.get("count", 1) or 1)) + 1; first_at = int(prev.get("first_at", prev.get("at", now_ms)) or now_ms)
    row = {"at": now_ms, "first_at": first_at, "count": count, "app_version": app_version or "", "stage": stage, "type": type_, "message": message, "stack": stack or ""}
    out = [row]
    for i, c in enumerate(source):
        if len(out) >= MAX_ROWS: break
        if i == same: continue
        out.append(c)
    return out

def safe(s, max_len):
    if s is None: return ""
    s = _REDACT.sub(lambda m: m.group(1) + "=[REDACTED]", str(s))
    return s[:max_len] if len(s) > max_len else s

class FaultLog:
    def __init__(self, path=None):
        self._path = path; self._lock = threading.RLock()
    @property
    def path(self): return self._path or (paths.state_dir() / "runtime_faults.json")
    def _load(self):
        try:
            d = json.loads(self.path.read_text(encoding="utf-8")); return d if isinstance(d, list) else []
        except (OSError, ValueError): return []
    def _save(self, rows):
        p = self.path; p.parent.mkdir(parents=True, exist_ok=True); tmp = p.with_suffix(".tmp"); tmp.write_text(json.dumps(rows, ensure_ascii=False), encoding="utf-8")
        for i in range(8):                                         # Windows: os.replace can fail while a reader holds the file
            try: os.replace(tmp, p); return
            except PermissionError: time.sleep(0.05 * (i + 1))
    def add(self, stage, error=None, *, message=None, type_=None, stack=None):
        """RuntimeCrashStore.add(stage, Throwable). `error` may be an exception, or pass message/type_/stack explicitly (reports whose stack text is a dump)."""
        try:
            with self._lock:
                if error is not None:
                    type_ = type_ or f"{type(error).__module__}.{type(error).__name__}" if type(error).__module__ != "builtins" else type_ or type(error).__name__
                    message = message if message is not None else str(error)
                    stack = stack if stack is not None else "".join(traceback.format_exception(type(error), error, error.__traceback__))
                limit = 9500 if (stage or "").startswith("engine_hang") else 2800
                rows = merge(self._load(), int(time.time() * 1000), PC_HOST_VERSION, stage, type_ or "", safe(message or "", 600), safe(stack or "", limit))
                self._save(rows)
        except Exception: pass                                      # a fault log must never raise into trading or the GUI
    def read(self):
        with self._lock: return self._load()
    def clear(self):
        with self._lock:
            try: self.path.unlink()
            except OSError: pass

_default = FaultLog()
def faults() -> FaultLog: return _default
def add_fault(stage, error=None, **kw): _default.add(stage, error, **kw)
