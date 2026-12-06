"""1.3.8 (owner 2026-12-06: 'withdraw 20 %, refill at the month end'): the ledger of 1.3.3 .. 1.3.7 is migrated, a MONTH event with a refill is stored, the hub shows the savings."""
import sqlite3
import tempfile
import unittest
from pathlib import Path

import swap_engine_v133 as E
import swap_hub_v133 as H
import swap_ledger_v133 as LG


class Refill(unittest.TestCase):
    def test_the_constants_are_the_owner_rule(self):
        self.assertEqual(E.WITHDRAW, 0.20)
        self.assertTrue(E.REFILL)

    def test_an_old_ledger_without_the_refilled_column_is_migrated_and_keeps_its_rows(self):
        with tempfile.TemporaryDirectory() as root:
            path = LG.path_for(root)
            path.parent.mkdir(parents=True)
            old = sqlite3.connect(str(path))
            old.executescript("CREATE TABLE swap_state(key TEXT PRIMARY KEY, value TEXT NOT NULL);"
                              "CREATE TABLE swap_months(key TEXT PRIMARY KEY, pnl INTEGER NOT NULL, withdrawn INTEGER NOT NULL, base INTEGER NOT NULL, pool INTEGER NOT NULL);"
                              "INSERT INTO swap_months VALUES('2026-11', 100000, 30000, 2070000, 30000);")
            old.commit(); old.close()
            led = LG.Ledger(root)
            st = E.new_state()
            ok = led.apply(st, [{"type": "MONTH", "key": [2026, 12], "pnl": -20000, "withdrawn": 0, "refilled": 20000, "base": 2050000, "pool": 10000}])
            self.assertTrue(ok, led.last_error)
            led.close()
            cx = sqlite3.connect(str(path))
            rows = cx.execute("SELECT key, pnl, withdrawn, base, pool, refilled FROM swap_months ORDER BY key").fetchall()
            cx.close()
            self.assertEqual(rows, [("2026-11", 100000, 30000, 2070000, 30000, 0), ("2026-12", -20000, 0, 2050000, 10000, 20000)])

    def test_the_hub_shows_the_savings_and_the_two_totals(self):
        with tempfile.TemporaryDirectory() as root:
            led = LG.Ledger(root)
            st = E.new_state()
            b = E.Book(state=st["book"])
            b.enter("1", {"id": 1, "market": "KRW-A", "side": "LONG"})
            b.close(1, 25.0)
            out, back = b.close_month((2026, 11))
            ev = [{"type": "MONTH", "key": [2026, 11], "pnl": b.months[-1]["pnl"], "withdrawn": round(out), "refilled": round(back), "base": round(b.base), "pool": round(b.pool)}]
            b.enter("2", {"id": 2, "market": "KRW-B", "side": "LONG"})
            b.close(2, -2.5)
            out, back = b.close_month((2026, 12))
            ev.append({"type": "MONTH", "key": [2026, 12], "pnl": b.months[-1]["pnl"], "withdrawn": round(out), "refilled": round(back), "base": round(b.base), "pool": round(b.pool)})
            st["book"] = b.to_dict()
            self.assertTrue(led.apply(st, ev), led.last_error)
            led.close()
            rec = H.ledger_record(root)
            self.assertNotIn("load_diagnostic", rec)
            sw = rec["swap"]
            self.assertEqual(sw["withdrawn"], round(b.pool))
            self.assertEqual(sw["withdrawn_total"], 20000)
            self.assertEqual(sw["refilled_total"], round(b.months[-1]["refilled"]))
            self.assertEqual(sw["withdrawn_total"] - sw["refilled_total"], sw["withdrawn"])
            self.assertEqual([m["refilled"] for m in sw["months"]], [0, b.months[-1]["refilled"]])


if __name__ == "__main__":
    unittest.main()
