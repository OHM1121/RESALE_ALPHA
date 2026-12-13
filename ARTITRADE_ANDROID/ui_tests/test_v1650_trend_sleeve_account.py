"""1.6.5: the third sleeve (gated coin MarketTrend) uses the ONE 마켓패닉 account: cap, one coin, cash, size, equity and the screen record."""
import json
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

PY = Path(__file__).resolve().parents[1] / "app" / "src" / "main" / "python"
sys.path.insert(0, str(PY))
import market_panic_engine_v159 as E  # noqa: E402
import market_panic_ledger_v159 as LG  # noqa: E402
import panic_account_v164 as PA  # noqa: E402

SCHEMA = """
CREATE TABLE positions(id INTEGER PRIMARY KEY, tf TEXT, symbol TEXT, name TEXT, entry_at TEXT, entry REAL, qty0 REAL, qty REAL, entry_fee INTEGER, mark REAL, status TEXT,
  execution_mode TEXT, broker_order_id TEXT, bar_key TEXT, payload TEXT, updated_at TEXT);
CREATE TABLE executions(id INTEGER PRIMARY KEY, event_key TEXT, position_id INTEGER, tf TEXT, symbol TEXT, at TEXT, side TEXT, qty REAL, price REAL, fees INTEGER, tax INTEGER,
  net_pnl INTEGER, cash_after INTEGER, execution_mode TEXT, broker_order_id TEXT, reason TEXT);
"""


def make_wallet(root):
    d = Path(root) / "coin" / "trend"
    d.mkdir(parents=True, exist_ok=True)
    cx = sqlite3.connect(str(d / "market_trend_wallet_v054.sqlite3"))
    cx.executescript(SCHEMA)
    flagged = json.dumps({"mt_v161": True, "market": "coin"})
    plain = json.dumps({"market": "coin"})
    # 1: sleeve, open (200,000원 worth), 2: sleeve, closed with +5,000원, 3: NOT the sleeve (an old MarketTrend position)
    cx.execute("INSERT INTO positions VALUES(1,'30m','KRW-AAA','KRW-AAA','2026-12-13T09:00:00+09:00',100.0,1990.0,1990.0,100,101.0,'TREND_OPEN','PAPER','','k1',?, 'x')", (flagged,))
    cx.execute("INSERT INTO positions VALUES(2,'60m','KRW-BBB','KRW-BBB','2026-12-12T09:00:00+09:00',50.0,3980.0,0.0,100,52.0,'CLOSED','PAPER','','k2',?, 'x')", (flagged,))
    cx.execute("INSERT INTO positions VALUES(3,'30m','KRW-CCC','KRW-CCC','2026-12-10T09:00:00+09:00',10.0,100.0,100.0,5,10.0,'TREND_OPEN','PAPER','','k3',?, 'x')", (plain,))
    rows = [(1, "BUY", 1990.0, 100.0, 100, 0, "MARKET_TREND_RSI20_BUY"), (2, "BUY", 3980.0, 50.0, 100, 0, "MARKET_TREND_RSI20_BUY"),
            (2, "SELL", 3980.0, 52.0, 100, 5000, "MT_TP1"), (3, "SELL", 50.0, 10.0, 1, 999, "MT_TP1")]
    for i, (pid, side, qty, price, fees, pnl, reason) in enumerate(rows, 1):
        cx.execute("INSERT INTO executions VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", (i, "e%d" % i, pid, "30m", "KRW-X", "2026-12-12T10:00:00+09:00", side, qty, price, fees, 0, pnl, 0, "PAPER", "", reason))
    cx.commit()
    cx.close()


class Account(unittest.TestCase):
    def test_only_the_flagged_positions_are_the_sleeve(self):
        with tempfile.TemporaryDirectory() as td:
            make_wallet(td)
            b = PA.trend_book(td)
            self.assertEqual([p["market"] for p in b["open"]], ["KRW-AAA"])
            self.assertEqual([p["market"] for p in b["closed"]], ["KRW-BBB"])
            self.assertEqual(b["realized"], 5000)                              # the old MarketTrend position's +999 is not counted
            self.assertAlmostEqual(b["open"][0]["cost_open"], 1990.0 * 100.0 + 100, places=3)
            s = PA.trend_summary(td)
            self.assertEqual(s["realized"], 5000)
            self.assertEqual(s["open"][0]["market"], "KRW-AAA")
        self.assertEqual(PA.trend_book("/nonexistent-root-1650"), {"open": [], "closed": [], "rows": [], "realized": 0})

    def test_the_engine_counts_the_sleeve_in_cap_coin_cash_and_equity(self):
        st = E.new_state()
        self.assertEqual(E.room(st, "TREND", "KRW-AAA"), (True, 200_000))
        st["trend"] = {"open": [{"market": "KRW-AAA", "cost": 200_000}], "realized": 50_000}
        self.assertEqual(E.equity(st), 2_050_000)
        self.assertEqual(E.room(st, "PANIC", "KRW-AAA"), (False, "HELD"))            # one position per coin across the sleeves
        ok, cost = E.room(st, "REL", "KRW-ZZZ")
        self.assertTrue(ok)
        self.assertEqual(cost, round(0.15 * 2_050_000))                              # sizes follow the equity that includes the sleeve's profit
        st["trend"]["open"] = [{"market": "KRW-T%d" % i, "cost": 1000} for i in range(E.CAP)]
        self.assertEqual(E.room(st, "TREND", "KRW-NEW"), (False, "CAP"))
        st["trend"]["open"] = [{"market": "KRW-T1", "cost": 1_900_000}]
        self.assertEqual(E.room(st, "REL", "KRW-NEW"), (False, "CASH"))

    def test_room_for_trend_reads_the_panic_ledger_and_the_wallet(self):
        with tempfile.TemporaryDirectory() as td:
            make_wallet(td)
            lg = LG.Ledger(td)
            st = E.new_state()
            st["open"] = [{"id": 1, "sleeve": "PANIC", "market": "KRW-PPP", "entry_day": 1, "entry": 1.0, "qty": 1.0, "cost": 200_000, "peak": None, "days": 0, "limit": 1.0}]
            self.assertTrue(lg.apply(st, []))
            self.assertEqual(PA.room_for_trend(td, "KRW-PPP"), (False, "HELD"))        # held by 패닉
            self.assertEqual(PA.room_for_trend(td, "KRW-AAA"), (False, "HELD"))        # held by the sleeve itself
            ok, cost = PA.room_for_trend(td, "KRW-NEW")
            self.assertTrue(ok)
            self.assertEqual(cost, round(0.10 * (2_000_000 + 5000)))                   # the sleeve's closed +5,000원 is in the equity
            lg.close()

    def test_the_screen_record_lists_and_sums_the_sleeve(self):
        with tempfile.TemporaryDirectory() as td:
            make_wallet(td)
            lg = LG.Ledger(td)
            st = E.new_state()
            self.assertTrue(lg.apply(st, [{"type": "ORDER", "id": 1, "side": "PANIC", "market": "KRW-PPP", "signal_day": 1, "valid_day": 2, "limit": 1.0, "rsi": -0.25},
                                          {"type": "ENTRY", "id": 1, "side": "PANIC", "market": "KRW-PPP", "day": 2, "price": 1.0, "size": 200_000, "limit": 1.0, "rsi": -0.25},
                                          {"type": "EXIT", "id": 1, "day": 3, "price": 1.1, "kind": "TRAIL", "net_pct": 10.0, "pnl": 20_000}]))
            rec = LG.ledger_record(td)
            self.assertEqual(rec["realized_pnl"], 25_000)                                # 20,000원 (패닉) + 5,000원 (sleeve)
            self.assertEqual(rec["positions_count"], 1)
            self.assertEqual(rec["positions"][0]["rule_title"], "마켓패닉(롱)")
            self.assertEqual(rec["positions"][0]["market"], "KRW-AAA")
            self.assertEqual(rec["panic"]["trend_open"], 1)
            self.assertEqual(rec["panic"]["trend_realized"], 5000)
            self.assertTrue(any(e["rule_title"] == "마켓패닉(롱)" for e in rec["executions"]))
            self.assertEqual(rec["performance_by_frame"]["day"]["closed_count"], 2)    # one 패닉 trade + one sleeve trade
            self.assertEqual(rec["win_rate"], 100.0)
            lg.close()


class Wiring(unittest.TestCase):
    def test_runtime_injects_the_sleeve_book_and_the_wallet_takes_the_budget(self):
        rt = (PY / "market_panic_v159.py").read_text("utf8")
        self.assertIn("state[\"trend\"] = _pa.trend_summary(root)", rt)
        w = (PY / "market_trend_wallet_v054.py").read_text("utf8")
        self.assertIn("_g161.peek_budget(market,frame,symbol)", w)
        self.assertIn("budget=min(int(r['cash']),int(_ov))", w)
        g = (PY / "mt_sleeve_gate_v161.py").read_text("utf8")
        self.assertIn("def peek_budget(", g)


if __name__ == "__main__":
    unittest.main()
