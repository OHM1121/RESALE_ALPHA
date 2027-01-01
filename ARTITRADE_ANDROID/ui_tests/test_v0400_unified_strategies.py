"""0.4.0: Comprehensive unit, boundary, and zero-lookahead tests for the Unified 2-Strategy
Coin Architecture (Champion A + Real-Utilization Dynamic 90/60/40 Allocation).

Covers:
  1. unified_strategy_config_v040: constants, retired legacy list, causal indicators
  2. unified_regime_allocator_v040: MACRO_BULL (90:10), TRANSITION (60:40), MACRO_BEAR (40:60),
     idle-cash-only transfer, 10%p deadband, 0.10% transfer fee, month-end 20% savings & refill
  3. unified_long_engine_v040: BULL_LEADER (inv-vol weighting, breadth<50% BTC fallback, MA20 exit),
     LONG (-4% limit), FLUSH (single ice-age switch d14<=-10%, d5>=-30%), REL (z<=-2, close -20% stop),
     FILL (15%/150만 cap, pre-crash BTC 60m RSI14<=65 fail-closed, yield-to-priority)
  4. unified_short_engine_v040: R2 3-Sleeve Router (BLEED, LOW20 Priority 0; REJ Priority 1 with
     Champion A BTC>MA20 50% anti-squeeze scale), close +20% stop, RSI2<10 exit, 1x liq guard
  5. Zero-Lookahead Future-Mutation Proof directly on production signal generators!
"""
import copy
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
PY = ROOT / "ARTITRADE_ANDROID" / "app" / "src" / "main" / "python"
sys.path.insert(0, str(PY))

import unified_long_engine_v040 as ULONG  # noqa: E402
import unified_regime_allocator_v040 as UALLOC  # noqa: E402
import unified_short_engine_v040 as USHORT  # noqa: E402
import unified_strategy_config_v040 as UCFG  # noqa: E402


def _make_bars(closes, start_day=1000, value_krw=10_000_000_000.0, opens=None, lows=None, highs=None):
    rows = []
    for i, c in enumerate(closes):
        o = opens[i] if opens is not None else c * 0.995
        h = highs[i] if highs is not None else max(o, c) * 1.01
        l = lows[i] if lows is not None else min(o, c) * 0.99
        rows.append((start_day + i, float(o), float(h), float(l), float(c), 1000.0, float(value_krw)))
    return rows


class TestUnifiedConfigAndAllocator(unittest.TestCase):
    def test_v042_constants_adaptive_ma_and_tiered_adv_spot_vs_perp(self):
        self.assertEqual(UCFG.VERSION, "UNIFIED_V042_FINAL")
        self.assertEqual(UCFG.ALLOC_LONG_BULL, 0.90)
        self.assertEqual(UCFG.ALLOC_LONG_TRANSITION, 0.60)
        self.assertEqual(UCFG.ALLOC_LONG_BEAR, 0.40)
        self.assertEqual(UCFG.ALLOC_DEADBAND, 0.15)
        self.assertEqual(UCFG.ALLOC_COOLDOWN_DAYS, 30)
        self.assertAlmostEqual(UCFG.ALLOC_TRANSFER_FEE, 0.0015)
        self.assertEqual(UCFG.BULL_CAP, 0.60)
        self.assertAlmostEqual(UCFG.BULL_ENTRY_MA20_BAND, 0.01)
        self.assertEqual(UCFG.FLUSH_ICE_AGE_SCALE, 1.0)
        self.assertTrue(UCFG.REL_REQUIRE_BTC_UP200)
        self.assertTrue(UCFG.REL_EXIT_ON_BTC_BELOW_MA50)
        self.assertEqual(UCFG.FILL_FRAC, 0.25)
        self.assertTrue(UCFG.SHORT_ALLOW_BTC)
        self.assertEqual(UCFG.SHORT_CLOSE_STOP_PCT, 0.12)
        self.assertTrue(UCFG.SHORT_MA20_EXIT)
        self.assertEqual(UCFG.SHORT_CLOSE_TP_PCT, 0.06)
        self.assertEqual(UCFG.REJ_UP20_SCALE, 0.25)
        self.assertEqual(UCFG.FLUSH_ICE_AGE_BTC_D14_MAX, -10.0)
        self.assertEqual(UCFG.PERP_FLUSH_LIMIT_BELOW, 0.08)
        self.assertEqual(UCFG.PERP_FLUSH_HOLD_DAYS, 2)
        self.assertEqual(UCFG.PERP_FLUSH_CLOSE_STOP_PCT, 0.12)
        self.assertEqual(UCFG.BEAR_CORE_MIN_EQUITY_KRW, 200_000_000.0)
        self.assertEqual(UCFG.BEAR_CORE_LEVERAGE, 1.5)
        self.assertEqual(UCFG.BEAR_CORE_CAP_FRAC, 0.40)
        self.assertEqual(
            UCFG.RETIRED_LEGACY_COIN_STRATEGIES,
            (("coin", "swap"), ("coin", "panic"), ("coin", "ma")),
        )

        # Continuous Gain-Adaptive Trailing MA window (20 -> 8)
        self.assertEqual(UCFG.compute_bull_adaptive_ma_window(-0.10), 20)
        self.assertEqual(UCFG.compute_bull_adaptive_ma_window(0.00), 20)
        self.assertEqual(UCFG.compute_bull_adaptive_ma_window(0.20), 17)
        self.assertEqual(UCFG.compute_bull_adaptive_ma_window(0.40), 14)
        self.assertEqual(UCFG.compute_bull_adaptive_ma_window(0.60), 11)
        self.assertEqual(UCFG.compute_bull_adaptive_ma_window(0.80), 8)
        self.assertEqual(UCFG.compute_bull_adaptive_ma_window(2.50), 8)

        # Strictly causal Tiered ADV Liquidity Cap verification (Spot vs Global Perp)
        self.assertTrue(UCFG.compute_alt_liquidity_cap_krw("KRW-BTC", 5e9) > 1e15)
        self.assertTrue(UCFG.compute_alt_liquidity_cap_krw("KRW-BTC", 5e9, is_perp=True) > 1e15)
        # Global perp TOP4 (ETH/XRP/SOL) -> 50억/order cap
        for top_m in ("KRW-ETH", "KRW-XRP", "KRW-SOL"):
            self.assertAlmostEqual(
                UCFG.compute_alt_liquidity_cap_krw(top_m, 10_000_000_000.0, is_perp=True),
                5_000_000_000.0,
            )
        # Other perp alts -> 3.0x ADV liquidity multiplier (50억 * 3 = 150억 -> Mid tier 0.35% = 5,250만)
        self.assertAlmostEqual(
            UCFG.compute_alt_liquidity_cap_krw("KRW-S", 5_000_000_000.0, is_perp=True),
            15_000_000_000.0 * 0.0035,
        )
        # Spot Small (< 100억): 0.20% / FILL 0.12%
        self.assertAlmostEqual(UCFG.compute_alt_liquidity_cap_krw("KRW-S", 5_000_000_000.0), 10_000_000.0)
        self.assertAlmostEqual(UCFG.compute_alt_liquidity_cap_krw("KRW-S", 5_000_000_000.0, is_fill=True), 6_000_000.0)
        # Spot Mid (100~500억): 0.35% / FILL 0.20%
        self.assertAlmostEqual(UCFG.compute_alt_liquidity_cap_krw("KRW-M", 20_000_000_000.0), 70_000_000.0)
        self.assertAlmostEqual(UCFG.compute_alt_liquidity_cap_krw("KRW-M", 20_000_000_000.0, is_fill=True), 40_000_000.0)
        # Spot Mega (>= 500억): 0.75% / FILL 0.40%
        self.assertAlmostEqual(UCFG.compute_alt_liquidity_cap_krw("KRW-ETH", 100_000_000_000.0), 750_000_000.0)
        self.assertAlmostEqual(UCFG.compute_alt_liquidity_cap_krw("KRW-ETH", 100_000_000_000.0, is_fill=True), 400_000_000.0)
        # Fallback when turnover missing -> conservative defaults
        self.assertAlmostEqual(UCFG.compute_alt_liquidity_cap_krw("KRW-X", None), 5_000_000.0)
        self.assertAlmostEqual(UCFG.compute_alt_liquidity_cap_krw("KRW-X", None, is_fill=True), 1_500_000.0)

    def test_macro_regime_classification(self):
        # Rising trend -> MACRO_BULL (90:10)
        bull_btc = _make_bars([100.0 + i * 0.5 for i in range(210)])
        r_bull = UALLOC.evaluate_macro_regime(bull_btc)
        self.assertEqual(r_bull["regime"], UCFG.REGIME_MACRO_BULL)
        self.assertEqual(r_bull["target_long_weight"], 0.90)
        self.assertTrue(r_bull["macro_bull"])
        self.assertTrue(r_bull["up20_entry_band"])
        self.assertFalse(r_bull["full_bear"])

        # Falling trend -> MACRO_BEAR (40:60)
        bear_btc = _make_bars([300.0 - i * 0.8 for i in range(210)])
        r_bear = UALLOC.evaluate_macro_regime(bear_btc)
        self.assertEqual(r_bear["regime"], UCFG.REGIME_MACRO_BEAR)
        self.assertEqual(r_bear["target_long_weight"], 0.40)
        self.assertTrue(r_bear["full_bear"])
        self.assertFalse(r_bear["up20_entry_band"])

        # Above MA200, below MA50 -> TRANSITION (60:40)
        trans_closes = [100.0 + i * 1.0 for i in range(180)] + [280.0 - i * 1.8 for i in range(30)]
        r_trans = UALLOC.evaluate_macro_regime(_make_bars(trans_closes))
        self.assertEqual(r_trans["regime"], UCFG.REGIME_TRANSITION)
        self.assertEqual(r_trans["target_long_weight"], 0.60)
        self.assertTrue(r_trans["up200"])
        self.assertFalse(r_trans["up50"])

    def test_idle_cash_reallocation_deadband_cooldown_and_never_force_closes(self):
        # Within 15%p deadband (78% vs 90% target -> 12%p gap < 15%p) -> NONE
        p0 = UALLOC.plan_idle_cash_reallocation(6_240_000, 3_000_000, 1_760_000, 1_760_000, 0.90)
        self.assertEqual(p0["direction"], "NONE")
        self.assertEqual(p0["reason"], "WITHIN_DEADBAND")

        # Inside 30-day cooldown -> COOLDOWN_ACTIVE even if gap is 50%p!
        p_cd = UALLOC.plan_idle_cash_reallocation(
            3_200_000, 1_000_000, 4_800_000, 500_000, 0.90, current_day=1020, last_transfer_day=1000
        )
        self.assertEqual(p_cd["direction"], "NONE")
        self.assertEqual(p_cd["reason"], "COOLDOWN_ACTIVE")

        # After 30-day cooldown elapsed, beyond deadband (40% vs 90% target), caps at 500k free cash, 0.15% fee!
        p1 = UALLOC.plan_idle_cash_reallocation(
            3_200_000, 1_000_000, 4_800_000, 500_000, 0.90, current_day=1030, last_transfer_day=1000
        )
        self.assertEqual(p1["direction"], "SHORT_TO_LONG")
        self.assertAlmostEqual(p1["gross_amount_krw"], 500_000.0)
        self.assertAlmostEqual(p1["fee_krw"], 750.0)
        self.assertAlmostEqual(p1["net_amount_krw"], 499_250.0)

        # Bull -> Bear (90% -> 40%), moves idle cash LONG -> SHORT with 0.15% fee
        p2 = UALLOC.plan_idle_cash_reallocation(7_200_000, 3_000_000, 800_000, 800_000, 0.40)
        self.assertEqual(p2["direction"], "LONG_TO_SHORT")
        self.assertAlmostEqual(p2["gross_amount_krw"], 3_000_000.0)
        self.assertAlmostEqual(p2["fee_krw"], 4_500.0)

    def test_month_end_savings_withdraw_and_refill(self):
        # Positive month: 20% of +1,000,000 -> +200,000 to savings
        c1, pool1, d1 = UALLOC.apply_month_end_savings(5_000_000, 0, 1_000_000)
        self.assertAlmostEqual(c1, 4_800_000)
        self.assertAlmostEqual(pool1, 200_000)
        self.assertAlmostEqual(d1, 200_000)

        # Negative month: -500,000 refilled up to available savings (200,000)
        c2, pool2, d2 = UALLOC.apply_month_end_savings(4_000_000, 200_000, -500_000)
        self.assertAlmostEqual(c2, 4_200_000)
        self.assertAlmostEqual(pool2, 0.0)
        self.assertAlmostEqual(d2, -200_000)


class TestUnifiedLongEngine(unittest.TestCase):
    def test_bull_leader_inverse_vol_and_breadth_fallback(self):
        # Macro bull BTC + 2 alts with different volatilities (low-vol alt must get higher weight!)
        btc = _make_bars([100.0 + i * 0.5 for i in range(210)])
        calm_closes = [100.0 + i * 0.6 for i in range(210)]
        wild_closes = [100.0 + i * 0.7 + (8.0 if i % 2 == 0 else -8.0) for i in range(210)]
        # Make last bar strictly above MA20/MA50 and 21d mom > 0
        wild_closes[-1] = wild_closes[-2] + 15.0
        histories = {
            "KRW-BTC": btc,
            "KRW-CALM": _make_bars(calm_closes),
            "KRW-WILD": _make_bars(wild_closes),
        }
        sig_day = btc[-1][0]
        plan = ULONG.generate_daily_plan(histories, sig_day)
        w = plan["bull_target_weights"]
        self.assertIsNotNone(w)
        self.assertAlmostEqual(sum(w.values()), UCFG.BULL_CAP, places=6)
        # Calm leader receives strictly higher weight than wild leader under 1/vol20 weighting
        self.assertGreater(w["KRW-CALM"], w["KRW-WILD"])
        self.assertIn("research_snapshot", {"research_snapshot": plan["bull_research"]["KRW-CALM"]})

        # Low breadth (<50% alts above MA50) -> falls back to BTC 100% of BULL_CAP
        weak_alt = _make_bars([200.0 - i * 0.5 for i in range(210)])
        histories_low_br = {"KRW-BTC": btc, "KRW-W1": weak_alt, "KRW-W2": weak_alt, "KRW-CALM": _make_bars(calm_closes)}
        plan_btc = ULONG.generate_daily_plan(histories_low_br, sig_day)
        self.assertEqual(plan_btc["bull_target_weights"], {"KRW-BTC": UCFG.BULL_CAP})

    def test_flush_single_ice_age_circuit_breaker_and_d5_guard(self):
        # Full ice-age BTC (<= MA50 & <= MA200), slow bleed (d14 = -4% > -10%) -> FLUSH MUST BE OFF!
        slow_btc = [300.0 - i * 0.5 for i in range(210)]
        # Create 6 coins crashing -6% on last day (breadth down >= 6) with RSI2 < 10 and d5 = -15%
        alt_base = [100.0] * 204 + [98.0, 96.0, 94.0, 92.0, 90.0, 84.0]
        histories = {"KRW-BTC": _make_bars(slow_btc)}
        for k in range(6):
            histories[f"KRW-A{k}"] = _make_bars(alt_base)
        sig_day = histories["KRW-BTC"][-1][0]
        plan_blocked = ULONG.generate_daily_plan(histories, sig_day)
        self.assertEqual([o for o in plan_blocked["limit_orders"] if o["sleeve"] == "FLUSH"], [])

        # Now make BTC plunge -15% in last 14 days (d14 <= -10%) -> FLUSH TURNS ON!
        panic_btc = list(slow_btc)
        panic_btc[-1] = panic_btc[-15] * 0.85
        histories["KRW-BTC"] = _make_bars(panic_btc)
        # Also add a vertical freefall coin (d5 = -35% < -30%) which MUST be rejected!
        ff_alt = [100.0] * 204 + [100.0, 90.0, 80.0, 74.0, 69.0, 64.0]
        histories["KRW-FREEFALL"] = _make_bars(ff_alt)
        plan_on = ULONG.generate_daily_plan(histories, sig_day)
        flush_mkts = {o["market"] for o in plan_on["limit_orders"] if o["sleeve"] == "FLUSH"}
        self.assertIn("KRW-A0", flush_mkts)
        self.assertNotIn("KRW-FREEFALL", flush_mkts)

    def test_rel_close_based_stop_ignores_intraday_wick(self):
        pos = {"sleeve": "REL", "entry_price": 100.0, "days_held": 5, "exit_next_open": False}
        # Intraday low hits 75 (-25%), but closes at 85 (-15%) -> HOLD!
        rows_wick = [(1000 + i, 95.0, 96.0, 75.0, 85.0, 100.0, 1e9) for i in range(6)]
        res1 = ULONG.evaluate_daily_exit(pos, rows_wick, 5)
        self.assertEqual(res1["action"], "HOLD")
        # Close drops to 79 (-21% <= -20%) -> FLAG_NEXT_OPEN!
        rows_stop = list(rows_wick) + [(1006, 85.0, 86.0, 78.0, 79.0, 100.0, 1e9)]
        res2 = ULONG.evaluate_daily_exit(pos, rows_stop, 6)
        self.assertEqual(res2["action"], "FLAG_NEXT_OPEN")
        self.assertEqual(res2["reason"], "REL_STOP_20_CLOSE")

    def test_fill_rsi_guard_tiered_adv_cap_and_yield_priority(self):
        # Pre-crash BTC 60m steady downtrend -> RSI14 <= 65 -> allowed, 25% of 20M = 5M:
        # KRW-A (20억/일 small -> 0.12% = 240만), KRW-B (1000억/일 mega -> 0.40% = 4억 -> 500만 full 25%),
        # KRW-C (missing turnover -> conservative 150만 fallback)
        low_rsi_btc = [100.0 - i * 0.3 for i in range(25)] + [92.5 * 0.97]
        ev_ok = ULONG.evaluate_fill_event(
            low_rsi_btc,
            {"KRW-A": -0.05, "KRW-B": -0.04, "KRW-C": -0.035, "KRW-D": -0.01},
            long_active_equity_krw=20_000_000.0,
            alt_prev_daily_values={"KRW-A": 2_000_000_000.0, "KRW-B": 100_000_000_000.0},
        )
        self.assertTrue(ev_ok["triggered"])
        self.assertEqual([o["market"] for o in ev_ok["orders"]], ["KRW-A", "KRW-B", "KRW-C"])
        self.assertAlmostEqual(ev_ok["orders"][0]["size_krw"], 2_400_000.0)
        self.assertAlmostEqual(ev_ok["orders"][1]["size_krw"], 5_000_000.0)
        self.assertAlmostEqual(ev_ok["orders"][2]["size_krw"], 1_500_000.0)

        # Pre-crash overheated BTC 60m -> RSI14 > 65 -> blocked!
        hot_btc = [100.0 + i * 1.5 for i in range(25)] + [136.0 * 0.97]
        ev_hot = ULONG.evaluate_fill_event(hot_btc, {"KRW-A": -0.05}, long_active_equity_krw=8_000_000.0)
        self.assertFalse(ev_hot["triggered"])
        self.assertEqual(ev_hot["reason"], "BLOCKED_PRE_CRASH_BTC_RSI14_GT_65")

        # Yield-to-priority selects same market first, then worst-marked FILL
        open_pos = [
            {"market": "KRW-X", "sleeve": "FILL", "mark_pnl_pct": 1.0, "mark_value_krw": 500_000},
            {"market": "KRW-Y", "sleeve": "FILL", "mark_pnl_pct": -1.5, "mark_value_krw": 500_000},
            {"market": "KRW-Z", "sleeve": "BULL", "mark_pnl_pct": 5.0, "mark_value_krw": 2_000_000},
        ]
        victims = ULONG.plan_fill_yield_victims(open_pos, "KRW-X", needed_cash_krw=800_000, free_cash_krw=100_000)
        self.assertEqual([v["market"] for v in victims], ["KRW-X", "KRW-Y"])

    def test_nine_year_universal_guards(self):
        self.assertEqual(UCFG.BULL_MAX_MOM21, 1.20)
        self.assertEqual(UCFG.LONG_CLOSE_STOP_PCT, 0.15)
        self.assertEqual(UCFG.REL_BTC_D14_MAX_PCT, 20.0)

        # 1) BULL_LEADER excludes parabolic blow-off alt (> +120% in 21d)
        btc = _make_bars([100.0 + i * 0.5 for i in range(210)])
        steady = _make_bars([100.0 + i * 0.6 for i in range(210)])
        blowoff_c = [100.0 + i * 0.5 for i in range(189)] + [195.0 + i * 18.0 for i in range(21)]
        histories = {"KRW-BTC": btc, "KRW-STEADY": steady, "KRW-BLOWOFF": _make_bars(blowoff_c)}
        plan = ULONG.generate_daily_plan(histories, btc[-1][0])
        self.assertIn("KRW-STEADY", plan["bull_target_weights"])
        self.assertNotIn("KRW-BLOWOFF", plan["bull_target_weights"])

        # 2) LONG close-based -15% stop ignores intraday wick, flags close <= -15%
        lpos = {"sleeve": "LONG", "entry_price": 100.0, "days_held": 3, "exit_next_open": False}
        rows_wick = [(1000 + i, 95.0, 96.0, 78.0, 88.0, 100.0, 1e9) for i in range(5)]
        self.assertEqual(ULONG.evaluate_daily_exit(lpos, rows_wick, 4)["action"], "HOLD")
        rows_hit = list(rows_wick) + [(1005, 88.0, 89.0, 83.0, 84.5, 100.0, 1e9)]
        dec = ULONG.evaluate_daily_exit(lpos, rows_hit, 5)
        self.assertEqual(dec["action"], "FLAG_NEXT_OPEN")
        self.assertEqual(dec["reason"], "LONG_STOP_15_CLOSE")

        # 3) REL blocked when BTC 14d return > +20% (parabolic BTC fake-z trap)
        btc_parabolic = [100.0 + i * 0.2 for i in range(196)] + [140.0 + i * 3.5 for i in range(14)]
        alt_lag = [100.0 + i * 0.25 for i in range(210)]
        h_rel = {"KRW-BTC": _make_bars(btc_parabolic), "KRW-LAG": _make_bars(alt_lag)}
        plan_rel = ULONG.generate_daily_plan(h_rel, h_rel["KRW-BTC"][-1][0])
        self.assertGreater(plan_rel["regime"]["btc_d14_pct"], 20.0)
        self.assertEqual(plan_rel["rel_orders"], [])

    def test_v042_bull_adaptive_ma_hysteresis_flush_ice_scale_and_rel_sync_exit(self):
        # 1) BULL +1% MA20 entry hysteresis band: +0.3% above MA20 blocks fresh entry, +1.5% allows it
        flat_up = [100.0 + i * 0.2 for i in range(190)] + [150.0] * 19 + [150.5]
        h_band = {"KRW-BTC": _make_bars(flat_up), "KRW-ALT": _make_bars([100.0 + i * 0.6 for i in range(210)])}
        sig_d = h_band["KRW-BTC"][-1][0]
        p_blocked = ULONG.generate_daily_plan(h_band, sig_d)
        self.assertTrue(p_blocked["regime"]["up20"])
        self.assertFalse(p_blocked["regime"]["up20_entry_band"])
        self.assertIsNone(p_blocked["bull_target_weights"])

        flat_up[-1] = 153.0  # ~+1.9% >= +1.0% band
        h_band["KRW-BTC"] = _make_bars(flat_up)
        p_ok = ULONG.generate_daily_plan(h_band, sig_d)
        self.assertTrue(p_ok["regime"]["up20_entry_band"])
        self.assertIsNotNone(p_ok["bull_target_weights"])

        # 2) BULL Continuous Gain-Adaptive Trailing MA: at +60% peak gain -> MA11!
        # Construct 25 bars where close < MA11 but close > MA20 -> MUST exit via BULL_ADAPTIVE_MA11_BREAK!
        closes_ad = [100.0] * 10 + [165.0] * 14 + [158.0]  # MA11 ~ 164.4 > 158, MA20 ~ 146.9 < 158
        bpos = {"sleeve": "BULL", "entry_price": 100.0, "days_held": 10, "exit_next_open": False, "max_gain_frac": 0.60}
        dec_ad = ULONG.evaluate_daily_exit(bpos, _make_bars(closes_ad), len(closes_ad) - 1)
        self.assertEqual(dec_ad["action"], "FLAG_NEXT_OPEN")
        self.assertEqual(dec_ad["ma_window"], 11)
        self.assertEqual(dec_ad["reason"], "BULL_ADAPTIVE_MA11_BREAK")
        self.assertAlmostEqual(dec_ad["updated_max_gain_frac"], 0.60)

        # 3) FLUSH ice-age (!up200) scales slot_frac by 0.50x (0.20 -> 0.10)
        slow_btc = [300.0 - i * 0.5 for i in range(210)]
        slow_btc[-1] = slow_btc[-15] * 0.85  # d14 <= -10% so FLUSH is ON, but !up200
        alt_base = [100.0] * 204 + [98.0, 96.0, 94.0, 92.0, 90.0, 84.0]
        h_fl = {"KRW-BTC": _make_bars(slow_btc)}
        for k in range(6):
            h_fl[f"KRW-F{k}"] = _make_bars(alt_base)
        p_fl = ULONG.generate_daily_plan(h_fl, h_fl["KRW-BTC"][-1][0])
        fl_orders = [o for o in p_fl["limit_orders"] if o["sleeve"] == "FLUSH"]
        self.assertTrue(len(fl_orders) >= 1)
        self.assertAlmostEqual(fl_orders[0]["slot_frac"], UCFG.TACTICAL_SLOT_FRAC * UCFG.FLUSH_ICE_AGE_SCALE)

        # 4) REL regime sync exit when btc_up50 is False
        rpos = {"sleeve": "REL", "entry_price": 100.0, "days_held": 5, "exit_next_open": False}
        rows_ok = _make_bars([100.0] * 6)
        dec_rel_sync = ULONG.evaluate_daily_exit(rpos, rows_ok, 5, btc_up50=False)
        self.assertEqual(dec_rel_sync["action"], "FLAG_NEXT_OPEN")
        self.assertEqual(dec_rel_sync["reason"], "REL_REGIME_BTC_BELOW_MA50")


class TestUnifiedShortEngine(unittest.TestCase):
    def test_rej_quarter_size_when_btc_above_ma20_and_full_size_when_below(self):
        # BTC <= MA50, but rebounding ABOVE MA20 (up20=True, up50=False) -> REJ size_scale MUST be 0.25 (v0.4.2)!
        btc_rebound = [300.0 - i * 0.8 for i in range(202)] + [138.4 + i * 0.8 for i in range(8)]
        # Coin < MA50, prev_rsi2 >= 75 (3 up days), today red reversal (c < o & c < prev_c), prev_d5 <= 25%
        alt_c = [150.0 - i * 0.3 for i in range(205)] + [89.0, 91.0, 93.0, 95.0, 92.0]
        alt_o = [c * 0.995 for c in alt_c]
        alt_o[-1] = 95.5  # red reversal candle today
        histories = {
            "KRW-BTC": _make_bars(btc_rebound),
            "KRW-ALT": _make_bars(alt_c, opens=alt_o),
        }
        sig_day = histories["KRW-BTC"][-1][0]
        res_up20 = USHORT.generate_daily_short_signals(histories, sig_day, perp_eligible_markets={"KRW-ALT"})
        self.assertTrue(res_up20["regime"]["up20"])
        self.assertFalse(res_up20["regime"]["up50"])
        self.assertEqual(len(res_up20["signals"]), 1)
        self.assertEqual(res_up20["signals"][0]["sleeve"], "REJ")
        self.assertAlmostEqual(res_up20["signals"][0]["size_scale"], 0.25)

        # Now BTC <= MA20 and <= MA50 -> REJ size_scale MUST be 1.00!
        btc_down = [300.0 - i * 0.8 for i in range(210)]
        histories["KRW-BTC"] = _make_bars(btc_down)
        res_dn20 = USHORT.generate_daily_short_signals(histories, sig_day, perp_eligible_markets={"KRW-ALT"})
        self.assertFalse(res_dn20["regime"]["up20"])
        self.assertEqual(res_dn20["signals"][0]["sleeve"], "REJ")
        self.assertAlmostEqual(res_dn20["signals"][0]["size_scale"], 1.0)

    def test_bleed_and_low20_priority_over_rej_in_full_bear(self):
        # Full ice-age BTC with moderate RSI(14) > 35 (gently declining with alternating small bounces)
        btc_c = [400.0 - i * 0.6 + (2.0 if i % 2 == 0 else -2.0) for i in range(210)]
        # LOW20 coin: closes below min of prev 20 lows, d5 >= -15%
        low20_c = [150.0] * 185 + [100.0] * 24 + [92.0]
        low20_l = [c * 0.99 for c in low20_c]
        low20_l[-1] = 91.0
        # BLEED coin: below MA50, yesterday >= prev MA20, today freshly crosses < MA20, -12% <= d5 <= 0%,
        # and NOT breaking prev 20d low (earlier wick dipped to 94) so pure BLEED fires!
        bleed_c = [180.0] * 160 + [100.0] * 49 + [97.0]
        bleed_l = [c * 0.99 for c in bleed_c]
        bleed_l[-10] = 94.0
        histories = {
            "KRW-BTC": _make_bars(btc_c),
            "KRW-LOW": _make_bars(low20_c, lows=low20_l),
            "KRW-BLD": _make_bars(bleed_c, lows=bleed_l),
        }
        sig_day = histories["KRW-BTC"][-1][0]
        res = USHORT.generate_daily_short_signals(histories, sig_day, perp_eligible_markets={"KRW-LOW", "KRW-BLD"})
        self.assertTrue(res["regime"]["full_bear"])
        self.assertGreater(res["regime"]["btc_rsi14"], 35.0)
        by_m = {s["market"]: s for s in res["signals"]}
        self.assertEqual(by_m["KRW-LOW"]["sleeve"], "LOW20")
        self.assertEqual(by_m["KRW-LOW"]["priority"], 0)
        self.assertEqual(by_m["KRW-BLD"]["sleeve"], "BLEED")
        self.assertEqual(by_m["KRW-BLD"]["priority"], 0)

    def test_short_s2_close_stop_12_ma20_break_tp6_and_liq_guard(self):
        pos = {"sleeve": "REJ", "entry_price": 100.0, "days_held": 2, "hold_days": 7, "exit_next_open": False}
        # 1) Intraday spike to 125 (+25%) closing at 108 (+8%, still below MA20=120) -> HOLD (wick-immune!)
        base_c = [125.0] * 18 + [102.0, 108.0]
        base_h = [126.0] * 18 + [105.0, 125.0]
        rows_hold = _make_bars(base_c, highs=base_h)
        r_hold = USHORT.evaluate_short_exit(pos, rows_hold, 19)
        self.assertEqual(r_hold["action"], "HOLD")

        # 2) Close at 113 (+13% >= +12% stop) -> FLAG_NEXT_OPEN (`SHORT_STOP_12_CLOSE`)
        rows_stop = _make_bars([125.0] * 19 + [113.0])
        r_stop = USHORT.evaluate_short_exit(pos, rows_stop, 19)
        self.assertEqual(r_stop["action"], "FLAG_NEXT_OPEN")
        self.assertEqual(r_stop["reason"], "SHORT_STOP_12_CLOSE")

        # 3) Close at 105 (< +12% stop) BUT above MA20 (~100) -> FLAG_NEXT_OPEN (`SHORT_MA20_BREAK`)
        rows_ma20 = _make_bars([99.0] * 19 + [105.0])
        r_ma20 = USHORT.evaluate_short_exit(pos, rows_ma20, 19)
        self.assertEqual(r_ma20["action"], "FLAG_NEXT_OPEN")
        self.assertEqual(r_ma20["reason"], "SHORT_MA20_BREAK")

        # 4) Close drops to 93.5 (-6.5% <= -6% profit lock, below MA20=120) -> FLAG_NEXT_OPEN (`SHORT_TP_6_CLOSE`)
        rows_tp = _make_bars([125.0] * 19 + [93.5])
        r_tp = USHORT.evaluate_short_exit(pos, rows_tp, 19)
        self.assertEqual(r_tp["action"], "FLAG_NEXT_OPEN")
        self.assertEqual(r_tp["reason"], "SHORT_TP_6_CLOSE")

        # 5) Extreme +96% intraday spike -> bought back at +60% (0.4.3, AG #140), before the liquidation price is reached
        rows_liq = _make_bars([100.0, 150.0], highs=[101.0, 196.0])
        r_liq = USHORT.evaluate_short_exit(pos, rows_liq, 1)
        self.assertEqual((r_liq["action"], r_liq["reason"], r_liq["fill_price"]), ("EXIT_CLOSE", "SHORT_EMERGENCY_STOP_60", pos["entry_price"] * 1.60))

    def test_perp_flush_activates_only_when_spot_flush_off_and_breadth_ge_6(self):
        # Full bear BTC with slow bleed (d14 > -10%) -> Spot FLUSH is OFF, breadth >= 6 -> PERP_FLUSH MUST TURN ON!
        slow_btc = [300.0 - i * 0.5 for i in range(210)]
        alt_dip = [100.0] * 204 + [98.0, 96.0, 94.0, 92.0, 90.0, 84.0]  # d5 = -14.3% >= -20%, RSI2 < 15
        alt_ff = [100.0] * 204 + [100.0, 92.0, 85.0, 80.0, 77.0, 72.0]  # d5 = -28% < -20% -> rejected!
        histories = {"KRW-BTC": _make_bars(slow_btc)}
        for k in range(6):
            histories[f"KRW-P{k}"] = _make_bars(alt_dip, value_krw=20_000_000_000.0)
        histories["KRW-FF"] = _make_bars(alt_ff, value_krw=20_000_000_000.0)
        sig_day = histories["KRW-BTC"][-1][0]

        res_on = USHORT.generate_perp_flush_orders(histories, sig_day)
        self.assertFalse(res_on["spot_flush_active"])
        mkts_on = {o["market"] for o in res_on["orders"]}
        self.assertIn("KRW-P0", mkts_on)
        self.assertNotIn("KRW-FF", mkts_on)
        self.assertEqual(res_on["orders"][0]["side"], "LONG")
        self.assertAlmostEqual(res_on["orders"][0]["limit_price"], 84.0 * 0.92)

        # Now make BTC plunge -15% in 14d -> Spot FLUSH turns ON -> PERP_FLUSH MUST BE OFF (zero overlap!)
        panic_btc = list(slow_btc)
        panic_btc[-1] = panic_btc[-15] * 0.85
        histories["KRW-BTC"] = _make_bars(panic_btc)
        res_off = USHORT.generate_perp_flush_orders(histories, sig_day)
        self.assertTrue(res_off["spot_flush_active"])
        self.assertEqual(res_off["orders"], [])

        # Exit rules: close -12% stop, 2d time exit, MA5 reclaim
        ppos = {"sleeve": "PERP_FLUSH", "entry_price": 100.0, "days_held": 1, "exit_next_open": False}
        rows_stop = _make_bars([105.0, 104.0, 103.0, 102.0, 87.5])
        d_stop = USHORT.evaluate_perp_flush_exit(ppos, rows_stop, 4)
        self.assertEqual(d_stop["action"], "FLAG_NEXT_OPEN")
        self.assertEqual(d_stop["reason"], "PERP_FLUSH_STOP_12_CLOSE")
        ppos_t2 = {"sleeve": "PERP_FLUSH", "entry_price": 100.0, "days_held": 2, "exit_next_open": False}
        rows_t2 = _make_bars([105.0, 104.0, 103.0, 102.0, 99.0])
        d_t2 = USHORT.evaluate_perp_flush_exit(ppos_t2, rows_t2, 4)
        self.assertEqual(d_t2["action"], "EXIT_CLOSE")
        self.assertEqual(d_t2["reason"], "PERP_FLUSH_TIME_EXIT")

    def test_zero_lookahead_future_mutation_on_production_engines(self):
        """Mutating all bars strictly AFTER signal_day by 100x must produce 0.0 difference."""
        btc = _make_bars([100.0 + i * 0.5 for i in range(230)])
        alt = _make_bars([100.0 + i * 0.6 for i in range(230)])
        clean = {"KRW-BTC": btc, "KRW-ALT": alt}
        corrupt = copy.deepcopy(clean)
        sig_day = btc[209][0]
        for m in corrupt:
            corrupt[m] = [
                (r[0], r[1] * 100.0, r[2] * 100.0, r[3] * 100.0, r[4] * 100.0, r[5], r[6] * 100.0)
                if r[0] > sig_day else r
                for r in corrupt[m]
            ]
        p_clean = ULONG.generate_daily_plan(clean, sig_day)
        p_corrupt = ULONG.generate_daily_plan(corrupt, sig_day)
        self.assertEqual(p_clean["regime"], p_corrupt["regime"])
        self.assertEqual(p_clean["bull_target_weights"], p_corrupt["bull_target_weights"])
        self.assertEqual(p_clean["limit_orders"], p_corrupt["limit_orders"])
        self.assertEqual(p_clean["rel_orders"], p_corrupt["rel_orders"])

        s_clean = USHORT.generate_daily_short_signals(clean, sig_day, perp_eligible_markets={"KRW-ALT"})
        s_corrupt = USHORT.generate_daily_short_signals(corrupt, sig_day, perp_eligible_markets={"KRW-ALT"})
        self.assertEqual(s_clean, s_corrupt)

        pf_clean = USHORT.generate_perp_flush_orders(clean, sig_day, perp_eligible_markets={"KRW-ALT"})
        pf_corrupt = USHORT.generate_perp_flush_orders(corrupt, sig_day, perp_eligible_markets={"KRW-ALT"})
        self.assertEqual(pf_clean, pf_corrupt)

        # Also prove VALUE_DCA vault and BEAR_CORE_TOP4 evaluators have 0.0 look-ahead
        vd_clean = ULONG.evaluate_value_dca_vault(
            clean, sig_day, total_equity_krw=300_000_000.0, long_active_equity_krw=180_000_000.0,
            long_free_cash_krw=120_000_000.0, current_month_key="2026-06",
        )
        vd_corrupt = ULONG.evaluate_value_dca_vault(
            corrupt, sig_day, total_equity_krw=300_000_000.0, long_active_equity_krw=180_000_000.0,
            long_free_cash_krw=120_000_000.0, current_month_key="2026-06",
        )
        self.assertEqual(vd_clean, vd_corrupt)

        bc_clean = USHORT.generate_bear_core_top4_plan(clean, sig_day, total_equity_krw=300_000_000.0)
        bc_corrupt = USHORT.generate_bear_core_top4_plan(corrupt, sig_day, total_equity_krw=300_000_000.0)
        self.assertEqual(bc_clean, bc_corrupt)

    def test_v042_short_allows_btc_and_bear_core_top4_pyramiding_lifecycle(self):
        # 1) KRW-BTC is now eligible for LOW20 / BLEED / REJ when SHORT_ALLOW_BTC=True
        btc_low = [400.0 - i * 0.6 + (2.0 if i % 2 == 0 else -2.0) for i in range(189)] + [290.0 + (2.0 if i % 2 == 0 else -1.0) for i in range(20)] + [285.0]
        btc_l = [c * 0.998 for c in btc_low]
        btc_l[-1] = 284.0
        h_btc = {"KRW-BTC": _make_bars(btc_low, lows=btc_l)}
        sig_d = h_btc["KRW-BTC"][-1][0]
        res_btc = USHORT.generate_daily_short_signals(h_btc, sig_d, perp_eligible_markets={"KRW-BTC"})
        self.assertTrue(any(s["market"] == "KRW-BTC" for s in res_btc["signals"]))

        # 2) BEAR_CORE_TOP4: FULL_BEAR + BTC RSI14 > 32
        btc_bear = [400.0 - i * 0.6 + (2.0 if i % 2 == 0 else -2.0) for i in range(210)]
        eth_bear = [300.0 - i * 0.5 for i in range(210)]
        xrp_bear = [200.0 - i * 0.4 for i in range(210)]
        sol_bear = [250.0 - i * 0.5 for i in range(210)]
        h_top4 = {
            "KRW-BTC": _make_bars(btc_bear, value_krw=500_000_000_000.0),
            "KRW-ETH": _make_bars(eth_bear, value_krw=200_000_000_000.0),
            "KRW-XRP": _make_bars(xrp_bear, value_krw=150_000_000_000.0),
            "KRW-SOL": _make_bars(sol_bear, value_krw=150_000_000_000.0),
        }
        sd = h_top4["KRW-BTC"][-1][0]

        # Below 2.0억 -> DORMANT
        p_small = USHORT.generate_bear_core_top4_plan(h_top4, sd, total_equity_krw=8_000_000.0)
        self.assertFalse(p_small["switch_on"])
        self.assertEqual(p_small["action"], "INACTIVE_BELOW_MIN_EQUITY")
        self.assertEqual(p_small["orders"], [])

        # At >= 2.0억 -> OPEN_TRANCHE1 across TOP4 (50% of 40%/4 = 5% initial margin each, 1.5x)
        p_open = USHORT.generate_bear_core_top4_plan(h_top4, sd, total_equity_krw=300_000_000.0)
        self.assertTrue(p_open["switch_on"])
        self.assertEqual(p_open["action"], "OPEN_TRANCHE1")
        self.assertEqual(len(p_open["orders"]), 4)
        self.assertAlmostEqual(p_open["orders"][0]["leverage"], 1.5)
        self.assertAlmostEqual(p_open["orders"][0]["init_margin_frac"], 0.05)

        # Margin sizing respects global TOP4 perp cap (50억 notional / 1.5 = 33.33억 margin)
        sz_eth = USHORT.compute_bear_core_margin_size(
            "KRW-ETH", margin_frac=0.10, short_active_equity_krw=1_000_000_000.0, short_free_cash_krw=500_000_000.0
        )
        self.assertAlmostEqual(sz_eth, 100_000_000.0)

        # Fail-safe regime exit when NOT full_bear even if equity dipped below 2.0억
        bull_btc = _make_bars([100.0 + i * 0.5 for i in range(210)])
        p_exit = USHORT.generate_bear_core_top4_plan(
            {"KRW-BTC": bull_btc},
            bull_btc[-1][0],
            total_equity_krw=150_000_000.0,
            open_bear_core_positions=[{"market": "KRW-BTC"}, {"market": "KRW-ETH"}],
        )
        self.assertEqual(p_exit["action"], "EXIT_ALL_NEXT_OPEN")
        self.assertEqual(p_exit["exit_markets"], ["KRW-BTC", "KRW-ETH"])

        # Evaluator: profit-confirmed -4% drop with RSI2 > 15 -> PYRAMID_NEXT_OPEN
        pos_t1 = {"market": "KRW-ETH", "entry_price": 100.0, "leverage": 1.5, "tranche": 1, "exit_next_open": False}
        # Rebound bar at 95.5 (after dip to 94.0) keeps close <= 96 (-4%) while lifting RSI2 > 15!
        rows_pyr = _make_bars([110.0] * 17 + [97.0, 94.0, 95.5])
        d_pyr = USHORT.evaluate_bear_core_exit_or_pyramid(pos_t1, rows_pyr, 19)
        self.assertEqual(d_pyr["action"], "PYRAMID_NEXT_OPEN")

        # Close stop at 15%/1.5 = +10% -> BEAR_CORE_STOP_CLOSE
        rows_stp = _make_bars([120.0] * 19 + [110.5])
        d_stp = USHORT.evaluate_bear_core_exit_or_pyramid(pos_t1, rows_stp, 19)
        self.assertEqual(d_stp["action"], "FLAG_NEXT_OPEN")
        self.assertEqual(d_stp["reason"], "BEAR_CORE_STOP_CLOSE")

        # MA20 reclaim -> BEAR_CORE_MA20_BREAK
        rows_m20 = _make_bars([95.0] * 19 + [102.0])
        d_m20 = USHORT.evaluate_bear_core_exit_or_pyramid(pos_t1, rows_m20, 19)
        self.assertEqual(d_m20["action"], "FLAG_NEXT_OPEN")
        self.assertEqual(d_m20["reason"], "BEAR_CORE_MA20_BREAK")

        # Liquidation guard at 1 + 0.85/1.5 = 1.5667 -> LIQUIDATE
        rows_lq = _make_bars([100.0, 130.0], highs=[101.0, 157.0])
        d_lq = USHORT.evaluate_bear_core_exit_or_pyramid(pos_t1, rows_lq, 1)
        self.assertEqual(d_lq["action"], "LIQUIDATE")

    def test_value_dca_vault_auto_switch_and_cycle_exit(self):
        """Verify 2.0억 auto-switch, idle>=35% gate, 15% cap, monthly dedup, and fail-safe cycle exit."""
        self.assertEqual(UCFG.VALUE_DCA_MIN_EQUITY_KRW, 200_000_000.0)
        self.assertEqual(UCFG.VALUE_DCA_MAX_EQUITY_FRAC, 0.15)
        self.assertEqual(UCFG.VALUE_DCA_MONTHLY_STEP_FRAC, 0.05)
        self.assertEqual(UCFG.VALUE_DCA_DISCOUNT_MA200_MULT, 0.85)
        self.assertEqual(UCFG.VALUE_DCA_OVERHEAT_MA200_MULT, 1.40)

        # Deep-value bear BTC: flat 100 for 199 days, then crashes to 70 (< MA200*0.85 ~ 84.9)
        deep_btc = _make_bars([100.0] * 199 + [70.0], value_krw=500_000_000_000.0)
        deep_eth = _make_bars([100.0] * 199 + [65.0], value_krw=200_000_000_000.0)
        h_deep = {"KRW-BTC": deep_btc, "KRW-ETH": deep_eth}
        sig_d = deep_btc[-1][0]

        # 1. Small seed (800만 or 1.99억) -> DORMANT (switch_on=False, 0 orders!)
        for small_eq in (8_000_000.0, 199_000_000.0):
            res_off = ULONG.evaluate_value_dca_vault(
                h_deep, sig_d, total_equity_krw=small_eq, long_active_equity_krw=small_eq * 0.5,
                long_free_cash_krw=small_eq * 0.4, current_month_key="2026-06",
            )
            self.assertFalse(res_off["switch_on"])
            self.assertEqual(res_off["action"], "INACTIVE_BELOW_MIN_EQUITY")
            self.assertEqual(res_off["orders"], [])

        # 2. Large seed (2.0억) + idle >= 35% + deep value -> BUY 5% step (1,000만) split 50:50 BTC/ETH
        res_buy = ULONG.evaluate_value_dca_vault(
            h_deep, sig_d, total_equity_krw=200_000_000.0, long_active_equity_krw=100_000_000.0,
            long_free_cash_krw=60_000_000.0, current_month_key="2026-06",
        )
        self.assertTrue(res_buy["switch_on"])
        self.assertEqual(res_buy["action"], "BUY")
        self.assertEqual({o["market"] for o in res_buy["orders"]}, {"KRW-BTC", "KRW-ETH"})
        self.assertAlmostEqual(sum(o["size_krw"] for o in res_buy["orders"]), 10_000_000.0)

        # 3. Same month dedup -> SKIP
        res_dup = ULONG.evaluate_value_dca_vault(
            h_deep, sig_d, total_equity_krw=200_000_000.0, long_active_equity_krw=100_000_000.0,
            long_free_cash_krw=60_000_000.0, last_dca_month_key="2026-06", current_month_key="2026-06",
        )
        self.assertEqual(res_dup["action"], "SKIP_ALREADY_BOUGHT_MONTH")

        # 4. Low idle cash (< 35%) -> SKIP
        res_low = ULONG.evaluate_value_dca_vault(
            h_deep, sig_d, total_equity_krw=200_000_000.0, long_active_equity_krw=100_000_000.0,
            long_free_cash_krw=20_000_000.0, current_month_key="2026-07",
        )
        self.assertEqual(res_low["action"], "SKIP_LOW_IDLE_CASH")

        # 5. Vault already at 15% cap (3,000만 on 2.0억) -> SKIP_VAULT_CAP_FULL
        res_cap = ULONG.evaluate_value_dca_vault(
            h_deep, sig_d, total_equity_krw=200_000_000.0, long_active_equity_krw=100_000_000.0,
            long_free_cash_krw=60_000_000.0,
            vault_positions=[{"market": "KRW-BTC", "mark_value_krw": 15_000_000.0}, {"market": "KRW-ETH", "mark_value_krw": 15_000_000.0}],
            current_month_key="2026-07",
        )
        self.assertEqual(res_cap["action"], "SKIP_VAULT_CAP_FULL")

        # 6. Cycle Overheat Exit: BTC peaked > MA200*1.40 within last 60d AND broke < MA50
        #    MUST fire EXIT_ALL_NEXT_OPEN even if total_equity temporarily dipped below 2.0억!
        cycle_closes = [100.0] * 170 + [180.0] * 30 + [175.0] * 25 + [165.0]  # MA200~121, max60=180 > 121*1.4=169, MA50~176 > 165
        h_exit = {"KRW-BTC": _make_bars(cycle_closes), "KRW-ETH": _make_bars(cycle_closes)}
        sig_ex = h_exit["KRW-BTC"][-1][0]
        res_ex = ULONG.evaluate_value_dca_vault(
            h_exit, sig_ex, total_equity_krw=150_000_000.0, long_active_equity_krw=90_000_000.0,
            long_free_cash_krw=20_000_000.0,
            vault_positions=[{"market": "KRW-BTC", "mark_value_krw": 12_000_000.0}, {"market": "KRW-ETH", "mark_value_krw": 12_000_000.0}],
        )
        self.assertEqual(res_ex["action"], "EXIT_ALL_NEXT_OPEN")
        self.assertEqual(res_ex["exit_markets"], ["KRW-BTC", "KRW-ETH"])


if __name__ == "__main__":
    unittest.main()

