#!/usr/bin/env python3
"""1.0.6: the PJ전자 12-03 ladder is put into the ledger as the 0.5 % / 2 % rule would have made it - once, through the engine's own functions, quietly."""
import contextlib
import datetime as dt
import json
import sqlite3
import tempfile
import time
import unittest
from pathlib import Path

import gmo_ladder_repair_v105 as R
from projectgmo.engine import Engine, DSignal

KST = dt.timezone(dt.timedelta(hours=9))
CODE = "006140"
DAY = "2026-12-03"


class Service:
    def __init__(self, root, low=4840):
        self.engine = Engine()
        self.root = Path(root)
        self.state_path = self.root / "PROJECTGMO_V1.0_account_state.json"
        self.state_path.write_text("{}", encoding="utf-8")
        self.persisted = 0
        self.db = sqlite3.connect(":memory:")
        self.db.execute("CREATE TABLE gmo_daily_ohlc(code TEXT, event_date TEXT, trade_date TEXT, day_index INT, open INT, high INT, low INT, close INT, final INT, source TEXT, observed_at TEXT)")
        if low is not None:
            self.db.execute("INSERT INTO gmo_daily_ohlc VALUES(?,?,?,?,?,?,?,?,?,?,?)", (CODE, "2026-12-02", "20261203", 1, 4900, 5000, low, 4970, 1, "KIWOOM_KA10081_FINAL", "2026-12-04T10:51:24+09:00"))
        e = self.engine
        e.signals[CODE] = DSignal(code=CODE, name="피제이전자", market="KOSDAQ", event_date="2026-12-02", entry_date=DAY, event_close=4910, previous_close=4920,
                                  close_5_ago=4580, close_20_ago=4640, session_type="SHORT", foreign_net=3548, institution_net=12503, personal_net=-16161,
                                  previous_20_personal_net=[0] * 20, source="TEST")
        e.signal_scores[CODE] = 60
        at = DAY + "T09:05:35.305161+09:00"
        e._log(CODE, "GMO_D1_LADDER_V0510", "basis=EWY_ADJUSTED_D_CLOSE condition=4930 d_close=4910 ewy=0.4675 limit=400000 L1=4930/24(30%) L2=4880/28(35%) L3=4780/29(35%)", DAY + "T09:01:46+09:00")
        self.l1 = e._order(CODE, "BUY", "D+1_V097_KRX_L1", 4885, 4885, 24, at)
        self.l2 = e._order(CODE, "BUY", "D+1_V097_KRX_L2", 4885, 4880, 28, at)
        self.l3 = e._order(CODE, "BUY", "D+1_V097_KRX_L3", 4885, 4780, 29, at)
        e.used.add(CODE + "|" + DAY)
        e.fill(self.l1.id, 24, 4885.0, DAY + "T09:05:55.965164+09:00")
        e._log(CODE, "PAPER_BOOK_CONFIRMED_FILL_V0490", "D+1_V097_KRX_L1 BUY 24@4885; ask 4885->4885 size 83->83 gap 20.7s; NOT BROKER FILL", DAY + "T09:05:55.965164+09:00")

    def _persist(self, force=False):
        self.persisted += 1

    @contextlib.contextmanager
    def _db(self):
        yield self.db


def now(day="2026-12-04", hhmm="20:30"):
    return dt.datetime.fromisoformat("%sT%s:00+09:00" % (day, hhmm))


class Repair(unittest.TestCase):
    def setUp(self):
        R._STATE.update(thread=None, attempts=0, done=False, last=None)
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def test_pj_case_l2_is_bought_at_the_l1_price_and_l3_is_cancelled(self):
        s = Service(self.tmp.name)
        cash_before = s.engine.cash
        out = R.run_once(s, now())
        e = s.engine
        self.assertEqual(out[0]["rungs"], {"L1": 4930, "L2": 4905, "L3": 4830})
        self.assertEqual((s.l2.state, s.l2.filled, s.l2.limit), ("FILLED", 28, 4905))
        self.assertEqual(s.l3.state, "CANCELED")
        p = e.positions[CODE]
        self.assertEqual((p.qty, p.total_qty), (52, 52))
        self.assertAlmostEqual(p.entry_price, 4885.0)
        self.assertAlmostEqual(cash_before - e.cash, 28 * 4885 * (1 + e.cfg.buy_fee), places=3)
        self.assertAlmostEqual(p.cost_basis, 52 * 4885 * (1 + e.cfg.buy_fee), places=3)
        self.assertGreaterEqual(52 * 4885, 0.63 * 400000)
        self.assertEqual(s.persisted, 1)                                          # one atomic write by the service
        self.assertTrue((Path(self.tmp.name) / R.BACKUP_NAME).exists())            # the state file copy
        kinds = [a["kind"] for a in e.audit if a["code"] == CODE]
        self.assertIn(R.MARK, kinds)
        self.assertEqual(e.buy_fills[-1]["time"], DAY + "T09:05:55.965164+09:00")  # booked at the moment of the L1 fill, not "now"

    def test_it_runs_once_per_entry(self):
        s = Service(self.tmp.name)
        self.assertEqual(len(R.run_once(s, now())), 1)
        qty = s.engine.positions[CODE].qty
        self.assertEqual(R.run_once(s, now()), [])
        self.assertEqual(s.engine.positions[CODE].qty, qty)

    def test_l3_is_filled_at_its_rung_price_when_the_final_low_touched_it(self):
        s = Service(self.tmp.name, low=4825)
        R.run_once(s, now())
        self.assertEqual((s.l3.state, s.l3.filled, s.l3.limit), ("FILLED", int(0.35 * 400000 / (4830 * (1 + s.engine.cfg.buy_fee))), 4830))
        self.assertIn(4830.0, {f["price"] for f in s.engine.buy_fills})

    def test_without_the_final_low_l3_is_left_alone_not_guessed(self):
        s = Service(self.tmp.name, low=None)
        out = R.run_once(s, now())
        self.assertEqual(s.l3.state, "NEW")
        self.assertIn("NO_FINAL_LOW_IN_THE_LEDGER", json.dumps(out))

    def test_l2_is_limited_by_the_displayed_ask_size_left_and_by_cash(self):
        s = Service(self.tmp.name)
        for a in s.engine.audit:                                                    # the ask size was only 40: 16 left after L1
            if a["kind"] == "PAPER_BOOK_CONFIRMED_FILL_V0490":
                a["detail"] = a["detail"].replace("size 83->83", "size 40->40")
        R.run_once(s, now())
        self.assertEqual(s.l2.filled, 16)
        s2 = Service(tempfile.mkdtemp())
        s2.engine.cash = 10000.0
        R.run_once(s2, now())
        self.assertEqual(s2.l2.filled, int(10000 // (4885 * (1 + s2.engine.cfg.buy_fee))))

    def test_nothing_happens_without_ledger_evidence_or_on_the_entry_day_itself(self):
        s = Service(self.tmp.name)
        self.assertEqual(R.candidates(s.engine, DAY), [])                           # D+1 not over yet
        s.engine.audit[:] = [a for a in s.engine.audit if a["kind"] != "GMO_D1_LADDER_V0510"]
        self.assertEqual(R.run_once(s, now())[0]["skipped"], "NO_LADDER_RECORD")
        self.assertEqual(s.l2.state, "NEW")

    def test_a_sold_or_exiting_position_is_never_topped_up_or_reopened(self):
        s = Service(self.tmp.name)
        s.engine.positions[CODE].first_filled_qty = 5                                # an exit has started
        out = R.run_once(s, now())
        self.assertEqual(out[0]["skipped"], "POSITION_NOT_UNTOUCHED")
        self.assertEqual((s.l2.state, s.engine.positions[CODE].qty), ("NEW", 24))
        s2 = Service(tempfile.mkdtemp())
        del s2.engine.positions[CODE]                                                # sold and gone
        out = R.run_once(s2, now())
        self.assertEqual(out[0]["skipped"], "POSITION_NOT_UNTOUCHED")
        self.assertNotIn(CODE, s2.engine.positions)
        self.assertEqual(R.candidates(s2.engine, "2026-12-04"), [])                  # the marker keeps it from coming back

    def test_the_regular_session_is_never_used(self):
        self.assertTrue(R._in_regular_session(now("2026-12-04", "10:00")))
        self.assertFalse(R._in_regular_session(now("2026-12-04", "20:30")))
        self.assertFalse(R._in_regular_session(now("2026-12-05", "10:00")))         # Saturday

    def test_the_engine_lock_is_released_and_a_failure_does_not_leave_it_held(self):
        s = Service(self.tmp.name)
        s.db.close()                                                                 # the day-low read fails
        R.run_once(s, now())                                                         # no exception: L3 is left
        self.assertTrue(s.engine._lock.acquire(blocking=False))
        s.engine._lock.release()
        t0 = time.perf_counter()
        R.run_once(Service(tempfile.mkdtemp()), now())
        self.assertLess(time.perf_counter() - t0, 1.0)                              # a few milliseconds of work, no loop over history


if __name__ == "__main__":
    unittest.main()
