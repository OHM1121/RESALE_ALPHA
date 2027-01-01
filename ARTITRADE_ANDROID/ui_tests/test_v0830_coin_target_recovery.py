"""0.8.3 (#202): a coin MA take-profit the exchange would have filled while the app was blind is booked from REAL public trade records (never from a candle high alone)."""
from __future__ import annotations

import datetime as dt
import json
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path

import coin_target_recovery_v0830 as ct
import ma_v067_coin_runtime as runtime
import ma_v067_policy as policy
from coin_ma_engine import MACoinLedger

runtime.install()
KST = dt.timezone(dt.timedelta(hours=9))
UTC = dt.timezone.utc
ENTRY = dt.datetime(2026, 11, 18, 9, 29, 55, tzinfo=KST)
SYMBOL = "KRW-SIMCFG"
NOW = dt.datetime(2026, 11, 18, 11, 30, 0, tzinfo=KST)
NOW_MS = int(NOW.timestamp() * 1000)


def genuine_book(bid, ask, when):
    return {"market": SYMBOL, "bid": str(bid), "ask": str(ask), "bid_size": "1000000", "ask_size": "1000000",
            "timestamp": int(when.timestamp() * 1000), "sr_tick_size": "0.01"}


class Exchange:
    """Fake public API with the real shapes: 1-minute candles (newest first, `to` exclusive) and trade records (newest first, `to` HHMMSS, `cursor`)."""

    def __init__(self, trades):
        self.trades = sorted(trades, key=lambda x: (x["timestamp"], x["sequential_id"]), reverse=True)
        self.calls = {"candles": 0, "ticks": 0}
        self.fail_ticks = False

    def candles(self, params):
        self.calls["candles"] += 1
        to = dt.datetime.fromisoformat(params["to"].replace("Z", "+00:00"))
        by_min = {}
        for t in self.trades:
            m = t["timestamp"] - t["timestamp"] % 60000
            by_min.setdefault(m, []).append((t["trade_price"], t["trade_volume"]))
        rows = []
        for m, items in sorted(by_min.items(), reverse=True):
            prices = [x[0] for x in items]
            start = dt.datetime.fromtimestamp(m / 1000, UTC)
            if start < to:
                rows.append({"candle_date_time_utc": start.strftime("%Y-%m-%dT%H:%M:%S"), "high_price": max(prices), "low_price": min(prices), "trade_price": prices[0],
                             "candle_acc_trade_volume": sum(x[1] for x in items)})
        return rows[: params["count"]]

    def ticks(self, params):
        self.calls["ticks"] += 1
        if self.fail_ticks:
            raise RuntimeError("TICKS_DOWN")
        day = (NOW.astimezone(UTC) - dt.timedelta(days=params["days_ago"])).date()
        hh, mm, ss = int(params["to"][:2]), int(params["to"][2:4]), int(params["to"][4:6])
        end = dt.datetime.combine(day, dt.time(hh, mm, ss), UTC).timestamp() * 1000
        rows = [t for t in self.trades if t["timestamp"] <= end and dt.datetime.fromtimestamp(t["timestamp"] / 1000, UTC).date() == day]
        if params.get("cursor"):
            rows = [t for t in rows if t["sequential_id"] < int(params["cursor"])]
        return rows[: params["count"]]


def trade(hh, mm, ss, price, volume, seq):
    ts = dt.datetime(2026, 11, 18, hh, mm, ss, tzinfo=KST)
    return {"timestamp": int(ts.timestamp() * 1000), "trade_price": price, "trade_volume": volume, "sequential_id": seq}


class Fixture(unittest.TestCase):
    LEDGER_SUBPATH = "coin_ma"

    def setUp(self):
        ct._STATE["scanned"].clear()
        import buy_record_v0430 as record
        record._LISTING[SYMBOL] = ("20261118", 365)
        tmp = tempfile.TemporaryDirectory(prefix="artitrade-0830-")
        self.addCleanup(tmp.cleanup)
        self.tmp_root = Path(tmp.name)
        self.wallet = MACoinLedger(Path(tmp.name) / self.LEDGER_SUBPATH)
        bars = [150.] * 61 + [100 + i * .2 for i in range(59)] + [99.]
        detected = policy.upward_transition_on_forming(bars, 114, 5)
        details = dict(ma_v067_kind="REVERSAL_UP", ma_v061_kind="TURNPOINT", source="UPBIT_V079_LIVE_10_TO_2_TICK_AND_BOOK",
                       ma_v067_bar_start="2026-11-18T09:25:00+09:00", ma_v067_submit_at=ENTRY.isoformat(), ma_v067_120_delta=detected["ma_120_delta"],
                       ma_v067_15s_fill_until=(ENTRY + dt.timedelta(seconds=15)).isoformat(), high=120, low=100, open=115, close=115)
        record_ = dict(frame="5m", market=SYMBOL, ref_at="2026-11-18T09:25:00+09:00", ref_end="2026-11-18T09:30:00+09:00", score=80, limit="115", target="119", features=details)
        import old_entry_v042
        stop_again = old_entry_v042.lift(self)                # 0.4.2: only the opening buy; the exits run with the stop in force
        self.assertTrue(self.wallet.record_candidate(record_, "SIM_MA", ENTRY))
        self.wallet.process_book(genuine_book(114, 115, ENTRY + dt.timedelta(seconds=1)), ENTRY + dt.timedelta(seconds=1))
        stop_again()
        with self.wallet.connect() as c:
            row = c.execute("SELECT * FROM positions WHERE market=?", (SYMBOL,)).fetchone()
            self.pid = int(row["id"])
            self.entry = Decimal(str(row["entry"]))
            self.qty0 = Decimal(str(row["qty0"]))
        self.t1, self.t2 = (Decimal(str(x)) for x in policy.up_targets(self.entry, "5m"))

    def receipts(self):
        with self.wallet.connect() as c:
            return [dict(r) for r in c.execute("SELECT side,qty,price,reason,at FROM executions WHERE position_id=? ORDER BY id", (self.pid,))]

    def run_pass(self, ex, now_ms=NOW_MS):
        return ct.run_pass(self.wallet, runtime, ex.candles, ex.ticks, now_ms)

    def rally(self):
        """Blind time: nothing seen by the app; the public records show the first target at 09:41:10 and the second at 09:55:30."""
        return [trade(9, 35, 0, 116, 5, 1), trade(9, 41, 10, 118, 2000, 2), trade(9, 41, 40, 118.5, 300, 3), trade(9, 52, 0, 117, 50, 4),
                trade(9, 55, 30, 120, 5000, 5), trade(9, 58, 0, 112, 100, 6)]


class Recovery(Fixture):
    def test_real_trade_records_book_stage_one_and_two_at_their_targets_and_times(self):
        ex = Exchange(self.rally())
        self.assertEqual(self.run_pass(ex), 2)
        rec = self.receipts()
        self.assertEqual([r["side"] for r in rec], ["BUY", "SELL", "SELL"])
        self.assertTrue(rec[1]["reason"].startswith("MA_V1118_UP_FIRST"))
        self.assertTrue(rec[2]["reason"].startswith("MA_V1118_UP_SECOND"))
        self.assertEqual(Decimal(str(rec[1]["price"])), self.t1.quantize(Decimal("0.00000001")))
        self.assertEqual(Decimal(str(rec[2]["price"])), self.t2.quantize(Decimal("0.00000001")))
        self.assertEqual(dt.datetime.fromisoformat(rec[1]["at"]).strftime("%H:%M:%S"), "09:41:10")        # the time of the first trade at or above the target
        self.assertEqual(dt.datetime.fromisoformat(rec[2]["at"]).strftime("%H:%M:%S"), "09:55:30")
        with self.wallet.connect() as c:
            state = json.loads(c.execute("SELECT state_json FROM ma_v067_positions WHERE position_id=?", (self.pid,)).fetchone()["state_json"])
            sidecar = [r["status"] for r in c.execute("SELECT status FROM nl1118_resting_sells WHERE position_id=? ORDER BY stage", (self.pid,))]
            pos = c.execute("SELECT qty,status,first_sold_qty FROM positions WHERE id=?", (self.pid,)).fetchone()
        self.assertEqual(state["catchup_v0830"]["evidence"], "PUBLIC_TRADE_RECORDS")
        self.assertGreater(Decimal(str(state["first_sold"])), 0)
        self.assertGreater(Decimal(str(state["second_sold"])), 0)
        self.assertEqual(pos["status"], "OPEN")                                                           # the remaining 35 % stays under the app-evaluated exits
        self.assertGreater(Decimal(str(pos["qty"])), 0)
        self.assertNotIn("PAPER_RESTING", sidecar)

    def test_second_run_books_nothing_again(self):
        ex = Exchange(self.rally())
        self.assertEqual(self.run_pass(ex), 2)
        self.assertEqual(self.run_pass(ex), 0)
        self.assertEqual(len(self.receipts()), 3)

    def test_a_candle_high_without_a_trade_at_the_target_never_fills(self):
        low = [trade(9, 35, 0, 116, 5, 1), trade(9, 41, 10, 117.2, 2000, 2), trade(9, 58, 0, 112, 100, 3)]      # high 117.2 < first target 117.3
        self.assertEqual(self.run_pass(Exchange(low)), 0)
        self.assertEqual(len(self.receipts()), 1)

    def test_unreadable_trade_records_mean_no_fill_and_no_exception(self):
        ex = Exchange(self.rally())
        ex.fail_ticks = True
        self.assertEqual(self.run_pass(ex), 0)
        self.assertEqual(len(self.receipts()), 1)

    def test_live_path_gets_its_chance_first(self):
        recent = [trade(11, 29, 50, 118, 2000, 1)]                                                          # 10 s before `now`: newer than SETTLE_SECONDS
        self.assertEqual(self.run_pass(Exchange(recent)), 0)

    def test_volume_at_or_above_the_target_must_cover_the_stage(self):
        thin = [trade(9, 41, 10, 118, 0.0001, 1), trade(9, 58, 0, 112, 100, 2)]
        self.assertEqual(self.run_pass(Exchange(thin)), 0)

    def test_trades_before_the_position_existed_do_not_count(self):
        early = [trade(9, 20, 0, 120, 9000, 1), trade(9, 58, 0, 112, 100, 2)]
        self.assertEqual(self.run_pass(Exchange(early)), 0)

    def test_stage_two_needs_a_trade_after_stage_one(self):
        only_second_level_before = [trade(9, 41, 10, 118, 2000, 2), trade(9, 58, 0, 112, 100, 6)]                # reaches 118 only: stage 1 yes, 2 no
        self.assertEqual(self.run_pass(Exchange(only_second_level_before)), 1)
        self.assertEqual([r["side"] for r in self.receipts()], ["BUY", "SELL"])

    def test_scanned_minutes_below_the_target_are_not_read_again(self):
        ex = Exchange([trade(9, 35, 0, 116, 5, 1), trade(9, 58, 0, 112, 100, 2)])                         # nothing reaches 117.3
        self.run_pass(ex)
        self.assertTrue(ct._STATE["scanned"], "the scanned minutes are remembered")
        self.assertEqual(ex.calls["ticks"], 0)
        before = ex.calls["candles"]
        self.run_pass(ex)
        self.assertLessEqual(ex.calls["candles"] - before, before)
        self.assertEqual(ex.calls["ticks"], 0)


class Evidence(unittest.TestCase):
    def test_pages_are_walked_until_the_start_of_the_window(self):
        trades = [trade(9, 41, s * 59 // 700, 118, 1, 100 + s) for s in range(0, 700)]                       # 700 trades in one minute, ids rising with time: two pages
        ex = Exchange(trades)
        start = int(dt.datetime(2026, 11, 18, 9, 41, 0, tzinfo=KST).timestamp() * 1000)
        rows = ct.prints_between(ex.ticks, "X", start, start + 60000, NOW_MS)
        self.assertEqual(len(rows), 700)
        self.assertGreaterEqual(ex.calls["ticks"], 2)

    def test_too_many_pages_is_incomplete_not_partial(self):
        trades = [trade(9, 41, 0, 118, 1, i) for i in range(5000)]
        ex = Exchange(trades)
        start = int(dt.datetime(2026, 11, 18, 9, 40, 0, tzinfo=KST).timestamp() * 1000)
        old = ct.MAX_TICK_PAGES
        ct.MAX_TICK_PAGES = 2
        try:
            self.assertIsNone(ct.prints_between(ex.ticks, "X", start, start + 120000, NOW_MS))
        finally:
            ct.MAX_TICK_PAGES = old

    def test_evidence_older_than_seven_days_is_refused(self):
        old_start = int((NOW - dt.timedelta(days=9)).timestamp() * 1000)
        self.assertIsNone(ct.prints_between(lambda p: [], "X", old_start, old_start + 60000, NOW_MS))

    def test_thread_is_started_from_the_runtime_and_the_tick_hook(self):
        base = Path(__file__).resolve().parents[1] / "app/src/main/python"
        self.assertIn("coin_target_recovery_v0830", (base / "android_runtime_v078.py").read_text(encoding="utf-8"))
        self.assertIn("coin_target_recovery_v0830", (base / "ma_v067_coin_runtime.py").read_text(encoding="utf-8"))

    def test_no_private_or_order_endpoint_in_the_module(self):
        text = (Path(__file__).resolve().parents[1] / "app/src/main/python/coin_target_recovery_v0830.py").read_text(encoding="utf-8")
        body = "\n".join(line for line in text.splitlines() if not line.lstrip().startswith(("#", '"""')))
        for word in ("/v1/orders", "/v1/accounts", "Authorization", "jwt"):
            self.assertNotIn(word, body)


if __name__ == "__main__":
    unittest.main()
