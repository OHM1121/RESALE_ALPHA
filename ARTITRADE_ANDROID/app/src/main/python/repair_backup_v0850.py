"""0.8.5: where the safety backups of a ledger repair live (owner 2026-11-29: 0.8.4 stopped all trading with "원장 무결성 오류").

Root cause of that stop (most likely, see docs/artitrade/recurrence_families.json LEDGER_GUARD_BLOCK): `ledger_rollback_guard_v002._sources` reads EVERY `*.sqlite3` file under
`ARTITRADE_PHONE_MAIN_V070/coin` and `/stock` and `LedgerAntiRollbackV002.block` stores ANY exception of that read (a backup file that is still being written, a file that later disappears) as a
PERMANENT block of all strategies. The 0.8.4 backup `pre_v0840_repair_*.sqlite3` was written INTO that tree.

Rule: a repair never creates, renames or deletes a `*.sqlite3` file inside the guarded tree. Backups go to `files/ARTITRADE_REPAIR_BACKUPS/` (outside the tree, `.bak` extension), written under a temporary
name and renamed when complete.
"""
from __future__ import annotations

import datetime as dt
import sqlite3
from pathlib import Path

KST = dt.timezone(dt.timedelta(hours=9))
ROOT_NAME = "ARTITRADE_PHONE_MAIN_V070"
BACKUP_DIR_NAME = "ARTITRADE_REPAIR_BACKUPS"
KEEP = 3


def guard_root(db_path):
    for parent in Path(db_path).resolve().parents:
        if parent.name == ROOT_NAME:
            return parent
    return None


def backup_dir(db_path):
    root = guard_root(db_path)
    if root is not None:
        return root.parent / BACKUP_DIR_NAME                        # files/ARTITRADE_REPAIR_BACKUPS, outside the guarded tree
    return Path(db_path).resolve().parent.parent / BACKUP_DIR_NAME   # tests / desktop: still outside the ledger folder


def make_backup(db_path, tag):
    db_path = Path(db_path)
    folder = backup_dir(db_path)
    folder.mkdir(parents=True, exist_ok=True)
    stamp = dt.datetime.now(KST).strftime("%Y%m%d%H%M%S")
    final = folder / ("%s_%s_%s.bak" % (tag, db_path.stem, stamp))
    temp = folder / (final.name + ".part")
    with sqlite3.connect(str(db_path)) as src, sqlite3.connect(str(temp)) as dst:
        src.backup(dst)
    temp.replace(final)
    for old in sorted(folder.glob("%s_%s_*.bak" % (tag, db_path.stem)))[:-KEEP]:
        try:
            old.unlink()
        except OSError:
            pass
    return final


def guard_status(db_path):
    """'' when the independent anti-rollback guard accepts the ledgers right now (it also advances its own checkpoint, exactly as the app's periodic check does), else the reason."""
    root = guard_root(db_path)
    if root is None:
        return ""
    try:
        import ledger_rollback_guard_v002 as guard
        guard.verify_and_checkpoint(root, require_existing=(root.parent / guard.CHECKPOINT).exists())
        return ""
    except Exception as exc:
        return type(exc).__name__ + ":" + str(exc)[:120]
