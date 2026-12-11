"""1.4.7 (owner 2026-12-08, HD건설기계 267270): split 60 / 25 / 15 %, and the ledger position set to 4 shares (once, at the real fill price)."""
import dataclasses
import tempfile
import unittest
from pathlib import Path

import gmo_d1_preplan_v097 as pre
import gmo_ledger_fix_v146 as fix
from sim_gmo_d1_v0470 import Sim, at, CODE as SIMCODE

APP = Path(__file__).resolve().parents[1] / "app/src/main"


class Split(unittest.TestCase):
    def test_fractions_and_the_owner_example(self):
        self.assertEqual(pre.LADDER_FRACTIONS, (0.60, 0.25, 0.15))
        rungs = pre.compute_ladder(82100, 500000, 0.00015, pre.LADDER_DROPS_OWNER_V105, True)
        self.assertEqual([r["budget_fraction"] for r in rungs], [0.60, 0.25, 0.15])
        self.assertEqual([r["price"] for r in rungs], [82100, 81600, 80400])
        self.assertEqual([r["quantity"] for r in rungs], [3, 1, 0])                       # 3 + 1 = the 4 shares of the 500,000 won limit
        for condition in (4930, 82100, 251000):
            r = pre.compute_ladder(condition, 400000, 0.00015)
            self.assertLessEqual(sum(x["quantity"] * x["price"] * 1.00015 for x in r), 400000 + 1e-6)

    def test_the_limit_is_not_fixed_it_follows_the_operation_settings(self):
        src = (APP / "python/gmo_d1_preplan_v097.py").read_text("utf8")
        self.assertNotIn("500000", src)
        self.assertIn("float(engine.cfg.seed)/max(1,int(engine.cfg.max_positions))", src)
        bridge = (APP / "python/android_operation_bridge.py").read_text("utf8")
        self.assertIn("eng.cfg=replace(eng.cfg,seed=float(seed+extra),max_positions=maxp,fraction_per_position=1.0/maxp)", bridge)


class LedgerFix(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.s = Sim(tmp.name, close=82000, open_=81900, ladder=True, legacy_geometry=False)
        self.addCleanup(self.s.close)
        eng = self.s.svc.engine
        eng.signals["267270"] = dataclasses.replace(eng.signals[SIMCODE], code="267270", name="HD건설기계")
        self.eng = eng
        self.s.clock.set(at(9, 10))
        # the real state of 12-08: rung 1 bought 1 share at 81,400 (limit 82,100), rung 2 waiting
        l1 = eng._order("267270", "BUY", "D+1_V097_KRX_L1", 82100, 82100, 1, at(9, 10).isoformat())
        l2 = eng._order("267270", "BUY", "D+1_V097_KRX_L2", 82100, 81600, 1, at(9, 10).isoformat())
        eng.fill(l1.id, 1, 81400.0, at(9, 10, 5).isoformat())
        self.entry = (fix.CODE, fix.ENTRY)
        fix.CODE, fix.ENTRY = "267270", at(9, 10).date().isoformat()
        self.addCleanup(lambda: (setattr(fix, "CODE", self.entry[0]), setattr(fix, "ENTRY", self.entry[1])))
        self.l1, self.l2 = l1, l2

    def test_position_becomes_four_shares_at_the_real_price_and_the_cash_follows(self):
        cash = self.eng.cash
        r = fix.apply(self.s.svc, at(9, 11))
        pos = self.eng.positions["267270"]
        self.assertEqual((pos.total_qty, pos.qty), (4, 4))
        self.assertAlmostEqual(pos.entry_price, 81400.0, places=6)                          # nothing invented: the real fill price
        self.assertAlmostEqual(cash - self.eng.cash, 3 * 81400.0 * (1 + self.eng.cfg.buy_fee), places=4)
        self.assertEqual((self.l1.filled, self.l2.filled), (3, 1))                           # 3 + 1: the new 60 / 25 % split of the 500,000 won limit
        self.assertEqual(sum(f["qty"] for f in self.eng.buy_fills if f["code"] == "267270"), 4)
        self.assertEqual(r["qty"], 4)
        self.assertTrue(any(fix.VERSION in str(x) for x in self.eng.audit))

    def test_one_run_only_and_no_open_rung_is_left(self):
        fix.apply(self.s.svc, at(9, 11))
        before = (self.eng.cash, self.eng.positions["267270"].total_qty, len(self.eng.buy_fills))
        again = fix.apply(self.s.svc, at(9, 12))
        self.assertEqual(again, {"skipped": "ALREADY_DONE"})
        self.assertEqual((self.eng.cash, self.eng.positions["267270"].total_qty, len(self.eng.buy_fills)), before)
        self.assertTrue(all(o.state not in ("OPEN", "NEW") for o in self.eng.orders.values() if o.code == "267270"))

    def test_nothing_happens_without_the_position(self):
        del self.eng.positions["267270"]
        self.assertIsNone(fix.apply(self.s.svc, at(9, 11)))
        self.assertEqual(sum(f["qty"] for f in self.eng.buy_fills if f["code"] == "267270"), 1)

    def test_wiring(self):
        rt = (APP / "python/android_runtime_v078.py").read_text("utf8")
        self.assertIn("_gmo_ledger_fix_v146.start()", rt)
        src = (APP / "python/gmo_ledger_fix_v146.py").read_text("utf8")
        self.assertIn("service._persist(True)", src)
        self.assertIn("shutil.copy2(state_path", src)


if __name__ == "__main__":
    unittest.main()
