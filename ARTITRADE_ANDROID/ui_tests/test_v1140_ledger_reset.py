"""0.1.3 one-time PAPER ledger reset for everything except the GMO ledger.

Synthetic data only. The reset must (a) empty AT/MA/Trend/CW ledgers with exact
cash and realized-P&L reversal, (b) never open GMO files, (c) never delete REAL or
broker-linked rows, (d) restore every wallet when it fails before the witness
rebase, (e) keep the independent anti-rollback guard satisfied, (f) run once.
"""
import hashlib
import json
import os
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ledger_reset_v114 as reset
import ledger_rollback_guard_v002 as guard
from test_v012_legacy_purge_and_holding_frame import coin_fixture, db, read

try:
    from at_close_store import AtCloseStore
    NATIVE = True
except Exception:  # pragma: no cover - engine not on sys.path
    NATIVE = False

EPOCH_START = "2026-11-18T00:00:00+00:00"


def make_root(tmp):
    files = Path(tmp) / "files"
    root = files / "ARTITRADE_PHONE_MAIN_V070"
    root.mkdir(parents=True)
    (root / guard.MARKER).write_text(json.dumps(dict(
        schema=guard.EPOCH_SCHEMA, epoch_id="SIM_EPOCH_0130", state="COMMITTED",
        completed_at_utc=EPOCH_START)))
    return root


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def add_open_and_closed_coin(path):
    """A NEW-policy OPEN holding and a CLOSED position with a SELL, both PAPER."""
    with sqlite3.connect(path) as c:
        c.execute("""INSERT INTO positions VALUES(2,'5m','KRW-NEW','new_ref',
            '2026-11-19T15:03:00+09:00','100','10','10','OPEN')""")
        c.execute("""INSERT INTO executions VALUES(2,2,'5m','KRW-NEW',
            '2026-11-19T15:03:00+09:00','BUY','10','100',1,0,0,'NL1118_BUY',1988994)""")
        c.execute("""INSERT INTO positions VALUES(3,'5m','KRW-WIN','win_ref',
            '2026-11-19T15:04:00+09:00','100','10','0','CLOSED')""")
        c.execute("""INSERT INTO executions VALUES(3,3,'5m','KRW-WIN',
            '2026-11-19T15:04:00+09:00','BUY','10','100',1,0,0,'NL1118_BUY',1987993)""")
        c.execute("""INSERT INTO executions VALUES(4,3,'5m','KRW-WIN',
            '2026-11-19T15:09:00+09:00','SELL','10','110',1,0,98,'NL1118_TP1',1989092)""")
        # cash now: seed -5(old buy) -1001 -1001 +1099-... computed below
        c.execute("UPDATE wallets SET cash=1989995-1001-1001+1099, realized=98 WHERE tf='5m'")


class CoinWalletReset(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory(prefix="artitrade-v1140-")
        self.addCleanup(d.cleanup)
        self.root = Path(d.name)

    def test_every_position_open_closed_old_and_new_is_removed_and_cash_returns_to_seed(self):
        path = self.root / "coin" / "base" / "upbit_paper.sqlite3"
        coin_fixture(path)
        add_open_and_closed_coin(path)
        result = reset._apply_wallet(path, "coin_at", self.root)
        self.assertEqual((result["removed"], result["fills"]), (3, 4))
        self.assertTrue(result["fully_done"])
        for table in ("positions", "executions", "orders"):
            self.assertEqual(read(path, "SELECT COUNT(*) FROM %s" % table), [(0,)], table)
        self.assertEqual(read(path, "SELECT COUNT(*) FROM candidates"), [(1,)])      # research rows of coin candidates stay
        self.assertEqual(read(path, "SELECT cash,realized FROM wallets"), [(2000000, 0)])
        self.assertTrue(reset._apply_wallet(path, "coin_at", self.root)["already"])

    def test_schema_and_seed_survive_so_the_engine_needs_no_change(self):
        path = self.root / "coin" / "base" / "upbit_paper.sqlite3"
        coin_fixture(path)
        before = read(path, "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")
        reset._apply_wallet(path, "coin_at", self.root)
        after = read(path, "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")
        self.assertEqual([x for x in after if x not in before],
                         [("ledger_reset_v114_marker",)])
        self.assertEqual(read(path, "SELECT seed FROM wallets"), [(2000000,)])

    def test_live_or_broker_linked_wallet_is_left_completely_untouched(self):
        path = self.root / "stock" / "trend" / "market_trend_wallet_v054.sqlite3"
        db(path, """CREATE TABLE accounts(tf TEXT PRIMARY KEY,cash INTEGER,realized INTEGER,seed INTEGER);
            INSERT INTO accounts VALUES('30m',1000000,0,2000000);
            CREATE TABLE positions(id INTEGER PRIMARY KEY,tf TEXT,symbol TEXT,entry TEXT,
                qty0 REAL,qty REAL,status TEXT,execution_mode TEXT,broker_order_id TEXT,payload TEXT);
            INSERT INTO positions VALUES(1,'30m','005930','100',10,10,'TREND_OPEN','LIVE','123456','{}');
            CREATE TABLE executions(id INTEGER PRIMARY KEY,position_id INTEGER,tf TEXT,side TEXT,
                qty REAL,price REAL,fees INTEGER,tax INTEGER,net_pnl INTEGER);
            INSERT INTO executions VALUES(1,1,'30m','BUY',10,100,1,0,0);""")
        out = reset._apply_wallet(path, "stock_trend", self.root)
        self.assertEqual(out["reason"], "LIVE_OR_BROKER_EVIDENCE_FAIL_CLOSED")
        self.assertEqual(read(path, "SELECT COUNT(*) FROM positions"), [(1,)])
        self.assertEqual(read(path, "SELECT cash FROM accounts"), [(1000000,)])

    def test_unprovable_position_is_kept_and_reported_not_guessed(self):
        path = self.root / "coin" / "base" / "upbit_paper.sqlite3"
        coin_fixture(path)
        with sqlite3.connect(path) as c:      # a position with no BUY receipt
            c.execute("""INSERT INTO positions VALUES(9,'5m','KRW-X','r','2026-11-19T15:00:00+09:00',
                '1','1','1','OPEN')""")
        out = reset._apply_wallet(path, "coin_at", self.root)
        self.assertEqual(out["removed"], 1)
        self.assertEqual(out["skip_reasons"], {"MISSING_ORIGINAL_BUY_RECEIPT": 1})
        self.assertFalse(out["fully_done"])
        self.assertEqual(read(path, "SELECT id FROM positions"), [(9,)])

    def test_gmo_can_never_be_a_reset_target(self):
        self.assertTrue(all("gmo" not in rel.lower() for _, rel in reset.SPECS))      # the GMO JSON is reset by run_gmo_once, never as a SQLite wallet
        with patch.object(reset, "SPECS", (("stock_at", "stock/PROJECTGMO_V1.0_x.sqlite3"),)):
            with self.assertRaises(reset.UnsafeLedgerReset):
                reset._active(self.root)


@unittest.skipUnless(NATIVE, "needs the original engine on sys.path")
class CloseBettingWallet(unittest.TestCase):
    def make(self, tmp):
        root = Path(tmp) / "close"
        store = AtCloseStore(root)
        path = root / "AT_CLOSE_PAPER.sqlite3"
        with store.connect() as c:
            seed = c.execute("SELECT strategy,seed FROM wallets").fetchone()
            strategy, seed = seed["strategy"], int(seed["seed"])
            c.execute("""INSERT INTO positions(id,strategy,code,name,status,entry_ts,entry_date,
                deadline_date,entry_price,entry_qty,qty,entry_fee,signal_id,peak_price,trough_price,
                last_price) VALUES(1,?,'005930','T','OPEN','2026-11-19T15:21:00+09:00','2026-11-19',
                '2026-11-20',1000,10,10,5,NULL,1000,1000,1000)""", (strategy,))
            c.execute("""INSERT INTO executions(ts,strategy,position_id,code,name,side,qty,price,fee,tax,
                cash_after,reason,net_realized) VALUES('2026-11-19T15:21:00+09:00',?,1,'005930','T',
                'BUY',10,1000,5,0,?, 'CLOSE_BUY',0)""", (strategy, seed - 10005))
            c.execute("UPDATE wallets SET cash=? WHERE strategy=?", (seed - 10005, strategy))
        return root, path, strategy, seed

    def test_close_wallet_reset_to_seed(self):
        with tempfile.TemporaryDirectory() as tmp:
            root, path, strategy, seed = self.make(tmp)
            out = reset._apply_close(path, root)
            self.assertEqual((out["removed"], out["fills"]), (1, 1))
            self.assertEqual(read(path, "SELECT COUNT(*) FROM positions"), [(0,)])
            self.assertEqual(read(path, "SELECT COUNT(*) FROM executions"), [(0,)])
            self.assertEqual(read(path, "SELECT cash,realized FROM wallets WHERE strategy='%s'" % strategy),
                             [(seed, 0)])

    def test_close_wallet_that_does_not_reconcile_is_untouched(self):
        with tempfile.TemporaryDirectory() as tmp:
            root, path, strategy, seed = self.make(tmp)
            with sqlite3.connect(path) as c:
                c.execute("UPDATE wallets SET cash=cash+7")      # drift nobody can explain
            out = reset._apply_close(path, root)
            self.assertEqual(out["reason"], "CLOSE_CASH_NOT_RECONCILABLE_TO_SEED")
            self.assertEqual(read(path, "SELECT COUNT(*) FROM executions"), [(1,)])


class EndToEnd(unittest.TestCase):
    def build(self, tmp):
        root = make_root(tmp)
        coin = root / "coin" / "base" / "upbit_paper.sqlite3"
        coin_fixture(coin)
        add_open_and_closed_coin(coin)
        # GMO ledger: account-state JSON + a research DB WITH an executions table.
        gmo_json = root / "stock" / "PROJECTGMO_V1.0_account_state.json"
        gmo_json.parent.mkdir(parents=True, exist_ok=True)
        gmo_json.write_text(json.dumps({"positions": {"005930": {"qty": 2}},
                                        "fills": [{"code": "005930"}]}))
        gmo_db = root / "stock" / "PROJECTGMO_V1.0_research.sqlite3"
        db(gmo_db, """CREATE TABLE executions(id INTEGER PRIMARY KEY,side TEXT,qty REAL,price REAL,ts TEXT);
            INSERT INTO executions VALUES(1,'BUY',2,70000,'2026-11-19T09:05:00+09:00');""")
        guard.verify_and_checkpoint(str(root), require_existing=False)
        return root, coin, gmo_json, gmo_db

    def test_full_run_clears_non_gmo_keeps_gmo_bytes_and_satisfies_the_guard(self):
        with tempfile.TemporaryDirectory() as tmp:
            root, coin, gmo_json, gmo_db = self.build(tmp)
            before = (sha(gmo_json), sha(gmo_db))
            result = reset.run_once(str(root))
            self.assertEqual(result["status"], "DONE", result)
            self.assertEqual(read(coin, "SELECT COUNT(*) FROM positions"), [(0,)])
            self.assertEqual(read(coin, "SELECT cash,realized FROM wallets"), [(2000000, 0)])
            self.assertEqual(before, (sha(gmo_json), sha(gmo_db)), "GMO files must be byte-identical")
            self.assertEqual(reset.run_once(str(root))["status"], "ALREADY_RESET")
            self.assertTrue(guard.verify_and_checkpoint(str(root), require_existing=True)["ok"])
            # new trades after the reset are accepted by the guard (monotonic from zero)
            with sqlite3.connect(coin) as c:
                c.execute("""INSERT INTO positions VALUES(11,'5m','KRW-AFTER','a','2026-11-20T10:00:00+09:00',
                    '100','1','1','OPEN')""")
                c.execute("""INSERT INTO executions VALUES(11,11,'5m','KRW-AFTER','2026-11-20T10:00:00+09:00',
                    'BUY','1','100',0,0,0,'NL1120',1999900)""")
            self.assertTrue(guard.verify_and_checkpoint(str(root), require_existing=True)["ok"])

    def test_failure_before_the_witness_swap_restores_every_wallet(self):
        with tempfile.TemporaryDirectory() as tmp:
            root, coin, gmo_json, gmo_db = self.build(tmp)
            cp = root.parent / guard.CHECKPOINT
            snapshot = (sha(coin), sha(cp))
            original = read(coin, "SELECT COUNT(*) FROM executions")
            with patch.object(reset, "_apply_wallet", side_effect=RuntimeError("boom")):
                with self.assertRaises(RuntimeError):
                    reset.run_once(str(root))
            self.assertEqual(read(coin, "SELECT COUNT(*) FROM executions"), original)
            self.assertEqual(sha(cp), snapshot[1], "witness must be unchanged")
            self.assertFalse((root.parent / "ARTITRADE_LEDGER_RESET_V114_DONE.json").exists())
            self.assertTrue(guard.verify_and_checkpoint(str(root), require_existing=True)["ok"])
            # a later clean start can still finish the reset
            self.assertEqual(reset.run_once(str(root))["status"], "DONE")

    def test_real_trading_mode_never_resets(self):
        with tempfile.TemporaryDirectory() as tmp:
            root, coin, *_ = self.build(tmp)
            with patch.dict(os.environ, {"ARTITRADE_REAL_MODE": "1"}):
                self.assertIn("skipped", reset.run_once(str(root)))
            self.assertEqual(read(coin, "SELECT COUNT(*) FROM positions"), [(3,)])

    def test_unreconciled_leftovers_are_reported_as_partial_not_hidden(self):
        with tempfile.TemporaryDirectory() as tmp:
            root, coin, *_ = self.build(tmp)
            with sqlite3.connect(coin) as c:
                c.execute("""INSERT INTO positions VALUES(9,'5m','KRW-X','r','2026-11-19T15:00:00+09:00',
                    '1','1','1','OPEN')""")
            result = reset.run_once(str(root))
            self.assertEqual(result["status"], "PARTIAL")
            self.assertEqual(read(coin, "SELECT id FROM positions"), [(9,)])


class ShortLedgers(unittest.TestCase):
    """1.1.4: the two virtual-short ledgers (1.1.3) are reset like every other trading ledger."""

    def fill(self, root):
        import short_ledger_v120 as LG
        t = {"id": "reference:TESTUSDT:5m:2026-12-04T12:00:00+00:00", "kind": "reference", "symbol": "TESTUSDT",
             "frame": "5m", "ref_at": "2026-12-04T12:00:00+00:00", "filled_ms": 1796385900000, "hold_hours": 24}
        out = {}
        for kind in ("reference", "ma"):
            led = LG.Ledger(str(root), kind, lambda e: (-5.0, 100.0))
            t2 = dict(t, kind=kind, id=kind + ":TESTUSDT:5m:x")
            led.open_position(t2, "SHORT_FULL", 100.0)
            led.record_sale(t2, "SHORT_FULL", t2["filled_ms"] + 60000, 0.3, 98.0, 0.6, 0.01, "TP1")
            led.close()
            out[kind] = led.path
        return out

    def test_short_ledgers_return_to_seed_with_no_positions_or_fills(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = make_root(tmp)
            paths = self.fill(root)
            for kind, path in paths.items():
                self.assertGreater(read(path, "SELECT COUNT(*) FROM executions")[0][0], 0)
                out = reset._apply_short(path, "short_ref" if kind == "reference" else "short_ma")
                self.assertTrue(out["fully_done"])
                self.assertEqual(read(path, "SELECT COUNT(*) FROM positions"), [(0,)])
                self.assertEqual(read(path, "SELECT COUNT(*) FROM executions"), [(0,)])
                self.assertEqual(read(path, "SELECT COUNT(*) FROM wallets WHERE cash<>seed OR realized<>0"), [(0,)])
                self.assertEqual(read(path, "SELECT COUNT(*) FROM wallets"), [(24,)])
                self.assertTrue(reset._apply_short(path, "x")["already"])

    def test_full_run_includes_short_ledgers_and_the_guard_accepts_them(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = make_root(tmp)
            coin = root / "coin" / "base" / "upbit_paper.sqlite3"
            coin_fixture(coin)
            add_open_and_closed_coin(coin)
            paths = self.fill(root)
            guard.verify_and_checkpoint(str(root), require_existing=False)
            result = reset.run_once(str(root))
            self.assertEqual(result["status"], "DONE", result)
            for path in paths.values():
                self.assertEqual(read(path, "SELECT COUNT(*) FROM executions"), [(0,)])
            self.assertTrue(guard.verify_and_checkpoint(str(root), require_existing=True)["ok"])
            self.assertEqual(reset.run_once(str(root))["status"], "ALREADY_RESET")

    def test_other_data_survives_the_reset(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = make_root(tmp)
            coin = root / "coin" / "base" / "upbit_paper.sqlite3"
            coin_fixture(coin)
            add_open_and_closed_coin(coin)
            keep = root / "coin" / "keep_candles.sqlite3"
            db(keep, "CREATE TABLE bars(k TEXT,v REAL); INSERT INTO bars VALUES('a',1.5);"
                     "CREATE TABLE market_score_journal(ts TEXT,score REAL); INSERT INTO market_score_journal VALUES('t',3.0);")
            note = root / "coin" / "research_notes.json"
            note.write_text('{"x":1}')
            before = (sha(keep), sha(note))
            self.paths = self.fill(root)
            guard.verify_and_checkpoint(str(root), require_existing=False)
            self.assertEqual(reset.run_once(str(root))["status"], "DONE")
            self.assertEqual(before, (sha(keep), sha(note)))


class GmoLedger(unittest.TestCase):
    """1.1.6: the owner's reset means performance AND holdings of every strategy, supply-demand (수급매매) included."""

    def state(self):
        return {"version": "PROJECTGMO V1.1", "cfg": {"seed": 2000000.0}, "cash": 1463955.62, "realized": 476.1,
                "positions": {"000680": {"code": "000680", "qty": 166}}, "orders": {"PROJECTGMO-0000001": {"id": "PROJECTGMO-0000001", "state": "FILLED"}},
                "fills": [{"code": "003380", "net_profit": 476.1}], "buy_fills": [{"code": "000680"}], "reversed_fills": [],
                "signals": {"000680": {"code": "000680"}}, "signal_scores": {"000680": 60}, "used": ["000680|2026-11-19"],
                "audit": [{"kind": "OLD", "detail": "x", "code": "", "time": ""}], "next_id": 7}

    def build(self, tmp):
        root = make_root(tmp)
        path = root / "stock" / "PROJECTGMO_V1.0_account_state.json"
        path.parent.mkdir(parents=True)
        path.write_text(json.dumps(self.state()))
        (root / "stock" / "gmo_held_lane_v0550.json").write_text(json.dumps({"version": "X", "codes": {"000680": 1}}))
        return root, path

    def test_wallet_back_to_seed_positions_orders_fills_gone_research_kept(self):
        with tempfile.TemporaryDirectory() as tmp:
            root, path = self.build(tmp)
            out = reset.run_gmo_once(str(root))
            self.assertEqual(out["status"], "DONE")
            st = json.loads(path.read_text())
            self.assertEqual((st["cash"], st["realized"]), (2000000.0, 0.0))
            for key, empty in (("positions", {}), ("orders", {}), ("fills", []), ("buy_fills", []), ("reversed_fills", [])):
                self.assertEqual(st[key], empty, key)
            self.assertEqual((st["signals"], st["signal_scores"], st["used"], st["next_id"]), (self.state()["signals"], {"000680": 60}, ["000680|2026-11-19"], 7))
            self.assertEqual(st["audit"][0]["kind"], "OLD")
            self.assertEqual(st["audit"][-1]["kind"], "PAPER_LEDGER_RESET_V116")
            lane = json.loads((root / "stock" / "gmo_held_lane_v0550.json").read_text())
            self.assertEqual(lane["codes"], {})

    def test_backup_outside_the_tree_once_only_and_a_second_run_changes_nothing(self):
        with tempfile.TemporaryDirectory() as tmp:
            root, path = self.build(tmp)
            before = path.read_bytes()
            reset.run_gmo_once(str(root))
            backup = root.parent / reset.GMO_BACKUP
            self.assertEqual(backup.read_bytes(), before)
            after = path.read_bytes()
            self.assertEqual(reset.run_gmo_once(str(root))["status"], "ALREADY_RESET")
            self.assertEqual(path.read_bytes(), after)

    def test_real_mode_missing_state_and_broker_traces_do_nothing(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = make_root(tmp)
            self.assertEqual(reset.run_gmo_once(str(root))["status"], "NO_GMO_STATE")
        with tempfile.TemporaryDirectory() as tmp:
            root, path = self.build(tmp)
            with patch.dict(os.environ, {"ARTITRADE_REAL_MODE": "1"}):
                self.assertIn("skipped", reset.run_gmo_once(str(root)))
            self.assertEqual(json.loads(path.read_text())["cash"], 1463955.62)
            st = self.state()
            st["orders"]["PROJECTGMO-0000001"]["note"] = "KIWOOM_ORDER_NO 123"
            path.write_text(json.dumps(st))
            self.assertEqual(reset.run_gmo_once(str(root))["status"], "LIVE_OR_BROKER_EVIDENCE_FAIL_CLOSED")

    def test_run_json_resets_gmo_even_when_the_other_wallets_were_done_before_and_survives_a_gmo_failure(self):
        with tempfile.TemporaryDirectory() as tmp:
            root, path = self.build(tmp)
            guard.verify_and_checkpoint(str(root), require_existing=False)
            reset.run_once(str(root))                                            # the 1.1.4 behaviour: everything but GMO
            self.assertEqual(json.loads(path.read_text())["cash"], 1463955.62)
            out = json.loads(reset.run_json(str(root)))
            self.assertEqual(out["status"], "ALREADY_RESET")
            self.assertEqual(out["gmo"]["status"], "DONE")
            self.assertEqual(json.loads(path.read_text())["positions"], {})
        with tempfile.TemporaryDirectory() as tmp:
            root, path = self.build(tmp)
            guard.verify_and_checkpoint(str(root), require_existing=False)
            with patch.object(reset, "run_gmo_once", side_effect=ValueError("boom")):
                out = json.loads(reset.run_json(str(root)))
            self.assertEqual(out["gmo"]["status"], "GMO_RESET_FAILED")
            self.assertIn(out["status"], ("DONE", "NO_SOURCE_WALLETS"))             # the other wallets' result stays as it was (this fixture has none)

    def test_the_vendor_engine_loads_the_reset_state(self):
        try:
            from projectgmo.engine import Engine
        except Exception:
            self.skipTest("vendor engine not on sys.path")
        real = Path("/tmp/claude-0/err1204/restored/stock/PROJECTGMO_V1.0_account_state.json")
        with tempfile.TemporaryDirectory() as tmp:
            root = make_root(tmp)
            path = root / "stock" / "PROJECTGMO_V1.0_account_state.json"
            path.parent.mkdir(parents=True)
            if real.is_file():
                path.write_bytes(real.read_bytes())                              # a copy of a real phone state (local only)
            else:
                self.skipTest("no real state copy here")
            reset.run_gmo_once(str(root))
            eng = Engine.from_state(path.read_text())
            self.assertEqual((eng.cash, eng.realized, len(eng.positions), len(eng.orders)), (2000000.0, 0.0, 0, 0))
            self.assertGreater(len(eng.audit), 100)
            self.assertEqual(eng.next_id, json.loads(real.read_text())["next_id"])


class JavaHook(unittest.TestCase):
    def test_hook_runs_before_the_guard_catches_failures_and_never_blocks_trading(self):
        src = (Path(__file__).resolve().parents[1] /
               "app/src/main/java/com/artitrade/mobile/LedgerAntiRollbackV002.java").read_text("utf8")
        self.assertIn('getModule("ledger_reset_v114")', src)
        hook = src.index('getModule("ledger_reset_v114")')
        self.assertLess(hook, src.index('getModule("ledger_rollback_guard_v002")'))
        region = src[src.rindex("try{", 0, hook):src.index('getModule("ledger_rollback_guard_v002")')]
        self.assertIn("catch(Throwable", region)       # a failed reset must not block the engine
        self.assertIn("ledger_reset_v114_status", region)


if __name__ == "__main__":
    unittest.main()
