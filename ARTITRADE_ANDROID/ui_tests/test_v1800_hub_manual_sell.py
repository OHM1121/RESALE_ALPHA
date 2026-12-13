"""1.8.0: user-confirmed PAPER sale (강제매도) of a 스와핑 / 마켓패닉 holding."""
import pathlib, tempfile, unittest

import swap_engine_v133 as SE
import swap_ledger_v133 as SL
import market_panic_engine_v159 as PE
import market_panic_ledger_v159 as PL
import hub_manual_sell_v179 as HM

JAVA = pathlib.Path(__file__).resolve().parent.parent / "app" / "src" / "main" / "java" / "com" / "artitrade" / "mobile"


def _swap_with_position(root, side="LONG", entry=100.0, size=400000):
    led = SL.Ledger(root)
    state = SE.new_state()
    book = SE.Book(state=state["book"])
    pos = {"id": 5, "market": "KRW-NEAR", "side": side, "entry": entry, "entry_day": 20000, "signal_day": 19999, "limit": entry, "rsi": 4.0, "spread": 0.3, "size": float(size), "last_seen_day": 20000, "last_close": entry}
    book.cash -= size; book.invested += size; book.open.append(pos)
    state["book"] = book.to_dict()
    led.apply(state, [{"type": "ORDER", "id": 5, "side": side, "market": "KRW-NEAR", "signal_day": 19999, "valid_day": 20000, "limit": entry, "rsi": 4.0},
                      {"type": "ENTRY", "id": 5, "side": side, "market": "KRW-NEAR", "day": 20000, "price": entry, "size": size, "limit": entry, "rsi": 4.0}])
    return led


class Swap(unittest.TestCase):
    def test_a_long_is_sold_at_the_real_bid_with_market_slippage_and_booked_as_manual(self):
        with tempfile.TemporaryDirectory() as root:
            led = _swap_with_position(root)
            r = HM.sell_swap(root, 5, None, bid_of=lambda m: 110.0, now=20002 * 86400 + 5000)
            self.assertEqual(r["kind"], "MANUAL")
            self.assertAlmostEqual(r["price"], 110.0 * (1 - SE.FILL_SLIP))
            self.assertGreater(r["pnl"], 0)
            st = led.load_state()
            self.assertEqual(st["book"]["open"], [])
            self.assertAlmostEqual(st["book"]["invested"], 0.0, places=3)
            row = led._connect().execute("SELECT status, exit_kind, exit_at, net_krw FROM swap_positions WHERE id=5").fetchone()
            self.assertEqual((row["status"], row["exit_kind"], row["exit_at"]), ("CLOSED", "MANUAL", 20002 * 86400 + 5000))
            with self.assertRaises(ValueError):                                   # a second confirmation finds nothing to sell
                HM.sell_swap(root, 5, None, bid_of=lambda m: 110.0)

    def test_a_short_is_bought_back_at_the_real_perp_price(self):
        with tempfile.TemporaryDirectory() as root:
            _swap_with_position(root, side="SHORT", entry=100.0)
            r = HM.sell_swap(root, 5, None, short_last=lambda m: 90.0)
            self.assertGreater(r["pnl"], 0)                                      # the price fell: the short gains
            with self.assertRaises(ValueError):
                _swap_with_position(root + "/x", side="SHORT")
                HM.sell_swap(root + "/x", 5, None, short_last=lambda m: None)    # no fresh price: no sale

    def test_a_missing_or_stale_book_is_never_replaced_by_a_guess(self):
        with self.assertRaises(Exception):
            HM.upbit_bid("KRW-NEAR", get=lambda url: [{"market": "KRW-NEAR", "timestamp": 1000, "orderbook_units": [{"bid_price": 1}]}])


class Panic(unittest.TestCase):
    def test_a_panic_holding_is_sold_whole_and_booked_as_manual(self):
        with tempfile.TemporaryDirectory() as root:
            led = PL.Ledger(root)
            state = PE.new_state() if hasattr(PE, "new_state") else None
            if state is None:
                self.skipTest("no new_state")
            pos = {"id": 3, "sleeve": "PANIC", "market": "KRW-NEAR", "entry_day": 20000, "entry": 100.0, "qty": 4000.0, "cost": 400000.0, "peak": None, "days": 0}
            state["open"].append(pos)
            led.apply(state, [{"type": "ORDER", "id": 3, "side": "PANIC", "market": "KRW-NEAR", "signal_day": 19999, "valid_day": 20000, "limit": 100.0, "rsi": -0.2},
                              {"type": "ENTRY", "id": 3, "side": "PANIC", "market": "KRW-NEAR", "day": 20000, "price": 100.0, "size": 400000, "limit": 100.0, "rsi": -0.2}])
            r = HM.sell_panic(root, 3, None, bid_of=lambda m: 120.0, now=20003 * 86400)
            self.assertEqual(r["kind"], "MANUAL")
            self.assertGreater(r["pnl"], 0)
            self.assertEqual(led.load_state()["open"], [])


class Wiring(unittest.TestCase):
    def test_the_button_and_the_service_path_know_swap_and_panic(self):
        a = (JAVA / "UnifiedVisualActivity.java").read_text("utf8")
        self.assertIn('(!virtualShort||"swap".equals(sourceStrategy)||"panic".equals(sourceStrategy))', a)
        self.assertIn('final boolean wholeOnly="swap".equals(owner)||"panic".equals(owner);', a)
        py = (JAVA.parents[3] / "python" / "android_manual_paper_sell_v085.py").read_text("utf8")
        self.assertIn("'close','swap','panic'", py)
        self.assertIn("hub_manual_sell_v179", py)


if __name__ == "__main__":
    unittest.main()


class MaWait(unittest.TestCase):
    def test_the_empty_ma_list_says_why_in_numbers(self):
        import os, sqlite3, ma_wait_status_v180 as M
        with tempfile.TemporaryDirectory() as root:
            c = sqlite3.connect(root + "/execution_decisions_v074.sqlite3")
            c.execute("CREATE TABLE decisions(event_key TEXT, at REAL, market TEXT, strategy TEXT, frame TEXT, symbol TEXT, mode TEXT, rsi20_live REAL, reason TEXT, payload TEXT)")
            for i, r in enumerate(("MA_V158_GATE_COIN_RANGE", "MA_V158_GATE_COIN_RANGE", "UP_RULE_NO_MATCH", "MA_PREWATCH_SMA_HISTORY_REQUIRED")):
                c.execute("INSERT INTO decisions VALUES(?,?,?,?,?,?,?,?,?,?)", ("k%d" % i, 10000.0 + i, "coin", "ma", "30m", "KRW-A", "NOT_ORDERED", None, r, "{}"))
            c.execute("INSERT INTO decisions VALUES('old',1.0,'coin','ma','30m','KRW-B','NOT_ORDERED',NULL,'UP_RULE_X','{}')")        # older than one hour: not counted
            c.commit(); c.close()

            class G:
                @staticmethod
                def btc_context(now):
                    return (-0.256, 0.0217, "")
            t = M.summary(root, now=10100.0, gate=G)["text"]
            self.assertIn("BTC 50일선 대비 -25.6%", t); self.assertIn("BTC 24시간 +2.2%", t)
            self.assertIn("코인 24시간 변동폭 부족 2건", t); self.assertIn("MA 매수 신호 조건 불충족 1건", t); self.assertIn("봉 이력 부족", t)

            class Bad:
                @staticmethod
                def btc_context(now):
                    return (None, None, "GATE_DATA_BTC_MISSING")
            self.assertIn("BTC 게이트 자료 확인 불가", M.summary(root, now=10100.0, gate=Bad)["text"])

    def test_the_screen_shows_it_under_the_empty_ma_lists(self):
        a = (JAVA / "UnifiedVisualActivity.java").read_text("utf8")
        self.assertIn('optJSONObject("wait_status")', a)
        self.assertIn('"coin".equals(market)&&"ma".equals(strategy)&&("pending".equals(kind)||"positions".equals(kind))', a)
