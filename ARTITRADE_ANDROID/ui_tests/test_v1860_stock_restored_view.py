"""1.8.6: a restored ledger on a device whose Kiwoom engine is off shows its stock AT / MA records (read-only); 종가베팅 already reads its file."""
import json, os, shutil, sqlite3, tempfile, unittest
from pathlib import Path
from types import SimpleNamespace

os.environ.setdefault("ARTITRADE_DISABLE_BREADCRUMB", "1")
import android_runtime_v078 as RT
from d_storage import DStore
from d_v19_portfolio import D19PaperEngine
from stock_ma_engine import StockMAService

CODE = "005930"


def _root(base, marker=True):
    root = Path(base) / "ARTITRADE_PHONE_MAIN_V070"
    (root / "stock").mkdir(parents=True)
    if marker:
        (root / "ARTITRADE_FRESH_EPOCH_V106.json").write_text(json.dumps({"state": "COMMITTED", "epoch_id": "e1"}), "utf-8")
    return root


def _runtime(root):
    return SimpleNamespace(root=str(root), stock_runner=None, _err=lambda *a, **k: None)


def _at(root):
    store = DStore(Path(root) / "stock")
    D19PaperEngine(store)
    with store.lock, store.connect() as c:
        c.execute("""INSERT INTO positions(tf,code,market,name,ref_ts,ref_low,ref_high,ref_bodytop,entry_ts,entry_price,entry_qty,qty,
            hold_days,entry_fee,last_price,first_sell_qty,first_sold,exit_stage,exit_policy,exit_first_target)
            VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                  ("30m", CODE, "KOSDAQ", "삼성전자", "20261117093000", 2500, 3200, 2800, "20261117164344", 2600, 76, 76, 3, 40,
                   2600, 30, 0, 0, "LEGACY", 0))
        pid = c.execute("SELECT last_insert_rowid()").fetchone()[0]
        c.execute("""INSERT INTO signals(event_key,ts,tf,code,name,market,ref_ts,buy_price,target,score,features,decision)
            VALUES(?,?,?,?,?,?,?,?,?,?,?,?)""", ("sig1", "20261117093000", "30m", CODE, "삼성전자", "KOSDAQ", "20261117093000",
                                                  2500, 2800, 70.0, "{}", "BOUGHT"))
        sid = c.execute("SELECT last_insert_rowid()").fetchone()[0]
        c.execute("INSERT INTO v19_members(position_id,origin_venue,signal_id,initial_won) VALUES(?,?,?,?)", (pid, "KRX", sid, 197640))
        c.execute("""INSERT INTO executions(event_key,tf,code,name,position_id,ts,side,qty,price,gross,fees,tax,cash_after,reason,fill_method,seen_at)
            VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""", ("b1", "30m", CODE, "삼성전자", pid, "20261117164344", "BUY", 76, 2600, 197600, 40, 0,
                                                          1802360, "AT 매수", "LIVE_0D_DISPLAYED_ASK_PAPER_PROXY", "20261117164344"))
    return pid


def _ma(root):
    from ma_epoch_v062 import stock_active
    base = stock_active(root).parent.parent        # the real current epoch folder, whatever its name
    base.mkdir(parents=True)
    service = StockMAService(base, None)
    assert Path(service.db) == stock_active(root)
    with sqlite3.connect(service.db) as c:
        c.execute("INSERT OR REPLACE INTO accounts(tf,seed,cash,realized,max_positions) VALUES('30m',2000000,1700000,5000,4)")
        c.execute("""INSERT INTO positions(id,candidate_id,tf,code,name,entry_at,entry_date,entry,qty,qty0,first_qty,target,low,ref_close,
            bodytop,recovery1,peak,midpoint,last_price,hold_sessions,status)
            VALUES(1,NULL,'30m',?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                  (CODE, "삼성전자", "2026-12-10T10:00:00", "2026-12-10", 70000, 4, 4, 2, 73500, 68000, 70000, 70500, 70200, 70500,
                   70300, 70000, 5, "OPEN"))
        c.execute("""INSERT INTO executions(id,tf,position_id,code,name,ts,side,qty,price,fees,tax,net_profit,reason)
            VALUES(1,'30m',1,?,?,?,?,?,?,?,?,?,?)""", (CODE, "삼성전자", "2026-12-10T10:00:00", "BUY", 4, 70000, 40, 0, None, "MA 매수"))
    return service


class StockRestoredView(unittest.TestCase):
    def test_at_records_are_read_from_the_restored_database(self):
        with tempfile.TemporaryDirectory() as b:
            root = _root(b)
            _at(root)
            ledger = RT._stock_at_restored_v186(_runtime(root))
            self.assertIsNotNone(ledger)
            self.assertEqual([p["code"] for p in ledger["positions"]], [CODE])
            self.assertEqual([e["side"] for e in ledger["executions"]], ["BUY"])
            self.assertEqual(ledger["origin"], "RESTORED_LEDGER_ENGINE_OFF")

    def test_ma_records_are_read_from_the_restored_database_and_nothing_is_written(self):
        with tempfile.TemporaryDirectory() as b:
            root = _root(b)
            service = _ma(root)
            before = Path(service.db).read_bytes()
            ledger = RT._stock_ma_restored_v186(_runtime(root))
            self.assertIsNotNone(ledger)
            self.assertEqual([p["code"] for p in ledger["positions"]], [CODE])
            self.assertEqual([e["side"] for e in ledger["executions"]], ["BUY"])
            self.assertEqual(Path(service.db).read_bytes(), before)
            # the restored view never queues evidence rows
            self.assertFalse((root / "phone_buy_evidence_v035.sqlite3").exists())

    def test_without_a_committed_epoch_marker_or_a_database_nothing_is_shown(self):
        with tempfile.TemporaryDirectory() as b:
            root = _root(b, marker=False)
            _at(root)
            _ma(root)
            self.assertIsNone(RT._stock_at_restored_v186(_runtime(root)))
            self.assertIsNone(RT._stock_ma_restored_v186(_runtime(root)))
        with tempfile.TemporaryDirectory() as b:
            root = _root(b)
            self.assertIsNone(RT._stock_at_restored_v186(_runtime(root)))
            self.assertIsNone(RT._stock_ma_restored_v186(_runtime(root)))

    def test_the_hub_uses_it_only_when_the_stock_engine_is_off(self):
        src = Path(RT.__file__).read_text("utf-8")
        block = src[src.index("        if not self.stock_runner:\n            # 1.8.6"):]
        block = block[:block.index("_close_full(self)")]
        self.assertIn("_stock_at_restored_v186(self)", block)
        self.assertIn("_stock_ma_restored_v186(self)", block)

    def test_close_betting_reads_its_own_file_without_the_engine(self):
        with tempfile.TemporaryDirectory() as b:
            root = _root(b)
            from at_close_store import AtCloseStore
            store = AtCloseStore(root / "stock" / "close")
            with sqlite3.connect(store.db_path) as c:
                cols = [r[1] for r in c.execute("PRAGMA table_info(positions)")]
                row = {"strategy": "CLOSE", "code": CODE, "name": "삼성전자", "status": "OPEN", "entry_ts": "2026-12-10T15:20:00",
                       "entry_price": 70000, "qty": 3, "last_price": 70500, "qty0": 3}
                use = {k: v for k, v in row.items() if k in cols}
                for r in c.execute("PRAGMA table_info(positions)").fetchall():
                    if r[3] and r[4] is None and not r[5] and r[1] not in use:        # NOT NULL without default
                        use[r[1]] = 0 if "INT" in (r[2] or "").upper() else ""
                c.execute("INSERT INTO positions(%s) VALUES(%s)" % (",".join(use), ",".join("?" * len(use))), list(use.values()))
            ledger = RT._close_full(_runtime(root))
            self.assertEqual([p["code"] for p in ledger["positions"]], ["005930"])


if __name__ == "__main__":
    unittest.main()
