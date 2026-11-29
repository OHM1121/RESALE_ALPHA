"""0.8.4: a CLOSED coin MA position whose take-profit stages were missed while the app was blind is rebuilt from real public trade records (wallet, executions, cash chain)."""
from __future__ import annotations

import datetime as dt
import json
import unittest
from decimal import Decimal

import coin_ledger_repair_v0840 as repair
import coin_target_recovery_v0830 as ct
import test_v0830_coin_target_recovery as base
from test_v0830_coin_target_recovery import Exchange, trade, KST, NOW_MS, SYMBOL

STOP_AT = dt.datetime(2026, 11, 18, 11, 0, 0, tzinfo=KST)


class Closed(base.Fixture):
    def setUp(self):
        super().setUp()
        with self.wallet.connect() as c:
            c.execute("BEGIN IMMEDIATE")
            p = c.execute("SELECT p.*,s.kind,s.state_json FROM positions p JOIN ma_v067_positions s ON s.position_id=p.id WHERE p.id=?", (self.pid,)).fetchone()
            self.assertTrue(self.wallet._sell(c, p, Decimal(str(p["qty"])), Decimal("100"), STOP_AT.isoformat(), "MA_NL1120_LOOKBACK_LOW_CLOSE_STOP", event_key="TEST:STOP"))
        with self.wallet.connect() as c:
            self.wallet_before = dict(c.execute("SELECT * FROM wallets WHERE tf='5m'").fetchone())
            self.sell_before = [dict(r) for r in c.execute("SELECT * FROM executions WHERE position_id=? AND side='SELL'", (self.pid,))]

    def observe(self, seen, bid):
        with self.wallet.connect() as c:
            c.execute("INSERT INTO coin_trade_price_path(position_id,bucket_epoch,source,seen_at,last_price,low_price,high_price,samples,stage) VALUES(?,?,?,?,?,?,?,?,?)",
                      (self.pid, 1, "BOOK_BID", seen.isoformat(), str(bid), str(bid), str(bid), 1, "OPEN"))

    def go(self, ex, now_ms=NOW_MS):
        return repair.run_once(self.wallet, ct, ex.candles, ex.ticks, now_ms)

    def rows(self):
        with self.wallet.connect() as c:
            return [dict(r) for r in c.execute("SELECT * FROM executions WHERE position_id=? ORDER BY at,id", (self.pid,))]

    def wallet_now(self):
        with self.wallet.connect() as c:
            return dict(c.execute("SELECT * FROM wallets WHERE tf='5m'").fetchone())

    def last_cash_after(self):
        with self.wallet.connect() as c:
            return c.execute("SELECT cash_after FROM executions WHERE tf='5m' ORDER BY at DESC,id DESC LIMIT 1").fetchone()[0]


class Repair(Closed):
    def test_stages_are_inserted_and_the_remainder_is_rejudged_at_the_first_observed_price(self):
        self.observe(dt.datetime(2026, 11, 18, 10, 10, 0, tzinfo=KST), 110)                              # the app sees prices again, below the first target
        res = self.go(Exchange(self.rally()))
        self.assertEqual(res["repaired"], 1)
        rows = self.rows()
        self.assertEqual([r["side"] for r in rows], ["BUY", "SELL", "SELL", "SELL"])
        self.assertEqual([dt.datetime.fromisoformat(r["at"]).strftime("%H:%M:%S") for r in rows[1:]], ["09:41:10", "09:55:30", "09:58:00"])      # 0.8.6: the exchange record itself shows the floor breach (trade at 112 at 09:58:00) before the app saw prices again at 10:10
        self.assertTrue(rows[1]["reason"].startswith("MA_V1118_UP_FIRST"))
        self.assertTrue(rows[2]["reason"].startswith("MA_V1118_UP_SECOND"))
        self.assertEqual(rows[3]["reason"], "MA_V065_UP_AFTER_SECOND_FIRST_TARGET_FLOOR")
        self.assertEqual(Decimal(str(rows[3]["price"])), Decimal("112"))
        self.assertEqual(sum(Decimal(str(r["qty"])) for r in rows[1:]), Decimal(str(self.qty0)))           # exactly the position's quantity is sold
        self.assertEqual(self.last_cash_after(), self.wallet_now()["cash"])                               # wallet cash == cash_after of the latest execution
        # realized difference equals the sum of the changes of this position's sale P&L
        d = self.wallet_now()["realized"] - self.wallet_before["realized"]
        self.assertEqual(d, sum(int(r["net_pnl"]) for r in rows[1:]) - sum(int(r["net_pnl"]) for r in self.sell_before))
        self.assertGreater(d, 0)

    def test_without_a_price_record_the_recorded_exit_stays_in_time_and_price_with_the_reduced_quantity(self):
        self.go(Exchange(self.rally()[:-1]))                                  # no later trade below the floor in the exchange record either
        rows = self.rows()
        self.assertEqual(dt.datetime.fromisoformat(rows[-1]["at"]).strftime("%H:%M"), "11:00")
        self.assertEqual(Decimal(str(rows[-1]["price"])), Decimal("100"))
        self.assertEqual(rows[-1]["reason"], "MA_NL1120_LOOKBACK_LOW_CLOSE_STOP")
        self.assertLess(Decimal(str(rows[-1]["qty"])), Decimal(str(self.sell_before[0]["qty"])))
        self.assertEqual(self.last_cash_after(), self.wallet_now()["cash"])

    def test_totals_follow_the_native_formulas_exactly(self):
        self.go(Exchange(self.rally()))
        from d_upbit import dec, krw_fee, money
        entry, qty0, entry_fee = Decimal(str(self.entry)), Decimal(str(self.qty0)), None
        with self.wallet.connect() as c:
            entry_fee = c.execute("SELECT entry_fee FROM positions WHERE id=?", (self.pid,)).fetchone()[0]
        sold, pnl_sum, cash_sum = Decimal(0), 0, 0
        for r in self.rows()[1:]:
            q, px = Decimal(str(r["qty"])), Decimal(str(r["price"]))
            gross = q * px
            fee = krw_fee(gross)
            buy_cost = money(dec(entry_fee) * (sold + q) / qty0) - money(dec(entry_fee) * sold / qty0)
            self.assertEqual(int(r["fees"]), fee)
            self.assertEqual(int(r["net_pnl"]), money(gross - q * entry - fee - buy_cost))
            sold += q
            pnl_sum += int(r["net_pnl"])
            cash_sum += money(gross - fee)
        self.assertEqual(self.wallet_now()["realized"] - self.wallet_before["realized"],
                         pnl_sum - sum(int(r["net_pnl"]) for r in self.sell_before))

    def test_backup_witness_issue_and_marker_are_written_and_a_second_run_does_nothing(self):
        ex = Exchange(self.rally())
        self.go(ex)
        with self.wallet.connect() as c:
            log = c.execute("SELECT before_json,after_json FROM repair_log_v0840 WHERE position_id=?", (self.pid,)).fetchone()
            issue = c.execute("SELECT code FROM issues WHERE code='COIN_LEDGER_REPAIRED_V0840'").fetchone()
            state = json.loads(c.execute("SELECT state_json FROM ma_v067_positions WHERE position_id=?", (self.pid,)).fetchone()["state_json"])
        self.assertIsNotNone(log)
        self.assertEqual(len(json.loads(log["before_json"])["sells"]), 1)                                 # the rollback witness holds the original sale
        self.assertIsNotNone(issue)
        self.assertEqual(state["repair_v0840"]["evidence"], "PUBLIC_TRADE_RECORDS")
        import repair_backup_v0850 as rb
        self.assertTrue(list(rb.backup_dir(self.wallet.path).glob("pre_v0840_repair_*.bak")))
        self.assertFalse(list(self.wallet.path.parent.glob("*.sqlite3.bak")) + [f for f in self.wallet.path.parent.glob("pre_v08*")])      # nothing is created inside the ledger folder
        before = self.rows()
        self.assertEqual(self.go(ex)["repaired"], 0)
        self.assertEqual(self.rows(), before)

    def test_no_trade_at_the_target_changes_nothing(self):
        low = [trade(9, 35, 0, 116, 5, 1), trade(9, 41, 10, 117.2, 2000, 2)]
        self.assertEqual(self.go(Exchange(low))["repaired"], 0)
        self.assertEqual(len(self.rows()), 2)

    def test_a_position_older_than_seven_days_is_rebuilt_from_candles_strictly_above_the_target(self):
        res = self.go(Exchange(self.rally()), NOW_MS + 9 * 86400 * 1000)
        self.assertEqual(res["repaired"], 1)
        rows = self.rows()
        self.assertEqual([r["reason"][:18] for r in rows[1:3]], ["MA_V1118_UP_FIRST_", "MA_V1118_UP_SECOND"])
        self.assertEqual([dt.datetime.fromisoformat(r["at"]).strftime("%H:%M") for r in rows[1:3]], ["09:42", "09:56"])      # the END of the first minute whose high is above the target

    def test_an_inconsistent_cash_chain_does_not_block_the_repair_and_the_wallet_gets_the_exact_delta(self):
        with self.wallet.connect() as c:
            c.execute("UPDATE wallets SET cash=cash+7 WHERE tf='5m'")              # e.g. a seed change that never wrote an execution
        before = self.wallet_now()
        self.assertEqual(self.go(Exchange(self.rally()))["repaired"], 1)
        after = self.wallet_now()
        from d_upbit import dec, money
        flows = lambda rows: sum(money(dec(r["qty"]) * dec(r["price"]) - dec(r["fees"])) for r in rows)
        self.assertEqual(after["cash"] - before["cash"], flows(self.rows()[1:]) - flows(self.sell_before))
        self.assertGreater(after["cash"], before["cash"])
        with self.wallet.connect() as c:
            note = json.loads(c.execute("SELECT state_json FROM ma_v067_positions WHERE position_id=?", (self.pid,)).fetchone()["state_json"])["repair_v0840"]
        self.assertFalse(note["chain_consistent_before"])

    def test_every_pass_leaves_a_visible_summary_row(self):
        self.go(Exchange(self.rally()))
        with self.wallet.connect() as c:
            self.assertIsNotNone(c.execute("SELECT 1 FROM issues WHERE code='COIN_LEDGER_REPAIR_PASS_V0840'").fetchone())

    def test_an_open_position_is_left_to_the_live_recovery(self):
        # a second position that is still open must not be touched by the repair pass
        with self.wallet.connect() as c:
            c.execute("UPDATE positions SET status='OPEN' WHERE id=?", (self.pid,))
        self.assertEqual(self.go(Exchange(self.rally()))["repaired"], 0)

    def test_runtime_wiring(self):
        from pathlib import Path
        base_dir = Path(__file__).resolve().parents[1] / "app/src/main/python"
        self.assertIn("coin_ledger_repair_v0840", (base_dir / "android_runtime_v078.py").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
