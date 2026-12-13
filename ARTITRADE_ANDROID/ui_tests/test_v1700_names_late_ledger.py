"""1.7.0: main/filler names, Korean coin + stock names, late 마켓패닉 scan, swap/panic own ledger in the screens."""
import pathlib, sys, tempfile, unittest, json

HERE = pathlib.Path(__file__).resolve().parent
JAVA = HERE.parent / "app" / "src" / "main" / "java" / "com" / "artitrade" / "mobile"
import swap_hub_v133 as SH
import market_panic_ledger_v159 as MH
import market_panic_engine_v159 as E
import display_names_v170 as DN


class Names(unittest.TestCase):
    def test_main_strategy_and_filler_names(self):
        # 1.7.2 (owner): 스와핑(롱) / 스와핑(숏) / 스와핑(채움), 마켓패닉(롱) / 마켓패닉(채움); no candidate numbers, no sleeve names
        self.assertEqual(SH._name("KRW-NEAR", "LONG"), "NEAR · 스와핑(롱)")
        self.assertEqual(SH._name("KRW-NEAR", "FLUSH"), "NEAR · 스와핑(롱)")
        self.assertEqual(SH._name("KRW-NEAR", "SHORT"), "NEAR · 스와핑(숏)")
        self.assertEqual(SH._name("KRW-NEAR", "FILL"), "NEAR · 스와핑(채움)")
        for side in ("PANIC", "REL", "TREND"):
            self.assertEqual(MH._name("KRW-NEAR", side), "NEAR · 마켓패닉(롱)")
        self.assertEqual(MH._name("KRW-NEAR", "FILL"), "NEAR · 마켓패닉(채움)")
        for t in (SH.TITLE, MH.TITLE):
            self.assertFalse(any("후보" in v for v in t.values()))

    def test_korean_coin_names_replace_the_symbol_in_every_coin_row(self):
        DN._NAMES.clear(); DN._NAMES["KRW-NEAR"] = "니어프로토콜"; DN._STATE.update(loaded=True, last_try=10 ** 12)
        out = {"coin": {"swap": {"ledger": {"positions": [{"market": "KRW-NEAR", "name": "NEAR · 스와핑(채움)"}], "executions": [{"market": "KRW-NEAR"}, {"code": "KRW-NEAR", "name": "KRW-NEAR"}]}}}}
        DN.apply(out, tempfile.gettempdir())
        led = out["coin"]["swap"]["ledger"]
        self.assertEqual(led["positions"][0]["name"], "니어프로토콜 · 스와핑(채움)")
        self.assertEqual([r["name"] for r in led["executions"]], ["니어프로토콜", "니어프로토콜"])
        DN._NAMES.clear()

    def test_unknown_coin_row_is_left_alone(self):
        DN._NAMES.clear(); DN._STATE.update(loaded=True, last_try=10 ** 12)
        out = {"coin": {"x": {"ledger": [{"market": "KRW-ZZZ", "name": "ZZZ"}]}}}
        DN.apply(out, tempfile.gettempdir())
        self.assertEqual(out["coin"]["x"]["ledger"][0]["name"], "ZZZ")

    def test_stock_code_rows_get_the_name_learned_from_other_rows(self):
        with tempfile.TemporaryDirectory() as root:
            DN._SNAMES.clear(); DN._SSTATE["loaded"] = False
            out = {"stock": {"ma": {"ledger": {"positions": [{"code": "005930", "name": "삼성전자"}], "executions": [{"code": "005930"}, {"code": "005930", "name": "005930"}, {"code": "000660", "name": "000660"}]}}}}
            DN.apply_stock(out, root)
            ex = out["stock"]["ma"]["ledger"]["executions"]
            self.assertEqual([x.get("name") for x in ex], ["삼성전자", "삼성전자", "000660"])
            self.assertEqual(json.load(open(root + "/stock/stock_names.json", encoding="utf8")), {"005930": "삼성전자"})
            DN._SNAMES.clear(); DN._SSTATE["loaded"] = False


class MarkAge(unittest.TestCase):
    def test_hub_mark_at_is_milliseconds_the_screen_formats_as_age(self):
        # the ledgers store time.time() (seconds); the screen's priceAge() takes milliseconds ("498706시간 전" when seconds were passed)
        import inspect
        self.assertIn('int(p.get("mark_at") or 0) * 1000', inspect.getsource(SH))
        self.assertIn('int(p.get("mark_at") or 0) * 1000', inspect.getsource(MH))


class LateScan(unittest.TestCase):
    def _bars(self):
        rows = [[d, 100.0, 101.0, 99.0, 100.0 - (i if d > 5 else 0) * 2.0, 1e9] for i, d in enumerate(range(1, 12))]
        return rows

    def test_late_panic_order_is_valid_the_whole_next_day_and_uses_the_real_open(self):
        state = {"open": [], "pending": [], "next_id": 1, "cash": 2e6, "realized": 0, "last_day": 0}
        orig = E.panic_signal
        E.panic_signal = lambda rows: (True, {"d5": 3.0})
        try:
            bars = {"KRW-AAA": [[11, 100, 101, 99, 100, 1e9]], "KRW-BTC": [[11, 1, 1, 1, 1, 1]]}
            ev = E.scan(state, 11, bars, {"KRW-AAA": 90.0}, create_orders=True, late=True, limit_open={"KRW-AAA": 100.0})
        finally:
            E.panic_signal = orig
        o = state["pending"][0]
        self.assertEqual(o["valid_day"], 13)                      # day + 2: no fill from hours before the order existed
        self.assertAlmostEqual(o["limit"], 100.0 * (1 - E.LIMIT_BELOW))
        self.assertTrue(o.get("late"))
        self.assertEqual(ev[0]["valid_day"], 13)

    def test_in_window_order_is_unchanged(self):
        state = {"open": [], "pending": [], "next_id": 1, "cash": 2e6, "realized": 0, "last_day": 0}
        orig = E.panic_signal
        E.panic_signal = lambda rows: (True, {"d5": 3.0})
        try:
            E.scan(state, 11, {"KRW-AAA": [[11, 100, 101, 99, 100, 1e9]], "KRW-BTC": [[11, 1, 1, 1, 1, 1]]}, {"KRW-AAA": 100.0}, create_orders=True)
        finally:
            E.panic_signal = orig
        self.assertEqual(state["pending"][0]["valid_day"], 12)
        self.assertFalse(state["pending"][0].get("late"))


class Screens(unittest.TestCase):
    def test_swap_and_panic_screens_read_their_own_ledger_not_the_reference_bar_ledger(self):
        a = (JAVA / "UnifiedVisualActivity.java").read_text("utf8")
        self.assertIn('if("coin".equals(m)&&(isShortStrategy(s)||"swap".equals(s)||"panic".equals(s))){', a)
        self.assertIn('private static boolean isShortStrategy(String s){return "sref".equals(s)||"sma".equals(s);}', a)


class Detail(unittest.TestCase):
    def test_the_detail_strip_has_no_reference_bar_score_or_realized_roi_cell_and_writes_the_basis_out(self):
        a = (JAVA / "UnifiedVisualActivity.java").read_text("utf8")
        self.assertNotIn('"기준봉·D일·매수일"', a)
        self.assertNotIn('historyEvidenceCell(fields,"판단점수"', a)
        self.assertNotIn('historyEvidenceCell(fields,"실현 수익률"', a)
        self.assertNotIn('"reference","score","price"', a)
        self.assertIn('"매도 근거  "', a)

    def test_closed_swap_and_panic_longs_start_a_post_sale_observation_but_the_bybit_short_does_not(self):
        import sqlite3, post_exit_sources_v053 as PS
        with tempfile.TemporaryDirectory() as root:
            import os
            for rel in ("coin/swap/swap_paper.sqlite3", "coin/panic/panic_paper.sqlite3"):
                os.makedirs(os.path.dirname(os.path.join(root, rel)), exist_ok=True)
                c = sqlite3.connect(os.path.join(root, rel))
                c.execute("CREATE TABLE swap_positions(id INTEGER PRIMARY KEY, side TEXT, market TEXT, entry REAL, status TEXT, exit_day INTEGER, exit_at INTEGER)")
                c.execute("INSERT INTO swap_positions VALUES(1,'LONG','KRW-NEAR',5000,'CLOSED',20000,0)")
                c.execute("INSERT INTO swap_positions VALUES(2,'SHORT','KRW-ETH',3000,'CLOSED',20000,0)")
                c.execute("INSERT INTO swap_positions VALUES(3,'FILL','KRW-SOL',100,'CLOSED',20000,1728000123)")
                c.execute("INSERT INTO swap_positions VALUES(4,'LONG','KRW-ADA',100,'OPEN',0,0)")
                c.commit(); c.close()
            problems = []
            sw = PS._hub_closed(root, "swap", "coin/swap/swap_paper.sqlite3", problems)
            self.assertEqual(sorted(x["symbol"] for x in sw), ["KRW-NEAR", "KRW-SOL"])
            self.assertTrue(all(":position:" in x["source_ref"] and x["strategy"] == "swap" and x["frame"] == "day" for x in sw))
            self.assertEqual([x for x in sw if x["symbol"] == "KRW-NEAR"][0]["source_ref"], "swap:position:1:" + str(20000 * 86400))
            self.assertEqual(problems, [])
            self.assertEqual(len(PS._hub_closed(root, "panic", "coin/panic/panic_paper.sqlite3", problems)), 2)
            self.assertEqual(len(PS.scan(root, 20001 * 86400)[0]) >= 4, True)


class Vault(unittest.TestCase):
    def test_the_vault_is_a_third_part_next_to_realized_and_holding(self):
        a = (JAVA / "UnifiedVisualActivity.java").read_text("utf8")
        b = (JAVA / "IntegratedBoardUi.java").read_text("utf8")
        self.assertIn('pills.addView(pill("금고", vault, "hero|vault"), vl);', b)
        self.assertIn('amountLine("금고", t.vault', b)
        self.assertIn("if(\"coin\".equals(m)&&\"swap\".equals(def[0])&&finite(vault)){tile.vault=vault;if(finite(tile.realized))tile.realized-=vault;}", a)
        self.assertIn("knownR>0?(finite(vault)?realized-vault:realized):Double.NaN", a)        # 확정 excludes the 금고, total = 확정 + 보유 + 금고 unchanged
        self.assertIn('text("금고",12)', a)                                                    # the strategy dashboard shows it too

    def test_the_hub_record_carries_the_savings(self):
        import inspect
        self.assertIn('"withdrawn": round(book.pool)', inspect.getsource(SH))


class HubBasis(unittest.TestCase):
    def _root(self, root):
        import os, sqlite3
        os.makedirs(root + "/coin/swap", exist_ok=True)
        c = sqlite3.connect(root + "/coin/swap/swap_paper.sqlite3")
        c.execute("CREATE TABLE swap_positions(id INTEGER PRIMARY KEY, side TEXT, market TEXT, signal_day INT, entry_day INT, entry REAL, size INT, limit_price REAL, rsi REAL, spread REAL, status TEXT, exit_day INT, exit_price REAL, exit_kind TEXT, net_pct REAL, net_krw INT, funding_pct REAL)")
        c.execute("INSERT INTO swap_positions VALUES(1,'LONG','KRW-NEAR',20000,20001,5.0,400000,5.0,4.2,0.003,'CLOSED',20004,5.5,'MA5',9.1,36000,0)")
        c.execute("INSERT INTO swap_positions VALUES(2,'SHORT','KRW-ETH',20000,20001,0.0042,400000,0.0043,96.5,0.003,'OPEN',NULL,NULL,'',NULL,NULL,0)")
        c.commit(); c.close()

    def test_numbers_of_the_buy_and_the_sell_are_written_out(self):
        import trade_basis_hub_v174 as TB
        with tempfile.TemporaryDirectory() as root:
            self._root(root)
            b = TB.from_hub(root, "swap", "1", "BUY")["verified_trade_basis"]
            self.assertIn("RSI(2) 4.2", b); self.assertIn("체결가 5", b); self.assertIn("후보4", b)
            s = TB.from_hub(root, "swap", "1", "SELL")["verified_trade_basis"]
            self.assertIn("매수가 5 → 매도가 5.5", s); self.assertIn("+9.10%", s); self.assertIn("보유 3일", s)
            sh = TB.from_hub(root, "swap", "2", "BUY")["verified_trade_basis"]
            self.assertIn("RSI(2) 96.5", sh); self.assertIn("후보1", sh)
            self.assertEqual(TB.from_hub(root, "swap", "99", "BUY"), {})

    def test_the_evidence_lookup_answers_for_swap_and_panic_rows(self):
        import json, trade_history_evidence_v057 as TE
        with tempfile.TemporaryDirectory() as root:
            self._root(root)
            req = json.dumps([{"key": "k1", "market": "coin", "strategy": "swap", "frame": "day", "symbol": "KRW-NEAR", "position_id": "1", "side": "SELL", "at": "2026-12-12T09:00:00+09:00"}])
            out = json.loads(TE.lookup_batch(root, req))
            self.assertIn("매수가 5 → 매도가 5.5", out["k1"]["verified_trade_basis"])


class Times(unittest.TestCase):
    def test_a_time_exit_is_labelled_at_the_close_of_the_exit_day_not_at_its_open(self):
        # candidate 6 holds 3 days: entry day D, exit booked at the close of D+2 = the start of D+3 (72 h), it used to read D+2 = 48 h
        self.assertEqual(SH._exit_iso({"exit_day": 20002, "exit_kind": "TIME"}), SH.LG.day_iso(20003))
        self.assertEqual(SH._exit_iso({"exit_day": 20002, "exit_kind": "NO_DATA"}), SH.LG.day_iso(20003))
        self.assertEqual(SH._exit_iso({"exit_day": 20002, "exit_kind": "MA5"}), SH.LG.day_iso(20002))      # executed at the next open: already that day's start
        self.assertEqual(MH._exit_iso({"exit_day": 20002, "exit_kind": "TIME_14D"}), MH.LG.day_iso(20003))
        self.assertEqual(MH._exit_iso({"exit_day": 20002, "exit_kind": "TRAIL"}), MH.LG.day_iso(20002))

    def test_the_basis_text_counts_the_hold_the_same_way(self):
        import sqlite3, os, trade_basis_hub_v174 as TB
        with tempfile.TemporaryDirectory() as root:
            os.makedirs(root + "/coin/swap")
            c = sqlite3.connect(root + "/coin/swap/swap_paper.sqlite3")
            c.execute("CREATE TABLE swap_positions(id INTEGER PRIMARY KEY, side TEXT, market TEXT, signal_day INT, entry_day INT, entry REAL, size INT, limit_price REAL, rsi REAL, spread REAL, status TEXT, exit_day INT, exit_price REAL, exit_kind TEXT, net_pct REAL, net_krw INT, funding_pct REAL)")
            c.execute("INSERT INTO swap_positions VALUES(1,'FLUSH','KRW-FF',20000,20001,1.0,400000,1.0,5.0,0.003,'CLOSED',20003,1.1,'TIME',9.0,1,0)")
            c.commit(); c.close()
            self.assertIn("보유 3일", TB.from_hub(root, "swap", "1", "SELL")["verified_trade_basis"])

    def test_the_pill_has_no_dot_and_the_label_cannot_wrap(self):
        b = (JAVA / "IntegratedBoardUi.java").read_text("utf8")
        i = b.index("private View pill(")
        body = b[i:b.index("return p;", i)]
        self.assertNotIn("dot", body)
        self.assertIn("l.setSingleLine(true);", body)
        self.assertIn("new LinearLayout.LayoutParams(-2, -1);        // the label keeps its own width", body)


class RealTimes(unittest.TestCase):
    import real_times_v176 as RT

    def _bars(self, day):
        t0 = day * 86400
        # 288 five-minute bars: price 100 until bar 100, then a dip to 94 at bar 100 (the first bar through a 96 limit +/- 0.4 %)
        return [(t0 + 300 * i, 100.0, 100.5, 94.0 if i == 100 else 99.5, 100.0) for i in range(288)]

    def test_the_first_five_minute_bar_through_the_limit_is_the_buy_moment(self):
        RT = self.RT
        bars = self._bars(20000)
        self.assertEqual(RT.first_touch(bars, "LONG", 96.0, 20000), 20000 * 86400 + 300 * 100)
        self.assertIsNone(RT.first_touch(bars, "LONG", 90.0, 20000))                       # never traded 0.4 % through 90
        self.assertEqual(RT.first_touch(bars, "SHORT", 100.0, 20000), 20000 * 86400)         # a short: first bar whose high reached the limit + 0.4 %
        self.assertIsNone(RT.first_touch(bars, "LONG", 96.0, 19999))                       # other day: nothing

    def test_exact_exit_instants_and_the_real_hold(self):
        RT = self.RT
        self.assertEqual(RT.exit_time("TIME", 20002), 20003 * 86400)
        self.assertEqual(RT.exit_time("TIME_14D", 20002), 20003 * 86400)
        self.assertEqual(RT.exit_time("MA5", 20002), 20002 * 86400)
        self.assertIsNone(RT.exit_time("TRAIL", 20002))
        self.assertEqual(RT.hold_hours(20000 * 86400 + 36000, 20002 * 86400), 38.0)       # bought 10 h into the day, sold at the next-but-one open

    def test_the_hub_shows_the_recorded_instants_and_the_hold_in_hours(self):
        import sqlite3, os, trade_basis_hub_v174 as TB
        with tempfile.TemporaryDirectory() as root:
            os.makedirs(root + "/coin/swap")
            c = sqlite3.connect(root + "/coin/swap/swap_paper.sqlite3")
            c.execute("CREATE TABLE swap_positions(id INTEGER PRIMARY KEY, side TEXT, market TEXT, signal_day INT, entry_day INT, entry REAL, size INT, limit_price REAL, rsi REAL, spread REAL, status TEXT, exit_day INT, exit_price REAL, exit_kind TEXT, net_pct REAL, net_krw INT, funding_pct REAL, entry_at INT, exit_at INT)")
            c.execute("INSERT INTO swap_positions VALUES(1,'SHORT','KRW-SOMI',20000,20001,0.15,400000,0.15,96.0,0.003,'CLOSED',20003,0.139,'MA5',7.3,1,0,%d,%d)" % (20001 * 86400 + 36000, 20003 * 86400))
            c.commit(); c.close()
            t = TB.from_hub(root, "swap", "1", "SELL")["verified_trade_basis"]
            self.assertIn("보유 38.0시간", t)
            self.assertIn("체결 시각", TB.from_hub(root, "swap", "1", "BUY")["verified_trade_basis"])

    def test_the_hubs_use_the_recorded_instants_for_every_leg(self):
        import inspect
        self.assertIn('_iso_epoch(p["entry_at"]) if p.get("entry_at") else LG.day_iso(p["entry_day"])', inspect.getsource(SH))
        self.assertIn('_iso_epoch(p["exit_at"]) if p.get("exit_at") else _exit_iso(p)', inspect.getsource(SH))
        self.assertIn('_iso_epoch(p["entry_at"]) if p.get("entry_at") else LG.day_iso(p["entry_day"])', inspect.getsource(MH))


if __name__ == "__main__":
    unittest.main()
