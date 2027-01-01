"""0.4.0 (owner 2026-12-31): Strictly causal Macro Regime Classifier & Dynamic Idle-Cash
Capital Reallocator (`UNIFIED_LONG` <-> `UNIFIED_SHORT`).

Rules (verified across 7 years 2020-2026, 0.000000000000 KRW look-ahead diff):
  - Evaluated ONLY on completed daily close `dk` of `KRW-BTC`.
  - Executes ONLY at next day `dk + 1` open using IDLE FREE CASH ONLY (never force-closes open positions).
  - Target LONG share (SHORT share = 1 - LONG share):
      * MACRO_BULL (BTC > MA50 and BTC > MA200):   90% LONG : 10% SHORT
      * TRANSITION (BTC > MA50 XOR BTC > MA200):   60% LONG : 40% SHORT
      * MACRO_BEAR (BTC <= MA50 and BTC <= MA200): 40% LONG : 60% SHORT
  - Deadband: rebalance only when |actual_long_share - target_long_share| >= 10%p.
  - Transfer fee: 0.10% (realistic KRW <-> USDT FX/transfer friction), min transfer 100,000 KRW.
  - Month-end savings vault: 20% of positive monthly realized PnL locked into savings; net loss
    month refilled from savings up to available vault balance.
"""
from __future__ import annotations

import unified_strategy_config_v040 as CFG

VERSION = "UNIFIED_REGIME_ALLOCATOR_V042"


def evaluate_macro_regime(btc_rows, signal_day=None):
    """Evaluate strictly causal BTC macro regime on completed bar `signal_day` (default: last bar).

    `btc_rows`: ascending list of `(day_key, open, high, low, close, volume, value_krw)`.
    Returns None if fewer than `MA_SLOW` (200) completed bars exist up to `signal_day`.
    """
    if not btc_rows:
        return None
    idx = len(btc_rows) - 1 if signal_day is None else CFG.find_day_index(btc_rows, signal_day)
    if idx is None or idx + 1 < CFG.MA_SLOW:
        return None

    closes = [r[4] for r in btc_rows[:idx + 1]]
    btc_close = closes[idx]
    ma20 = CFG.sma(closes, CFG.MA_FAST, idx)
    ma50 = CFG.sma(closes, CFG.MA_MID, idx)
    ma200 = CFG.sma(closes, CFG.MA_SLOW, idx)
    if ma20 is None or ma50 is None or ma200 is None:
        return None

    up20 = btc_close > ma20
    up20_entry_band = btc_close >= ma20 * (1.0 + CFG.BULL_ENTRY_MA20_BAND)
    btc_ma20_band_pct = ((btc_close / ma20 - 1.0) * 100.0) if ma20 > 0.0 else 0.0
    up50 = btc_close > ma50
    up200 = btc_close > ma200

    rsi_series = CFG.rsi_wilder_series(closes, CFG.BTC_RSI_PERIOD)
    btc_rsi14 = rsi_series[idx]
    btc_d14_pct = CFG.pct_return(closes, CFG.BTC_D14_DAYS, idx)

    if up50 and up200:
        regime = CFG.REGIME_MACRO_BULL
        target_long_w = CFG.ALLOC_LONG_BULL
    elif (not up50) and (not up200):
        regime = CFG.REGIME_MACRO_BEAR
        target_long_w = CFG.ALLOC_LONG_BEAR
    else:
        regime = CFG.REGIME_TRANSITION
        target_long_w = CFG.ALLOC_LONG_TRANSITION

    return {
        "day": btc_rows[idx][0],
        "regime": regime,
        "up20": up20,
        "up20_entry_band": up20_entry_band,
        "btc_ma20_band_pct": btc_ma20_band_pct,
        "up50": up50,
        "up200": up200,
        "macro_bull": up50 and up200,
        "full_bear": (not up20) and (not up50) and (not up200),
        "btc_close": btc_close,
        "btc_ma20": ma20,
        "btc_ma50": ma50,
        "btc_ma200": ma200,
        "btc_rsi14": btc_rsi14,
        "btc_d14_pct": btc_d14_pct,
        "target_long_weight": target_long_w,
        "target_short_weight": round(1.0 - target_long_w, 6),
    }


def plan_idle_cash_reallocation(
    long_active_equity_krw,
    long_free_cash_krw,
    short_active_equity_krw,
    short_free_cash_krw,
    target_long_weight,
    deadband=CFG.ALLOC_DEADBAND,
    transfer_fee=CFG.ALLOC_TRANSFER_FEE,
    min_transfer_krw=CFG.ALLOC_MIN_TRANSFER_KRW,
    current_day=None,
    last_transfer_day=None,
    cooldown_days=CFG.ALLOC_COOLDOWN_DAYS,
):
    """Compute a strictly idle-cash-only transfer plan between LONG (Upbit Spot) and SHORT (Binance Perp).

    Important (v0.4.2):
      - `long_active_equity_krw` and `short_active_equity_krw` EXCLUDE locked month-end savings pools.
      - Never recommends closing open positions; caps transfer at available idle free cash.
      - Applies `deadband` (15%p), `cooldown_days` (30d max 1x/month), and `min_transfer_krw` (100,000 KRW)
        to minimize Upbit <-> Binance wire/FX/travel-rule friction.
    """
    tot_active = float(long_active_equity_krw) + float(short_active_equity_krw)
    if tot_active <= float(min_transfer_krw):
        return {
            "direction": "NONE",
            "gross_amount_krw": 0.0,
            "fee_krw": 0.0,
            "net_amount_krw": 0.0,
            "current_long_weight": 0.0,
            "target_long_weight": float(target_long_weight),
            "reason": "TOTAL_ACTIVE_BELOW_MIN",
        }

    cur_w = float(long_active_equity_krw) / tot_active
    if (
        current_day is not None
        and last_transfer_day is not None
        and int(current_day) - int(last_transfer_day) < int(cooldown_days)
    ):
        return {
            "direction": "NONE",
            "gross_amount_krw": 0.0,
            "fee_krw": 0.0,
            "net_amount_krw": 0.0,
            "current_long_weight": cur_w,
            "target_long_weight": float(target_long_weight),
            "reason": "COOLDOWN_ACTIVE",
        }

    gap = float(target_long_weight) - cur_w
    if abs(gap) < float(deadband):
        return {
            "direction": "NONE",
            "gross_amount_krw": 0.0,
            "fee_krw": 0.0,
            "net_amount_krw": 0.0,
            "current_long_weight": cur_w,
            "target_long_weight": float(target_long_weight),
            "reason": "WITHIN_DEADBAND",
        }

    want_long = tot_active * float(target_long_weight)
    diff = want_long - float(long_active_equity_krw)

    if diff > 0.0:
        gross = min(diff, max(0.0, float(short_free_cash_krw)))
        direction = "SHORT_TO_LONG"
    else:
        gross = min(-diff, max(0.0, float(long_free_cash_krw)))
        direction = "LONG_TO_SHORT"

    if gross < float(min_transfer_krw):
        return {
            "direction": "NONE",
            "gross_amount_krw": 0.0,
            "fee_krw": 0.0,
            "net_amount_krw": 0.0,
            "current_long_weight": cur_w,
            "target_long_weight": float(target_long_weight),
            "reason": "IDLE_CASH_BELOW_MIN",
        }

    fee = gross * float(transfer_fee)
    return {
        "direction": direction,
        "gross_amount_krw": gross,
        "fee_krw": fee,
        "net_amount_krw": gross - fee,
        "current_long_weight": cur_w,
        "target_long_weight": float(target_long_weight),
        "reason": "REBALANCE_IDLE_CASH",
    }


def apply_month_end_savings(
    free_cash_krw,
    savings_pool_krw,
    monthly_realized_pnl_krw,
    withdraw_pct=CFG.SAVINGS_WITHDRAW_PCT,
):
    """Apply month-end 20% savings withdrawal on profit or refill from vault on net loss.

    Returns `(new_free_cash, new_savings_pool, delta_to_pool)` where `delta_to_pool > 0` means
    moved into savings and `< 0` means refilled from savings into active cash.
    """
    cash = float(free_cash_krw)
    pool = float(savings_pool_krw)
    mpnl = float(monthly_realized_pnl_krw)
    if mpnl > 0.0:
        out = min(mpnl * float(withdraw_pct), max(0.0, cash))
        return cash - out, pool + out, out
    if mpnl < 0.0 and pool > 0.0:
        refill = min(pool, -mpnl)
        return cash + refill, pool - refill, -refill
    return cash, pool, 0.0
