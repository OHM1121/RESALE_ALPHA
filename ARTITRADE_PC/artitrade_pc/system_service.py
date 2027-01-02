"""What UnifiedTradingService / ProcessHealthV087 / NetworkEnvironmentV0330 / EngineHangPolicy did around the engine, for the PC:
heartbeat + monitor loop (network report, status text), frozen-engine supervisor (dump -> guarded restart), previous-abnormal-exit diagnosis, memory pressure faults,
auto-start at Windows login, sleep prevention. Windows / Qt calls are injectable so the logic is tested on Linux. No trading input, no order, no ledger write."""
import ctypes, json, os, subprocess, sys, threading, time
from . import paths, guard, edition
from .system_faults import faults, add_fault

# ------------------------------------------------------------------ EngineHangPolicy (pure; same constants and rules as the phone)
TICK_MS, CONTINUITY_MS, FRESH_MS = 10_000, 30_000, 14_000
DUMP_AFTER_STALE_MS, RESTART_AFTER_STALE_MS = 90_000, 900_000
ENGINE_MIN_UP_MS, MIN_RESTART_GAP_MS, MAX_RESTARTS_PER_HOUR = 300_000, 600_000, 3
NONE, DUMP, RESTART = "NONE", "DUMP", "RESTART"
_MIN = -(2 ** 62)

class HangState:
    def __init__(self): self.last_tick = self.engine_up_since = self.stale_since = _MIN; self.dumped = False
    def stale_for(self, now): return 0 if self.stale_since == _MIN else now - self.stale_since

def _clear(s): s.stale_since = _MIN; s.dumped = False
def restart_allowed(past_wall_ms, now_wall_ms):
    in_hour, latest = 0, None
    for t in past_wall_ms or []:
        if t > now_wall_ms: continue                              # clock moved back: ignore the entry
        if now_wall_ms - t < 3_600_000: in_hour += 1
        latest = t if latest is None or t > latest else latest
    if in_hour >= MAX_RESTARTS_PER_HOUR: return False
    return latest is None or now_wall_ms - latest >= MIN_RESTART_GAP_MS

def hang_step(s, now_ms, heartbeat_age_ms, engine_started, service_running, past_restarts, now_wall_ms):
    """EngineHangPolicy.step: NONE / DUMP / RESTART. `now_ms` is a monotonic clock, `heartbeat_age_ms` -1 when never written."""
    gap = 0 if s.last_tick == _MIN else now_ms - s.last_tick; s.last_tick = now_ms
    if not service_running or not engine_started:
        s.engine_up_since = _MIN; _clear(s); return NONE
    if s.engine_up_since == _MIN: s.engine_up_since = now_ms
    if gap > CONTINUITY_MS: _clear(s)                             # the process itself was suspended (sleep / hibernation)
    if now_ms - s.engine_up_since < ENGINE_MIN_UP_MS or heartbeat_age_ms < 0: _clear(s); return NONE
    if heartbeat_age_ms <= FRESH_MS: _clear(s); return NONE
    if s.stale_since == _MIN: s.stale_since = now_ms
    stale = now_ms - s.stale_since
    if stale >= RESTART_AFTER_STALE_MS and restart_allowed(past_restarts, now_wall_ms): _clear(s); s.engine_up_since = _MIN; return RESTART
    if stale >= DUMP_AFTER_STALE_MS and not s.dumped: s.dumped = True; return DUMP
    return NONE

# ------------------------------------------------------------------ health markers (artitrade_background_health_v1 / artitrade_engine_hang_v0310)
HEALTH = "artitrade_background_health_v1"; HANG = "artitrade_engine_hang_v0310"; NAVIGATION = "artitrade_ui_navigation_v1"
def health_prefs(): return guard.Prefs(HEALTH)
def write_heartbeat(now_ms=None, sleep_guard_on=False, running=True):
    health_prefs().put(last_heartbeat_ms=int(now_ms if now_ms is not None else time.time() * 1000), cpu_lock=bool(sleep_guard_on), wifi_lock=False, service_running=bool(running))
def heartbeat_age_ms(now_ms=None):
    last = int(health_prefs().get("last_heartbeat_ms", 0) or 0); return -1 if last <= 0 else max(0, int(now_ms if now_ms is not None else time.time() * 1000) - last)
def past_restarts():
    out = []
    for part in str(guard.Prefs(HANG).get("restarts", "")).split(","):
        try:
            if part.strip(): out.append(int(part.strip()))
        except ValueError: pass
    return out
def remember_restart(wall_ms):
    past = past_restarts()[-9:]; guard.Prefs(HANG).put(restarts=",".join(str(x) for x in past + [int(wall_ms)]))

# ------------------------------------------------------------------ hang supervisor + dump + restart
def collect_hang_dump(stale_ms, bridge=None):
    """collectHangDump: where the app threads are blocked (Python stacks of artitrade* / main threads) + the engine's own thread dump (8 s bound)."""
    lines = [f"heartbeat_stale_ms={stale_ms}"]
    try:
        import traceback; names = {t.ident: t.name for t in threading.enumerate()}
        for ident, frame in sys._current_frames().items():
            n = names.get(ident, "")
            if not (n.startswith("artitrade") or n in ("MainThread", "hub-poll", "engine-start") or n.startswith("system-")): continue
            st = traceback.extract_stack(frame)[-6:]; lines.append(f"PY {n} | " + " < ".join(f"{os.path.basename(f.filename)}.{f.name}:{f.lineno}" for f in reversed(st)))
    except Exception: pass
    out = ["py-dump-timeout"]
    def helper():
        try:
            m = bridge.host.mod if bridge is not None and bridge.host is not None else None
            out[0] = m.dump_threads_v0310() if m is not None else "no-strategy"
        except Exception as e: out[0] = f"py-dump-failed {type(e).__name__}"
    t = threading.Thread(target=helper, name="artitrade-v0310-pydump", daemon=True); t.start(); t.join(8.0)
    lines.append(str(out[0])); return "\n".join(lines)

def default_relauncher(delay_s=8):
    """Start a new copy of this program after a delay (the phone: AlarmManager + START_STICKY), then the caller ends this process."""
    args = [sys.executable] + ([] if getattr(sys, "frozen", False) else ["-X", "utf8", "-m", "artitrade_pc.app"]) + ["--relaunch-after", str(int(delay_s))]
    flags = (getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)) if sys.platform == "win32" else 0
    subprocess.Popen(args, close_fds=True, creationflags=flags)

class HangSupervisor:
    """engineSupervisorLoop: an independent thread that never takes the bridge lock; it only decides (EngineHangPolicy) and then dumps / restarts."""
    def __init__(self, bridge, engine_started, relauncher=default_relauncher, exit_fn=None, clock_mono=time.monotonic, clock_wall=time.time, tick_s=TICK_MS / 1000.0):
        self.bridge, self.engine_started, self.relauncher = bridge, engine_started, relauncher; self.exit_fn = exit_fn or (lambda code: os._exit(code))
        self.mono, self.wall, self.tick_s = clock_mono, clock_wall, tick_s; self.state = HangState(); self._stop = threading.Event(); self.running = True; self.actions = []
    def step_once(self):
        now_wall = int(self.wall() * 1000); act = hang_step(self.state, int(self.mono() * 1000), heartbeat_age_ms(now_wall), bool(self.engine_started()), self.running, past_restarts(), now_wall)
        age = heartbeat_age_ms(now_wall)
        if act == DUMP: self.record("engine_hang_dump_v0310", age)
        elif act == RESTART: self.record("engine_hang_restart_v0310", age); self.restart_process(now_wall)
        if act != NONE: self.actions.append(act)
        return act
    def record(self, stage, age_ms):
        body = collect_hang_dump(age_ms, self.bridge)
        add_fault(stage, message=f"ENGINE_HANG_STALE_SECONDS={age_ms // 1000}" + (" process_restart" if "restart" in stage else " dump_only"), type_="HangReport", stack=body)
    def restart_process(self, wall_ms):
        """restartProcessAfterHang. The ledger is SQLite transactions and the guards re-prove it at the next start; a new copy is started after 8 s."""
        try: remember_restart(wall_ms)
        except Exception: pass
        try: guard.Prefs("artitrade_runtime_faults").put(hang_flush_at=wall_ms)
        except Exception: pass
        try: self.relauncher(8)
        except Exception as e: add_fault("engine_hang_relaunch_failed", e)
        self.exit_fn(3)
    def start(self):
        def loop():
            while not self._stop.wait(self.tick_s):
                try: self.step_once()
                except Exception as e: add_fault("engine_supervisor_v0310", e)
        threading.Thread(target=loop, name="artitrade-v0310-engine-supervisor", daemon=True).start()
    def stop(self): self._stop.set()

def pending_recovery_notice(now_ms=None):
    """notifyRecoveredAfterHang: (title, text) once for a hang restart of the last 30 minutes, else None."""
    past = past_restarts()
    if not past: return None
    last = past[-1]; sp = guard.Prefs(HANG); now_ms = int(now_ms if now_ms is not None else time.time() * 1000)
    if last <= int(sp.get("recover_notified", 0) or 0) or now_ms - last > 30 * 60 * 1000: return None
    sp.put(recover_notified=last); return "ARTITRADE 엔진이 멈춰 다시 시작했습니다", "엔진은 정상 재시작됨 · 눌러서 화면 열기"

# ------------------------------------------------------------------ ProcessHealthV087
PH = "artitrade_process_health_v087"
def memory_info():
    """(process_rss_kb, device_total_mb, device_available_mb) - Windows via psapi/kernel32, Linux via /proc; (0,0,0) when unknown."""
    try:
        if sys.platform == "win32":
            class PMC(ctypes.Structure): _fields_ = [("cb", ctypes.c_uint32), ("PageFaultCount", ctypes.c_uint32), ("PeakWorkingSetSize", ctypes.c_size_t), ("WorkingSetSize", ctypes.c_size_t), ("QuotaPeakPagedPoolUsage", ctypes.c_size_t), ("QuotaPagedPoolUsage", ctypes.c_size_t), ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t), ("QuotaNonPagedPoolUsage", ctypes.c_size_t), ("PagefileUsage", ctypes.c_size_t), ("PeakPagefileUsage", ctypes.c_size_t)]
            class MS(ctypes.Structure): _fields_ = [("dwLength", ctypes.c_uint32), ("dwMemoryLoad", ctypes.c_uint32), ("ullTotalPhys", ctypes.c_uint64), ("ullAvailPhys", ctypes.c_uint64), ("ullTotalPageFile", ctypes.c_uint64), ("ullAvailPageFile", ctypes.c_uint64), ("ullTotalVirtual", ctypes.c_uint64), ("ullAvailVirtual", ctypes.c_uint64), ("ullAvailExtendedVirtual", ctypes.c_uint64)]
            pmc = PMC(); pmc.cb = ctypes.sizeof(PMC); k32 = ctypes.windll.kernel32; ps = ctypes.windll.psapi
            k32.GetCurrentProcess.restype = ctypes.c_void_p; ps.GetProcessMemoryInfo.argtypes = [ctypes.c_void_p, ctypes.POINTER(PMC), ctypes.c_uint32]
            ps.GetProcessMemoryInfo(k32.GetCurrentProcess(), ctypes.byref(pmc), pmc.cb); ms = MS(); ms.dwLength = ctypes.sizeof(MS); k32.GlobalMemoryStatusEx(ctypes.byref(ms))
            return pmc.WorkingSetSize // 1024, ms.ullTotalPhys // (1024 * 1024), ms.ullAvailPhys // (1024 * 1024)
        rss = total = avail = 0
        for line in open("/proc/self/status", encoding="utf-8"):
            if line.startswith("VmRSS:"): rss = int(line.split()[1])
        for line in open("/proc/meminfo", encoding="utf-8"):
            if line.startswith("MemTotal:"): total = int(line.split()[1]) // 1024
            if line.startswith("MemAvailable:"): avail = int(line.split()[1]) // 1024
        return rss, total, avail
    except Exception: return 0, 0, 0

class ProcessHealth:
    """install(): hooks for uncaught errors (UNCAUGHT_PY_<thread>), a run marker so the NEXT start can say that the previous process ended abnormally
    (the phone read ApplicationExitInfo; Windows gives no exit history, so an unclean marker is the evidence), memory samples and MEMORY_PRESSURE faults (>= 10 min apart)."""
    def __init__(self, mem=memory_info, clock=time.time, pid=None): self.mem, self.clock, self.pid = mem, clock, pid or os.getpid(); self.prefs = guard.Prefs(PH); self._last_sample = 0.0; self.previous_unclean = None
    def install(self):
        def hook(args):
            try: add_fault("UNCAUGHT_PY_" + (args.thread.name if args.thread else "?"), args.exc_value); self.sample("uncaught", force=True)
            except Exception: pass
        threading.excepthook = hook; prev = sys.excepthook
        def exc(t, v, tb):
            try: add_fault("UNCAUGHT_PY_main", v)
            except Exception: pass
            prev(t, v, tb)
        sys.excepthook = exc; self.record_previous_exit(); self.sample("startup", force=True)
        self.prefs.put(run_state="RUNNING", run_pid=self.pid, run_started_ms=int(self.clock() * 1000))
    def record_previous_exit(self):
        p = self.prefs
        if p.get("run_state", "") == "RUNNING":                                  # the last process never reached mark_clean_exit
            prior = str(p.get("last_memory_sample", ""))
            msg = f"previous process ended without a clean shutdown (pid={p.get('run_pid', '?')} started_ms={p.get('run_started_ms', '?')}) prior_health={prior[:550]}"
            add_fault("SYSTEM_PROCESS_EXIT_PREVIOUS_UNCLEAN", message=msg, type_="IllegalStateException", stack=""); self.previous_unclean = msg
            p.put(last_checked_exit_ms=int(self.clock() * 1000))
    def mark_clean_exit(self): self.prefs.put(run_state="CLEAN_EXIT", clean_exit_ms=int(self.clock() * 1000))
    def sample(self, stage, force=False):
        now = self.clock()
        if not force and now - self._last_sample < 45.0: return None
        self._last_sample = now
        try:
            rss, total, avail = self.mem(); low = bool(total and (avail < 512 or avail * 100 < total * 8))                  # device memory low: < 512 MB or < 8 % free
            s = {"at_ms": int(now * 1000), "stage": stage, "process_rss_kb": rss, "device_total_mb": total, "device_available_mb": avail, "device_memory_low": low, "threads_estimate": threading.active_count()}
            self.prefs.put(last_memory_sample=json.dumps(s, ensure_ascii=False))
            if low or rss > 3 * 1024 * 1024:                                                                                  # or the program itself holds > 3 GB
                if now * 1000 - int(self.prefs.get("last_memory_warning_ms", 0) or 0) > 600_000:
                    self.prefs.put(last_memory_warning_ms=int(now * 1000)); add_fault("MEMORY_PRESSURE_" + stage, message=json.dumps(s, ensure_ascii=False), type_="IllegalStateException", stack="")
            return s
        except Exception: return None

# ------------------------------------------------------------------ NetworkEnvironmentV0330 + validated internet (set_network_v092)
class NetInfo:
    """Provider of the local network facts (never a request, never an address / SSID). Real implementation uses Qt's QNetworkInformation when a backend exists."""
    def power(self):
        if sys.platform == "win32":
            try:
                class SPS(ctypes.Structure): _fields_ = [("ACLineStatus", ctypes.c_ubyte), ("BatteryFlag", ctypes.c_ubyte), ("BatteryLifePercent", ctypes.c_ubyte), ("SystemStatusFlag", ctypes.c_ubyte), ("BatteryLifeTime", ctypes.c_uint32), ("BatteryFullLifeTime", ctypes.c_uint32)]
                s = SPS(); ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(s)); return "ac" if s.ACLineStatus == 1 else "battery"
            except Exception: return "unknown"
        return "unknown"
    def _qni(self):
        try:
            from PySide6 import QtNetwork
            Q = QtNetwork.QNetworkInformation
            return Q.instance() or (Q.instance() if Q.loadDefaultBackend() else None)
        except Exception: return None
    def reachability(self):
        """'online' | 'disconnected' | 'unknown' (a local-only link counts as no validated internet)."""
        try:
            from PySide6 import QtNetwork
            i = self._qni()
            if i is None: return "unknown"
            R = QtNetwork.QNetworkInformation.Reachability; r = i.reachability()
            return "online" if r in (R.Online, R.Site) else "disconnected" if r in (R.Disconnected, R.Local) else "unknown"
        except Exception: return "unknown"
    def transport(self):
        try:
            from PySide6 import QtNetwork
            i = self._qni()
            if i is not None:
                T = QtNetwork.QNetworkInformation.TransportMedium; m = i.transportMedium()
                return {T.Ethernet: "ethernet", T.WiFi: "wifi", T.Cellular: "cellular", T.Bluetooth: "bluetooth"}.get(m, "other" if m != T.Unknown else "unknown")
        except Exception: pass
        return "unknown"
    def metered(self):
        try:
            i = self._qni(); return None if i is None else bool(i.isMetered())
        except Exception: return None

def describe_network(info=None):
    """NetworkEnvironmentV0330.describe: one compact line, written to the error history only when it changes."""
    info = info or NetInfo(); reach = info.reachability(); m = info.metered()
    return f"power={info.power()} net={'NONE' if reach == 'disconnected' else info.transport()} validated={1 if reach == 'online' else 0 if reach == 'disconnected' else '?'} metered={'?' if m is None else int(m)}"
def validated_internet(info=None):
    """validatedInternetV092: True / False, or None when the platform cannot tell (then nothing is reported)."""
    r = (info or NetInfo()).reachability(); return True if r == "online" else False if r == "disconnected" else None

# ------------------------------------------------------------------ monitor loop (heartbeat, network report, status text, daily backup trigger)
NOTIFICATION_REFRESH_MS = 60_000
def status_text(snapshot):
    """The foreground notification line: '주식 LIVE · 코인 — · 실주문 --' (LIVE = the feed is connected; the last two letters are the live-order flags)."""
    s = snapshot or {}; st, co = s.get("stock") or {}, s.get("coin") or {}; en = s.get("live_enabled") or {}
    return f"주식 {'LIVE' if st.get('connected') else '—'} · 코인 {'LIVE' if co.get('connected') else '—'} · 실주문 {'S' if en.get('stock') else '-'}{'C' if en.get('coin') else '-'}"

class Monitor:
    """monitorLoop (2.5 s): heartbeat first (a blocked engine call stops the next heartbeat -> the supervisor sees it), network report, snapshot, status text, backups.
    The PC can never arm live orders: an armed flag in a snapshot is switched off again and written to the fault log."""
    def __init__(self, bridge, engine_started, on_status=lambda text: None, backup=None, health=None, net=None, sleep_guard_on=lambda: False, clock=time.time, interval=2.5, manual_sell=lambda: 0, anti_rollback_ready=lambda: True):
        self.bridge, self.engine_started, self.on_status, self.backup, self.health, self.net = bridge, engine_started, on_status, backup, health, net or NetInfo()
        self.sleep_guard_on, self.clock, self.interval, self.manual_sell, self.anti_ready = sleep_guard_on, clock, interval, manual_sell, anti_rollback_ready
        self._stop = threading.Event(); self._env = ""; self._env_at = 0.0; self.last_text = ""; self._text_at = 0.0; self.last_snapshot = {}
    def turn(self):
        now = self.clock(); write_heartbeat(int(now * 1000), self.sleep_guard_on())
        if self.manual_sell() > 0:
            if self.health: self.health.sample("manual_sell_priority")
            return
        v = validated_internet(self.net); self.record_env_if_changed(now)
        if v is not None:
            guard.Prefs("artitrade_recovery_network_v092").put(validated_internet=bool(v), observed_at=int(now * 1000))
            try: self.bridge._call("set_network_v092", bool(v))
            except Exception as e: add_fault("v092_network_status", e)
        snap = self.bridge.snapshot(); self.last_snapshot = snap if isinstance(snap, dict) else {}
        for m, armed in ((self.last_snapshot.get("live_enabled") or {}).items()):
            if armed:
                add_fault("PC_LIVE_ORDER_FLAG_FORCED_OFF", message=f"{m} live flag was on in a snapshot; forced off (the PC build is PAPER only)", type_="SecurityException", stack="")
                try: self.bridge.set_live(m, False)
                except Exception: pass
        text = status_text(self.last_snapshot)
        if text != self.last_text or (now - self._text_at) * 1000 >= NOTIFICATION_REFRESH_MS: self.last_text, self._text_at = text, now; self.on_status(text)
        if self.backup is not None:
            try: self.backup.schedule_if_ready(bool(self.engine_started()), bool(self.anti_ready()), self.manual_sell(), stop_flag=self._stop.is_set)
            except Exception as e: add_fault("daily_backup_schedule", e)
        if self.health: self.health.sample("service_heartbeat")
    def record_env_if_changed(self, now):
        try:
            if now - self._env_at < 60.0: return
            env = describe_network(self.net)
            if env == self._env: return
            self._env, self._env_at = env, now; guard.Prefs("artitrade_network_env_v0330").put(environment=env, observed_at=int(now * 1000))
            add_fault("network_environment_v0330", message="NETWORK_ENVIRONMENT " + env, type_="IllegalStateException", stack=env)
        except Exception: pass
    def start(self):
        def loop():
            while not self._stop.is_set():
                try:
                    if self.engine_started(): self.turn()
                except Exception as e: add_fault("strategy_monitor", e)
                if self._stop.wait(self.interval): break
        threading.Thread(target=loop, name="artitrade-system-monitor", daemon=True).start()
    def stop(self): self._stop.set()

# ------------------------------------------------------------------ settings, auto-start, sleep guard
SETTINGS = "artitrade_pc_system_v1"
def settings():
    p = guard.Prefs(SETTINGS); return {"autostart": bool(p.get("autostart", False)), "prevent_sleep": bool(p.get("prevent_sleep", True)), "close_to_tray": bool(p.get("close_to_tray", False))}
def set_setting(key, value):
    if key in ("autostart", "prevent_sleep", "close_to_tray"): guard.Prefs(SETTINGS).put(**{key: bool(value)})

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"; RUN_NAME = edition.FOLDER
def autostart_command():
    exe = sys.executable
    return f'"{exe}" --tray' if getattr(sys, "frozen", False) else f'"{exe}" -X utf8 -m artitrade_pc.app --tray'
class AutoStart:
    """HKCU Run key (no admin). The registry module is injectable."""
    def __init__(self, winreg=None):
        self.winreg = winreg
        if self.winreg is None and sys.platform == "win32":
            import winreg as w; self.winreg = w
    @property
    def available(self): return self.winreg is not None
    def is_enabled(self):
        if not self.available: return False
        try:
            with self.winreg.OpenKey(self.winreg.HKEY_CURRENT_USER, RUN_KEY, 0, self.winreg.KEY_READ) as k: return bool(self.winreg.QueryValueEx(k, RUN_NAME)[0])
        except OSError: return False
    def set(self, on):
        if not self.available: return False
        w = self.winreg
        with w.CreateKey(w.HKEY_CURRENT_USER, RUN_KEY) as k:
            if on: w.SetValueEx(k, RUN_NAME, 0, w.REG_SZ, autostart_command())
            else:
                try: w.DeleteValue(k, RUN_NAME)
                except OSError: pass
        return True

ES_CONTINUOUS, ES_SYSTEM_REQUIRED = 0x80000000, 0x00000001
class SleepGuard:
    """SetThreadExecutionState: the PC must not go to sleep while the engine runs (a sleeping PC leaves a hole in the ledger timeline). Per-thread: call from the GUI thread."""
    def __init__(self, backend=None):
        self.backend = backend if backend is not None else (ctypes.windll.kernel32.SetThreadExecutionState if sys.platform == "win32" else None); self.active = False
    def enable(self):
        if self.backend is None: return False
        self.backend(ES_CONTINUOUS | ES_SYSTEM_REQUIRED); self.active = True; return True
    def disable(self):
        if self.backend is None: return False
        self.backend(ES_CONTINUOUS); self.active = False; return True
