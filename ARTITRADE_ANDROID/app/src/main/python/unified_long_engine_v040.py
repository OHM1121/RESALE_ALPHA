"""0.4.0 (owner 2026-12-31): Pure rules engine for `UNIFIED_LONG` (Upbit KRW Spot, 8 slots).

Integrates all 5 validated spot sleeves into ONE unified long account with strict zero look-ahead
and rich `research_snapshot` metadata on every signal for CC's research-history & post-exit-high stack:
  1. BULL_LEADER : Macro Bull (BTC > MA50 & > MA200) AND BTC > MA20, max 50% equity, 14-day rebalance,
                   inverse-volatility (1 / 20d_vol) weighted top-4 21d leaders (>MA20, >MA50, >=50억),
                   falls back to BTC 100% of BULL_CAP when alt breadth (>MA50) < 50%; individual MA20
                   break flags next-open exit.
  2. LONG        : Macro Bull + breadth down >= 6 coins (<= -5%), RSI(2) < 10, close > MA150, >= 30억,
                   resting BUY limit -4% (fills only on 0.4% penetration), exit > MA5 next open or 10d close.
  3. FLUSH       : BTC <= MA50 + breadth down >= 6, RSI(2) < 10, 5d return >= -30%, >= 30억,
                   SINGLE ICE-AGE CIRCUIT BREAKER: if BTC <= MA200, ON only when BTC 14d <= -10%,
                   resting BUY limit -8% (0.4% penetration), exit > MA5 next open or 3d close.
  4. REL         : 60d coin/BTC z-score <= -2.0, green candle (close > open), close > MA50, >= 10억,
                   top 5 lowest z next-open market buy, close-based -20% stop next open or 30d close.
  5. FILL        : Intraday 60m BTC 1h <= -2.0% AND pre-crash completed BTC 60m Wilder RSI(14) <= 65.0
                   (fail-closed if 60m bars missing), top 3 deepest alts, 15% equity capped at 150만 KRW,
                   +3% resting limit TP / 24h market exit; yields slots/cash to higher-priority daily sleeves.

Pure rules, zero I/O, zero network, zero look-ahead.
"""
from __future__ import annotations

import unified_regime_allocator_v040 as ALLOC
import unified_strategy_config_v040 as CFG

VERSION = "UNIFIED_LONG_ENGINE_V042"


# ------------------------------------------------------------------
# Helper: Rich Research Snapshot for CC's History & Post-Exit-High Stack
# ------------------------------------------------------------------
def _build_long_research_snapshot(
    sleeve,
    signal_day,
    market,
    regime_info,
    breadth_info,
    reason_ko,
    extra=None,
):
    snap = {
        "engine_version": VERSION,
        "account": "UNIFIED_LONG",
        "exchange": CFG.EXCHANGE_ROUTING["UNIFIED_LONG"],
        "sleeve": sleeve,
        "signal_day": signal_day,
        "market": market,
        "regime": regime_info["regime"],
        "btc_close": regime_info["btc_close"],
        "btc_ma20": regime_info["btc_ma20"],
        "btc_ma50": regime_info["btc_ma50"],
        "btc_ma200": regime_info["btc_ma200"],
        "btc_rsi14": regime_info["btc_rsi14"],
        "btc_d14_pct": regime_info["btc_d14_pct"],
        "breadth_down5_count": breadth_info["down5_count"],
        "breadth_above_ma50_ratio": breadth_info["above_ma50_ratio"],
        "reason_ko": reason_ko,
    }
    if extra:
        snap.update(extra)
    return snap


# ------------------------------------------------------------------
# 1. Daily End-of-Day Signal Planner (Strictly Causal <= signal_day)
# ------------------------------------------------------------------
def generate_daily_plan(
    histories,
    signal_day,
    open_positions=None,
    last_bull_rebal_day=-999999,
):
    """Evaluate all daily UNIFIED_LONG sleeves on completed `signal_day` (v0.4.2)."""
    open_positions = list(open_positions or [])
    btc_rows = histories.get("KRW-BTC")
    regime = ALLOC.evaluate_macro_regime(btc_rows, signal_day)
    breadth = CFG.market_breadth_stats(histories, signal_day)
    if regime is None:
        return {
            "regime": None,
            "breadth": breadth,
            "bull_target_weights": None,
            "bull_rebal_triggered": False,
            "bull_research": {},
            "limit_orders": [],
            "rel_orders": [],
        }

    up20 = regime["up20"]
    up20_entry_band = regime.get("up20_entry_band", up20)
    up50 = regime["up50"]
    up200 = regime["up200"]
    mb = regime["macro_bull"]
    br50 = breadth["above_ma50_ratio"]
    bdn = breadth["down5_count"]

    # Map BTC close by day strictly <= signal_day for REL z-score
    btc_idx = CFG.find_day_index(btc_rows, signal_day)
    btc_close_by_day = {r[0]: r[4] for r in btc_rows[:btc_idx + 1]}

    # --- Sleeve 1: BULL_LEADER (v0.4.2: fresh entry requires BTC >= MA20 * 1.01; exit stays < MA20) ---
    bull_held = [p["market"] for p in open_positions if p.get("sleeve") == "BULL"]
    bull_target_weights = None
    bull_rebal_triggered = False
    bull_research = {}

    if (not mb) or (not up20):
        if bull_held:
            bull_target_weights = {}
            bull_rebal_triggered = True
    elif (not bull_held) and (not up20_entry_band):
        pass  # v0.4.2 hysteresis: wait for BTC close >= MA20 * 1.01 before fresh BULL entry
    elif br50 < CFG.BULL_BREADTH_MIN:
        if (not bull_held) or (bull_held != ["KRW-BTC"] and (signal_day - last_bull_rebal_day) >= CFG.BULL_REBAL_DAYS):
            bull_target_weights = {"KRW-BTC": CFG.BULL_CAP}
            bull_rebal_triggered = True
            bull_research["KRW-BTC"] = _build_long_research_snapshot(
                "BULL",
                signal_day,
                "KRW-BTC",
                regime,
                breadth,
                "BULL_LEADER BTC 독주(알트 브레드스 < 50%, 60% 비중, MA20+1% 확정)",
                {"target_weight": CFG.BULL_CAP, "mode": "BTC_ONLY"},
            )
    else:
        if (not bull_held) or ((signal_day - last_bull_rebal_day) >= CFG.BULL_REBAL_DAYS):
            scored = []
            for m, rows in histories.items():
                idx = CFG.find_day_index(rows, signal_day)
                if idx is None or idx < CFG.MIN_LISTING_DAYS:
                    continue
                row = rows[idx]
                if row[6] < CFG.BULL_MIN_VALUE_KRW:
                    continue
                closes = [r[4] for r in rows[:idx + 1]]
                c_now = closes[idx]
                c_old = closes[idx - CFG.BULL_MOM_LOOKBACK]
                if c_old <= 0.0:
                    continue
                mom21 = c_now / c_old - 1.0
                if mom21 <= 0.0:
                    continue
                if m != "KRW-BTC" and mom21 > CFG.BULL_MAX_MOM21:
                    continue
                m20 = CFG.sma(closes, CFG.MA_FAST, idx)
                m50 = CFG.sma(closes, CFG.MA_MID, idx)
                if m20 is None or m50 is None or not (c_now > m20 and c_now > m50):
                    continue
                vol20 = CFG.volatility20(closes, idx)
                scored.append((mom21, m, vol20, c_now, m20, m50, row[6]))
            scored.sort(key=lambda x: x[0], reverse=True)
            top = scored[:CFG.BULL_TOP_K]
            if not top:
                bull_target_weights = {"KRW-BTC": CFG.BULL_CAP}
                bull_research["KRW-BTC"] = _build_long_research_snapshot(
                    "BULL",
                    signal_day,
                    "KRW-BTC",
                    regime,
                    breadth,
                    "BULL_LEADER 적격 리더 부재 -> BTC 방어 배분(60%)",
                    {"target_weight": CFG.BULL_CAP, "mode": "BTC_FALLBACK"},
                )
            else:
                inv_list = [(x[1], 1.0 / x[2], x) for x in top]
                inv_sum = sum(w for _, w, _ in inv_list)
                bull_target_weights = {}
                for m, iw, x in inv_list:
                    wf = CFG.BULL_CAP * (iw / inv_sum)
                    bull_target_weights[m] = wf
                    bull_research[m] = _build_long_research_snapshot(
                        "BULL",
                        signal_day,
                        m,
                        regime,
                        breadth,
                        "BULL_LEADER 역변동성 상위 모멘텀 리더(21d>0, >MA20&MA50, 가변MA 트레일링)",
                        {
                            "target_weight": wf,
                            "mom21_pct": x[0] * 100.0,
                            "vol20": x[2],
                            "close": x[3],
                            "ma20": x[4],
                            "ma50": x[5],
                            "value_krw": x[6],
                        },
                    )
            bull_rebal_triggered = True

    # --- Sleeve 2 (LONG) & Sleeve 3 (FLUSH, v0.4.2: ice-age !up200 half-scale 0.50x) ---
    limit_orders = []
    if mb and bdn >= CFG.BREADTH_DOWN_COUNT:
        for m, rows in histories.items():
            if m == "KRW-BTC":
                continue
            idx = CFG.find_day_index(rows, signal_day)
            if idx is None or idx < CFG.LONG_TREND_MA:
                continue
            row = rows[idx]
            if row[6] < CFG.TACTICAL_MIN_VALUE_KRW:
                continue
            closes = [r[4] for r in rows[:idx + 1]]
            r2 = CFG.rsi2_ewm(closes)[idx]
            m150 = CFG.sma(closes, CFG.LONG_TREND_MA, idx)
            if r2 is None or m150 is None or r2 >= CFG.LONG_RSI2_MAX or closes[idx] <= m150:
                continue
            lim = closes[idx] * (1.0 - CFG.LONG_LIMIT_BELOW)
            limit_orders.append({
                "sleeve": "LONG",
                "priority": 0,
                "market": m,
                "signal_day": signal_day,
                "limit_price": lim,
                "fill_through_price": lim * (1.0 - CFG.LIMIT_THROUGH_BUFFER),
                "slot_frac": CFG.TACTICAL_SLOT_FRAC,
                "hold_days": CFG.LONG_HOLD_DAYS,
                "value_krw": row[6],
                "research_snapshot": _build_long_research_snapshot(
                    "LONG",
                    signal_day,
                    m,
                    regime,
                    breadth,
                    "LONG 상승장 투매 눌림목(BTC>MA50&200, 급락>=6종목, RSI2<10, >MA150, -4% 지정가)",
                    {"close": closes[idx], "ma150": m150, "rsi2": r2, "limit_price": lim, "value_krw": row[6]},
                ),
            })

    flush_ice_ok = up200 or (
        regime["btc_d14_pct"] is not None and regime["btc_d14_pct"] <= CFG.FLUSH_ICE_AGE_BTC_D14_MAX
    )
    if (not up50) and bdn >= CFG.BREADTH_DOWN_COUNT and flush_ice_ok:
        flush_scale = 1.0 if up200 else CFG.FLUSH_ICE_AGE_SCALE
        for m, rows in histories.items():
            if m == "KRW-BTC":
                continue
            idx = CFG.find_day_index(rows, signal_day)
            if idx is None or idx < CFG.MIN_LISTING_DAYS:
                continue
            row = rows[idx]
            if row[6] < CFG.TACTICAL_MIN_VALUE_KRW:
                continue
            closes = [r[4] for r in rows[:idx + 1]]
            r2 = CFG.rsi2_ewm(closes)[idx]
            d5_pct = CFG.pct_return(closes, 5, idx)
            if r2 is None or d5_pct is None or r2 >= CFG.FLUSH_RSI2_MAX:
                continue
            if d5_pct < CFG.FLUSH_D5_MIN_PCT - 1e-9:
                continue
            lim = closes[idx] * (1.0 - CFG.FLUSH_LIMIT_BELOW)
            ice_tag = "" if up200 else " [빙하기 50% 감속]"
            limit_orders.append({
                "sleeve": "FLUSH",
                "priority": 1,
                "market": m,
                "signal_day": signal_day,
                "limit_price": lim,
                "fill_through_price": lim * (1.0 - CFG.LIMIT_THROUGH_BUFFER),
                "slot_frac": CFG.TACTICAL_SLOT_FRAC * flush_scale,
                "ice_age_scale": flush_scale,
                "hold_days": CFG.FLUSH_HOLD_DAYS,
                "value_krw": row[6],
                "research_snapshot": _build_long_research_snapshot(
                    "FLUSH",
                    signal_day,
                    m,
                    regime,
                    breadth,
                    f"FLUSH 하락장 패닉 투매(빙하기스위치 통과, 급락>=6종목, RSI2<10, 5일>=-30%, -8% 지정가){ice_tag}",
                    {
                        "close": closes[idx],
                        "rsi2": r2,
                        "d5_pct": d5_pct,
                        "limit_price": lim,
                        "ice_age_scale": flush_scale,
                        "value_krw": row[6],
                    },
                ),
            })

    limit_orders.sort(key=lambda x: (x["priority"], -x["value_krw"], x["market"]))

    # --- Sleeve 4: REL (v0.4.2: requires BTC > MA200 AND BTC 14d <= +20%) ---
    rel_cands = []
    rel_btc_ok = (
        ((not CFG.REL_REQUIRE_BTC_UP200) or up200)
        and ((regime["btc_d14_pct"] is None) or (regime["btc_d14_pct"] <= CFG.REL_BTC_D14_MAX_PCT))
    )
    if rel_btc_ok:
        for m, rows in histories.items():
            if m == "KRW-BTC":
                continue
            idx = CFG.find_day_index(rows, signal_day)
            if idx is None or idx < 70:
                continue
            row = rows[idx]
            if row[6] < CFG.REL_MIN_VALUE_KRW:
                continue
            o, c = row[1], row[4]
            if c <= o or c <= 0.0:
                continue
            closes = [r[4] for r in rows[:idx + 1]]
            m50 = CFG.sma(closes, CFG.MA_MID, idx)
            if m50 is None or c <= m50:
                continue
            z = CFG.coin_btc_zscore(rows, idx, btc_close_by_day, CFG.REL_Z_WINDOW)
            if z is None or z > CFG.REL_Z_MAX:
                continue
            rel_cands.append((z, m, row[6], c, m50))

    rel_cands.sort(key=lambda x: (x[0], x[1]))
    rel_orders = []
    for z, m, val_krw, c, m50 in rel_cands[:CFG.REL_MAX_NEW_PER_DAY]:
        rel_orders.append({
            "sleeve": "REL",
            "market": m,
            "signal_day": signal_day,
            "z_score": z,
            "slot_frac": CFG.REL_SLOT_FRAC,
            "hold_days": CFG.REL_HOLD_DAYS,
            "value_krw": val_krw,
            "research_snapshot": _build_long_research_snapshot(
                "REL",
                signal_day,
                m,
                regime,
                breadth,
                "REL 상대저평가(BTC>MA200, 60일 z<=-2.0, 양봉, >MA50, 30일/종가-20% 손절/BTC<MA50 동기화청산)",
                {"close": c, "ma50": m50, "z_score": z, "value_krw": val_krw},
            ),
        })

    return {
        "regime": regime,
        "breadth": breadth,
        "bull_target_weights": bull_target_weights,
        "bull_rebal_triggered": bull_rebal_triggered,
        "bull_research": bull_research,
        "limit_orders": limit_orders,
        "rel_orders": rel_orders,
    }


# ------------------------------------------------------------------
# 2. Daily Exit Rule Evaluator (Strictly Causal, v0.4.2)
# ------------------------------------------------------------------
def evaluate_daily_exit(position, rows, bar_idx, btc_up50=None):
    """Evaluate exit decision on completed daily bar `rows[bar_idx]` for a LONG position.

    `position` fields: `sleeve`, `entry_price`, `days_held` (already incremented for today's bar),
    `exit_next_open` (bool), optional `max_gain_frac` (float, peak unrealized close gain for BULL).
    `btc_up50`: optional bool (whether `BTC close > BTC MA50` on `rows[bar_idx]`); when False and
    `CFG.REL_EXIT_ON_BTC_BELOW_MA50` is True, flags next-open regime exit for `REL`.

    Returns dict:
      {
        "action": "HOLD" | "EXIT_OPEN" | "EXIT_CLOSE" | "FLAG_NEXT_OPEN",
        "reason": str,
        "fill_price": float | None,
        # For BULL positions, also returns:
        "updated_max_gain_frac": float,
        "ma_window": int,
      }
    """
    sl = position["sleeve"]
    o, _h, _l, c = rows[bar_idx][1], rows[bar_idx][2], rows[bar_idx][3], rows[bar_idx][4]
    ep = float(position["entry_price"])
    days = int(position["days_held"])

    if position.get("exit_next_open"):
        return {
            "action": "EXIT_OPEN",
            "reason": position.get("exit_reason") or f"{sl}_NEXT_OPEN_EXIT",
            "fill_price": o,
        }

    closes = [r[4] for r in rows[:bar_idx + 1]]

    if sl == "BULL":
        cur_gain = (c / ep - 1.0) if ep > 0.0 else 0.0
        peak_gain = max(float(position.get("max_gain_frac", 0.0)), cur_gain)
        w_ma = CFG.compute_bull_adaptive_ma_window(peak_gain)
        m_w = CFG.sma(closes, w_ma, bar_idx)
        if m_w is not None and c < m_w:
            return {
                "action": "FLAG_NEXT_OPEN",
                "reason": f"BULL_ADAPTIVE_MA{w_ma}_BREAK",
                "fill_price": None,
                "updated_max_gain_frac": peak_gain,
                "ma_window": w_ma,
            }
        return {
            "action": "HOLD",
            "reason": "HOLD",
            "fill_price": None,
            "updated_max_gain_frac": peak_gain,
            "ma_window": w_ma,
        }

    if sl in ("LONG", "FLUSH"):
        max_days = CFG.FLUSH_HOLD_DAYS if sl == "FLUSH" else CFG.LONG_HOLD_DAYS
        if sl == "LONG" and c <= ep * (1.0 - CFG.LONG_CLOSE_STOP_PCT):
            return {"action": "FLAG_NEXT_OPEN", "reason": "LONG_STOP_15_CLOSE", "fill_price": None}
        if days >= max_days:
            return {"action": "EXIT_CLOSE", "reason": f"{sl}_TIME_EXIT", "fill_price": c}
        m5 = CFG.sma(closes, 5, bar_idx)
        if m5 is not None and c > m5:
            return {"action": "FLAG_NEXT_OPEN", "reason": f"{sl}_MA5_RECLAIM", "fill_price": None}
        return {"action": "HOLD", "reason": "HOLD", "fill_price": None}

    if sl == "REL":
        if c <= ep * (1.0 - CFG.REL_CLOSE_STOP_PCT):
            return {"action": "FLAG_NEXT_OPEN", "reason": "REL_STOP_20_CLOSE", "fill_price": None}
        if CFG.REL_EXIT_ON_BTC_BELOW_MA50 and btc_up50 is False:
            return {"action": "FLAG_NEXT_OPEN", "reason": "REL_REGIME_BTC_BELOW_MA50", "fill_price": None}
        if days >= CFG.REL_HOLD_DAYS:
            return {"action": "EXIT_CLOSE", "reason": "REL_TIME_EXIT", "fill_price": c}
        return {"action": "HOLD", "reason": "HOLD", "fill_price": None}

    return {"action": "HOLD", "reason": "UNKNOWN_SLEEVE", "fill_price": None}


def check_limit_fill(order, bar_open, bar_low):
    """Return `(filled: bool, fill_price: float | None)` for a resting LONG/FLUSH buy limit."""
    if bar_low <= order["fill_through_price"]:
        return True, min(order["limit_price"], bar_open)
    return False, None


def compute_long_order_size(
    market,
    target_frac,
    long_active_equity_krw,
    long_free_cash_krw,
    prev_daily_value_krw=None,
):
    """Apply strictly causal Tiered ADV liquidity cap (BTC uncapped) and free-cash floor."""
    want = float(long_active_equity_krw) * float(target_frac)
    cap = CFG.compute_alt_liquidity_cap_krw(market, prev_daily_value_krw=prev_daily_value_krw, is_fill=False)
    want = min(want, cap)
    size = min(want, max(0.0, float(long_free_cash_krw)))
    return size if size >= CFG.MIN_ORDER_KRW else 0.0


# ------------------------------------------------------------------
# 3. Intraday 60m FILL (Counter-Cyclical Shield) & Yield-to-Priority
# ------------------------------------------------------------------
def evaluate_fill_event(
    btc_60m_closes,
    alt_1h_returns,
    long_active_equity_krw,
    open_positions=None,
    signal_ts=None,
    alt_prev_daily_values=None,
):
    """Evaluate an intraday 60m BTC crash event for the `FILL` sleeve (S2: 25% + per-coin Tiered ADV cap).

    Args:
      btc_60m_closes: ascending completed 60m closes of `KRW-BTC` ending at the crash hour close.
                      Pre-crash Wilder RSI(14) is computed on `btc_60m_closes[:-1]` (strictly before crash!).
      alt_1h_returns: `{market: 1h_return_fraction}` (e.g. `-0.045` for -4.5%) for eligible liquid alts.
      long_active_equity_krw: current active LONG equity.
      open_positions: existing open LONG positions (to skip already-held markets & respect 8-slot cap).
      signal_ts: optional UTC timestamp for research snapshot.
      alt_prev_daily_values: optional `{market: prev_completed_daily_value_krw}` for Tiered ADV cap.

    Returns dict with `triggered` (bool), `btc_1h_ret`, `btc_rsi14_pre`, `reason`, `orders` (list).
    """
    open_positions = list(open_positions or [])
    prev_vals = alt_prev_daily_values or {}
    if not btc_60m_closes or len(btc_60m_closes) < CFG.BTC_RSI_PERIOD + 2:
        # Fail-closed when 60m BTC history is insufficient
        return {
            "triggered": False,
            "btc_1h_ret": None,
            "btc_rsi14_pre": None,
            "reason": "INSUFFICIENT_BTC_60M",
            "orders": [],
        }

    prev_c = btc_60m_closes[-2]
    now_c = btc_60m_closes[-1]
    if prev_c <= 0.0:
        return {"triggered": False, "btc_1h_ret": None, "btc_rsi14_pre": None, "reason": "INVALID_BTC_PRICE", "orders": []}

    btc_1h_ret = now_c / prev_c - 1.0
    if btc_1h_ret > CFG.FILL_BTC_1H_MAX:
        return {"triggered": False, "btc_1h_ret": btc_1h_ret, "btc_rsi14_pre": None, "reason": "NO_BTC_1H_CRASH", "orders": []}

    pre_rsi_series = CFG.rsi_wilder_series(btc_60m_closes[:-1], CFG.BTC_RSI_PERIOD)
    rsi_pre = pre_rsi_series[-1]
    if rsi_pre is None or rsi_pre > CFG.FILL_BTC_RSI14_MAX:
        return {
            "triggered": False,
            "btc_1h_ret": btc_1h_ret,
            "btc_rsi14_pre": rsi_pre,
            "reason": "BLOCKED_PRE_CRASH_BTC_RSI14_GT_65",
            "orders": [],
        }

    held = {p["market"] for p in open_positions}
    room = max(0, CFG.LONG_SLOTS - len(open_positions))
    if room <= 0:
        return {"triggered": False, "btc_1h_ret": btc_1h_ret, "btc_rsi14_pre": rsi_pre, "reason": "SLOTS_FULL", "orders": []}

    cands = [
        (ret, m)
        for m, ret in alt_1h_returns.items()
        if m != "KRW-BTC" and m not in held and ret <= btc_1h_ret
    ]
    cands.sort(key=lambda x: (x[0], x[1]))
    picks = cands[:min(CFG.FILL_TOP_N, room)]

    raw_size = float(long_active_equity_krw) * CFG.FILL_FRAC
    orders = []
    for ret, m in picks:
        cap = CFG.compute_alt_liquidity_cap_krw(m, prev_daily_value_krw=prev_vals.get(m), is_fill=True)
        order_size = min(raw_size, cap)
        if order_size < CFG.MIN_ORDER_KRW:
            continue
        orders.append({
            "sleeve": "FILL",
            "market": m,
            "size_krw": order_size,
            "target_pct": CFG.FILL_TARGET_PCT,
            "hold_hours": CFG.FILL_HOLD_HOURS,
            "alt_1h_ret": ret,
            "research_snapshot": {
                "engine_version": VERSION,
                "account": "UNIFIED_LONG",
                "sleeve": "FILL",
                "signal_ts": signal_ts,
                "market": m,
                "btc_1h_ret_pct": btc_1h_ret * 100.0,
                "btc_rsi14_pre": rsi_pre,
                "alt_1h_ret_pct": ret * 100.0,
                "size_krw": order_size,
                "adv_cap_krw": cap,
                "reason_ko": "FILL 급락 반등(BTC 1h<=-2%, 직전 60m RSI14<=65, 낙폭 상위 3종목, 25%·티어ADV상한, +3% 익절/24h)",
            },
        })

    return {
        "triggered": len(orders) > 0,
        "btc_1h_ret": btc_1h_ret,
        "btc_rsi14_pre": rsi_pre,
        "reason": "OK" if orders else ("ORDER_BELOW_MIN" if picks else "NO_ELIGIBLE_ALTS"),
        "orders": orders,
    }


def plan_fill_yield_victims(open_positions, incoming_market, needed_cash_krw, free_cash_krw):
    """Return ordered list of `FILL` positions to close early when a higher-priority daily sleeve
    (BULL/LONG/FLUSH/REL) needs slot room, cash, or the same symbol.

    Matches `market_panic_engine_v159` yield priority: same market first, then worst-marked PnL.
    """
    fills = [p for p in open_positions if p.get("sleeve") == "FILL"]
    if not fills:
        return []

    victims = []
    rem = list(open_positions)
    cash = float(free_cash_krw)
    while True:
        cur_fills = [p for p in rem if p.get("sleeve") == "FILL"]
        need_same = any(p["market"] == incoming_market for p in cur_fills)
        need_slot = len(rem) >= CFG.LONG_SLOTS
        need_cash = cash < float(needed_cash_krw) - 1e-6
        if not cur_fills or not (need_same or need_slot or need_cash):
            break
        same_matches = [p for p in cur_fills if p["market"] == incoming_market]
        if same_matches:
            pick = same_matches[0]
        else:
            pick = min(cur_fills, key=lambda p: (float(p.get("mark_pnl_pct", 0.0)), p["market"]))
        rem.remove(pick)
        victims.append(pick)
        cash += float(pick.get("mark_value_krw", pick.get("cost_krw", 0.0)))
    return victims


# ------------------------------------------------------------------
# 4. Large-Seed Idle-Cash Vault: BTC+ETH Extreme-Undervalued DCA (v0.4.1)
# ------------------------------------------------------------------
def evaluate_value_dca_vault(
    histories,
    signal_day,
    total_equity_krw,
    long_active_equity_krw,
    long_free_cash_krw,
    vault_positions=None,
    last_dca_month_key=None,
    current_month_key=None,
):
    """Strictly causal EOD evaluator for Sleeve 6 (`VALUE_DCA`: Large-Seed Deep-Value Vault).

    Designed to remain completely DORMANT for small seeds (< `VALUE_DCA_MIN_EQUITY_KRW` = 2.0억)
    so the core `S2` engine keeps 100% agility, and auto-switch ON only once account size hits
    the ADV liquidity-clipping zone and ample idle cash (>= 35% of LONG equity) is sitting unused.

    Rules (strictly causal on bars <= `signal_day`; executed at next open by runtime):
      - **Cycle Exit (Fail-Safe, runs even if equity < 2.0억 whenever vault is held)**:
        If `vault_positions` is non-empty AND BTC exceeded `MA200 * 1.40` at any completed bar
        in `[idx - 60, idx]` AND `btc_close < btc_ma50` -> `EXIT_ALL_NEXT_OPEN`.
      - **Monthly Deep-Value Entry (Gated by `total_equity_krw >= 2.0억`)**:
        1. `VALUE_DCA_ENABLED` is True and `total_equity_krw >= VALUE_DCA_MIN_EQUITY_KRW` (2.0억)
        2. Not already bought in `current_month_key` (if provided and equals `last_dca_month_key`)
        3. `long_free_cash_krw / long_active_equity_krw >= 0.35`
        4. `btc_close < btc_ma200 * 0.85`
        5. Current vault marked value `< total_equity_krw * 0.15`
        -> Split `min(total_equity * 0.05, cap_remaining, long_free_cash * 0.40)` equally across
           available `VALUE_DCA_ASSETS` (`KRW-BTC`, `KRW-ETH`), respecting per-coin Tiered ADV caps.

    Returns dict:
      {
        "action": str,
        "switch_on": bool,
        "reason": str,
        "orders": list[dict],
        "exit_markets": list[str],
        "diagnostics": dict,
      }
    """
    vault_positions = list(vault_positions or [])
    tot_eq = float(total_equity_krw)
    long_eq = float(long_active_equity_krw)
    free_cash = max(0.0, float(long_free_cash_krw))
    switch_on = bool(CFG.VALUE_DCA_ENABLED and tot_eq >= CFG.VALUE_DCA_MIN_EQUITY_KRW)

    btc_rows = histories.get("KRW-BTC") if histories else None
    btc_idx = CFG.find_day_index(btc_rows, signal_day) if btc_rows else None
    if btc_idx is None or btc_idx < CFG.MA_SLOW - 1:
        return {
            "action": "HOLD",
            "switch_on": switch_on,
            "reason": "INSUFFICIENT_BTC_HISTORY",
            "orders": [],
            "exit_markets": [],
            "diagnostics": {"signal_day": signal_day, "total_equity_krw": tot_eq},
        }

    closes = [r[4] for r in btc_rows[:btc_idx + 1]]
    btc_close = closes[btc_idx]
    btc_ma50 = CFG.sma(closes, CFG.MA_MID, btc_idx)
    btc_ma200 = CFG.sma(closes, CFG.MA_SLOW, btc_idx)
    lo_lb = max(0, btc_idx - CFG.VALUE_DCA_OVERHEAT_LOOKBACK_DAYS)
    btc_max60 = max(closes[lo_lb:btc_idx + 1])

    discount_th = btc_ma200 * CFG.VALUE_DCA_DISCOUNT_MA200_MULT
    overheat_th = btc_ma200 * CFG.VALUE_DCA_OVERHEAT_MA200_MULT
    idle_ratio = free_cash / long_eq if long_eq > 0.0 else 0.0
    cur_vault_val = sum(float(p.get("mark_value_krw", p.get("cost_krw", 0.0))) for p in vault_positions)
    cur_vault_frac = cur_vault_val / tot_eq if tot_eq > 0.0 else 0.0

    diag = {
        "signal_day": signal_day,
        "total_equity_krw": tot_eq,
        "min_equity_krw": CFG.VALUE_DCA_MIN_EQUITY_KRW,
        "idle_ratio": idle_ratio,
        "current_vault_value_krw": cur_vault_val,
        "current_vault_frac": cur_vault_frac,
        "btc_close": btc_close,
        "btc_ma50": btc_ma50,
        "btc_ma200": btc_ma200,
        "btc_max60": btc_max60,
        "discount_threshold": discount_th,
        "overheat_threshold": overheat_th,
    }

    # 1. Fail-safe Cycle Exit: ALWAYS allowed when vault holds positions (even if equity dipped < 2.0억)
    if vault_positions and btc_ma50 is not None and btc_close < btc_ma50 and btc_max60 > overheat_th:
        exit_mkts = [p["market"] for p in vault_positions if p.get("market")]
        return {
            "action": "EXIT_ALL_NEXT_OPEN",
            "switch_on": switch_on,
            "reason": "VALUE_DCA_CYCLE_OVERHEAT_MA50_BREAK",
            "orders": [],
            "exit_markets": exit_mkts,
            "diagnostics": diag,
        }

    # 2. Entry Gates
    if not CFG.VALUE_DCA_ENABLED:
        return {"action": "INACTIVE_DISABLED", "switch_on": False, "reason": "VALUE_DCA_DISABLED", "orders": [], "exit_markets": [], "diagnostics": diag}

    if not switch_on:
        return {
            "action": "INACTIVE_BELOW_MIN_EQUITY",
            "switch_on": False,
            "reason": f"TOTAL_EQUITY_BELOW_{int(CFG.VALUE_DCA_MIN_EQUITY_KRW // 100_000_000)}EOK",
            "orders": [],
            "exit_markets": [],
            "diagnostics": diag,
        }

    if current_month_key is not None and last_dca_month_key == current_month_key:
        return {"action": "SKIP_ALREADY_BOUGHT_MONTH", "switch_on": True, "reason": "ALREADY_BOUGHT_THIS_MONTH", "orders": [], "exit_markets": [], "diagnostics": diag}

    if idle_ratio < CFG.VALUE_DCA_MIN_LONG_IDLE_FRAC:
        return {"action": "SKIP_LOW_IDLE_CASH", "switch_on": True, "reason": "LONG_IDLE_RATIO_BELOW_35PCT", "orders": [], "exit_markets": [], "diagnostics": diag}

    if btc_close >= discount_th:
        return {"action": "WAIT_DEEP_VALUE", "switch_on": True, "reason": "BTC_NOT_BELOW_MA200_X_085", "orders": [], "exit_markets": [], "diagnostics": diag}

    vault_cap_krw = tot_eq * CFG.VALUE_DCA_MAX_EQUITY_FRAC
    cap_room = vault_cap_krw - cur_vault_val
    if cap_room < CFG.VALUE_DCA_MIN_ORDER_KRW:
        return {"action": "SKIP_VAULT_CAP_FULL", "switch_on": True, "reason": "VAULT_15PCT_CAP_REACHED", "orders": [], "exit_markets": [], "diagnostics": diag}

    step_budget = min(
        tot_eq * CFG.VALUE_DCA_MONTHLY_STEP_FRAC,
        cap_room,
        free_cash * CFG.VALUE_DCA_FREE_CASH_USE_MAX,
    )
    if step_budget < CFG.VALUE_DCA_MIN_ORDER_KRW:
        return {"action": "SKIP_LOW_IDLE_CASH", "switch_on": True, "reason": "STEP_BUDGET_BELOW_MIN", "orders": [], "exit_markets": [], "diagnostics": diag}

    avail_assets = []
    for m in CFG.VALUE_DCA_ASSETS:
        m_rows = histories.get(m)
        m_idx = CFG.find_day_index(m_rows, signal_day) if m_rows else None
        if m_idx is not None:
            avail_assets.append((m, m_rows[m_idx][6], m_rows[m_idx][4]))

    if not avail_assets:
        return {"action": "HOLD", "switch_on": True, "reason": "NO_VAULT_ASSETS_AVAILABLE", "orders": [], "exit_markets": [], "diagnostics": diag}

    per_budget = step_budget / float(len(avail_assets))
    orders = []
    for m, val_krw, close_px in avail_assets:
        adv_cap = CFG.compute_alt_liquidity_cap_krw(m, prev_daily_value_krw=val_krw, is_fill=False)
        sz = min(per_budget, adv_cap)
        if sz < CFG.MIN_ORDER_KRW:
            continue
        orders.append({
            "sleeve": "VALUE_DCA",
            "market": m,
            "signal_day": signal_day,
            "size_krw": sz,
            "value_krw": val_krw,
            "research_snapshot": {
                "engine_version": VERSION,
                "account": "UNIFIED_LONG_VAULT",
                "sleeve": "VALUE_DCA",
                "signal_day": signal_day,
                "market": m,
                "close": close_px,
                "btc_close": btc_close,
                "btc_ma50": btc_ma50,
                "btc_ma200": btc_ma200,
                "discount_threshold": discount_th,
                "total_equity_krw": tot_eq,
                "idle_ratio": idle_ratio,
                "size_krw": sz,
                "adv_cap_krw": adv_cap,
                "reason_ko": "VALUE_DCA 대형시드(>=2억)·유휴>=35% 극단저평가(BTC<MA200*0.85) BTC/ETH 적립(최대15%, 불장MA50이탈 전량익절)",
            },
        })

    return {
        "action": "BUY" if orders else "HOLD",
        "switch_on": True,
        "reason": "VALUE_DCA_BUY" if orders else "ORDER_BELOW_MIN",
        "orders": orders,
        "exit_markets": [],
        "diagnostics": diag,
    }

