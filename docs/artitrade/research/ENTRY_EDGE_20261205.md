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

## 4. Why did the Bybit reference long earn ~100k KRW in one night when Upbit never did? (owner, 2026-12-05; `randomentry.py`, `refsim.py`, `refsplit.py`)
* **All 34 Bybit trades were bought at a coin market score of -12 .. -20** (median -19.8). The Upbit coin reference bar buys only at a positive score (0.2.9 / 0.4.3 gate), so Upbit would have refused every one of them; on Upbit 64 of 73 reference entries (11-21..29) were at score >= 0.
* **The night was a crash, not a bounce:** the average top-80 Upbit coin bought in that night was -10.2 % twelve hours later, the worst 12-hour window of the 5 months (percentile 0). Random entries every 10 minutes with the shadow's exits on Upbit 1-minute candles that night: win 47-51 %, mean -2.9 .. -5.1 % per trade (target +2 % / stop -7 or -13 %), median 38-45 minutes to reach +2 %.
* **So the entry LOCATION made the difference:** the shadow's buy limit sits at the LOW of the reference bar; that night the bars were huge bounce bars (median range 13 % on 30m), i.e. the limit was the crash low, and fills came on re-tests of that low; +2 % came back within a median 4 minutes (violent micro-bounces), the wide stop (bar range) was rarely reached before.
* **Paper fill rule may inflate it (not settled):** the shadow counts a limit as filled when a 1-minute low TOUCHES it. Upbit 1-minute replay of the same mechanics that night: touch-fills 11, win 64 %, +0.28 %; trade-through fills 9, win 56 %, -0.08 % (too few). Bybit candles cannot be read from this environment (HTTP 403), so the next step is to record touch vs trade-through in the shadow itself.
* **5 months of Upbit 60m (reference type, cost = fee + own spread, n 204):** after a 24 h fall of 3-10 %: +0.42 % (n 21); flat: -0.31 % (133); after a 24 h rise >= 3 %: -0.68 % (47); large bars (>= 7.2 %) in a flat or rising market: -1.17 % (53). 15m does not repeat it (after rises +0.58 %, n 49). Upbit score groups of the reference bar (11-21..29): score < 0 n 9 -1.03 %, 0..10 -0.31 %, 10..20 +0.71 %, >= 20 -0.99 %: the score gate itself is not shown to be the cause.
* Reading: one crash night, 34 trades, a strategy that bought crash lows the Upbit app is not allowed to buy, and a fill rule that is generous to exactly those wicks. It is not evidence that the reference long works; it is a lead for a "crash-low re-test" test with strict fills.

## 5. Reference bar: location inside the previous 4 hours (owner rule, 2026-12-05; `reflocation.py`, `refbt.py`)
Owner idea: at the reference bar's occurrence, price in the lowest 20 % of the previous 4 hours' range -> buy on Upbit, otherwise not; highest 20 % -> Bybit short test; win rate irrelevant.
* **Upbit ledger (12-04 export, 88 of 96 reference positions with a 4 h window, real exits):** location of the bar's CLOSE: lowest 20 % n 3 (-3.30 %, -27,022 KRW); 20-80 % n 7 (-1.71 %, -20,757); highest 20 % n 78 (-0.65 %, -139,584). Median location 1.28 = a reference bar closes ABOVE the previous 4 h high (surge bar): only 3 of 88 would be bought, all losers. By the bar's LOW: lowest 20 % n 6 -2.70 %, 20-80 % n 54 -1.02 %, highest n 28 -0.05 %. Halves: lowest-20 % n 2 / 1.
* **Bybit 5 months** (API blocked here -> the unchanged `d_upbit.ref_features` on public Upbit candles of the 80 most traded coins as the price proxy; 60m 150 days n 180, 30m 150 days n 379, 5m 30 days n 202; fill = touch of the reference-low limit, life 12 bars; result from the fill bar's close; long net of fee + own spread, short net of 0.15 %): short entered when the close is in the highest 20 % (almost all above the 4 h high): 60m n 167: 4 h +0.64 %, 12 h -1.00 %, 24 h +0.40 %; 30m n 342: +0.59 / -0.58 / +0.95 %; 5m n 179: -0.53 / +0.22 / -0.45 % -> the sign flips with the holding time and with the frame, intervals include 0: NO short edge. Long when the bar's LOW is in the lowest 20 %: 30m n 50: 4 h +0.21 %, 12 h +0.41 %, 24 h +0.91 % (halves +0.19/+0.23, +0.27/+0.61, +0.59/+1.39, 90 % intervals include 0); 60m n 26: +0.99 / +1.39 / +3.52 % (24 h halves -0.79 / +7.83); 5m n 19 inconsistent. A weak long lead for 30m / 60m, not proven.
* Reading: the rule does not make the Upbit reference bar profitable (it removes 97 % of its entries and the 3 left lost), and the short on high-location bars has no stable edge. The only lead is the opposite of the owner's wording - the bar's low, not its close, sitting near the 4 h low (support re-test) - on 30m / 60m with n 26-50.

## 6. Spread before a plunge / surge (owner question, 2026-12-05; `spreadpat.py`, `bookstat.py`)
Data: the app's own best bid / ask observations (78-80 coins, a quote every ~2 s) of two exports: period 1 = 12-05 08:26-09:57 KST (8,830 windows, 5 min: surge >= +1 % in 25.1 %, plunge <= -1 % in 20.0 %), period 2 = 13:46-15:18 (9,874 windows, 9.3 % / 7.2 %). Before-window = the last 2 minutes; outcome = the next 5 minutes of the mid.
* **Spread spike before a big move, either direction** (lift = P(event | top tenth) / P(event); period 1 | period 2): max spread of the last 2 min (x the coin's median): surge 1.59 | 2.13, plunge 1.50 | 2.35; the bottom tenth (spread stayed at its normal level): surge 0.44 | 0.40, plunge 1.00 | 1.13. Inside the volatile tercile of the same window the lift stays (surge 1.60 | 2.36, plunge 1.72 | 2.15), in the calm / middle terciles it is mixed (so it is partly volatility itself).
* The spread's change against the window before, the mean spread, ask-up / bid-down moves all show lifts of 1.1-2.2 for BOTH directions (a volatility signature), none separates up from down: among the big movers the surge share is 0.57 overall and 0.48-0.62 in the top / bottom tenth of every spread feature; exceptions: spread tight (bottom tenth of the 2-minute max) -> surge share 0.36 | 0.42 (a move that comes out of a tight spread is more often DOWN).
* Quote-update speed (updates in the window / the window before): top tenth surge share 0.76 | 0.62 but the bottom tenth also 0.68 | 0.70: not monotone, no rule.
* **Our own buys** (12-04 ledger, 94 buys with the spread at the fill and the final result): MA (72): tightest third (spread 0.10 %) mean +0.04 %, widest third (0.71 %) -0.71 %, large losses (<= -3 %) 12 % vs 25 %, corr -0.19; all (94): +/-: -0.23 % vs -1.19 %, large losses 19 % vs 31 %; reference (22): the opposite sign (tightest third -4.55 %, n 7; too few).
* Order-book depth (26 minutes of 5-second snapshots, `bookstat.py`): imbalance of the 5 best levels flips sign between the halves, effects <= 0.3 % against a round trip of 0.45 %: nothing usable. Not tested: depth before a move over longer windows (the app records no sizes).
* Reading: a **spread spike is a volatility alarm** (a >= 1 % move within 5 minutes is 1.5-2.4 times as likely, up or down), it does not tell the direction; a **wide spread at the buy** went with worse results for the coin MA (the cost is paid at once and wide spreads sit on thin coins). Candidate use: record the spread of the last 2 minutes at every buy and sell and test 'no buy while the 2-minute max spread is above N x normal' on the next export.
