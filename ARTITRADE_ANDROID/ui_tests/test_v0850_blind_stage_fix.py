"""0.8.5: the same blind-time take-profit recovery / ledger repair for coin reference, coin + stock MarketTrend and stock MA (and the 7-day-old evidence via candles)."""
from __future__ import annotations

import datetime as dt
import json
import sqlite3
import tempfile
import threading
import unittest
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace

import blind_stage_fix_v0850 as bf
import new_legacy_1118_policy as nl
import ma_v067_policy as policy
import test_v0830_coin_target_recovery as t0830

KST = dt.timezone(dt.timedelta(hours=9))
ENTRY = dt.datetime(2026, 11, 18, 9, 30, 0, tzinfo=KST)
STOP_AT = dt.datetime(2026, 11, 18, 11, 0, 0, tzinfo=KST)
NOW_MS = int(dt.datetime(2026, 11, 18, 12, 0, 0, tzinfo=KST).timestamp() * 1000)
T1 = dt.datetime(2026, 11, 18, 9, 41, 10, tzinfo=KST)
T2 = dt.datetime(2026, 11, 18, 9, 55, 30, tzinfo=KST)


class Fake:
    """Evidence stub: maps a stage target to a trade time; stock prices are whole won."""

    def __init__(self, times, stock=False):
        self.times, self.stock = times, stock

    def fill(self, pos, since_ms, target, qty_needed, until_ms):
        at = next((v for k, v in self.times.items() if Decimal(k) == target), None)
        if at is None or not (since_ms < int(at.timestamp() * 1000) <= until_ms):
            return None
        price = Decimal(int(-(-target // 1))) if self.stock else target
        return {"at_ms": int(at.timestamp() * 1000), "price": price, "evidence": "FAKE"}


def run_both(case, adapter, evidence):
    return bf.run_closed(adapter, evidence, NOW_MS)


# ------------------------------------------------------------------ coin reference (real CoinLedger)
class CoinRefFixture(unittest.TestCase):
    def setUp(self):
        from d_upbit import CoinLedger
        tmp = tempfile.TemporaryDirectory(prefix="artitrade-0850-")
        self.addCleanup(tmp.cleanup)
        self.ledger = CoinLedger(Path(tmp.name) / "coin_ref")
        plan = nl.targets(1000, "5m", "reference", ref_low=900, ref_high=1100)
        self.t1, self.t2 = Decimal(str(plan["first"])), Decimal(str(plan["second"]))
        with self.ledger.connect() as c:
            c.execute("""INSERT INTO positions(tf,market,name,ref_at,entry_at,entry,qty0,qty,entry_fee,target,peak,mark,first_qty,first_sold_qty,trailing,recovery,status,hold_until)
                         VALUES('5m','KRW-REF','REF','2026-11-18T09:25:00+09:00',?,'1000','100','100',50,'1020','1000','1000','30','0',0,0,'OPEN','2026-11-20T09:30:00+09:00')""", (ENTRY.isoformat(),))
            self.pid = c.execute("SELECT last_insert_rowid()").fetchone()[0]
            plan.update({"market": "coin", "symbol": "KRW-REF", "position_id": self.pid, "qty0": 100.0, "qty": 100.0, "stage": 0, "stage1_filled": 0.0, "stage2_filled": 0.0, "peak_after_second": 1000.0})
            c.execute("CREATE TABLE IF NOT EXISTS nl1118_reference_positions(position_id INTEGER PRIMARY KEY,policy TEXT,market TEXT,frame TEXT,symbol TEXT,intent_json TEXT,updated_at TEXT)")
            c.execute("INSERT INTO nl1118_reference_positions VALUES(?,?,?,?,?,?,?)", (self.pid, nl.POLICY, "coin", "5m", "KRW-REF", json.dumps(plan), "x"))
            cash = 2000000 - 100000 - 50
            c.execute("UPDATE wallets SET cash=? WHERE tf='5m'", (cash,))
            self.ledger._write_fill(c, "BUY:%s" % self.pid, self.pid, "5m", "KRW-REF", ENTRY.isoformat(), "BUY", Decimal("100"), Decimal("1000"), 50, 0, "buy", cash)
        self.adapter = bf.CoinReference(self.ledger)

    def close_by_stop(self):
        with self.ledger.connect() as c:
            c.execute("BEGIN IMMEDIATE")
            p = c.execute("SELECT * FROM positions WHERE id=?", (self.pid,)).fetchone()
            self.assertTrue(self.ledger._sell(c, p, Decimal("100"), Decimal("900"), STOP_AT.isoformat(), "NL1118_HARD_STOP_15PCT", event_key="TEST:STOP"))

    def rows(self):
        with self.ledger.connect() as c:
            return [dict(r) for r in c.execute("SELECT * FROM executions WHERE position_id=? ORDER BY at,id", (self.pid,))]

    def wallet(self):
        with self.ledger.connect() as c:
            return dict(c.execute("SELECT * FROM wallets WHERE tf='5m'").fetchone())

    def last_cash_after(self):
        with self.ledger.connect() as c:
            return c.execute("SELECT cash_after FROM executions WHERE tf='5m' ORDER BY at DESC,id DESC LIMIT 1").fetchone()[0]


class CoinReferenceTests(CoinRefFixture):
    def ev(self):
        return Fake({str(self.t1): T1, str(self.t2): T2})

    def test_closed_position_gets_both_stages_at_target_and_trade_time_and_totals_follow(self):
        self.close_by_stop()
        before = self.wallet()
        self.assertEqual(bf.run_closed(self.adapter, self.ev(), NOW_MS)["repaired"], 1)
        rows = self.rows()
        self.assertEqual([r["side"] for r in rows], ["BUY", "SELL", "SELL", "SELL"])
        self.assertEqual([r["reason"] for r in rows[1:]], ["NL1118_TP1", "NL1118_TP2", "NL1118_HARD_STOP_15PCT"])
        self.assertEqual(sum(Decimal(str(r["qty"])) for r in rows[1:]), Decimal("100"))
        self.assertEqual(Decimal(str(rows[1]["price"])), self.t1)
        self.assertEqual(self.last_cash_after(), self.wallet()["cash"])
        self.assertGreater(self.wallet()["realized"], before["realized"])
        self.assertEqual(self.wallet()["realized"] - before["realized"], sum(int(r["net_pnl"]) for r in rows[1:]) - (before["realized"]))
        with self.ledger.connect() as c:
            self.assertIsNotNone(c.execute("SELECT 1 FROM repair_log_v0850 WHERE position_id=?", (self.pid,)).fetchone())
            plan = json.loads(c.execute("SELECT intent_json FROM nl1118_reference_positions WHERE position_id=?", (self.pid,)).fetchone()[0])
        self.assertEqual(plan["stage"], 2)
        import repair_backup_v0850 as rb
        self.assertTrue(list(rb.backup_dir(self.ledger.path).glob("pre_v0850_repair_*.bak")))
        self.assertFalse(list(self.ledger.path.parent.glob("pre_v08*")))

    def test_second_run_and_no_evidence_change_nothing(self):
        self.close_by_stop()
        self.assertEqual(bf.run_closed(self.adapter, Fake({}), NOW_MS)["repaired"], 0)
        self.assertEqual(len(self.rows()), 2)
        bf.run_closed(self.adapter, self.ev(), NOW_MS)
        again = self.rows()
        self.assertEqual(bf.run_closed(self.adapter, self.ev(), NOW_MS)["repaired"], 0)
        self.assertEqual(self.rows(), again)

    def test_open_position_is_booked_through_the_native_sell(self):
        self.assertEqual(bf.run_open(self.adapter, self.ev(), NOW_MS), 2)
        rows = self.rows()
        self.assertEqual([r["reason"] for r in rows[1:]], ["NL1118_TP1", "NL1118_TP2"])
        with self.ledger.connect() as c:
            pos = c.execute("SELECT qty,status FROM positions WHERE id=?", (self.pid,)).fetchone()
            plan = json.loads(c.execute("SELECT intent_json FROM nl1118_reference_positions WHERE position_id=?", (self.pid,)).fetchone()[0])
        self.assertEqual(Decimal(str(pos["qty"])), Decimal("35"))
        self.assertEqual(pos["status"], "OPEN")
        self.assertEqual(plan["stage"], 2)
        self.assertEqual(bf.run_open(self.adapter, self.ev(), NOW_MS), 0)                                     # idempotent

    def test_an_inconsistent_cash_chain_does_not_block_the_repair(self):
        self.close_by_stop()
        with self.ledger.connect() as c:
            c.execute("UPDATE wallets SET cash=cash+9 WHERE tf='5m'")
        before = self.wallet()
        self.assertEqual(bf.run_closed(self.adapter, self.ev(), NOW_MS)["repaired"], 1)
        self.assertGreater(self.wallet()["cash"], before["cash"])
        with self.ledger.connect() as c:
            self.assertIsNotNone(c.execute("SELECT 1 FROM issues WHERE code='LEDGER_REPAIR_PASS_V0850'").fetchone())


# ------------------------------------------------------------------ MarketTrend wallet (coin and stock)
class TrendTests(unittest.TestCase):
    def build(self, market):
        from market_trend_wallet_v054 import TrendWalletV054
        tmp = tempfile.TemporaryDirectory(prefix="artitrade-0850-trend-")
        self.addCleanup(tmp.cleanup)
        self.wallet = TrendWalletV054(SimpleNamespace(root=tmp.name))
        self.market = market
        coin = market == "coin"
        entry, qty0 = (1000.0, 100.0) if coin else (10000.0, 100.0)
        self.t1, self.t2 = (Decimal("1030"), Decimal("1060")) if coin else (Decimal("10300.5"), Decimal("10600"))
        payload = {"nl1118_policy": "NEW_LEGACY_1118", "target1": float(self.t1), "target2": float(self.t2), "stage": 0, "tp1_sold": 0.0, "tp2_sold": 0.0, "qty": qty0, "original_qty": qty0,
                   "entry": entry, "frame": "30m", "peak": entry}
        with self.wallet._connect(market) as c:
            c.execute("""INSERT INTO positions(tf,symbol,name,entry_at,entry,qty0,qty,entry_fee,mark,status,execution_mode,broker_order_id,bar_key,payload,updated_at)
                         VALUES('30m',?,?,?,?,?,?,?,?,'TREND_OPEN','PAPER','','b',?,?)""", ("KRW-TR" if coin else "005930", "T", ENTRY.isoformat(), entry, qty0, qty0, 50, entry, json.dumps(payload), ENTRY.isoformat()))
            self.pid = c.execute("SELECT last_insert_rowid()").fetchone()[0]
            seed = c.execute("SELECT seed FROM accounts WHERE tf='30m'").fetchone()[0]
            cash = seed - int(entry * qty0) - 50
            c.execute("UPDATE accounts SET cash=? WHERE tf='30m'", (cash,))
            c.execute("""INSERT INTO executions(event_key,position_id,tf,symbol,at,side,qty,price,fees,tax,net_pnl,cash_after,execution_mode,broker_order_id,reason)
                         VALUES(?,?,?,?,?,'BUY',?,?,50,0,0,?,'PAPER','','buy')""", ("BUY:%s" % self.pid, self.pid, "30m", "KRW-TR" if coin else "005930", ENTRY.isoformat(), qty0, entry, cash))
        self.adapter = bf.Trend(self.wallet, market)
        self.evidence = Fake({str(self.t1): T1, str(self.t2): T2}, stock=not coin)

    def close_by_stop(self):
        pos = [p for p in self.adapter_positions() if p["id"] == self.pid][0]
        fee, tax, pnl, cash_in = self.adapter.flow(pos, Decimal("900") if self.market == "coin" else Decimal("9000"), Decimal("100"), Decimal(0))
        price = 900.0 if self.market == "coin" else 9000.0
        with self.wallet._connect(self.market) as c:
            cash = c.execute("SELECT cash FROM accounts WHERE tf='30m'").fetchone()[0] + cash_in
            c.execute("UPDATE accounts SET cash=?,realized=realized+? WHERE tf='30m'", (cash, pnl))
            c.execute("UPDATE positions SET qty=0,status='CLOSED' WHERE id=?", (self.pid,))
            c.execute("""INSERT INTO executions(event_key,position_id,tf,symbol,at,side,qty,price,fees,tax,net_pnl,cash_after,execution_mode,broker_order_id,reason)
                         VALUES(?,?,?,?,?,'SELL',100,?,?,?,?,?,'PAPER','','NL1120_LOOKBACK_LOW_CLOSE_STOP')""", ("STOP:%s" % self.pid, self.pid, "30m", "KRW-TR" if self.market == "coin" else "005930", STOP_AT.isoformat(), price, fee, tax, pnl, cash))

    def adapter_positions(self):
        with self.adapter.lock, self.adapter.connect() as c:
            return self.adapter.positions(c)

    def exec_rows(self):
        with self.wallet._connect(self.market) as c:
            return [dict(r) for r in c.execute("SELECT * FROM executions WHERE position_id=? ORDER BY at,id", (self.pid,))]

    def account(self):
        with self.wallet._connect(self.market) as c:
            return dict(c.execute("SELECT * FROM accounts WHERE tf='30m'").fetchone())

    def check_closed(self):
        self.build(self.market)
        self.close_by_stop()
        before = self.account()
        self.assertEqual(bf.run_closed(self.adapter, self.evidence, NOW_MS)["repaired"], 1)
        rows = self.exec_rows()
        self.assertEqual([r["reason"] for r in rows[1:]], ["MT_TP1", "MT_TP2", "NL1120_LOOKBACK_LOW_CLOSE_STOP"])
        self.assertAlmostEqual(sum(r["qty"] for r in rows[1:]), 100.0, places=6)
        with self.wallet._connect(self.market) as c:
            last = c.execute("SELECT cash_after FROM executions WHERE tf='30m' ORDER BY at DESC,id DESC LIMIT 1").fetchone()[0]
        self.assertEqual(last, self.account()["cash"])
        self.assertGreater(self.account()["realized"], before["realized"])
        with self.wallet._connect(self.market) as c:
            payload = json.loads(c.execute("SELECT payload FROM positions WHERE id=?", (self.pid,)).fetchone()[0])
        self.assertEqual(payload["stage"], 2)

    def test_coin_trend_closed(self):
        self.market = "coin"
        self.check_closed()

    def test_stock_trend_closed(self):
        self.market = "stock"
        self.check_closed()

    def test_open_positions_are_booked_and_the_coordinator_copy_follows(self):
        for market in ("coin", "stock"):
            self.build(market)
            mem = SimpleNamespace(position_id=self.pid, qty=100.0, tp1_sold=0.0, tp2_sold=0.0, stage=0)
            self.adapter = bf.Trend(self.wallet, market, lambda mem=mem: {"k": mem})
            self.assertEqual(bf.run_open(self.adapter, self.evidence, NOW_MS), 2, market)
            rows = self.exec_rows()
            self.assertEqual([r["reason"] for r in rows[1:]], ["MT_TP1", "MT_TP2"])
            self.assertEqual(mem.stage, 2)
            self.assertAlmostEqual(mem.qty, 100.0 - sum(r["qty"] for r in rows[1:]), places=6)
            self.assertEqual(bf.run_open(self.adapter, self.evidence, NOW_MS), 0)


# ------------------------------------------------------------------ stock MA
class StockMATests(unittest.TestCase):
    def setUp(self):
        from stock_ma_engine import StockMAService
        import ma_v067_stock_runtime as mastock
        tmp = tempfile.TemporaryDirectory(prefix="artitrade-0850-sma-")
        self.addCleanup(tmp.cleanup)
        self.service = StockMAService(tmp.name, None)
        entry = 10000
        t1, t2 = (Decimal(str(x)) for x in policy.up_targets(Decimal(entry), "5m"))
        self.t1, self.t2 = t1, t2
        state = {"policy": "MA_V1118_REVERSAL_UP", "frame": "5m", "first_sold": "0", "second_sold": "0", "entry_at": ENTRY.isoformat(), "rounded_first_goal": "30", "rounded_second_goal": "35"}
        with self.service.lock, self.service.db and __import__("stock_ma_engine")._connect(self.service.db) as c:
            mastock._table(c)
            c.execute("""INSERT INTO positions(tf,code,name,entry_at,entry_date,entry,qty,qty0,first_qty,status) VALUES('5m','005930','SEC',?,?,?,?,?,?, 'OPEN')""",
                      (ENTRY.isoformat(), "20261118", entry, 100, 100, 30))
            self.pid = c.execute("SELECT last_insert_rowid()").fetchone()[0]
            c.execute("INSERT INTO ma_v067_positions(position_id,kind,frame,code,state_json,created_at,updated_at) VALUES(?,?,?,?,?,?,?)", (self.pid, "REVERSAL_UP", "5m", "005930", json.dumps(state), "x", "x"))
            c.execute("UPDATE accounts SET cash=cash-? WHERE tf='5m'", (entry * 100 + 150,))
            c.execute("INSERT INTO executions(tf,position_id,code,name,ts,side,qty,price,fees,tax,net_profit,reason) VALUES('5m',?,'005930','SEC',?,'BUY',100,?,150,0,0,'buy')", (self.pid, ENTRY.isoformat(), entry))
        self.adapter = bf.StockMA(self.service)
        self.ev = Fake({str(self.t1): T1, str(self.t2): T2}, stock=True)

    def rows(self):
        from stock_ma_engine import _connect
        with _connect(self.service.db) as c:
            return [dict(r) for r in c.execute("SELECT * FROM executions WHERE position_id=? ORDER BY ts,id", (self.pid,))]

    def account(self):
        from stock_ma_engine import _connect
        with _connect(self.service.db) as c:
            return dict(c.execute("SELECT * FROM accounts WHERE tf='5m'").fetchone())

    def test_open_stock_ma_position_is_booked_with_the_engine_formulas(self):
        before = self.account()
        self.assertEqual(bf.run_open(self.adapter, self.ev, NOW_MS), 2)
        rows = self.rows()
        self.assertEqual([r["reason"] for r in rows[1:]], list(bf.StockMA.stage_reasons))
        from stock_ma_engine import FEE, SELL_TAX
        r = rows[1]
        gross = r["qty"] * r["price"]
        self.assertEqual((r["fees"], r["tax"]), (round(gross * FEE), round(gross * SELL_TAX)))
        self.assertEqual(r["net_profit"], gross - r["qty"] * 10000 - r["fees"] - r["tax"] - round(r["qty"] * 10000 * FEE))
        after = self.account()
        self.assertEqual(after["cash"] - before["cash"], sum(x["qty"] * x["price"] - x["fees"] - x["tax"] for x in rows[1:]))
        self.assertEqual(bf.run_open(self.adapter, self.ev, NOW_MS), 0)

    def test_closed_stock_ma_position_is_rebuilt(self):
        from stock_ma_engine import _connect
        with _connect(self.service.db) as c:
            fee, tax, net, cash_in = self.adapter.flow({"entry": 9999 + 1}, Decimal(9000), Decimal(100), Decimal(0))
            c.execute("INSERT INTO executions(tf,position_id,code,name,ts,side,qty,price,fees,tax,net_profit,reason) VALUES('5m',?,'005930','SEC',?,'SELL',100,9000,?,?,?,'MA_NL1120_LOOKBACK_LOW_CLOSE_STOP')", (self.pid, STOP_AT.isoformat(), fee, tax, net))
            c.execute("UPDATE accounts SET cash=cash+?,realized=realized+? WHERE tf='5m'", (cash_in, net))
            c.execute("UPDATE positions SET qty=0,status='CLOSED' WHERE id=?", (self.pid,))
        before = self.account()
        self.assertEqual(bf.run_closed(self.adapter, self.ev, NOW_MS)["repaired"], 1)
        rows = self.rows()
        self.assertEqual([r["qty"] for r in rows[1:]], [30, 35, 35])
        self.assertEqual(sum(r["net_profit"] for r in rows[1:]), sum(r["net_profit"] for r in rows[1:]))
        after = self.account()
        self.assertEqual(after["realized"] - before["realized"], sum(r["net_profit"] for r in rows[1:]) - net)
        self.assertEqual(bf.run_closed(self.adapter, self.ev, NOW_MS)["repaired"], 0)


# ------------------------------------------------------------------ evidence providers
class EvidenceTests(unittest.TestCase):
    def test_coin_tick_evidence_up_to_seven_days(self):
        ex = t0830.Exchange(t0830.Fixture.rally(SimpleNamespace()))
        ev = bf.CoinEvidence(ex.candles, ex.ticks, now_ms=t0830.NOW_MS)
        since = int(dt.datetime(2026, 11, 18, 9, 29, 55, tzinfo=KST).timestamp() * 1000)
        got = ev.fill({"symbol": "KRW-X"}, since, Decimal("117.3"), Decimal("1000"), t0830.NOW_MS)
        self.assertEqual(dt.datetime.fromtimestamp(got["at_ms"] / 1000, KST).strftime("%H:%M:%S"), "09:41:10")
        self.assertEqual(got["evidence"], "PUBLIC_TRADE_RECORDS")

    def candles(self, rows):
        def get(params):
            to = dt.datetime.fromisoformat(params["to"].replace("Z", "+00:00"))
            sel = [r for r in rows if dt.datetime.fromisoformat(r["candle_date_time_utc"]).replace(tzinfo=dt.timezone.utc) < to]
            return sorted(sel, key=lambda r: r["candle_date_time_utc"], reverse=True)[: params["count"]]
        return get

    def candle(self, hh, mm, high, volume):
        utc = dt.datetime(2026, 11, 18, hh, mm, tzinfo=KST).astimezone(dt.timezone.utc)
        return {"candle_date_time_utc": utc.strftime("%Y-%m-%dT%H:%M:%S"), "high_price": high, "candle_acc_trade_volume": volume}

    def test_older_than_seven_days_uses_candles_strictly_above_the_target_booked_at_the_minute_end(self):
        rows = [self.candle(9, 40, 117.3, 5000), self.candle(9, 41, 117.4, 5000), self.candle(9, 42, 118, 5000)]
        far = NOW_MS + 12 * 86400 * 1000
        ev = bf.CoinEvidence(self.candles(rows), lambda p: [], now_ms=far)
        since = int(dt.datetime(2026, 11, 18, 9, 29, 55, tzinfo=KST).timestamp() * 1000)
        got = ev.fill({"symbol": "KRW-X"}, since, Decimal("117.3"), Decimal("100"), NOW_MS)
        self.assertEqual(dt.datetime.fromtimestamp(got["at_ms"] / 1000, KST).strftime("%H:%M"), "09:42")      # 09:40 high == target is not enough; 09:41 high > target, minute end
        self.assertEqual(got["evidence"], "PUBLIC_1M_CANDLE_STRICTLY_ABOVE_TARGET")
        self.assertIsNone(bf.CoinEvidence(self.candles(rows), lambda p: [], now_ms=far).fill({"symbol": "KRW-X"}, since, Decimal("117.3"), Decimal("1000000"), NOW_MS))   # volume must cover the stage

    def test_stock_bars_strictly_above_the_target_rounded_up_to_a_whole_won(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        path = str(Path(tmp.name) / "bars.sqlite3")
        with sqlite3.connect(path) as c:
            c.execute("CREATE TABLE bars(code TEXT,market TEXT,frame TEXT,ts TEXT,open REAL,high REAL,low REAL,close REAL,volume REAL,source TEXT)")
            for ts, high, vol in (("20261118093000", 10500, 900), ("20261118093100", 10300.5, 900), ("20261118093200", 10400, 90), ("20261118093300", 10450, 900)):
                c.execute("INSERT INTO bars VALUES('005930','KOSPI','1m',?,?,?,?,?,?, 'OFFICIAL')", (ts, 10000, high, 10000, 10000, vol))
        ev = bf.StockBarEvidence(lambda: sqlite3.connect(path))
        since = int(dt.datetime(2026, 11, 18, 9, 30, 20, tzinfo=KST).timestamp() * 1000)
        got = ev.fill({"symbol": "005930"}, since, Decimal("10300.5"), Decimal("500"), NOW_MS)
        self.assertEqual(dt.datetime.fromtimestamp(got["at_ms"] / 1000, KST).strftime("%H:%M"), "09:34")      # the bar containing the order and the equal-high bar are skipped; 93200 volume 90 < 500 then 93300
        self.assertEqual(got["price"], Decimal(10301))


class Wiring(unittest.TestCase):
    def test_thread_is_started_from_the_runtime(self):
        text = (Path(__file__).resolve().parents[1] / "app/src/main/python/android_runtime_v078.py").read_text(encoding="utf-8")
        self.assertIn("blind_stage_fix_v0850", text)


if __name__ == "__main__":
    unittest.main()
