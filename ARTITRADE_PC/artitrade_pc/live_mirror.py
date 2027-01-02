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
import shutil
import threading
import time

from . import PC_HOST_VERSION, edition, guard, paths, system_errors, system_faults

KST = _dt.timezone(_dt.timedelta(hours=9))
PREF = "artitrade_live_mirror_v034"
DEFAULT_INTERVAL_MIN = 15
ALLOWED_INTERVALS = (5, 15, 30, 60)
MAX_SEEN = 5000

README_TEXT = (
    "ARTITRADE PC 실시간 구글 드라이브 저장 폴더 (자동 생성)\n"
    "- ledger_live.json : 전 전략 최신 원장(보유·대기·체결·지갑)이 변경될 때마다 실시간 자동 반영됩니다.\n"
    "- ledger_summary.json : 전략별 손익·지갑·보유 요약 파일입니다.\n"
    "- errors_live.jsonl / errors_coin_live.jsonl / errors_stock_live.jsonl : 새 오류 실시간 누적 기록입니다.\n"
    "- errors_all_latest.json / errors_coin_latest.json / errors_stock_latest.json : 최근 오류 요약입니다.\n"
    "- latest_ledger.zip : 수동 '지금 갱신' 시 생성되는 원본 SQLite 백업입니다.\n"
    "주의: API 키·비밀번호 등 민감한 정보는 포함되지 않습니다.\n"
)

LIVE_README = (
    "ARTITRADE 실매매(실제 돈) 원장 폴더 - 모의 원장은 옆의 '원장 라이브' 폴더입니다. 두 폴더는 서로 섞이지 않습니다.\n"
    "- 실매매_주문기록.sqlite3 : 실제로 낸 주문과 산 종목의 기록입니다.\n"
    "- 실매매_ledger_live.json : 보유·대기·체결·지갑 최신 내용입니다.\n"
    "- 실매매_latest_ledger.zip : 원장 전체 백업입니다(6시간마다, 원장이 256MB를 넘으면 하루 한 번).\n"
    "주의: API 키·비밀번호는 포함되지 않습니다.\n"
)


def _now_kst(ts: float | None = None) -> str:
    return _dt.datetime.fromtimestamp(time.time() if ts is None else ts, KST).strftime("%Y-%m-%d %H:%M:%S KST")


LIVE_FOLDER, LIVE_MARK = "실매매 원장", "실매매_"      # owner 2027-01-02: the real ledger is kept on the same Google Drive as the paper one ("원장 라이브"), under names nobody can mix up
_drive = {"at": -1e9, "dir": None}


def google_drive():
    """The "내 드라이브" folder of Google Drive for desktop, or None while it is not there (asked again a minute later)."""
    if _drive["dir"] is None and time.monotonic() - _drive["at"] > 60:
        _drive["at"] = time.monotonic()
        for c in "GHIJKLMNOPQRSTUVWXYZEFD":
            for n in ("내 드라이브", "My Drive"):
                d = pathlib.Path(f"{c}:/{n}")
                try:
                    if _drive["dir"] is None and d.is_dir(): _drive["dir"] = d
                except OSError: pass
    return _drive["dir"]


def default_folder() -> pathlib.Path:
    if os.environ.get("ARTITRADE_PC_HOME"): return paths.data_root() / "live_share"
    if edition.LIVE: return google_drive() / LIVE_FOLDER if google_drive() else paths.data_root() / "live_share"      # 실전 never writes into the paper program's shared folder
    if paths.has_custom_data_root():
        return paths.data_root() / "ARTITRADE_LIVE"
    desk = pathlib.Path.home() / "Desktop"
    if desk.is_dir():
        return desk / "ARTITRADE_LIVE"
    return paths.data_root() / "live_share"


def _name(n): return LIVE_MARK + n if edition.LIVE else n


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


def _news_summary(records):
    """stock/news block of ledger_summary.json (GEM news v2 P1-1): holdings with their exit plan and every fill with its exact reason code. None = no news ledger yet."""
    led = (((records.get("stock") or {}).get("news") or {}).get("ledger")) if isinstance(records.get("stock"), dict) else None
    if not isinstance(led, dict):
        return None
    pos_keys = ("code", "name", "news_tier", "qty", "avg_entry_price", "tp1_price", "stop_loss_price", "tp1_reached", "scenarios", "pending_exit", "mark", "unrealized_pnl", "opened_at", "directive_id")
    rows = led.get("executions") or []
    return {
        "title": "뉴스매매",
        "realized_pnl": led.get("realized_pnl"),
        "unrealized_pnl": led.get("unrealized_pnl"),
        "total_pnl": led.get("total_pnl"),
        "held": len(led.get("positions") or []),
        "pending": len(led.get("pending") or []),
        "positions": [{k: p.get(k) for k in pos_keys} for p in led.get("positions") or []],
        "executions": [{"at": e.get("filled_at"), "side": e.get("side"), "code": e.get("code"), "name": e.get("name"), "qty": e.get("qty"), "price": e.get("price"),
                        "reason": e.get("reason"), "net_profit": e.get("net_profit"), "position_id": e.get("position_id"), "basis": e.get("basis")} for e in rows[-200:]],
        "position_updates": led.get("position_updates") or [],
        "diagnostic": led.get("load_diagnostic"),
    }


def _gmo_scan_summary(records):
    """0.3.44: why the scanned supply-demand stocks were refused (counts per step) for ledger_summary.json. None = the engine sent no counts."""
    try:
        led = records["stock"]["at"]["ledger"]["gmo"]
        scan = led.get("scan_summary")
    except (KeyError, TypeError, AttributeError):
        return None
    return dict(scan, last_scan=led.get("last_scan")) if isinstance(scan, dict) and scan else None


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
        self._last_ledger_mono = 0.0
        self._last_ledger_hash = ""
        self._last_ledger_kst = ""
        self._last_ledger_bytes = 0
        self._last_snap_ts = 0.0
        self._last_snap_kst = ""
        self._last_snap_bytes = 0
        self._last_snap_sha = ""
        self._last_snap_ok: bool | None = None
        self._last_snap_err = ""
        self._orders_at = None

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
        p = folder / _name("README.txt")
        if not p.exists():
            try:
                _atomic_write_text(p, LIVE_README if edition.LIVE else README_TEXT)
            except OSError:
                pass

    def _write_status_file(self, folder: pathlib.Path):
        try:
            _atomic_write_text(folder / _name("mirror_status.json"), json.dumps(self.status(), ensure_ascii=False, indent=2))
        except OSError:
            pass

    def _row_market(self, row: dict, vals: dict) -> str:
        blob = (str(row.get("market") or "") + " " + str(row.get("source") or "") + " " + str(vals.get("stage") or "") + " " + str(vals.get("reason") or "")).lower()
        if any(k in blob for k in ("krw-", "upbit", "bybit", "coin", "swap", "panic", "unified", "통합전략", "유니파이드", "업비트", "바이비트", "코인", "스와핑", "패닉")):
            return "coin"
        if any(k in blob for k in ("kiwoom", "stock", "gmo", "close", "nxt", "krx", "키움", "주식", "수급", "종가")):
            return "stock"
        return "all"

    def on_hub_data(self, records, snapshot):
        """Hub overlay callback (runs on hub-poll worker thread). Appends new all/coin/stock errors immediately as plain files (no ZIP)."""
        cfg = self.get_config()
        if not cfg["enabled"]:
            return
        # 0.3.43: the scan below walks the whole record tree (3.7 MB) and holds the interpreter while the screen wants to paint; the same input is scanned once per 10 s
        seen = (id(records), str((snapshot or {}).get("errors")), str(cfg["folder"]))
        now_m = time.monotonic()
        if seen == getattr(self, "_scan_seen", None) and now_m - getattr(self, "_scan_at", 0.0) < 10.0:
            return
        self._scan_seen, self._scan_at = seen, now_m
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
            if not new_entries and (folder / _name("errors_all_latest.json")).is_file():
                self._write_gem_error_summary(folder, rows_all, rows_coin, rows_stock)
                self._sync_live_ledger(folder, records, snapshot)
                return
            try:
                folder.mkdir(parents=True, exist_ok=True)
                self._ensure_readme(folder)
                for fname, entries in (("errors_live.jsonl", new_entries), ("errors_coin_live.jsonl", new_coin), ("errors_stock_live.jsonl", new_stock)):
                    if entries:
                        with (folder / _name(fname)).open("a", encoding="utf-8") as f:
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
                _atomic_write_text(folder / _name("errors_latest.json"), json.dumps(all_obj, ensure_ascii=False, indent=2))
                _atomic_write_text(folder / _name("errors_all_latest.json"), json.dumps(all_obj, ensure_ascii=False, indent=2))
                _atomic_write_text(folder / _name("errors_coin_latest.json"), json.dumps(_latest_obj(rows_coin, "coin"), ensure_ascii=False, indent=2))
                _atomic_write_text(folder / _name("errors_stock_latest.json"), json.dumps(_latest_obj(rows_stock, "stock"), ensure_ascii=False, indent=2))
                self._write_gem_error_summary(folder, rows_all, rows_coin, rows_stock, force=True)
                self._sync_live_ledger(folder, records, snapshot)
                self._write_status_file(folder)
            except OSError:
                pass

    def _write_gem_error_summary(self, folder: pathlib.Path, rows_all, rows_coin, rows_stock, force: bool = False):
        """v2.7: plain-text error summary (errors_summary_for_gem.txt) overwritten every 5 min for Gemini scheduled-task readability."""
        now_m = time.monotonic()
        last_m = getattr(self, "_last_gem_txt_mono", 0.0)
        dst = folder / _name("errors_summary_for_gem.txt")
        if not force and last_m > 0.0 and (now_m - last_m) < 300.0 and dst.is_file():
            return
        try:
            import re as _re
            now_dt = _dt.datetime.now(KST)
            cutoff = now_dt - _dt.timedelta(hours=3)
            ka, ks, kc = system_errors.kpis(rows_all), system_errors.kpis(rows_stock), system_errors.kpis(rows_coin)
            tot_all = int(ka.get("all", len(rows_all)))
            tot_st = int(ks.get("all", len(rows_stock)))
            tot_co = int(kc.get("all", len(rows_coin)))
            lines = [
                "=== ARTITRADE LIVE ERROR SUMMARY FOR GEM (v2.7) ===",
                f"갱신 시각(KST): {now_dt.strftime('%Y-%m-%d %H:%M:%S KST')}",
                f"시스템 버전: ARTITRADE PC v{PC_HOST_VERSION}",
                f"KPI 누적(전체 스코프): {tot_all}건 (주식 {tot_st}건 + 코인 {tot_co}건 = 합계 {tot_st + tot_co}건 | 최근 스냅샷 표본: 전체 {len(rows_all)}건 / 주식 {len(rows_stock)}건 / 코인 {len(rows_coin)}건)",
                f"KPI 주식 세부: {tot_st}건 (인증 {ks.get('auth', 0)} / 시세 {ks.get('feed', 0)} / 주문 {ks.get('order', 0)})",
                f"KPI 코인 세부: {tot_co}건 (인증 {kc.get('auth', 0)} / 시세 {kc.get('feed', 0)} / 주문 {kc.get('order', 0)})",
                "",
                "[1] 최근 3시간 내 오류 코드별 요약 (queue_wait / proc_max_ms 분리)",
            ]
            by_code = {}
            recent_severe = []
            severe_agg = {}
            for r in rows_all:
                vals = system_errors.list_values(r)
                code = system_faults.safe(str(r.get("code") or r.get("event") or vals.get("stage") or "UNKNOWN"), 100)
                msg = system_faults.safe(str(r.get("message") or r.get("detail_json") or vals.get("reason") or ""), 380)
                sev = str(r.get("severity") or r.get("level") or vals.get("status") or "").upper()
                raw_at = r.get("at") or r.get("ts")
                at_s = str(vals.get("when") or raw_at or "")
                t_dt = None
                if isinstance(raw_at, (int, float)) and raw_at > 0:
                    ts = float(raw_at) / 1000.0 if float(raw_at) > 1e11 else float(raw_at)
                    t_dt = _dt.datetime.fromtimestamp(ts, tz=KST)
                    at_s = t_dt.strftime("%Y-%m-%d %H:%M:%S KST")
                elif isinstance(at_s, str) and at_s:
                    try:
                        t_dt = _dt.datetime.fromisoformat(at_s.replace("Z", "+00:00"))
                        if t_dt.tzinfo is None:
                            t_dt = t_dt.replace(tzinfo=KST)
                    except Exception:
                        t_dt = None
                in_3h = bool(t_dt is not None and t_dt >= cutoff)
                is_sev = sev in ("ERROR", "CRITICAL", "FATAL") or "HELD_EXIT_BLOCK" in code
                if is_sev:
                    sym_m = _re.search(r"\b(KRW-[A-Z0-9]+|[0-9]{6}|[A-Z0-9]+USDT)\b", msg)
                    sym = sym_m.group(1) if sym_m else "-"
                    agg_k = (sev or "ERROR", code, sym)
                    ag = severe_agg.setdefault(agg_k, {"count": 0, "first": at_s, "last": at_s, "sample": msg[:260]})
                    ag["count"] += 1
                    if at_s and (not ag["first"] or at_s < ag["first"]):
                        ag["first"] = at_s
                    if at_s and at_s >= ag["last"]:
                        ag["last"] = at_s
                        ag["sample"] = msg[:260]
                    if in_3h:
                        recent_severe.append((at_s, sev or "ERROR", code, sym, msg[:260]))
                if not in_3h:
                    continue
                ent = by_code.setdefault(code, {"count": 0, "latest": at_s, "q_wait_s": 0.0, "proc_max_ms": 0.0, "sample": msg})
                ent["count"] += 1
                if at_s >= ent["latest"]:
                    ent["latest"] = at_s
                    ent["sample"] = msg
                for m_qw in _re.findall(r"(?:waited|lag)\s+(\d+(?:\.\d+)?)\s*s\b", msg):
                    ent["q_wait_s"] = max(ent["q_wait_s"], float(m_qw))
                for m_pm in _re.findall(r"(?:proc_max_ms|total_ms|max_ms|lag_ms|delay_ms)=?(\d+(?:\.\d+)?)", msg):
                    ent["proc_max_ms"] = max(ent["proc_max_ms"], float(m_pm))
            if not by_code:
                lines.append("  (최근 3시간 내 신규 오류 없음)")
            else:
                for code, info in sorted(by_code.items(), key=lambda kv: kv[1]["count"], reverse=True)[:30]:
                    parts = []
                    if info["q_wait_s"] > 0:
                        parts.append(f"queue_wait_max={info['q_wait_s']:.2f}s")
                    if info["proc_max_ms"] > 0:
                        parts.append(f"proc_max={info['proc_max_ms']:.0f}ms ({info['proc_max_ms']/1000.0:.2f}s)")
                    lat = (" | " + ", ".join(parts)) if parts else ""
                    lines.append(f"  - {code}: {info['count']}건 | 최근 {info['latest']}{lat} | {info['sample']}")
            lines.append("")
            lines.append(f"[2-1] 최근 3시간 내 ERROR/CRITICAL ({len(recent_severe)}건)")
            if not recent_severe:
                lines.append("  (최근 3시간 내 ERROR/CRITICAL 0건)")
            else:
                for at_s, sev, code, sym, msg in sorted(recent_severe, key=lambda x: x[0], reverse=True)[:30]:
                    lines.append(f"  - [{sev}] {at_s} | {code} ({sym}) | {msg}")
            lines.append("")
            lines.append(f"[2-2] 전체 ERROR/CRITICAL 코드·종목별 집계 ({len(severe_agg)}그룹)")
            if not severe_agg:
                lines.append("  (해당 항목 0건)")
            else:
                for (sev, code, sym), ag in sorted(severe_agg.items(), key=lambda kv: kv[1]["last"], reverse=True)[:40]:
                    lines.append(f"  - [{sev}] {code} ({sym}): {ag['count']}건 | {ag['first']} ~ {ag['last']} | {ag['sample']}")
            folder.mkdir(parents=True, exist_ok=True)
            _atomic_write_text(dst, "\n".join(lines) + "\n")
            self._last_gem_txt_mono = now_m
        except Exception:
            pass

    def _sync_live_ledger(self, folder: pathlib.Path, records, snapshot):
        """Real-time lightweight JSON ledger mirror (ledger_live.json + ledger_summary.json):
        writes read-only hub_records_ui (~1-5 MB instead of 3.9 GB ZIP) at most every 30s when changed."""
        if not isinstance(records, dict) or not records:
            return
        now_m = time.monotonic()
        if self._last_ledger_mono > 0.0 and (now_m - self._last_ledger_mono) < 30.0 and (folder / _name("ledger_live.json")).is_file():
            return
        try:
            raw_text = json.dumps(records, ensure_ascii=False, separators=(",", ":"), default=str)
            digest = hashlib.sha256(raw_text.encode("utf-8")).hexdigest()[:24]
            self._last_ledger_mono = now_m
            if digest == self._last_ledger_hash and (folder / _name("ledger_live.json")).is_file() and (folder / _name("ledger_summary.json")).is_file():
                return
            from . import model as M
            now_k = _now_kst()
            summary = {"updated_kst": now_k, "version": PC_HOST_VERSION, "strategies": {}}
            for m in ("stock", "coin"):
                for s, title in M.dashboard_list(m):
                    st = M.calc_stats(records, m, s, snapshot)
                    w = M.wallet_summary(records, m, s, st)
                    summary["strategies"][f"{m}/{s}"] = {
                        "title": title,
                        "realized_pnl": round(st.realized) if M.finite(st.realized) else None,
                        "unrealized_pnl": round(st.unrealized) if M.finite(st.unrealized) else None,
                        "total_pnl": round(st.total) if M.finite(st.total) else None,
                        "held": st.held,
                        "pending": len(st.pending),
                        "closed": st.closed,
                        "win_pct": round(st.win, 2) if M.finite(st.win) else None,
                        "wallet": {k: (round(v, 2) if isinstance(v, float) and M.finite(v) else (None if isinstance(v, float) else v)) for k, v in w.items()},
                    }
            scan = _gmo_scan_summary(records)
            if scan is not None and "stock/gmo" in summary["strategies"]:
                summary["strategies"]["stock/gmo"].update(scan)
            news = _news_summary(records)
            if news is not None:
                summary["strategies"]["stock/news"] = news
            folder.mkdir(parents=True, exist_ok=True)
            self._ensure_readme(folder)
            payload = '{"updated_kst":' + json.dumps(now_k) + ',"version":' + json.dumps(PC_HOST_VERSION) + ',"records":' + raw_text + "}"
            if _atomic_write_text(folder / _name("ledger_live.json"), payload):
                self._last_ledger_hash = digest
                self._last_ledger_kst = now_k
                self._last_ledger_bytes = len(payload.encode("utf-8"))
            _atomic_write_text(folder / _name("ledger_summary.json"), json.dumps(summary, ensure_ascii=False, indent=2))
            snap_d = snapshot if isinstance(snapshot, dict) else {}
            diag = {
                "updated_kst": now_k,
                "version": PC_HOST_VERSION,
                "snap_keys": sorted(snap_d.keys())[:30],
                "started": snap_d.get("started"),
                "engine_initialized": snap_d.get("engine_initialized"),
                "snap_error": snap_d.get("error") or snap_d.get("_snap_error") or "",
                "snap_detail": str(snap_d.get("detail") or "")[:200],
                "snap_fallback": bool(snap_d.get("_snap_fallback")),
                "coin": snap_d.get("coin"),
                "stock": snap_d.get("stock"),
                "stock_feed": snap_d.get("stock_feed"),
                "startup_preload_v081": snap_d.get("startup_preload_v081"),
            }
            _atomic_write_text(folder / _name("runtime_diag_live.json"), json.dumps(diag, ensure_ascii=False, indent=2, default=str))
            self._write_status_file(folder)
        except Exception:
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
            build = paths.state_dir() if edition.LIVE else folder      # the pieces of an unfinished backup must not be synchronised
            build.mkdir(parents=True, exist_ok=True)
            tmp_zip = build / f".latest_ledger_{os.getpid()}_{int(time.time() * 1000)}.tmp.zip"
            try:
                self._backup_fn(str(ledger), str(tmp_zip))
                if not tmp_zip.is_file() or tmp_zip.stat().st_size == 0:
                    raise RuntimeError("EMPTY_BACKUP_ZIP")
                sha = _sha256_file(tmp_zip)
                size = tmp_zip.stat().st_size
                target = folder / _name("latest_ledger.zip")
                if build != folder:
                    part = folder / (tmp_zip.name + ".part"); shutil.copyfile(tmp_zip, part); tmp_zip.unlink(); tmp_zip = part
                if not _atomic_replace_file(tmp_zip, target):
                    try:
                        tmp_zip.unlink()
                    except OSError:
                        pass
                    self._last_snap_ok = False
                    self._last_snap_err = "TARGET_LOCKED"
                    self._write_status_file(folder)
                    return {"ok": False, "reason": "TARGET_LOCKED"}
                _atomic_write_text(folder / _name("latest_ledger.zip.sha256"), f"{sha}  latest_ledger.zip\n")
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

    def copy_orders(self):
        """실전: the book of real orders (live/trader.py keeps a consistent copy after every change) goes to the Drive within a minute."""
        src, folder = paths.data_root() / "live_orders_backup.sqlite3", self.target_dir()
        try:
            at = src.stat().st_mtime_ns if edition.LIVE else 0
            if not at or (at, folder) == self._orders_at: return
            folder.mkdir(parents=True, exist_ok=True); self._ensure_readme(folder)
            part = folder / ".orders.part"; shutil.copyfile(src, part)
            if _atomic_replace_file(part, folder / (LIVE_MARK + "주문기록.sqlite3")): self._orders_at = (at, folder)
        except OSError: pass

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
                self.copy_orders()
                if edition.LIVE:      # every six hours, once a day when the ledger is large; also across restarts
                    if time.time() - float(self._prefs.get("zip_at", 0) or 0) >= (86400.0 if large else 6 * 3600.0) and self.snapshot_now("scheduled").get("ok"): self._prefs.put(zip_at=time.time())
                elif not large and (self._last_snap_ts == 0.0 or (time.time() - self._last_snap_ts) >= interval):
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
        if final_snapshot: self.copy_orders()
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
            "last_ledger_kst": self._last_ledger_kst,
            "last_ledger_bytes": self._last_ledger_bytes,
            "last_snapshot_kst": self._last_snap_kst,
            "last_snapshot_bytes": self._last_snap_bytes,
            "last_snapshot_sha256": self._last_snap_sha,
            "last_snapshot_ok": self._last_snap_ok,
            "last_snapshot_error": self._last_snap_err,
            "version": PC_HOST_VERSION,
        }
