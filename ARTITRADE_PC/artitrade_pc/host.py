"""Headless PAPER engine host. `python -m artitrade_pc.host [--seconds N]`. Live orders stay disarmed (R28): live flags are always False."""
import argparse, json, os, signal, sys, threading, time, pathlib
from . import paths, core, shims, guard, edition, PC_HOST_VERSION
class FreshStartRequired(Exception): """No committed PAPER epoch and no witness: a new install. The user chooses between the engine's mandatory first reset and importing a ledger."""

def _ensure_utf8():
    """Windows: open() without encoding uses cp949 (plan 3-1). Re-exec once in UTF-8 mode so engine files are read/written as UTF-8."""
    if not sys.flags.utf8_mode and os.environ.get("ARTITRADE_PC_NO_REEXEC") != "1":
        os.environ["ARTITRADE_PC_NO_REEXEC"] = "1"; os.execv(sys.executable, [sys.executable, "-X", "utf8", "-m", "artitrade_pc.host"] + sys.argv[1:])

class SingleInstance:
    """One host per data folder (plan 3-2 / 3-7): an OS file lock that dies with the process."""
    def __init__(self): self.fh = None
    def acquire(self, wait_sec: float = 0.0) -> bool:
        lf = paths.lock_file(); lf.parent.mkdir(parents=True, exist_ok=True)
        deadline = time.monotonic() + max(0.0, float(wait_sec or 0.0))
        while True:
            fh = open(lf, "a+")
            try:
                if sys.platform == "win32":
                    import msvcrt; fh.seek(0); msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)
                else:
                    import fcntl; fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
                try:
                    fh.seek(0); fh.truncate(); fh.write(str(os.getpid())); fh.flush()
                except OSError:
                    pass
                self.fh = fh
                return True
            except OSError:
                try: fh.close()
                except OSError: pass
                if time.monotonic() >= deadline: return False
                time.sleep(0.25)
    def holder_pid(self):
        try:
            txt = paths.lock_file().read_text(encoding="utf-8", errors="ignore").strip()
            pid = int(txt) if txt.isdigit() else None
            return pid if pid and pid != os.getpid() else None
        except OSError:
            return None
    def terminate_holder(self) -> bool:
        pid = self.holder_pid()
        if not pid: return False
        try:
            if sys.platform == "win32":
                import subprocess
                subprocess.run(["taskkill", "/PID", str(pid), "/F"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=5)
            else:
                os.kill(pid, signal.SIGTERM)
            return True
        except Exception:
            return False
    def release(self):
        if self.fh is not None:
            try:
                if sys.platform == "win32":
                    import msvcrt; self.fh.seek(0); msvcrt.locking(self.fh.fileno(), msvcrt.LK_UNLCK, 1)
                else:
                    import fcntl; fcntl.flock(self.fh, fcntl.LOCK_UN)
            except OSError: pass
            try: self.fh.close()
            except OSError: pass
            self.fh = None

class EngineHost:
    def __init__(self, secrets=None): self.mod = None; self.ops = None; self.started = False; self.secrets = secrets
    def start(self, on_stage=None) -> dict:
        def _st(p, t):
            if on_stage:
                try: on_stage(p, t)
                except Exception: pass
        _st(10, "1/4 단계: 엔진 코어 무결성 확인 중…")
        if edition.LIVE: os.environ["ARTITRADE_EDITION"] = "LIVE"      # the engine modules ask this too
        if edition.LIVE and not edition.LIVE_STOCK: os.environ["ARTITRADE_DISABLE_NEWS_RUNNER"] = "1"      # 뉴스매매 is a stock strategy: the paper program reads the directives
        shims.install()
        src = core.prepare_core()
        for p in (str(src), str(paths.engine_python_dir())): 
            if p not in sys.path: sys.path.insert(0, p)
        if edition.LIVE: os.environ["LOCALAPPDATA"] = str(paths.data_root() / "local")      # the engine process of 실전 sees no folder of the older programs of this PC
        import at_close_store; at_close_store.AtCloseStore._migrate_close_only = lambda self: None      # it filled a new ledger from CW_STOCK_V1_0 (2026-11); the guard then blocked that ledger for its old fills (owner 2027-01-02 19:20)
        from . import importer; importer.apply_pending()      # a recorded ledger import runs first, in a process that holds no ledger file open
        import importlib
        _st(28, "2/4 단계: 원장 보호장치(무결성) 확인 중…")
        self.mod = importlib.import_module("android_runtime_v078"); self.ops = importlib.import_module("android_operation_bridge")
        root = paths.ledger_dir(); root.mkdir(parents=True, exist_ok=True)
        if guard.mandatory_fresh_start_pending():
            if not edition.LIVE: raise FreshStartRequired("NEW_INSTALL_NO_COMMITTED_EPOCH")
            guard.fresh_start()      # 실전 always begins with a book of its own, nothing to ask (owner 2027-01-02); only when no trace of an earlier book exists, a lost one still blocks
        guard.verify()          # raises GuardBlocked when the ledger cannot be proven monotonic: no engine, no orders
        _st(62, "3/4 단계: 주식·코인 자동매매 엔진 기동 중…")
        if edition.LIVE:
            from . import live; live.prepare()
        k = self.secrets.get() if self.secrets else {}
        if edition.LIVE and not edition.LIVE_STOCK: k = dict(k, kiwoom_key="", kiwoom_secret="")      # no connection to Kiwoom at all: a second program on the same key would end the token of the paper one
        reply = json.loads(self.mod.start(str(root), k.get("kiwoom_key", ""), k.get("kiwoom_secret", ""), k.get("upbit_access", ""), k.get("upbit_secret", ""), False, False))   # live flags always off (R28)
        live = reply.get("live_enabled") or {}
        if not (reply.get("ok") and reply.get("started")) or live.get("stock", True) or live.get("coin", True):
            raise RuntimeError("engine refused startup / did not confirm disarmed: " + json.dumps(reply, ensure_ascii=False)[:300])
        self.started = True
        try: self.ops.apply_saved()
        except Exception as e: print("apply_saved failed:", type(e).__name__, e, file=sys.stderr)
        if edition.LIVE:                                       # 실전: the engine itself stays disarmed; its fills are made again on the real accounts (live/trader.py)
            from . import live; live.start(root, paths.data_root(), k)
        _st(86, "4/4 단계: 원장·전략별 화면 데이터 로딩 중…")
        return reply
    def snapshot(self) -> dict: return json.loads(self.mod.snapshot())
    def recheck(self):
        """Periodic re-proof (every 30 s on the phone). On failure: store the block, stop the engine, raise."""
        try: guard.verify(migrations=False)
        except Exception as e:
            guard.block(e); self.stop(); raise
    def stop(self):
        if edition.LIVE:
            from . import live; live.stop()
        if self.started: self.mod.stop(); self.started = False

def main(argv=None):
    _ensure_utf8()
    ap = argparse.ArgumentParser(); ap.add_argument("--seconds", type=float, default=0, help="stop after N seconds (0 = run until Ctrl-C)")
    ap.add_argument("--interval", type=float, default=30, help="snapshot log interval seconds"); ap.add_argument("--fresh-start", action="store_true", help="new install: run the engine's mandatory first PAPER reset"); a = ap.parse_args(argv)
    lock = SingleInstance()
    if not lock.acquire(): print("ARTITRADE host already running for", paths.data_root(), file=sys.stderr); return 2
    host = EngineHost(); stop = threading.Event()
    for s in (signal.SIGINT, signal.SIGTERM): signal.signal(s, lambda *_: stop.set())
    print(f"artitrade_pc {PC_HOST_VERSION} data={paths.data_root()} python={sys.version.split()[0]} utf8={sys.flags.utf8_mode}", flush=True)
    try: r = host.start()
    except FreshStartRequired:
        if not a.fresh_start: print("새 설치입니다: 원장을 가져오거나 --fresh-start 로 새 PAPER 원장을 시작하세요.", file=sys.stderr); return 3
        print("fresh start:", guard.fresh_start(), flush=True); r = host.start()
    print("started", json.dumps({k: r.get(k) for k in ("ok", "started", "live_enabled")}), flush=True)
    paths.logs_dir().mkdir(parents=True, exist_ok=True); log = paths.logs_dir() / "snapshots.jsonl"; t0 = time.time()
    try:
        while not stop.wait(a.interval if a.seconds == 0 else min(a.interval, max(0.5, a.seconds))):
            snap = host.snapshot()
            with open(log, "a", encoding="utf-8") as f: f.write(json.dumps({"t": int(time.time() * 1000), "snap": snap}, ensure_ascii=False) + "\n")
            if a.seconds and time.time() - t0 >= a.seconds: break
    finally:
        host.stop(); print("stopped", round(time.time() - t0, 1), "s", flush=True)
    return 0

if __name__ == "__main__": sys.exit(main())
