"""0.4.0 (owner 2026-12-31): Single-source-of-truth configuration and strictly causal
indicator helpers for the Unified 2-Strategy Coin Architecture (Final Certified S2:
Champion A + Real-Utilization Dynamic Regime Allocation 90/60/40 + Tiered ADV Liquidity Cap
+ BULL 60% + Short Close Stop +12% / MA20 Trend Exit / Close TP +6% + FILL 25% + PERP_FLUSH).

Pure rules, zero I/O, zero network, zero look-ahead.
Validated across 9 full years (2018-2026, 108 months, net of spot/perp fees, slippage, real
Binance Vision funding rates, FX/transfer fees, and +50bp@1%ADV square-root market-impact
slippage):
  - 9-Year Continuous Compounding (800만 start): 43.62억 (9년 9전 9승, MDD -33.1%, Calmar 3.07, Sortino 10.26)
  - Recent 3-Year Continuous (2024-2026, 800만 start): 8,737만 (27승 9패 = 75.0%, 최악월 -4.2%, MDD -15.4%)
  - Extreme 2x All-Cost + 100bp Impact Stress: 17.34억 (0 liquidations)
  - Broad Flat Parameter Plateaus verified (Short Stop +8/+10/+12%, PERP_FLUSH -7%/-8%)
  - Future-Mutation Zero-Lookahead max error: 0.000000000000 KRW

CC Integration Note:
  - Strategy modules (this config + allocator + long engine + short engine) are pure rules.
  - CC wires them into android_runtime_v078, ledger/hub persistence, ARTITRADE_PC UI,
    research-history basis logging, post-exit-high tracking, and strategy_pause_v0730
    retirement of legacy standalone coin/swap, coin/panic, and coin/ma (new entries blocked;
    held positions keep their existing exit rules until closed).
"""
from __future__ import annotations

import math
import statistics

VERSION = "UNIFIED_V042_FINAL"

# ------------------------------------------------------------------
# Exchange Routing & Capital Allocation (Single Unified 800만 Strategy)
# ------------------------------------------------------------------
# Account A (Upbit KRW Spot, 1x): BULL_LEADER, LONG, FLUSH, REL, FILL, VALUE_DCA (>=2억)
# Account B (Binance/Bybit USDT-M Futures, Isolated): LOW20, BLEED, REJ, PERP_FLUSH (1x), BEAR_CORE_TOP4 (1.5x, >=2억)
EXCHANGE_ROUTING = {
    "UNIFIED_LONG": "UPBIT_KRW_SPOT",
    "UNIFIED_SHORT": "BINANCE_USDT_PERP",
}

TOTAL_SEED_KRW = 8_000_000
MIN_ORDER_KRW = 5_000
# Fallback defaults ONLY when strictly causal prior-day turnover is unavailable
ALT_ORDER_CAP_KRW = 5_000_000
FILL_CAP_KRW = 1_500_000.0

# Strictly causal Tiered ADV Liquidity Cap (scales with seed AND per-coin liquidity; BTC uncapped)
ADV_TIER_MEGA_KRW = 50_000_000_000.0   # >= 500억 KRW/day (ETH, XRP, SOL, DOGE, etc.)
ADV_TIER_MID_KRW = 10_000_000_000.0    # 100억 ~ 500억 KRW/day
ADV_CAP_FRAC_MEGA = 0.0075             # 0.75% of prior-day daily turnover
ADV_CAP_FRAC_MID = 0.0035              # 0.35% of prior-day daily turnover
ADV_CAP_FRAC_SMALL = 0.0020            # 0.20% of prior-day daily turnover (< 100억/day)
FILL_ADV_CAP_FRAC_MEGA = 0.0040        # 0.40% for 60m panic market buys
FILL_ADV_CAP_FRAC_MID = 0.0020         # 0.20%
FILL_ADV_CAP_FRAC_SMALL = 0.0012       # 0.12%
PERP_ADV_LIQUIDITY_MULT = 3.0          # Global USDT-M perp depth vs Upbit KRW spot
TOP4_GLOBAL_PERP_MARKETS = ("KRW-BTC", "KRW-ETH", "KRW-XRP", "KRW-SOL")
TOP4_PERP_ORDER_CAP_KRW = 5_000_000_000.0  # 50억 KRW/order safe cap on ETH/XRP/SOL global perps (BTC uncapped)

# Real-utilization-grounded regime weights (LONG share; SHORT share = 1 - LONG share)
REGIME_MACRO_BULL = "MACRO_BULL"       # BTC > MA50 and BTC > MA200
REGIME_TRANSITION = "TRANSITION"       # BTC > MA50 XOR BTC > MA200
REGIME_MACRO_BEAR = "MACRO_BEAR"       # BTC <= MA50 and BTC <= MA200

ALLOC_LONG_BULL = 0.90                 # SHORT new entries OFF in MACRO_BULL (real util ~2%)
ALLOC_LONG_TRANSITION = 0.60           # Both sides selectively active
ALLOC_LONG_BEAR = 0.40                 # SHORT peak 100%, LONG keeps 40% panic-shield buffer
ALLOC_DEADBAND = 0.15                  # v0.4.2: rebalance idle cash only when |actual - target| >= 15%p
ALLOC_COOLDOWN_DAYS = 30               # v0.4.2: max 1 inter-exchange transfer per 30 days (cuts wires 219 -> 75)
ALLOC_TRANSFER_FEE = 0.0015            # 0.15% realistic KRW <-> USDT transfer/FX cost
ALLOC_MIN_TRANSFER_KRW = 100_000       # Ignore tiny noisy transfers

SAVINGS_WITHDRAW_PCT = 0.20            # Month-end 20% withdrawal on profit; refill from vault on loss

# Legacy standalone coin strategies to be permanently RETIRED by CC upon v0.4.x runtime cutover
# (held positions continue exiting under their original rules; zero new entries allowed).
RETIRED_LEGACY_COIN_STRATEGIES = (
    ("coin", "swap"),
    ("coin", "panic"),
    ("coin", "ma"),
)

# ------------------------------------------------------------------
# Macro Moving-Average & Momentum Anchors (BTC Daily)
# ------------------------------------------------------------------
MA_FAST = 20
MA_MID = 50
MA_SLOW = 200
BTC_RSI_PERIOD = 14
BTC_D14_DAYS = 14

# ------------------------------------------------------------------
# UNIFIED_LONG (Upbit KRW Spot, 8 Active Slots + VALUE_DCA Vault)
# ------------------------------------------------------------------
LONG_SLOTS = 8
SPOT_RT_COST_PCT = 0.50                # 0.10% fees + 0.30% spread + 0.10% exit slippage
SPOT_SIDE_COST_FRAC = SPOT_RT_COST_PCT / 200.0
MIN_LISTING_DAYS = 90
LONG_TREND_MA = 150

# Sleeve 1: BULL_LEADER (inverse-vol weighted leaders + v0.4.2 Continuous Adaptive MA + 1% entry band)
BULL_CAP = 0.60                        # S2/M2c balanced upgrade: 60% of LONG equity in confirmed MACRO_BULL
BULL_TOP_K = 4
BULL_REBAL_DAYS = 14
BULL_MOM_LOOKBACK = 21
BULL_MAX_MOM21 = 1.20                  # 9y guard (2018-2026): exclude parabolic blow-off alts (> +120% in 21d)
BULL_VOL_LOOKBACK = 20
BULL_VOL_FLOOR = 0.015
BULL_BREADTH_MIN = 0.50                # < 50% alts > MA50 -> BTC 100% of BULL_CAP
BULL_MIN_VALUE_KRW = 5_000_000_000.0   # >= 50억 KRW daily turnover
BULL_TRIM_MULT = 1.25                  # Trim overweight leader only above 1.25x target
BULL_ENTRY_MA20_BAND = 0.01            # v0.4.2: require BTC close >= MA20 * 1.01 for fresh BULL entry (exit still < MA20)
BULL_ADAPTIVE_MA_SLOPE = 15.0          # v0.4.2 C4: ma_len = clamp(round(20 - 15 * max_unrealized_gain), 8, 20)
BULL_ADAPTIVE_MA_MIN = 8
BULL_ADAPTIVE_MA_MAX = 20

# Sleeve 2 & 3: LONG (macro bull dip) & FLUSH (bear panic with single ice-age switch & 0.5x ice-age scale)
BREADTH_DOWN_COUNT = 6                 # >= 6 coins closing <= -5% on signal day
BREADTH_DOWN_RET = -0.05
TACTICAL_MIN_VALUE_KRW = 3_000_000_000.0  # >= 30억 KRW
TACTICAL_SLOT_FRAC = 0.20
LIMIT_THROUGH_BUFFER = 0.004           # Resting limit fills only if low <= limit * (1 - 0.004)

LONG_RSI2_MAX = 10.0
LONG_LIMIT_BELOW = 0.04                # -4% resting limit
LONG_HOLD_DAYS = 10
LONG_CLOSE_STOP_PCT = 0.15             # 9y guard (2018-2026): close-based -15% stop -> next open exit (wick-immune)

FLUSH_RSI2_MAX = 10.0
FLUSH_LIMIT_BELOW = 0.08               # -8% resting limit
FLUSH_HOLD_DAYS = 3
FLUSH_D5_MIN_PCT = -30.0               # Reject vertical freefall (5d return < -30%)
FLUSH_ICE_AGE_BTC_D14_MAX = -10.0      # When BTC <= MA200, FLUSH ON only if BTC 14d <= -10%
FLUSH_ICE_AGE_SCALE = 1.0              # Final v0.4.2: full 1.0x FLUSH slot size (0.20) even in ice-age; keeps 2020-2026 reset <=4 loss months/yr (77/108)

# Sleeve 4: REL (relative-value laggard catch-up vs BTC, v0.4.2 regime-synced)
REL_Z_WINDOW = 60
REL_Z_MAX = -2.0
REL_BTC_D14_MAX_PCT = 20.0             # 9y guard (2018-2026): skip REL when BTC 14d > +20% (parabolic BTC fake-z trap)
REL_REQUIRE_BTC_UP200 = True           # v0.4.2 W1: block REL entries in deep bear (BTC <= MA200)
REL_EXIT_ON_BTC_BELOW_MA50 = True      # v0.4.2 W1: flag next-open exit when BTC closes <= MA50
REL_MIN_VALUE_KRW = 1_000_000_000.0    # >= 10억 KRW
REL_SLOT_FRAC = 0.15
REL_MAX_NEW_PER_DAY = 5
REL_HOLD_DAYS = 30
REL_CLOSE_STOP_PCT = 0.20              # Close-based -20% stop -> next open exit (wick-immune)

# Sleeve 5: FILL (intraday 60m Upbit KRW BTC panic counter-cyclical shield — 25% + Tiered ADV cap)
FILL_FRAC = 0.25                       # S2 upgrade: 15% -> 25% bounded by per-coin Tiered ADV cap
FILL_BTC_1H_MAX = -0.02                # BTC 1h return <= -2.0%
FILL_BTC_RSI14_MAX = 65.0              # Pre-crash completed BTC 60m Wilder RSI(14) <= 65
FILL_TOP_N = 3
FILL_TARGET_PCT = 0.03                 # +3% resting limit TP
FILL_HOLD_HOURS = 24
FILL_SLIP_PCT = 0.001

# ------------------------------------------------------------------
# UNIFIED_SHORT (Binance/Bybit USDT-M Perp, Isolated, 6 Short Slots + 3 PERP_FLUSH + BEAR_CORE_TOP4)
# ------------------------------------------------------------------
SHORT_SLOTS = 6
PERP_RT_COST_PCT = 0.21                # Taker 0.055% x 2 + slippage 0.05% x 2
SHORT_LEVERAGE = 1.0
SHORT_MARGIN_MODE = "ISOLATED"
SHORT_ALLOW_BTC = True                 # v0.4.2 W1: allow KRW-BTC in LOW20/BLEED/REJ (removes large-seed bear blind spot)
SHORT_MIN_VALUE_KRW = 5_000_000_000.0  # >= 50억 KRW daily turnover
SHORT_CLOSE_STOP_PCT = 0.12            # S2 upgrade: close-based +12% stop -> next open
SHORT_MA20_EXIT = True                 # S2 upgrade: symmetric to BULL MA20 exit — coin close > MA20 flags next-open exit
SHORT_CLOSE_TP_PCT = 0.06              # S2 upgrade: close-based +6% profit lock -> next open exit
SHORT_EMERGENCY_STOP_MULT = 1.60       # 0.4.3 (AG #140): intraday +60% circuit breaker of LOW20 / BLEED / REJ
SHORT_LIQ_GUARD_MULT = 1.95            # Isolated 1x worst-case liquidation guard
SHORT_RSI2_EXIT_MAX = 10.0             # Exit next open when coin RSI(2) < 10

# Short Sleeve 1: BLEED (Priority 0, Full Bear: BTC <= MA20 & MA50 & MA200)
BLEED_PRIORITY = 0
BLEED_BTC_RSI_MIN = 32.0
BLEED_D5_MIN_PCT = -12.0
BLEED_D5_MAX_PCT = 0.0
BLEED_HOLD_DAYS = 7

# Short Sleeve 2: LOW20 (Priority 0, Full Bear: BTC <= MA20 & MA50 & MA200)
LOW20_PRIORITY = 0
LOW20_BTC_RSI_MIN = 35.0
LOW20_D5_MIN_PCT = -15.0
LOW20_LOOKBACK = 20
LOW20_HOLD_DAYS = 5

# Short Sleeve 3: REJ (Priority 1, Bear/Transition: BTC <= MA50 — v0.4.2 0.25x anti-V-rally guard)
REJ_PRIORITY = 1
REJ_PREV_RSI2_MIN = 75.0
REJ_PREV_D5_MAX_PCT = 25.0
REJ_HOLD_DAYS = 7
REJ_UP20_SCALE = 0.25                  # v0.4.2 W1: cut counter-trend REJ size to 25% when BTC > MA20

# Perp Counter-Cyclical Sleeve 4: PERP_FLUSH (USDT-M Perp, Isolated 1x LONG, 0.21% RT)
PERP_FLUSH_MIN_VALUE_KRW = 5_000_000_000.0
PERP_FLUSH_RSI2_MAX = 15.0
PERP_FLUSH_D5_MIN_PCT = -20.0
PERP_FLUSH_LIMIT_BELOW = 0.08          # -8% resting limit (flat plateau with -7%)
PERP_FLUSH_SLOT_FRAC = 0.15            # 15% of SHORT/Perp active equity per fill
PERP_FLUSH_MAX_SLOTS = 3
PERP_FLUSH_MAX_CANDS = 6
PERP_FLUSH_HOLD_DAYS = 2               # 2d close exit or MA5 reclaim next-open
PERP_FLUSH_CLOSE_STOP_PCT = 0.12       # Close-based -12% stop -> next open

# Short Sleeve 5: BEAR_CORE_TOP4 (v0.4.2 Large-Seed >=2억 Auto-Switch, Top-4 Majors Pyramiding 2-Tranche Short, 1.5x)
# Dormant below 2.0억 total equity; auto-activates >=2.0억 in FULL_BEAR to deploy idle SHORT USDT into
# global-liquidity TOP4 (BTC, ETH, XRP, SOL) with 50% initial tranche + 50% profit-confirmed pyramid tranche
# ONLY after -4% favorable drop (zero averaging down on losses!). Hedges VALUE_DCA bear drawdown.
BEAR_CORE_ENABLED = True
BEAR_CORE_MIN_EQUITY_KRW = 200_000_000.0   # 2.0억 auto-activation threshold (mirrors VALUE_DCA)
BEAR_CORE_ASSETS = ("KRW-BTC", "KRW-ETH", "KRW-XRP", "KRW-SOL")
BEAR_CORE_CAP_FRAC = 0.40                  # Max 40% of SHORT active equity across eligible TOP4
BEAR_CORE_LEVERAGE = 1.5                   # Isolated 1.5x on Binance/Bybit USDT-M Futures
BEAR_CORE_INIT_TRANCHE_FRAC = 0.50         # 50% Tranche 1 on confirmed FULL_BEAR breakdown
BEAR_CORE_PYRAMID_DROP_PCT = 0.04          # +50% Tranche 2 ONLY if close <= entry * 0.96 (profit proven!)
BEAR_CORE_PYRAMID_RSI2_MIN = 15.0          # Do not pyramid into extreme oversold
BEAR_CORE_BTC_RSI_MIN = 32.0               # Skip initial entry if BTC already deeply oversold
BEAR_CORE_LIQ_BUFFER_FRAC = 0.85           # Intraday liquidation guard = entry * (1 + 0.85 / leverage)
BEAR_CORE_EQUITY_STOP_BUDGET = 0.15        # Close stop = min(SHORT_CLOSE_STOP_PCT, 0.15 / leverage)

# ------------------------------------------------------------------
# Sleeve 6: VALUE_DCA Vault (Large-Seed Idle-Cash Deep-Value BTC+ETH Accumulation)
# Auto-switches ON ONLY when total equity >= 2.0억 KRW AND LONG free cash >= 35%.
# ------------------------------------------------------------------
VALUE_DCA_ENABLED = True
VALUE_DCA_MIN_EQUITY_KRW = 200_000_000.0   # 2.0억 auto-activation threshold (OFF for small seeds)
VALUE_DCA_MIN_LONG_IDLE_FRAC = 0.35        # Require >= 35% idle cash in LONG account before buying
VALUE_DCA_MAX_EQUITY_FRAC = 0.15           # Max 15% of total equity in deep-value BTC+ETH vault
VALUE_DCA_MONTHLY_STEP_FRAC = 0.05         # 5% of total equity per qualifying UTC calendar month
VALUE_DCA_FREE_CASH_USE_MAX = 0.40         # Never spend more than 40% of current free LONG cash in one step
VALUE_DCA_DISCOUNT_MA200_MULT = 0.85       # Buy only in extreme fear: BTC close < MA200 * 0.85
VALUE_DCA_OVERHEAT_MA200_MULT = 1.40       # Arm cycle exit after BTC exceeded MA200 * 1.40
VALUE_DCA_OVERHEAT_LOOKBACK_DAYS = 60      # Overheat lookback window (completed days)
VALUE_DCA_ASSETS = ("KRW-BTC", "KRW-ETH")  # Zero delisting risk, infinite/mega liquidity
VALUE_DCA_MIN_ORDER_KRW = 50_000.0


def compute_bull_adaptive_ma_window(max_gain_frac):
    """Strictly causal continuous gain-adaptive trailing MA window for BULL_LEADER (v0.4.2 C4).

    `ma_len = clamp(round(20 - 15 * max(0, max_gain_frac)), 8, 20)`
      0% -> MA20, +20% -> MA17, +40% -> MA14, +60% -> MA11, +80%+ -> MA8.
    """
    g = max(0.0, float(max_gain_frac))
    raw = int(round(float(BULL_ADAPTIVE_MA_MAX) - float(BULL_ADAPTIVE_MA_SLOPE) * g))
    return max(int(BULL_ADAPTIVE_MA_MIN), min(int(BULL_ADAPTIVE_MA_MAX), raw))


def compute_alt_liquidity_cap_krw(market, prev_daily_value_krw=None, is_fill=False, is_perp=False):
    """Strictly causal Tiered ADV Liquidity Cap for a single order (KRW).

    - `KRW-BTC` is uncapped (`math.inf`).
    - On global USDT-M futures (`is_perp=True`):
        * TOP4 (`KRW-ETH`, `KRW-XRP`, `KRW-SOL`) use `TOP4_PERP_ORDER_CAP_KRW` (50억/order).
        * Other perp alts scale `prev_daily_value_krw` by `PERP_ADV_LIQUIDITY_MULT` (3.0x).
    - Tiered ADV fractions:
        * Mega (>= 500억/day): 0.75% (FILL 0.40%)
        * Mid  (100~500억/day): 0.35% (FILL 0.20%)
        * Small (< 100억/day): 0.20% (FILL 0.12%)
    - If `prev_daily_value_krw` is missing/None, safely falls back to conservative fixed caps
      (`FILL_CAP_KRW` or `ALT_ORDER_CAP_KRW`).
    """
    if market == "KRW-BTC":
        return math.inf
    if is_perp and market in TOP4_GLOBAL_PERP_MARKETS:
        return float(TOP4_PERP_ORDER_CAP_KRW)
    if prev_daily_value_krw is None or float(prev_daily_value_krw) <= 0.0:
        return float(FILL_CAP_KRW if is_fill else ALT_ORDER_CAP_KRW)
    val = float(prev_daily_value_krw) * (float(PERP_ADV_LIQUIDITY_MULT) if is_perp else 1.0)
    if val >= ADV_TIER_MEGA_KRW:
        frac = FILL_ADV_CAP_FRAC_MEGA if is_fill else ADV_CAP_FRAC_MEGA
    elif val >= ADV_TIER_MID_KRW:
        frac = FILL_ADV_CAP_FRAC_MID if is_fill else ADV_CAP_FRAC_MID
    else:
        frac = FILL_ADV_CAP_FRAC_SMALL if is_fill else ADV_CAP_FRAC_SMALL
    return val * frac



# ------------------------------------------------------------------
# Strictly Causal Pure Indicator Helpers (Read ONLY <= idx)
# ------------------------------------------------------------------
def sma(closes, n, idx=None):
    """Simple moving average of `n` closes ending at `idx` (inclusive). Strictly causal."""
    if not closes:
        return None
    i = len(closes) - 1 if idx is None else idx
    if i < 0 or i >= len(closes) or i + 1 < n or n <= 0:
        return None
    return sum(closes[i - n + 1:i + 1]) / float(n)


def rsi2_ewm(closes):
    """RSI(2) using EWM(alpha=0.5, adjust=False) matching swap_engine_v133 & 7y backtest."""
    n = len(closes)
    out = [None] * n
    au = ad = None
    for i in range(1, n):
        d = closes[i] - closes[i - 1]
        up = d if d > 0.0 else 0.0
        dn = -d if d < 0.0 else 0.0
        au = up if au is None else 0.5 * au + 0.5 * up
        ad = dn if ad is None else 0.5 * ad + 0.5 * dn
        out[i] = None if ad == 0.0 else 100.0 - 100.0 / (1.0 + au / ad)
    return out


def rsi_wilder_series(closes, period=14):
    """Wilder's RSI(period) series, strictly causal at every index."""
    n = len(closes)
    out = [None] * n
    if n <= period:
        return out
    gains = 0.0
    losses = 0.0
    for i in range(1, period + 1):
        d = closes[i] - closes[i - 1]
        if d > 0.0:
            gains += d
        else:
            losses -= d
    au = gains / float(period)
    ad = losses / float(period)
    out[period] = 100.0 if ad == 0.0 else 100.0 - 100.0 / (1.0 + au / ad)
    for i in range(period + 1, n):
        d = closes[i] - closes[i - 1]
        up = d if d > 0.0 else 0.0
        dn = -d if d < 0.0 else 0.0
        au = (au * (period - 1) + up) / float(period)
        ad = (ad * (period - 1) + dn) / float(period)
        out[i] = 100.0 if ad == 0.0 else 100.0 - 100.0 / (1.0 + au / ad)
    return out


def volatility20(closes, idx=None, window=BULL_VOL_LOOKBACK, floor=BULL_VOL_FLOOR):
    """20-day realized daily return standard deviation ending at `idx`, floored at `floor`."""
    if not closes:
        return 0.05
    i = len(closes) - 1 if idx is None else idx
    if i < window or i >= len(closes):
        return 0.05
    rets = []
    for k in range(i - window + 1, i + 1):
        prev = closes[k - 1]
        if prev > 0.0:
            rets.append(closes[k] / prev - 1.0)
    if len(rets) < 5:
        return 0.05
    return max(floor, statistics.pstdev(rets))


def pct_return(closes, lookback, idx=None):
    """Percentage return over `lookback` bars ending at `idx`, or None if unavailable."""
    if not closes:
        return None
    i = len(closes) - 1 if idx is None else idx
    if i < lookback or i >= len(closes):
        return None
    base = closes[i - lookback]
    if base <= 0.0:
        return None
    return (closes[i] / base - 1.0) * 100.0


def find_day_index(rows, day_key):
    """Locate index of `day_key` in ascending bar list where row[0] is day_key (or ts//86400)."""
    for i in range(len(rows) - 1, -1, -1):
        d = rows[i][0]
        if d == day_key:
            return i
        if d < day_key:
            return None
    return None


def market_breadth_stats(histories, day_key):
    """Compute strictly causal market breadth on `day_key` across `{market: rows}` where
    each row is `(day_key, open, high, low, close, volume, value_krw)`.

    Returns:
      {
        "down5_count": int,      # non-BTC + BTC coins closing <= -5% vs prior bar
        "above_ma50_ratio": float, # fraction of non-BTC coins (>= 90 bars) closing > MA50
        "above_ma50_count": int,
        "eligible_ma50_count": int,
      }
    """
    down5 = 0
    above50 = 0
    elig50 = 0
    for market, rows in histories.items():
        idx = find_day_index(rows, day_key)
        if idx is None:
            continue
        closes = [r[4] for r in rows[:idx + 1]]
        if idx >= 1 and closes[idx - 1] > 0.0:
            if (closes[idx] / closes[idx - 1] - 1.0) <= BREADTH_DOWN_RET:
                down5 += 1
        if market != "KRW-BTC" and idx >= MIN_LISTING_DAYS:
            m50 = sma(closes, MA_MID, idx)
            if m50 is not None:
                elig50 += 1
                if closes[idx] > m50:
                    above50 += 1
    ratio = (above50 / float(elig50)) if elig50 > 0 else 0.0
    return {
        "down5_count": down5,
        "above_ma50_ratio": ratio,
        "above_ma50_count": above50,
        "eligible_ma50_count": elig50,
    }


def coin_btc_zscore(coin_rows, coin_idx, btc_close_by_day, window=REL_Z_WINDOW):
    """60-day sample z-score of `coin_close / btc_close` ending at `coin_idx`. Strictly causal."""
    if coin_idx < window - 1 or coin_idx >= len(coin_rows):
        return None
    ratios = []
    for k in range(coin_idx - window + 1, coin_idx + 1):
        dk = coin_rows[k][0]
        c = coin_rows[k][4]
        bk = btc_close_by_day.get(dk)
        if bk is None or bk <= 0.0 or c <= 0.0:
            return None
        ratios.append(c / bk)
    mean = sum(ratios) / float(window)
    var = sum((x - mean) ** 2 for x in ratios) / float(window - 1)
    sd = math.sqrt(var) if var > 0.0 else 0.0
    if sd <= 0.0:
        return None
    return (ratios[-1] - mean) / sd
