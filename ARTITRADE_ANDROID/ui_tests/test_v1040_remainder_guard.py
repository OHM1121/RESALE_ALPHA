#!/usr/bin/env python3
"""1.0.4: stock AT exits are replayed from the receive-side print ring / completed bars; lot size follows top-ups."""
import contextlib
import json
import sqlite3
import tempfile
import time
import unittest
from pathlib import Path

import new_legacy_1118_policy as nl
import reference_1118_runtime as ref
import stock_remainder_guard_v104 as G


def reset():
    G._HELD = frozenset()
    G._RING.clear()
    G._SEEN.clear()
    G._STATE.update(replays=0, bar_replays=0, errors=0, resynced=0, last_error="")


def plan_stage1(entry=67500.0):
    p = nl.targets(entry, "day", "reference", ref_low=67000, ref_high=71300)
    p.update({"market": "stock", "symbol": "090360", "position_id": 38, "qty0": 7.0, "qty": 4.0, "stage": 1, "stage1_filled": 3.0,
              "stage2_filled": 0.0, "peak_after_second": entry, "seen_above_entry": True, "score_positive_at_buy": True,
              "last_verified_tick_at": "20261203165617"})
    return p


class Rules(unittest.TestCase):
    def setUp(self):
        reset()

    def test_roboster_case_the_plus_one_percent_line_fires_on_the_first_print_at_or_below_it(self):
        plan = plan_stage1()
        prints = [("20261204091400", 69000), ("20261204091500", 68300), ("20261204092005", 68000), ("20261204092100", 68100)]
        hit = G.first_breach(plan, prints)
        self.assertEqual((hit[0], hit[1]), (2, "NL1118_AFTER_FIRST_PLUS_1_STOP"))

    def test_nothing_fires_above_the_line(self):
        self.assertIsNone(G.first_breach(plan_stage1(), [("20261204091400", 69000), ("20261204091500", 68200)]))

    def test_before_the_first_sale_the_return_to_entry_needs_a_print_above_entry_first(self):
        p = nl.targets(67500.0, "day", "reference", ref_low=67000, ref_high=71300)
        p.update({"market": "stock", "stage": 0, "stage1_filled": 0.0, "qty0": 7.0, "qty": 7.0, "seen_above_entry": False, "peak_after_second": 67500.0})
        self.assertIsNone(G.first_breach(dict(p), [("20261204091400", 67000), ("20261204091500", 67400)]))
        hit = G.first_breach(dict(p), [("20261204091400", 67600), ("20261204091500", 67500)])
        self.assertEqual((hit[0], hit[1]), (1, "NL1118_PRE_FIRST_RETURN_TO_ENTRY"))

    def test_a_target_print_is_replayed_too(self):
        p = nl.targets(67500.0, "day", "reference", ref_low=67000, ref_high=71300)
        p.update({"market": "stock", "stage": 0, "stage1_filled": 0.0, "qty0": 7.0, "qty": 7.0, "seen_above_entry": False, "peak_after_second": 67500.0})
        hit = G.first_breach(dict(p), [("20261204091400", 70300)])
        self.assertEqual(hit[1], "NL1118_TP1")

    def test_a_completed_bar_books_a_stop_at_the_line_or_the_open_whichever_is_lower_rounded_to_the_tick(self):
        plan = plan_stage1()
        ts, price, reason, _ = G.bar_breach(plan, [("20261204091800", 68300, 68300, 68250), ("20261204091900", 68100, 68100, 67700)])
        self.assertEqual((ts, price, reason), ("20261204091930", 68100, "NL1118_AFTER_FIRST_PLUS_1_STOP"))
        ts, price, reason, _ = G.bar_breach(plan, [("20261204091900", 69000, 69100, 67700)])           # opened above the line: the line itself, rounded down to the tick
        self.assertEqual(price, 68100)
        self.assertLessEqual(price, 68175)

    def test_a_bar_high_never_books_a_target(self):
        plan = plan_stage1()
        self.assertIsNone(G.bar_breach(plan, [("20261204091900", 69000, 75000, 68900)]))              # high above TP2: only a locator, not a fill (R15)

    def test_a_bar_low_above_every_stop_line_books_nothing(self):
        self.assertIsNone(G.bar_breach(plan_stage1(), [("20261204091900", 69000, 69500, 68300)]))


class Ring(unittest.TestCase):
    def setUp(self):
        reset()

    def test_only_held_codes_and_real_prints_are_kept(self):
        G._HELD = frozenset({"090360"})
        msg = {"trnm": "REAL", "data": [{"item": "090360", "type": "0B", "values": {"10": "-68000"}},
                                        {"item": "005930", "type": "0B", "values": {"10": "70000"}},
                                        {"item": "090360", "type": "0D", "values": {"41": "68100", "51": "68000"}}]}
        G.on_message(msg, 1000.0)
        G.on_message({"trnm": "REAL", "data": [{"item": "090360_NX", "type": "0B", "values": {"10": "+68300"}}]}, 1001.0)
        G.on_message({"trnm": "LOGIN"}, 1002.0)
        self.assertEqual(list(G._RING["090360"]), [(1000.0, "KRX", 68000), (1001.0, "NXT", 68300)])
        self.assertNotIn("005930", G._RING)

    def test_bad_input_never_raises(self):
        G._HELD = frozenset({"090360"})
        G.on_message({"trnm": "REAL", "data": [{"item": "090360", "type": "0B", "values": {"10": "garbage"}}, None]}, 1.0)
        G.on_message(None)
        self.assertGreaterEqual(G._STATE["errors"], 1)


class Quantities(unittest.TestCase):
    def test_resync_follows_the_real_lot_only_while_nothing_was_sold(self):
        import new_legacy_1118_resting as resting
        with tempfile.TemporaryDirectory() as tmp:
            c = sqlite3.connect(str(Path(tmp) / "t.sqlite3"))
            c.row_factory = sqlite3.Row
            c.execute("""CREATE TABLE positions(id INTEGER PRIMARY KEY,code TEXT,tf TEXT,status TEXT,qty INTEGER,entry_qty INTEGER,entry_ts TEXT,exit_policy TEXT)""")
            c.execute("INSERT INTO positions VALUES(39,'066970','day','OPEN',7,7,'20261202193604','NEW_LEGACY_1118')")
            plan = nl.targets(67000.0, "day", "reference", ref_low=59000, ref_high=67000 + 7900)
            plan.update({"market": "stock", "symbol": "066970", "position_id": 39, "qty0": 2.0, "qty": 2.0, "stage": 0, "stage1_filled": 0.0, "stage2_filled": 0.0})
            plan["sell_intents"][0]["quantity"] = nl.stage_quantity(2, "stock", 1)
            plan["sell_intents"][1]["quantity"] = nl.stage_quantity(2, "stock", 2)
            c.execute(ref._TBL)
            c.execute("INSERT INTO nl1118_reference_positions(position_id,policy,market,frame,symbol,intent_json,updated_at) VALUES(?,?,?,?,?,?,?)",
                      (39, nl.POLICY, "stock", "day", "066970", json.dumps(plan), "x"))
            resting.place(c, 39, "stock", "066970", "day", "20261202193604", resting.amount(2), plan["first"], plan["second"], resting.amount(1), resting.amount(1), paper=True)
            self.assertTrue(G.resync_quantities(c, 39))
            fresh = ref._read(c, 39)
            self.assertEqual(fresh["qty0"], 7.0)
            self.assertEqual((fresh["sell_intents"][0]["quantity"], fresh["sell_intents"][1]["quantity"]), (3.0, 3.0))
            rows = c.execute("SELECT stage,order_qty,original_qty FROM nl1118_resting_sells WHERE position_id=39 ORDER BY stage").fetchall()
            self.assertEqual([(r["stage"], float(r["order_qty"]), float(r["original_qty"])) for r in rows], [(1, 3.0, 7.0), (2, 3.0, 7.0)])
            self.assertFalse(G.resync_quantities(c, 39))                       # nothing to do twice
            fresh["stage1_filled"] = 1.0
            ref._save(c, fresh)
            c.execute("UPDATE positions SET entry_qty=9,qty=9")
            self.assertFalse(G.resync_quantities(c, 39))                       # after a sale the plan is never rewritten


class _Lock:
    @contextlib.contextmanager
    def urgent(self):
        yield


class _Store:
    def __init__(self, path):
        self.path = path
        self.lock = _Lock()
        self.audits = []

    def connect(self):
        c = sqlite3.connect(self.path)
        c.row_factory = sqlite3.Row
        return c

    def audit(self, c, key, at, tf, code, category, payload):
        self.audits.append((key, category, payload))


class _Ctx:
    pass


class _Engine:
    def __init__(self, store):
        self.store = store
        self._execution_context = _Ctx()

    @staticmethod
    def _origin_venue(c, pid):
        return "KRX"


class _Runner:
    def __init__(self, engine):
        self.engine = engine
        self.changed = 0

    def _ledger_changed(self):
        self.changed += 1


class Replay(unittest.TestCase):
    def setUp(self):
        reset()
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = str(Path(self.tmp.name) / "d.sqlite3")
        c = sqlite3.connect(self.path)
        c.execute("""CREATE TABLE positions(id INTEGER PRIMARY KEY,code TEXT,tf TEXT,status TEXT,qty INTEGER,entry_qty INTEGER,entry_ts TEXT,exit_policy TEXT)""")
        c.execute("INSERT INTO positions VALUES(38,'090360','day','OPEN',4,7,'20261202164155','NEW_LEGACY_1118')")
        c.execute("CREATE TABLE bars(code TEXT,market TEXT,frame TEXT,ts TEXT,open INTEGER,high INTEGER,low INTEGER,close INTEGER,volume INTEGER,source TEXT)")
        c.execute(ref._TBL)
        c.execute("INSERT INTO nl1118_reference_positions(position_id,policy,market,frame,symbol,intent_json,updated_at) VALUES(?,?,?,?,?,?,?)",
                  (38, nl.POLICY, "stock", "day", "090360", json.dumps(plan_stage1()), "x"))
        c.commit()
        c.close()
        self.runner = _Runner(_Engine(_Store(self.path)))
        self.acts = []
        self.saved = ref._act, G._venue_ok

        def fake_act(engine, c, pos, minute, at):
            self.acts.append((int(pos["id"]), int(minute["close"]), at, getattr(engine._execution_context, "fill_method", None)))
            return pos

        ref._act = fake_act
        G._venue_ok = lambda engine, c, pos, venue, at: True
        self.addCleanup(lambda: (setattr(ref, "_act", self.saved[0]), setattr(G, "_venue_ok", self.saved[1])))
        G._book_probe = None

    def test_the_first_breaching_ring_print_is_booked_at_its_own_price_and_time(self):
        now = time.time()
        t = now - 120
        ripe = [(t, "KRX", 69000), (t + 1, "KRX", 68000), (t + 2, "KRX", 68100)]
        c = sqlite3.connect(self.path)
        c.execute("CREATE TABLE executions(position_id INTEGER,ts TEXT,side TEXT,fill_method TEXT)")
        c.execute("INSERT INTO executions VALUES(38,?, 'SELL', ?)", (G.stamp(t + 1), G.FILL_METHOD))     # what the unchanged _sell would have written
        c.commit()
        c.close()
        n = G.process_code(self.runner, "090360", ripe, [38])
        self.assertEqual(n, 1)
        self.assertEqual(self.acts, [(38, 68000, G.stamp(t + 1), G.FILL_METHOD)])
        self.assertEqual(self.runner.changed, 1)
        self.assertEqual(self.runner.engine.store.audits[0][1], "STOCK_AT_REMAINDER_REPLAY_V104")
        self.assertEqual(G._STATE["replays"], 1)

    def test_prints_the_live_path_already_evaluated_are_not_replayed(self):
        now = time.time()
        t = now - 120
        c = sqlite3.connect(self.path)
        plan = plan_stage1()
        plan["last_verified_tick_at"] = G.stamp(t + 5)            # the live path evaluated up to here
        c.execute("UPDATE nl1118_reference_positions SET intent_json=? WHERE position_id=38", (json.dumps(plan),))
        c.commit()
        c.close()
        self.assertEqual(G.process_code(self.runner, "090360", [(t, "KRX", 68000)], [38]), 0)
        self.assertEqual(self.acts, [])

    def test_no_breach_no_gate_no_booking(self):
        t = time.time() - 120
        self.assertEqual(G.process_code(self.runner, "090360", [(t, "KRX", 69500)], [38]), 0)
        self.assertEqual(self.acts, [])

    def test_a_completed_one_minute_bar_catches_up_after_a_blind_period(self):
        now = time.time()
        stamp_now = G.stamp(now)
        c = sqlite3.connect(self.path)
        c.execute("CREATE TABLE executions(position_id INTEGER,ts TEXT,side TEXT,fill_method TEXT)")
        plan = plan_stage1()
        plan["last_verified_tick_at"] = G.stamp(now - 600)
        c.execute("UPDATE nl1118_reference_positions SET intent_json=? WHERE position_id=38", (json.dumps(plan),))
        bar_ts = stamp_now[:8] + "100100"
        c.execute("INSERT INTO bars VALUES('090360','KOSPI','1m',?,68300,68300,67700,67800,1000,'KIWOOM_KA10080_1M_INDICATOR_ONLY')", (bar_ts,))
        c.execute("INSERT INTO executions VALUES(38,?, 'SELL', ?)", (bar_ts[:12] + "30", G.BAR_FILL_METHOD))
        c.commit()
        c.close()
        # the test must not depend on the wall clock: pretend it is 10:30 of that day
        fake_now = time.mktime(time.strptime(stamp_now[:8] + "103000", "%Y%m%d%H%M%S"))
        saved = G.stamp
        G.stamp = lambda t: saved(t) if t != fake_now else stamp_now[:8] + "103000"
        try:
            plan["last_verified_tick_at"] = stamp_now[:8] + "091000"
            c = sqlite3.connect(self.path)
            c.execute("UPDATE nl1118_reference_positions SET intent_json=? WHERE position_id=38", (json.dumps(plan),))
            c.commit()
            c.close()
            n = G.bar_catchup(self.runner, "090360", [38], fake_now)
        finally:
            G.stamp = saved
        self.assertEqual(n, 1)
        self.assertEqual(self.acts[0][1:], (68100, bar_ts[:12] + "30", G.BAR_FILL_METHOD))


if __name__ == "__main__":
    unittest.main()
