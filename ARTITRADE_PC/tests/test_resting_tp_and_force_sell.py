"""Regression tests for 0.3.5:
1) GMO resting TP: print between unrounded target and up_tick price must not lock TP_PENDING;
   stuck TP_PENDING recovers via catch_up; NXT prints trigger resting TP.
2) Stock MA resting TP: StockBarEvidence.fill fills on exact target touch (high == ceil(target)).
3) Force-sell (stock & coin): PC manual_sell_fields handles symbol/A-prefix/_NX/holding_qty/position_id;
   strategy_board holding_card 강제매도 button handles clicked(bool) without TypeError;
   android_manual_paper_sell_v085 normalizes stock A-prefix/_NX codes.
"""
import datetime as dt
import json
import sqlite3
import sys
import tempfile
import types
import unittest
from decimal import Decimal
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
ENGINE_PY = REPO / "ARTITRADE_ANDROID" / "app" / "src" / "main" / "python"
if str(ENGINE_PY) not in sys.path:
    sys.path.insert(0, str(ENGINE_PY))

KST = dt.timezone(dt.timedelta(hours=9))


class StockMaExactTargetTouch(unittest.TestCase):
    def test_exact_target_high_fills_when_volume_covers_qty(self):
        import contextlib
        import blind_stage_fix_v0850 as bsf

        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
            db = Path(td) / "bars.sqlite3"
            cx = sqlite3.connect(str(db))
            cx.execute("CREATE TABLE bars(code TEXT, frame TEXT, ts TEXT, open REAL, high REAL, low REAL, close REAL, volume REAL, source TEXT)")
            cx.execute(
                "INSERT INTO bars VALUES(?,?,?,?,?,?,?,?,?)",
                ("005930", "1m", "20261215090500", 10200, 10300, 10190, 10290, 50, "KRX_OFFICIAL"),
            )
            cx.commit()
            cx.close()

            ev = bsf.StockBarEvidence(lambda: contextlib.closing(sqlite3.connect(str(db))))
            since_ms = int(dt.datetime(2026, 12, 15, 9, 0, 0, tzinfo=KST).timestamp() * 1000)
            until_ms = int(dt.datetime(2026, 12, 15, 10, 0, 0, tzinfo=KST).timestamp() * 1000)
            res = ev.fill({"symbol": "005930"}, since_ms, Decimal("10300"), Decimal("10"), until_ms)
            self.assertIsNotNone(res)
            self.assertEqual(res["price"], Decimal("10300"))


class GmoRestingTpStuckAndNxt(unittest.TestCase):
    def test_print_below_up_tick_does_not_lock_tp_pending_and_nxt_fills(self):
        from artitrade_pc import core
        cdir = str(core.prepare_core())
        if cdir not in sys.path:
            sys.path.insert(0, cdir)
        import gmo_resting_tp_v0560 as resting
        import gmo_held_exit_v0550 as held
        from projectgmo.engine import Engine, Position, Quote

        eng = Engine()
        # Entry 81,400 with 4% target -> unrounded 84,656 -> up_tick 84,700
        buy_at = dt.datetime(2026, 12, 15, 9, 5, 0, tzinfo=KST).isoformat()
        p = Position(code="267270", name="HD건설기계", entry_date="2026-12-15", session_type="REGULAR", entry_price=81400.0, qty=4, total_qty=4, cost_basis=81400.0 * 4, first_profit_target=0.04)
        eng.positions["267270"] = p
        eng.buy_fills.append({"code": "267270", "time": buy_at, "qty": 4, "price": 81400})
        self.assertEqual(resting.resting_price(p), 84700)

        # Print at 84,660 (between 84,656 and 84,700): must NOT lock TP_PENDING
        q_low = Quote("267270", dt.datetime(2026, 12, 15, 9, 10, 0, tzinfo=KST).isoformat(), 1, 84660.0, 0, 0, 0, 0, "KRX", 0)
        resting.trigger_resting(eng, p, q_low)
        self.assertEqual(p.stage, "NORMAL")
        self.assertFalse(p.first_profit_triggered)

        # NXT print at 84,700 must be recorded and fill at 84,700
        held._STATE["held"] = frozenset({"267270"})
        held._STATE["touches"].clear()
        import threading
        gmo_stub = types.SimpleNamespace(engine=eng, _lock=threading.RLock(), _persist=lambda _f: None)
        runner_stub = types.SimpleNamespace(gmo=gmo_stub, store=types.SimpleNamespace(write_runtime_error=lambda *a: None))
        nxt_at = dt.datetime(2026, 12, 15, 16, 10, 0, tzinfo=KST).isoformat()
        held.record_ingress(runner_stub, ("267270", "KRX", "HD건설기계", "", 84700, 10, nxt_at, "NXT", nxt_at))
        self.assertIn("267270", held._STATE["touches"])
        resting.install()
        self.assertEqual(held.apply_touches(runner_stub), 1)
        self.assertGreater(p.first_filled_qty, 0)


class ForceSellStockAndCoin(unittest.TestCase):
    def test_manual_sell_fields_all_shapes(self):
        try:
            from artitrade_pc.ui.dialogs import manual_sell_fields
        except ModuleNotFoundError:
            self.skipTest("PySide6 not installed in this Python")
        # MarketTrend stock: uses symbol + position_id, market='stock'
        self.assertEqual(manual_sell_fields({"symbol": "A005930", "market": "stock", "position_id": "17", "holding_qty": 5}, "stock", "trend"), ("005930", "5", 17))
        # Stock NXT suffix
        self.assertEqual(manual_sell_fields({"code": "267270_NX", "qty": 4, "id": 3}, "stock", "ma"), ("267270", "4", 3))
        # Coin MarketTrend: uses symbol + source_position_id, market='coin'
        self.assertEqual(manual_sell_fields({"symbol": "KRW-BTC", "market": "coin", "source_position_id": 9, "qty": "0.01"}, "coin", "trend"), ("KRW-BTC", "0.01", 9))
        # GMO: no integer id required
        self.assertEqual(manual_sell_fields({"code": "267270", "qty": 3}, "stock", "gmo"), ("267270", "3", -1))

    def test_holding_card_force_sell_button_accepts_clicked_bool(self):
        try:
            from PySide6 import QtWidgets
            from artitrade_pc.ui.strategy_board_pages import holding_card
        except ModuleNotFoundError:
            self.skipTest("PySide6 not installed in this Python")
        app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        hits = []
        card = holding_card(
            {"code": "005930", "name": "삼성전자", "qty": 2, "entry_price": 70000, "last_price": 71000, "id": 1},
            "stock", "ma", 2000.0, 1.4, "#62beff", True,
            on_sell=lambda p, m, s: hits.append((p["code"], m, s)),
        )
        sell_btn = next(b for b in card.findChildren(QtWidgets.QPushButton) if b.text() == "강제매도")
        sell_btn.click()
        self.assertEqual(hits, [("005930", "stock", "ma")])

    def test_manual_sell_normalizes_stock_prefix_and_nx(self):
        import android_manual_paper_sell_v085 as ms
        # Without running engine it reaches STRATEGY_NOT_RUNNING (past INVALID_STOCK_SYMBOL!)
        for raw_code in ("A005930", "005930_NX", "005930"):
            res = json.loads(ms.perform({
                "market": "stock", "strategy": "ma", "code": raw_code,
                "position_id": 1, "expected_qty": "2", "percent": 100,
                "request_id": "12345678-1234-5678-1234-567812345678",
                "user_confirmed": True,
            }))
            self.assertNotEqual(res.get("error"), "INVALID_STOCK_SYMBOL")


class SwapFundingInOpenPnlAndDisplay(unittest.TestCase):
    def test_open_short_unrealized_pnl_and_return_include_funding_and_resist_krw_overlay(self):
        import swap_hub_v133 as sh
        from artitrade_pc import model as M, strategy_board_model as SBM, system_price as SP

        row = {
            "side": "SHORT", "entry": 0.00415716, "mark": 0.00321, "size": 379388.0,
            "spread": 0.3, "funding_pct": -18.5956,
        }
        pct = sh.unrealized_pct(row)
        krw = sh.unrealized(row)
        self.assertAlmostEqual(pct, 3.9782, places=2)
        self.assertAlmostEqual(krw, 15093, delta=50)

        ui_row = {
            "code": "KRW-IOTX", "market": "KRW-IOTX", "leg_side": "SHORT", "short": True,
            "entry_price": 0.00415716, "last_price": 0.00321, "buy_amount": 379388.0,
            "unrealized_pnl": round(krw), "net_pnl": round(krw), "unrealized_pct": round(pct, 4),
            "funding_pct": -18.5956,
        }
        self.assertAlmostEqual(M.pos_rate(ui_row), pct, places=2)
        self.assertAlmostEqual(SBM.trade_return_pct(ui_row, round(krw)), pct, places=2)

        # Upbit KRW live price overlay must NOT overwrite Bybit USDT short last_price
        tree = {"coin": {"swap": {"ledger": {"positions": [ui_row]}}}}
        plane = {"ready": True, "coin": {"quotes": {"KRW-IOTX": {"price": 4.5, "status": "FRESH", "expires_ms": 9999999999999}}}}
        SP.apply_price_overlay(tree, {}, plane, now_ms=1000)
        self.assertAlmostEqual(ui_row["last_price"], 0.00321, places=6)

    def test_bridge_force_sell_retries_once_on_stale_qty(self):
        from artitrade_pc.bridge import Bridge

        calls = []

        class FakeMod:
            def manual_paper_sell(self, raw):
                r = json.loads(raw)
                calls.append(r["expected_qty"])
                if r["expected_qty"] == "4":
                    return json.dumps({"ok": False, "error": "STOCK_GMO_QTY_CHANGED_RECONFIRM"})
                return json.dumps({"ok": True, "status": "FILLED", "qty": r["expected_qty"], "price": 87000})

            def hub_records_ui(self):
                return json.dumps({"stock": {"at": {"ledger": {"gmo": {"positions": [{"code": "267270", "qty": 3, "entry_price": 81400}]}}}}})

        host = types.SimpleNamespace(started=True, mod=FakeMod())
        br = Bridge(host)
        res = br.manual_paper_sell({
            "market": "stock", "strategy": "gmo", "code": "267270",
            "position_id": -1, "expected_qty": "4", "percent": 100,
            "request_id": "12345678-1234-5678-1234-567812345678", "user_confirmed": True,
        })
        self.assertTrue(res["ok"])
        self.assertEqual(calls, ["4", "3"])

    def test_ui_click_lambdas_accept_qt_arg(self):
        import ast, pathlib
        ui_dir = pathlib.Path(__file__).resolve().parents[1] / "artitrade_pc" / "ui"
        bad = []
        for p in sorted(ui_dir.glob("*.py")):
            tree = ast.parse(p.read_text(encoding="utf-8"), str(p))
            for node in ast.walk(tree):
                if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "connect":
                    if isinstance(node.func.value, ast.Attribute) and node.func.value.attr == "clicked":
                        if node.args and isinstance(node.args[0], ast.Lambda):
                            lam = node.args[0]
                            if len(lam.args.args) == 0 and not lam.args.vararg:
                                bad.append((p.name, node.lineno, "clicked.connect 0-arg lambda"))
                            elif len(lam.args.args) == 1 and lam.args.defaults and lam.args.args[0].arg != "_":
                                bad.append((p.name, node.lineno, f"clicked.connect clobbered arg {lam.args.args[0].arg}"))
                if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in ("_btn", "btn", "small_button"):
                    for arg in node.args[1:]:
                        if isinstance(arg, ast.Lambda):
                            if len(arg.args.args) == 0 and not arg.args.vararg:
                                bad.append((p.name, node.lineno, f"{node.func.id} 0-arg lambda"))
                            elif len(arg.args.args) == 1 and arg.args.defaults and arg.args.args[0].arg != "_":
                                bad.append((p.name, node.lineno, f"{node.func.id} clobbered arg {arg.args.args[0].arg}"))
        self.assertEqual(bad, [], f"Broken Qt click lambdas: {bad}")

    def test_main_window_has_four_reused_link_pills(self):
        try:
            from PySide6 import QtWidgets
        except Exception:
            self.skipTest("PySide6 not installed in this environment")
        from artitrade_pc.ui.main_window import MainWindow
        from artitrade_pc.hub import Hub

        app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        hub = Hub()
        win = MainWindow(hub, demo=True)
        try:
            self.assertEqual(list(win._link_pills.keys()), ["internet", "upbit", "kiwoom", "bybit"])
            ids_before = {k: id(btn) for k, (btn, _) in win._link_pills.items()}
            win._chips({})
            ids_after = {k: id(btn) for k, (btn, _) in win._link_pills.items()}
            self.assertEqual(ids_before, ids_after)
        finally:
            win.close()
            app.processEvents()

    def test_settings_actions_and_banner_work(self):
        try:
            from PySide6 import QtWidgets
        except Exception:
            self.skipTest("PySide6 not installed in this environment")
        from artitrade_pc.ui.main_window import MainWindow
        from artitrade_pc.hub import Hub

        app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        hub = Hub()
        shared_actions = {}
        win = MainWindow(hub, demo=False, actions=shared_actions)
        try:
            self.assertIs(win.actions, shared_actions)
            called = []
            for k in ("import", "backup", "change_root", "export_research"):
                shared_actions[k] = (lambda kk=k: called.append(kk))
            sp = win.pages["settings"]
            for btn in sp.findChildren(QtWidgets.QPushButton):
                if btn.text() in ("원장 가져오기…", "전체 원장 백업…", "데이터 폴더 변경…", "연구 자료 ZIP"):
                    btn.click()
            self.assertEqual(set(called), {"import", "backup", "change_root", "export_research"})
            win.on_boot("blocked", "test")
            self.assertFalse(win.banner.isHidden())
            win.on_boot("ready", "")
            self.assertTrue(win.banner.isHidden())
        finally:
            win.close()
            app.processEvents()

    def test_single_instance_release_and_reacquire(self):
        from artitrade_pc.host import SingleInstance
        lk1 = SingleInstance()
        lk2 = SingleInstance()
        self.assertTrue(lk1.acquire())
        try:
            self.assertFalse(lk2.acquire(wait_sec=0.0))
            lk1.release()
            self.assertTrue(lk2.acquire(wait_sec=0.5))
        finally:
            lk1.release()
            lk2.release()

    def test_importer_inspect_source_and_clean_relaunch_env(self):
        import tempfile, zipfile, pathlib
        from artitrade_pc import importer
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
            d = pathlib.Path(td)
            p1 = d / "ARTITRADE_ALL_LEDGER_BACKUP_20261216_PART_001_OF_002.zip"
            p2 = d / "ARTITRADE_ALL_LEDGER_BACKUP_20261216_PART_002_OF_002.zip"
            with zipfile.ZipFile(p1, "w") as z: z.writestr("a.txt", "1")
            with zipfile.ZipFile(p2, "w") as z: z.writestr("b.txt", "2")
            # Clicking PART_002 directly resolves PART_001 and counts both parts
            info = importer.inspect_source(p2)
            self.assertTrue(info["ok"])
            self.assertEqual(info["kind"], "split")
            self.assertEqual(info["parts"], 2)
            self.assertEqual(info["expected_parts"], 2)
            self.assertTrue(info["first"].endswith("PART_001_OF_002.zip"))
            # Ctrl+A multi-file selection (all parts + extra json) also resolves the complete split set
            extra = d / "ANALYSIS_READY.json"
            extra.write_text("{}", encoding="utf-8")
            minfo = importer.inspect_source([str(extra), str(p2), str(p1)])
            self.assertTrue(minfo["ok"])
            self.assertEqual(minfo["parts"], 2)
            self.assertTrue(minfo["first"].endswith("PART_001_OF_002.zip"))
            # Single plain ledger ZIP also recognized
            single = d / "latest_ledger.zip"
            with zipfile.ZipFile(single, "w") as z:
                z.writestr("ARTITRADE_FRESH_EPOCH_V106.json", '{"state":"COMMITTED","epoch_id":"e1"}')
                z.writestr("stock/gmo.sqlite3", "dummy")
            sinfo = importer.inspect_source(single)
            self.assertTrue(sinfo["ok"])
            self.assertEqual(sinfo["kind"], "single_zip")
            seen = []
            importer._extract_single_zip(single, d / "out", on_progress=lambda p, t: seen.append((p, t)))
            self.assertTrue(any(p >= 20 for p, _ in seen))
        try:
            from artitrade_pc.actions import _clean_relaunch_env
            env = _clean_relaunch_env({"_MEIPASS2": "C:/Temp/_MEI123", "PYTHONHOME": "x", "PATH": "C:/Windows"})
            self.assertEqual(env["PYINSTALLER_RESET_ENVIRONMENT"], "1")
            self.assertNotIn("_MEIPASS2", env)
            self.assertNotIn("PYTHONHOME", env)
            self.assertEqual(env["PATH"], "C:/Windows")
        except ImportError:
            pass

    def test_swap_short_history_grouping_and_exit_iso(self):
        """Swap SHORT rows already emit BUY for entry and SELL for exit; summarize_group must not invert them."""
        import datetime as dt
        import swap_hub_v133 as SH
        from artitrade_pc.ui import history_core as H

        now_ms = int(dt.datetime(2026, 12, 17, 10, 0, tzinfo=dt.timezone(dt.timedelta(hours=9))).timestamp() * 1000)
        def _grp(key, *hrs):
            g = H.TradeGroup(key)
            g.rows.extend(hrs)
            return g

        # 1. Open swap SHORT (only BUY entry row): must stay state=0 (보유 중), buys=1, sells=0
        open_row = {
            "position_id": 29, "position_uid": "SWAP:29", "market": "KRW-DATA", "code": "KRW-DATA",
            "side": "BUY", "side_real": "SELL", "leg_side": "SHORT", "qty": "100", "price": "50",
            "buy_amount": 400000.0, "net_pnl": 0, "net_profit": 0, "at": "2026-12-14T09:10:00+09:00",
        }
        g_open = _grp("SWAP:29", H.HistoryRow(open_row, "swap", "1d", now_ms - 86400_000))
        s_open = H.summarize_group(g_open, now_ms)
        self.assertEqual(s_open["state"], 0)
        self.assertEqual(len(s_open["buys"]), 1)
        self.assertEqual(len(s_open["sells"]), 0)

        # 2. Closed swap SHORT (BUY entry + SELL exit with net_pnl): must be state=2 with real non-zero pnl & rate
        buy_row = {
            "position_id": 14, "position_uid": "SWAP:14", "market": "KRW-IOTX", "code": "KRW-IOTX",
            "side": "BUY", "side_real": "SELL", "leg_side": "SHORT", "qty": "1000", "price": "400",
            "buy_amount": 379000.0, "net_pnl": 0, "net_profit": 0, "at": "2026-12-10T09:00:00+09:00",
        }
        sell_row = {
            "position_id": 14, "position_uid": "SWAP:14", "market": "KRW-IOTX", "code": "KRW-IOTX",
            "side": "SELL", "side_real": "BUY", "leg_side": "SHORT", "qty": "1000", "price": "380",
            "buy_amount": 379000.0, "net_pnl": 15093, "net_profit": 15093, "realized_pct": 3.98,
            "at": "2026-12-14T09:00:00+09:00",
        }
        g_closed = _grp(
            "SWAP:14",
            H.HistoryRow(buy_row, "swap", "1d", now_ms - 4 * 86400_000),
            H.HistoryRow(sell_row, "swap", "1d", now_ms - 86400_000),
        )
        s_closed = H.summarize_group(g_closed, now_ms)
        self.assertEqual(s_closed["state"], 2)
        self.assertEqual(len(s_closed["buys"]), 1)
        self.assertEqual(len(s_closed["sells"]), 1)
        self.assertEqual(s_closed["pnl"], 15093)
        self.assertAlmostEqual(s_closed["rate"], 15093 / 379000.0 * 100.0, places=2)

        # 3. Shadow virtual short (sref) still inverts SELL->entry, BUY->exit
        v_entry = {"position_id": 1, "market": "KRW-BTC", "side": "SELL", "short": True, "qty": "1", "price": "100", "buy_amount": 100.0}
        v_exit = {"position_id": 1, "market": "KRW-BTC", "side": "BUY", "short": True, "qty": "1", "price": "90", "buy_amount": 100.0, "net_pnl": 10}
        g_vshort = _grp(
            "v1",
            H.HistoryRow(v_entry, "sref", "15m", now_ms - 3600_000),
            H.HistoryRow(v_exit, "sref", "15m", now_ms - 600_000),
        )
        s_vshort = H.summarize_group(g_vshort, now_ms)
        self.assertEqual(s_vshort["state"], 2)
        self.assertEqual(s_vshort["pnl"], 10)

        # 4. swap_hub_v133._exit_iso must never return a timestamp earlier than entry_at
        p_fill = {"exit_day": 20801, "exit_kind": "YIELD", "entry_at": 1797288612, "mark_at": 1797292928}
        ex_iso = SH._exit_iso(p_fill)
        self.assertGreaterEqual(int(dt.datetime.fromisoformat(ex_iso).timestamp()), p_fill["entry_at"])

    def test_strategy_pause_fast_nonblocking_and_cached(self):
        """strategy_pause get must not block behind Bridge.lock or engine_rpc rec_lock, and must cache state on RemoteBridge."""
        import json as _json
        import threading as _th
        from pathlib import Path
        from artitrade_pc.bridge import Bridge
        from artitrade_pc.engine_rpc import RemoteBridge, RemoteHost

        class _FakeMod:
            def strategy_pause_v0730(self, req_json):
                return _json.dumps({"ok": True, "state": {"markets": {"coin": [], "stock": []}}})

        class _FakeHost:
            started = True
            mod = _FakeMod()

        br = Bridge(_FakeHost())
        # Even while Bridge.lock is held by a slow action on another thread, strategy_pause(op='get') must succeed immediately via snap_lock
        got = {}
        ready = _th.Event()
        release = _th.Event()

        def _hold_lock():
            with br.lock:
                ready.set()
                release.wait(2.0)

        t = _th.Thread(target=_hold_lock, daemon=True)
        t.start()
        ready.wait(1.0)
        try:
            res = br.strategy_pause({"op": "get"})
            got.update(res)
        finally:
            release.set()
            t.join(1.0)
        self.assertTrue(got.get("ok"))
        self.assertIn("markets", got.get("state") or {})

        # Verify engine_rpc.py never acquires rec_lock inside action/read dispatchers
        pc_root = Path(__file__).resolve().parents[1]
        rpc_src = (pc_root / "artitrade_pc/engine_rpc.py").read_text(encoding="utf-8")
        self.assertNotIn('with rec_lock: rec_cache["at"] = 0.0', rpc_src)
        self.assertIn("def _invalidate_records():", rpc_src)

        # RemoteBridge caches _last_pause_state
        rb = RemoteBridge(RemoteHost())
        self.assertIsNone(rb._last_pause_state)

    def test_preload_gates_on_engine_ready_and_parallel_prewarm(self):
        """PreloadCover must wait for engine boot 'ready' (no 60ms early dismiss), and worker prewarm must start before MainWindow."""
        from pathlib import Path
        pc_root = Path(__file__).resolve().parents[1]
        fs_src = (pc_root / "artitrade_pc/ui/feature_system.py").read_text(encoding="utf-8")
        self.assertNotIn("def _fast_warm", fs_src)
        self.assertIn("def _on_boot_signal", fs_src)
        self.assertIn('if st == "ready":', fs_src)

        app_src = (pc_root / "artitrade_pc/app.py").read_text(encoding="utf-8")
        self.assertIn("host.prewarm_async()", app_src)
        self.assertLess(app_src.index("host.prewarm_async()"), app_src.index("MainWindow("))

        guard_src = (pc_root / "artitrade_pc/guard.py").read_text(encoding="utf-8")
        self.assertIn("migrations_done_epoch", guard_src)
        self.assertIn("ledger_rollback_guard_v002", guard_src)

    def test_work_order_20261217_four_strategies(self):
        """Regression test for work order 20261217[1] tasks 1-4: GMO preset kwarg, close 3s/15:10-15:20, MA REST fallback, coin/ma async blackbox + REST exit + compound."""
        import queue as _q
        import threading as _th
        import entry_plan_hooks_v107 as EPH
        import rest_book_confirm_v0580 as RBC
        import spread_blackbox_v0104 as SB
        import ma_v067_coin_runtime as CMA
        from artitrade_pc import model as M

        # Task 1: _gmo_preplan.capture must forward preset=True without TypeError
        called = {}
        class _FakePreplanner:
            def prepare(self, venue, at=None, recovery=False, preset=False):
                called["args"] = (venue, recovery, preset)
                return ["005930"]
        class _FakeNative:
            Preplanner = _FakePreplanner
        class _FakeCore:
            _RUNTIME = None
        EPH._gmo_preplan(_FakeCore, _FakeNative)
        out = _FakePreplanner().prepare("KRX", None, recovery=False, preset=True)
        self.assertEqual(out, ["005930"])
        self.assertEqual(called["args"], ("KRX", False, True))

        # Task 2 & 3: close_pass covers 15:10-15:20 with 15s refresh and 3s threshold
        self.assertEqual(RBC.CLOSE_STOP_HHMM, "1521")
        self.assertEqual(RBC.CLOSE_PER_CODE_SECONDS, 15.0)

        # Task 4a: spread_blackbox on_quote must not block on _LOCK when quote_queue is active
        old_qq = SB._STATE.get("quote_queue")
        SB._STATE["quote_queue"] = _q.Queue(maxsize=16)
        ready = _th.Event()
        release = _th.Event()
        def _hold():
            with SB._LOCK:
                ready.set()
                release.wait(2.0)
        t = _th.Thread(target=_hold, daemon=True)
        t.start()
        ready.wait(1.0)
        try:
            SB.on_quote("coin", "KRW-BTC", 100.0, 101.0, 1700000000.0, 1.0, 1.0)
            self.assertEqual(SB._STATE["quote_queue"].qsize(), 1)
        finally:
            release.set()
            t.join(1.0)
            SB._STATE["quote_queue"] = old_qq

        # Task 4b & 4c: coin/ma REST exit fallback exists & compound: true
        self.assertTrue(callable(getattr(CMA, "_fetch_upbit_rest_book", None)))
        self.assertIn(("coin", "ma"), M.COMPOUND_STRATEGIES)

        # Kiwoom 65s keepalive ping timeout fix: _WebsocketsProxy disables RFC 6455 ping on kiwoom URIs only
        import stock_feed_resilience_v0450 as SFR
        seen_kw = {}
        class _FakeWS:
            def connect(self, uri, **kw):
                seen_kw[uri] = kw
                return "ok"
        px = SFR._WebsocketsProxy(_FakeWS())
        px.connect("wss://api.kiwoom.com:10000/api/dostk/websocket", ping_interval=20, ping_timeout=45)
        px.connect("wss://api.upbit.com/websocket/v1", ping_interval=20, ping_timeout=45)
        self.assertIsNone(seen_kw["wss://api.kiwoom.com:10000/api/dostk/websocket"]["ping_interval"])
        self.assertIsNone(seen_kw["wss://api.kiwoom.com:10000/api/dostk/websocket"]["ping_timeout"])
        self.assertEqual(seen_kw["wss://api.upbit.com/websocket/v1"]["ping_interval"], 20)

        # v2.7: reference_1118_runtime._is_base_coin caches Path.resolve() per path key
        import reference_1118_runtime as R1118
        R1118._BASE_COIN_CACHE.clear()
        class _FakeStore:
            def __init__(self, p):
                self.path = p
        s_yes = _FakeStore("/tmp/x/coin/base/upbit_paper.sqlite3")
        s_no = _FakeStore("/tmp/x/coin/ma/upbit_paper.sqlite3")
        self.assertTrue(R1118._is_base_coin(s_yes))
        self.assertFalse(R1118._is_base_coin(s_no))
        self.assertIn(str(s_yes.path), R1118._BASE_COIN_CACHE)
        self.assertTrue(R1118._is_base_coin(s_yes))

    def test_kiwoom_inter_session_break_is_not_error_or_closed(self):
        """Weekday 08:50-09:00 and 15:30-15:40 KST must classify as 'break' (일시휴장), never 'down' (오류) or 'closed' (장마감)."""
        import datetime as dt
        import link_status_v0760 as LS
        kst = dt.timezone(dt.timedelta(hours=9))
        # Thursday 2026-12-17
        self.assertEqual(LS.stock_session_phase(dt.datetime(2026, 12, 17, 8, 30, tzinfo=kst)), "open")
        self.assertEqual(LS.stock_session_phase(dt.datetime(2026, 12, 17, 8, 55, tzinfo=kst)), "break")
        self.assertEqual(LS.stock_session_phase(dt.datetime(2026, 12, 17, 10, 0, tzinfo=kst)), "open")
        self.assertEqual(LS.stock_session_phase(dt.datetime(2026, 12, 17, 15, 35, tzinfo=kst)), "break")
        self.assertEqual(LS.stock_session_phase(dt.datetime(2026, 12, 17, 15, 40, tzinfo=kst)), "open")
        self.assertEqual(LS.stock_session_phase(dt.datetime(2026, 12, 17, 20, 0, tzinfo=kst)), "closed")
        st = LS.build_state(upbit_age=2.0, kiwoom_connected=False, session_open="break", internet_probe=lambda: True)
        self.assertEqual(st["kiwoom"], "break")
        self.assertEqual(st["cause"], "none")
        st_closed = LS.build_state(upbit_age=2.0, kiwoom_connected=False, session_open="closed", internet_probe=lambda: True)
        self.assertEqual(st_closed["kiwoom"], "closed")
        self.assertEqual(st_closed["cause"], "none")

    def test_coin_book_gate_completion_ttl_and_ma_tick_rest_fallback(self):
        """coin_book_gate_v0690 must stamp TTL at completion (>=5s) so slow G: SQLite opens do not thrash; coin MA tick worker & entry must fallback to REST book."""
        import sqlite3
        from pathlib import Path
        import coin_book_gate_v0690 as CBG

        self.assertGreaterEqual(CBG.TTL_SECONDS, 5.0)
        old_async, CBG.ASYNC_REFRESH = CBG.ASYNC_REFRESH, False   # 0.3.35: the refresh runs off the book thread; this checks the read itself
        self.addCleanup(setattr, CBG, "ASYNC_REFRESH", old_async)
        now_t = [100.0]
        calls = [0]

        class _SlowLedger:
            def connect(self):
                calls[0] += 1
                now_t[0] += 0.8  # simulate 800ms G: drive SQLite open (longer than old 0.5s TTL)
                c = sqlite3.connect(":memory:")
                c.execute("CREATE TABLE positions(market TEXT, status TEXT, qty TEXT, entry_at TEXT)")
                c.execute("CREATE TABLE orders(market TEXT, status TEXT)")
                return c

        led = _SlowLedger()
        # First call takes 0.8s (ends at t=100.8)
        self.assertTrue(CBG.nobody_active(led, "KRW-BTC"))
        # Manually check with injected clock: immediately after completion (t=100.9) must HIT cache, not re-open SQLite!
        CBG.invalidate(led)
        calls[0] = 0
        now_t[0] = 200.0
        CBG.open_symbols(led, now=lambda: now_t[0])
        self.assertEqual(calls[0], 1)
        now_t[0] += 0.2  # t=201.0 (0.2s after completion at 200.8, 1.0s after start at 200.0)
        CBG.open_symbols(led, now=lambda: now_t[0])
        self.assertEqual(calls[0], 1)  # Must still be cached!
        CBG.invalidate(led)
        CBG.open_symbols(led, now=lambda: now_t[0])
        self.assertEqual(calls[0], 2)  # Invalidate still refreshes immediately

        # Verify ma_v067_coin_runtime uses _fetch_upbit_rest_book in tick worker and entry path + verified ask fallback
        ma_src = (Path(__file__).resolve().parents[2] / "ARTITRADE_ANDROID/app/src/main/python/ma_v067_coin_runtime.py").read_text(encoding="utf-8")
        self.assertGreaterEqual(ma_src.count("_fetch_upbit_rest_book("), 4)
        self.assertIn("price = ask", ma_src)


if __name__ == "__main__":
    unittest.main()




