# Inverse (short) test of the coin entries — 2026-12-04 (owner question, rule R21)

**Question (owner):** the coin strategies (reference bar, MA, MarketTrend) only go long on fixed conditions and MA / reference bar lose; at the same entries a SHORT should then win. Is that logical?

**Data:** export 2026-12-04 11:03 (app 0.10.3): 326 closed coin positions 11-18..12-04 (MA 192, reference 96, MarketTrend 38; 14 entry days); 1-minute candles of every position window and 60-minute candles of every traded market (public Upbit API). Script: `tools/artitrade/analysis/flipshort.py`. Fee 0.05 % a side, funding / spread / slippage NOT included. Window: BTC fell all period (24 h mean −1.1 %, the traded coins −0.8 %/24 h), long-term trend DOWN.

## Results
| Test | MA (n 192) | Reference bar (n 96) | MarketTrend (n 38) |
|---|---|---|---|
| Long, actual, mean per trade | −0.80 % | −0.85 % | +0.21 % |
| A. Same entry, mirrored exits (short), net of 0.1 % round trip | **+0.60 %** (day-cluster interval +0.11 .. +1.09) | **+0.66 %** (−0.29 .. +1.34, includes 0) | **−0.41 %** (−1.77 .. +1.53) |
| B. Price move after the entry vs the same coins at any hour, 1 h | −0.36 % [−0.70, −0.02] | −1.39 % [−2.39, −0.41] | +0.61 % [−0.95, +2.47] |
| B. same, 4 h | −0.73 % [−1.19, −0.26] | −2.08 % [−3.27, −0.81] | −1.00 % [−2.60, +0.42] |
| B. same, 24 h | −1.20 % [−2.48, +0.04] | −3.93 % [−5.68, −2.08] | +2.10 % [−2.62, +9.11] |
| Chronological halves (B, 4 h) | −0.73 / −0.74 | −2.87 / −1.29 | −1.07 / −0.93 |
| BTC regime at entry (A, short mean): falling / flat / rising | +0.42 / +1.22 / +0.29 (n 113 / 48 / 31) | +0.37 / +0.91 / +0.74 (n 33 / 23 / 40) | −1.59 / −0.40 / n 4 |

By time frame (A): MA 5m +0.70 % (n 157), MA 30m −0.16 % (25), MA 60m +0.92 % (10); reference 30m +1.29 % (33), 5m +0.34 % (50), 60m +0.17 % (10); MarketTrend 30m −1.33 % (19).

## Reading
* The idea is NOT automatically true: a strategy that loses by chance loses as a short too (both ways pay the fee). It works only if the entry spot is followed by a move DOWN that is larger than the cost. Here that is the case for MA and the reference bar (the price after the entry falls more than the same coins fall at any hour: 1 h −0.4 / −1.4 %, 4 h −0.7 / −2.1 %), consistent in both chronological halves, but it is not the case for MarketTrend (long wins, short loses −0.41 %).
* Cause (inference): the triggers buy strength (MA cross / surge reference bar); after it the price gives back. A falling market makes this look larger; the "same coins at any hour" baseline removes the market drift, the effect remains.
* Limits: 17 days, ONE market regime (falling), 14 entry days, three strategies x several horizons tested (multiple comparisons), hindsight; the reference-bar interval includes 0 on a day-cluster basis; effect sizes shrink by funding + spread + slippage (unknown). A short cannot be done on Upbit KRW spot; a derivatives venue is needed (not in the app; real mode disabled; R15 needs the paper run to be executable in real).
* Not tested: rising market; stop-order slippage of the mirrored stop (the long's target limit becomes a short stop order); coins without a perpetual contract.

## Proposal (owner decides)
Record-only "virtual short" for every coin MA / reference entry (same entry, mirrored stop / target, fees + an assumed funding), shown in the analysis tab, for at least one month incl. a rising-market spell, before any real switch. Spot-feasible alternative from the same finding: wait for a lower buy limit after the signal (1 h −0.4 % / −1.4 %) - already partly covered by the limit-planning study C19.
