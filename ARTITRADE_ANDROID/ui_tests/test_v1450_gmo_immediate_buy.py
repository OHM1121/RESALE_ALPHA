"""1.4.5 (#275, owner 2026-12-08): supply-demand buy-wait row: (1) WHY it waits is written into the plan and shown; (2) a stock whose first NXT print comes after 08:00:03 or
whose engine started late is not shut out of the NXT session; (3) the 즉시매수 button compares the CURRENT executable price with the condition price and buys NOW if it can."""
import datetime as dt
import json
import os
from pathlib import Path
import tempfile
import types
import unittest
from unittest import mock

import gmo_d1_preplan_v097 as pre
import gmo_immediate_buy_v145 as entry
from sim_gmo_d1_v0470 import Sim, at, CODE

APP = Path(__file__).resolve().parents[1] / "app/src/main"
CLOSE = 5000                                  # condition price (EWY unverified, D close minus one tick) = 4,995 won


class Base(unittest.TestCase):
    def sim(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        s = Sim(tmp.name, close=CLOSE, open_=CLOSE, ladder=True, legacy_geometry=False)
        self.addCleanup(s.close)
        return s

    def book(self, ask, bid=None, qty=500):
        return {"ask": ask, "bid": bid if bid is not None else ask - 5, "ask_qty": qty}


class ImmediateBuy(Base):
    def test_buys_now_when_the_ask_is_inside_the_condition(self):
        s = self.sim()
        s.clock.set(at(9, 5))
        r = s.planner.immediate_buy(CODE, self.book(4990), at(9, 5))
        self.assertTrue(r["ok"], r)
        self.assertEqual((r["reason"], r["condition_price"], r["ask"], r["venue"]), ("BOUGHT", 4995, 4990, "KRX"))
        self.assertGreater(r["bought_qty"], 0)
        self.assertIn("즉시매수 완료", r["message"])
        self.assertEqual(s.filled, r["bought_qty"])
        self.assertEqual({f["price"] for f in s.svc.engine.buy_fills}, {4990.0})            # at the displayed ask, never above the condition
        rungs = {o.purpose.rsplit("_", 1)[-1]: o for o in s.orders}
        self.assertEqual(sorted(rungs), ["L1", "L2", "L3"])
        self.assertEqual(rungs["L1"].filled, rungs["L1"].requested)                          # rung 1 (30 % of the limit) bought now
        self.assertEqual((rungs["L2"].filled, rungs["L3"].filled), (0, 0))                   # the cheaper rungs keep resting
        self.assertEqual(s.plan["order_trigger"], "IMMEDIATE_BUY_BUTTON_V145")
        self.assertTrue(any("GMO_IMMEDIATE_BUY_V145" in str(x) for x in s.svc.engine.audit))

    def test_never_more_than_the_displayed_ask_size(self):
        s = self.sim()
        s.clock.set(at(9, 5))
        r = s.planner.immediate_buy(CODE, self.book(4990, qty=7), at(9, 5))
        self.assertTrue(r["ok"])
        self.assertEqual(r["bought_qty"], 7)                                                 # the rest waits for the normal path
        self.assertEqual(s.filled, 7)

    def test_not_buyable_when_the_ask_is_above_the_condition_and_nothing_is_placed(self):
        s = self.sim()
        s.clock.set(at(9, 5))
        r = s.planner.immediate_buy(CODE, self.book(5100), at(9, 5))
        self.assertFalse(r["ok"])
        self.assertEqual(r["reason"], "ASK_ABOVE_CONDITION")
        self.assertIn("5,100원", r["message"])
        self.assertIn("4,995원", r["message"])
        self.assertEqual((s.orders, s.filled), ([], 0))
        self.assertEqual(s.plan["wait_reason"], "ASK_ABOVE_CONDITION")

    def test_a_second_press_does_not_duplicate_orders_or_buy_twice_the_budget(self):
        s = self.sim()
        s.clock.set(at(9, 5))
        first = s.planner.immediate_buy(CODE, self.book(4990), at(9, 5))
        count, bought = len(s.orders), s.filled
        second = s.planner.immediate_buy(CODE, self.book(4990), at(9, 5, 5))
        self.assertEqual(len(s.orders), count)
        self.assertLessEqual(s.filled, s.budget / 4990 * 1.0001)
        self.assertTrue(first["ok"])
        self.assertIn(second["reason"], ("BOUGHT", "RESTING_ONLY", "NOT_FILLED", "PLAN_COMPLETED"))
        self.assertGreaterEqual(s.filled, bought)

    def test_refuses_outside_the_sessions_and_for_a_stock_that_is_not_a_candidate(self):
        s = self.sim()
        for h, m in ((8, 55), (15, 40), (6, 0)):
            s.clock.set(at(h, m))
            r = s.planner.immediate_buy(CODE, self.book(4990), at(h, m))
            self.assertEqual((r["ok"], r["reason"]), (False, "VENUE_CLOSED"), (h, m))
        s.clock.set(at(9, 5))
        r = s.planner.immediate_buy("000000", self.book(4990), at(9, 5))
        self.assertEqual(r["reason"], "NOT_D1_CANDIDATE")
        self.assertEqual(s.orders, [])

    def test_missing_or_broken_book_says_so(self):
        s = self.sim()
        s.clock.set(at(9, 5))
        for bad in (None, {}, {"ask": 0, "bid": 0, "ask_qty": 0}, {"ask": 4990, "bid": 4995, "ask_qty": 10}):
            r = s.planner.immediate_buy(CODE, bad, at(9, 5))
            self.assertEqual((r["ok"], r["reason"]), (False, "NO_BOOK"), bad)
        self.assertEqual(s.orders, [])

    def test_real_mode_places_nothing(self):
        s = self.sim()
        s.clock.set(at(9, 5))
        with mock.patch.dict(os.environ, {"ARTITRADE_REAL_MODE": "1"}):
            r = s.planner.immediate_buy(CODE, self.book(4990), at(9, 5))
        self.assertEqual((r["ok"], r["reason"]), (False, "REAL_MODE"))
        self.assertEqual((s.orders, s.filled), ([], 0))

    def test_nxt_session_needs_the_nxt_eligibility_and_then_buys_there(self):
        s = self.sim()
        s.clock.set(at(8, 10))
        with mock.patch.object(pre.Preplanner, "_nxt_allowed", lambda self, code, when: False):
            r = s.planner.immediate_buy(CODE, self.book(4990), at(8, 10))
        self.assertEqual((r["ok"], r["reason"]), (False, "NXT_NOT_ELIGIBLE"))
        self.assertEqual(s.orders, [])
        with mock.patch.object(pre.Preplanner, "_nxt_allowed", lambda self, code, when: True):
            r = s.planner.immediate_buy(CODE, self.book(4990), at(8, 10))
        self.assertTrue(r["ok"], r)
        self.assertEqual(r["venue"], "NXT")
        self.assertTrue(all(o.purpose.startswith("D+1_V097_NXT_") for o in s.orders))


class NxtNotShutOut(Base):
    def test_an_engine_that_starts_inside_the_nxt_session_still_builds_the_nxt_plan(self):
        s = self.sim()
        s.clock.set(at(8, 20))
        self.assertEqual(s.planner.prepare("NXT", at(8, 20)), ())                           # the normal window (07:50-08:00) is over
        with mock.patch.object(pre.Preplanner, "_nxt_allowed", lambda self, code, when: True):
            made = s.planner.prepare("NXT", at(8, 20), recovery=True)
        self.assertEqual(made, (CODE,))
        plan = s.planner.plans[(at(8, 20).date().isoformat(), CODE, "NXT")]
        self.assertTrue(plan["late_recovery"])

    def test_a_first_nxt_print_after_08_00_03_does_not_end_the_nxt_session_for_the_ladder(self):
        s = self.sim()
        s.clock.set(at(8, 0, 30))
        with mock.patch.object(pre.Preplanner, "_nxt_allowed", lambda self, code, when: True):
            s.planner.prepare("NXT", at(8, 0, 30), recovery=True)
            plan = s.planner.plans[(at(8, 0, 30).date().isoformat(), CODE, "NXT")]
            s.planner.runner = types.SimpleNamespace(_subscribed_groups={"g": [CODE + "_NX"]})
            when = at(8, 0, 30)
            s.svc.priority_books[(CODE, "NXT")] = (4990, 4985, 40, 40, when)
            tick = (CODE, "KOSPI", "x", when.strftime("%Y%m%d%H%M%S"), 4990, 5, when.isoformat(), "NXT", when.isoformat())
            with mock.patch.object(pre, "_verified", lambda t, c: when):
                s.planner.on_tick(tick, "NXT")
        self.assertNotEqual(plan["status"], "OPEN_NOT_VERIFIED")
        self.assertEqual(plan["opening_source"], "FIRST_RECEIVED_NXT_0B_AFTER_OPEN_LADDER_ONLY")
        self.assertTrue(any(o.purpose.startswith("D+1_V097_NXT_") for o in s.orders))      # the orders exist: the stock is not shut out

    def test_every_silent_return_leaves_a_reason_and_the_row_shows_it(self):
        s = self.sim()
        s.clock.set(at(8, 10))
        with mock.patch.object(pre.Preplanner, "_nxt_allowed", lambda self, code, when: True):
            s.planner.prepare("NXT", at(8, 10), recovery=True)
            plan = s.planner.plans[(at(8, 10).date().isoformat(), CODE, "NXT")]
            when = at(8, 10)
            tick = (CODE, "KOSPI", "x", when.strftime("%Y%m%d%H%M%S"), 4990, 5, when.isoformat(), "NXT", when.isoformat())
            s.planner.runner = types.SimpleNamespace(_subscribed_groups={})
            with mock.patch.object(pre, "_verified", lambda t, c: when):
                s.planner.on_tick(tick, "NXT")
        self.assertEqual(plan["wait_reason"], "NXT_NOT_SUBSCRIBED")
        self.assertIn("NXT 시세 구독 안 됨", pre.WAIT_REASON_LABEL["NXT_NOT_SUBSCRIBED"])
        with mock.patch.object(pre.Preplanner, "_nxt_allowed", lambda self, code, when: False):
            with mock.patch.object(pre, "_verified", lambda t, c: when):
                s.planner.on_tick(tick, "NXT")
        self.assertEqual(plan["wait_reason"], "NXT_ELIGIBILITY_UNVERIFIED")


class AndroidEntry(Base):
    def runtime(self, s):
        return types.SimpleNamespace(stock_runner=types.SimpleNamespace(api=None, gmo=types.SimpleNamespace(_v097_planner=s.planner)))

    def test_the_entry_reads_one_book_and_answers_in_json(self):
        s = self.sim()
        s.clock.set(at(9, 5))
        calls = []

        def fetch(runner, code, venue):
            calls.append((code, venue))
            return {"ask": 4990, "bid": 4985, "ask_qty": 500}

        out = json.loads(entry.request(json.dumps({"code": CODE}), runtime=self.runtime(s), fetch=fetch))
        self.assertEqual(calls, [(CODE, "KRX")])
        self.assertTrue(out["ok"], out)
        self.assertEqual(out["version"], "GMO_IMMEDIATE_BUY_V145")
        self.assertGreater(s.filled, 0)

    def test_no_inquiry_outside_the_sessions(self):
        s = self.sim()
        s.clock.set(at(8, 55))
        calls = []
        out = json.loads(entry.request({"code": CODE}, runtime=self.runtime(s), fetch=lambda *a: calls.append(a)))
        self.assertEqual((out["ok"], out["reason"], calls), (False, "VENUE_CLOSED", []))

    def test_bad_input_and_a_missing_engine_and_a_failing_inquiry_never_raise(self):
        s = self.sim()
        s.clock.set(at(9, 5))
        self.assertEqual(json.loads(entry.request("{}", runtime=self.runtime(s)))["reason"], "BAD_CODE")
        self.assertEqual(json.loads(entry.request("not json", runtime=self.runtime(s)))["reason"], "ERROR")
        none_rt = types.SimpleNamespace(stock_runner=None)
        self.assertEqual(json.loads(entry.request({"code": CODE}, runtime=none_rt))["reason"], "ENGINE_NOT_READY")

        def boom(*a):
            raise OSError("down")

        out = json.loads(entry.request({"code": CODE}, runtime=self.runtime(s), fetch=boom))
        self.assertEqual((out["ok"], out["reason"]), (False, "NO_BOOK"))
        self.assertEqual(s.orders, [])

    def test_the_official_book_answer_is_parsed_for_krx_and_for_the_nxt_code(self):
        data = {"stk_cd": CODE + "_NX", "bid_req_base_tm": "081005", "buy_fpr_bid": "-4985", "sel_fpr_bid": "+4990", "buy_fpr_req": "40", "sel_fpr_req": "83", "return_code": 0}

        class Api:
            def __init__(self):
                self.asked = []

            def post(self, name, path, body):
                self.asked.append((name, path, body))
                return dict(data)

        api = Api()
        runner = types.SimpleNamespace(api=api)
        book = entry.fetch_book(runner, CODE, "NXT", dt.datetime(2026, 11, 26, 8, 10, 30, tzinfo=entry.KST))
        self.assertEqual(book, {"ask": 4990, "bid": 4985, "ask_qty": 83})
        self.assertEqual(api.asked[0], ("ka10004", "/api/dostk/mrkcond", {"stk_cd": CODE + "_NX"}))
        self.assertEqual(entry.fetch_book(types.SimpleNamespace(api=None), CODE, "KRX"), None)


class Wiring(unittest.TestCase):
    def test_the_button_the_service_the_bridge_and_the_python_entry_are_connected(self):
        act = (APP / "java/com/artitrade/mobile/UnifiedVisualActivity.java").read_text("utf8")
        svc = (APP / "java/com/artitrade/mobile/UnifiedTradingService.java").read_text("utf8")
        bridge = (APP / "java/com/artitrade/mobile/StrategyRuntimeBridge.java").read_text("utf8")
        rt = (APP / "python/android_runtime_v078.py").read_text("utf8")
        self.assertIn('button("즉시매수",true,()->requestGmoImmediateBuy(buyCode,buyName))', act)
        self.assertIn('if("stock".equals(market)&&("gmo".equals(source)||r.optBoolean("gmo",false)||!r.optString("preplan_status","").isEmpty())){', act)   # 1.4.6: every supply-demand row, also before its plan exists
        self.assertIn("UnifiedTradingService.GMO_IMMEDIATE_BUY", act)
        self.assertIn('static final String GMO_IMMEDIATE_BUY="com.artitrade.mobile.GMO_IMMEDIATE_BUY_V145";', svc)
        self.assertIn('new Thread(()->applyGmoImmediateBuy(buyRequest),"artitrade-v145-gmo-immediate-buy").start();', svc)   # its own thread, at once
        self.assertIn('module.callAttr("gmo_immediate_buy_v145"', bridge)
        self.assertNotIn("synchronized JSONObject gmoImmediateBuyV145", bridge)                          # never waits behind a view build
        self.assertIn("def gmo_immediate_buy_v145(request):", rt)
        self.assertIn("return _gmo_immediate_buy_v145.request(request)", rt)

    def test_paper_only_and_no_broker_order_adapter(self):
        src = (APP / "python/gmo_immediate_buy_v145.py").read_text("utf8")
        for forbidden in ("kt10000", "order_buy", "send_order", "live_enabled", "place_real"):
            self.assertNotIn(forbidden, src)
        self.assertIn("immediate_buy(code, book, at)", src)
        pre_src = (APP / "python/gmo_d1_preplan_v097.py").read_text("utf8")
        self.assertIn('if os.environ.get("ARTITRADE_REAL_MODE")=="1":return answer(False,"REAL_MODE"', pre_src)


if __name__ == "__main__":
    unittest.main()
