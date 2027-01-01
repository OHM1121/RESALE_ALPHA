"""0.4.0 (owner 2026-12-31): Pure rules engine for `UNIFIED_SHORT` (Bybit USDT Perp, Isolated 1x, 6 slots).

Implements the 7-year-validated **R2 3-Sleeve Bear Router + Champion A Anti-Squeeze Guard** with
strict zero look-ahead and rich `research_snapshot` metadata for CC's research-history & post-exit-high stack:
  1. BLEED (Priority 0): Full Ice Age (BTC <= MA20 & <= MA50 & <= MA200), BTC RSI(14) > 32,
                         perp-eligible liquid alt (>= 50억, >= 90d), -12% <= d5 <= 0%,
                         fresh cross below MA20 (c < MA20 & prev_c >= prev_MA20) while c < MA50;
                         next-open market short, hold 7d / RSI(2) < 10 exit / close +20% stop.
  2. LOW20 (Priority 0): Full Ice Age (BTC <= MA20 & <= MA50 & <= MA200), BTC RSI(14) > 35,
                         perp-eligible liquid alt (>= 50억, >= 90d), d5 >= -15%,
                         close < min(previous 20 daily lows);
                         next-open market short, hold 5d / RSI(2) < 10 exit / close +20% stop.
  3. REJ   (Priority 1): Bear / Transition (BTC <= MA50), perp-eligible liquid alt (>= 50억, >= 90d),
                         red reversal candle (c < o & c < prev_c), c < MA50, prev RSI(2) >= 75,
                         prev 5d return <= +25%; next-open market short, hold 7d / RSI(2) < 10 / close +20% stop.
                         **Champion A Anti-Squeeze Guard**: when BTC > MA20 (early V-rebound below MA50),
                         REJ position size is automatically halved (`size_scale = 0.50`).

Pure rules, zero I/O, zero network, zero look-ahead.
"""
from __future__ import annotations

import unified_regime_allocator_v040 as ALLOC
import unified_strategy_config_v040 as CFG

VERSION = "UNIFIED_SHORT_ENGINE_V042"


def _build_short_research_snapshot(sleeve, signal_day, market, regime_info, reason_ko, extra=None):
    snap = {
        "engine_version": VERSION,
        "account": "UNIFIED_SHORT",
        "exchange": CFG.EXCHANGE_ROUTING["UNIFIED_SHORT"],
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
        "reason_ko": reason_ko,
    }
    if extra:
        snap.update(extra)
    return snap


def generate_daily_short_signals(histories, signal_day, perp_eligible_markets=None):
    """Evaluate all R2 3-Sleeve UNIFIED_SHORT entries on completed `signal_day` (v0.4.2)."""
    btc_rows = histories.get("KRW-BTC")
    regime = ALLOC.evaluate_macro_regime(btc_rows, signal_day)
    if regime is None:
        return {"regime": None, "signals": []}

    up20 = regime["up20"]
    up50 = regime["up50"]
    full_bear = regime["full_bear"]
    brsi = regime["btc_rsi14"]
    eligible_set = set(perp_eligible_markets) if perp_eligible_markets is not None else None

    raw_signals = []

    # Priority 0: BLEED & LOW20 (strictly Full Ice Age: BTC <= MA20 & <= MA50 & <= MA200)
    if full_bear and brsi is not None:
        for m, rows in histories.items():
            if (not CFG.SHORT_ALLOW_BTC) and m == "KRW-BTC":
                continue
            if eligible_set is not None and m not in eligible_set:
                continue
            idx = CFG.find_day_index(rows, signal_day)
            if idx is None or idx < CFG.MIN_LISTING_DAYS:
                continue
            row = rows[idx]
            if row[6] < CFG.SHORT_MIN_VALUE_KRW:
                continue
            closes = [r[4] for r in rows[:idx + 1]]
            c = closes[idx]
            d5_pct = CFG.pct_return(closes, 5, idx)
            if d5_pct is None:
                continue

            # LOW20: breakdown below previous 20 daily lows
            if brsi > CFG.LOW20_BTC_RSI_MIN and d5_pct >= CFG.LOW20_D5_MIN_PCT:
                prev20_low = min(rows[k][3] for k in range(idx - CFG.LOW20_LOOKBACK, idx))
                if c < prev20_low:
                    raw_signals.append({
                        "sleeve": "LOW20",
                        "priority": CFG.LOW20_PRIORITY,
                        "market": m,
                        "signal_day": signal_day,
                        "hold_days": CFG.LOW20_HOLD_DAYS,
                        "size_scale": 1.0,
                        "value_krw": row[6],
                        "research_snapshot": _build_short_research_snapshot(
                            "LOW20",
                            signal_day,
                            m,
                            regime,
                            "LOW20 빙하기 20일 신저가 이탈 숏(BTC<MA20&50&200, BTC RSI14>35, 5일>=-15%)",
                            {"close": c, "prev20_low": prev20_low, "d5_pct": d5_pct, "value_krw": row[6]},
                        ),
                    })

            # BLEED: fresh cross below MA20 while already below MA50
            if brsi > CFG.BLEED_BTC_RSI_MIN and CFG.BLEED_D5_MIN_PCT <= d5_pct <= CFG.BLEED_D5_MAX_PCT:
                m20 = CFG.sma(closes, CFG.MA_FAST, idx)
                pm20 = CFG.sma(closes, CFG.MA_FAST, idx - 1)
                m50 = CFG.sma(closes, CFG.MA_MID, idx)
                if (
                    m20 is not None
                    and pm20 is not None
                    and m50 is not None
                    and c < m20
                    and closes[idx - 1] >= pm20
                    and c < m50
                ):
                    raw_signals.append({
                        "sleeve": "BLEED",
                        "priority": CFG.BLEED_PRIORITY,
                        "market": m,
                        "signal_day": signal_day,
                        "hold_days": CFG.BLEED_HOLD_DAYS,
                        "size_scale": 1.0,
                        "value_krw": row[6],
                        "research_snapshot": _build_short_research_snapshot(
                            "BLEED",
                            signal_day,
                            m,
                            regime,
                            "BLEED 빙하기 MA20 신규이탈 숏(BTC<MA20&50&200, BTC RSI14>32, -12%<=5일<=0%, <MA50)",
                            {"close": c, "ma20": m20, "ma50": m50, "d5_pct": d5_pct, "value_krw": row[6]},
                        ),
                    })

    # Priority 1: REJ (Bear & Transition: BTC <= MA50, v0.4.2 0.25x anti-V-rally guard)
    if not up50:
        rej_scale = CFG.REJ_UP20_SCALE if up20 else 1.0
        for m, rows in histories.items():
            if (not CFG.SHORT_ALLOW_BTC) and m == "KRW-BTC":
                continue
            if eligible_set is not None and m not in eligible_set:
                continue
            idx = CFG.find_day_index(rows, signal_day)
            if idx is None or idx < CFG.MIN_LISTING_DAYS:
                continue
            row = rows[idx]
            if row[6] < CFG.SHORT_MIN_VALUE_KRW:
                continue
            o, c = row[1], row[4]
            closes = [r[4] for r in rows[:idx + 1]]
            prev_c = closes[idx - 1]
            if not (c < o and c < prev_c):
                continue
            m50 = CFG.sma(closes, CFG.MA_MID, idx)
            if m50 is None or c >= m50:
                continue
            r2_series = CFG.rsi2_ewm(closes)
            prev_r2 = r2_series[idx - 1]
            if prev_r2 is None or prev_r2 < CFG.REJ_PREV_RSI2_MIN:
                continue
            prev_d5 = CFG.pct_return(closes, 5, idx - 1)
            if prev_d5 is None or prev_d5 > CFG.REJ_PREV_D5_MAX_PCT:
                continue
            reason_suffix = " [반등장 BTC>MA20 25% 감속]" if up20 else ""
            raw_signals.append({
                "sleeve": "REJ",
                "priority": CFG.REJ_PRIORITY,
                "market": m,
                "signal_day": signal_day,
                "hold_days": CFG.REJ_HOLD_DAYS,
                "size_scale": rej_scale,
                "value_krw": row[6],
                "research_snapshot": _build_short_research_snapshot(
                    "REJ",
                    signal_day,
                    m,
                    regime,
                    f"REJ 하락장 반등실패 음봉확인 숏(BTC<=MA50, 전일RSI2>=75, 음봉반전, <MA50){reason_suffix}",
                    {
                        "close": c,
                        "open": o,
                        "ma50": m50,
                        "prev_rsi2": prev_r2,
                        "prev_d5_pct": prev_d5,
                        "size_scale": rej_scale,
                        "value_krw": row[6],
                    },
                ),
            })

    # Deterministic priority sort & per-market deduplication (Priority 0 beats Priority 1)
    raw_signals.sort(key=lambda x: (x["priority"], -x["value_krw"], x["market"]))
    seen = set()
    deduped = []
    for sig in raw_signals:
        if sig["market"] in seen:
            continue
        seen.add(sig["market"])
        deduped.append(sig)

    return {"regime": regime, "signals": deduped}


def compute_short_order_size(
    size_scale,
    short_active_equity_krw,
    short_free_cash_krw,
    market=None,
    prev_daily_value_krw=None,
):
    """Isolated 1x short margin sizing with Perp 3x/TOP4 Tiered ADV liquidity cap and free-cash floor."""
    slot_base = float(short_active_equity_krw) / float(CFG.SHORT_SLOTS)
    want = slot_base * float(size_scale)
    cap = CFG.compute_alt_liquidity_cap_krw(
        market or "KRW-ALT",
        prev_daily_value_krw=prev_daily_value_krw,
        is_fill=False,
        is_perp=True,
    )
    size = min(want, max(0.0, float(short_free_cash_krw)), cap)
    return size if size >= CFG.MIN_ORDER_KRW else 0.0


def compute_short_net_pct(
    entry_price,
    exit_price,
    funding_pct=0.0,
    rt_cost_pct=CFG.PERP_RT_COST_PCT,
    leverage=1.0,
):
    """Exact net percentage PnL on margin of an Isolated `leverage`-x short, bounded below at -100%."""
    if entry_price <= 0.0:
        return 0.0
    raw = float(leverage) * (-100.0 * (float(exit_price) / float(entry_price) - 1.0) + float(funding_pct) - float(rt_cost_pct))
    return max(-100.0, raw)


def evaluate_short_exit(position, rows, bar_idx):
    """Evaluate strictly causal daily exit decision for an open UNIFIED_SHORT position (v0.4.2)."""
    o, h, _l, c = rows[bar_idx][1], rows[bar_idx][2], rows[bar_idx][3], rows[bar_idx][4]
    ep = float(position["entry_price"])
    days = int(position["days_held"])
    hold_days = int(position["hold_days"])

    if position.get("exit_next_open"):
        return {
            "action": "EXIT_OPEN",
            "reason": position.get("exit_reason") or "SHORT_NEXT_OPEN_EXIT",
            "fill_price": o,
        }

    # 0.4.3 (AG #140): +60% circuit breaker, before the liquidation guard. The 5-minute loop normally closes it first.
    if h >= ep * CFG.SHORT_EMERGENCY_STOP_MULT:
        return {"action": "EXIT_CLOSE", "reason": "SHORT_EMERGENCY_STOP_60", "fill_price": ep * CFG.SHORT_EMERGENCY_STOP_MULT}

    # Isolated 1x liquidation guard (+95% adverse move)
    if h >= ep * CFG.SHORT_LIQ_GUARD_MULT:
        return {"action": "LIQUIDATE", "reason": "SHORT_LIQ_GUARD_1X", "fill_price": ep * CFG.SHORT_LIQ_GUARD_MULT}

    # Close-based +12% stop -> next open exit (immune to intraday short-squeeze wicks)
    if c >= ep * (1.0 + CFG.SHORT_CLOSE_STOP_PCT):
        return {"action": "FLAG_NEXT_OPEN", "reason": "SHORT_STOP_12_CLOSE", "fill_price": None}

    closes = [r[4] for r in rows[:bar_idx + 1]]

    # Symmetric trend invalidation — close reclaims MA20 -> next open exit
    if CFG.SHORT_MA20_EXIT:
        m20 = CFG.sma(closes, CFG.MA_FAST, bar_idx)
        if m20 is not None and c > m20:
            return {"action": "FLAG_NEXT_OPEN", "reason": "SHORT_MA20_BREAK", "fill_price": None}

    # Close-based +6% profit lock -> next open exit before bear-rally snapback
    if CFG.SHORT_CLOSE_TP_PCT and c <= ep * (1.0 - CFG.SHORT_CLOSE_TP_PCT):
        return {"action": "FLAG_NEXT_OPEN", "reason": "SHORT_TP_6_CLOSE", "fill_price": None}

    if days >= hold_days:
        return {"action": "EXIT_CLOSE", "reason": f"{position['sleeve']}_TIME_EXIT", "fill_price": c}

    r2 = CFG.rsi2_ewm(closes)[bar_idx]
    if r2 is not None and r2 < CFG.SHORT_RSI2_EXIT_MAX:
        return {"action": "FLAG_NEXT_OPEN", "reason": "SHORT_RSI2_EXIT", "fill_price": None}

    return {"action": "HOLD", "reason": "HOLD", "fill_price": None}


# ------------------------------------------------------------------
# Perp Counter-Cyclical Sleeve 4: PERP_FLUSH (Isolated 1x LONG, 0.21% RT)
# Activates ONLY on systemic panic days (breadth down >= 6) when Spot FLUSH is OFF.
# ------------------------------------------------------------------
def generate_perp_flush_orders(histories, signal_day, perp_eligible_markets=None):
    """Evaluate strictly causal `PERP_FLUSH` resting-limit LONG orders on `signal_day`."""
    btc_rows = histories.get("KRW-BTC")
    regime = ALLOC.evaluate_macro_regime(btc_rows, signal_day)
    breadth = CFG.market_breadth_stats(histories, signal_day)
    if regime is None:
        return {"regime": None, "breadth": breadth, "spot_flush_active": False, "orders": []}

    up50 = regime["up50"]
    up200 = regime["up200"]
    d14 = regime["btc_d14_pct"]
    spot_flush_active = (not up50) and (up200 or (d14 is not None and d14 <= CFG.FLUSH_ICE_AGE_BTC_D14_MAX))

    if breadth["down5_count"] < CFG.BREADTH_DOWN_COUNT or spot_flush_active:
        return {
            "regime": regime,
            "breadth": breadth,
            "spot_flush_active": spot_flush_active,
            "orders": [],
        }

    eligible_set = set(perp_eligible_markets) if perp_eligible_markets is not None else None
    cands = []
    for m, rows in histories.items():
        if m == "KRW-BTC":
            continue
        if eligible_set is not None and m not in eligible_set:
            continue
        idx = CFG.find_day_index(rows, signal_day)
        if idx is None or idx < CFG.MIN_LISTING_DAYS:
            continue
        row = rows[idx]
        if row[6] < CFG.PERP_FLUSH_MIN_VALUE_KRW:
            continue
        closes = [r[4] for r in rows[:idx + 1]]
        r2 = CFG.rsi2_ewm(closes)[idx]
        d5_pct = CFG.pct_return(closes, 5, idx)
        if r2 is None or d5_pct is None or r2 >= CFG.PERP_FLUSH_RSI2_MAX:
            continue
        if d5_pct < CFG.PERP_FLUSH_D5_MIN_PCT - 1e-9:
            continue
        lim = closes[idx] * (1.0 - CFG.PERP_FLUSH_LIMIT_BELOW)
        cands.append({
            "sleeve": "PERP_FLUSH",
            "side": "LONG",
            "market": m,
            "signal_day": signal_day,
            "limit_price": lim,
            "fill_through_price": lim * (1.0 - CFG.LIMIT_THROUGH_BUFFER),
            "slot_frac": CFG.PERP_FLUSH_SLOT_FRAC,
            "hold_days": CFG.PERP_FLUSH_HOLD_DAYS,
            "value_krw": row[6],
            "research_snapshot": _build_short_research_snapshot(
                "PERP_FLUSH",
                signal_day,
                m,
                regime,
                "PERP_FLUSH 현물FLUSH 공백 투매패닉일(급락>=6종목, RSI2<15, 5일>=-20%, -8% 지정가 1배 롱, 0.21% 저비용)",
                {
                    "side": "LONG",
                    "close": closes[idx],
                    "rsi2": r2,
                    "d5_pct": d5_pct,
                    "limit_price": lim,
                    "value_krw": row[6],
                    "breadth_down5_count": breadth["down5_count"],
                },
            ),
        })

    cands.sort(key=lambda x: (-x["value_krw"], x["market"]))
    return {
        "regime": regime,
        "breadth": breadth,
        "spot_flush_active": spot_flush_active,
        "orders": cands[:CFG.PERP_FLUSH_MAX_CANDS],
    }


def check_perp_flush_limit_fill(order, bar_open, bar_low):
    """Return `(filled: bool, fill_price: float | None)` for a resting PERP_FLUSH buy limit."""
    if bar_low <= order["fill_through_price"]:
        return True, min(order["limit_price"], bar_open)
    return False, None


def compute_perp_flush_order_size(
    market,
    short_active_equity_krw,
    short_free_cash_krw,
    prev_daily_value_krw=None,
):
    """Isolated 1x PERP_FLUSH sizing (15% of Perp equity, bounded by Perp Tiered ADV & free cash)."""
    want = float(short_active_equity_krw) * float(CFG.PERP_FLUSH_SLOT_FRAC)
    cap = CFG.compute_alt_liquidity_cap_krw(
        market,
        prev_daily_value_krw=prev_daily_value_krw,
        is_fill=False,
        is_perp=True,
    )
    size = min(want, max(0.0, float(short_free_cash_krw)), cap)
    return size if size >= CFG.MIN_ORDER_KRW else 0.0


def evaluate_perp_flush_exit(position, rows, bar_idx):
    """Strictly causal daily exit decision for an open Isolated 1x LONG `PERP_FLUSH` position."""
    o, _h, _l, c = rows[bar_idx][1], rows[bar_idx][2], rows[bar_idx][3], rows[bar_idx][4]
    ep = float(position["entry_price"])
    days = int(position["days_held"])

    if position.get("exit_next_open"):
        return {
            "action": "EXIT_OPEN",
            "reason": position.get("exit_reason") or "PERP_FLUSH_NEXT_OPEN_EXIT",
            "fill_price": o,
        }

    # Close-based -12% stop -> next open exit (wick-immune)
    if c <= ep * (1.0 - CFG.PERP_FLUSH_CLOSE_STOP_PCT):
        return {"action": "FLAG_NEXT_OPEN", "reason": "PERP_FLUSH_STOP_12_CLOSE", "fill_price": None}

    if days >= CFG.PERP_FLUSH_HOLD_DAYS:
        return {"action": "EXIT_CLOSE", "reason": "PERP_FLUSH_TIME_EXIT", "fill_price": c}

    closes = [r[4] for r in rows[:bar_idx + 1]]
    m5 = CFG.sma(closes, 5, bar_idx)
    if m5 is not None and c > m5:
        return {"action": "FLAG_NEXT_OPEN", "reason": "PERP_FLUSH_MA5_RECLAIM", "fill_price": None}

    return {"action": "HOLD", "reason": "HOLD", "fill_price": None}


# ------------------------------------------------------------------
# Short Sleeve 5: BEAR_CORE_TOP4 (v0.4.2 Large-Seed >=2억 Auto-Switch,
# Global TOP4 BTC/ETH/XRP/SOL Pyramiding 2-Tranche Short, Isolated 1.5x)
# ------------------------------------------------------------------
def generate_bear_core_top4_plan(
    histories,
    signal_day,
    total_equity_krw,
    open_bear_core_positions=None,
    perp_eligible_markets=None,
):
    """Strictly causal EOD planner for `BEAR_CORE_TOP4` (Isolated 1.5x, Pyramiding 2-Tranche).

    - Completely DORMANT below `BEAR_CORE_MIN_EQUITY_KRW` (2.0억) so small seeds keep 100% agility.
    - Fail-safe EXIT: whenever `not full_bear` and any `open_bear_core_positions` exist, returns
      `action="EXIT_ALL_NEXT_OPEN"` (even if total equity dipped below 2.0억).
    - Entry (FULL_BEAR & BTC RSI14 > 32 & equity >= 2.0억 & no open BEAR_CORE positions):
      Selects eligible TOP4 (`KRW-BTC`, `KRW-ETH`, `KRW-XRP`, `KRW-SOL`) with `close < MA20`
      and `close < MA50`; enters Tranche 1 (`50%` of target `40% / N` margin) at `1.5x` isolated.
    """
    open_pos = list(open_bear_core_positions or [])
    tot_eq = float(total_equity_krw)
    switch_on = bool(CFG.BEAR_CORE_ENABLED and tot_eq >= CFG.BEAR_CORE_MIN_EQUITY_KRW)

    btc_rows = histories.get("KRW-BTC") if histories else None
    regime = ALLOC.evaluate_macro_regime(btc_rows, signal_day)
    if regime is None:
        return {"action": "HOLD", "switch_on": switch_on, "regime": None, "orders": [], "exit_markets": []}

    # 1. Fail-safe Regime Exit (always runs when positions exist)
    if not regime["full_bear"]:
        if open_pos:
            return {
                "action": "EXIT_ALL_NEXT_OPEN",
                "switch_on": switch_on,
                "regime": regime,
                "reason": "BEAR_CORE_REGIME_EXIT",
                "orders": [],
                "exit_markets": [p["market"] for p in open_pos if p.get("market")],
            }
        return {"action": "HOLD", "switch_on": switch_on, "regime": regime, "reason": "NOT_FULL_BEAR", "orders": [], "exit_markets": []}

    # 2. Entry Gates
    if not CFG.BEAR_CORE_ENABLED:
        return {"action": "INACTIVE_DISABLED", "switch_on": False, "regime": regime, "reason": "BEAR_CORE_DISABLED", "orders": [], "exit_markets": []}
    if not switch_on:
        return {"action": "INACTIVE_BELOW_MIN_EQUITY", "switch_on": False, "regime": regime, "reason": "TOTAL_EQUITY_BELOW_2EOK", "orders": [], "exit_markets": []}
    if open_pos:
        return {"action": "HOLD", "switch_on": True, "regime": regime, "reason": "ALREADY_OPEN", "orders": [], "exit_markets": []}

    brsi = regime["btc_rsi14"]
    if brsi is None or brsi <= CFG.BEAR_CORE_BTC_RSI_MIN:
        return {"action": "HOLD", "switch_on": True, "regime": regime, "reason": "BTC_RSI_OVERSOLD", "orders": [], "exit_markets": []}

    eligible_set = set(perp_eligible_markets) if perp_eligible_markets is not None else None
    picks = []
    for m in CFG.BEAR_CORE_ASSETS:
        if eligible_set is not None and m not in eligible_set:
            continue
        rows = histories.get(m)
        if not rows:
            continue
        idx = CFG.find_day_index(rows, signal_day)
        if idx is None or idx < 60:
            continue
        closes = [r[4] for r in rows[:idx + 1]]
        c = closes[idx]
        m20 = CFG.sma(closes, CFG.MA_FAST, idx)
        m50 = CFG.sma(closes, CFG.MA_MID, idx)
        if m20 is not None and m50 is not None and c < m20 and c < m50:
            picks.append((m, c, m20, m50, rows[idx][6]))

    if not picks:
        return {"action": "HOLD", "switch_on": True, "regime": regime, "reason": "NO_ELIGIBLE_TOP4", "orders": [], "exit_markets": []}

    per_full_frac = CFG.BEAR_CORE_CAP_FRAC / float(len(picks))
    per_init_frac = per_full_frac * CFG.BEAR_CORE_INIT_TRANCHE_FRAC
    orders = []
    for m, c, m20, m50, val_krw in picks:
        orders.append({
            "sleeve": "BEAR_CORE_TOP4",
            "side": "SHORT",
            "market": m,
            "signal_day": signal_day,
            "tranche": 1,
            "leverage": CFG.BEAR_CORE_LEVERAGE,
            "margin_mode": CFG.SHORT_MARGIN_MODE,
            "target_full_frac": per_full_frac,
            "init_margin_frac": per_init_frac,
            "value_krw": val_krw,
            "research_snapshot": _build_short_research_snapshot(
                "BEAR_CORE_TOP4",
                signal_day,
                m,
                regime,
                "BEAR_CORE_TOP4 대형시드(>=2억) 글로벌4대장 하락추세 피라미딩 1차 숏(50%, 격리 1.5배)",
                {
                    "tranche": 1,
                    "leverage": CFG.BEAR_CORE_LEVERAGE,
                    "target_full_frac": per_full_frac,
                    "init_margin_frac": per_init_frac,
                    "close": c,
                    "ma20": m20,
                    "ma50": m50,
                    "total_equity_krw": tot_eq,
                    "value_krw": val_krw,
                },
            ),
        })

    return {
        "action": "OPEN_TRANCHE1",
        "switch_on": True,
        "regime": regime,
        "reason": "BEAR_CORE_TOP4_ENTRY",
        "orders": orders,
        "exit_markets": [],
    }


def compute_bear_core_margin_size(
    market,
    margin_frac,
    short_active_equity_krw,
    short_free_cash_krw,
    leverage=CFG.BEAR_CORE_LEVERAGE,
    prev_daily_value_krw=None,
):
    """Compute Isolated `leverage`-x margin size for `BEAR_CORE_TOP4`, respecting global perp cap."""
    want = float(short_active_equity_krw) * float(margin_frac)
    notional_cap = CFG.compute_alt_liquidity_cap_krw(
        market,
        prev_daily_value_krw=prev_daily_value_krw,
        is_fill=False,
        is_perp=True,
    )
    margin_cap = notional_cap / max(float(leverage), 1.0)
    size = min(want, max(0.0, float(short_free_cash_krw)), margin_cap)
    return size if size >= CFG.MIN_ORDER_KRW else 0.0


def evaluate_bear_core_exit_or_pyramid(position, rows, bar_idx):
    """Strictly causal EOD evaluator for an open `BEAR_CORE_TOP4` Isolated 1.5x SHORT position.

    Returns dict with `action`:
      - `"EXIT_OPEN"` (pending next-open exit)
      - `"LIQUIDATE"` (intraday high >= entry * (1 + 0.85 / leverage))
      - `"FLAG_NEXT_OPEN"` (close stop `min(12%, 15%/lev)` OR close > MA20)
      - `"PYRAMID_NEXT_OPEN"` (ONLY if tranche==1 AND close <= entry * 0.96 AND RSI2 > 15)
      - `"HOLD"`
    """
    o, h, _l, c = rows[bar_idx][1], rows[bar_idx][2], rows[bar_idx][3], rows[bar_idx][4]
    ep = float(position["entry_price"])
    lev = float(position.get("leverage", CFG.BEAR_CORE_LEVERAGE))
    tranche = int(position.get("tranche", 1))

    if position.get("exit_next_open"):
        return {
            "action": "EXIT_OPEN",
            "reason": position.get("exit_reason") or "BEAR_CORE_NEXT_OPEN_EXIT",
            "fill_price": o,
        }

    liq_mult = 1.0 + CFG.BEAR_CORE_LIQ_BUFFER_FRAC / max(lev, 1.0)
    if h >= ep * liq_mult:
        return {"action": "LIQUIDATE", "reason": "BEAR_CORE_LIQ_GUARD", "fill_price": ep * liq_mult}

    closes = [r[4] for r in rows[:bar_idx + 1]]
    stop_dist = min(CFG.SHORT_CLOSE_STOP_PCT, CFG.BEAR_CORE_EQUITY_STOP_BUDGET / max(lev, 1.0))
    if c >= ep * (1.0 + stop_dist):
        return {"action": "FLAG_NEXT_OPEN", "reason": "BEAR_CORE_STOP_CLOSE", "fill_price": None}

    m20 = CFG.sma(closes, CFG.MA_FAST, bar_idx)
    if m20 is not None and c > m20:
        return {"action": "FLAG_NEXT_OPEN", "reason": "BEAR_CORE_MA20_BREAK", "fill_price": None}

    # Profit-confirmed Tranche 2 Pyramiding (NEVER averages down on a losing short!)
    if tranche == 1 and c <= ep * (1.0 - CFG.BEAR_CORE_PYRAMID_DROP_PCT):
        r2 = CFG.rsi2_ewm(closes)[bar_idx]
        if r2 is None or r2 > CFG.BEAR_CORE_PYRAMID_RSI2_MIN:
            return {"action": "PYRAMID_NEXT_OPEN", "reason": "BEAR_CORE_PYRAMID_TRANCHE2", "fill_price": None}

    return {"action": "HOLD", "reason": "HOLD", "fill_price": None}

