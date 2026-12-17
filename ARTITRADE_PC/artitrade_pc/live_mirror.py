"""PC-only live local mirror (0.3.4): continuously writes errors and periodic WAL-safe ledger snapshots
to a user-chosen local folder (default: Desktop/ARTITRADE_LIVE) so the owner can share files directly
without pressing Export inside the app.

Safety invariants:
- Strictly read-only on the live ledger (uses android_ledger_backup.make_backup -> WAL-safe sqlite3.backup).
- Never modifies epoch witnesses, anti-rollback guards, or any trading state.
- Atomic replace (.tmp -> os.replace) with Windows lock retry; if the user has the zip open, skips cleanly.
- Secrets are redacted before writing error lines; android_ledger_backup excludes all credentials/tokens.
"""
from __future__ import annotations

import datetime as _dt
import hashlib
import json
import os
import pathlib
import threading
import time

from . import PC_HOST_VERSION, guard, paths, system_errors, system_faults

KST = _dt.timezone(_dt.timedelta(hours=9))
PREF = "artitrade_live_mirror_v034"
DEFAULT_INTERVAL_MIN = 15
ALLOWED_INTERVALS = (5, 15, 30, 60)
MAX_SEEN = 5000

README_TEXT = (
    "ARTITRADE PC 실시간 로컬 저장 폴더 (자동 생성)\n"
    "- errors_live.jsonl : 새 오류가 생길 때마다 실시간으로 추가 저장됩니다.\n"
    "- errors_latest.json : 최근 오류 요약입니다.\n"
    "- latest_ledger.zip : 실행 중인 원장을 안전하게(WAL-safe) 주기적으로 스냅샷한 최신 원장 파일입니다.\n"
    "프로그램 안에서 추출 버튼을 누르지 않고 이 폴더의 파일만 바로 전달하시면 됩니다.\n"
    "주의: API 키·비밀번호 등 민감한 정보는 포함되지 않습니다.\n"
)


def _now_kst(ts: float | None = None) -> str:
    return _dt.datetime.fromtimestamp(time.time() if ts is None else ts, KST).strftime("%Y-%m-%d %H:%M:%S KST")


def default_folder() -> pathlib.Path:
    if os.environ.get("ARTITRADE_PC_HOME"):
        return paths.data_root() / "live_share"
    if paths.has_custom_data_root():
        return paths.data_root() / "ARTITRADE_LIVE"
    desk = pathlib.Path.home() / "Desktop"
    if desk.is_dir():
        return desk / "ARTITRADE_LIVE"
    return paths.data_root() / "live_share"


def _sha256_file(path: pathlib.Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _atomic_write_text(path: pathlib.Path, text: str) -> bool:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    for i in range(6):
        try:
            os.replace(tmp, path)
            return True
        except PermissionError:
            time.sleep(0.05 * (i + 1))
    try:
        tmp.unlink()
    except OSError:
        pass
    return False


def _atomic_replace_file(src: pathlib.Path, dst: pathlib.Path) -> bool:
    dst.parent.mkdir(parents=True, exist_ok=True)
    for i in range(6):
        try:
            os.replace(src, dst)
            return True
        except PermissionError:
            time.sleep(0.1 * (i + 1))
    return False


def _error_digest(row: dict) -> str:
    canonical = json.dumps(row, sort_keys=True, ensure_ascii=False, default=str)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:24]


def _sanitize_row(row: dict) -> dict:
    raw = json.dumps(row, ensure_ascii=False, default=str)
    cleaned = system_faults.safe(raw, 4000)
    try:
        obj = json.loads(cleaned)
        if isinstance(obj, dict):
            return obj
    except ValueError:
        pass
    return {"raw": cleaned}


def _default_backup_fn(ledger_root: str, out_zip: str) -> str:
    import importlib
    lb = importlib.import_module("android_ledger_backup")
    return lb.make_backup(ledger_root, out_zip)


class LiveMirror:
    def __init__(self, backup_fn=None):
        self._backup_fn = backup_fn or _default_backup_fn
        self._prefs = guard.Prefs(PREF)
        self._io_lock = threading.RLock()
        self._snap_lock = threading.Lock()
        self._stop = threading.Event()
        self._wake = threading.Event()
        self._thread: threading.Thread | None = None
        self._seen_order: list[str] = []
        self._seen_set: set[str] = set()
        self._load_seen()
        self._error_total = len(self._seen_order)
        self._last_error_kst = ""
        self._last_snap_ts = 0.0
        self._last_snap_kst = ""
        self._last_snap_bytes = 0
        self._last_snap_sha = ""
        self._last_snap_ok: bool | None = None
        self._last_snap_err = ""

    def _seen_path(self) -> pathlib.Path:
        return paths.state_dir() / "live_mirror_seen.json"

    def _load_seen(self):
        try:
            data = json.loads(self._seen_path().read_text(encoding="utf-8"))
            if isinstance(data, list):
                self._seen_order = [str(x) for x in data[-MAX_SEEN:]]
                self._seen_set = set(self._seen_order)
        except (OSError, ValueError):
            self._seen_order = []
            self._seen_set = set()

    def _save_seen(self):
        try:
            _atomic_write_text(self._seen_path(), json.dumps(self._seen_order[-MAX_SEEN:], ensure_ascii=False))
        except OSError:
            pass

    def get_config(self) -> dict:
        enabled = self._prefs.get("enabled", True)
        if isinstance(enabled, str):
            enabled = enabled.lower() not in ("0", "false", "no", "off")
        folder = str(self._prefs.get("folder", "") or "").strip() or str(default_folder())
        try:
            iv = int(self._prefs.get("interval_min", DEFAULT_INTERVAL_MIN) or DEFAULT_INTERVAL_MIN)
        except (TypeError, ValueError):
            iv = DEFAULT_INTERVAL_MIN
        if iv not in ALLOWED_INTERVALS:
            iv = DEFAULT_INTERVAL_MIN
        return {"enabled": bool(enabled), "folder": folder, "interval_min": iv}

    def set_config(self, *, enabled=None, folder=None, interval_min=None) -> dict:
        updates = {}
        if enabled is not None:
            updates["enabled"] = bool(enabled)
        if folder is not None and str(folder).strip():
            updates["folder"] = str(pathlib.Path(str(folder).strip()))
        if interval_min is not None:
            iv = int(interval_min)
            if iv in ALLOWED_INTERVALS:
                updates["interval_min"] = iv
        if updates:
            self._prefs.put(**updates)
            self._wake.set()
        return self.get_config()

    def target_dir(self) -> pathlib.Path:
        return pathlib.Path(self.get_config()["folder"])

    def _ensure_readme(self, folder: pathlib.Path):
        p = folder / "README.txt"
        if not p.exists():
            try:
                _atomic_write_text(p, README_TEXT)
            except OSError:
                pass

    def _write_status_file(self, folder: pathlib.Path):
        try:
            _atomic_write_text(folder / "mirror_status.json", json.dumps(self.status(), ensure_ascii=False, indent=2))
        except OSError:
            pass

    def _row_market(self, row: dict, vals: dict) -> str:
        blob = (str(row.get("market") or "") + " " + str(row.get("source") or "") + " " + str(vals.get("stage") or "") + " " + str(vals.get("reason") or "")).lower()
        if any(k in blob for k in ("krw-", "upbit", "bybit", "coin", "swap", "panic", "업비트", "바이비트", "코인", "스와핑", "패닉")):
            return "coin"
        if any(k in blob for k in ("kiwoom", "stock", "gmo", "close", "nxt", "krx", "키움", "주식", "수급", "종가")):
            return "stock"
        return "all"

    def on_hub_data(self, records, snapshot):
        """Hub overlay callback (runs on hub-poll worker thread). Appends new all/coin/stock errors immediately as plain files (no ZIP)."""
        cfg = self.get_config()
        if not cfg["enabled"]:
            return
        try:
            rows_all = system_errors.market_errors(records or {}, snapshot or {}, "all", system_faults.faults().read())
            rows_coin = system_errors.market_errors(records or {}, snapshot or {}, "coin", system_faults.faults().read())
            rows_stock = system_errors.market_errors(records or {}, snapshot or {}, "stock", system_faults.faults().read())
        except Exception:
            return
        folder = pathlib.Path(cfg["folder"])
        new_entries = []
        new_coin = []
        new_stock = []
        with self._io_lock:
            for row in rows_all:
                d = _error_digest(row)
                if d in self._seen_set:
                    continue
                self._seen_set.add(d)
                self._seen_order.append(d)
                vals = system_errors.list_values(row)
                mkt = self._row_market(row, vals)
                entry = {
                    "recorded_kst": _now_kst(),
                    "version": PC_HOST_VERSION,
                    "market": mkt,
                    "stage": system_faults.safe(vals.get("stage", ""), 200),
                    "reason": system_faults.safe(vals.get("reason", ""), 600),
                    "when": vals.get("when", ""),
                    "status": vals.get("status", ""),
                    "raw": _sanitize_row(row),
                }
                new_entries.append(entry)
                if mkt == "coin": new_coin.append(entry)
                elif mkt == "stock": new_stock.append(entry)
            if len(self._seen_order) > MAX_SEEN:
                drop = self._seen_order[:-MAX_SEEN]
                self._seen_order = self._seen_order[-MAX_SEEN:]
                for x in drop:
                    self._seen_set.discard(x)
            if not new_entries and (folder / "errors_all_latest.json").is_file():
                return
            try:
                folder.mkdir(parents=True, exist_ok=True)
                self._ensure_readme(folder)
                for fname, entries in (("errors_live.jsonl", new_entries), ("errors_coin_live.jsonl", new_coin), ("errors_stock_live.jsonl", new_stock)):
                    if entries:
                        with (folder / fname).open("a", encoding="utf-8") as f:
                            for entry in entries:
                                f.write(json.dumps(entry, ensure_ascii=False) + "\n")
                            f.flush()
                if new_entries:
                    self._error_total += len(new_entries)
                    self._last_error_kst = _now_kst()
                    self._save_seen()
                now_k = _now_kst()
                def _latest_obj(rlist, scope):
                    return {"updated_kst": now_k, "version": PC_HOST_VERSION, "scope": scope, "count": len(rlist), "kpis": system_errors.kpis(rlist), "items": [_sanitize_row(r) for r in rlist[:200]]}
                all_obj = _latest_obj(rows_all, "all")
                _atomic_write_text(folder / "errors_latest.json", json.dumps(all_obj, ensure_ascii=False, indent=2))
                _atomic_write_text(folder / "errors_all_latest.json", json.dumps(all_obj, ensure_ascii=False, indent=2))
                _atomic_write_text(folder / "errors_coin_latest.json", json.dumps(_latest_obj(rows_coin, "coin"), ensure_ascii=False, indent=2))
                _atomic_write_text(folder / "errors_stock_latest.json", json.dumps(_latest_obj(rows_stock, "stock"), ensure_ascii=False, indent=2))
                self._write_status_file(folder)
            except OSError:
                pass

    def snapshot_now(self, reason: str = "manual") -> dict:
        """Create a WAL-safe verified ledger snapshot and atomically replace latest_ledger.zip."""
        if not self._snap_lock.acquire(blocking=False):
            return {"ok": False, "reason": "SNAPSHOT_ALREADY_RUNNING"}
        try:
            cfg = self.get_config()
            folder = pathlib.Path(cfg["folder"])
            ledger = paths.ledger_dir()
            if not ledger.is_dir():
                self._last_snap_ok = False
                self._last_snap_err = "NO_LEDGER_DIR"
                return {"ok": False, "reason": "NO_LEDGER_DIR"}
            folder.mkdir(parents=True, exist_ok=True)
            self._ensure_readme(folder)
            tmp_zip = folder / f".latest_ledger_{os.getpid()}_{int(time.time() * 1000)}.tmp.zip"
            try:
                self._backup_fn(str(ledger), str(tmp_zip))
                if not tmp_zip.is_file() or tmp_zip.stat().st_size == 0:
                    raise RuntimeError("EMPTY_BACKUP_ZIP")
                sha = _sha256_file(tmp_zip)
                size = tmp_zip.stat().st_size
                target = folder / "latest_ledger.zip"
                if not _atomic_replace_file(tmp_zip, target):
                    try:
                        tmp_zip.unlink()
                    except OSError:
                        pass
                    self._last_snap_ok = False
                    self._last_snap_err = "TARGET_LOCKED"
                    self._write_status_file(folder)
                    return {"ok": False, "reason": "TARGET_LOCKED"}
                _atomic_write_text(folder / "latest_ledger.zip.sha256", f"{sha}  latest_ledger.zip\n")
                self._last_snap_ts = time.time()
                self._last_snap_kst = _now_kst(self._last_snap_ts)
                self._last_snap_bytes = size
                self._last_snap_sha = sha
                self._last_snap_ok = True
                self._last_snap_err = ""
                self._write_status_file(folder)
                return {"ok": True, "path": str(target), "bytes": size, "sha256": sha, "reason": reason, "at_kst": self._last_snap_kst}
            except Exception as e:
                try:
                    if tmp_zip.exists():
                        tmp_zip.unlink()
                except OSError:
                    pass
                self._last_snap_ok = False
                self._last_snap_err = f"{type(e).__name__}: {str(e)[:180]}"
                self._write_status_file(folder)
                return {"ok": False, "reason": self._last_snap_err}
        finally:
            self._snap_lock.release()

    def start(self, initial_delay_sec: float = 60.0):
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._wake.clear()
        self._thread = threading.Thread(target=self._loop, args=(initial_delay_sec,), name="live-mirror", daemon=True)
        self._thread.start()

    def _ledger_bytes(self) -> int:
        try:
            root = paths.ledger_dir()
            if not root.is_dir(): return 0
            return sum(p.stat().st_size for p in root.rglob("*.sqlite3") if p.is_file())
        except OSError:
            return 0

    def _loop(self, initial_delay_sec: float):
        if initial_delay_sec > 0:
            self._stop.wait(initial_delay_sec)
        while not self._stop.is_set():
            cfg = self.get_config()
            if cfg["enabled"]:
                large = self._ledger_bytes() > 256 * 1024 * 1024
                interval = max(cfg["interval_min"] * 60.0, 6 * 3600.0 if large else 60.0)
                if not large and (self._last_snap_ts == 0.0 or (time.time() - self._last_snap_ts) >= interval):
                    self.snapshot_now("scheduled")
                elif large and self._last_snap_ts > 0.0 and (time.time() - self._last_snap_ts) >= interval:
                    self.snapshot_now("scheduled")
            self._wake.clear()
            wait_sec = max(10.0, min(60.0, self.get_config()["interval_min"] * 60.0))
            deadline = time.monotonic() + wait_sec
            while not self._stop.is_set() and not self._wake.is_set() and time.monotonic() < deadline:
                self._stop.wait(min(2.0, max(0.1, deadline - time.monotonic())))

    def stop(self, final_snapshot: bool = False):
        self._stop.set()
        self._wake.set()
        if final_snapshot and self.get_config()["enabled"] and (time.time() - self._last_snap_ts) >= 30.0:
            if self._ledger_bytes() <= 256 * 1024 * 1024:
                try:
                    self.snapshot_now("shutdown")
                except Exception:
                    pass

    def status(self) -> dict:
        cfg = self.get_config()
        return {
            "enabled": cfg["enabled"],
            "folder": cfg["folder"],
            "interval_min": cfg["interval_min"],
            "error_total": self._error_total,
            "last_error_kst": self._last_error_kst,
            "last_snapshot_kst": self._last_snap_kst,
            "last_snapshot_bytes": self._last_snap_bytes,
            "last_snapshot_sha256": self._last_snap_sha,
            "last_snapshot_ok": self._last_snap_ok,
            "last_snapshot_error": self._last_snap_err,
            "version": PC_HOST_VERSION,
        }
