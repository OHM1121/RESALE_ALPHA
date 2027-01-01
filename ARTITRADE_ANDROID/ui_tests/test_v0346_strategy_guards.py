"""0.3.46: 4-year net-of-cost & funding-rate validated strategy guards.
1. coin/swap FLUSH: reject vertical freefall (5-day return < -30 %, FLUSH_D5_MIN = -0.30).
2. coin/panic PANIC: reject vertical freefall (5-day return < -30 %, D5_MIN = -0.30) + -20 % hard stop (PANIC_STOP = 0.20, kind = STOP_20).
3. coin/panic & coin/swap FILL: skip entries when pre-crash completed BTC 60m Wilder RSI(14) > 65 (FILL_BTC_RSI_MAX = 65.0), fail-closed when 60m source is present and unavailable.
"""
import pathlib
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
PY = ROOT / "ARTITRADE_ANDROID" / "app" / "src" / "main" / "python"
sys.path.insert(0, str(PY))
sys.path.insert(0, str(ROOT / "ARTITRADE_PC"))

import market_panic_engine_v159 as PE  # noqa: E402
import market_panic_ledger_v159 as PLG  # noqa: E402
import panic_filler_v167 as PF  # noqa: E402
import swap_engine_v133 as SE  # noqa: E402
import swap_filler_v168 as SF  # noqa: E402
import swap_ledger_v133 as SLG  # noqa: E402
import trade_basis_hub_v174 as TBH  # noqa: E402
from test_v1590_market_panic import DAY, bar, crash_rows  # noqa: E402


class FlushVerticalFreefallGuard(unittest.TestCase):
    def rows(self, closes, day0=100):
        return [(day0 + i, c, c * 1.01, c * 0.99, c) for i, c in enumerate(closes)]

    def test_constants_and_boundary(self):
        self.assertEqual(SE.FLUSH_D5_MIN, -0.30)
        # 5-day return = 70.0 / 100.0 - 1 = -30.0 % (boundary accepted)
        at_floor = self.rows([105, 102, 100.0, 95.0, 88.0, 82.0, 76.0, 70.0])
        self.assertIsNotNone(SE.flush_signal(at_floor, len(at_floor) - 1, False, 6))
        # 5-day return = 69.0 / 100.0 - 1 = -31.0 % (vertical freefall rejected)
        freefall = self.rows([105, 102, 100.0, 94.0, 86.0, 80.0, 74.0, 69.0])
        self.assertIsNone(SE.flush_signal(freefall, len(freefall) - 1, False, 6))
        # 5-day return = 55.0 / 100.0 - 1 = -45.0 % (rejected)
        crash = self.rows([105, 102, 100.0, 90.0, 80.0, 70.0, 62.0, 55.0])
        self.assertIsNone(SE.flush_signal(crash, len(crash) - 1, False, 6))


class PanicFreefallAndHardStopGuard(unittest.TestCase):
    def test_panic_d5_window(self):
        self.assertEqual(PE.D5_MIN, -0.30)
        self.assertEqual(PE.D5_MAX, -0.20)
        # crash_rows ends with -25 % 5-day return -> accepted
        ok, f = PE.panic_signal(crash_rows())
        self.assertTrue(ok, f)
        self.assertAlmostEqual(f["d5"], -0.25, places=6)
        # Drop the final close to 78 (78 / 120 - 1 = -35 %) -> rejected by D5_MIN
        deep = list(crash_rows())
        d, _o, _h, _l, _c, vol, _val = deep[-1]
        deep[-1] = (d, 78.0, 79.0, 77.0, 78.0, vol, vol * 78.0)
        ok2, f2 = PE.panic_signal(deep)
        self.assertFalse(ok2, f2)
        self.assertLess(f2["d5"], -0.30)

    def test_panic_hard_stop_20pct(self):
        self.assertEqual(PE.PANIC_STOP, 0.20)
        # Touching -20 % exact triggers STOP_20 at stop_lvl * (1 - PANIC_SLIP)
        p = {"sleeve": "PANIC", "entry": 100.0, "peak": None, "days": 0}
        self.assertIsNone(PE.exit_bar(p, bar(1, 95, 98, 80.1, 85)))
        hit = PE.exit_bar(p, bar(2, 85, 86, 80.0, 82))
        self.assertIsNotNone(hit)
        self.assertEqual(hit[1], "STOP_20")
        self.assertAlmostEqual(hit[0], 80.0 * (1.0 - PE.PANIC_SLIP), places=6)
        # Gap-down below -20 % fills at open * (1 - PANIC_SLIP)
        g = {"sleeve": "PANIC", "entry": 100.0, "peak": None, "days": 0}
        hit_gap = PE.exit_bar(g, bar(1, 72.0, 75.0, 70.0, 74.0))
        self.assertEqual(hit_gap[1], "STOP_20")
        self.assertAlmostEqual(hit_gap[0], 72.0 * (1.0 - PE.PANIC_SLIP), places=6)
        # REL sleeve is untouched by PANIC_STOP
        r = {"sleeve": "REL", "entry": 100.0, "peak": None, "days": 0}
        self.assertIsNone(PE.exit_bar(r, bar(1, 70.0, 72.0, 65.0, 68.0)))

    def test_stop_20_label_in_ledger_and_basis(self):
        self.assertEqual(TBH.EXIT["STOP_20"], "-20% 손절")
        with tempfile.TemporaryDirectory() as td:
            lg = PLG.Ledger(td)
            st = PE.new_state()
            ev = [
                {"type": "ORDER", "id": 1, "side": "PANIC", "market": "KRW-AAA", "signal_day": DAY, "valid_day": DAY + 1, "limit": 100.0, "rsi": -0.25},
                {"type": "ENTRY", "id": 1, "side": "PANIC", "market": "KRW-AAA", "day": DAY + 1, "price": 100.0, "size": 200_000, "limit": 100.0, "rsi": -0.25},
                {"type": "EXIT", "id": 1, "day": DAY + 3, "price": 79.6, "kind": "STOP_20", "net_pct": -20.5, "pnl": -41_000},
            ]
            st["next_id"] = 2
            self.assertTrue(lg.apply(st, ev))
            rec = PLG.ledger_record(td)
            sells = [e for e in rec["executions"] if e["side"] == "SELL"]
            self.assertEqual(sells[0]["reason"], "-20% 손절")
            lg.close()


class _FakeSourceWith60m:
    def __init__(self, now, btc_then, btc_now, coin_ret, h60_closes, fail_60m=False, price=100.0):
        self.now = now
        self.price = price
        self.bar = (now - PF.ACT_DELAY_S) // PF.BAR_S * PF.BAR_S - PF.BAR_S
        self.data = {"KRW-BTC": (btc_then, btc_now)}
        for m in PF.COINS:
            self.data[m] = (100.0, 100.0 * (1.0 + coin_ret.get(m, 0.0)))
        self.h60_closes = h60_closes
        self.fail_60m = fail_60m
        self.h60_calls = 0

    def candles(self, market, count, now_ts):
        a, b = self.data.get(market, (100.0, 100.0))
        return {self.bar - 12 * 300: (a, a, a, a), self.bar: (b, b, b, b)}

    def btc_60m_candles(self, count, now_ts):
        self.h60_calls += 1
        if self.fail_60m:
            raise RuntimeError("simulated 60m error")
        if not self.h60_closes:
            return {}
        # Place the last pre-crash bar cleanly ending at cutoff_end = self.bar + 300 - 3600
        cutoff_end = self.bar + PF.BAR_S - 3600
        last_pre_start = (cutoff_end // 3600 - 1) * 3600
        out = {}
        n = len(self.h60_closes)
        for idx, c in enumerate(self.h60_closes):
            ts = last_pre_start - (n - 1 - idx) * 3600
            out[ts] = (c, c * 1.005, c * 0.995, c)
        # Also include a crash hour bar AFTER cutoff_end to verify zero look-ahead exclusion
        out[last_pre_start + 3600] = (self.h60_closes[-1], self.h60_closes[-1], 1.0, 1.0)
        return out

    def prices(self, markets):
        return {m: self.price for m in markets}


class FillBtc60mRsiGuard(unittest.TestCase):
    NOW = (1_800_000_000 // 3600) * 3600 + 10  # 10 s after an exact hour close

    def test_rsi_wilder_and_zero_lookahead_cutoff(self):
        self.assertEqual(PE.FILL_BTC_RSI_MAX, 65.0)
        self.assertIsNone(PE.rsi_wilder([100.0] * 14, 14))
        hot = [100.0 + i * 2.0 for i in range(30)]
        cool = [200.0 - i * 2.0 for i in range(30)]
        self.assertGreater(PE.rsi_wilder(hot, 14), 95.0)
        self.assertLess(PE.rsi_wilder(cool, 14), 5.0)
        # Verify crash hour candle after cutoff_end is excluded by pre_crash_btc_rsi
        src = _FakeSourceWith60m(self.NOW, 100.0, 97.0, {"KRW-ETH": -0.05}, hot)
        bars = src.btc_60m_candles(60, self.NOW)
        rsi_pre = PF.pre_crash_btc_rsi(bars, src.bar)
        self.assertIsNotNone(rsi_pre)
        self.assertGreater(rsi_pre, 95.0)  # would be much lower if the 1.0 crash bar leaked in

    def test_fill_signals_gate_direct(self):
        T0 = 1_800_000_000 // 300 * 300
        closes = {"KRW-BTC": {T0 - 12 * 300: 100.0, T0: 97.0}, "KRW-ETH": {T0 - 12 * 300: 100.0, T0: 94.0}}
        self.assertEqual(len(PE.fill_signals(closes, btc_60m_rsi=65.0)[1]), 1)
        self.assertEqual(len(PE.fill_signals(closes, btc_60m_rsi=65.01)[1]), 0)
        self.assertEqual(len(PE.fill_signals(closes, btc_60m_rsi=None)[1]), 1)

    def test_panic_and_swap_fillers_block_overheated_allow_cool_and_fail_closed(self):
        hot = [100.0 + i * 2.0 for i in range(30)]   # RSI ~100 (> 65)
        cool = [150.0 - i * 1.0 for i in range(30)]  # RSI ~0 (<= 65)
        for mod, lmod in ((PF, PLG), (SF, SLG)):
            # 1. Quiet bar: zero 60m API calls
            with tempfile.TemporaryDirectory() as td:
                lg = lmod.Ledger(td)
                src = _FakeSourceWith60m(self.NOW, 100.0, 99.5, {"KRW-ETH": -0.05}, cool)
                r = mod.step(td, lg, src, self.NOW)
                self.assertEqual(r["entries"], 0)
                self.assertEqual(src.h60_calls, 0)
                lg.close()
            # 2. Overheated BTC (RSI > 65): blocked
            with tempfile.TemporaryDirectory() as td:
                lg = lmod.Ledger(td)
                src = _FakeSourceWith60m(self.NOW, 100.0, 97.0, {"KRW-ETH": -0.06}, hot)
                r = mod.step(td, lg, src, self.NOW)
                self.assertEqual(r["entries"], 0)
                self.assertEqual(src.h60_calls, 1)
                self.assertTrue(r["signal"].get("blocked_by_btc_rsi"))
                self.assertGreater(r["signal"]["btc_60m_rsi"], 65.0)
                lg.close()
            # 3. Cool BTC (RSI <= 65): allowed
            with tempfile.TemporaryDirectory() as td:
                lg = lmod.Ledger(td)
                src = _FakeSourceWith60m(self.NOW, 100.0, 97.0, {"KRW-ETH": -0.06}, cool)
                r = mod.step(td, lg, src, self.NOW)
                self.assertEqual(r["entries"], 1)
                self.assertEqual(src.h60_calls, 1)
                self.assertNotIn("blocked_by_btc_rsi", r["signal"])
                lg.close()
            # 4. 60m fetch error -> fail-closed
            with tempfile.TemporaryDirectory() as td:
                lg = lmod.Ledger(td)
                src = _FakeSourceWith60m(self.NOW, 100.0, 97.0, {"KRW-ETH": -0.06}, cool, fail_60m=True)
                r = mod.step(td, lg, src, self.NOW)
                self.assertEqual(r["entries"], 0)
                self.assertEqual(r["signal"].get("blocked_by_btc_rsi"), "MISSING")
                lg.close()


class CoinMaDayRetirement(unittest.TestCase):
    def test_coin_ma_day_is_permanently_retired_while_other_frames_and_stock_stay_active(self):
        import strategy_pause_v0730 as SP
        with tempfile.TemporaryDirectory() as td:
            SP.reset_for_test()
            SP.configure(td)
            self.assertIn(("coin", "ma", "day"), SP.RETIRED_FRAMES)
            self.assertTrue(SP.is_paused("coin", "ma", "day"))
            self.assertTrue(SP.is_paused("coin", "ma", "30m"))                # 0.4.2 (owner 2027-01-01): the whole coin MA only sells what it holds
            self.assertTrue(SP.is_paused("coin", "ma", "60m"))
            self.assertTrue(SP.is_paused("coin", "ma"))
            self.assertFalse(SP.is_paused("stock", "ma", "day"))
            self.assertEqual(SP.active_frames("coin", "ma", ("5m", "30m", "60m", "day")), ())
            # Cannot resume retired frame directly or via whole-strategy resume
            SP.set_paused("coin", "ma", "day", False)
            self.assertTrue(SP.is_paused("coin", "ma", "day"))
            SP.set_paused("coin", "ma", None, True)
            SP.set_paused("coin", "ma", None, False)
            self.assertTrue(SP.is_paused("coin", "ma", "day"))
            self.assertTrue(SP.is_paused("coin", "ma", "30m"))
            # retire_discarded triggers listener for coin/ma/day to cancel waiting orders
            seen = []
            SP.add_pause_listener(lambda m, s, f: seen.append((m, s, f)))
            done = SP.retire_discarded()
            self.assertIn("coin/ma/day", done)
            self.assertIn(("coin", "ma", "day"), seen)
            # 0.4.2: coin/ma left the stop list (sell-only); stock/ma keeps its day frame
            snap = SP.snapshot()
            self.assertEqual([r["id"] for r in snap["markets"]["coin"]], ["unified"])
            self.assertIn("coin/ma", [str(x) if isinstance(x, str) else "/".join(x) if isinstance(x, (list, tuple)) else "%s/%s" % (x.get("market"), x.get("id")) for x in snap["wind_down"]])
            stock_ma = [r for r in snap["markets"]["stock"] if r["id"] == "ma"][0]
            self.assertIn("day", stock_ma["frames"])
            SP.reset_for_test()


class VersionBump(unittest.TestCase):
    def test_pc_host_version_is_at_least_0346(self):
        import artitrade_pc
        self.assertGreaterEqual(tuple(map(int, artitrade_pc.PC_HOST_VERSION.split("."))), (0, 3, 46))


if __name__ == "__main__":
    unittest.main()
