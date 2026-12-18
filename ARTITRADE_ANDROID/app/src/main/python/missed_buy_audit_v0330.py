"""0.3.30: close-betting (종가베팅) scan verifies a quiet stock at the moment it is looked at, and every skipped / verified stock is written to a history; supply-demand (수급매매) entry events are copied to a history.

Owner 2026-12-18: "최근 체결 3초 초과 때문에 적합 종목을 매수하지 못하고 건너뛴다 ... 현재와 전혀 다른 방향의 해결 관점 ... 실거래로 전환해도 작동 ... 실제 매수조건을 만족했는데 누락한 건지 확인하기 위한 이력 (수급매매, 종가베팅 둘다)".

The different point of view: the old gate asks "when did the LAST TRADE happen?" and refuses a symbol after 3 s. A quiet stock has no trade for minutes, yet its last price is still its price. What a trader needs
to know is "is the price I evaluate on still the price now?". So the gate is not loosened; the question is ANSWERED where it is asked: when the vendor scan asks for the last-trade record of a symbol whose record is
older than 3 s, ONE official order-book inquiry (`rest_book_confirm_v0580.confirm`, ka10004, the same real API a live program uses, shared 3-per-second pace) is made right then. Only when the book is valid and the last
trade price lies inside [bid, ask] the record is renewed. Otherwise the vendor behaves exactly as before (skip) and the reason is written to the history. A trade message that arrived AFTER the scan started (negative age,
clock of the scan is older than the message) is not "stale" and is clamped to the scan start. Real-trading portability: nothing here depends on paper money; it only reads the book and renews a record.

Not changed: vendor core, thresholds, scan list, entry commit checks (book age, ask quantity, fresh rule), wallets, orders. Never writes into the guarded ledger tree: the history lives in `files/ARTITRADE_MISSED_AUDIT/`.
"""
from __future__ import annotations

import datetime as dt
import json
import threading
import time
from pathlib import Path

VERSION = "MISSED_BUY_AUDIT_V0330"
KST = dt.timezone(dt.timedelta(hours=9))
DIR_NAME = "ARTITRADE_MISSED_AUDIT"
FRESH_SECONDS = 3.0
MAX_DAY_BYTES = 40 * 1024 * 1024
GMO_POLL_SECONDS = 30.0
GMO_FILE = "PROJECTGMO_V1.0_account_state.json"
GMO_KINDS = ("ENTRY", "SIGNAL", "BLOCK", "SKIP", "STALE", "BUY", "ORDER", "FILL", "BOOK", "REJECT", "OPEN")
_LOCK = threading.Lock()
_STATE = {"bytes": {}, "gmo_thread": None, "stats": {"verified": 0, "outside_book": 0, "no_answer": 0, "clamped": 0, "skips": 0, "gmo_rows": 0}}


# ------------------------------------------------------------------------------------------------------------------ history
def audit_dir(db_path):
    """`files/ARTITRADE_MISSED_AUDIT` next to the guarded `ARTITRADE_PHONE_MAIN_V070` tree (never inside it)."""
    try:
        import repair_backup_v0850 as rb
        root = rb.guard_root(db_path)
        if root is not None:
            return root.parent / DIR_NAME
    except Exception:
        pass
    return Path(db_path).resolve().parent.parent / DIR_NAME


def write(folder, kind, row, now=None):
    """Append one JSON line to `<kind>_<yyyymmdd>.jsonl`. Never raises; one day of one kind is capped."""
    try:
        now = now or dt.datetime.now(KST)
        folder = Path(folder)
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / ("%s_%s.jsonl" % (kind, now.strftime("%Y%m%d")))
        record = {"at": now.isoformat(timespec="milliseconds"), "kind": kind}
        record.update(row)
        line = json.dumps(record, ensure_ascii=False, default=str, separators=(",", ":")) + "\n"
        with _LOCK:
            used = _STATE["bytes"].get(path.name)
            if used is None:
                used = path.stat().st_size if path.exists() else 0
            if used > MAX_DAY_BYTES:
                return False
            with open(path, "a", encoding="utf-8") as handle:
                handle.write(line)
            _STATE["bytes"][path.name] = used + len(line.encode("utf-8"))
        return True
    except Exception:
        return False


# ------------------------------------------------------------------------------------------------------------------ close-betting
def _age(scan_start, ts_text):
    return (scan_start - dt.datetime.fromisoformat(str(ts_text))).total_seconds()


class JitLatest(dict):
    """The close runner's `latest` record. Behaves as a plain dict everywhere except for `get` on the scanning thread during a scan."""

    def __init__(self, base, verify):
        super().__init__(base)
        self._verify = verify
        self.tid = None
        self.scan_start = None
        self.scan_id = 0

    def get(self, key, default=None):
        record = dict.get(self, key, default)
        if self.tid is None or threading.get_ident() != self.tid or not isinstance(record, dict) or self.scan_start is None:
            return record
        try:
            return self._verify(self, key, record)
        except Exception:
            return record


def make_verifier(close_runner, stock_runner, folder, confirm=None, now_fn=None):
    """Returns the function `JitLatest.get` calls. `confirm` / `now_fn` are injectable for tests."""
    if confirm is None:
        import rest_book_confirm_v0580 as rb
        confirm = rb.confirm

    def verify(latest, code, record):
        start = latest.scan_start
        try:
            age = _age(start, record["ts"])
        except (KeyError, ValueError, TypeError):
            return record
        if age <= FRESH_SECONDS:
            if age >= -0.5:
                return record
            fixed = dict(record, ts=start.isoformat(timespec="seconds"))          # a message that arrived after the scan began is newer than the scan, not stale
            dict.__setitem__(latest, code, fixed)
            _STATE["stats"]["clamped"] += 1
            write(folder, "close_verify", {"code": code, "outcome": "NEWER_THAN_SCAN_START", "age_before_sec": round(age, 3), "price": record.get("price")})
            return fixed
        token = ("CLOSE_JIT", code, latest.scan_id)
        snap = confirm(stock_runner, code, record.get("price"), token, None)
        info = {"code": code, "age_before_sec": round(age, 3), "price": record.get("price"), "last_trade_ts": record.get("ts")}
        if snap is None:
            _STATE["stats"]["no_answer"] += 1
            info["outcome"] = "NOT_VERIFIED"
            try:
                import rest_book_confirm_v0580 as _rb
                info["why"] = _rb.last_why(code) or "NO_INQUIRY_MADE_OR_CACHED_ANSWER"      # 0.3.32: the reason the inquiry gave no book
            except Exception:
                pass
            write(folder, "close_verify", info)
            return record
        try:
            close_runner.books.update(code, snap["ask"], snap["bid"], snap["ask_qty"], snap["bid_qty"], snap["at"])
        except Exception:
            pass
        stamp = min(snap["at"], start)
        fixed = {"price": record.get("price"), "volume": record.get("volume", 0), "ts": stamp.isoformat(timespec="seconds")}
        dict.__setitem__(latest, code, fixed)
        _STATE["stats"]["verified"] += 1
        info.update(outcome="VERIFIED_BY_BOOK", bid=snap["bid"], ask=snap["ask"], ask_qty=snap["ask_qty"], book_at=snap["at"].isoformat(timespec="seconds"))
        write(folder, "close_verify", info)
        return fixed

    return verify


def _wrap_store(close_runner, folder):
    store = close_runner.store
    if getattr(store, "_missed_audit_wrapped", False):
        return
    original = store.record_scan_skip

    def record_scan_skip(code, name, stage, reason, detail=None):
        try:
            live = dict.get(close_runner.latest, code)
            try:
                book = close_runner.books.snapshot(code)
            except Exception:
                book = None
            _STATE["stats"]["skips"] += 1
            write(folder, "close_skip", {"code": code, "name": name, "stage": stage, "reason": reason, "detail": detail or {},
                                         "last_trade": live, "book": book, "focus": code in (getattr(close_runner, "focus", ()) or ())})
        except Exception:
            pass
        return original(code, name, stage, reason, detail)

    store.record_scan_skip = record_scan_skip
    store._missed_audit_wrapped = True


def _wrap_scan(close_runner, latest):
    if getattr(close_runner, "_missed_audit_scan_wrapped", False):
        return
    original = close_runner._scan_once

    def scan_once():
        latest.scan_start = dt.datetime.now(KST)
        latest.scan_id = int(time.time())
        latest.tid = threading.get_ident()
        try:
            return original()
        finally:
            latest.tid = None

    close_runner._scan_once = scan_once
    close_runner._missed_audit_scan_wrapped = True


def ensure_installed(close_runner, stock_runner):
    """Idempotent; safe to call every 0.5 s. Any failure leaves the vendor behaviour untouched."""
    try:
        if getattr(close_runner, "_missed_audit_installed", False):
            return False
        folder = audit_dir(close_runner.store.db_path)
        latest = JitLatest(close_runner.latest, None)
        latest._verify = make_verifier(close_runner, stock_runner, folder)
        _wrap_store(close_runner, folder)
        _wrap_scan(close_runner, latest)
        close_runner.latest = latest
        close_runner._missed_audit_installed = True
        start_gmo_tail(Path(close_runner.store.db_path).resolve().parent.parent, folder)
        write(folder, "install", {"version": VERSION})
        return True
    except Exception:
        return False


# ------------------------------------------------------------------------------------------------------------------ supply-demand (수급매매)
def gmo_rows(state, seen):
    """New entry-related rows of the GMO account state `audit` list (+ its accepted signals). `seen` is a set of keys, updated in place."""
    rows = []
    for item in (state.get("audit") or []):
        if not isinstance(item, dict):
            continue
        kind = str(item.get("kind") or "")
        if not any(word in kind.upper() for word in GMO_KINDS):
            continue
        key = "A|%s|%s|%s" % (item.get("time"), kind, item.get("code"))
        if key in seen:
            continue
        seen.add(key)
        rows.append({"src": "audit", "time": item.get("time"), "code": item.get("code"), "event": kind, "detail": item.get("detail")})
    for item in (state.get("signals") or []):
        if isinstance(item, dict):
            key = "S|%s|%s" % (item.get("code"), item.get("event_date") or item.get("time") or item.get("entry_date"))
            if key not in seen:
                seen.add(key)
                rows.append({"src": "signal", "code": item.get("code"), "event": "SIGNAL_RECORD", "detail": {k: item.get(k) for k in list(item)[:14]}})
    return rows


def _gmo_loop(stock_dir, folder):
    path = Path(stock_dir) / GMO_FILE
    state_file = Path(folder) / "gmo_tail_state.json"
    seen = set()
    try:
        seen = set(json.loads(state_file.read_text(encoding="utf-8")).get("seen", []))
    except Exception:
        pass
    last_mtime = None
    while True:
        try:
            mtime = path.stat().st_mtime
            if mtime != last_mtime:
                state = json.loads(path.read_text(encoding="utf-8"))
                rows = gmo_rows(state, seen)
                for row in rows:
                    write(folder, "gmo_entry", row)
                _STATE["stats"]["gmo_rows"] += len(rows)
                last_mtime = mtime
                if rows:
                    trimmed = sorted(seen)[-8000:]
                    state_file.write_text(json.dumps({"seen": trimmed}), encoding="utf-8")
        except Exception:
            pass
        time.sleep(GMO_POLL_SECONDS)


def start_gmo_tail(stock_dir, folder):
    with _LOCK:
        thread = _STATE.get("gmo_thread")
        if thread is not None and thread.is_alive():
            return False
        thread = threading.Thread(target=_gmo_loop, args=(stock_dir, folder), name="missed-buy-audit-gmo", daemon=True)
        _STATE["gmo_thread"] = thread
    thread.start()
    return True


def stats():
    return dict(_STATE["stats"])
