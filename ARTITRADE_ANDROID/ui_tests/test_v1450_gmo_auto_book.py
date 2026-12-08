"""1.4.5 (#276, owner 2026-12-08 export, 267270 HD건설기계): the three errors of the supply-demand buy-wait seen on 12-08.
 1. NXT 08:00-08:50: 139 NXT prints, NOT ONE NXT 0D book (ask / size 0) although every print was at or below the condition price 82,100 -> nothing was ever placed
 2. KRX 09:00: books arrived every ~100 s, the plan only existed from the first print (09:03:57) and the paper fill wants a book 3 s old -> no order in the first minutes
 3. nobody wrote down why no plan existed
The fixes: print-volume proxy for a stock with no NXT book; the book message builds the plan; a waiting plan reads the official book itself every 5 s; a skipped candidate leaves a reason."""
import json
import os
import tempfile
import types
import unittest
from unittest import mock

import gmo_d1_preplan_v097 as pre
from sim_gmo_d1_v0470 import Sim, at, CODE

CLOSE = 5000                                      # condition price 4,995 won (EWY unverified: D close minus one tick)


class Base(unittest.TestCase):
    def sim(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        s = Sim(tmp.name, close=CLOSE, open_=CLOSE, ladder=True, legacy_geometry=False)
        self.addCleanup(s.close)
        return s

    def nxt_plan(self, s, when):
        s.clock.set(when)
        with mock.patch.object(pre.Preplanner, "_nxt_allowed", lambda self, code, w: True):
            s.planner.prepare("NXT", when, recovery=True)
        return s.planner.plans[(when.date().isoformat(), CODE, "NXT")]

    def nxt_tick(self, s, plan, when, price, volume):
        s.clock.set(when)
        s.planner.runner = types.SimpleNamespace(_subscribed_groups={"g": [CODE + "_NX"]})
        tick = (CODE, "KOSPI", "x", when.strftime("%Y%m%d%H%M%S"), price, volume, when.isoformat(), "NXT", when.isoformat())
        with mock.patch.object(pre.Preplanner, "_nxt_allowed", lambda self, code, w: True), mock.patch.object(pre, "_verified", lambda t, c: when):
            s.planner.on_tick(tick, "NXT")


class NxtWithoutABook(Base):
    def test_prints_only_the_orders_are_placed_and_a_marketable_rung_is_bought_up_to_the_print_volume(self):
        s = self.sim()
        plan = self.nxt_plan(s, at(8, 1, 30))
        self.assertNotIn((CODE, "NXT"), s.svc.priority_books)                               # the 12-08 situation: no NXT 0D book at all
        self.nxt_tick(s, plan, at(8, 1, 30), 4990, 3)
        got = {o.purpose.rsplit("_", 1)[-1]: o for o in s.orders}
        self.assertEqual(sorted(got), ["L1", "L2", "L3"])                                   # placed from the print (before: nothing, silently)
        self.assertEqual(plan["book_mode"], "NXT_PRINT_PROXY_V145")
        self.assertEqual(got["L1"].filled, 3)                                               # exactly the print volume, never more
        self.assertEqual({f["price"] for f in s.svc.engine.buy_fills}, {4990.0})            # at the rung's own limit (the price of the moment), never above the condition
        self.nxt_tick(s, plan, at(8, 1, 40), 4990, 10_000)
        self.assertEqual(got["L1"].filled, got["L1"].requested)                             # the next print finishes rung 1
        self.assertTrue(all(f["price"] <= 4995 for f in s.svc.engine.buy_fills))

    def test_a_print_above_the_rung_limit_buys_nothing(self):
        s = self.sim()
        plan = self.nxt_plan(s, at(8, 1, 30))
        self.nxt_tick(s, plan, at(8, 1, 30), 4990, 3)
        before = s.filled
        self.nxt_tick(s, plan, at(8, 1, 40), 5200, 500)                                     # above every limit
        self.assertEqual(s.filled, before)

    def test_the_book_when_there_is_one_still_wins(self):
        s = self.sim()
        plan = self.nxt_plan(s, at(8, 2))
        s.svc.priority_books[(CODE, "NXT")] = (4990, 4985, 40, 40, at(8, 2))
        self.nxt_tick(s, plan, at(8, 2), 4990, 3)
        self.assertNotEqual(plan.get("book_mode"), "NXT_PRINT_PROXY_V145")
        self.assertGreaterEqual(s.filled, 1)


class AutomaticBook(Base):
    def test_a_waiting_plan_reads_the_book_itself_and_buys_when_the_ask_is_inside_the_condition(self):
        s = self.sim()
        s.planner.rest_fetch = lambda code, venue: {"ask": 4990, "bid": 4985, "ask_qty": 500}
        s.clock.set(at(9, 5))
        self.assertEqual(s.planner.auto_rest_step(at(9, 5)), 1)
        self.assertGreater(s.filled, 0)
        self.assertEqual(s.plan["order_trigger"], "AUTO_REST_BOOK_V145")
        self.assertTrue(any("GMO_AUTO_REST_BUY_V145" in str(x) for x in s.svc.engine.audit))
        self.assertEqual(s.planner.status["auto_rest_calls"], 1)

    def test_one_inquiry_per_plan_per_five_seconds(self):
        s = self.sim()
        calls = []
        s.planner.rest_fetch = lambda code, venue: calls.append(venue) or {"ask": 5100, "bid": 5090, "ask_qty": 50}
        s.clock.set(at(9, 5))
        self.assertEqual(s.planner.auto_rest_step(at(9, 5)), 1)
        self.assertEqual(s.planner.auto_rest_step(at(9, 5)), 0)
        s.clock.set(at(9, 5, 6))
        self.assertEqual(s.planner.auto_rest_step(at(9, 5, 6)), 1)
        self.assertEqual(len(calls), 2)
        self.assertEqual(s.orders, [])                                                      # the ask 5,100 is above the condition: nothing placed
        self.assertEqual(s.plan["wait_reason"], "ASK_ABOVE_CONDITION")

    def test_no_book_no_order_and_the_reason_is_written(self):
        s = self.sim()
        s.planner.rest_fetch = lambda code, venue: None
        s.clock.set(at(9, 5))
        s.planner.auto_rest_step(at(9, 5))
        self.assertEqual((s.orders, s.filled), ([], 0))
        self.assertEqual(s.plan["wait_reason"], "KRX_QUOTE_UNUSABLE")

    def test_off_when_there_is_no_fetcher_in_real_mode_outside_the_sessions_and_for_finished_plans(self):
        s = self.sim()
        s.clock.set(at(9, 5))
        s.planner.rest_fetch = None
        self.assertEqual(s.planner.auto_rest_step(at(9, 5)), 0)
        s.planner.rest_fetch = lambda code, venue: {"ask": 4990, "bid": 4985, "ask_qty": 50}
        with mock.patch.dict(os.environ, {"ARTITRADE_REAL_MODE": "1"}):
            self.assertEqual(s.planner.auto_rest_step(at(9, 5)), 0)
        s.clock.set(at(8, 55))
        self.assertEqual(s.planner.auto_rest_step(at(8, 55)), 0)
        s.clock.set(at(9, 6))
        s.plan["status"] = "COMPLETED"
        self.assertEqual(s.planner.auto_rest_step(at(9, 6)), 0)

    def test_the_planner_gets_the_fetcher_when_the_service_starts(self):
        s = self.sim()
        self.assertTrue(callable(s.planner.rest_fetch))
        self.assertIn("d1_planner_v145", s.svc.snapshot())
        self.assertEqual(set(s.svc.snapshot()["d1_planner_v145"]), {"loop_at", "last_error", "auto_rest_calls", "auto_rest_bought_orders"})


class Evidence(Base):
    def test_a_candidate_of_today_without_a_plan_says_why_once(self):
        s = self.sim()
        import dataclasses
        s.svc.engine.signals[CODE] = dataclasses.replace(s.svc.engine.signals[CODE], event_date="2026-11-10")   # D+1 no longer matches the next session
        s.planner.prepare("NXT", at(7, 55))
        s.planner.prepare("NXT", at(7, 56))
        rows = [x for x in s.svc.engine.audit if "GMO_D1_NO_PLAN_V145" in str(x)]
        self.assertEqual(len(rows), 1)
        self.assertIn("D1_NOT_VERIFIED", str(rows[0]))


class Wiring(unittest.TestCase):
    def test_source_markers(self):
        from pathlib import Path
        src = (Path(__file__).resolve().parents[1] / "app/src/main/python/gmo_d1_preplan_v097.py").read_text("utf8")
        self.assertIn("self.auto_rest_step(at)", src)                                       # the background loop runs it
        self.assertIn('"NXT_PRINT_VOLUME_PROXY_NO_BOOK"', src)
        self.assertIn("REST_AUTO_SECONDS=5.0", src)
        self.assertIn("p.rest_fetch=rest_fetch", src)


if __name__ == "__main__":
    unittest.main()
