"""Feeds the screens: a worker thread polls the engine (or a demo file) and emits plain dicts. The GUI thread never calls the engine."""
import json, threading, time, traceback, pathlib
from PySide6 import QtCore

class Hub(QtCore.QObject):
    boot = QtCore.Signal(str, str)      # ("fresh" | "blocked" | "ready", detail): start-up gate of the ledger guards
    updated = QtCore.Signal(dict)       # {"records": hub_records_ui tree, "snapshot": engine snapshot, "at": ms, "demo": bool, "error": str}
    def __init__(self, host=None, bridge=None, demo_file=None, records_every=20.0, snap_every=3.0):
        super().__init__(); self.host, self.bridge, self.demo_file = host, bridge, demo_file; self._stop = threading.Event(); self._t = None
        self.records_every, self.snap_every = records_every, snap_every; self.last = {}
        self.overlays = []          # display-only post-processors fn(records, snapshot) (live price overlay); a failing one never stops the feed
    def start(self):
        self._t = threading.Thread(target=self._loop, name="hub-poll", daemon=True); self._t.start()
    def stop(self): self._stop.set()
    def refresh_now(self): self._force = True
    def _loop(self):
        rec, snap, last_rec, last_guard = {}, {}, 0.0, time.time(); self._force = True
        while not self._stop.is_set():
            err = ""
            if self.host and not self.demo_file and time.time() - last_guard >= 30 and (self.bridge is None or self.bridge.sell_outstanding == 0):
                last_guard = time.time()
                try: self.host.recheck()
                except Exception as e:
                    self.boot.emit("blocked", f"{type(e).__name__}: {e}"); return        # engine stopped, block stored; no trading input is left running
            try:
                if self.demo_file:
                    rec = json.loads(pathlib.Path(self.demo_file).read_text(encoding="utf-8")); snap = rec.get("_snapshot", {})
                else:
                    snap = self.bridge.snapshot() if self.bridge else self.host.snapshot()
                    if self._force or time.time() - last_rec >= self.records_every:
                        rec = self.bridge.hub_records_ui() if self.bridge else json.loads(self.host.mod.hub_records_ui()); last_rec = time.time(); self._force = False
            except Exception as e:
                err = f"{type(e).__name__}: {e}"; traceback.print_exc()
            for fn in self.overlays:
                try: fn(rec, snap)
                except Exception: pass
            self.last = {"records": rec, "snapshot": snap, "at": int(time.time() * 1000), "demo": bool(self.demo_file), "error": err}
            self.updated.emit(self.last); self._stop.wait(self.snap_every)
