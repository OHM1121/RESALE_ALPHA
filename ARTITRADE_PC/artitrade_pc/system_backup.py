"""Automatic daily full-PAPER backup = UnifiedTradingService.scheduleDailyBackupIfReady/runDailyBackup + DailyBackupStoreV003 + DailyRecoveryV003 +
showMserverBackupRecord / verifyLatestDailyBackupInQuarantine, with the MSERVER network transport replaced by a LOCAL append-only folder (data root / daily_backup).
The snapshot itself is made by the phone's own Python (android_daily_paper_backup_v003.prepare: WAL-safe sqlite3.backup + verified ZIP) - unchanged.
Schedule (KST): stock 20:10 on verified KRX trading days, coin 11:30 every day. A missed window stays pending after a restart until the engine has been stable for 90 s.
Append-only: a committed day is never replaced; a different ZIP for the same day is refused (immutable_daily_backup_conflict). Nothing here reads, restores or deletes the live ledger."""
import hashlib, json, os, pathlib, re, shutil, threading, time
from . import paths, guard
from .system_faults import add_fault

STABILIZE_MS = 90_000; RETRY_MS = 5 * 60_000; MAX_BYTES = 4 * 1024 ** 3; PREF = "artitrade_daily_backup_v003"; SCHEMA = "ARTITRADE_DAILY_PAPER_BACKUP_V003"
SCHEDULE = (("stock", "주식 · 20:10"), ("coin", "코인 · 11:30"))

def backup_root(): return paths.data_root() / "daily_backup"
def _folder(market, date): return backup_root() / market / date
def _valid(market, date, epoch):
    if market not in ("stock", "coin") or not re.fullmatch(r"20[0-9]{2}-[0-9]{2}-[0-9]{2}", str(date or "")): return False
    import datetime as dt
    try: dt.date.fromisoformat(date)
    except ValueError: return False
    return bool(re.fullmatch(r"[A-Za-z0-9_-]{8,96}", str(epoch or "")))
def _sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""): h.update(b)
    return h.hexdigest()
def _write_json(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True); tmp = path.with_suffix(path.suffix + ".tmp"); tmp.write_text(json.dumps(obj, ensure_ascii=False), encoding="utf-8")
    for i in range(8):
        try: os.replace(tmp, path); return
        except PermissionError: time.sleep(0.05 * (i + 1))
    raise PermissionError(str(path))
def meta_of(market, date):
    f = _folder(market, date) / "meta.json"
    if not f.is_file(): return None
    try: return json.loads(f.read_text(encoding="utf-8"))
    except ValueError: raise RuntimeError("DAILY_BACKUP_METADATA_INVALID")

def latest(market):
    """The newest COMMITTED day of this market (DailyRecoveryV003.latest, local)."""
    base = backup_root() / market
    for d in sorted((p.name for p in base.iterdir() if p.is_dir()), reverse=True) if base.is_dir() else []:
        try: m = meta_of(market, d)
        except RuntimeError: continue
        if m and m.get("committed"): return dict(m, exists=True)
    return {"exists": False, "market": market}

def commit_local(market, date, epoch, zip_path, plan_sha, plan_bytes):
    """DailyBackupStoreV003.begin/upload/commit for a local folder: stream-copy, verify size and SHA-256, then write the immutable meta. Returns the meta."""
    if not _valid(market, date, epoch) or not re.fullmatch(r"[0-9a-fA-F]{64}", str(plan_sha or "")) or not (1 <= int(plan_bytes) <= MAX_BYTES): raise RuntimeError("daily_backup_invalid_manifest")
    plan_sha = plan_sha.lower(); prior = meta_of(market, date)
    if prior is not None:
        if prior.get("epoch_id") == epoch and str(prior.get("sha256", "")).lower() == plan_sha and int(prior.get("bytes", -1)) == int(plan_bytes):
            if prior.get("committed"): return prior                                  # idempotent
        else: raise RuntimeError("immutable_daily_backup_conflict")                 # append-only: never replaced
    folder = _folder(market, date); folder.mkdir(parents=True, exist_ok=True)
    free = shutil.disk_usage(folder).free
    if free < int(plan_bytes) * 2 + 128 * 1024 * 1024: raise RuntimeError("daily_backup_not_enough_space")
    target = folder / f"ARTITRADE_{market}_{date}.zip"; part = folder / (target.name + ".partial"); h = hashlib.sha256(); n = 0
    with open(zip_path, "rb") as src, open(part, "wb") as dst:
        for b in iter(lambda: src.read(1 << 20), b""): dst.write(b); h.update(b); n += len(b)
        dst.flush(); os.fsync(dst.fileno())
    if n != int(plan_bytes) or h.hexdigest() != plan_sha:
        try: part.unlink()
        except OSError: pass
        raise RuntimeError("DAILY_BACKUP_COPY_SHA_OR_SIZE_MISMATCH")
    os.replace(part, target)
    meta = {"schema": SCHEMA, "market": market, "date": date, "epoch_id": epoch, "bytes": n, "sha256": plan_sha, "file": target.name, "committed": True, "created_at_ms": int(time.time() * 1000), "committed_at_ms": int(time.time() * 1000)}
    _write_json(folder / "meta.json", meta); copy_real_orders(folder); return meta

def copy_real_orders(folder):
    """실전: the book of real orders (live/trader.py keeps a consistent copy) goes into every backup."""
    f = paths.data_root() / "live_orders_backup.sqlite3"
    if f.is_file(): shutil.copy2(f, pathlib.Path(folder) / f"ARTITRADE_LIVE_ORDERS_{time.strftime('%Y%m%d_%H%M%S')}.sqlite3")

class _Engine:
    """The phone's Python modules, looked up lazily (injectable for tests)."""
    def __getattr__(self, name):
        import importlib, sys
        ep = str(paths.engine_python_dir())                                   # 0.3.33: the UI process never had the engine folder on its path -> ModuleNotFoundError every day (GEM #015 1순위)
        if ep not in sys.path: sys.path.insert(0, ep)
        mod ={"due_json": "android_daily_paper_backup_v003", "prepare": "android_daily_paper_backup_v003", "validate_backup_json": "android_ledger_backup"}[name]
        return getattr(importlib.import_module(mod), name)

class DailyBackup:
    def __init__(self, engine=None, clock=time.time, cache_dir=None):
        self.engine = engine or _Engine(); self.clock = clock; self.prefs = guard.Prefs(PREF); self.running = threading.Event(); self.boot_ms = int(clock() * 1000)
        self.cache_dir = pathlib.Path(cache_dir) if cache_dir else paths.data_root() / "cache"
    # --- runDailyBackup
    def run(self, market, should_stop=lambda: False):
        sp = self.prefs; last = sp.get(f"done_date_{market}", "")
        due = json.loads(self.engine.due_json(market, last, ""))
        if not due.get("ok"): raise RuntimeError("DAILY_TRADING_CALENDAR:" + str(due.get("error", "")))
        if not due.get("due"): return {"ok": True, "due": False}
        date = due["date"]; epoch = guard.read_marker()["epoch_id"]
        have = meta_of(market, date)
        if have and have.get("committed") and have.get("epoch_id") == epoch:
            sp.put(**{f"done_date_{market}": date, f"stage_{market}": "VERIFIED_LOCAL_PRESENT", f"sha256_{market}": have.get("sha256", ""), f"saved_at_{market}": int(self.clock() * 1000)}); sp.remove(f"error_{market}")
            return {"ok": True, "due": True, "date": date, "reused": True}
        guard.verify(migrations=False)                                              # independent epoch / wallet guard BEFORE any row is read
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        plan = json.loads(self.engine.prepare(str(paths.ledger_dir()), str(self.cache_dir), market, date))
        if not plan.get("ok"): raise RuntimeError("DAILY_NATIVE_BACKUP_FAILED:" + str(plan.get("error", "")))
        if plan.get("epoch_id") != epoch or plan.get("market") != market or plan.get("date") != date: raise PermissionError("DAILY_BACKUP_WRONG_EPOCH_OR_SCOPE")
        allowed = (self.cache_dir / "artitrade_daily_v003").resolve(); z = pathlib.Path(plan["path"]).resolve()
        if z.parent != allowed or not z.is_file() or z.stat().st_size != int(plan["bytes"]): raise PermissionError("DAILY_BACKUP_INVALID_LOCAL_FILE")
        if not re.fullmatch(r"[0-9a-f]{64}", str(plan["sha256"])): raise RuntimeError("DAILY_BACKUP_HASH_INVALID")
        if should_stop(): raise RuntimeError("DAILY_ENGINE_UNSTABLE_STOP_UPLOAD")
        sp.put(**{f"stage_{market}": "COPYING"})
        meta = commit_local(market, date, epoch, z, plan["sha256"], plan["bytes"])
        try: z.unlink()                                                             # the committed copy is the archive; the staging ZIP is not needed again
        except OSError: pass
        sp.put(**{f"done_date_{market}": date, f"stage_{market}": "VERIFIED_LOCAL", f"sha256_{market}": meta["sha256"], f"saved_at_{market}": int(self.clock() * 1000)}); sp.remove(f"error_{market}")
        return {"ok": True, "due": True, "date": date, "sha256": meta["sha256"], "bytes": meta["bytes"]}
    # --- scheduleDailyBackupIfReady
    def schedule_if_ready(self, engine_started, anti_rollback_ready, manual_sell_outstanding=0, stop_flag=lambda: False, spawn=None):
        now = int(self.clock() * 1000)
        if (not engine_started or not anti_rollback_ready or manual_sell_outstanding > 0 or now - self.boot_ms < STABILIZE_MS or self.running.is_set()): return None
        for market, _ in SCHEDULE:
            if now - int(self.prefs.get(f"attempt_at_{market}", 0) or 0) < RETRY_MS: continue
            if self.running.is_set(): return None
            self.running.set(); self.prefs.put(**{f"attempt_at_{market}": now})            # reserve the attempt before the worker starts: no duplicate
            def work(m=market):
                try: self.run(m, stop_flag)
                except Exception as e:
                    add_fault(f"daily_backup_{m}", e); self.prefs.put(**{f"stage_{m}": "FAILED", f"error_{m}": f"{type(e).__name__}:{e}"[:300]})
                finally: self.running.clear()
            if spawn: spawn(work)
            else:
                t = threading.Thread(target=work, name=f"artitrade-daily-{market}-wal-safe", daemon=True); t.start()
            return market
        return None
    # --- status + verification
    def status_lines(self):
        out = []
        for key, title in SCHEDULE:
            last, state = self.prefs.get(f"done_date_{key}", ""), self.prefs.get(f"stage_{key}", "")
            out.append(f"{title}  {last or '저장본 미확인'}" + (f" · {state}" if state else ""))
        return out
    def verify_latest_in_quarantine(self, market):
        """DailyRecoveryV003.downloadAndVerify (local): copy to a private quarantine, full SHA-256, then the bundle's own per-member manifest check. NEVER touches the live ledger."""
        rec = latest(market)
        if not rec.get("exists"): raise RuntimeError("DAILY_RECOVERY_NO_COMMITTED_SNAPSHOT")
        epoch = guard.read_marker()["epoch_id"]
        if rec.get("epoch_id") != epoch: raise PermissionError("DAILY_RECOVERY_EPOCH_DIFFERENT")
        date, expected, size = rec["date"], str(rec["sha256"]).lower(), int(rec["bytes"]); src = _folder(market, date) / rec["file"]
        q = backup_root() / "_quarantine"; q.mkdir(parents=True, exist_ok=True); dest = q / f"RECOVERY_{market}_{date}_{expected[:12]}.zip"; part = q / (dest.name + ".partial"); h = hashlib.sha256(); n = 0
        try:
            with open(src, "rb") as a, open(part, "wb") as b:
                for chunk in iter(lambda: a.read(1 << 20), b""): b.write(chunk); h.update(chunk); n += len(chunk)
                b.flush(); os.fsync(b.fileno())
        except Exception:
            try: part.unlink()
            except OSError: pass
            raise
        if n != size or h.hexdigest() != expected:
            part.unlink(); raise PermissionError("DAILY_RECOVERY_ZIP_DIGEST_MISMATCH")
        try: val = json.loads(self.engine.validate_backup_json(str(part)))
        except Exception as e:
            part.unlink(); raise PermissionError("DAILY_RECOVERY_ZIP_SQLITE_OR_MEMBER_UNVERIFIABLE") from e
        if not val.get("ok") or val.get("market_scope") != market or val.get("epoch_id") != epoch or str(val.get("sha256", "")).lower() != expected:
            part.unlink(); raise PermissionError("DAILY_RECOVERY_SIGNED_MANIFEST_SCOPE_MISMATCH")
        if dest.exists(): dest.unlink()
        os.replace(part, dest)
        return {"ok": True, "status": "READ_ONLY_RECOVERY_ZIP_VERIFIED_NO_ACTIVE_RESTORE", "date": date, "epoch_id": epoch, "market": market, "bytes": size, "sha256": expected, "files": val.get("files"), "staged_private_path": str(dest)}
