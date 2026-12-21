"""Feeds the screens: a worker thread polls the engine (or a demo file) and emits plain dicts. The GUI thread never calls the engine."""
import json, os, threading, time, traceback, pathlib
from PySide6 import QtCore
from . import paths

def _cache_file() -> pathlib.Path: return paths.state_dir() / "last_ui_records.json"

class Hub(QtCore.QObject):
    boot = QtCore.Signal(str, str)       # ("fresh" | "blocked" | "ready", detail): start-up gate of the ledger guards
    boot_stage = QtCore.Signal(int, str) # (percent 0..100, korean stage text) during cold engine startup
    updated = QtCore.Signal(dict)        # {"records": hub_records_ui tree, "snapshot": engine snapshot, "at": ms, "demo": bool, "error": str, "cached": bool}
    def __init__(self, host=None, bridge=None, demo_file=None, records_every=45.0, snap_every=1.5):
        super().__init__(); self.host, self.bridge, self.demo_file = host, bridge, demo_file; self._stop = threading.Event(); self._t = None; self._gt = None
        self.records_every, self.snap_every = records_every, snap_every; self.last = {}; self._last_cache_save = 0.0
        self.overlays = []          # display-only post-processors fn(records, snapshot) (live price overlay); a failing one never stops the feed
    def load_display_cache(self) -> bool:
        """Load last saved read-only UI records for instant (<0.2s) cold-start display while live engine boots. Never used for orders or cash authority."""
        if self.demo_file or not self.host: return False
        try:
            f = _cache_file()
            if not f.is_file() or f.stat().st_size > 64 * 1024 * 1024: return False
            rec = json.loads(f.read_text(encoding="utf-8"))
            if not isinstance(rec, dict) or not rec: return False
            self.last = {"records": rec, "snapshot": {"started": False}, "at": int(time.time() * 1000), "demo": False, "error": "", "cached": True}
            return True
        except Exception:
            return False
    def _write_cache(self, rec):
        try:
            f = _cache_file(); f.parent.mkdir(parents=True, exist_ok=True); tmp = f.with_suffix(".tmp")
            tmp.write_text(json.dumps(rec, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
            os.replace(tmp, f)
        except Exception: pass
    def _save_display_cache_async(self, rec):
        if not isinstance(rec, dict) or not rec or self.demo_file: return
        now = time.monotonic()
        if now - self._last_cache_save < 60.0: return
        self._last_cache_save = now
        threading.Thread(target=self._write_cache, args=(rec,), name="ui-cache-save", daemon=True).start()
    def save_display_cache_now(self):
        d = self.last if isinstance(self.last, dict) else {}
        rec = d.get("records")
        if isinstance(rec, dict) and rec and not self.demo_file and not d.get("cached"):
            self._write_cache(rec)
    def start(self):
        if self._t is None or not self._t.is_alive():
            self._t = threading.Thread(target=self._loop, name="hub-poll", daemon=True); self._t.start()
        if not self.demo_file and (getattr(self, "_rt", None) is None or not self._rt.is_alive()):
            self._rt = threading.Thread(target=self._rec_loop, name="hub-records", daemon=True); self._rt.start()
        if self.host and not self.demo_file and (self._gt is None or not self._gt.is_alive()):
            self._gt = threading.Thread(target=self._guard_loop, name="ledger-guard", daemon=True); self._gt.start()
    def stop(self): self._stop.set()
    def refresh_now(self):
        self._force = True
        ev = getattr(self, "_rec_wake", None)
        if ev is not None: ev.set()
    def _guard_loop(self):
        """Periodic anti-rollback recheck on its own thread (every 600s) so 3.9GB SQLite scans on cloud drives (G:) do not stall live WS heartbeats."""
        from . import boot_verdict as BV
        misses = 0
        while not self._stop.wait(600.0):
            if self.bridge is not None and self.bridge.sell_outstanding > 0: continue
            t0 = time.monotonic()
            try: self.host.recheck()
            except Exception as e:
                ms = int((time.monotonic() - t0) * 1000)
                if BV.kind(e) == BV.TRANSPORT:        # 0.3.34: no answer in time is not a guard refusal; the engine enforces its own guard
                    misses += 1; BV.note("recheck_no_answer", {"ms": ms, "misses": misses, "error": BV.detail(e)})
                    if misses >= 2: self.boot.emit("stalled", BV.detail(e))
                    continue
                BV.note("recheck_blocked", {"ms": ms, "error": BV.detail(e)})
                self.boot.emit("blocked", BV.detail(e)); return   # the engine answered with a refusal and stopped itself
            ms = int((time.monotonic() - t0) * 1000); BV.note("recheck_ok", {"ms": ms})
            if misses: misses = 0; self.boot.emit("ready", "")
    def _rec_loop(self):
        """Dedicated background thread for heavy hub_records_ui reads so live snapshot & quotes never block."""
        self._rec_wake = threading.Event()
        rec_etag = ""; last_rec = 0.0
        while not self._stop.is_set():
            try:
                forced = bool(getattr(self, "_force", False))
                if forced or last_rec == 0.0 or (time.time() - last_rec >= self.records_every):
                    self._force = False
                    if self.bridge and hasattr(self.bridge, "hub_records_ui_if_changed"):
                        resp = self.bridge.hub_records_ui_if_changed(rec_etag, forced)
                        if isinstance(resp, dict) and not resp.get("unchanged") and isinstance(resp.get("records"), dict):
                            self._live_rec = resp["records"]; rec_etag = str(resp.get("etag") or "")
                            self._save_display_cache_async(self._live_rec)
                    elif self.bridge:
                        r = self.bridge.hub_records_ui()
                        if isinstance(r, dict) and r:
                            self._live_rec = r; self._save_display_cache_async(r)
                    elif self.host and getattr(self.host, "mod", None):
                        r = json.loads(self.host.mod.hub_records_ui())
                        if isinstance(r, dict) and r:
                            self._live_rec = r; self._save_display_cache_async(r)
                    last_rec = time.time()
            except Exception:
                traceback.print_exc()
            self._rec_wake.wait(min(5.0, max(1.0, self.records_every / 3.0)))
            self._rec_wake.clear()
    def _loop(self):
        rec = (self.last.get("records") or {}) if isinstance(self.last, dict) else {}
        self._live_rec = rec
        snap = {}; self._force = True
        while not self._stop.is_set():
            err = ""
            try:
                if self.demo_file:
                    rec = json.loads(pathlib.Path(self.demo_file).read_text(encoding="utf-8")); snap = rec.get("_snapshot", {})
                else:
                    snap = self.bridge.snapshot() if self.bridge else self.host.snapshot()
                    lr = getattr(self, "_live_rec", None)
                    if isinstance(lr, dict) and lr: rec = lr
            except Exception as e:
                err = f"{type(e).__name__}: {e}"; traceback.print_exc()
            price_rev = ""
            for fn in self.overlays:
                try:
                    fn(rec, snap)
                    lr_rev = getattr(fn, "last_revision", "")
                    if lr_rev: price_rev = str(lr_rev)
                except Exception: pass
            self.last = {"records": rec, "snapshot": snap, "price_rev": price_rev, "at": int(time.time() * 1000), "demo": bool(self.demo_file), "error": err, "cached": False}
            self.updated.emit(self.last); self._stop.wait(self.snap_every)
