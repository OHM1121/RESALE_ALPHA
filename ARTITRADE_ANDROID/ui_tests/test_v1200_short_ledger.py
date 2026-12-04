#!/usr/bin/env python3
"""1.2.0 (#237): the ledgers of 기준봉(S) / MA(S): positions, fills, wallets, market score, and the isolation from every other lock."""
import datetime as dt
import sqlite3
import tempfile
import threading
import time
import unittest
from pathlib import Path

import short_ledger_v120 as LG
import test_v1080_short_shadow as T


def trade(tid="reference:TESTUSDT:5m:2026-12-04T12:00:00+00:00", frame="5m", kind="reference", filled_ms=1796385900000):
    return {"id": tid, "kind": kind, "symbol": "TESTUSDT", "frame": frame, "ref_at": "2026-12-04T12:00:00+00:00", "filled_ms": filled_ms, "hold_hours": 24}


class Ledger(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.led = LG.Ledger(self.tmp.name, "reference", lambda epoch: (-12.5, 300.0))
        self.addCleanup(self.led.close)

    def cx(self):
        cx = LG.read_only(self.tmp.name, "reference")
        self.addCleanup(cx.close)
        return cx

    def test_a_new_ledger_has_24_wallets_per_strategy_with_the_coin_seeds(self):
        w = self.cx().execute("SELECT * FROM wallets").fetchall()
        self.assertEqual(len(w), 24)                                              # 4 time frames x 6 rules
        self.assertEqual({r["seed"] for r in w if r["tf"] == "5m"}, {2000000})
        self.assertEqual({r["seed"] for r in w if r["tf"] == "30m"}, {1000000})
        ma = LG.Ledger(self.tmp.name, "ma")
        self.addCleanup(ma.close)
        self.assertTrue((Path(self.tmp.name) / "coin" / "short_ma" / "short_paper.sqlite3").exists())
        self.assertTrue((Path(self.tmp.name) / "coin" / "short_ref" / "short_paper.sqlite3").exists())

    def test_open_sale_close_money_and_score_are_recorded(self):
        t = trade()
        pid = self.led.open_position(t, "SHORT_FULL", 100.0)
        self.assertEqual(pid, self.led.open_position(t, "SHORT_FULL", 100.0))     # the same position id on a repeat
        cx = self.cx()
        pos = cx.execute("SELECT * FROM positions WHERE id=?", (pid,)).fetchone()
        self.assertEqual((pos["side"], pos["rule"], pos["status"], pos["notional"]), ("SHORT", "SHORT_FULL", "OPEN", 200000))
        self.assertAlmostEqual(pos["buy_score"], -12.5)
        self.assertEqual(pos["entry_fee"], 110)                                   # 0.055 % of 200,000
        w = cx.execute("SELECT cash FROM wallets WHERE tf='5m' AND rule='SHORT_FULL'").fetchone()["cash"]
        self.assertEqual(w, 2000000 - 200000 - 110)
        k = self.led.record_sale(t, "SHORT_FULL", t["filled_ms"] + 60000, 0.3, 98.0, 0.6, 0.3 * 0.02, "TP1")
        self.assertTrue(k)
        mid = self.cx().execute("SELECT qty, status FROM positions WHERE id=?", (pid,)).fetchone()
        self.assertEqual(mid["status"], "OPEN")
        self.assertAlmostEqual(float(mid["qty"]), 2000.0 * 0.7)
        self.led.record_sale(t, "SHORT_FULL", t["filled_ms"] + 120000, 0.7, 101.0, -0.7, 0.7 * 0.055, "AFTER_FIRST_PLUS_1_STOP", final=True, funding_pct=0.01)
        cx2 = self.cx()
        pos = cx2.execute("SELECT * FROM positions WHERE id=?", (pid,)).fetchone()
        self.assertEqual(pos["status"], "CLOSED")
        ex = cx2.execute("SELECT * FROM executions WHERE position_id=? ORDER BY id", (pid,)).fetchall()
        self.assertEqual([e["side"] for e in ex], ["SELL", "BUY", "BUY"])         # a short opens with a sell and is covered by buys
        self.assertAlmostEqual(ex[1]["sell_score"], -12.5)                        # the market score at each sell
        net = sum(e["net_pnl"] for e in ex[1:])
        self.assertEqual(pos["net_krw"], net)
        w = cx2.execute("SELECT cash, realized FROM wallets WHERE tf='5m' AND rule='SHORT_FULL'").fetchone()
        self.assertEqual(w["realized"], net)
        self.assertAlmostEqual(w["cash"], 2000000 + net, delta=2)                 # a closed position leaves cash = seed + realized
        pid2 = self.led.open_position(t, "SHORT_FULL_MIRROR", 100.0)
        self.assertNotEqual(pid, pid2)                                             # a distinct position id per rule

    def test_no_cash_no_position_and_a_sale_without_position_is_ignored(self):
        t = trade()
        cx = sqlite3.connect(str(self.led.path))
        cx.execute("UPDATE wallets SET cash=0 WHERE tf='5m' AND rule='LONG'")
        cx.commit()
        cx.close()
        self.assertIsNone(self.led.open_position(t, "LONG", 100.0))
        self.assertIsNone(self.led.record_sale(t, "LONG", 1, 1.0, 100.0, 0, 0, "X", final=True))

    def test_mark_and_peak_follow_the_favourable_side(self):
        t = trade()
        self.led.open_position(t, "SHORT_SAME", 100.0)
        self.led.open_position(t, "LONG", 100.0)
        for price in (99.0, 98.0, 99.5):
            self.led.update_mark(t, "SHORT_SAME", price)
            self.led.update_mark(t, "LONG", price)
        cx = self.cx()
        s = cx.execute("SELECT mark, peak FROM positions WHERE rule='SHORT_SAME'").fetchone()
        lg = cx.execute("SELECT mark, peak FROM positions WHERE rule='LONG'").fetchone()
        self.assertEqual((float(s["mark"]), float(s["peak"])), (99.5, 98.0))      # a short's best price is the lowest
        self.assertEqual((float(lg["mark"]), float(lg["peak"])), (99.5, 100.0))


class Isolation(unittest.TestCase):
    """The earlier freezes: one lock held for tens of seconds. The ledger must not share any lock with anything and must never raise into its caller."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.led = LG.Ledger(self.tmp.name, "reference")
        self.addCleanup(self.led.close)

    def test_a_locked_ledger_file_fails_soft_and_quickly_and_the_reader_is_not_blocked(self):
        blocker = sqlite3.connect(str(self.led.path), isolation_level=None)
        blocker.execute("BEGIN IMMEDIATE")                                        # somebody holds the write lock of THIS ledger
        try:
            self.led._connect().execute("PRAGMA busy_timeout=200")
            t0 = time.perf_counter()
            result = self.led.open_position(trade(), "LONG", 100.0)
            waited = time.perf_counter() - t0
            self.assertIsNone(result)                                              # no exception into the caller
            self.assertLess(waited, 1.5)
            self.assertGreaterEqual(self.led.errors, 1)
            t0 = time.perf_counter()
            cx = LG.read_only(self.tmp.name, "reference")
            n = cx.execute("SELECT COUNT(*) FROM wallets").fetchone()[0]
            cx.close()
            self.assertEqual(n, 24)
            self.assertLess(time.perf_counter() - t0, 0.5)                         # WAL: a reader never waits for the writer
        finally:
            blocker.execute("ROLLBACK")
            blocker.close()

    def test_another_lock_domain_is_untouched_while_the_ledger_is_busy(self):
        other = threading.RLock()                                                  # stands for the vendor ledger gate
        stop = threading.Event()
        waits = []

        def worker():
            while not stop.is_set():
                t0 = time.perf_counter()
                with other:
                    pass
                waits.append(time.perf_counter() - t0)
                time.sleep(0.001)

        th = threading.Thread(target=worker)
        th.start()
        blocker = sqlite3.connect(str(self.led.path), isolation_level=None)
        blocker.execute("BEGIN IMMEDIATE")
        try:
            self.led._connect().execute("PRAGMA busy_timeout=300")
            for i in range(3):
                self.led.open_position(trade("reference:X%d:5m:a" % i), "LONG", 100.0)
        finally:
            blocker.execute("ROLLBACK")
            blocker.close()
            stop.set()
            th.join()
        self.assertTrue(waits)
        self.assertLess(max(waits), 0.1)                                           # the other lock was never waiting on the ledger

    def test_the_module_does_not_touch_the_vendor_store_or_its_lock(self):
        text = Path(LG.__file__).read_text(encoding="utf-8")
        for word in ("DStore", "d_storage", "store.lock", "android_live_bridge", "TradePriorityRLock", "import d_", "from d_"):
            self.assertNotIn(word, text)

    def test_each_event_is_one_short_transaction(self):
        t0 = time.perf_counter()
        for i in range(30):
            self.led.open_position(trade("reference:Y%d:5m:a" % i), "LONG", 100.0)
        per_event = (time.perf_counter() - t0) / 30
        self.assertLess(per_event, 0.05)                                           # milliseconds, not seconds


class WithTheShadow(T.Engine):
    def test_a_filled_trade_lands_in_the_ledger_with_six_rules_and_equal_cash_math(self):
        self.run_step()
        self.minute(0, 100.5, 100.6, 99.9, 100.0)                                  # fill
        self.minute(1, 100.0, 100.0, 97.9, 98.0)                                   # falls 2.1 %
        self.minute(2, 98.0, 98.2, 96.0, 96.5)                                     # falls 3.5 %
        self.minute(3, 96.5, 99.5, 96.4, 99.4)                                     # rebounds
        later = self.now + dt.timedelta(minutes=12)
        self.run_step(later)
        self.sh.poll(later)
        cx = LG.read_only(self.tmp.name, "reference")
        self.addCleanup(cx.close)
        pos = cx.execute("SELECT * FROM positions ORDER BY id").fetchall()
        self.assertEqual({p["rule"] for p in pos}, set(LG.RULES))
        self.assertEqual(len({p["id"] for p in pos}), 6)                           # one distinct position id per rule
        self.assertTrue(all(p["status"] == "CLOSED" for p in pos))
        self.assertTrue(all(p["tf"] == "5m" for p in pos))
        ma = LG.read_only(self.tmp.name, "ma")
        self.addCleanup(ma.close)
        self.assertEqual(ma.execute("SELECT COUNT(*) FROM positions").fetchone()[0], 6)
        for w in cx.execute("SELECT * FROM wallets WHERE tf='5m'").fetchall():
            self.assertAlmostEqual(w["cash"], w["seed"] + w["realized"], delta=6)  # entry fee rounding only
        trade_ = [x for x in self.sh.state["trades"].values() if x["kind"] == "reference" and x["frame"] == "5m"][0]
        for p in pos:
            want = trade_["legs"][p["rule"]]["net_pct"]
            self.assertAlmostEqual(p["net_pct"], want, delta=0.02, msg=p["rule"])
        n = {p["rule"]: cx.execute("SELECT COUNT(*) FROM executions WHERE position_id=?", (p["id"],)).fetchone()[0] for p in pos}
        self.assertEqual(n["LONG"], 2)
        self.assertGreaterEqual(n["SHORT_FULL"], 3)

    def test_the_holding_price_follows_the_latest_ticker_not_the_entry(self):
        self.run_step()
        self.minute(0, 100.5, 100.6, 99.9, 100.0)                                  # fill
        self.minute(1, 100.0, 100.4, 99.6, 100.1)                                  # nothing is touched
        later = self.now + dt.timedelta(minutes=3)
        self.api.last = T.Decimal("99.0") if hasattr(T, "Decimal") else __import__("decimal").Decimal("99.0")
        orig = self.api.fetch_tickers

        def tickers():
            rows = orig()
            rows[0]["last"] = __import__("decimal").Decimal("99.0")
            return rows

        self.api.fetch_tickers = tickers
        self.run_step(later)
        self.sh.poll(later)
        cx = LG.read_only(self.tmp.name, "reference")
        self.addCleanup(cx.close)
        open_rows = cx.execute("SELECT rule, side, entry, mark FROM positions WHERE status='OPEN'").fetchall()
        self.assertTrue(open_rows)
        for r in open_rows:
            self.assertEqual(float(r["mark"]), 99.0, r["rule"])                    # was the entry price for ever

    def test_the_price_lane_refreshes_open_prices_every_few_seconds_even_during_a_long_scan(self):
        self.run_step()
        self.minute(0, 100.5, 100.6, 99.9, 100.0)                                  # fill
        self.minute(1, 100.0, 100.4, 99.6, 100.1)
        later = self.now + dt.timedelta(minutes=3)
        self.run_step(later)
        self.assertTrue([t for t in self.sh.state["trades"].values() if t["state"] == "OPEN"])
        calls, clock = [], {"t": 1000.0}
        dec = __import__("decimal").Decimal
        orig = self.api.fetch_ticker

        def counting(symbol):
            calls.append(clock["t"])
            row = orig(symbol)
            row["last"] = dec("98.5")
            return row

        self.api.fetch_ticker = counting
        real_mono = T.S.time.monotonic

        def fake_mono():
            clock["t"] += 0.5                                                       # every look at the clock = half a second of scanning
            return clock["t"]

        T.S.time.monotonic = fake_mono
        self.addCleanup(setattr, T.S.time, "monotonic", real_mono)
        self.sh._price_real_at = 0.0
        self.sh.universe = self.sh.universe * 80                                    # a long scan: 80 symbols
        self.run_step(later + dt.timedelta(seconds=30))
        self.assertGreaterEqual(len(calls), 8, calls)                               # many refreshes inside ONE scan
        gaps = [b - a for a, b in zip(calls, calls[1:])]
        self.assertLessEqual(max(gaps), 4.5, gaps)                                  # never older than the 3 s lane (+ the poll's own call)
        import short_hub_v115 as H
        for p in H.ledger_record(self.tmp.name, "reference")["positions"]:
            self.assertEqual(p["last_price"], 98.5)
            self.assertGreater(p["mark_at"], 0)

    def test_a_failing_price_request_does_not_stop_the_scan(self):
        self.run_step()
        self.minute(0, 100.5, 100.6, 99.9, 100.0)
        later = self.now + dt.timedelta(minutes=3)
        self.run_step(later)
        self.api.fetch_ticker = lambda symbol: (_ for _ in ()).throw(T.B.BybitError("HTTP 429"))
        self.sh._price_real_at = 0.0
        self.assertIn(self.run_step(later + dt.timedelta(seconds=20)), (True, False))      # no exception out of the cycle
        self.assertGreaterEqual(self.sh.status["errors"], 1)

    def test_a_broken_ledger_never_stops_the_shadow(self):
        for led in self.sh.ledgers.values():
            led.close()
            led._cx = None
            led.path = Path("/nonexistent-dir/x.sqlite3")
        self.run_step()
        self.minute(0, 100.5, 100.6, 99.9, 100.0)
        self.minute(1, 100.0, 103.5, 96.0, 100.0)
        later = self.now + dt.timedelta(minutes=10)
        self.assertTrue(self.run_step(later))
        self.sh.poll(later)
        t = [x for x in self.sh.state["trades"].values() if x["kind"] == "reference" and x["frame"] == "5m"][0]
        self.assertIn(t["state"], ("CLOSED", "OPEN"))
        self.assertGreaterEqual(sum(led.errors for led in self.sh.ledgers.values()), 1)


class WriterAndScreenChain(T.Engine):
    """1.1.9 (#244): what the owner SEES is checked through the real caller chain (shadow -> ledger -> hub record -> card fields), never through one method alone."""

    def test_every_ledger_writer_has_a_caller_in_the_shadow_loop(self):
        shadow = Path(T.S.__file__).read_text(encoding="utf-8")
        for writer in ("open_position", "record_sale", "update_mark"):
            self.assertIn("." + writer + "(", shadow, "ledger writer %s is never called by the shadow: its column would stay at the first value" % writer)

    def test_card_fields_move_with_the_price_from_the_shadow_to_the_hub_record(self):
        import short_hub_v115 as H
        self.run_step()
        self.minute(0, 100.5, 100.6, 99.9, 100.0)                                  # fill
        self.minute(1, 100.0, 100.4, 99.6, 100.1)
        later = self.now + dt.timedelta(minutes=3)
        dec = __import__("decimal").Decimal
        orig = self.api.fetch_tickers

        def tickers_at(price):
            def f():
                rows = orig()
                rows[0]["last"] = dec(price)
                return rows
            return f

        self.api.fetch_tickers = tickers_at("99.0")
        self.run_step(later)
        self.sh.poll(later)
        first = {p["rule"]: p for p in H.ledger_record(self.tmp.name, "reference")["positions"]}
        self.api.fetch_tickers = tickers_at("97.0")
        self.sh.poll(later + dt.timedelta(seconds=15))
        second = {p["rule"]: p for p in H.ledger_record(self.tmp.name, "reference")["positions"]}
        self.assertTrue(first)
        for rule, p in second.items():
            self.assertEqual(p["last_price"], 97.0, rule)                         # the card's 'current price'
            self.assertNotEqual(p["last_price"], p["entry_price"], rule)
            if p["leg_side"] == "SHORT":
                self.assertGreater(p["unrealized_pnl"], first[rule]["unrealized_pnl"], rule)    # a falling price earns the short
            else:
                self.assertLess(p["unrealized_pnl"], first[rule]["unrealized_pnl"], rule)


if __name__ == "__main__":
    unittest.main()
