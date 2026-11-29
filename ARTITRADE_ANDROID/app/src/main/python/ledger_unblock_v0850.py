"""0.8.5: evidence-based release of a LEDGER block that 0.8.4's own repair backups caused (owner 2026-11-29 23:26: "원장 무결성 오류 · 매매 중단").

`LedgerAntiRollbackV002.block` stores the block PERMANENTLY in SharedPreferences, so even a fixed app stays blocked. This module is called by `LedgerAntiRollbackV002.verify` BEFORE it refuses a
previously blocked ledger. It never trusts the stored reason; it re-proves the ledgers:

1. the repair backups `pre_v08*_repair_*` that 0.8.4 wrote INTO the guarded tree are moved out (to `files/ARTITRADE_REPAIR_BACKUPS`, `.bak`) and their keys are removed from the guard's checkpoint (they are artifacts of the
   repair, not ledgers);
2. the unchanged guard check `verify_and_checkpoint(root, require_existing=True)` runs: execution counts and highest row ids must not have decreased, the original first fill must be unchanged, no previous-epoch fill
   may reappear, nothing may be unreadable. A REAL rollback (an older database restored) fails this check again and the block stays.
Only when that check passes is the block released. Nothing else of the checkpoint is touched, nothing is restored, no ledger row is changed.
"""
from __future__ import annotations

import json
import shutil
from pathlib import Path

ARTIFACT_PREFIXES = ("pre_v0840_repair_", "pre_v0850_repair_")


def _is_artifact(name):
    return name.startswith(ARTIFACT_PREFIXES)


def run_json(root, blocked_reason=""):
    import ledger_rollback_guard_v002 as guard
    out = {"unblocked": False, "stored_reason": str(blocked_reason)[:120], "moved": 0, "dropped_keys": 0, "reason": ""}
    try:
        root = guard._root(root)
        epoch, _ = guard._epoch(root)
        from repair_backup_v0850 import BACKUP_DIR_NAME
        folder = root.parent / BACKUP_DIR_NAME
        for f in list(root.rglob("*")):
            if f.is_file() and not f.is_symlink() and _is_artifact(f.name):
                folder.mkdir(parents=True, exist_ok=True)
                target = folder / (f.name.rsplit(".", 1)[0] + ".bak")
                shutil.move(str(f), str(target))
                for suffix in ("-wal", "-shm"):
                    extra = f.with_name(f.name + suffix)
                    if extra.exists():
                        extra.unlink()
                out["moved"] += 1
        proof = root.parent / guard.CHECKPOINT
        doc = guard._read_checkpoint(proof, epoch)
        if doc is not None:
            tables = dict(doc["tables"])
            drop = [k for k in tables if _is_artifact(k.split("#")[0].rsplit("/", 1)[-1])]
            for k in drop:
                tables.pop(k)
            if drop:
                doc["tables"] = tables
                guard._write_checkpoint(proof, doc)
            out["dropped_keys"] = len(drop)
        guard.verify_and_checkpoint(root, require_existing=True)         # a missing checkpoint never becomes a fresh baseline
        out["unblocked"] = True
    except Exception as exc:                                              # a real rollback or an unreadable ledger stays blocked
        out["reason"] = type(exc).__name__ + ":" + str(exc)[:160]
    return json.dumps(out, ensure_ascii=False, sort_keys=True)
