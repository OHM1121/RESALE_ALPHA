"""0.3.43 뉴스매매 v2 (GEM schema_version 2): loader, hard breakeven, position updates, scenario exits, market guard. Synthetic values only.
Run: python test_v0343_news_v2.py"""
import datetime as dt
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "app" / "src" / "main" / "python"))
import news_directive_loader as L  # noqa: E402
import news_execution_bridge as B  # noqa: E402
import news_risk_guard as G  # noqa: E402
import news_runner_v0333 as R  # noqa: E402
import news_scenarios_v2 as S  # noqa: E402

KST = dt.timezone(dt.timedelta(hours=9))
CLEAN = {"halted": False, "administrative": False, "warning": "", "etf": False}
CODE = "005930"


def at(h, m, s=0, day=18):
    return dt.datetime(2026, 12, day, h, m, s, tzinfo=KST)


def order(code=CODE, **kw):
    o = {"code": code, "name": code, "track": "WEEKLY", "side": "BUY", "limit_price": 70000, "qty": 10, "stop_loss_price": 66000, "prev_close": 69000,
         "chart_levels": {"tp1_price": 75000}, "scenarios": {}, "reason": "테스트 근거"}
    o.update(kw)
    return o


def doc(orders=(), updates=(), seq=30, day=18, tier="MIXED", decision="TRADE", **kw):
    body = {"schema_version": 2, "date": f"2026-12-{day:02d}", "tier": tier, "decision": decision, "orders": list(orders), "position_updates": list(updates)}
    body.update(kw)
    return L.validate(body, f"202612{day:02d}_{seq:03d}_FROM-GEM_TO-AG_PENDING_주간_뉴스매매_지시서.json")


def upd(action, code=CODE, **kw):
    return {"code": code, "name": code, "action": action, "reason": "갱신 근거", **kw}


class Loader(unittest.TestCase):
    def test_schema_1_keeps_its_hash(self):
        body = {"date": "2026-12-18", "tier": "DAILY", "decision": "TRADE", "orders": [{"code": CODE, "limit_price": 70000, "qty": 10, "stop_loss_pct": 2.0, "prev_close": 69000}]}
        r = L.validate(body, "20261218_021_FROM-GEM_TO-AG_PENDING_데일리_뉴스매매_지시서.json")
        self.assertEqual(r.status, L.NEW, r.errors)
        self.assertEqual(r.directive.content_hash, "18920bd314a3d3794a2c9cca1b20153224ee9e7297298c76c69fdf2a47ebebdb")     # computed with the 0.3.42 loader

    def test_mixed_tier_takes_the_track_of_each_order(self):
        r = doc([order(track="WEEKLY"), order("000660", track="DAILY")])
        self.assertEqual(r.status, L.NEW, r.errors)
        self.assertEqual([o.tier for o in r.directive.orders], ["WEEKLY", "DAILY"])
        self.assertEqual((r.directive.orders[0].tp1_price, r.directive.schema), (75000, 2))

    def test_mixed_without_track_is_refused(self):
        o = order()
        del o["track"]
        self.assertEqual(doc([o]).status, L.INVALID)

    def test_updates_without_orders_are_a_valid_directive(self):
        r = doc(updates=[upd("HOLD")])
        self.assertEqual(r.status, L.NEW, r.errors)
        self.assertFalse(r.tradable)
        self.assertEqual(r.directive.position_updates[0]["action"], "HOLD")

    def test_one_broken_update_does_not_block_the_others(self):
        r = doc(updates=[upd("SELL_EVERYTHING"), upd("ADJUST_TARGETS", stop_loss_price=-1), upd("HOLD", "000660")])
        self.assertEqual(r.status, L.NEW, r.errors)
        self.assertEqual([bool(u["error"]) for u in r.directive.position_updates], [True, True, False])

    def test_the_hard_breakeven_cannot_be_switched_off(self):
        r = doc([order(scenarios={"hard_breakeven_after_tp1": False, "trailing_pct": 4})])
        self.assertEqual(r.status, L.NEW, r.errors)
        self.assertNotIn("hard_breakeven_after_tp1", r.directive.orders[0].scenarios)
        self.assertTrue(any("cannot be switched off" in w for w in r.warnings), r.warnings)

    def test_unknown_schema_is_refused(self):
        self.assertEqual(L.validate({"schema_version": 3, "tier": "DAILY", "decision": "NO_TRADE", "date": "2026-12-18"}, "x.json").status, L.INVALID)


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.br = B.NewsBridge(self.root)

    def tearDown(self):
        try:
            self.br.close()
        except Exception:
            pass
        self.tmp.cleanup()

    def buy(self, o=None, day=18, price=70000):
        o = o or order()
        out = self.br.enqueue(doc([o], day=day), at(8, 30, day=day))
        self.assertEqual(out[0]["status"], "QUEUED", out)
        quote = {"ask1": price, "ask1_qty": None, "prev_close": 69000, "stamp": at(10, 0, day=day), "trading_value": 10**12}
        self.br.process_queue(at(10, 0, day=day), {o["code"]: quote}, {o["code"]: CLEAN})
        return next(p for p in self.br.positions.values() if p["code"] == o["code"])

    def tick(self, price, h=10, m=5, s=0, day=18, code=CODE):
        return self.br.on_tick(code, price, at(h, m, s, day=day))

    def sells(self):
        return [(e["reason"], e["qty"], e["price"]) for e in B.ledger_record(self.root)["executions"] if e["side"] == "SELL"]

    def updates(self):
        return [(u["code"], u["action"], u["result"]) for u in reversed(B.ledger_record(self.root)["position_updates"])]


class HardBreakeven(Base):
    def test_first_target_then_back_to_the_entry_sells_everything(self):
        p = self.buy()
        self.tick(75000)
        self.assertEqual((p["tp1_reached"], p["qty_open"]), (1, 5))
        self.tick(70000, m=40)
        self.assertEqual(self.sells()[-1], (B.EXIT_BREAKEVEN, 5, 70000))
        self.assertEqual(len(self.br.positions), 0)

    def test_it_ranks_above_the_stop_and_the_flash_drop(self):
        self.buy()
        self.tick(75000)
        self.tick(60000, m=5, s=30)                                   # under the stop and a 20 % drop inside 60 s
        self.assertEqual(self.sells()[-1][0], B.EXIT_BREAKEVEN)

    def test_one_share_keeps_the_share_but_is_protected(self):
        p = self.buy(order(qty=1))
        self.tick(75000)
        self.assertEqual((p["qty_open"], p["tp1_reached"], self.sells()), (1, 1, []))
        self.tick(69900, m=40)
        self.assertEqual(self.sells(), [(B.EXIT_BREAKEVEN, 1, 69900)])

    def test_the_flag_survives_a_restart(self):
        self.buy(order(qty=1))
        self.tick(75000)
        self.br.close()
        self.br = B.NewsBridge(self.root)
        self.tick(70000, m=40)
        self.assertEqual(self.sells()[-1][0], B.EXIT_BREAKEVEN)

    def test_a_position_of_the_old_version_that_took_profit_is_protected_too(self):
        out = self.br.enqueue(L.validate({"date": "2026-12-18", "tier": "DAILY", "decision": "TRADE", "orders": [{"code": CODE, "limit_price": 70000, "qty": 10, "stop_loss_pct": 2.0, "prev_close": 69000}]},
                                         "20261218_001_FROM-GEM_TO-AG_PENDING_데일리_뉴스매매_지시서.json"), at(8, 30))
        self.assertEqual(out[0]["status"], "QUEUED", out)
        self.br.process_queue(at(10, 0), {CODE: {"ask1": 70000, "prev_close": 69000, "stamp": at(10, 0), "trading_value": 10**12}}, {CODE: CLEAN})
        self.br.close()
        cx = sqlite3.connect(B.db_path(self.root))
        with cx:
            cx.execute("UPDATE news_positions SET partial_done=1, tp1_reached=0")          # as a 0.3.42 file would hold it
        cx.close()
        self.br = B.NewsBridge(self.root)
        self.assertEqual(next(iter(self.br.positions.values()))["tp1_reached"], 1)

    def test_a_price_of_an_earlier_day_never_sells(self):
        self.buy()
        self.tick(75000)
        self.br.close()
        self.br = B.NewsBridge(self.root)                                            # the stored mark is from day 18
        self.br.last[CODE] = 60000
        self.assertEqual(self.br.check_time(at(10, 0, day=21)), [])


class Updates(Base):
    def test_adjust_moves_target_and_stop_both_ways_before_the_first_target(self):
        p = self.buy()
        self.br.enqueue(doc(updates=[upd("ADJUST_TARGETS", tp1_price=80000, stop_loss_price=64000, scenarios_override={"trailing_pct": 5.0})], seq=31), at(10, 0))
        self.assertEqual((p["tp1_price"], p["stop_price"], p["trail_pct"]), (80000, 64000, 5.0))
        self.br.enqueue(doc(updates=[upd("ADJUST_TARGETS", stop_loss_price=68000)], seq=32), at(10, 1))
        self.assertEqual(p["stop_price"], 68000)
        self.assertEqual(self.updates()[-1], (CODE, "ADJUST_TARGETS", "APPLIED"))
        self.br.close()
        self.br = B.NewsBridge(self.root)
        self.assertEqual(next(iter(self.br.positions.values()))["tp1_price"], 80000)

    def test_after_the_first_target_the_stop_cannot_go_below_the_entry(self):
        p = self.buy()
        self.tick(75000)
        stop = p["stop_price"]
        self.br.enqueue(doc(updates=[upd("ADJUST_TARGETS", stop_loss_price=69000)], seq=31), at(10, 6))
        self.assertEqual(p["stop_price"], stop)
        self.assertEqual(self.updates()[-1][2], "REJECTED")
        self.br.enqueue(doc(updates=[upd("ADJUST_TARGETS", stop_loss_price=72000)], seq=32), at(10, 7))
        self.assertEqual(p["stop_price"], 72000)

    def test_an_older_instruction_and_a_repeat_are_not_applied(self):
        p = self.buy()
        new = doc(updates=[upd("ADJUST_TARGETS", stop_loss_price=65000)], seq=40)
        self.br.enqueue(new, at(10, 0))
        self.br.enqueue(new, at(10, 1))
        self.br.enqueue(doc(updates=[upd("ADJUST_TARGETS", stop_loss_price=68000)], seq=35), at(10, 2))
        self.assertEqual(p["stop_price"], 65000)
        self.assertEqual([u[2] for u in self.updates()], ["APPLIED", "SKIP_OLDER_INSTRUCTION"])

    def test_not_held_is_logged_and_ignored(self):
        self.br.enqueue(doc(updates=[upd("FORCE_EXIT", "000660")], decision="NO_TRADE"), at(10, 0))
        self.assertEqual(self.updates(), [("000660", "FORCE_EXIT", "SKIP_NOT_HELD")])

    def test_hold_is_logged_with_its_reason(self):
        self.buy()
        self.br.enqueue(doc(updates=[upd("HOLD")], seq=31), at(10, 0))
        row = B.ledger_record(self.root)["position_updates"][0]
        self.assertEqual((row["result"], row["reason"]), ("HELD", "갱신 근거"))

    def test_partial_exit_sells_at_the_next_price(self):
        p = self.buy()
        self.br.enqueue(doc(updates=[upd("PARTIAL_EXIT", exit_ratio=0.5)], seq=31), at(10, 1))
        self.assertEqual(self.sells(), [])
        self.tick(72000)
        self.assertEqual((self.sells(), p["qty_open"]), ([(B.EXIT_PARTIAL, 5, 72000)], 5))
        self.assertEqual(self.updates()[-1], (CODE, "PARTIAL_EXIT", "EXECUTED"))
        self.tick(72100, m=6)
        self.assertEqual(len(self.sells()), 1)                        # once only

    def test_one_share_cannot_be_split(self):
        p = self.buy(order(qty=1))
        self.br.enqueue(doc(updates=[upd("PARTIAL_EXIT", exit_ratio=0.5)], seq=31), at(10, 1))
        self.tick(72000)
        self.assertEqual((p["qty_open"], self.sells(), self.updates()[-1][2]), (1, [], "SKIP_ONE_SHARE_CANNOT_SPLIT"))

    def test_force_exit_sells_all_with_the_reason_in_the_ledger(self):
        self.buy()
        self.br.enqueue(doc(updates=[upd("FORCE_EXIT")], seq=31), at(10, 1))
        self.tick(69000)
        self.assertEqual(self.sells(), [(B.EXIT_FORCE, 10, 69000)])
        self.assertIn("갱신 근거", B.ledger_record(self.root)["executions"][-1]["basis"])

    def test_force_exit_after_hours_waits_for_the_next_session(self):
        self.buy()
        self.br.enqueue(doc(updates=[upd("FORCE_EXIT")], seq=31), at(19, 30))
        self.br.check_time(at(19, 31))
        self.assertEqual(self.sells(), [])
        self.tick(71000, h=9, m=1, day=21)
        self.assertEqual(self.sells(), [(B.EXIT_FORCE, 10, 71000)])


class Scenarios(Base):
    def market(self, **kw):
        bars = [{"date": f"202612{17 - i:02d}", "high": 71000, "low": 69000, "close": 70000, "volume": 1000} for i in range(20)]
        info = {"day": "20261218", "prev_close": 69000, "high": 0, "value": 0, "volume": 1000, "bars": bars}
        info.update(kw)
        return info

    def test_resistance_wick(self):
        self.buy(order(chart_levels={"tp1_price": 90000, "resistance_levels": [74000]}))
        self.tick(73000)                                              # within 1.5 % of 74,000
        self.tick(69400, h=11)                                        # -4.9 % from the high: not yet
        self.assertEqual(self.sells(), [])
        self.tick(69300, h=12)
        self.assertEqual(self.sells()[-1][0], B.EXIT_WICK)

    def test_turnover_climax_is_sold_when_the_upper_limit_breaks(self):
        p = self.buy(order(chart_levels={"tp1_price": 99000}))
        self.br.set_market(CODE, self.market(value=300 * 89700), 1000)          # value / market cap = 0.3, +30 %
        self.tick(89700)
        self.assertEqual((p["climax"], self.sells()), (1, []))
        self.tick(88900, h=11)
        self.assertEqual(self.sells()[-1][0], B.EXIT_CLIMAX)

    def test_no_climax_without_the_listed_shares(self):
        p = self.buy(order(chart_levels={"tp1_price": 99000}))
        self.br.set_market(CODE, self.market(value=10**12), 0)
        self.tick(89000)
        self.assertEqual((p["climax"], self.sells()), (0, []))

    def test_atr_trailing_after_the_first_target(self):
        self.buy(order(scenarios={"trailing_pct": 10.0}))
        self.br.set_market(CODE, self.market(), 0)                               # ATR 2,000 -> 1.5 x = 3,000
        self.tick(76000)
        self.tick(73100, m=40)
        self.assertEqual(len(self.sells()), 1)
        self.tick(73000, m=50)
        self.assertEqual(self.sells()[-1][0], B.EXIT_ATR)

    def test_five_day_average_is_judged_from_15_10(self):
        self.buy(order(scenarios={"trailing_pct": 20.0, "atr_trailing_mult": 10}, chart_levels={"tp1_price": 75000}))
        bars = [{"date": f"202612{17 - i:02d}", "high": 80000, "low": 74000, "close": 78000, "volume": 1000} for i in range(20)]
        self.br.set_market(CODE, self.market(bars=bars), 0)
        self.tick(75000)
        self.tick(74000, h=14)
        self.assertEqual(len(self.sells()), 1)
        self.tick(74000, h=15, m=10)
        self.assertEqual(self.sells()[-1][0], B.EXIT_MA5)

    def test_dead_momentum_on_the_third_trading_day(self):
        self.buy()
        bars = [{"date": d, "high": 71000, "low": 69000, "close": 70000, "volume": 1000} for d in ("20261222", "20261221", "20261218", "20261217", "20261216", "20261215", "20261214", "20261211", "20261210")]
        self.br.set_market(CODE, self.market(day="20261223", bars=bars, volume=400, high=70500), 0)
        self.tick(70200, h=15, m=9, day=23)
        self.assertEqual(self.sells(), [])
        self.tick(70200, h=15, m=10, day=23)
        self.assertEqual(self.sells()[-1][0], B.EXIT_DEAD)

    def test_schema_1_position_has_no_scenario_exits(self):
        self.br.enqueue(L.validate({"date": "2026-12-18", "tier": "DAILY", "decision": "TRADE", "orders": [{"code": CODE, "limit_price": 70000, "qty": 10, "stop_loss_pct": 2.0, "prev_close": 69000}]},
                                   "20261218_001_FROM-GEM_TO-AG_PENDING_데일리_뉴스매매_지시서.json"), at(8, 30))
        self.br.process_queue(at(10, 0), {CODE: {"ask1": 70000, "prev_close": 69000, "stamp": at(10, 0), "trading_value": 10**12}}, {CODE: CLEAN})
        self.assertEqual(next(iter(self.br.positions.values()))["scen_json"], "{}")

    def test_missing_numbers_are_never_estimated(self):
        self.assertIsNone(S.atr14({"bars": []}))
        self.assertIsNone(S.ma5({}, 100))
        self.assertFalse(S.climax_reached({"prev_close": 100, "value": None}, 10, 200, 0.25))
        self.assertFalse(S.dead_momentum(None, "20261218", 0, 3, 0.5))


class MarketGuard(Base):
    def quote(self):
        return {CODE: {"ask1": 70000, "prev_close": 69000, "stamp": at(10, 0), "trading_value": 10**12}}

    def test_index_down_2_percent_holds_new_buys_until_it_recovers(self):
        self.br.enqueue(doc([order()]), at(8, 30))
        for index, why in (({}, G.R_INDEX_UNKNOWN), ({"069500": -2.1, "229200": 0.0}, G.R_INDEX)):
            acts = self.br.process_queue(at(10, 0), self.quote(), {CODE: CLEAN}, market={"required": True, "index_pct": index})
            self.assertIn(why, str(acts))
        self.br.process_queue(at(10, 0), self.quote(), {CODE: CLEAN}, market={"required": True, "index_pct": {"069500": -1.0, "229200": 0.1}})
        self.assertEqual(len(self.br.positions), 1)

    def test_index_shock_takes_only_positions_in_profit(self):
        self.buy()
        self.br.set_index({"069500": -2.6, "229200": -1.0}, at(10, 1))
        self.tick(70100)                                              # costs eat the gain: kept
        self.assertEqual(self.sells(), [])
        self.tick(71000, m=6)
        self.assertEqual(self.sells()[-1][0], B.EXIT_INDEX)

    def test_a_directive_for_tomorrow_waits_for_its_day(self):
        self.br.enqueue(doc([order()], day=21), at(19, 30))
        acts = self.br.process_queue(at(10, 0), self.quote(), {CODE: CLEAN})
        self.assertIn("NOT_YET_DIRECTIVE_DATE", str(acts))
        self.assertEqual(len(self.br.positions), 0)

    def test_the_same_order_repeated_later_does_not_buy_twice(self):
        self.buy()
        self.tick(60000)                                              # stopped out
        out = self.br.enqueue(doc([order()], seq=50), at(11, 0))
        self.assertEqual(out[0]["reasons"], ["SAME_ORDER_ALREADY_FILLED"])

    def test_no_trade_with_updates_cancels_waiting_and_applies_them(self):
        p = self.buy()
        self.br.enqueue(doc([order("000660")], seq=31), at(10, 1))
        self.br.enqueue(doc(updates=[upd("ADJUST_TARGETS", stop_loss_price=67000)], seq=32, decision="NO_TRADE"), at(10, 2))
        self.assertEqual((len(self.br.queue), p["stop_price"]), (0, 67000))

    def test_updates_only_keeps_the_waiting_orders(self):
        self.br.enqueue(doc([order()], seq=31), at(8, 30))
        self.br.enqueue(doc(updates=[upd("HOLD")], seq=32), at(8, 40))
        self.assertEqual(len(self.br.queue), 1)


class Reissue(Base):
    def test_trade_no_trade_trade_under_new_ids_is_applied_each_time(self):
        with tempfile.TemporaryDirectory() as d:
            seen = L.DirectiveLedger(str(Path(d) / "seen.sqlite3"))
            steps = (doc(decision="NO_TRADE", seq=60), doc([order()], seq=61), doc(decision="NO_TRADE", seq=62), doc([order()], seq=63))
            waiting = []
            for i, step in enumerate(steps):
                res = L.accept(step, seen)
                self.assertIn(res.status, (L.NEW, L.NO_TRADE), i)
                self.br.enqueue(res, at(9, i))
                waiting.append(len(self.br.queue))
            self.assertEqual(waiting, [0, 1, 0, 1])
            self.assertEqual(L.accept(doc([order()], seq=63), seen).status, L.DUPLICATE)      # the same file read again is still once


class Ledger(Base):
    def test_holdings_show_the_exit_plan(self):
        self.buy(order(scenarios={"trailing_pct": 4.0}))
        row = B.ledger_record(self.root)["positions"][0]
        self.assertEqual((row["avg_entry_price"], row["tp1_price"], row["stop_loss_price"], row["tp1_reached"]), (70000, 75000, 66000, False))
        self.assertEqual((row["scenarios"]["trailing_pct"], row["scenarios"]["hard_breakeven_after_tp1"]), (4.0, True))


class RunnerData(unittest.TestCase):
    def test_parse_daily_reads_the_days_before_today(self):
        rows = [{"dt": "20261218", "cur_prc": "+70000", "open_pric": "69000", "high_pric": "+71000", "low_pric": "68000", "trde_qty": "1000", "trde_prica": "70"},
                {"dt": "20261217", "cur_prc": "-69000", "high_pric": "69900", "low_pric": "68500", "trde_qty": "900"}]
        d = R.parse_daily({"stk_cd": CODE, "stk_dt_pole_chart_qry": rows}, CODE, "20261218")
        self.assertEqual((d["high"], d["prev_close"], d["volume"]), (71000, 69000, 1000))
        self.assertEqual(d["bars"], [{"date": "20261217", "high": 69900, "low": 68500, "close": 69000, "volume": 900}])

    def test_index_proxies_and_listed_shares(self):
        calls = []

        def post(api, path, body, *page):
            calls.append((api, body.get("stk_cd")))
            return {"stk_cd": body["stk_cd"], "stk_dt_pole_chart_qry": [{"dt": "20261218", "cur_prc": "9800", "open_pric": "10000"}, {"dt": "20261217", "cur_prc": "10000"}]}
        now = at(10, 0)
        f = R.Feeder(post, None, clock=lambda: now)
        for _ in range(3):
            code = f.index_due(now)
            if code:
                f.read_index(code)
        self.assertEqual([c for _a, c in calls], list(R.INDEX_CODES))
        self.assertEqual(f.index_values(now), {c: -2.0 for c in R.INDEX_CODES})
        self.assertEqual(f.index_values(now + dt.timedelta(seconds=121)), {})
        self.assertEqual(f.shares(CODE), 0)
        f.listing[CODE] = {"listCount": "0000000000001000"}
        self.assertEqual(f.shares(CODE), 1000)


if __name__ == "__main__":
    unittest.main(verbosity=1)
