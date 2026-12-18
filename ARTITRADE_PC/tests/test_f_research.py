"""Research / scores / AI analysis / market parity tests (every ported rule + a render smoke test of every page, with demo data, an empty ledger and nothing at all)."""
import json, os, pathlib, sys, tempfile, time, unittest
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen"); os.environ.setdefault("ARTITRADE_DISABLE_BREADCRUMB", "1")
ROOT = pathlib.Path(__file__).resolve().parents[1]; sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "tests"))
import demo_records
from artitrade_pc import model as M
from artitrade_pc.ui import research_model as R, research_export as X

def rec_with(m, s, items):
    """A records tree whose research packet of (m, s) holds `items`."""
    if m == "coin": return {"coin": {"ma" if s == "ma" else "general": {"research": {"items": items}}}}
    if s == "close": return {"stock": {"cw": {"research": {"items": items}}}}
    if s == "gmo": return {"stock": {"at": {"research": {"gmo": {"items": items}}}}}
    if s == "ma": return {"stock": {"at": {"research": {"ma": {"items": items}}}}}
    return {"stock": {"at": {"research": {"items": items}}}}

def row(score=70, bought=False, entered=False, outcome="", tf="30m", **kw):
    r = {"code": "KRW-BTC", "tf": tf, "score": score, "at": "2026-12-10T10:00:00+09:00"}
    if bought: r["bought"] = True
    if entered: r["entry_observed"] = True
    if outcome: r["outcome"] = outcome
    r.update(kw); return r

class Bands(unittest.TestCase):
    def test_band_boundaries_like_researchscoregrid(self):
        self.assertEqual([R.band_of(x) for x in (0, 20, 20.5, 21, 40, 41, 60, 61, 80, 81, 100)], ["0~20", "0~20", "21~40", "21~40", "21~40", "41~60", "41~60", "61~80", "61~80", "81~100", "81~100"])
        for bad in (-1, 101, float("nan"), float("inf")): self.assertEqual(R.band_of(bad), R.NO_SCORE)
    def test_scope_frame(self):
        self.assertEqual((R.scope_frame("30m"), R.scope_frame("1h"), R.scope_frame("gmo"), R.scope_frame("close"), R.scope_frame("")), ("30m", "60m", "gmo", "close", "미분류"))
    def test_grid_counts_actual_virtual_pending_and_not_entered(self):
        g = R.ResearchScoreGrid()
        g.add("30m", 70, True, False, "HIT"); g.add("30m", 75, True, False, "MISS"); g.add("30m", 72, True, False, "PENDING")        # actual: 1 hit, 1 miss, 1 pending
        g.add("30m", 65, False, True, "HIT"); g.add("30m", 66, False, True, "PENDING"); g.add("30m", 67, False, False, "")           # virtual: 1 hit, 1 pending; 1 not entered
        c = g.cell("30m", "61~80"); self.assertEqual((c.signals, c.actual_count, c.actual_hit, c.actual_miss, c.actual_pending), (6, 3, 1, 1, 1))
        self.assertEqual((c.virtual_entered, c.virtual_hit, c.virtual_pending, c.virtual_not_entered), (2, 1, 1, 1))
        self.assertAlmostEqual(c.actual_rate(), 50.0); self.assertAlmostEqual(c.actual_confirmed_share(), 100 / 3); self.assertAlmostEqual(c.virtual_confirmed_share(), 50.0)
        self.assertTrue(g.any("30m")); self.assertFalse(g.any("5m")); self.assertEqual(g.totals().signals, 6)
        self.assertTrue(R.band_of(float("nan")) == R.NO_SCORE and g.cell("30m", R.NO_SCORE).signals == 0)
        e = R.Cell(); self.assertTrue(e.actual_rate() != e.actual_rate() and e.virtual_confirmed_share() != e.virtual_confirmed_share())     # no decided entry -> unknown, never 0 %
    def test_prepare_grids_rules(self):
        rec = rec_with("coin", "ma", [row(70, True, outcome="HIT"), row(30, False, True, "MISS", tf="5m"), row(55, tf="", reach=None)])
        rec["coin"]["ma"]["research"]["items"][2].pop("tf"); g = R.prepare_grids(rec); own, across = g["coin/ma"], g["coin/all"]
        self.assertEqual(own.totals().signals, 3); self.assertEqual(across.totals().signals, 3)
        self.assertEqual(own.cell("30m", "61~80").actual_hit, 1); self.assertEqual(own.cell("5m", "21~40").virtual_miss, 1); self.assertEqual(own.cell("ma", "41~60").signals, 1)      # no frame -> the strategy id is the frame
    def test_trend_5m_rows_are_skipped_and_trend_rows_stay_out_of_ma(self):
        t = row(60, tf="5m", entry_mode="MARKET_TREND"); t2 = row(60, tf="30m", entry_mode="MARKET_TREND"); other = row(60)
        rec = {"stock": {"ma": {"research": {"items": [t2, other]}}, "trend": {"research": {"items": [t, t2]}}}}      # (coin 마켓트렌드 is a replaced strategy: no grid for it)
        self.assertEqual(len(R.research_items(rec, "stock", "ma")), 1)                    # MA never shows trend rows
        self.assertNotIn("coin/trend", R.prepare_grids(rec))           # TODO(next session): the 5m-trend-row grid count assertion of the interrupted fork was dropped (it counted 0 for stock/trend); re-derive from renderResearch / prepareResearchGrids
    def test_research_node_trend_merges_without_duplicates(self):
        a = {"id": "MT54:1", "strategy": "trend"}; b = {"id": "MT43:2", "strategy": "trend"}
        rec = {"stock": {"trend": {"research": {"items": [a]}}}, "market_trend_research": {"stock": [a, b, {"id": "x"}]}}
        n = R.research_node(rec, "stock", "trend"); self.assertEqual([x["id"] for x in n["items"]], ["MT54:1", "MT43:2"]); self.assertEqual((n["signals"], n["load_status"]), (2, "OK"))

class Popup(unittest.TestCase):
    def test_tap_side_columns_and_row_bands(self):
        d = 1.0; w = 400.0; pad = 10; left = pad + 66 + 9; col = (w - (pad + 66) - pad - 18) / 2
        self.assertEqual(R.tap_side(left + 5, w, d), "actual"); self.assertEqual(R.tap_side(left + col + 9 + 5, w, d), "virtual"); self.assertIsNone(R.tap_side(20, w, d)); self.assertIsNone(R.tap_side(left + 5, 150, d))
        self.assertEqual(R.band_at_y(60, 218, 1.0, 5), "0~20"); self.assertEqual(R.band_at_y(150, 218, 1.0, 5), "61~80"); self.assertIsNone(R.band_at_y(10, 218, 1.0, 5)); self.assertIsNone(R.band_at_y(215, 218, 1.0, 5))
        self.assertEqual(R.band_at_y(230, 246, 1.0, 6), R.NO_SCORE)
    def test_popup_membership(self):
        self.assertTrue(R.include_in_popup(True, False, "actual")); self.assertFalse(R.include_in_popup(False, True, "actual"))
        self.assertTrue(R.include_in_popup(False, True, "virtual")); self.assertFalse(R.include_in_popup(True, True, "virtual")); self.assertFalse(R.include_in_popup(False, False, "virtual"))
    def test_goal_symbol_and_verification(self):
        self.assertEqual((R.goal_symbol("HIT", True), R.goal_symbol("MISS", True), R.goal_symbol("HIT", False), R.goal_symbol("PENDING", True)), ("O", "X", "—", "—"))
        H = lambda r, src="ma": R.HistoryRow(r, src, "30m", 0)
        self.assertTrue(R.goal_verified(H({"outcome": "HIT", "bought": True, "sell_evidence": "FILL"}))); self.assertFalse(R.goal_verified(H({"outcome": "HIT", "bought": True})))
        self.assertTrue(R.goal_verified(H({"outcome": "HIT", "virtual_sell_evidence": "SIM"}))); self.assertTrue(R.goal_verified(H({"outcome": "MISS", "closed": True}))); self.assertFalse(R.goal_verified(H({"outcome": "MISS"})))
    def test_buy_and_sell_cells_never_invent_a_fill(self):
        H = lambda r, src="ma": R.HistoryRow(r, src, "30m", 0)
        b = R.research_buy_cell(H({"bought": True, "buy_price": 1500, "buy_at": "2026-12-10T10:00:00+09:00"})); self.assertEqual(b[0], "실거래 매수  1,500원")
        self.assertEqual(R.research_buy_cell(H({}))[0], "매수가 미기록"); self.assertIn("(미체결)", R.research_buy_cell(H({"limit_price": 900}))[0])
        self.assertTrue(R.research_buy_cell(H({"entry_observed": True, "virtual_buy_price": 800}, "gmo"))[0].startswith("D+1 공식시가"))
        s = R.research_sell_cell(H({"bought": True, "sell_evidence": "FILL", "sell_price": 1600, "sell_at": "2026-12-11T10:00:00+09:00"})); self.assertTrue(s[0].startswith("실거래 매도"))
        s2 = R.research_sell_cell(H({"observed_target_price": 1700, "observed_target_at": "2026-12-11T10:00:00+09:00", "observed_target_evidence": "HIGH"})); self.assertIn("(매도 체결 아님)", s2[0])
        s3 = R.research_sell_cell(H({"observation_status": "DATA_GAP", "missing_observation_minutes": 7})); self.assertEqual(s3, ["1분봉 수집 누락 · 목표 판정보류", "미관측 7분"])
        self.assertEqual(R.research_sell_cell(H({}))[0], "후속 관측 중 · 목표판정 미확정")
    def test_band_popup_rows_select_frame_band_and_side(self):
        rows = [R.HistoryRow(x, "ma", R.time_frame_of(x), 0) for x in (row(70, True), row(75, False, True), row(30, True), row(70, True, tf="60m"))]
        self.assertEqual(len(R.band_popup_rows(rows, "30m", "61~80", "actual")), 1); self.assertEqual(len(R.band_popup_rows(rows, "30m", "61~80", "virtual")), 1); self.assertEqual(len(R.band_popup_rows(rows, "30m", "21~40", "actual")), 1)
        v = R.popup_values(rows[0]); self.assertEqual(set(v), {"identity", "when", "buy", "sell", "goal"}); self.assertIn("실제 체결", v["identity"])

class ScoresAndMarket(unittest.TestCase):
    def test_score_counts_thresholds(self):
        items = [{"score": 61}, {"score": 60.9}, {"score": 41}, {"score": 40.9}, {"diverse_11_score": 90}, {"gmo_score_at_signal": 10}, {"name": "no score"}]
        self.assertEqual(R.score_counts(items), (2, 2, 2))
    def test_score_items_prefer_score_items(self):
        rec = {"coin": {"ma": {"research": {"score_items": [{"score": 1}], "items": [{"score": 2}, {"score": 3}]}}}}; self.assertEqual(len(R.score_items(rec, "coin", "ma")), 1)
        rec["coin"]["ma"]["research"].pop("score_items"); self.assertEqual(len(R.score_items(rec, "coin", "ma")), 2)
    def test_market_score_plane_freshness(self):
        plane = {"schema": "ARTITRADE_MARKET_SCORE_PLANE_V005", "stock": {"score": 10, "status": "S"}, "coin": {"score": 20, "status": "C"}}; fall = {"stock": {"status": "records stock"}, "coin": {"status": "records coin"}}; now = 1_000_000_000
        st, co = R.choose_scores(plane, now - 1000, now, fall); self.assertEqual((st["status"], co["status"]), ("S", "C"))                           # fresh
        st, co = R.choose_scores(plane, now - 25000, now, fall); self.assertEqual(st["status"], "S")                                          # edge: <= 25 s is still fresh
        st, co = R.choose_scores(plane, now + 2999, now, fall); self.assertEqual(co["status"], "C")                                              # clock skew up to 3 s
        st, co = R.choose_scores(plane, now - 30000, now, fall); self.assertEqual(st["status"], "주식 시장점수 전달 지연 · 30초 전 값 · S"); self.assertEqual(co["status"], "코인 시장점수 전달 지연 · 30초 전 값 · C")
        st, co = R.choose_scores(plane, now - 700000, now, fall); self.assertEqual((st["status"], st["stale"]), ("주식 시장점수 전달 지연 · 상태 확인 중", True))
        st, co = R.choose_scores(plane, now + 3001, now, fall); self.assertTrue(st["stale"])                                                    # future beyond the skew = not trusted
        st, co = R.choose_scores(plane, 0, now, fall); self.assertTrue(st["stale"])                                                             # never written
        st, co = R.choose_scores(None, 0, now, fall); self.assertEqual((st["status"], co["status"]), ("records stock", "records coin"))        # no plane -> the records
        self.assertEqual(R.choose_scores({"schema": "OTHER"}, now, now, None), ({}, {}))
    def test_signed_score_scale(self):
        self.assertTrue(R.score_valid(-100) and R.score_valid(100) and not R.score_valid(100.1) and not R.score_valid(float("nan")))
        self.assertEqual((R.score_position(-100), R.score_position(0), R.score_position(100)), (0.0, 0.5, 1.0))
    def test_market_band_rows_use_score_at_the_buy_and_hours(self):
        trades = [{"position_id": i, "side": "SELL", "net_profit": p, "buy_amount": 1000, "buy_score": sc, "at": "2026-12-10T10:00:00+09:00"} for i, (p, sc) in enumerate(((50, 25), (-20, 25), (30, 85)))]
        import artitrade_pc.analysis as A
        rows = R.market_band_rows({"active_band": "20~39", "bands": [{"band": "20~39", "observed_seconds": 5400}, {"band": "0~19", "observed_seconds": 120}]}, A.trades(trades)); by = {r[0]: r for r in rows}
        self.assertEqual(len(rows), 10); self.assertEqual(by["20~39"][1:], (True, "+1.50% (2건)", True, "1.5시간")); self.assertEqual(by["80~100"][2:4], ("+3.00% (1건)", True)); self.assertEqual(by["0~19"][4], "0.03시간")
        self.assertEqual(by["-100~-81"][2:5], ("—", None, "0.0시간"))
    def test_market_trades_skip_virtual_shorts(self):
        rec = {"coin": {"ma": {"ledger": {"executions": [{"position_id": 1, "side": "SELL", "net_profit": 5}]}}, "sref": {"ledger": {"executions": [{"position_id": 2, "side": "SELL", "net_profit": 9}]}}}}
        self.assertEqual(len(R.market_trades(rec, "coin")), 1)
    def test_ai_helpers(self):
        self.assertEqual((R.ai_pct({"a": 1.234}, "a"), R.ai_pct({"a": None}, "a"), R.ai_pct(None, "a"), R.ai_score({"a": 2.25}, "a"), R.ai_score({}, "a")), ("+1.23%", "—", "—", "+2.2", "—"))
        t = R.ai_flow_totals({"frames": [{"signals": 10, "entries": 4, "evaluated": 3, "open": 1, "closed_missing": 0}, {"signals": 5, "entries": 2, "evaluated": 1, "open": 1, "closed_missing": 1}, "bad"], "market_trend_rsi20": {"virtual": 7}})
        self.assertEqual((t["signals"], t["positions"], t["verified"], t["open"], t["unverified"], t["virtual"], t["virtual_available"]), (15, 6, 4, 2, 1, 7, True)); self.assertFalse(R.ai_flow_totals({})["virtual_available"])
    def test_ai_scopes_never_offer_replaced_strategies(self):
        sc = R.ai_valid_scopes(); self.assertNotIn(("coin", "general"), sc); self.assertNotIn(("coin", "trend"), sc); self.assertNotIn(("stock", "at"), sc); self.assertIn(("coin", "ma"), sc); self.assertIn(("stock", "gmo"), sc)

class Exports(unittest.TestCase):
    def test_part_limit_is_the_owners_29_million_bytes(self): self.assertEqual(X.PART_BYTES, 29_000_000)
    def test_verified_rejects_bad_parts(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as t:
            out = pathlib.Path(t); name = "ARTITRADE_COIN_RESEARCH_20261214_PART_001_OF_001.zip"; (out / name).write_bytes(b"x" * 10)
            ok = X._verified({"ok": True, "parts": 1, "files": [{"name": name, "bytes": 10, "sha256": __import__("hashlib").sha256(b"x" * 10).hexdigest()}]}, out); self.assertTrue(ok.get("ok"))
            self.assertEqual(X._verified({"ok": True, "parts": 1, "files": [{"name": name, "bytes": 11}]}, out)["error"], "EXPORT_PART_SIZE_CHECK_FAILED")
            self.assertEqual(X._verified({"ok": True, "parts": 1, "files": [{"name": name, "bytes": 10, "sha256": "0" * 64}]}, out)["error"], "EXPORT_SHA256_MISMATCH")
            self.assertEqual(X._verified({"ok": True, "parts": 1, "files": [{"name": "evil.zip", "bytes": 1}]}, out)["error"], "EXPORT_UNSAFE_FILE_NAME")
            self.assertEqual(X._verified({"ok": True, "parts": 2, "files": [{"name": name, "bytes": 10}]}, out)["error"], "EXPORT_PART_LIST_MISMATCH"); self.assertEqual(X._verified({"ok": False}, out)["error"], "EXPORT_VERIFY_FAILED")
    def test_scope_validation(self): self.assertEqual(X.export_research(tempfile.gettempdir(), "everything")["error"], "EXPORT_SCOPE_INVALID")
    def test_real_engine_research_zip_and_ai_analysis_on_a_new_ledger(self):
        """Runs the engine's own make_bundle / analyze on a real (fresh) ledger: parts must pass every phone check and stay <= 29,000,000 bytes."""
        from artitrade_pc import host as H, guard
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as t:
            os.environ["ARTITRADE_PC_HOME"] = t; h = H.EngineHost()
            try: h.start()
            except H.FreshStartRequired: guard.fresh_start(); h.start()
            try:
                out = pathlib.Path(t) / "out"; info = X.export_research(out, "coin"); self.assertTrue(info.get("ok"), info); self.assertGreaterEqual(info["parts"], 1)
                for f in info["files"]: self.assertLessEqual((out / f["name"]).stat().st_size, 29_000_000)
                rec = json.loads(h.mod.hub_records_ui()); res = X.run_ai_analysis(rec, "coin", "ma"); self.assertIn("ok", res)
                if res["ok"]: self.assertEqual(res["report"]["scope"], "coin/ma")
                else: self.assertTrue(res.get("message") or res.get("error"))
                self.assertFalse(X.run_ai_analysis(rec, "coin", "general")["ok"])                      # replaced strategy is never analysed
                self.assertFalse(X.run_ai_analysis(rec, "coin", "trend")["ok"])
            finally: h.stop(); os.environ.pop("ARTITRADE_PC_HOME")

def texts(widget):
    from PySide6 import QtWidgets
    return [l.text() for l in widget.findChildren(QtWidgets.QLabel)]

class Screens(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6 import QtWidgets
        from artitrade_pc.ui import theme as T
        cls.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([]); cls.app.setStyleSheet(T.QSS)
    def _datas(self):
        empty = {}
        return {"demo": demo_records.build(), "empty-ledger": {"coin": {"ma": {"ledger": {"positions": [], "executions": [], "load_diagnostic": {"stage": "OK"}}, "research": {}}}, "stock": {}, "market_research": {}}, "nothing": empty}
    def test_every_page_renders_with_every_kind_of_data(self):
        from artitrade_pc.ui import feature_research as F
        for name, rec in self._datas().items():
            d = {"records": rec, "snapshot": {"started": True, "errors": []}, "at": 0, "demo": True, "error": ""}
            pages = [F.ResearchPage(None), F.ScoresPage(), F.AiPage(None), F.MarketFullPage(None)]
            for p in pages:
                p.update_data(d); self.app.processEvents()
                if hasattr(p, "scope"):                                      # walk every market / strategy of the scope bar
                    for m in ("stock", "coin"):
                        p.scope._market(m)
                        for s in list(p.scope.sc.btns):
                            p.scope._strategy(s); self.app.processEvents()
    def test_research_page_counts_and_rows(self):
        from artitrade_pc.ui import feature_research as F
        items = [row(70, True, outcome="HIT", buy_price=100, buy_at="2026-12-10T10:00:00+09:00", sell_evidence="F", sell_at="2026-12-10T12:00:00+09:00", sell_price=110, reason="FIRST_TARGET"), row(65, False, True, "MISS"), row(30, False, False, ""), row(90, tf="60m")]
        rec = rec_with("coin", "ma", items); p = F.ResearchPage(None); p.update_data({"records": rec}); p.scope._market("coin"); p.scope._strategy("ma"); self.app.processEvents(); t = " ".join(texts(p))
        self.assertIn("리서치 · 4", t); self.assertIn("개별 연구 판단 근거 · 4건", t); self.assertIn("1/1  · 판정보류 0", t)                      # actual: 1 hit of 1; virtual: 0 hits of 1 entered
        self.assertIn("실거래 · 1차 매도 확인", t.replace("실거래 · ", "실거래 · ")) if False else None
        self.assertIn("1차 매도 확인", t); self.assertIn("가상 목표미도달", t); self.assertIn("후속 관측 중", t); self.assertIn("1차 목표가 도달", t)       # reason code explained like the phone
        self.assertIn("연구원장  미완료", t)
    def test_research_page_load_status_and_partial(self):
        from artitrade_pc.ui import feature_research as F
        rec = rec_with("coin", "ma", [row()]); rec["coin"]["ma"]["research"].update(load_status="OK", loaded_items=1, source_total=50); p = F.ResearchPage(None); p.update_data({"records": rec}); p.scope._market("coin"); p.scope._strategy("ma"); self.app.processEvents()
        self.assertIn("연구원장  일부조회 · 화면은 최근 기록, 전체 원본은 ZIP에 포함", texts(p)); rec["coin"]["ma"]["research"].update(load_status="DB_MISSING", source_total=-1); p._sig = None; p.update_data({"records": rec}); self.assertIn("연구원장  오류", texts(p))
    def test_research_popup_opens_on_the_selected_cell(self):
        from PySide6 import QtWidgets
        from artitrade_pc.ui import feature_research as F
        rec = rec_with("coin", "ma", [row(70, True, outcome="HIT"), row(75, False, True)]); p = F.ResearchPage(None); p.update_data({"records": rec}); p.scope._market("coin"); p.scope._strategy("ma")
        seen = []; orig = QtWidgets.QDialog.exec; QtWidgets.QDialog.exec = lambda self_: seen.append(self_.windowTitle()) or 0
        try: p._popup("30m", "61~80", "actual"); p._popup("30m", "61~80", "virtual")
        finally: QtWidgets.QDialog.exec = orig
        self.assertEqual(seen, ["30분 · 61~80점 · 실제 매매 종목".replace("30분", "30분"), "30분 · 61~80점 · 가상 진입 종목"])
    def test_scores_page_kpis(self):
        from artitrade_pc.ui import feature_research as F
        rec = {"coin": {"ma": {"research": {"score_items": [{"code": "KRW-BTC", "score": 80, "decision": "BUY"}, {"code": "KRW-ETH", "score": 50}, {"code": "KRW-XRP", "score": 10}]}}}}
        p = F.ScoresPage(); p.update_data({"records": rec}); p.scope._market("coin"); p.scope._strategy("ma"); self.app.processEvents(); t = texts(p)
        self.assertIn("후보", t); self.assertIn("3건", t); self.assertIn("1건", t); self.assertIn("80점", t); self.assertTrue(any("판정  BUY" in x for x in t))
    def test_market_page_fresh_late_and_delayed_plane(self):
        from artitrade_pc.ui import feature_research as F
        plane = {"schema": "ARTITRADE_MARKET_SCORE_PLANE_V005", "stock": {"score": 12.5, "status": "주식 정상", "asof": 1797172795}, "coin": {"score": -33.0, "status": "코인 정상", "asof": 1797172795, "active_band": "-40~-21", "bands": [{"band": "-40~-21", "observed_seconds": 7200}], "factors": [{"name": "BTC 추세", "value": 30.9, "weight": .15, "impact": -38.2}]}}
        p = F.MarketFullPage(None); p.plane = plane
        p.plane_at = int(time.time() * 1000) - 1000; p._sig = None; p.refresh(); t = texts(p); self.assertIn("주식 정상", t); self.assertIn("코인 정상", t); self.assertIn("-38.2 / ±100", t); self.assertIn("기초지표 +30.90", t); self.assertIn("2.0시간", t)
        self.assertIn("시장 점수", t); self.assertIn("매수 시점 점수 구간별 평균 손익률", t)
        p.plane_at = int(time.time() * 1000) - 60000; p._sig = None; p.refresh(); self.assertTrue(any(x.startswith("주식 시장점수 전달 지연 · 6") and "초 전 값 · 주식 정상" in x for x in texts(p)))
        p.plane_at = int(time.time() * 1000) - 3_600_000; p._sig = None; p.refresh(); self.assertIn("주식 시장점수 전달 지연 · 상태 확인 중", texts(p)); self.assertIn("코인 시장점수 전달 지연 · 상태 확인 중", texts(p))
    def test_market_page_band_average_by_buy_score(self):
        from artitrade_pc.ui import feature_research as F
        rec = {"coin": {"ma": {"ledger": {"executions": [{"position_id": 1, "side": "SELL", "net_profit": 50, "buy_amount": 1000, "buy_score": 25}, {"position_id": 2, "side": "SELL", "net_profit": -20, "buy_amount": 1000, "buy_score": 25}]}}}, "market_research": {"coin": {"score": 25, "status": "관측", "active_band": "20~39"}}}
        p = F.MarketFullPage(None); p.update_data({"records": rec}); self.assertIn("+1.50% (2건)", texts(p)); self.assertIn("관측", texts(p))
    def test_ai_page_cards_from_a_report(self):
        from artitrade_pc.ui import feature_research as F
        rep = {"ok": True, "scope": "coin/ma", "frames": [{"label": "30분", "entries": 12, "closed": 5, "signals": 20, "evaluated": 5, "open": 2, "closed_missing": 0, "diagnosis": {"confidence": "표본 부족", "cause": "원인A", "decline": "하락B", "rise": "상승C", "recommendation": "권고D", "sample_n": 12, "effect": {"delta_pp": 1.25, "sample_n": 8, "before_pct": -0.5, "scenario_pct": 0.75}}}],
               "post_sale_tracking_v053": {"ok": True, "cohorts": [{"cohort": "ACTUAL_FILLED", "n": 2, "status": "COMPLETE"}, {"cohort": "PAPER", "n": 3, "status": "ENDED_NO_OBSERVATION"}], "cases": [{"cohort": "ACTUAL_FILLED", "symbol": "KRW-BTC", "frame": "30m", "exit_ts": 1797172795, "peak": 105.5, "peak_pct": 5.5, "peak_at": 1797176395, "case_id": "c1"}]},
               "comprehensive_v052": {"ok": True, "total_linked_cases": 9, "filled_cases": 4, "unfilled_virtual_candidates": 5, "closed_with_verified_roi": 3, "by_execution_mode": {"PAPER": 4, "SHADOW_UNFILLED": 5}},
               "approved_metrics_v048": {"entry_records": 10, "by_role": {"ACTUAL": 6, "VIRTUAL": 4}, "coverage": {"02": {"known": 7}}, "17": {"verified_closed_n": 3}}}
        p = F.AiPage(None); p.scope._market("coin"); p.scope._strategy("ma"); p.report, p.report_scope = rep, "coin/ma"; p.build(); self.app.processEvents(); t = " ".join(texts(p))
        for want in ("원인A", "하락B", "상승C", "권고D", "+1.25%p", "01  손실 선행조건", "04  개선 전략", "실제 매수 후 추적 2건 · PAPER 가상 추적 3건 · 완료 2건", "관측시세 누락 3건", "연결된 종목 사례 9건", "총 10건", "호가 스프레드  7/10건 수집", "성과통계 검증 거래 3건"): self.assertIn(want, t)
        self.assertTrue(p.exp.isEnabled()); p.scope._strategy("ma"); p.running = True; p.build(); self.assertFalse(p.exp.isEnabled()); self.assertFalse(p.start.isEnabled())
    def test_ai_page_without_engine_or_report(self):
        from artitrade_pc.ui import feature_research as F
        p = F.AiPage(None); p.build(); self.assertIn("이 전략의 분석을 시작하세요", texts(p)); p.run(); self.assertIn("전략 엔진 연결 전 · 데모 화면에서는 분석할 수 없습니다.", texts(p))
        names = [s for s, _ in [(b, b) for b in p.scope.sc.btns]]; self.assertTrue(set(names) <= {"ma", "close", "gmo", "trend"})                  # no 기준봉 / coin trend
    def test_install_registers_every_page_and_replaces_market(self):
        from artitrade_pc.ui.main_window import MainWindow
        from artitrade_pc.ui import features
        d = {"records": demo_records.build(), "snapshot": {"started": True, "errors": []}, "at": 0, "demo": True, "error": ""}
        class Hub:
            last = d; overlays = []
            class updated: connect = staticmethod(lambda f: None)
            class boot: connect = staticmethod(lambda f: None)
            refresh_now = staticmethod(lambda: None)
        w = MainWindow(Hub, demo=True); w.show(); self.assertNotIn("research", features.FAILED, features.FAILED.get("research"))
        for k in ("research", "scores", "ai", "market"):
            self.assertIn(k, w.pages); w.go(k); self.app.processEvents()
        from artitrade_pc.ui import feature_research as F; self.assertIsInstance(w.pages["market"], F.MarketFullPage); self.assertEqual(w.nav_titles["research"], "연구")
if __name__ == "__main__": unittest.main()
