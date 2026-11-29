"""0.8.6 (#206): after a stage is sold, the stop that follows (entry +1 % before stage 2, first-target floor after stage 2) is replayed along the exchange record.

Owner 2026-11-30 (KRW-DKA 5m): stage 1 sold at 08:59, the market traded at 3.66 (<= entry 3.63 +1 %) at 09:00:46, the repaired ledger still sold the remainder at 3.55 at 09:20."""
from __future__ import annotations

import datetime as dt
import unittest
from decimal import Decimal

import blind_stage_fix_v0850 as bf
import coin_ledger_repair_v0840 as repair
import coin_target_recovery_v0830 as ct
import test_v0830_coin_target_recovery as base
import test_v0840_coin_ledger_repair as t0840
import test_v0850_blind_stage_fix as t0850
from test_v0830_coin_target_recovery import Exchange, trade, KST, NOW_MS


class Replay(t0840.Closed):
    def trades(self, *extra):
        return [trade(9, 35, 0, 116, 5, 1), trade(9, 41, 10, 118, 2000, 2), *extra]

    def test_the_stop_after_the_first_stage_is_replayed_at_the_exchange_trade_and_stage_two_is_dropped(self):
        ex = Exchange(self.trades(trade(9, 43, 0, 116, 10, 3), trade(9, 55, 30, 120, 5000, 4)))       # 116 <= entry 115 x 1.01 = 116.15 at 09:43; 120 later is NOT a stage-2 fill
        self.assertEqual(self.go(ex)["repaired"], 1)
        rows = self.rows()
        self.assertEqual([r["side"] for r in rows], ["BUY", "SELL", "SELL"])
        self.assertTrue(rows[1]["reason"].startswith("MA_V1118_UP_FIRST"))
        self.assertEqual(rows[2]["reason"], "MA_V065_UP_AFTER_FIRST_ENTRY_PLUS_1")
        self.assertEqual(dt.datetime.fromisoformat(rows[2]["at"]).strftime("%H:%M:%S"), "09:43:00")
        self.assertEqual(Decimal(str(rows[2]["price"])), Decimal("116"))
        self.assertEqual(sum(Decimal(str(r["qty"])) for r in rows[1:]), Decimal(str(self.qty0)))
        self.assertEqual(self.last_cash_after(), self.wallet_now()["cash"])
        self.assertFalse([r for r in rows if r["reason"].startswith("MA_V1118_UP_SECOND")])

    def test_a_breach_just_before_the_recorded_exit_is_not_replaced(self):
        ex = Exchange(self.trades(trade(10, 59, 30, 116, 10, 3)))                                    # the live app is as fast as this: the recorded exit stays
        self.go(ex)
        rows = self.rows()
        self.assertEqual(rows[-1]["reason"], "MA_NL1120_LOOKBACK_LOW_CLOSE_STOP")
        self.assertEqual(dt.datetime.fromisoformat(rows[-1]["at"]).strftime("%H:%M"), "11:00")

    def test_a_position_older_than_seven_days_uses_the_one_minute_candle_low(self):
        ex = Exchange(self.trades(trade(9, 50, 20, 116, 10, 3)))
        later = NOW_MS + 9 * 86400 * 1000
        self.go(ex, later)
        rows = self.rows()
        self.assertEqual(rows[-1]["reason"], "MA_V065_UP_AFTER_FIRST_ENTRY_PLUS_1")
        self.assertEqual(dt.datetime.fromisoformat(rows[-1]["at"]).strftime("%H:%M:%S"), "09:51:00")   # the END of the minute whose low is the breach
        self.assertEqual(self.last_cash_after(), self.wallet_now()["cash"])

    def test_a_stage_the_app_recorded_itself_is_followed_by_the_apps_own_exit_which_is_trusted(self):
        class Always:
            def breach(self, symbol, since_ms, until_ms, threshold):
                return {"at_ms": since_ms + 1000, "price": Decimal("1"), "evidence": "PUBLIC_TRADE_RECORDS"}
        none = bf.stop_replay(Always(), "KRW-X", Decimal("100"), Decimal("103"), [(1, 1_000_000, True)], 9_000_000)
        self.assertIsNone(none["exit"])                                                             # stage 1 recorded by the app: no replay
        new = bf.stop_replay(Always(), "KRW-X", Decimal("100"), Decimal("103"), [(1, 1_000_000, False)], 9_000_000)
        self.assertEqual(new["exit"]["kind"], "FIRST")                                              # stage 1 inserted by the repair: replay
        floor = bf.stop_replay(Always(), "KRW-X", Decimal("100"), Decimal("103"), [(1, 1_000_000, True), (2, 2_000_000, False)], 9_000_000)
        self.assertEqual(floor["exit"]["kind"], "SECOND")                                           # stage 2 inserted by the repair: the floor is replayed
        self.assertIsNone(bf.stop_replay(Always(), "KRW-X", Decimal("100"), Decimal("103"), [(1, 1_000_000, True), (2, 2_000_000, True)], 9_000_000)["exit"])

    def test_a_manual_exit_of_the_user_is_never_rewritten(self):
        with self.wallet.connect() as c:
            c.execute("UPDATE executions SET reason='사용자 가상 강제매도 100.0%' WHERE position_id=? AND side='SELL'", (self.pid,))
        res = self.go(Exchange(self.rally()))
        self.assertEqual(res["repaired"], 0)
        self.assertEqual(res["skipped_other"], 1)
        self.assertEqual(len(self.rows()), 2)

    def test_a_pile_of_micro_fills_is_never_rewritten(self):
        import blind_stage_fix_v0850 as bf2
        sells = [{"reason": "MA_V1118_UP_FIRST_30PCT"}] * 21 + [{"reason": "MA_NL1120_LOOKBACK_LOW_CLOSE_STOP"}]
        self.assertEqual(bf2.untouchable(sells, repair.STAGE_REASONS), "FRAGMENTED_STAGE_RECORD_NOT_REWRITTEN")

    def test_no_breach_keeps_the_old_behaviour(self):
        self.go(Exchange(self.trades(trade(9, 55, 30, 120, 5000, 3))))
        rows = self.rows()
        self.assertEqual([r["reason"][:20] for r in rows[1:3]], ["MA_V1118_UP_FIRST_30", "MA_V1118_UP_SECOND_3"])


class BreachFake(t0850.Fake):
    def __init__(self, times, breaches, stock=False):
        super().__init__(times, stock)
        self.breaches = breaches                                                                    # list of (datetime, price)

    def breach(self, symbol, since_ms, until_ms, threshold):
        for at, price in self.breaches:
            ms = int(at.timestamp() * 1000)
            if since_ms < ms <= until_ms and Decimal(str(price)) <= threshold:
                return {"at_ms": ms, "price": Decimal(str(price)), "evidence": "FAKE"}
        return None


class Reference(t0850.CoinRefFixture):
    def test_coin_reference_stop_after_first_replayed(self):
        self.close_by_stop()
        ev = BreachFake({str(self.t1): t0850.T1, str(self.t2): t0850.T2}, [(dt.datetime(2026, 11, 18, 9, 45, 0, tzinfo=KST), 1005)])
        self.assertEqual(bf.run_closed(self.adapter, ev, t0850.NOW_MS)["repaired"], 1)
        rows = self.rows()
        self.assertEqual([r["reason"] for r in rows[1:]], ["NL1118_TP1", "NL1118_AFTER_FIRST_PLUS_1_STOP"])
        self.assertEqual(Decimal(str(rows[2]["price"])), Decimal("1005"))
        self.assertEqual(sum(Decimal(str(r["qty"])) for r in rows[1:]), Decimal("100"))
        self.assertEqual(self.last_cash_after(), self.wallet()["cash"])

    def test_floor_after_second_replayed(self):
        self.close_by_stop()
        ev = BreachFake({str(self.t1): t0850.T1, str(self.t2): t0850.T2}, [(dt.datetime(2026, 11, 18, 10, 20, 0, tzinfo=KST), self.t1)])
        self.assertEqual(bf.run_closed(self.adapter, ev, t0850.NOW_MS)["repaired"], 1)
        rows = self.rows()
        self.assertEqual([r["reason"] for r in rows[1:]], ["NL1118_TP1", "NL1118_TP2", "NL1118_AFTER_SECOND_FIRST_FLOOR"])
        self.assertEqual(Decimal(str(rows[3]["price"])), self.t1)

    def test_engines_with_another_rule_are_not_replayed(self):
        self.assertIsNone(bf.StockMA.after_first_reason)
        self.assertEqual(bf.CoinReference.after_first_reason, "NL1118_AFTER_FIRST_PLUS_1_STOP")
        self.assertEqual(bf.Trend.after_first_reason, "NL1118_AFTER_FIRST_PLUS_1_STOP")


class Evidence(unittest.TestCase):
    def test_breach_without_any_trade_below_the_threshold_returns_none(self):
        ex = Exchange([trade(9, 41, 10, 118, 2000, 1), trade(9, 50, 0, 119, 10, 2)])
        ev = bf.CoinEvidence(ex.candles, ex.ticks, NOW_MS)
        t = int(dt.datetime(2026, 11, 18, 9, 41, 10, tzinfo=KST).timestamp() * 1000)
        self.assertIsNone(ev.breach("KRW-X", t, t + 3600 * 1000, Decimal("116.15")))

    def test_unreadable_trade_records_never_prove_a_breach(self):
        ex = Exchange([trade(9, 41, 10, 118, 2000, 1), trade(9, 43, 0, 116, 10, 2)])
        ex.fail_ticks = True
        ev = bf.CoinEvidence(ex.candles, ex.ticks, NOW_MS)
        t = int(dt.datetime(2026, 11, 18, 9, 41, 10, tzinfo=KST).timestamp() * 1000)
        try:
            self.assertIsNone(ev.breach("KRW-X", t, t + 3600 * 1000, Decimal("116.15")))
        except RuntimeError:
            pass                                                                                    # the pass catches it: nothing is changed


if __name__ == "__main__":
    unittest.main()
