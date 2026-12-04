#!/usr/bin/env python3
"""1.1.5 (#239): the short ledgers as hub records shaped like the coin ledger record."""
import json
import tempfile
import unittest
from pathlib import Path

import short_hub_v115 as H
import short_ledger_v120 as LG


def trade(tid, frame="5m", symbol="BTCUSDT", kind="reference"):
    return {"id": tid, "kind": kind, "symbol": symbol, "frame": frame, "ref_at": "2026-12-04T12:00:00+00:00", "filled_ms": 1796385900000, "hold_hours": 24}


class Hub(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.led = LG.Ledger(self.tmp.name, "reference", lambda e: (-7.5, 40.0))
        self.addCleanup(self.led.close)
        self.t = trade("reference:BTCUSDT:5m:a")
        for rule in ("LONG", "SHORT_SAME", "SHORT_FULL_MIRROR"):
            self.led.open_position(self.t, rule, 100.0)

    def test_open_positions_are_holdings_with_distinct_ids_and_signed_pnl(self):
        self.led.update_mark(self.t, "SHORT_SAME", 98.0)
        self.led.update_mark(self.t, "LONG", 98.0)
        rec = H.ledger_record(self.tmp.name, "reference")
        pos = {p["rule"]: p for p in rec["positions"]}
        self.assertEqual(set(pos), {"LONG", "SHORT_SAME", "SHORT_FULL_MIRROR"})
        self.assertEqual(len({p["position_uid"] for p in rec["positions"]}), 3)
        self.assertTrue(pos["SHORT_SAME"]["unrealized_pnl"] > 0 > pos["LONG"]["unrealized_pnl"])        # a short earns when the price falls
        self.assertIn("전매 기존(숏)", pos["SHORT_SAME"]["name"])
        self.assertEqual(pos["LONG"]["buy_score"], -7.5)
        self.assertEqual(rec["unrealized_pnl"], sum(p["unrealized_pnl"] for p in rec["positions"]))
        self.assertEqual(rec["performance_by_frame"]["5m"]["open_count"], 3)

    def test_entry_is_always_BUY_and_exit_always_SELL_for_the_existing_screens(self):
        self.led.record_sale(self.t, "SHORT_SAME", self.t["filled_ms"] + 60000, 1.0, 97.0, 3.0, 0.02, "TP", final=True)
        self.led.record_sale(self.t, "LONG", self.t["filled_ms"] + 60000, 1.0, 97.0, -3.0, 0.02, "STOP", final=True)
        rec = H.ledger_record(self.tmp.name, "reference")
        by = {(e["rule"], e["side"]) for e in rec["executions"]}
        self.assertEqual(by, {("LONG", "BUY"), ("LONG", "SELL"), ("SHORT_SAME", "BUY"), ("SHORT_SAME", "SELL"), ("SHORT_FULL_MIRROR", "BUY")})
        sells = [e for e in rec["executions"] if e["side"] == "SELL"]
        self.assertEqual(len(sells), 2)
        self.assertTrue(all("net_profit" in e and e["sell_score"] == -7.5 and e["buy_score"] == -7.5 for e in sells))
        real = {(e["rule"], e["side_real"]) for e in rec["executions"] if e["side"] == "BUY"}
        self.assertIn(("SHORT_SAME", "SELL"), real)                               # the real side of a short entry is a sell
        self.assertEqual(rec["performance_by_frame"]["5m"]["closed_count"], 2)
        self.assertEqual(rec["win_rate"], 50.0)

    def test_table_and_trade_details(self):
        self.led.record_sale(self.t, "SHORT_SAME", self.t["filled_ms"] + 60000, 1.0, 97.0, 3.0, 0.02, "TP", final=True)
        rec = H.ledger_record(self.tmp.name, "reference")
        cell = rec["rule_table"]["5m"]["SHORT_SAME"]
        self.assertEqual((cell["open"], cell["closed"], cell["wins"]), (0, 1, 1))
        self.assertGreater(cell["net_krw"], 0)
        self.assertEqual(rec["rule_table"]["5m"]["LONG"]["open"], 1)
        self.assertEqual(rec["rules"], list(LG.RULES))
        self.assertEqual(len(rec["rule_titles"]), 6)
        row = [t for t in rec["rule_trades"] if t["rule"] == "SHORT_SAME"][0]
        self.assertEqual((row["buy_price"], row["sell_price"], row["status"]), (100.0, 97.0, "CLOSED"))
        self.assertEqual((row["buy_score"], row["sell_score"], row["sell_reason"]), (-7.5, -7.5, "TP"))
        self.assertTrue(row["buy_at"] and row["sell_at"])

    def test_hub_tree_and_json(self):
        out = H.add_to_hub({}, self.tmp.name)
        self.assertIn("ledger", out["coin"]["sref"])
        self.assertIn("ledger", out["coin"]["sma"])
        self.assertEqual(out["coin"]["sma"]["ledger"]["positions"], [])
        json.dumps(out)                                                              # serialisable
        import android_runtime_v078 as rt
        rt._serialize_hub_v104(out, True)                                            # and survives the screen view caps

    def test_missing_or_broken_ledger_returns_an_empty_record_not_an_exception(self):
        with tempfile.TemporaryDirectory() as d:
            rec = H.ledger_record(d, "ma")
            self.assertEqual(rec["positions"], [])
            self.assertIn("load_diagnostic", rec)
            p = Path(d) / "coin" / "short_ma"
            p.mkdir(parents=True)
            (p / "short_paper.sqlite3").write_bytes(b"not a database" * 100)
            self.assertIn("load_diagnostic", H.ledger_record(d, "ma"))

    def test_reader_does_not_block_while_the_writer_is_busy(self):
        import sqlite3, time
        blocker = sqlite3.connect(str(self.led.path), isolation_level=None)
        blocker.execute("BEGIN IMMEDIATE")
        try:
            t0 = time.perf_counter()
            rec = H.ledger_record(self.tmp.name, "reference")
            self.assertLess(time.perf_counter() - t0, 0.5)
            self.assertEqual(len(rec["positions"]), 3)
        finally:
            blocker.execute("ROLLBACK")
            blocker.close()


class JavaWiring(unittest.TestCase):
    """The screens compile only in CI; these checks keep the wiring from being lost."""
    JAVA = Path(__file__).resolve().parents[1] / "app/src/main/java/com/artitrade/mobile"

    def src(self, name):
        return (self.JAVA / name).read_text("utf8")

    def test_two_new_tabs_right_of_their_originals(self):
        s = self.src("UnifiedVisualActivity.java")
        self.assertIn('{"general","기준봉"},{"sref","기준봉(S)"},{"ma","MA"},{"sma","MA(S)"},{"trend","마켓트렌드"}', s)
        self.assertIn('new String[]{"general","sref","ma","sma","trend"}', s)

    def test_ledger_is_read_from_the_hub_and_never_from_the_general_coin_record(self):
        s = self.src("UnifiedVisualActivity.java")
        self.assertIn('if("coin".equals(m)&&isShortStrategy(s)){', s)
        self.assertIn('if("coin".equals(m)&&isShortStrategy(s))return new JSONObject();', s)       # no research of the general strategy under the short tab

    def test_rule_table_has_six_columns_in_the_owner_order_and_a_detail_list(self):
        s = self.src("UnifiedVisualActivity.java")
        self.assertIn('{"LONG","SHORT_SAME","SHORT_MIRROR","LONG_FULL","SHORT_FULL","SHORT_FULL_MIRROR"}', s)
        self.assertIn('{"전매(롱)","전매 기존(숏)","전매 거울(숏)","분할(롱)","분할 기존(숏)","분할 거울(숏)"}', s)
        self.assertIn("renderShortRuleDetails", s)
        self.assertIn("시장점수", s[s.index("renderShortRuleDetails(JSONObject l)"):])

    def test_virtual_positions_have_no_force_sell_button_and_show_usdt_prices(self):
        s = self.src("UnifiedVisualActivity.java")
        self.assertIn("if(withActions&&!virtualShort){", s)
        self.assertIn('usdt(entry)+" USDT"', s)

    def test_hub_hook_is_in_the_runtime(self):
        rt = (Path(__file__).resolve().parents[1] / "app/src/main/python/android_runtime_v078.py").read_text("utf8")
        self.assertIn("short_hub_v115", rt)


if __name__ == "__main__":
    unittest.main()
