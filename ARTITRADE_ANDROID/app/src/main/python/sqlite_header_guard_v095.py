"""0.9.5 (#218): every SQLite file of the app is checked for the "TLS record in the header" damage and repaired in place.

What the 2026-11-30 22:33 export showed (app 0.9.4, owner: "프로그램 먹통됨"):
* `market_trend_v043.sqlite3` (MarketTrend journal, 93 MB) began with `SQLit` + `17 03 03 00 13` + 19 bytes: bytes 5..28 were overwritten by exactly 24 bytes = the size of one TLS 1.3 close_notify alert
  (5-byte record header + 19-byte encrypted alert). The same signature had already destroyed `POST_EXIT_HIGH_V053.sqlite3` on the same day (0.9.2 #213). Some TLS socket wrote its alert to a file
  descriptor number that, after a close, belonged to a SQLite file (descriptor reuse; INFERRED, the writer is still not identified).
* Every reader then failed with `DatabaseError: file is not a database`. The hub (`hub_records_ui_v104`) read the journal without a guard, raised, and the screen stopped refreshing from 22:09 on
  although the engine kept deciding (coin MA decisions until 22:33).
* Worse: `ledger_rollback_guard_v002._sources` measures every `execution_*` / `entry_*` / `gmo_*` file at the root and every file under coin/ and stock/. A header damaged like this (or a plain "database is
  locked" during an app restart: 20:25:27 `EXECUTION_DB_UNREADABLE_STOP_NO_RESTORE:OperationalError`) made the guard refuse to start the engine.

This module:
* `state(path)`: MISSING | EMPTY | OK | DAMAGED (magic, page size, payload fractions 64/32/32, write / read version bytes).
* `repair(path)`: rebuilds bytes 0..31 for the page size that makes the file open (candidates 4096 first, then the others that divide the file size). Bytes 92..95 (version-valid-for) survive the damage and
  become the change counter, so the in-header page count is trusted. Accepted only if the file then opens, its schema is readable and a read of every table's first row works; otherwise the original
  100 bytes are put back. Only bytes 0..31 are written: no table page, no row, no execution is touched. The original 100 bytes go to `files/ARTITRADE_REPAIR_BACKUPS/` (outside the guarded tree) together
  with one line in `header_guard_v095.jsonl` (file, time, hex of the damaged bytes, whether they look like a TLS record).
* `ensure(path, wal=None)` and `sweep(root)`: cheap (100 bytes per file); `maybe_sweep(root, every=120)` is called from the UI refresh and from the anti-rollback guard before it measures.
Never creates, renames or deletes a file inside the guarded coin/ / stock/ trees; never quarantines a ledger (an unrepairable file is only reported).
"""
from __future__ import annotations

import datetime as dt
import json
import os
import sqlite3
import struct
import threading
import time
from contextlib import closing
from pathlib import Path

VERSION = "SQLITE_HEADER_GUARD_V095"
MAGIC = b"SQLite format 3\x00"
PAGE_CANDIDATES = (4096, 1024, 2048, 8192, 16384, 32768, 65536)
QUICK_CHECK_MAX_BYTES = 256 * 1024 * 1024
KST = dt.timezone(dt.timedelta(hours=9))
JOURNAL_NAME = "header_guard_v095.jsonl"
JOURNAL_KEEP = 400
SUFFIXES = (".sqlite3", ".sqlite", ".db")

_LOCK = threading.RLock()
_LAST_SWEEP = {}
STATS = {"repaired": 0, "unrepairable": 0, "sweeps": 0}


def state(path):
    path = Path(path)
    try:
        size = path.stat().st_size
    except OSError:
        return "MISSING"
    if size == 0:
        return "EMPTY"
    try:
        with open(path, "rb") as handle:
            head = handle.read(100)
    except OSError:
        return "DAMAGED"
    if len(head) < 100 or head[:16] != MAGIC:
        return "DAMAGED"
    page = struct.unpack(">H", head[16:18])[0]
    page = 65536 if page == 1 else page
    if page < 512 or page > 65536 or page & (page - 1):
        return "DAMAGED"
    if head[21:24] != b"\x40\x20\x20" or head[18] not in (1, 2) or head[19] not in (1, 2):
        return "DAMAGED"
    return "OK"


def looks_like_tls_record(head):
    """True for `17 03 03 <len16>` at byte 5 (TLS 1.2 / 1.3 application data record) whose length fits the damaged span (19 bytes = close_notify)."""
    try:
        return head[5:8] == b"\x17\x03\x03" and struct.unpack(">H", bytes(head[8:10]))[0] <= 4096
    except (struct.error, TypeError):
        return False


def _backup_folder(path):
    import repair_backup_v0850 as rb
    return rb.backup_dir(path)


def _journal(path, head, outcome, page=None, extra=None):
    try:
        folder = _backup_folder(path)
        folder.mkdir(parents=True, exist_ok=True)
        stamp = dt.datetime.now(KST)
        row = {"at": stamp.isoformat(), "file": Path(path).name, "outcome": outcome, "page_size": page,
               "head_hex": bytes(head[:40]).hex(), "tls_record_signature": looks_like_tls_record(head), "size": Path(path).stat().st_size}
        if extra:
            row.update(extra)
        log = folder / JOURNAL_NAME
        lines = []
        if log.exists():
            lines = log.read_text("utf-8", "replace").splitlines()[-(JOURNAL_KEEP - 1):]
        lines.append(json.dumps(row, ensure_ascii=False))
        log.write_text("\n".join(lines) + "\n", "utf-8")
        if outcome == "REPAIRED":
            (folder / ("%s.header_%s.bak" % (Path(path).name, stamp.strftime("%Y%m%d%H%M%S")))).write_bytes(bytes(head[:100]))
            old = sorted(folder.glob(Path(path).name + ".header_*.bak"))[:-3]
            for item in old:
                try:
                    item.unlink()
                except OSError:
                    pass
    except Exception:
        pass


def _opens(path, deep):
    """Schema readable and the first row of every table readable (a wrong page size fails here)."""
    try:
        with closing(sqlite3.connect(Path(path).resolve().as_uri() + "?mode=ro", uri=True, timeout=4)) as con:
            tables = [r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")]
            for name in tables:
                if '"' in name:
                    continue
                con.execute('SELECT * FROM "%s" LIMIT 1' % name).fetchall()
            if deep:
                row = con.execute("PRAGMA quick_check(1)").fetchone()
                if not row or str(row[0]).lower() != "ok":
                    return False
        return True
    except (sqlite3.Error, OSError):
        return False


def repair(path, wal=None):
    """Rebuild bytes 0..31 in place. True only when the file then opens. `wal`: True / False forces the journal-mode bytes, None = decided by an existing -wal / -shm file."""
    path = Path(path)
    with _LOCK:
        try:
            size = path.stat().st_size
            with open(path, "r+b") as handle:
                original = handle.read(100)
                if len(original) < 100:
                    return False
                if wal is None:
                    wal = any(os.path.exists(str(path) + s) and os.path.getsize(str(path) + s) > 0 for s in ("-wal", "-shm"))
                for page in PAGE_CANDIDATES:
                    if size < page * 2 or size % page:
                        continue
                    head = bytearray(original)
                    head[0:16] = MAGIC
                    head[16:18] = struct.pack(">H", 1 if page == 65536 else page)
                    head[18:20] = b"\x02\x02" if wal else b"\x01\x01"
                    head[20] = 0
                    head[21:24] = b"\x40\x20\x20"
                    head[24:28] = original[92:96]                  # change counter = version-valid-for: the page count in the header is trusted
                    head[28:32] = struct.pack(">I", size // page)
                    handle.seek(0)
                    handle.write(bytes(head))
                    handle.flush()
                    os.fsync(handle.fileno())
                    if _opens(path, deep=size <= QUICK_CHECK_MAX_BYTES):
                        _journal(path, original, "REPAIRED", page)
                        STATS["repaired"] += 1
                        return True
                handle.seek(0)
                handle.write(original)                             # nothing fitted: put the damaged bytes back unchanged
                handle.flush()
                os.fsync(handle.fileno())
            _journal(path, original, "UNREPAIRABLE")
            STATS["unrepairable"] += 1
            return False
        except OSError:
            return False


def ensure(path, wal=None):
    """OK / MISSING / EMPTY / REPAIRED / UNREPAIRABLE. Never raises."""
    try:
        found = state(path)
        if found != "DAMAGED":
            return found
        return "REPAIRED" if repair(path, wal=wal) else "UNREPAIRABLE"
    except Exception:
        return "UNREPAIRABLE"


def ensure_throttled(path, every=20.0, wal=None):
    """`ensure` at most every `every` seconds per file (called from connect() of a store that is opened many times a second)."""
    key = str(path)
    now = time.monotonic()
    with _LOCK:
        if now - _LAST_SWEEP.get(key, -1e9) < every:
            return "SKIPPED"
        _LAST_SWEEP[key] = now
    return ensure(path, wal=wal)


def database_files(root):
    root = Path(root)
    found = []
    try:
        for item in root.rglob("*"):
            if item.suffix.lower() in SUFFIXES and item.is_file() and not item.is_symlink():
                found.append(item)
    except OSError:
        pass
    return found


def sweep(root):
    """Check (and repair) every SQLite file under `root`; returns {relative name: outcome} for the files that were not OK."""
    root = Path(root)
    result = {}
    STATS["sweeps"] += 1
    for item in database_files(root):
        outcome = ensure(item)
        if outcome not in ("OK", "EMPTY", "MISSING"):
            try:
                result[item.relative_to(root).as_posix()] = outcome
            except ValueError:
                result[item.name] = outcome
    return result


def maybe_sweep(root, every=120.0):
    key = "sweep:" + str(root)
    now = time.monotonic()
    with _LOCK:
        if now - _LAST_SWEEP.get(key, -1e9) < every:
            return None
        _LAST_SWEEP[key] = now
    try:
        return sweep(root)
    except Exception:
        return None
