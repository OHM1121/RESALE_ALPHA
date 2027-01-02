"""One-time, owner-authorized PAPER-only cleanup for Coin MA 5m (2026-12-17 directive).

Scope:
- Strictly PAPER-only: `coin/ma_epoch_v067/upbit_paper.sqlite3`, `tf = '5m'` ONLY.
- Never touches 30m / 60m / day, stock, GMO, CW, swap, panic, trend, or REAL broker state.
- Runs once before engine start (idempotent via marker `COIN_MA_5M_PURGE_V0321_DONE.json`).
- Creates a verified SQLite backup first, deletes 5m open positions / executions / orders / candidates,
  resets the 5m wallet cash = seed and realized = 0, rebases only `coin/ma_epoch_v067/upbit_paper.sqlite3`
  in `ARTITRADE_LEDGER_GUARD_V002.json` if present, and persists `coin/ma/5m` as PAUSED in
  `strategy_pause_v0730.json` so Coin MA 5m cannot re-enter.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import pathlib
import sqlite3

TAG = "ARTITRADE_COIN_MA_5M_PAPER_PURGE_V0321"
MARKER_NAME = "COIN_MA_5M_PURGE_V0321_DONE.json"
REL_DB = "coin/ma_epoch_v067/upbit_paper.sqlite3"


def _atomic_json(path: pathlib.Path, obj: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(obj, ensure_ascii=False, sort_keys=True, indent=2), encoding="utf-8")
    os.replace(tmp, path)


def _pause_coin_ma_5m(root: pathlib.Path) -> None:
    """Persist coin/ma/5m = paused in strategy_pause_v0730.json (idempotent)."""
    p = root / "strategy_pause_v0730.json"
    data = {"version": "STRATEGY_PAUSE_V0730", "paused": {}}
    if p.is_file():
        try:
            raw = json.loads(p.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                data["version"] = raw.get("version") or data["version"]
                if isinstance(raw.get("paused"), dict):
                    data["paused"] = dict(raw["paused"])
        except Exception:
            pass
    if "coin/ma/5m" not in data["paused"]:
        data["paused"]["coin/ma/5m"] = {"at": dt.datetime.now(dt.timezone.utc).timestamp()}
        _atomic_json(p, data)


def _table_cols(con: sqlite3.Connection, table: str) -> set[str]:
    try:
        return {r[1] for r in con.execute(f'PRAGMA table_info("{table}")').fetchall()}
    except sqlite3.DatabaseError:
        return set()


def _rebase_witness(root: pathlib.Path) -> str:
    """Rebase only REL_DB entries in ARTITRADE_LEDGER_GUARD_V002.json so anti-rollback stays intact."""
    try:
        import ledger_rollback_guard_v002 as G
    except Exception:
        return "GUARD_MODULE_UNAVAILABLE"
    checkpoint = root.parent / G.CHECKPOINT
    if not checkpoint.is_file():
        return "NO_WITNESS_YET"
    epoch, started = G._epoch(root)
    doc = G._read_checkpoint(checkpoint, epoch)
    if doc is None:
        return "WITNESS_UNREADABLE"
    new_tables = dict(doc.get("tables") or {})
    sources = G._sources(root)
    src = sources.get(REL_DB)
    if src is not None:
        current = G._measure(src, started)
        for tbl, after in current.items():
            new_tables[f"{REL_DB}#{tbl}"] = after
    witness = {
        "schema": G.SCHEMA,
        "epoch_id": epoch,
        "tables": new_tables,
        "checked_at_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
        "authorized_cleanup": TAG,
        "cleanup_targets": [REL_DB],
    }
    G._write_checkpoint(checkpoint, witness)
    return "REBASED"


def run_once(ledger_root: str | pathlib.Path) -> dict:
    root = pathlib.Path(ledger_root)
    if not root.is_dir():
        return {"status": "SKIPPED", "reason": "NO_LEDGER_DIR"}
    marker = root / MARKER_NAME
    _pause_coin_ma_5m(root)
    if marker.is_file():
        return {"status": "ALREADY_DONE"}
    db = root / REL_DB
    if not db.is_file() or db.is_symlink():
        _atomic_json(marker, {"tag": TAG, "status": "SKIPPED_NO_DB", "at": dt.datetime.now(dt.timezone.utc).isoformat()})
        return {"status": "SKIPPED", "reason": "NO_COIN_MA_DB"}

    # 1) Verified backup before any mutation
    bdir = root.parent / "pc_state" / "backups"
    bdir.mkdir(parents=True, exist_ok=True)
    ts = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%d_%H%M%S")
    backup = bdir / f"pre_coin_ma_5m_purge_v0321_{ts}.sqlite3"
    from contextlib import closing
    with closing(sqlite3.connect(str(db), timeout=15)) as src, closing(sqlite3.connect(str(backup))) as dst:
        src.backup(dst)
        if dst.execute("PRAGMA quick_check").fetchone()[0] != "ok":
            raise RuntimeError("COIN_MA_5M_BACKUP_CHECK_FAILED")

    # 2) Atomic delete of tf='5m' rows and wallet cash/realized reset
    deleted = {"positions": 0, "executions": 0, "orders": 0, "candidates": 0}
    reversed_realized = 0.0
    con = sqlite3.connect(str(db), timeout=15)
    try:
        con.execute("BEGIN IMMEDIATE")
        tabs = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
        if "wallets" in tabs:
            row = con.execute("SELECT realized FROM wallets WHERE tf='5m'").fetchone()
            if row and row[0] is not None:
                reversed_realized = float(row[0])
        pids_5m = []
        if "positions" in tabs and "tf" in _table_cols(con, "positions"):
            pids_5m = [r[0] for r in con.execute("SELECT id FROM positions WHERE tf='5m'").fetchall()]
        # Clean auxiliary position-linked tables first
        for aux in ("ma_v061_positions", "ma_v067_positions", "nl1118_resting_sells"):
            if aux not in tabs:
                continue
            cols = _table_cols(con, aux)
            if "tf" in cols:
                con.execute(f'DELETE FROM "{aux}" WHERE tf=?', ("5m",))
            elif "frame" in cols:
                con.execute(f'DELETE FROM "{aux}" WHERE frame=?', ("5m",))
            elif "position_id" in cols and pids_5m:
                ph = ",".join("?" for _ in pids_5m)
                con.execute(f'DELETE FROM "{aux}" WHERE position_id IN ({ph})', pids_5m)
        for tbl in ("executions", "positions", "orders", "candidates"):
            if tbl in tabs and "tf" in _table_cols(con, tbl):
                cur = con.execute(f'DELETE FROM "{tbl}" WHERE tf=?', ("5m",))
                deleted[tbl] = int(cur.rowcount or 0)
        if "wallets" in tabs:
            cols = _table_cols(con, "wallets")
            if {"tf", "seed", "cash", "realized"}.issubset(cols):
                con.execute("UPDATE wallets SET cash = seed, realized = 0 WHERE tf='5m'")
        con.commit()
    except Exception:
        con.rollback()
        raise
    finally:
        con.close()

    # 3) Rebase anti-rollback witness for REL_DB only
    rebase_status = _rebase_witness(root)

    # 4) Clear stale UI display cache so purged 5m rows do not linger on fast-start
    try:
        cache_f = root.parent / "pc_state" / "last_ui_records.json"
        if cache_f.is_file():
            cache_f.unlink()
    except OSError:
        pass

    res = {
        "tag": TAG,
        "status": "PURGED",
        "at": dt.datetime.now(dt.timezone.utc).isoformat(),
        "deleted": deleted,
        "reversed_realized": reversed_realized,
        "rebase": rebase_status,
        "backup": str(backup),
    }
    _atomic_json(marker, res)
    return res
