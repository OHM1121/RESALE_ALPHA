"""PC port of FreshEpochGateV106 + LedgerAntiRollbackV002.verify/block. The Python modules (fresh_epoch_reset_v106, ledger_rollback_guard_v002, one-time resets) are the phone's, unchanged;
what Java kept in SharedPreferences (two independent epoch witnesses, a stored block) lives in pc_state/prefs/<name>.json (atomic writes). Nothing here deletes or resets a ledger by itself:
the only reset is the engine's own fresh_epoch_reset_v106.reset_once_json, asked for explicitly on a new install."""
import json, os, pathlib, time, importlib
from . import edition, paths
SCHEMA, MARKER = "ARTITRADE_FRESH_PAPER_EPOCH_V106", "ARTITRADE_FRESH_EPOCH_V106.json"
CHECKPOINT_PREF, GUARD_PREF = "artitrade_fresh_epoch_applied_v106", "artitrade_ledger_guard_v002"
DISK_WITNESS = "ARTITRADE_LEDGER_GUARD_V002.json"
ANTI_ROLLBACK_CHECK_SECONDS = 30       # = ANTI_ROLLBACK_CHECK_MS (30 s) of UnifiedTradingService; a periodic re-proof, never a trading input
class GuardBlocked(Exception): pass

class Prefs:
    """Minimal SharedPreferences replacement: get/put/remove with a durable atomic write."""
    def __init__(self, name): self.path = paths.state_dir() / "prefs" / f"{name}.json"
    def _load(self):
        try: return json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError): return {}
    def get(self, k, default=""): return self._load().get(k, default)
    def put(self, **kw):
        d = self._load(); d.update(kw); self._save(d)
    def remove(self, *ks):
        d = self._load(); [d.pop(k, None) for k in ks]; self._save(d)
    def clear(self): self._save({})
    def _save(self, d):
        self.path.parent.mkdir(parents=True, exist_ok=True); tmp = self.path.with_suffix(".tmp"); tmp.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
        for i in range(8):
            try: os.replace(tmp, self.path); return
            except PermissionError: time.sleep(0.05 * (i + 1))
        raise PermissionError(str(self.path))

def _files(): return paths.data_root() / "files"
def _marker(): return paths.ledger_dir() / MARKER
def read_marker():
    f = _marker()
    if not f.is_file(): return None
    if f.stat().st_size < 10 or f.stat().st_size > 16384: raise GuardBlocked("FRESH_EPOCH_MARKER_SIZE_INVALID")
    j = json.loads(f.read_text(encoding="utf-8"))
    if j.get("schema") != SCHEMA or not j.get("epoch_id") or j.get("state") not in ("PREPARING", "COMMITTED"): raise GuardBlocked("FRESH_EPOCH_MARKER_INVALID")
    return j

def mandatory_fresh_start_pending() -> bool:
    prior = Prefs(CHECKPOINT_PREF).get("applied_epoch_id"); second = Prefs(GUARD_PREF).get("epoch_id"); disk = (_files() / DISK_WITNESS).is_file(); saved = read_marker()
    if prior and second and prior != second: raise GuardBlocked("INDEPENDENT_EPOCH_WITNESSES_CONFLICT_BLOCK")
    remembered = prior or second
    if remembered or disk:
        if saved is None: raise GuardBlocked("COMMITTED_EPOCH_MARKER_MISSING_NO_REINITIALIZE")
        if saved.get("state") != "COMMITTED": raise GuardBlocked("COMMITTED_EPOCH_MARKER_REWOUND_TO_PREPARING_NO_RESET")
        if remembered and remembered != saved.get("epoch_id"): raise GuardBlocked("OLD_EPOCH_MARKER_REPLACED_KEEP_NEW_LEDGER_AND_BLOCK")
        return False
    return saved is None or saved.get("state") != "COMMITTED"

def clear_derived_caches_if_needed():
    """After a committed epoch: forget stale presentation caches (PC: the pc_state files) and remember the epoch as applied."""
    data = read_marker()
    if data is None or data.get("state") != "COMMITTED": raise GuardBlocked("FRESH_EPOCH_NOT_COMMITTED")
    applied = Prefs(CHECKPOINT_PREF)
    if applied.get("applied_epoch_id") == data["epoch_id"]: return
    for name in ("ma_wait_v0770", "ma_wait_pause", "link_status_v0760", "link_status_last_event"):
        try: (paths.state_dir() / (name + ".json")).unlink()
        except OSError: pass
    applied.put(applied_epoch_id=data["epoch_id"])

def clear_witnesses():
    """After ledger_import_v183.restore: the caller clears the two witnesses (the module deletes the disk witness) so the restored ledger becomes the baseline."""
    Prefs(CHECKPOINT_PREF).clear(); Prefs(GUARD_PREF).clear()

def fresh_start():
    """The engine's own mandatory first PAPER reset (new install only; never offered when any witness exists). Returns its status string."""
    ledger = paths.ledger_dir(); ledger.mkdir(parents=True, exist_ok=True)
    if mandatory_fresh_start_pending() is False: return "ALREADY_COMMITTED"
    paths.use_engine_modules(); mod = importlib.import_module("fresh_epoch_reset_v106"); res = json.loads(mod.reset_once_json(str(ledger))); phase = res.get("status", "")
    if phase not in ("COMMITTED", "ALREADY_COMMITTED"): raise GuardBlocked("FRESH_PAPER_RESET_NOT_COMMITTED:" + phase)
    clear_derived_caches_if_needed()
    if mandatory_fresh_start_pending(): raise GuardBlocked("FRESH_PAPER_MARKER_NOT_COMMITTED")
    Prefs(GUARD_PREF).put(migrations_done_epoch=read_marker()["epoch_id"])      # the one-time resets of old versions emptied a new ledger at its SECOND start: what the first day had bought was forgotten
    return phase

_once = {"cfg": False, "r0130": False, "r114": False, "h0140": False, "c0150": False, "ma5m": False}
def verify(migrations=True) -> dict:
    """LedgerAntiRollbackV002.verify: raises GuardBlocked when the ledger cannot be proven monotonic. The one-time historic migrations run in the phone's order, once per process.
    migrations=False is the periodic re-proof while the engine runs: the migrations are written to run BEFORE any engine starts (they rewrite / delete ledger files; Android allows that on open files, Windows does not)."""
    epoch = read_marker()
    if epoch is None or epoch.get("state") != "COMMITTED": raise GuardBlocked("PAPER_EPOCH_NOT_COMMITTED_NO_TRADING")
    w = Prefs(GUARD_PREF); remembered = w.get("epoch_id"); eid = epoch["epoch_id"]
    if remembered and eid != remembered: raise GuardBlocked("LEDGER_EPOCH_REPLACED_BLOCK_TRADING")
    root = paths.ledger_dir(); stored = w.get("blocked_reason")
    if stored:
        released = False
        try:
            r = json.loads(importlib.import_module("ledger_unblock_v0850").run_json(str(root), stored)); released = bool(r.get("unblocked"))
            if not released: w.put(release_reason_v0850=r.get("reason", ""))
        except Exception as e: w.put(release_reason_v0850="UNBLOCK_FAILED:" + type(e).__name__)
        if not released: raise GuardBlocked("LEDGER_ROLLBACK_PREVIOUSLY_BLOCKED")
        w.remove("blocked_reason", "blocked_at_ms"); w.put(released_v0850_from=stored)
    independent = _files() / DISK_WITNESS
    if remembered and not independent.is_file(): raise GuardBlocked("LEDGER_GUARD_WITNESS_MISSING_NO_AUTORESET")
    def mod(n): return importlib.import_module(n)
    skip_done_migs = (w.get("migrations_done_epoch") == eid)
    if migrations and not skip_done_migs and not edition.LIVE:      # 실전 has no old version; its book is never reset
        all_ok = True
        if root.is_dir() and independent.is_file():
            mod("legacy_purge_v012").run_once(str(root))
        if not _once["cfg"] and root.is_dir() and independent.is_file():
            try:
                r = json.loads(mod("cfg_single_paper_cleanup_v015").run_json(str(root))); st = r.get("status", "UNVERIFIED")
                w.put(cfg_single_v015_status=st, cfg_single_v015_reason=r.get("reason", ""))
                if str(st).startswith("FAILED") or st == "UNVERIFIED": all_ok = False
            finally: _once["cfg"] = True
        for key, name, pref, need_witness in (("r0130", "ledger_reset_v0130", "ledger_reset_v0130_status", True), ("r114", "ledger_reset_v114", "ledger_reset_v114_status", True), ("h0140", "history_reset_v0140", "history_reset_v0140_status", False), ("c0150", "candidate_reset_v0150", "candidate_reset_v0150_status", False)):
            if _once[key] or not root.is_dir() or (need_witness and not independent.is_file()): continue
            _once[key] = True
            try:
                r = json.loads(mod(name).run_json(str(root))); st = r.get("status", r.get("skipped", "UNVERIFIED"))
                w.put(**{pref: st})
            except Exception as e:
                w.put(**{pref: "FAILED:" + type(e).__name__}); all_ok = False
        if not _once["ma5m"] and root.is_dir():
            _once["ma5m"] = True
            try:
                from . import coin_ma_5m_purge_v0321 as _p5m
                r = _p5m.run_once(root); st = r.get("status", "UNVERIFIED")
                w.put(coin_ma_5m_purge_v0321_status=st)
                if str(st).startswith("FAILED"): all_ok = False
            except Exception as e:
                w.put(coin_ma_5m_purge_v0321_status="FAILED:" + type(e).__name__); all_ok = False
        if all_ok and root.is_dir() and independent.is_file():
            w.put(migrations_done_epoch=eid)
    raw, last = None, None
    for attempt in range(3):
        try: raw = mod("ledger_rollback_guard_v002").verify_json(str(root), bool(remembered)); break
        except Exception as e:
            last = e
            if attempt < 2 and "EXECUTION_DB_UNREADABLE" in str(e): time.sleep(2.0); continue
            break
    if raw is None: raise GuardBlocked(str(last))
    res = json.loads(raw)
    if not res.get("ok") or res.get("status") != "MONOTONIC_PAPER_EPOCH_OK" or res.get("epoch_id") != eid: raise GuardBlocked("LEDGER_CHECKPOINT_PROOF_FAILED")
    if not remembered: w.put(epoch_id=eid)
    return res

def block(cause):
    cat = str(cause)[:120] or "LEDGER_INTEGRITY_PROOF_FAILED"
    Prefs(GUARD_PREF).put(blocked_reason=cat, blocked_at_ms=int(time.time() * 1000))
