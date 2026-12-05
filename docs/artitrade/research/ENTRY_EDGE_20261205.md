# Root cause of the losses and where an entry edge could be (owner question 2026-12-05, rule R21)

**Question (owner):** "방향이 아니라 비용과 손절·목표 구조의 문제" - find the very root cause and how to fix it, and find buy points that can make money.
**Data (not our ledger):** public Upbit candles of the 80 most traded KRW coins (24 h value, 12-05), 60-minute bars 2026-07-02..12-05 (77 coins used) and 15-minute bars 10-12..12-05; spread of each coin from three order-book snapshots (median 0.27 %, p75 0.54 %; BTC 0.04 %, SOL 0.06 %, XRP / ETH 0.10 %). Scripts `fetchedge.py`, `edgetest.py`, `edgeexit.py`.
**Method:** signal on a completed bar, buy at the NEXT bar's open, result after h bars minus the coin's own round-trip cost (fee 0.10 % + its spread); "excess" = result minus the average result of all coins bought at the same time (removes the market's own move = what the entry itself adds); one signal per coin per cool-down; halves = first / second half of the period; 90 % interval by bootstrapping days. Our three strategies were rebuilt on the same candles (reference bar = surge bar + resting limit at its low; MA = 5/10/20/60 rising and all below MA120, first bar; MarketTrend = first close above the Bollinger middle after RSI20 <= 30).

## 1. Root cause (60-minute bars, 77 coins, 5 months, after cost)
| | n | net after 12 h | excess vs market | 
|---|---|---|---|
| buy at any time (baseline) | all bars | -0.52 % | 0 |
| ours: reference-bar type (limit at the surge-bar low) | 231 | -0.39 % | -0.22 % |
| ours: chase the surge bar itself | 632 | -1.04 % | -0.48 % |
| ours: MA type | 1,718 | -0.57 % | -0.02 % |
| ours: MarketTrend type | 885 | -0.60 % | -0.09 % |
| best of 13 signals (RSI14 < 25 first touch) | 1,009 | -0.06 % | +0.08 % |
* (a) **The entries carry no edge.** What our entries add beyond the market's own move is about 0 (MA -0.02 %, MarketTrend -0.09 %) or negative (reference bar -0.22 %, surge chase -0.48 %: buying after a surge = buying where the price gives back).
* (b) **The cost is larger than any edge found.** Round trip on the average traded coin = 0.47 % (fee 0.10 % + spread 0.37 %); the largest excess of any of 13 common signals is +0.21 %. So every signal loses on the average coin.
* (c) **Exits cannot create an edge.** With a zero-edge entry, any stop / target only reshapes win rate vs. size of the losses (§29 of STRATEGY_TUNING: pooled best +0.07 %); stop / target pairs chosen on the first half did not hold in the second half (15m, 24 h -10 % drop: +0.75 % -> +0.01 %).
* (d) The small-target / wide-stop structure only hides (a)-(c) behind a high win rate.

## 2. Where an edge might be (candidates, not results)
Liquid coins only (spread <= 0.15 %: BTC, BCH, SOL, LINK, XRP, ETH, SUI, AVAX and 4 others; cost 0.20 %):
| signal | frame | n | net (mid horizon) | halves | interval |
|---|---|---|---|---|---|
| 24 h drop of 10 % or more | 60m, hold 12 h | 88 | +0.75 % | +0.75 / +0.76 | [-0.35, +1.81] |
| 24 h drop of 10 % or more | 15m, hold 4 h | 132 | +0.31 % | +0.03 / +0.38 | [-0.33, +0.93] |
| pull-back in an up-trend (MA20 > MA60 > MA120, RSI14 < 40) | 60m, 12 h | 195 | +0.25 % | +0.00 / +0.51 | [-0.25, +0.83] |
| our MA / MarketTrend types on liquid coins | 60m | 304 / 160 | -0.35 / -0.33 % | | |
* Only "buy after a sharp 24 h drop in a liquid coin" is positive in both halves of both frames; every interval includes 0; n 88-132 on 9-12 coins; the period was mostly falling. 60m out-of-sample exit check: ATR stop 3 / target 3 / max 48 h chosen on the first half (+2.19 %, n 19) gave +0.93 % (win 54 %, n 69) on the second half.

## 3. Reading for the owner
1. The loss comes first from the entries (no edge), then from the cost (0.47 % per round trip on the coins we trade), not from the stop / target numbers.
2. To make money an entry must add more than its cost: trade coins whose spread is small (cost 0.20 % instead of 0.47 %), stop chasing surge bars, and test the one candidate that held in both halves (sharp 24 h drop in a liquid coin) as a paper strategy before any real use.
3. Earlier findings: C22 (shorting our entries made money in the falling 11-18..12-04 window) fits (a): reference / MA entries had a negative excess in that window; it does not make the short an edge by itself (C23: one bounce night reversed it). C24 confirmed (no stop / target pair helps).

Limits: one 5-month window (mostly falling), survivorship (today's top 80), spread from one day's snapshots, bar-based fills (stop first), multiple testing (13 signals x 3 horizons x 2 frames).
