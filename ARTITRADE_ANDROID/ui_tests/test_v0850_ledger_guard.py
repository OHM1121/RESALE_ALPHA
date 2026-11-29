"""0.8.5: the ledger repair must never trip the anti-rollback guard, and a block that 0.8.4's own backups caused is released only after the guard has been re-proved."""
from __future__ import annotations

import json
import shutil
import sqlite3
import tempfile
import unittest
from pathlib import Path

import ledger_rollback_guard_v002 as guard
import ledger_unblock_v0850 as unblock
import repair_backup_v0850 as rb
import blind_stage_fix_v0850 as bf
import coin_ledger_repair_v0840 as repair
import coin_target_recovery_v0830 as ct
import test_v0830_coin_target_recovery as t0830
import test_v0840_coin_ledger_repair as t0840
from test_v0830_coin_target_recovery import Exchange, NOW_MS


def make_root(tmp):
    root = Path(tmp) / "files" / guard.ROOT_NAME
    (root / "coin" / "ma_epoch_v067").mkdir(parents=True)
    (root / guard.MARKER).write_text(json.dumps({"schema": guard.EPOCH_SCHEMA, "state": "COMMITTED", "epoch_id": "EP1", "completed_at_utc": "2026-11-01T00:00:00Z"}), encoding="utf8")
    return root


def make_db(path, rows=3):
    with sqlite3.connect(str(path)) as c:
        c.execute("CREATE TABLE executions(id INTEGER PRIMARY KEY,position_id INT,side TEXT,qty TEXT,price TEXT,at TEXT)")
        for i in range(rows):
            c.execute("INSERT INTO executions(position_id,side,qty,price,at) VALUES(?,?,?,?,?)", (i, "BUY", "1", "100", "2026-11-18T09:00:0%d+09:00" % i))


class Unblock(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = make_root(tmp.name)
        self.db = self.root / "coin" / "ma_epoch_v067" / "upbit_paper.sqlite3"
        make_db(self.db)
        guard.verify_and_checkpoint(self.root)                                         # baseline checkpoint
        self.proof = self.root.parent / guard.CHECKPOINT

    def old_style_backup(self):
        """what 0.8.4 did: a copy of the ledger INSIDE the guarded tree, seen (and tracked) by the guard."""
        backup = self.db.parent / "pre_v0840_repair_20261129232000.sqlite3"
        shutil.copy(self.db, backup)
        guard.verify_and_checkpoint(self.root)
        return backup

    def test_a_block_caused_by_the_old_backups_is_released_after_the_guard_is_re_proved(self):
        backup = self.old_style_backup()
        self.assertIn("pre_v0840", json.dumps(json.loads(self.proof.read_text())["tables"]))
        out = json.loads(unblock.run_json(str(self.root), "LEDGER_INTEGRITY_PROOF_FAILED"))
        self.assertTrue(out["unblocked"], out)
        self.assertEqual((out["moved"], out["dropped_keys"]), (1, 1))
        self.assertFalse(backup.exists())
        self.assertTrue(list((self.root.parent / rb.BACKUP_DIR_NAME).glob("pre_v0840_repair_*.bak")))
        self.assertNotIn("pre_v0840", json.dumps(json.loads(self.proof.read_text())["tables"]))
        self.assertTrue(json.loads(guard.verify_json(str(self.root), True))["ok"])               # the normal check passes afterwards

    def test_a_real_rollback_stays_blocked(self):
        self.old_style_backup()
        with sqlite3.connect(str(self.db)) as c:
            c.execute("DELETE FROM executions WHERE id=3")                                  # an older database came back: fewer fills than the witness has seen
        out = json.loads(unblock.run_json(str(self.root), "LEDGER_INTEGRITY_PROOF_FAILED"))
        self.assertFalse(out["unblocked"])
        self.assertIn("ROLLED_BACK", out["reason"])

    def test_replaced_first_fill_stays_blocked(self):
        with sqlite3.connect(str(self.db)) as c:
            c.execute("INSERT INTO executions(position_id,side,qty,price,at) VALUES(9,'BUY','1','100','2026-11-18T09:01:00+09:00')")
        guard.verify_and_checkpoint(self.root)
        with sqlite3.connect(str(self.db)) as c:
            c.execute("UPDATE executions SET price='999' WHERE id=1")
        out = json.loads(unblock.run_json(str(self.root), "x"))
        self.assertFalse(out["unblocked"])

    def test_missing_checkpoint_never_unblocks(self):
        self.proof.unlink()
        out = json.loads(unblock.run_json(str(self.root), "x"))
        self.assertFalse(out["unblocked"])

    def test_java_calls_the_unblock_before_it_refuses_and_retries_a_transient_read_error(self):
        text = (Path(__file__).resolve().parents[1] / "app/src/main/java/com/artitrade/mobile/LedgerAntiRollbackV002.java").read_text(encoding="utf-8")
        self.assertIn("ledger_unblock_v0850", text)
        self.assertLess(text.index("ledger_unblock_v0850"), text.index("LEDGER_ROLLBACK_PREVIOUSLY_BLOCKED"))
        self.assertIn("EXECUTION_DB_UNREADABLE", text)
        self.assertIn("Thread.sleep", text)


class RepairKeepsTheGuardHappy(t0830.Fixture):
    LEDGER_SUBPATH = "files/%s/coin/ma_epoch_v067" % guard.ROOT_NAME

    def setUp(self):
        super().setUp()
        from decimal import Decimal
        self.root = self.tmp_root / "files" / guard.ROOT_NAME
        (self.root / guard.MARKER).write_text(json.dumps({"schema": guard.EPOCH_SCHEMA, "state": "COMMITTED", "epoch_id": "EP1", "completed_at_utc": "2026-11-01T00:00:00Z"}), encoding="utf8")
        guard.verify_and_checkpoint(self.root)                                           # the guard has seen the open position
        with self.wallet.connect() as c:
            c.execute("BEGIN IMMEDIATE")
            p = c.execute("SELECT p.*,s.kind,s.state_json FROM positions p JOIN ma_v067_positions s ON s.position_id=p.id WHERE p.id=?", (self.pid,)).fetchone()
            self.assertTrue(self.wallet._sell(c, p, Decimal(str(p["qty"])), Decimal("100"), t0840.STOP_AT.isoformat(), "MA_NL1120_LOOKBACK_LOW_CLOSE_STOP", event_key="TEST:STOP"))
        guard.verify_and_checkpoint(self.root)                                           # ... and the normal stop sale

    def test_repair_then_guard_check_passes_and_no_sqlite_file_is_added_to_the_guarded_tree(self):
        before = {str(f) for f in self.root.rglob("*") if f.suffix == ".sqlite3"}
        res = repair.run_once(self.wallet, ct, Exchange(self.rally()).candles, Exchange(self.rally()).ticks, NOW_MS)
        self.assertEqual(res["repaired"], 1)
        self.assertEqual({str(f) for f in self.root.rglob("*") if f.suffix == ".sqlite3"}, before)
        self.assertEqual(rb.guard_status(self.wallet.path), "")
        self.assertTrue(json.loads(guard.verify_json(str(self.root), True))["ok"])
        self.assertTrue(list((self.root.parent / rb.BACKUP_DIR_NAME).glob("pre_v0840_repair_*.bak")))
        with self.wallet.connect() as c:
            self.assertIsNone(c.execute("SELECT 1 FROM issues WHERE code='REPAIR_GUARD_CHECK_V0850'").fetchone())

    def test_a_guard_failure_after_a_repair_is_reported_in_the_error_history(self):
        import unittest.mock as mock
        with mock.patch.object(rb, "guard_status", lambda p: "RollbackBlocked:TEST"):
            repair.run_once(self.wallet, ct, Exchange(self.rally()).candles, Exchange(self.rally()).ticks, NOW_MS)
        with self.wallet.connect() as c:
            self.assertIsNotNone(c.execute("SELECT 1 FROM issues WHERE code='REPAIR_GUARD_CHECK_V0850'").fetchone())


if __name__ == "__main__":
    unittest.main()
