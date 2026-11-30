"""0.9.2 (#213): keep the research-only POST_EXIT_HIGH store small and readable.

What the 2026-11-30 export showed (all-ledger backup, app 0.8.x):
* `POST_EXIT_HIGH_V053.sqlite3` was 2.38 GB: 2,099 cases, 10.5 M `minute_path` rows, 712 k `high_history` rows. 1,578 of the cases belonged to ONE fragmented position (KRW-PIEVERSE, one SELL
  per micro-fill, 1-2 s apart). `post_exit_sources_v053._actual` made every partial SELL an independent case, and every tick wrote one `minute_path` row PER CASE of the symbol, so the same price
  path was stored 1,578 times.
* The header of that file was damaged: bytes 5..28 were replaced by 24 bytes that read 17 03 03 00 13 + 19 bytes = a TLS 1.3 record (an encrypted alert, almost surely close_notify) that some
  socket wrote to a file descriptor number which by then belonged to this SQLite file (descriptor reuse after a close; INFERRED, the writer was not identified). The rest of the file was intact, so
  every reader failed with "file is not a database" until the header was rebuilt by hand.

This module:
* `header_state` / `repair_header`: a damaged header (magic, page size, versions, payload fractions, page count, change counter) is rebuilt deterministically for the page size the tracker
  creates (4096, WAL) and accepted only if the store then opens and its `cases` table is readable; otherwise `quarantine` moves it outside the ledger folder and the tracker starts a new store.
* `dust_burst_filter` / `partial_filter`: SELL fills of one position closer than BURST_SECONDS apart (and fills worth less than the exchange minimum) are ONE observation window, at most
  MAX_PARTIAL_CASES windows per position.
* `leaders`: `minute_path` rows are written for the first PATH_CASES_PER_GROUP cases of (market, symbol, strategy, frame, cohort) that are being tracked; every case keeps its own peak / trough /
  target / sample statistics in `cases` (they do not need the per-minute rows).
* `compact`: a store larger than MAX_STORE_BYTES is rebuilt into a new file OUTSIDE the ledger folder and swapped in (the original SELL ledgers are never touched; this store is analysis only).

Never creates, renames or deletes a file inside the guarded `coin/` / `stock/` trees (see repair_backup_v0850): the store lives at the ledger root and every temporary / quarantined file goes to
`files/ARTITRADE_REPAIR_BACKUPS/` (extension `.bak` / `.part`).
"""
from __future__ import annotations

import datetime as dt
import os
import sqlite3
import struct
import time
from collections import defaultdict
from contextlib import closing
from pathlib import Path

VERSION = "POST_EXIT_STORE_V092"
MAGIC = b"SQLite format 3\x00"
PAGE_SIZE = 4096
MAX_STORE_BYTES = 320 * 1024 * 1024
PATH_CASES_PER_GROUP = 3
BURST_SECONDS = 120
MAX_PARTIAL_CASES = 8
DUST_KRW = {"coin": 5000.0, "stock": 1000.0}
ERRORS_KEEP = 2000
PATH_KEEP_SECONDS = 90 * 86400
QUARANTINE_KEEP = 1

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS cases(
  case_id TEXT PRIMARY KEY, market TEXT NOT NULL,
  strategy TEXT NOT NULL, frame TEXT NOT NULL, symbol TEXT NOT NULL,
  cohort TEXT NOT NULL, execution_mode TEXT NOT NULL,
  exit_evidence TEXT NOT NULL, source_ref TEXT NOT NULL,
  entry_price REAL NOT NULL, exit_ts INTEGER NOT NULL,
  until_ts INTEGER, target_price REAL, status TEXT NOT NULL,
  peak REAL, peak_at INTEGER, peak_pct REAL,
  trough REAL, trough_at INTEGER, trough_pct REAL,
  last_at INTEGER, sample_count INTEGER NOT NULL DEFAULT 0,
  target_hit_at INTEGER, notes TEXT NOT NULL DEFAULT '',
  updated_at INTEGER NOT NULL);
CREATE INDEX IF NOT EXISTS case_watch ON cases(market,symbol,status,exit_ts,until_ts);
CREATE INDEX IF NOT EXISTS case_source ON cases(market,strategy,cohort,source_ref,exit_evidence);
CREATE TABLE IF NOT EXISTS minute_path(
  case_id TEXT NOT NULL,source TEXT NOT NULL,bucket_epoch INTEGER NOT NULL,
  first_at INTEGER NOT NULL,last_at INTEGER NOT NULL,
  high REAL NOT NULL,high_at INTEGER NOT NULL,
  low REAL NOT NULL,low_at INTEGER NOT NULL,
  high_from_buy_pct REAL NOT NULL,low_from_buy_pct REAL NOT NULL,
  samples INTEGER NOT NULL,
  PRIMARY KEY(case_id,source,bucket_epoch));
CREATE TABLE IF NOT EXISTS high_history(
  case_id TEXT NOT NULL,high_at INTEGER NOT NULL,price REAL NOT NULL,
  pct_from_buy REAL NOT NULL,source TEXT NOT NULL,
  PRIMARY KEY(case_id,high_at,price));
CREATE TABLE IF NOT EXISTS errors(
  at INTEGER NOT NULL,scope TEXT NOT NULL,reason TEXT NOT NULL);
"""


def backup_folder(path):
    import repair_backup_v0850 as rb
    return rb.backup_dir(path)


# ----------------------------------------------------------------------------------------------------------------- header
def header_state(path):
    """MISSING | EMPTY | OK | DAMAGED (first 16 bytes are not the SQLite magic, or the page size field is not a power of two)."""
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
    if head[21:24] != b"\x40\x20\x20":
        return "DAMAGED"
    return "OK"


def _opens(path):
    try:
        with closing(sqlite3.connect(Path(path).resolve().as_uri() + "?mode=ro", uri=True, timeout=4)) as con:
            con.execute("SELECT count(*) FROM sqlite_master").fetchone()
            con.execute("SELECT count(*) FROM cases").fetchone()
        return True
    except (sqlite3.Error, OSError):
        return False


def repair_header(path):
    """Rebuild bytes 0..31 of the 100-byte header in place; True only when the store then opens and `cases` is readable. The page size is the one the tracker creates (4096)."""
    path = Path(path)
    try:
        size = path.stat().st_size
        if size < PAGE_SIZE * 2 or size % PAGE_SIZE:
            return False
        with open(path, "r+b") as handle:
            head = bytearray(handle.read(100))
            if len(head) < 100:
                return False
            head[0:16] = MAGIC
            head[16:18] = struct.pack(">H", PAGE_SIZE)
            wal = Path(str(path) + "-wal").exists() or head[18:20] == b"\x02\x02"
            head[18:20] = b"\x02\x02" if wal else b"\x01\x01"
            head[20] = 0
            head[21:24] = b"\x40\x20\x20"
            valid_for = bytes(head[92:96])
            head[24:28] = valid_for                                   # change counter = version-valid-for, so the in-header page count is trusted
            head[28:32] = struct.pack(">I", size // PAGE_SIZE)
            handle.seek(0)
            handle.write(bytes(head))
            handle.flush()
            os.fsync(handle.fileno())
    except OSError:
        return False
    return header_state(path) == "OK" and _opens(path)


def quarantine(path):
    """Move an unreadable store out of the ledger folder (rename, no copy). Returns the new path or None."""
    path = Path(path)
    folder = backup_folder(path)
    try:
        folder.mkdir(parents=True, exist_ok=True)
        stamp = dt.datetime.now(dt.timezone(dt.timedelta(hours=9))).strftime("%Y%m%d%H%M%S")
        target = folder / ("POST_EXIT_HIGH_DAMAGED_%s.bak" % stamp)
        os.replace(str(path), str(target))
        for suffix in ("-wal", "-shm"):
            try:
                os.remove(str(path) + suffix)
            except OSError:
                pass
        for old in sorted(folder.glob("POST_EXIT_HIGH_DAMAGED_*.bak"))[:-QUARANTINE_KEEP]:
            try:
                old.unlink()
            except OSError:
                pass
        return target
    except OSError:
        return None


# ----------------------------------------------------------------------------------------------------- what is registered
def _num(value):
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if number == number and number not in (float("inf"), float("-inf")) else None


def partial_filter(sells, market):
    """`sells`: [(datetime, row)] ordered by time, rows of ONE position. Returns the SELL fills that start an observation window: the FIRST fill of every burst (a fill less than BURST_SECONDS after
    the previous fill of the position belongs to that burst, however long the burst lasts), not worth less than the exchange minimum, at most MAX_PARTIAL_CASES. (The final SELL is handled by the caller
    and is never filtered.)"""
    kept = []
    previous = None
    for when, row in sells:
        starts = previous is None or (when - previous).total_seconds() >= BURST_SECONDS
        previous = when
        if not starts:
            continue
        notional = (_num(row.get("qty")) or 0.0) * (_num(row.get("price")) or 0.0)
        if notional and notional < DUST_KRW.get(market, 0.0):
            continue
        kept.append((when, row))
        if len(kept) >= MAX_PARTIAL_CASES:
            break
    return kept


def dust_burst_filter(cases):
    """Cases (dict rows) of an existing store -> those that survive the same rule. Only `...:partialfill:<position>:<fill>` cases are ever dropped."""
    out = []
    previous = {}
    count = defaultdict(int)
    for row in sorted(cases, key=lambda r: (r["exit_ts"], r["case_id"])):
        ref = str(row.get("source_ref") or "")
        if ":partialfill:" not in ref:
            out.append(row)
            continue
        key = ref.rsplit(":", 1)[0]
        starts = key not in previous or row["exit_ts"] - previous[key] >= BURST_SECONDS
        previous[key] = row["exit_ts"]
        if not starts or count[key] >= MAX_PARTIAL_CASES:
            continue
        count[key] += 1
        out.append(row)
    return out


def leaders(cases, tracking_only=False):
    """case_ids that keep minute_path rows: the first PATH_CASES_PER_GROUP of every (market, symbol, strategy, frame, cohort)."""
    groups = defaultdict(list)
    for row in cases:
        if tracking_only and row["status"] not in ("TRACKING", "PENDING_NO_QUOTES"):
            continue
        groups[(row["market"], row["symbol"], row["strategy"], row["frame"], row["cohort"])].append(row)
    keep = set()
    for rows in groups.values():
        for row in sorted(rows, key=lambda r: (r["exit_ts"], r["case_id"]))[:PATH_CASES_PER_GROUP]:
            keep.add(row["case_id"])
    return keep


# --------------------------------------------------------------------------------------------------------------- compact
def compact(path):
    """Rebuild a store that is larger than MAX_STORE_BYTES into a new file in the backup folder and swap it in. Returns a summary dict (kept / dropped counts, bytes before / after)."""
    path = Path(path)
    before = path.stat().st_size
    folder = backup_folder(path)
    folder.mkdir(parents=True, exist_ok=True)
    temp = folder / "POST_EXIT_HIGH_V053.compact.part"
    for suffix in ("", "-wal", "-shm"):
        try:
            os.remove(str(temp) + suffix)
        except OSError:
            pass
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=30)) as src:
        src.row_factory = sqlite3.Row
        cases = [dict(r) for r in src.execute("SELECT * FROM cases")]
        keep = dust_burst_filter(cases)
        keep_ids = {r["case_id"] for r in keep}
        path_ids = leaders(keep)
        dst = sqlite3.connect(str(temp), timeout=30)
        try:
            dst.executescript(SCHEMA_SQL)
            columns = [c[1] for c in src.execute("PRAGMA table_info(cases)")]
            marks = ",".join("?" * len(columns))
            dst.executemany("INSERT OR IGNORE INTO cases(%s) VALUES(%s)" % (",".join(columns), marks),
                            [tuple(r[c] for c in columns) for r in keep])
            history = 0
            for case in keep_ids:
                rows = src.execute("SELECT case_id,high_at,price,pct_from_buy,source FROM high_history WHERE case_id=?", (case,)).fetchall()
                dst.executemany("INSERT OR IGNORE INTO high_history VALUES(?,?,?,?,?)", [tuple(r) for r in rows])
                history += len(rows)
            minutes = 0
            for case in path_ids:
                rows = src.execute("SELECT * FROM minute_path WHERE case_id=?", (case,)).fetchall()
                dst.executemany("INSERT OR IGNORE INTO minute_path VALUES(?,?,?,?,?,?,?,?,?,?,?,?)", [tuple(r) for r in rows])
                minutes += len(rows)
            for row in src.execute("SELECT at,scope,reason FROM errors ORDER BY at DESC LIMIT ?", (ERRORS_KEEP,)).fetchall():
                dst.execute("INSERT INTO errors VALUES(?,?,?)", tuple(row))
            note = "COMPACT_V092 cases %d->%d minute_path_cases %d minute_rows %d high_rows %d bytes %d" % (len(cases), len(keep), len(path_ids), minutes, history, before)
            dst.execute("INSERT INTO errors VALUES(?,?,?)", (int(time.time()), "COMPACT", note))
            dst.commit()
            dst.execute("PRAGMA journal_mode=DELETE")
        finally:
            dst.close()
    for suffix in ("-wal", "-shm"):
        try:
            os.remove(str(path) + suffix)
        except OSError:
            pass
    os.replace(str(temp), str(path))
    return {"cases_before": len(cases), "cases_after": len(keep), "minute_path_cases": len(path_ids),
            "minute_rows": minutes, "high_rows": history, "bytes_before": before, "bytes_after": path.stat().st_size}


def ensure_store(path, allow_compact=False):
    """Startup / periodic guard. Returns a list of actions taken (empty = nothing to do)."""
    path = Path(path)
    actions = []
    state = header_state(path)
    if state == "DAMAGED":
        if repair_header(path):
            actions.append("HEADER_REPAIRED")
        else:
            moved = quarantine(path)
            actions.append("QUARANTINED" if moved else "QUARANTINE_FAILED")
            return actions
    elif state == "OK" and not _opens(path):
        moved = quarantine(path)
        actions.append("QUARANTINED" if moved else "QUARANTINE_FAILED")
        return actions
    if allow_compact and path.exists() and path.stat().st_size > MAX_STORE_BYTES:
        try:
            actions.append("COMPACTED:" + str(compact(path)))
        except (sqlite3.Error, OSError) as exc:
            actions.append("COMPACT_FAILED:" + type(exc).__name__)
    return actions
