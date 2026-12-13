"""Own bridge methods of the history feature (the shared bridge.py is not edited): the read-only trade evidence lookup (trade_history_evidence_v057.lookup_batch) and
the cache that queryTradeHistoryEvidence kept (bounded to 1,500 entries, SELL rows re-asked every 20 s). An unreadable research DB is cached as 'unknown', never retried in a loop."""
import importlib, json, threading, time
from .. import paths
from . import history_core as H

def lookup_evidence(requests):
    """-> {key: confirmed facts}; raises on a missing engine module. Original executions are never touched (read-only SQLite)."""
    mod = importlib.import_module("trade_history_evidence_v057")
    raw = mod.lookup_batch(str(paths.ledger_dir()), json.dumps(requests, ensure_ascii=False))
    return json.loads(raw) if isinstance(raw, str) else (raw or {})

class EvidenceStore:
    def __init__(self, lookup=lookup_evidence, on_change=None, run_async=True, clock=lambda: int(time.time() * 1000), report=None):
        self.cache = {}; self.fetched_at = {}; self.pending = set(); self.lookup = lookup; self.on_change = on_change or (lambda: None); self.run_async = run_async; self.clock = clock; self.report = report or (lambda stage, err: None)
        self._lock = threading.Lock()
    def get(self, item, market=None):
        return self.cache.get(H.trade_evidence_key(item, market)) or {}
    def loading(self, item, market=None): return H.trade_evidence_key(item, market) in self.pending
    def drop(self, key): self.cache.pop(key, None)
    def request(self, items, market):
        with self._lock: requests, keys = H.build_evidence_requests(items, market, self.cache, self.fetched_at, self.pending, self.clock())
        if not requests: return False
        def work():
            try:
                result = self.lookup(requests)
                for key in keys:
                    found = result.get(key); self.cache[key] = found if isinstance(found, dict) else {}; self.fetched_at[key] = self.clock()
                if len(self.cache) > H.EVIDENCE_CACHE_LIMIT: self.cache.clear(); self.fetched_at.clear()
            except Exception as err:
                for key in keys: self.cache[key] = {}; self.fetched_at[key] = self.clock()
                self.report("trade_history_read_only_evidence", err)
            finally:
                for key in keys: self.pending.discard(key)
            self.on_change()
        if self.run_async: threading.Thread(target=work, name="trade-evidence", daemon=True).start()
        else: work()
        return True
