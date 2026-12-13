"""1.8.5: a restored ledger on a device whose Kiwoom engine is off still shows its 수급매매 records."""
import json, os, tempfile, unittest
from pathlib import Path

os.environ.setdefault("ARTITRADE_DISABLE_BREADCRUMB", "1")
import android_runtime_v078 as RT

STATE = {
    "cash": 1_500_000, "realized": 12_345, "cfg": {"seed": 2_000_000},
    "positions": {"005930": {"qty": 3, "entry_price": 70000, "cost_basis": 210500, "entry_date": "2026-12-10",
                              "name": "삼성전자", "stage": "HOLD", "gmo_score": 71.5}},
    "buy_fills": [{"code": "005930", "time": "2026-12-10T09:01:02+09:00", "qty": 3, "price": 70000, "purpose": "D1_BUY"},
                  {"code": "000660", "time": "2026-12-08T09:01:02+09:00", "qty": 2, "price": 150000, "purpose": "D1_BUY"}],
    "fills": [{"code": "000660", "time": "2026-12-11T10:00:00+09:00", "qty": 2, "price": 157500, "net_profit": 12345,
               "purpose": "FIRST_TARGET"}],
    "orders": {"o1": {"code": "035420", "side": "BUY", "state": "NEW", "requested": 4, "filled": 0, "limit": 200000,
                       "time": "2026-12-12T15:30:00+09:00", "purpose": "D1_BUY"}},
    "signals": {"005930": {"name": "삼성전자"}, "000660": {"name": "SK하이닉스"}, "035420": {"name": "NAVER"}},
}


def _root(base, marker=True, state=True):
    root = Path(base) / "ARTITRADE_PHONE_MAIN_V070"
    (root / "stock").mkdir(parents=True)
    if marker:
        (root / "ARTITRADE_FRESH_EPOCH_V106.json").write_text(
            json.dumps({"state": "COMMITTED", "epoch_id": "e1"}), "utf-8")
    if state:
        (root / "stock" / "PROJECTGMO_V1.0_account_state.json").write_text(json.dumps(STATE), "utf-8")
    return root


class GmoRestoredView(unittest.TestCase):
    def test_restored_files_show_holdings_fills_and_pending_without_the_engine(self):
        with tempfile.TemporaryDirectory() as b:
            got = RT._gmo_restored_ledger_v185(_root(b))
            self.assertIsNotNone(got)
            ledger = got[0]
            self.assertEqual([p["code"] for p in ledger["positions"]], ["005930"])
            self.assertEqual(ledger["positions"][0]["name"], "삼성전자")
            self.assertEqual({e["side"] for e in ledger["executions"]}, {"BUY", "SELL"})
            self.assertEqual(len(ledger["executions"]), 3)
            self.assertEqual([p["code"] for p in ledger["pending"]], ["035420"])
            self.assertEqual(ledger["origin"], "RESTORED_LEDGER_ENGINE_OFF")

    def test_the_restored_view_needs_no_research_database_and_records_its_outcome(self):
        with tempfile.TemporaryDirectory() as b:
            root = _root(b)
            (root / "stock" / "PROJECTGMO_V1.0_research.sqlite3").write_bytes(b"not a database")        # a broken research DB must not hide the holdings
            got = RT._gmo_restored_ledger_v185(root)
            self.assertIsNotNone(got)
            self.assertEqual([p["code"] for p in got[0]["positions"]], ["005930"])
            RT._restored_status_v187(root, "gmo", "SHOWN positions=1")
            status = json.loads((root / "stock" / "restored_view_status_v187.json").read_text("utf-8"))
            self.assertEqual(status["gmo"]["outcome"], "SHOWN positions=1")

    def test_a_ledger_without_a_committed_epoch_marker_is_not_read(self):
        with tempfile.TemporaryDirectory() as b:
            self.assertIsNone(RT._gmo_restored_ledger_v185(_root(b, marker=False)))

    def test_no_state_file_shows_nothing(self):
        with tempfile.TemporaryDirectory() as b:
            self.assertIsNone(RT._gmo_restored_ledger_v185(_root(b, state=False)))

    def test_the_engine_off_branch_uses_it_and_a_running_engine_does_not(self):
        src = Path(RT.__file__).read_text("utf-8")
        branch = src[src.index("'message':'NATIVE_GMO_ENGINE_START_PENDING'"):]
        branch = branch[:branch.index("except Exception as exc:")]
        self.assertIn("_gmo_restored_ledger_v185(self.root)", branch)
        running = src[src.index("gmo=getattr(self.stock_runner,'gmo',None) if self.stock_runner else None"):]
        running = running[:running.index("'message':'NATIVE_GMO_ENGINE_START_PENDING'")]
        self.assertNotIn("_gmo_restored_ledger_v185", running)


if __name__ == "__main__":
    unittest.main()
