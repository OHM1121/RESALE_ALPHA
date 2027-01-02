import datetime as dt, json, os, pathlib, sys, tempfile, time, unittest
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = pathlib.Path(__file__).resolve().parents[1]; sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "tests"))
import shorts_fixture as F, demo_records
from artitrade_pc import model as M, paths
from artitrade_pc.ui import shorts_model as SM

class Home(unittest.TestCase):
    """Every test works in its own PC data folder."""
    def setUp(self): self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True); os.environ["ARTITRADE_PC_HOME"] = self.tmp.name; (paths.ledger_dir() / "coin").mkdir(parents=True)
    def tearDown(self): self.tmp.cleanup(); os.environ.pop("ARTITRADE_PC_HOME", None)

class Rules(unittest.TestCase):
    def test_tables_match_the_phone(self):
        self.assertEqual(SM.RULES, ["LONG", "SHORT_SAME", "SHORT_MIRROR", "LONG_FULL", "SHORT_FULL", "SHORT_FULL_MIRROR"])
        self.assertEqual(SM.RULE_NAME, ["전매(롱)", "전매 기존(숏)", "전매 거울(숏)", "분할(롱)", "분할 기존(숏)", "분할 거울(숏)"])
        self.assertEqual(SM.REF, [True, False, False, True, False, False]); self.assertEqual(SM.FRAME_NAME, ["5분", "30분", "1시간", "일봉"]); self.assertEqual(SM.MIN_SAMPLE, 30)
        self.assertEqual(SM.SHADOW_SHORT_TITLES, ["전매롱", "전매기존", "전매거울", "분할롱", "분할기존", "분할거울"]); self.assertEqual(SM.default_seed("reference", "30m"), 1000000); self.assertEqual(SM.default_seed("ma", "30m"), 2000000)
    def test_order_reference_rows_last_then_result_then_owner_order(self):
        led = F.ledger((5, 40, 12, 7, 31, 0))
        self.assertEqual([SM.RULES[i] for i in SM.order_rules(led["rule_summary"])], ["SHORT_SAME", "SHORT_FULL", "SHORT_MIRROR", "SHORT_FULL_MIRROR", "LONG_FULL", "LONG"])   # SHORT_FULL_MIRROR has no closed trade -> after the ones with results; the reference rows come last (among themselves by result: 3,300 > 2,700)
    def test_hero_excludes_reference_rules_and_text(self):
        t = SM.board_totals(F.ledger((50, 10, 0, 50, 0, 0))["rule_summary"]); self.assertEqual(t["closed"], 10); self.assertEqual(t["net"], sum(1500 if k % 3 else -900 for k in range(10)))
        self.assertEqual(SM.hero_sub({"closed": 0, "open": 2, "wins": 0}), "아직 끝난 거래가 없습니다 · 진행 2건"); self.assertEqual(SM.hero_sub({"closed": 3, "open": 0, "wins": 2}), "숏 4가지 규칙 합계 · 청산 3건 · 승률 67%")
        self.assertEqual(SM.hero_sub({"closed": 4, "open": 1, "wins": 1}), "숏 4가지 규칙 합계 · 청산 4건 · 승률 25% · 진행 1건")
    def test_rule_line_and_sample_chip(self):
        self.assertEqual(SM.rule_line(None), ("거래 없음", False)); self.assertEqual(SM.rule_line({"closed": 0, "open": 2}), ("진행 2건 · 아직 끝난 거래 없음", False))
        self.assertEqual(SM.rule_line({"closed": 12, "open": 1, "win_rate": 58.4, "avg_pct": 0.1234, "profit_factor": 1.5}), ("12건 · 승률 58% · 평균 +0.12% · 손익비 1.50 · 진행 1", True))
        self.assertEqual(SM.rule_line({"closed": 30, "win_rate": None, "avg_pct": None, "profit_factor": 99.0}), ("30건 · 승률 — · 손익비 ∞", False))           # exactly 30 is no longer 표본 부족
    def test_frame_chips_series_trades(self):
        led = F.ledger(); self.assertEqual(SM.frame_chip(led, "SHORT_SAME", "all")[1], 40); self.assertEqual(SM.frame_chip(led, "SHORT_SAME", "5m")[1], 10); self.assertEqual(SM.frame_chip(led, "LONG", "day"), (0.0, 0))
        self.assertEqual(len(SM.detail_series(led, "SHORT_SAME", "all")), 40); self.assertIsNone(SM.detail_series(led, "LONG", "all")); self.assertEqual(len(SM.detail_series(led, "SHORT_SAME", "30m")), 10)
        self.assertEqual(len(SM.detail_trades(led, "SHORT_SAME", "all")), 12); self.assertTrue(all(t["rule"] == "SHORT_SAME" for t in SM.detail_trades(led, "SHORT_SAME", "all"))); self.assertLessEqual(len(SM.detail_trades(led, "SHORT_SAME", "30m")), 12)
    def test_trade_texts_closed_and_open(self):
        now = int(F.NOW.timestamp() * 1000); who, res, tone, l1, l2 = SM.trade_texts({"id": 7, "name": "BTCUSDT", "tf": "60m", "status": "CLOSED", "net_krw": 1500, "net_pct": 0.375, "buy_price": 98000.5, "buy_at": "2026-12-13T09:00:00+09:00", "buy_score": 12.5, "sell_price": 98100.25, "sell_at": "2026-12-13T10:00:00+09:00", "sell_score": None, "sell_reason": "TARGET"}, now)
        self.assertEqual((who, res, tone), ("BTCUSDT · 1시간 #7", "+1,500원 (+0.38%)", "profit")); self.assertEqual(l1, "진입 98,000.50 · 12-13 09:00 · 시장점수 +12.5"); self.assertEqual(l2, "청산 98,100.25 · 12-13 10:00 · 시장점수 기록 없음 · TARGET")
        who, res, tone, l1, l2 = SM.trade_texts({"id": 8, "name": "ETHUSDT", "tf": "5m", "status": "OPEN", "unrealized": -300, "buy_price": 3500.5, "buy_at": "2026-12-13T20:00:00+09:00", "mark": 3490.25, "buy_score": -4.5}, now)
        self.assertEqual((res, tone), ("보유 -300원", "loss")); self.assertEqual(l2, "현재가 3,490.25 · 보유 00:02:00")
    def test_number_helpers(self):
        self.assertEqual(SM.signed_n(-0.5), "0"); self.assertEqual(SM.signed_n(1234.5), "+1,235"); self.assertEqual(SM.signed_n(-1500), "-1,500")
        self.assertEqual((SM.price_text(98000.5), SM.price_text(12.3456789), SM.price_text(0.000123), SM.price_text(0), SM.usdt(float("nan"))), ("98,000.50", "12.3457", "0.000123", "—", "—"))
        self.assertEqual((SM.price_age(0), SM.price_age(1000, 8000), SM.price_age(1000, 180000), SM.price_age(1000, 4 * 3600 * 1000 + 1000)), ("대기", "7초 전", "2분 전", "4시간 전"))
        self.assertEqual(SM.elapsed(0, 5), ""); self.assertEqual(SM.elapsed(0 + 1, 1 + 26 * 3600 * 1000 + 5 * 60000), "01:02:05")
        self.assertEqual(SM.parse_millis("2026-12-13T09:00:00+09:00"), SM.parse_millis("2026-12-13 09:00:00")); self.assertEqual(SM.parse_millis("null"), 0); self.assertEqual(SM.parse_millis("garbage"), 0)

class Control(Home):
    def test_roundtrip_defaults_and_engine_reads_it(self):
        self.assertEqual(SM.control_read(), {}); self.assertEqual(SM.control_seed({}, "reference", "5m"), 2000000)
        SM.control_set_paused("reference", None, True); SM.control_set_paused("ma", "30m", True); SM.control_set_paused("ma", "30m", True); SM.control_set_seeds("ma", {"5m": 1500000, "30m": 20000, "60m": 30000, "day": 2000000000})
        c = SM.control_read(); self.assertTrue(SM.control_paused(c, "reference")); self.assertFalse(SM.control_paused(c, "ma")); self.assertTrue(SM.control_frame_paused(c, "ma", "30m")); self.assertEqual(c["ma"]["paused_frames"], ["30m"]); self.assertEqual(SM.control_seed(c, "ma", "30m"), 20000)
        sys.path.insert(0, str(paths.engine_python_dir())); import short_control_v125 as engine
        n = engine.normalise(json.loads(SM.control_file().read_text(encoding="utf-8")))               # the ENGINE'S reader accepts exactly what the screen wrote
        self.assertTrue(n["reference"]["paused"]); self.assertEqual(n["ma"]["paused_frames"], ["30m"]); self.assertEqual(n["ma"]["seed"], {"5m": 1500000, "30m": 20000, "60m": 30000, "day": 2000000000})
        eng = engine.Control(paths.ledger_dir()); eng.refresh(); self.assertTrue(eng.paused("reference")); self.assertTrue(eng.paused("ma", "30m")); self.assertFalse(eng.paused("ma", "5m"))
    def test_seed_range_is_enforced_and_nothing_is_written_on_error(self):
        for bad in (9999, 2000000001):
            with self.assertRaises(ValueError): SM.control_set_seeds("reference", {"5m": bad})
        self.assertFalse(SM.control_file().exists())
    def test_toggle_pause_also_clears_the_legacy_flag(self):
        SM.legacy_off_flag().write_text("1"); self.assertTrue(SM.board_paused("ma"))
        self.assertTrue(SM.toggle_pause("ma")); self.assertFalse(SM.legacy_off_flag().exists()); self.assertTrue(SM.board_paused("ma")); self.assertFalse(SM.toggle_pause("ma")); self.assertFalse(SM.board_paused("ma"))

class Shadow(Home):
    def test_parse_link_best_and_format(self):
        s = SM.ShadowSummary.parse(json.dumps(F.summary_json(ok_ago_s=30))); now = int(F.NOW.timestamp() * 1000)
        self.assertEqual(s.link_state(now), "OK"); self.assertEqual((s.universe, s.signals, s.fills, s.exits, s.expired, s.pending, s.open), (50, 80, 60, 45, 9, 3, 4)); self.assertEqual(s.best_leg(), 3); self.assertEqual(s.best_leg(0, 3), 0); self.assertEqual(s.ambiguous_total(), 12)
        self.assertEqual(SM.ShadowSummary.parse(json.dumps(F.summary_json(ok_ago_s=400))).link_state(now), "STALE"); self.assertEqual(SM.link_of(None), "NONE"); self.assertEqual(s.recent[0].net[5] != s.recent[0].net[5], True)
        self.assertEqual((SM.shadow_pct(0.8), SM.shadow_pct(float("nan")), SM.shadow_tone(0.004), SM.shadow_tone(-0.1), SM.hold_text(2880), SM.hold_text(190), SM.hold_text(20)), ("+0.80%", "—", "text", "loss", "2.0일", "3.2시간", "20분"))
        self.assertEqual(SM.shadow_link_chip("OK")[0], "● 연결 정상"); self.assertIsNone(SM.ShadowSummary.parse("{not json")); self.assertIsNone(SM.ShadowSummary.read(paths.ledger_dir() / "coin" / "missing.json"))
    def test_engine_summary_shape_is_what_the_parser_reads(self):
        sys.path.insert(0, str(paths.engine_python_dir())); import short_shadow_v108 as eng
        src = pathlib.Path(eng.__file__).read_text(encoding="utf-8")
        for key in ('"link"', '"last_ok_at"', '"counts"', '"by_kind"', '"by_frame"', '"recent"', '"all"'): self.assertIn(key, src)

class MaWait(Home):
    def test_waiting_list_age_stopped_frames_and_reason_line(self):
        (paths.state_dir()).mkdir(parents=True, exist_ok=True); now = int(time.time() * 1000)
        rows = {"coin": [{"code": "KRW-AAA", "name": "에이", "tf": "30m", "ma_up": 3}, {"code": "KRW-BBB", "name": "비", "tf": "60m", "ma_up": 4}], "stock": [{"code": "005930", "name": "삼성전자", "tf": "day", "ma_up": 3}]}
        (paths.state_dir() / "ma_wait_v0770.json").write_text(json.dumps({"state": json.dumps(rows), "at": now}), encoding="utf-8")
        pause = {"ok": True, "state": {"markets": {"coin": [{"id": "ma", "paused": False, "paused_frames": ["30m"]}], "stock": [{"id": "ma", "paused": True, "paused_frames": []}]}}}
        (paths.state_dir() / "ma_wait_pause.json").write_text(json.dumps({"result": json.dumps(pause), "at": now}), encoding="utf-8")
        self.assertEqual([r["code"] for r in SM.ma_observations("coin")], ["KRW-BBB"]); self.assertEqual(SM.ma_observations("stock"), [])            # stopped 30m frame / stopped whole strategy are not listed
        self.assertTrue(SM.strategy_stopped("stock", "ma", "")); self.assertFalse(SM.strategy_stopped("coin", "ma", "5m")); self.assertTrue(SM.strategy_stopped("coin", "general", "x") is False)
        (paths.state_dir() / "ma_wait_v0770.json").write_text(json.dumps({"state": json.dumps(rows), "at": now - 61000}), encoding="utf-8"); self.assertEqual(SM.ma_wait_rows("coin"), [])   # older than 60 s = not trusted
        self.assertEqual(SM.wait_status_text({"coin": {"ma": {"wait_status": {"text": "BTC가 50일선보다 충분히 아래가 아님"}}}}), "BTC가 50일선보다 충분히 아래가 아님"); self.assertEqual(SM.wait_status_text({}), "")

class EngineContract(Home):
    def test_board_reads_the_real_engine_ledger_record(self):
        """short_ledger_v120 (writer) -> short_hub_v115 (hub record) -> the board model: the fixture shape is the engine's shape."""
        sys.path.insert(0, str(paths.engine_python_dir())); import short_ledger_v120 as LG, short_hub_v115 as HUB
        root = paths.ledger_dir(); lg = LG.Ledger(root, "reference"); base = int(time.time() * 1000) - 4 * 3600 * 1000
        for n in range(3):
            tr = {"id": f"T{n}", "frame": "30m", "symbol": "BTCUSDT", "filled_ms": base + n * 60000}
            self.assertIsNotNone(lg.open_position(tr, "SHORT_SAME", 100000.0 + n)); lg.update_mark(tr, "SHORT_SAME", 99900.0)
            if n < 2: lg.record_sale(tr, "SHORT_SAME", base + n * 60000 + 600000, 1.0, 99500.0, 0.5 if n == 0 else -0.3, 0.1, "TARGET", final=True)
        lg.close(); rec = HUB.ledger_record(str(root), "reference")
        for k in ("rule_summary", "rule_table", "rule_trades", "rule_series", "cell_series", "cell_trades", "positions", "executions"): self.assertIn(k, rec)
        t = SM.board_totals(rec["rule_summary"]); self.assertEqual((t["closed"], t["open"]), (2, 1)); self.assertEqual(SM.frame_chip(rec, "SHORT_SAME", "30m")[1], 2); self.assertEqual(len(SM.detail_trades(rec, "SHORT_SAME", "all")), 3)
        who, res, tone, l1, l2 = SM.trade_texts(SM.detail_trades(rec, "SHORT_SAME", "all")[0], int(time.time() * 1000)); self.assertIn("BTC", who); self.assertTrue(l1.startswith("진입 "))
        from PySide6 import QtWidgets; from artitrade_pc.ui import feature_shorts as FS
        app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([]); pg = FS.ShortBoardPage("sref"); pg.update_data({"records": {"coin": {"sref": {"ledger": rec}}}}); app.processEvents()
        self.assertTrue(pg.board.open_rule == "SHORT_SAME")

class Screens(Home):
    @classmethod
    def setUpClass(cls):
        from PySide6 import QtWidgets; from artitrade_pc.ui import theme as T
        cls.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([]); cls.app.setStyleSheet(T.QSS)
    def _data(self, **kw):
        rec = demo_records.build(); rec["coin"]["sref"] = {"ledger": F.ledger(**kw)}; rec["coin"]["sma"] = {"ledger": F.ledger((0, 5, 2, 0, 0, 0), 0)}
        return {"records": rec, "snapshot": {"started": True, "errors": []}, "at": 0, "demo": True, "error": ""}
    def _write_summary(self, ok_ago=10):
        s = F.summary_json(); s["link"]["last_ok_at"] = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(seconds=ok_ago)).isoformat(); SM.summary_file().write_text(json.dumps(s), encoding="utf-8")
    def test_board_rows_open_collapse_frame_pause(self):
        from artitrade_pc.ui import feature_shorts as FS; FS._SEL.clear(); FS._MEMORY.clear(); self._write_summary(); d = self._data(); pg = FS.ShortBoardPage("sref"); pg.show(); pg.update_data(d); self.app.processEvents(); b = pg.board
        self.assertEqual(b.open_rule, "SHORT_SAME"); self.assertEqual(len(b.rows), 6); self.assertEqual(b.slots["SHORT_SAME"].layout().count(), 1)                         # the leading rule is open by default
        b.select("SHORT_FULL"); self.app.processEvents(); self.assertEqual(b.open_rule, "SHORT_FULL"); self.assertEqual(FS._SEL["sref"], "SHORT_FULL|all")
        b.select_frame("SHORT_FULL", "30m"); self.assertEqual(FS._SEL["sref"], "SHORT_FULL|30m"); b.select("SHORT_FULL"); self.assertEqual(b.open_rule, ""); self.assertEqual(FS._SEL["sref"], "none|30m")   # a second tap closes it
        pg._sig = None; pg.update_data(d); self.assertEqual(pg.board.open_rule, "")                                                                                                          # 'none' survives a refresh
        self.assertFalse(SM.board_paused("reference")); pg.board.on_toggle_pause(); self.assertTrue(SM.board_paused("reference")); self.assertTrue(SM.control_paused(SM.control_read(), "reference"))
        self.assertFalse(SM.board_paused("ma"))                                                                                                                                            # the other strategy is untouched
    def test_empty_ledger_and_unreadable_source_do_not_crash(self):
        from artitrade_pc.ui import feature_shorts as FS; FS._SEL.clear(); FS._MEMORY.clear()
        for led in ({}, {"load_diagnostic": {"stage": "SHORT_LEDGER_NOT_READY"}}, {"rule_summary": {r: {"closed": 0, "open": 0} for r in SM.RULES}}):
            pg = FS.ShortBoardPage("sma"); pg.update_data({"records": {"coin": {"sma": {"ledger": led}}}}); self.app.processEvents()
    def test_position_card_shows_usdt_and_no_sell_button(self):
        from artitrade_pc.ui import feature_shorts as FS; from PySide6 import QtWidgets
        c = FS.short_position_card(F.ledger()["positions"][0]); texts = [l.text() for l in c.findChildren(QtWidgets.QLabel)]
        self.assertIn("숏 진입가", texts); self.assertIn("3,500.50 USDT", texts); self.assertTrue(any(t.startswith("현재가 · ") for t in texts)); self.assertIn("+12,500원", texts); self.assertFalse(c.findChildren(QtWidgets.QPushButton)); self.assertIn("+0.50%", texts)
    def test_shadow_block_states(self):
        from artitrade_pc.ui import feature_shorts as FS; from PySide6 import QtWidgets
        b = FS.ShadowShortBlock(); b.refresh(None); t = [l.text() for l in b.findChildren(QtWidgets.QLabel)]; self.assertIn("아직 기록이 없습니다", t); self.assertIn("● 대기 중", t)
        s = SM.ShadowSummary.parse(json.dumps(F.summary_json(exits=0))); b.refresh(s); t = [l.text() for l in b.findChildren(QtWidgets.QLabel)]; self.assertIn("아직 끝난 거래가 없습니다", t); self.assertTrue(any("감시 50종목" in x for x in t))
        self._write_summary(); blk = FS.shadow_short_block(); t = [l.text() for l in blk.findChildren(QtWidgets.QLabel)]
        self.assertIn("● 연결 정상", t); self.assertIn("+0.80%", t); self.assertTrue(any(x.startswith("표본 ") for x in t) is False); self.assertTrue(any("12건은 손절이 먼저" in x for x in t)); self.assertIn("SOL · MA 30m", t)
    def test_ma_wait_page_pending_reason_observation_and_why_line(self):
        from artitrade_pc.ui import feature_shorts as FS; from PySide6 import QtWidgets
        rec = demo_records.build(); (paths.state_dir()).mkdir(parents=True, exist_ok=True)
        rows = {"coin": [{"code": "KRW-AAA", "name": "에이", "tf": "30m", "ma_up": 3, "limit_price": 1234.5}]}; (paths.state_dir() / "ma_wait_v0770.json").write_text(json.dumps({"state": json.dumps(rows), "at": int(time.time() * 1000)}), encoding="utf-8")
        rec["coin"]["ma"]["ledger"]["pending"] = [{"code": "KRW-XRP", "tf": "60m", "status": "지정가 대기", "limit_price": 800.0}, {"code": "KRW-ADA", "tf": "5m"}]
        rec["coin"]["ma"]["wait_status"] = {"text": "BTC가 50일선보다 충분히 아래가 아님"}; pg = FS.MaWaitPage("coin", lambda code, m: 1250.0 if code == "KRW-AAA" else None); pg.update_data({"records": rec}); self.app.processEvents()
        t = [l.text() for l in pg.findChildren(QtWidgets.QLabel)]; self.assertIn("MA 매수 임박 · 120선 하락 · 4개 선 중 3개 이상 상승 · 1건", t); self.assertIn("지정가 대기", t); self.assertIn("사유 미기록 (조건 대기)", t); self.assertIn("● 관측 현재가 1,250원", t); self.assertIn("3/4", t)
        rec["coin"]["ma"]["ledger"]["pending"] = []; pg2 = FS.MaWaitPage("coin"); pg2.update_data({"records": rec}); t = [l.text() for l in pg2.findChildren(QtWidgets.QLabel)]; self.assertIn("선택한 목록에 기록 없음", t); self.assertIn("BTC가 50일선보다 충분히 아래가 아님", t); self.assertIn("● 관측 현재가 조회 중", t)
    def test_operation_page_validation_and_save(self):
        from artitrade_pc.ui import feature_shorts as FS; pg = FS.OperationShortsPage(); pg.update_data({}); self.assertEqual(pg.edits[("reference", "5m")].text(), "2,000,000"); self.assertEqual(pg.edits[("ma", "5m")].text(), "1,000,000")
        pg.edits[("ma", "30m")].setText("5,000"); pg.save(); self.assertEqual(pg.result.text(), "시드는 1만원~20억원 범위"); self.assertFalse(SM.control_file().exists())
        pg.edits[("ma", "30m")].setText("abc"); pg.save(); self.assertEqual(pg.result.text(), "시드에는 정수를 입력하세요.")
        pg.edits[("ma", "30m")].setText("2,500,000"); pg.save(); self.assertEqual(SM.control_seed(SM.control_read(), "ma", "30m"), 2500000); self.assertEqual(SM.control_seed(SM.control_read(), "reference", "5m"), 2000000)
        pg.boxes[("ma", "5m")].setChecked(False); self.assertTrue(SM.control_frame_paused(SM.control_read(), "ma", "5m")); pg.boxes[("ma", None)].setChecked(False); self.assertTrue(SM.control_paused(SM.control_read(), "ma")); self.assertFalse(pg.boxes[("ma", "30m")].isEnabled())
    def test_install_registers_pages_and_full_window_renders(self):
        from artitrade_pc.ui.main_window import MainWindow; from artitrade_pc.ui import features
        self._write_summary(); d = self._data()
        class H:
            last = d
            class updated: connect = staticmethod(lambda f: None)
            class boot: connect = staticmethod(lambda f: None)
            refresh_now = staticmethod(lambda: None)
        w = MainWindow(H, demo=True); w.resize(1280, 800); w.show(); self.assertNotIn("shorts", features.FAILED)
        self.assertIn("stock/ma_wait", w.pages); w.go("stock/ma_wait"); self.app.processEvents()
        for k in ("coin/sref", "coin/sma", "coin/ma_wait", "shadow_short", "operation_shorts"): self.assertNotIn(k, w.pages)       # 0.4.4 (owner 2027-01-02): the virtual-short research ended
        for m in ("stock", "coin"): self.assertFalse({"sref", "sma"} & {s for s, _ in M.strategy_list(m)})
        self.assertNotIn("coin/trend_watch", w.pages)       # the retired coin 마켓트렌드 has no screen (R37)
        w.hub.last = d; w.on_data(d)
        # the shorts never enter any profit figure of the dashboard (owner 2026-12-06): the home total is unchanged by their ledgers
        self.assertEqual([s for s, _ in M.dashboard_list("coin")], ["unified", "swap", "panic", "ma"])
if __name__ == "__main__": unittest.main()
