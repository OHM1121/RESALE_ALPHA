"""1.8.3 (owner 2026-12-13: the S21+ battery swells, the ledger must move to a PC emulator without Tailscale): import of a "전체 원장 백업" into a FRESH install.

The backup of the old phone is the split ZIP set (`..._LEDGER_BACKUP_..._PART_001_OF_00N.zip`, SHA-256 checked fragments). Copying its files by hand into the app folder is refused by the app's own
ledger guards (epoch marker + two independent witnesses + monotonic row counts). This module does the move the way the guards allow it:

  1. rebuild the tree from the parts into a temporary folder (the bundle's own recover(): every fragment SHA-256 verified);
  2. refuse unless the restored tree carries a COMMITTED epoch marker and at least one ledger database;
  3. refuse unless the live ledger of THIS install has no execution at all (a fresh install) - an existing record is never overwritten;
  4. keep the live folder as `ARTITRADE_PHONE_MAIN_V070.before_import_<time>`, move the restored tree in (the reports of the bundle (`analysis/`) are left out);
  5. delete the disk witness; the caller clears the two SharedPreferences witnesses. The next start finds a COMMITTED marker and NO witness, so the guards take the restored ledger as the baseline
     (they only ever refuse an older state than a witness they already hold).
API keys and passwords are not part of the backup: they are typed again on the new device.
"""
from __future__ import annotations
import json
import os
import shutil
import sqlite3
import time
from contextlib import closing
from pathlib import Path

ROOT_NAME = "ARTITRADE_PHONE_MAIN_V070"
MARKER = "ARTITRADE_FRESH_EPOCH_V106.json"
DISK_WITNESS = "ARTITRADE_LEDGER_GUARD_V002.json"
WITNESS_PREFS = ("artitrade_fresh_epoch_applied_v106", "artitrade_ledger_guard_v002")


def find_first_part(folder):
    """The newest `..._LEDGER_BACKUP_..._PART_001_OF_...zip` of a folder (the parts of one backup share the prefix)."""
    cands = [p for p in Path(folder).glob("*_LEDGER_BACKUP_*_PART_001_OF_*.zip")]
    if not cands:
        return None
    return sorted(cands, key=lambda p: (p.stat().st_mtime, p.name))[-1]


def _recover(first, out):
    from android_research_bundle import RESTORE_PARTS_PY
    ns = {"__name__": "restore_parts_embedded"}
    exec(compile(RESTORE_PARTS_PY, "restore_parts.py", "exec"), ns)
    return ns["recover"](first, out)


def executions_in(root):
    """Number of execution rows over every SQLite file of a ledger tree (read-only)."""
    n = 0
    for p in Path(root).rglob("*.sqlite3"):
        try:
            with closing(sqlite3.connect(p.resolve().as_uri() + "?mode=ro", uri=True, timeout=2)) as c:
                tabs = {r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")}
                if "executions" in tabs:
                    n += int(c.execute("SELECT COUNT(*) FROM executions").fetchone()[0])
        except sqlite3.Error:
            continue
    return n


def restore(folder, files_dir, now=None, replace_existing=False):
    """-> dict(ok, reason|..., counts). Never raises: every refusal is a reason code."""
    now = int(now or time.time())
    try:
        first = find_first_part(folder)
        if first is None:
            return {"ok": False, "reason": "NO_LEDGER_BACKUP_PARTS_IN_FOLDER"}
        files_dir = Path(files_dir)
        live = files_dir / ROOT_NAME
        if live.is_dir() and executions_in(live) > 0 and not replace_existing:
            return {"ok": False, "reason": "LIVE_LEDGER_HAS_TRADES_NOT_OVERWRITTEN"}      # the app asks the owner; with replace_existing the old folder is KEPT, never deleted
        tmp = files_dir / "ARTITRADE_IMPORT_TMP"
        if tmp.exists():
            shutil.rmtree(tmp)
        try:
            _recover(first, tmp)
        except Exception as exc:
            shutil.rmtree(tmp, ignore_errors=True)
            return {"ok": False, "reason": "BACKUP_PARTS_INVALID", "detail": (type(exc).__name__ + ": " + str(exc))[:160]}
        shutil.rmtree(tmp / "analysis", ignore_errors=True)
        marker = tmp / MARKER
        try:
            m = json.loads(marker.read_text("utf-8"))
        except (OSError, ValueError):
            m = {}
        if m.get("state") != "COMMITTED" or not m.get("epoch_id"):
            shutil.rmtree(tmp, ignore_errors=True)
            return {"ok": False, "reason": "BACKUP_HAS_NO_COMMITTED_EPOCH_MARKER"}
        executions = executions_in(tmp)
        dbs = sum(1 for _ in tmp.rglob("*.sqlite3"))
        if dbs == 0:
            shutil.rmtree(tmp, ignore_errors=True)
            return {"ok": False, "reason": "BACKUP_HAS_NO_LEDGER_DATABASE"}
        kept = None
        if live.exists():
            kept = files_dir / (ROOT_NAME + ".before_import_%d" % now)
            os.replace(live, kept)
        os.replace(tmp, live)
        try:
            (files_dir / DISK_WITNESS).unlink()
        except FileNotFoundError:
            pass
        return {"ok": True, "reason": "IMPORTED", "epoch_id": m["epoch_id"], "databases": dbs, "executions": executions,
                "kept_previous_as": kept.name if kept else "", "clear_prefs": list(WITNESS_PREFS), "part": first.name}
    except Exception as exc:
        return {"ok": False, "reason": "IMPORT_ERROR", "detail": (type(exc).__name__ + ": " + str(exc))[:160]}


def restore_json(folder, files_dir, replace_existing=""):
    return json.dumps(restore(folder, files_dir, replace_existing=bool(str(replace_existing))), ensure_ascii=False)
