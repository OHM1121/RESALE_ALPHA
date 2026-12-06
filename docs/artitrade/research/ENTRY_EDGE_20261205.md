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

## 7. Spread of the last 2 / 5 minutes vs a 2 / 3 / 4 % move within 1 / 3 / 5 / 10 minutes (owner, 2026-12-05; `spreadpat2.py`, `spreadpat2_calm.py`, `spreadcase.py`)
Owner thresholds: 5-min strategies 2 %, 30-min 3 %, 60-min 4 %. Data: FIVE recordings of the app's own bid / ask (11-29 12:51, 11-30 21:01, 12-04 09:32, 12-05 08:26, 12-05 13:46; ~1.5 h each, 78-104 coins, a quote every ~2 s; 32,371 windows at 30 s steps). Sampled windows overlap and the recordings are different market days, so this is an association test, not a proven rule.
* **Base rate is regime dependent**: a >= 2 % move within 10 min happens in 5.3 / 14.0 / 9.3 / 27.2 / 8.4 % of windows (the five recordings); >= 4 % within 10 min 0.9 - 8.0 %.
* **Spread spike vs move** (top tenth of max spread of the last 2 / 5 min, x the coin's own median): lift 3 - 10 for 1 / 3 / 5 / 10-minute moves of every threshold, same sign in all five recordings (e.g. >= 2 % in 5 min: lift 4.4 / 3.9 / 4.8 / 2.6 / 4.4; >= 4 % in 3 min: 6.2 / 4.2 / 9.9 / 4.2 / 6.1). The 5-min MEAN spread and the change against the previous window are weaker and not consistent (lift 0.4 - 3.8, below 1 in two recordings for the 30 / 60-min thresholds).
* **But the spike is concurrent, not early**: restricted to windows where the price had been quiet (5-min range <= 0.3 %, 10,687 windows) the top 3 % spreads (>= 2.7 x median, 321 windows) were followed by ZERO moves >= 2 % in any horizon (other quiet windows 0.2 % in 5 min, 1.1 % in 10 min). Inside the price-range terciles the spike adds nothing in calm / mid windows; in the 'wild' tercile (already moving) the top tenth is 1.8 x (27.5 vs 15.1 %, >= 2 % in 5 min). The high lifts above come from the move already being in progress.
* **Direction**: spike windows followed by a >= 2 % move in 10 min went down-only 65 / 71 / 64 % on the three falling days (11-29, 11-30, 12-04) but 34 / 49 % on 12-05: the direction follows the day's market, not the spread.
* **Own fills**: 5 buys inside a recording window (`spreadcase.py`: CT, EUL, XCN, RE, ZORA) - none had a spread >= 2.5 x median before or after the buy (max 2.4 x); the two big losses (RE -12 %, XCN -6.8 % within 30 min) were bought after 8 - 23 % falls with no spread warning.
* Reading: spread is a **volatility-in-progress** indicator. As a pre-entry avoid / take filter it gives nothing the price range does not already show; as a pre-move warning it failed the quiet-price test (0 of 321). Not proposed as a rule. The recording added in 1.3.0 (depth at every fill) is the way to test it on our own fills.

## 8. One advance signal for a big surge / plunge, direction ignored (owner, 2026-12-05; `precursor.py`, `precursor2.py`)
Data: public Upbit 5-min candles with value and volume, 77 liquid KRW coins, 30 days (11-05 .. 12-05), 381,415 QUIET windows (last 3 bars' range <= 0.6 %); event = high or low moves >= T % within H min (T 2 / 3 / 4 %, H 5 / 10 / 30 / 60 min); ~40 single-variable precursors (volume jump, range compression, Bollinger squeeze, narrowest bar, time since the last big bar, big bars today, 24 h change / range / distance to the 24 h high, BTC move, hour, wicks ...); lift of the top / bottom tenth in each ten-day third (a usable signal has the same sign and lift >= 1.5 in all three).
* **Only one family is stable in all three thirds: "this coin is already hot"** - a >= 2 % 5-min bar earlier today (bars since the last one small), many such bars today, big 24 h move, wide daily range, far below the 24 h high. They are one signal (volatility clustering), lifts 2.1 - 4.9 in every third.
* **Absolute numbers** (30 min >= 3 % / 60 min >= 4 %, thirds): no >= 2 % bar in 24 h: 0.9-1.5 % / 1.3-2.2 %; last such bar 2-6 h ago 3.8-5.5 % / 4.7-7.9 %; 1-2 h ago 3.6-5.8 % / 5.4-7.8 %; 30-60 min ago 1.8-9.7 % / 2.9-10.0 % (n 596 only). Never within the 30 days: 0.3-0.6 % / 0.4-1.0 %.
* **It does not give timing**: the 'hot' state (>= 2 % bar within 2 h) is 2 % of quiet windows and catches 6-13 % of the events; 40 % of the events come from coins with NO >= 2 % bar in the whole month. Inside the hot state no timing feature (volume jump, squeeze, narrow bar, spread proxy, BTC, hour ...) raised the probability >= 1.3x in all thirds. Even after the best state the probability stays 4-10 % (30 min >= 3 %).
* Not stable: volume-vs-day-median (any window), Bollinger squeeze, narrowest-bar, wick shape, hour of day - lifts flip below 1 in a third. 5-min >= 3 % / 4 % moves never happen from a quiet state (base 0.00 %).
* Together with C30 / C31 (spread = move already in progress) the answer is: **there is no early warning of the exact onset in public price / volume / spread data; the only advance information is WHICH coins are volatile today**, which is a filter (where to look / where to widen stops), not a trigger. The 1.3.0 depth records and a minute-level tape (trades, not only best bid / ask) are the only untested sources.

## 9. Capitulation reversal ("buy weakness, not strength") on liquid coins (`capit.py`, grid on the first half, report on the second half; net of each coin's own cost)
Signal on a completed 60-min bar of a coin with spread <= 0.20 %: 24 h return <= -X %, close in the upper L % of the bar's range, turnover >= V x its 20-bar average; buy the next open; hold H hours; optional stop ATR(3) x 2 (the owner's ATR3). 128 combinations, 54 kept.
* Best on the SECOND half (chosen on the first): fall >= 8 %, close in upper 60 %, turnover >= 1x, hold 48 h, no stop: first half +2.45 % (n 54) -> second half +2.47 % (n 73, 25 days, 90 % [-0.76, +5.20]). Whole period: n 127 on 57 days, mean +2.46 % net, halves +2.37 / +2.55, 90 % [+0.48, +4.36].
* With the ATR3 x 2 stop the same signal drops to +1.57 % (90 % [-0.05, +3.08]): for this entry a tight stop removes the rebound that pays. 12 h hold with turnover >= 2x: +1.5 % (n 86, 90 % [+0.38, +2.44]).
* Limits: grid picked from 128 combinations (a few good ones arise by chance); trades cluster on a few crash days (57 days); about two months of 60-min history for this filter; worst drawdown during the 48 h hold not yet measured. => candidate, not a rule; needs a paper test.
* Consistency with the ledger: the two strategies that earn (supply-demand, MarketTrend = RSI <= 30 then recovery) buy weakness after a fall; reference-bar and MA buy strength after a rise (ledger 12-04: reference -174,960, MA 5m -126,575 even with the ATR3 stop; MarketTrend +33,828).

### 9b. Minute-path check of the capitulation reversal (owner: "you have the 1-minute candles, no paper test needed"; `capit1m.py`)
Same signal (liquid coins spread <= 0.20 %, 24 h fall >= 8 %, close in the upper 60 % of the 60-min bar, turnover >= 1x, buy the next open, 48 h hold); for each of the 125 usable signals (2 dropped: no minute data / hold unfinished) the public Upbit 1-minute candles of the 48 h hold were fetched; stops fill at the stop price (or the minute's open if gapped); net of the coin's own cost.
* **Drawdown inside the hold**: median lowest point -3.9 % (after 11.4 h), 25 % of trades below -6.2 %, 10 % below -11.7 %, worst -38.5 % (KRW-EUL 12-01 20:00). Dipped below -3 %: 58 %, -5 %: 37 %, -8 %: 16 %, -10 %: 14 %, -15 %: 4 %.
* **No stop, 48 h**: mean +2.08 % (halves +2.52 / +1.65), win 56 %, 53 days. **Stop -8 %, no target: mean +2.28 % (halves +2.43 / +2.14), win 54 %, per-day average +1.88 %, worst -8.4 %** (best of six stops tried). Tight stops destroy it (-3 %: +0.82 %, -5 %: +1.54 %); fixed targets cut it (+3 %: +0.72 %, +5 %: +1.25 %, +8 %: +1.26 % without stop). ATR3 x 2 on the hour path gave +1.57 % (§9).
* **Weaknesses**: (1) 38 of 125 trades sit on the 5 busiest days; without them the stop -8 % mean is +0.80 %. (2) The edge shrinks with time (stop -8 % by month: Aug +3.98 % n 19, Sep +3.68 % n 14, Oct +3.26 % n 30, Nov +1.60 % n 56, Dec -8.24 % n 2, Jul -3.18 % n 4). (3) Fall >= 8 % in 24 h happens in a few coins per day (~2 signals / day in November).
* Verdict: C33 stays WEAK-MEDIUM; the minute path does not break it (the drawdown is real and bounded by the -8 % stop) but it also shows a fading, crash-day-clustered edge. Candidate spec if built: stop -8 % from the buy price, no target, 48 h hold, liquid coins only.

## 10. Search for a rule with BOTH a high win rate and a high return, 1-2 trades a day (owner, 2026-12-05; `capsearch.py`, `capday.py`)
Events: 943 signals on 20 liquid coins (24 h fall >= 5 %, one per coin per 12 h, buy next open, hourly path, net of cost); 14 situation features; all single and two-condition rules x 24 exits (stop 5/8/10 %, target none/3/5/8 %, hold 24/48 h) = 120,384 rule-exit combinations; chosen on the first half (win >= 60 %, n >= 20), reported on the unseen second half.
* No filter: +0.01 % per trade, win 45 % (a plain 5 % fall is no edge).
* **The naive winners are noise**: the 12 best first-half rules (win 62-76 %, +5.4 to +6.9 %) came out at win 26-50 %, mean -2.8 to +3.3 % on the second half (most n <= 20).
* **Chance check**: with outcomes shuffled between events, 0.6 % of rules pass 'win >= 60 %, mean >= +1.5 %, n >= 12 on the unseen half'; on the real data 0.4 % (18 of 4,746) pass. The real data is NOT better than chance as a whole, so no single rule here is proven.
* **One theme repeats among the 18** (4 of them with n 63-72 on the second half): market-wide sell-off (breadth: >= 11 of the 20 coins down >= 5 % in 24 h) AND the coin fell >= 2.9 % in the last 4 h (or RSI20 <= 33 / close location <= 0.26), stop 8-10 %, target +8 %, hold 48 h: second half win 68-71 %, +1.5 to +2.2 %.
* **But it exists on only 14 days in 5 months** (96 events). Taking only the first 1 / 2 signals per day (the owner's rule): stop 10 % / target +5 % / 48 h: win 64 % / 73 %, +1.96 % / +2.33 % (n 14 / 26); stop 8 % / target +8 %: win 50 % / 58 %, +0.56 % / +1.77 %. The best 3 days give +23 % of the +7.8 % total (rest -15.5 % at stop 8 / target +8, first signal per day); by month Aug +7.8 (n 1), Sep +1.1, Oct +1.5, Nov -1.5 (n 6).
* Win rate and return trade off: a close target (+3 / +5 %) lifts the win rate to 70-80 % but caps the return near +1.5 to +2.5 %; no target gives the larger mean (§9b: +2.28 % at stop -8 %, n 125) with a win rate near 54 %. No combination with BOTH win >= 70 % and mean >= +3 % survived the unseen half.
* Reading: C33 (§9b, n 125 / 53 days) remains the only candidate with a usable sample; the breadth filter is a lead (only on crash days, n 14) to test, not a rule.

## 11. Why the supply-demand (수급매매) strategy wins, translated to coin (owner, 2026-12-05; `capsupply.py`, `fetchbinance.py`, `capflow.py`)
Rule read from the code (`projectgmo/selector.py`, `gmo_d1_preplan_v097.py`): D = a day that CLOSES DOWN, individuals net-SELL >= 2.5x their normal net selling (mean of their previous net-sell days, >= 5 of them), foreign AND institution both net BUYERS; D+1 limit buy at / below the D close (EWY-adjusted ceiling), partial sale near +4 %, target +5 %, hold <= 16 sessions.
Root cause (hypothesis from the rule): (1) an abnormal burst of selling by the weakest holders = supply that carries no information; (2) strong buyers take the other side, which is why the price does not collapse (absorption); (3) both together are rare, so few trades; (4) after the burst the supply is exhausted, so a small recovery (+5 %) arrives quickly, and the limit entry pays less than the close.
Coin translation (no investor split exists): Binance spot 1 h klines give the taker-buy volume, so per UTC day (= Upbit day 09:00 KST): net taker SELL = taker sell - taker buy (aggressive sellers = the dump), >= M x the mean of the previous 20 days' positive net taker selling (>= 5 such days); absorption = aggressive buyers dominate the LAST 6 h of the day (net taker flow >= 0) although the day still closes down on Upbit. Entry D+1 limit d % below the D close (fills within 24 h or no trade), target +5 %, stop 8 %, hold <= 16 d, Upbit hourly path, net of cost.
* Volume only (no direction, `capsupply.py`, 343 D-days): the burst alone is not it: 2.5x volume, down day, limit 2 %: n 34, win 79 %, +2.08 % but halves +3.52 % / -0.24 %.
* With real flow (`capflow.py`, 18 liquid coins, 651 down days with net taker selling): burst alone (V1) halves +2.35 % / -1.41 % (second half negative); price-held-only (V2) no edge (n 14-25, -0.3 to -1.2 %); **burst + late buyers (V3)**: net-sell >= 2.5x, d 0: n 12, win 83 %, +2.58 %, halves +2.59 % / +2.57 % (6 / 6 trades, win 83 / 83 %); >= 2.0x n 21 win 81 % +2.28 % (halves +3.31 / +1.50); >= 3.0x n 9 win 78 % +1.85 %; d 1 %: n 10 win 80 % +2.13 %. Controls: late buyers WITHOUT the burst n 103 win 52 % -1.25 % (second half -2.55 %); late buyers with net selling < 1x n 66 win 47 % -1.85 %. => the combination (dump + takeover) matters, neither part alone.
* **Does not survive widening the universe**: 43 coins (spread <= 0.40 %) V3 2.5x d 0: n 34 win 68 % +0.46 % (second half -1.12 %); all 59 coins: n 48 win 69 % +0.51 % (second half -0.68 %). So the clean result is the 18 most liquid coins, n 12-21 in 5 months (2-4 trades a month), either a liquidity-dependent effect (real two-sided flow) or small-sample luck. Not proven.
* Verdict: C35 candidate = 'dump + takeover' on the most liquid coins; paper test plus recording of the daily flow needed; do not scale up. Data source for the app would be Binance klines (taker buy volume) or Upbit's own trade stream (ask_bid side): not device-verified.

### 11b. Block length of the 'D' period: 24 h / 12 h / 8 h / 4 h (owner: "would 4-hour bars give more trades?"; `capflowblk.py`)
Same rule as §11 with the period = a UTC-aligned block (takeover = last quarter of the block); entry in the next block, +5 % / -8 % / 16 d, 18-19 most liquid coins, ~125-145 days.
* 24 h: dump >= 2x + takeover n 21 (5.1 / month) win 81 % +2.27 %; >= 2.5x n 13 win 77 % +1.75 %; control (takeover without dump) n 86 -1.52 %.
* **12 h**: >= 3x n 21 (4.6 / month) win 71 % +1.29 %, halves +1.05 / +1.40; >= 2.5x n 26 win 65 % +0.85 %; >= 2x n 44 win 57 % -0.52 %.
* **8 h**: n 31-66 (6.6-14 / month), win 51-55 %, mean -0.8 to -1.4 %; first half +2.1 to +4.7 %, second half -3.5 to -5.0 % (collapses).
* **4 h**: n 44-153 (9-31 / month), win 51-55 %, mean -1.0 to -1.5 %, second half -1.6 to -2.8 %. Controls n 279 -1.70 %.
* Reading: shorter blocks give 4-7x more trades but the edge disappears: a 4 h net taker dump is routine noise, only a day-scale dump carries the 'supply exhausted' meaning. 12 h with >= 3x is the only shorter variant that keeps both halves positive (n 21, +1.29 %); not enough to replace the daily rule.

### 11c. Same dump / takeover rule, checked at every 4-hour close instead of the daily close (owner: "the DAILY close was the condition, change it to the 4 h close"; `capflow4hclose.py`)
Dump = net taker selling of the last 24 h >= M x the mean of the 20 previous 24 h windows (>= 5 positive); takeover = net taker flow of the last 6 h >= 0; 'down' checked at each 4 h close (6 per day): A = the 4 h bar closes below the previous 4 h close, B = below the close 24 h earlier. Entry in the next 4 h (limit d % below), +5 % / -8 % / 16 d, 18 liquid coins, 125 days, 7,169 candidate 4 h closes.
* A: n 13-60 (3.1-14.4 / month), win 41-62 %, mean -0.25 to -2.31 %; first half +1.3 to +2.3 % (n 16-34), second half -3.5 to -8.2 %.
* B: n 28-97 (6.7-23.2 / month), win 54-65 %, mean -0.89 to +0.19 %; first half +2.3 to +4.0 % (win 79-94 %), second half -3.0 to -5.9 % (win 18-39 %).
* Controls: takeover without dump n 166-228, -1.5 to -1.6 %; dump without takeover n 113-119, -1.3 to -1.5 %.
* Reading: 3-5x more trades than the daily check (daily 2.5x: n 13), but the edge is gone: the first half is strong, the second half collapses, every 4 h variant averages about zero or less. A dump seen at a 4 h close is often still in progress; the daily close ends a whole session of selling. §11 (daily) stays the only version with both halves positive, on a very small n.

### 11d. Win = FIRST TARGET reached, 'draw' = target missed but sold at / above the buy price (owner definition, 2026-12-05; `capflowwin.py`)
First target +4 % (the supply-demand execution partial sale in `projectgmo/selector.py`; +5 % is the research target), stop 8 %, day-16 exit, daily dump + takeover rule (§11), 18 liquid coins. Win/(win+loss), draws ignored; no draw occurred (every target miss ended at the -8 % stop or below the buy price on day 16).
* dump >= 2x, next open: n 21, win 17 / loss 4, 81 %, mean net +1.47 % (halves 89 % +2.42 % n 9 / 75 % +0.75 % n 12); limit 1 % below: n 17, 76 %, +0.92 %.
* dump >= 2.5x: n 12, 83 %, +1.75 % (6 / 6 halves, 83 % / 83 %); dump >= 3x: n 9, 78 %, +1.07 %.
* With a +5 % first target the means are +2.28 / +2.58 / +1.85 %. The win rate is a property of the exit rule (§11 table), so the mean net return stays the main criterion.

### 11e. What a seed of 200 would have become (owner question; `capseed.py`)
Daily dump >= 2x + takeover (§11), buy D+1 open, stop 8 %, day-16 close, net of cost, signals 2026-08-01 .. 2026-11-13 (no signal in July or after 11-13).
* **No target (the row with the +23.6 % average win)**: 19 signal trades, mean +3.71 % per trade but ALL-IN one-at-a-time (signals during an open position skipped): 7 of 19 taken, 200 -> 167.5 (-16.2 %), worst drop -26.1 %; QUARTER (25 % of the start seed per trade, max 4 open): 18 taken, 200 -> 209.0 (+4.5 %), worst drop -9.0 %. The big winners overlapped with open positions, so the per-trade mean does not turn into money.
* **First target +4 % (stop 8 %, day-16)**: 21 signals; ALL-IN: 13 of 21 taken (11 wins, 2 stops), 200 -> 253.1 (+26.5 %), worst drop -8.3 %; QUARTER: 21 taken, 200 -> 215.4 (+7.7 %), worst drop -3.7 %.
* Simplifications: a stop fills at the stop price (no slippage), hourly path, no position limit other than the stated rule; ~3.5 months of signals, 2 losses in the +4 % version.

### 11f. TWO YEARS (2024-10 .. 2026-11) of the daily dump >= 2x + takeover rule, by year and month (owner: "pull 2 years, year / month table with totals"; `fetch2y.py`, `capmonth.py`)
18 liquid coins (chosen by TODAY's liquidity; BIGTIME from 2025-04, CFG from 2026-03), Upbit hourly + Binance taker flow, buy D+1 open, first target +4 % (sold there), stop 8 %, day-16 close, net of fee + today's spread; QUARTER capital rule (25 % of a seed of 200 per trade, no compounding, max 4 open; never binding here), booked in the buy month. 133 signals.
| year-month | trades | win (+4 %) | loss | draw | sum of net returns (%) | mean per trade (%) | P&L on seed 200 (25 % per trade) |
|---|---|---|---|---|---|---|---|
| 2024-10 | 1 | 0 | 1 | 0 | -8.26 | -8.26 | -4.13 |
| 2024-11 | 3 | 3 | 0 | 0 | +11.31 | +3.77 | +5.66 |
| 2024-12 | 3 | 2 | 1 | 0 | -0.58 | -0.19 | -0.29 |
| **2024 total** | 7 | 5 | 2 | 0 | +2.48 | +0.35 | +1.24 |
| 2025-01 | 3 | 3 | 0 | 0 | +11.40 | +3.80 | +5.70 |
| 2025-02 | 5 | 1 | 4 | 0 | -29.06 | -5.81 | -14.53 |
| 2025-03 | 9 | 4 | 5 | 0 | -26.19 | -2.91 | -13.09 |
| 2025-04 | 2 | 2 | 0 | 0 | +7.60 | +3.80 | +3.80 |
| 2025-05 | 8 | 7 | 1 | 0 | +18.26 | +2.28 | +9.13 |
| 2025-06 | 3 | 3 | 0 | 0 | +11.52 | +3.84 | +5.76 |
| 2025-07 | 8 | 5 | 3 | 0 | -5.86 | -0.73 | -2.93 |
| 2025-08 | 4 | 1 | 3 | 0 | -20.88 | -5.22 | -10.44 |
| 2025-09 | 8 | 7 | 1 | 0 | +18.19 | +2.27 | +9.09 |
| 2025-10 | 2 | 2 | 0 | 0 | +7.50 | +3.75 | +3.75 |
| 2025-11 | 4 | 4 | 0 | 0 | +15.17 | +3.79 | +7.58 |
| 2025-12 | 5 | 4 | 1 | 0 | +6.92 | +1.38 | +3.46 |
| **2025 total** | 61 | 43 | 18 | 0 | +14.55 | +0.24 | +7.28 |
| 2026-01 | 5 | 1 | 4 | 0 | -28.99 | -5.80 | -14.50 |
| 2026-02 | 3 | 2 | 1 | 0 | -0.63 | -0.21 | -0.31 |
| 2026-03 | 7 | 4 | 3 | 0 | -9.60 | -1.37 | -4.80 |
| 2026-04 | 8 | 7 | 1 | 0 | +26.05 | +3.26 | +13.03 |
| 2026-05 | 8 | 4 | 4 | 0 | -18.03 | -2.25 | -9.02 |
| 2026-06 | 7 | 4 | 3 | 0 | -9.82 | -1.40 | -4.91 |
| 2026-07 | 6 | 4 | 2 | 0 | -1.37 | -0.23 | -0.68 |
| 2026-08 | 7 | 6 | 1 | 0 | +14.24 | +2.03 | +7.12 |
| 2026-09 | 9 | 8 | 1 | 0 | +21.66 | +2.41 | +10.83 |
| 2026-10 | 1 | 1 | 0 | 0 | +3.75 | +3.75 | +1.88 |
| 2026-11 | 4 | 2 | 2 | 0 | -8.87 | -2.22 | -4.43 |
| **2026 total** | 65 | 43 | 22 | 0 | -11.60 | -0.18 | -5.80 |
| **all** | 133 | 91 | 42 | 0 | +5.43 | +0.04 | +2.71 |

win / (win + loss) = 68 %; P&L on seed 200 = +1.4 % of the seed; worst single trade -8.3 %

* **Verdict: no edge over two years.** 91 wins / 42 losses (68 %), mean per trade +0.04 % (sum +5.4 % over 133 trades), P&L on seed 200 +2.7 (+1.4 %) in 26 months; 2024 +1.2, 2025 +7.3, 2026 -5.8 (seed units). Win 68 % is only about break-even for a +4 % target against an -8 % stop.
* The 5-month window that looked good (Aug-Sep 2026: +7.1, +10.8) was the best stretch; the same table has 2025-02 (-14.5), 2025-03 (-13.1), 2025-08 (-10.4), 2026-01 (-14.5), 2026-05 (-9.0).
* Caveats: coin set chosen by present liquidity (survivorship), no slippage on stops, today's spread as the cost; both biases flatter the result, so the true figure is not better than shown.

## 12. Assembling building blocks (owner: "use the supply-demand LOGIC, assemble / disassemble combinations of your own, find the best record"; `fetch2y.py`, `capassemble.py`, `capassemble2.py`, `capassemble3.py`)
Data: ~2 years (2024-09 .. 2026-11) of Upbit hourly candles + Binance taker flow for 60 coins; 36,682 daily decision points (09:00 KST close). Blocks: 14 situation features (returns, distance below the 7-day high, location / rebound in the 24 h range, value vs the 20-day mean, net taker sell multiple, taker buy share, takeover of the last 6 h / 2 h, BTC 24 h return, market breadth = coins down >= 5 % in 24 h), 3 + 2 entries (next open, limit 1 % / 2 % below the close, and 'limit 2 % that must be traded through by 0.4 % / 1 %'), 24 exits (target +3/+4/+6/+8 %, stop 5/8/12 %, time exit 4 / 16 days).
* **Train-then-test (`capassemble.py`)**: rules chosen on the first 12 months (win 90-99 %, +6 to +7 % per trade, n 60-140, all 'BTC up >= 1.3 % while coins fall') collapsed to -4 to +0.9 % on the unseen 14 months; 0 of the top 25 passed (shuffle check: 1 of 25).
* **Consistency across three chronological thirds (`capassemble2.py`)**: 41 of 5,936 single / pair rules x 72 columns had mean >= +0.5 % in ALL three thirds (n >= 25 each) vs 0-1 on shuffled outcomes. Nearly all contain **market breadth >= 6 (>= 6 of 60 coins down >= 5 % in 24 h)** and a **resting limit buy 2 % below the close**.
* **Capital-limited reality (`capassemble3.py`; <= 2 new trades a day, most oversold first, one position per coin, <= 4 open, 25 % of a seed of 200 per trade, no compounding)**: no condition at all, same entry / exit: 1,050 trades, -52 % (the filter, not the exit, creates the edge); breadth >= 6 alone, lim2, +4 % / -12 % / 16 d: 307 trades, win 80 %, mean +0.51 %, +78 (+39 %), worst drop -14 %, 13 of 26 months negative; breadth >= 6 + taker buy share <= 0.47, lim2, +6 % / -12 % / 4 d: 204 trades, win 65 % (127 / 69 / 8 draws), mean +0.84 %, **+85.4 on 200 (+42.7 %)**, worst drop -10.5 %, 9 of 26 months negative; same filter with +4 % / 16 d: 205 trades, win 84 %, +109 (+54.6 %).
* **Fragile to the fill assumption**: a market (next-open) entry loses -74 to -99 %; limit 1 % ~ 0 to +10 %; limit 2 % touched = best. With the price required to trade THROUGH the limit by 0.4 %: breadth + buy share <= 0.47 gives +24.7 % (+4 % / 16 d) / +37.0 % (+6 % / 4 d); through by 1.0 %: +9.9 % / +5.6 %.
* Year / month table of 'breadth >= 6 + taker buy share <= 0.47, lim2 (touch), +6 % / -12 % / 4 d':

| year-month | trades | win | loss | draw | sum net % | P&L (seed 200) |
|---|---|---|---|---|---|---|
| 2024-10 | 2 | 2 | 0 | 0 | +11.40 | +5.70 |
| 2024-11 | 11 | 9 | 2 | 0 | +39.88 | +19.94 |
| 2024-12 | 8 | 6 | 2 | 0 | +19.50 | +9.75 |
| **2024** | 21 | 17 | 4 | 0 | +70.78 | **+35.39** |
| 2025-01 | 4 | 2 | 2 | 0 | -0.19 | -0.09 |
| 2025-02 | 11 | 6 | 5 | 0 | -17.45 | -8.73 |
| 2025-03 | 10 | 6 | 4 | 0 | -0.52 | -0.26 |
| 2025-04 | 6 | 4 | 1 | 1 | +13.73 | +6.87 |
| 2025-05 | 8 | 4 | 3 | 1 | -5.55 | -2.77 |
| 2025-06 | 4 | 2 | 2 | 0 | +4.64 | +2.32 |
| 2025-07 | 9 | 6 | 3 | 0 | +6.50 | +3.25 |
| 2025-08 | 4 | 2 | 0 | 2 | +15.62 | +7.81 |
| 2025-09 | 6 | 4 | 1 | 1 | +16.89 | +8.44 |
| 2025-10 | 8 | 6 | 2 | 0 | +8.29 | +4.15 |
| 2025-11 | 10 | 4 | 4 | 2 | -8.28 | -4.14 |
| 2025-12 | 14 | 9 | 5 | 0 | -2.39 | -1.20 |
| **2025** | 94 | 55 | 32 | 7 | +31.31 | **+15.66** |
| 2026-01 | 9 | 6 | 3 | 0 | +11.55 | +5.77 |
| 2026-02 | 10 | 7 | 3 | 0 | +25.75 | +12.87 |
| 2026-03 | 5 | 3 | 2 | 0 | +4.39 | +2.20 |
| 2026-04 | 8 | 5 | 3 | 0 | +13.53 | +6.76 |
| 2026-05 | 8 | 4 | 4 | 0 | -3.41 | -1.71 |
| 2026-06 | 12 | 5 | 7 | 0 | -32.44 | -16.22 |
| 2026-07 | 8 | 5 | 3 | 0 | +0.17 | +0.09 |
| 2026-08 | 7 | 5 | 1 | 1 | +22.72 | +11.36 |
| 2026-09 | 8 | 6 | 2 | 0 | +19.06 | +9.53 |
| 2026-10 | 10 | 7 | 3 | 0 | +13.01 | +6.50 |
| 2026-11 | 4 | 2 | 2 | 0 | -5.70 | -2.85 |
| **2026** | 89 | 55 | 33 | 1 | +68.62 | **+34.31** |
| **all** | 204 | 127 | 69 | 8 | +170.71 | **+85.36** |

* Verdict: the family 'market-wide sell-off + resting limit 2 % below + wide stop' is the first thing in this study that is positive in every third on a large sample and not reproduced by shuffled data; the exact rule (R5) was picked from 41 passing rules, so its own figures are optimistic; the fill assumption halves or worse the result; survivorship (today's coin list), no slippage on the -12 % stop and today's spread as cost all flatter it. It is a paper-test candidate (C36), not a proven strategy.

## 13. BTC as the common driver of the open positions (owner, 2026-12-05; `btcpair.py`, `btcbeta.py`)
Owner: positions bought at different times all reach the first target when BTC surges and all lose when BTC falls; the app labels every coin 'BTC-unrelated'; ideas: (1) find BTC's bottom, (2) build the portfolio from coins that follow / oppose / ignore BTC.
* **Pattern confirmed on the ledger** (326 closed coin positions of the 12-04 export, BTC 5-min closes over each position's OWN hold): correlation of the position result with the BTC move +0.37, slope 0.79 % per 1 % BTC. BTC fell > 1 % during the hold: n 68, win 15 %, mean -3.45 %; fell 0.3-1 %: n 68, win 35 %, -1.59 %; flat: n 94, win 61 %, +0.32 %; rose 0.3-1 %: n 44, win 64 %, -0.86 %; rose > 1 %: n 52, win 85 %, +2.36 %. 20 groups of >= 4 exits within 30 min hold 128 of the 326 positions; inside them 80 % of the positions are on the same side (50 % = independent).
* **But BTC explains only ~14 % of the variance** (r 0.37): a BTC short hedge of 0.79x the position (no fee / funding) lifts the mean from -0.70 % to -0.44 % and cuts the std only from 4.16 to 3.93; the book's problem is its own negative expectancy, not only BTC.
* **The app's label is broken by construction** (`coin_btc_context_v0100.classify`): FOLLOW needs |coin| >= 3 x |BTC| in the SAME bar where BTC moved >= 2 %. On 2 years of 60-min bars: 1,606 UNRELATED vs 14 FOLLOW vs 1 OPPOSITE observations, majority label UNRELATED for all 58 coins, although 92 % of coin-hours move in BTC's direction when BTC moves >= 1 % in the hour. A coin that rises 1.5x as much as BTC is labelled unrelated.
* Real relation (hourly returns, last 180 days, 58 coins): correlation median 0.46 (0.04 .. 0.85), beta median 1.11, none negative (no 'opposite' coin exists), 4 coins >= 0.7 (ETH 0.85, SOL 0.79, XRP 0.71, LINK 0.70), 21 at 0.5-0.7, 21 at 0.3-0.5, 12 below 0.3 (EGLD 0.04, SKY 0.09, TRX 0.13, MMT 0.15, ERA 0.20, EUL 0.22, WLFI 0.22, VANA 0.25; TRX / MMT / ERA / EUL / VANA stable in both halves).
* **BTC bottom candidates** (pre-listed, 788 days): after BTC fell >= 3 % in 24 h (n 37, 23 episodes) the next 7 days averaged -2.69 % (up 38 %); 10 %+ below the 30-day high (11 episodes): 3 d -1.03 %, 7 d -2.17 %; 'dump x2 + last 6 h buyers' never occurred for BTC (n 0), 'fell >= 3 % + buyers' n 3. No bottom signal; the data shows continuation (momentum), not rebound.

## 14. BTC bottom study on the full history, and BTC as a REACTION trigger (owner 2026-12-05; `fetchbtc.py`, `btcbottom.py`, `btcexit.py`)
* **Bottom search** (BTCUSDT since 2017-08, 81,406 hourly bars -> 19,000 four-hour decisions; train 2017-08..2021-12 = 8,241, test 2022-01..2026-12 = 10,754): 18 situation features (drawdown from the 30 / 90-day high, 24 h / 72 h return, RSI14 and RSI84, distance below the 50 / 200-day average and the 200-day slope, Bollinger %b 20 / 120, 24 h volume vs the 30-day median, 24 h taker-buy share and the 8 h takeover, last-bar lower wick, rebound from the 24 h low, 24 h range vs the 30-day median, bullish RSI divergence, trend-line break after a fall, MA20 reclaim, higher low); 112 single, 11,337 pair and 11,627 triple rules. BOTTOM = no lower low than -2 % in the next 72 h and a +3 % rise; strategy = +4 % / -3 % / 5 days.
* Base rates: BOTTOM 25.9 % (train) / 27.6 % (test); strategy -0.04 % / -0.14 %. The top train rules (BOTTOM 44-63 %, strategy +1.4 to +2.7 %, 20-59 episodes) are all 'quiet, near the 30-day high, low volatility' = the 2017-2021 bull drift; on the test: BOTTOM 24-33 %, strategy -0.52 to +0.34 %. **0 of the top 20 passed** (>= 15 episodes, BOTTOM >= 1.3x base, strategy >= base + 0.5 %); chance check (outcomes shifted in time) 2 / 0 / 0 pass. No tested indicator combination on 4-hour BTC data finds a bottom out of sample.
* **BTC as a reaction trigger** (326-position ledger, 241 with 5-minute coin candles; real: mean -0.64 %, win 49 %, sum -155 %): sell every unsold part when BTC falls D % from its high since the entry (next 5-min close of the coin, +0.1 % cost): D 0.5 %: 190 positions cut, mean -0.42 %, sum -102 % (+53); **D 0.8 %: 159 cut, mean -0.34 %, win 40 %, sum -82 % (+73)**; D 1.0 %: -0.43 %, +52; D 1.5 %: -0.57 %, +17; D 2.0 %: -0.58 %, +16. The cut positions: real -0.92 % -> -0.47 % (D 0.8 %). Entry gate 'BTC fell in the previous hour': BTC <= -0.3 % skipped 52 positions with mean -0.51 % vs kept -0.68 % (no gate effect).
* Limits: one falling-BTC regime (11-18..12-04), D chosen from five values, exits approximated at 5-minute closes; in a rising market the rule would also cut winners on BTC pullbacks (not testable here). It halves the loss, it does not create a profit (mean still -0.34 %).

## 15. New strategy search with the owner's three demands (BTC relation, indicator combinations, masters' systems) and the funding-aware Bybit-style short (owner 2026-12-05; `capmasters.py`, `capnew.py`, `capnew2.py`, `capshort.py`, `fetchperp.py`, `capshort2.py`)
**Masters' systems on one basis** (60 coins, ~2 years of Upbit daily bars, net of cost, 4 BTC filters; sources checked in this session: Minervini trend template (TradingView screeners), Connors RSI(2) (StockCharts ChartSchool), Raschke Holy Grail (TradingView / therighttrader), Williams volatility breakout and Crabel NR7 (LuxAlgo / TradingView / Oxford Strat), Wyckoff spring (practitioner scripts, volume rule disputed), Liu-Tsyvinski-Wu crypto factors (NBER w25882); Turtle, Weinstein and TD Sequential rules are the known public ones, not re-fetched). Result: Turtle 20/10 +0.59 % but only the first third (+10.75 / -7.92 / -2.42), Turtle 55/20 -7.8 %, Holy Grail -1.0 %, Williams breakout -0.4 %, NR7 -0.6 %, TD9 -1.2 %, cross-sectional reversal -1.8 %, momentum -1.7 %; Minervini, Wyckoff spring and Weinstein produced < 30 trades. **Only Connors RSI(2) with BTC above its 50-day average was positive in all three thirds** (n 147, win 63 %, +0.61 %: +2.82 / +0.67 / +0.15; without the BTC filter -0.24 %).
**Long core and blocks (`capnew.py`, 1,152 combinations)**: 207 robust (n >= 120, all three thirds positive). Ingredient means: limit entry 0 % -0.36 %, 1 % +0.37 %, 2 % below the close +1.09 %; BTC filter none -0.04 %, > 50-day +0.41 %, > 200-day +0.83 %; exit 'close > MA5' +1.03 %, target +4 % +0.39 %, target +3 % -0.44 %; market-wide sell-off block (>= 6 of 60 coins down >= 5 %) +0.45 % vs +0.25 %.
**Configuration A (long)**: RSI(2) < 15, BTC > 200-day, >= 6 coins down >= 5 % that day, resting buy limit 2 % below the close, exit close > MA5 (<= 10 days): even when the limit must be traded through by 0.4 %: 529 signals (44 distinct days), win 72 %, mean +2.77 %, thirds +2.64 / +3.34 / +2.37; capital-limited (<= 2 / day, <= 4 open, 25 % of 200 each): 75 trades, +68.8 on 200 (+34.4 %); through 1.0 %: +19.4 %. It trades only while BTC is above its 200-day average (no trade in 2026-01 .. 07); on 12-04 BTC 62.9 M vs 50-day 95.8 M and 200-day 100.2 M => dormant now.
**Short on Upbit prices without funding (`capshort.py`) is superseded** by the perp test below.
**Funding-aware short (`capshort2.py`)**: Bybit's own kline / funding history answers 403 here; public.bybit.com holds tick files only (BTCUSDT 393 MB per day) and MT4 klines to 2024, so Binance USDT-M perpetual 1-hour klines and the REALISED 8-hourly funding (data.binance.vision, 60 coins, 2024-09 .. 2026-11) were used; price check against Bybit's tick file (ALGOUSDT 2026-12-03, 24 hourly bars): mean |close difference| 0.034 %, max 0.117 %. Funding over all coins and months: mean -0.0053 %, median +0.0050 %, 67 % of the payments > 0; the shorts paid -0.16 % on average per trade (a trade in 2025-04 paid -8.63 %). Costs: taker 0.055 % + 0.05 % slippage per side = 0.21 % round trip.
324 combinations, **110 robust after funding and costs** (n >= 80, three thirds positive). Ingredient means: BTC < 50-day +1.41 % vs BTC < 200-day +0.08 %; breadth block (>= 6 of 60 coins UP >= 5 % that day) +1.14 % vs +0.35 %; RSI(2) > 95 +1.10 % vs 85 +0.53 %; stop none +1.26 %, 15 % +0.68 %, 10 % +0.29 %.
* **Short S1**: RSI(2) > 95, BTC perp < 50-day, >= 6 coins up >= 5 % that day, sell limit 1 % above the close (traded through by 0.4 %), no stop, exit close < MA5 (<= 10 days): 110 signals on 44 days, win 78 %, mean +4.00 % (funding -0.38 % per trade), thirds +4.17 / +3.94 / +3.86; capital-limited (<= 2 / day, <= 4 open, 25 % of 200 each, 1x): 66 trades, **+128.3 on 200 (+64.2 %)**, max equity drop -10.9 %, **worst trade -37.9 %**, 6 of 15 months negative; cost x1.5: +3.90 % per trade; table below.
* **Short S2 (bounded)**: RSI(2) > 95, BTC < 50-day, breadth, limit 0 %, stop 15 % above the entry: 146 signals on 48 days, win 75 %, mean +2.48 %, capital-limited 74 trades +62.3 on 200 (+31.1 %), max drop -15.5 %, worst trade -22.4 %.
* S1 monthly (seed 200 units; months without a trade omitted): 2025-01 +8.65, 02 +21.39, 03 +41.37, 04 -15.92, 09 -3.48, 11 +26.32, 12 -9.34 (2025: +68.99); 2026-01 +0.03, 02 +8.69, 03 +11.07, 04 -11.76, 05 -4.21, 06 +12.55, 07 -1.48, 11 +44.44 (2026: +59.34); total +128.33.
* Limits: Binance perps as the price / funding proxy; today's 60 coins (survivorship); fills assume the day's extreme trades through the limit; stop gaps and liquidation not modelled (1x); only 44-48 distinct signal days; the strategy is active only while BTC < its 50-day average (true on 12-04).

## 16. The research blocks fitted to the owner's three coin strategies, 60-minute frame (owner 2026-12-05: 'apply it to MY strategies, each one suitable, no shortcuts'; `capown.py`)
Entry rules and exit ladders were rebuilt from the app's own code (ma_v067_policy: first target 3.5 % 30 %, entry +1 % stop after it, second +2.5 %, trail 3 %, -15 %, 50-bar lookback-low close stop, 120 h; market_trend_v043 / 1118: first target = the entry bar's high (width <= 3 %), 30 / 35 / 35 %, trail 5 %, -15 %, 20-bar lookback stop, entry re-touch exit; reference bar = the UNCHANGED vendor `d_upbit.ref_features`, limit at the bar low, 3 bars, stop = bar range). 61 coins, 2 years of Upbit hourly candles, net of cost, blocks: BTC regime gate, BTC reaction exit, market sell-off day (>= 6 of 60 coins down >= 5 % in 24 h), patient limit (1 % / 2 % below the signal close within 4 bars, MA / MT).
* **Reference bar 60m**: as built +0.19 % per trade (n 208, first target reached 87 %, thirds +0.24 / +0.19 / +0.15). **Only on market sell-off days: +0.72 % (n 51, first target 94 %, thirds +0.13 / +0.89 / +1.34)**; calm days -0.18 %. A BTC trend gate does not help (BTC > 50-day -0.25 % mean over its combinations, none +0.28 %); the BTC reaction exit lowers it (+0.72 -> +0.54 / +0.49 %, it cuts winners).
* **MA REVERSAL_UP 60m**: as built -0.93 % (n 4,799, thirds -0.31 / -1.24 / -1.13). Ingredient means: BTC > 50-day -0.30 % vs none -0.58 %; sell-off day -0.06 % vs calm -0.59 %; patient limit 2 % -0.28 % vs immediate -0.55 %. **BTC > 50-day + sell-off day + patient limit 2 %: n 43, +1.08 %, first target 84 %, thirds +0.79 / +0.69 / +1.69**; with 1 %: n 82, +0.62 % (+1.06 / +0.28 / +0.26); without the patient limit: n 158, +0.35 % (+0.55 / -0.24 / +0.33). The BTC reaction exit is neutral (-0.47 -> -0.41 / -0.37).
* **MarketTrend 60m**: as built -0.29 % (n 3,268, thirds -0.13 / -0.32 / -0.40). A patient limit 2 % moves the mean from -0.33 % to -0.03 %; BTC gates (-0.09 % none vs -0.11 % > 50-day) and sell-off days (-0.13 % vs -0.16 %) change nothing; best combination +0.17 % (n 570, thirds +0.30 / +0.31 / -0.31). No robust improvement found.
* Limits: 60-minute frame only (5m / 30m / day not tested: no 2-year data for 5m / 30m; the day frame was not rebuilt); the ladders are rebuilt approximations (the real ledgers are the check); best cells hold 43-51 trades; the MA signal count (4,799 in 2 years) is far above the real app's count, so the rebuilt as-is figure is only a baseline for the blocks.

## 17. Scaled buying and scaled selling ("make profit unavoidable", owner 2026-12-06; `capgrid.py`)
Spot long-only ladder, 25 liquid coins with the full 2 years of hourly Upbit candles (2024-10-24 .. 2026-12-05; equal weight; each coin's capital split in K tranches; first tranche at the anchor open, the others as resting limits spacing s % apart, a limit counts as filled when the low trades 0.1 % through it; sell all at the average cost + t % ('avg') or every tranche at its own buy + t % ('grid'); a tranche bought in a bar is not sold in that bar; cost per side = half of fee 0.10 % + the coin's spread). Buy and hold of the same 25 coins: -60.4 %.
* **Plain ladders lose**: 216 combinations (K 3/5/8, spacing 2/3/5 %, take 2/3/5 %, avg / grid, BTC > 200-day gate, stop none / 25 %): **0 positive**, best -3.1 % (K 3, 2 %, +5 %, avg), maximum drawdown -42 % (91 % of the combinations worse than -30 %); a 25 % stop is worse (-38.7 % mean vs -28.3 %), the BTC > 200-day gate for new anchors alone is better (-28.9 % vs -38.1 %) but still negative because positions opened in the gate stay open when the regime turns.
* **What makes it positive is the regime exit, not the ladder**: new anchors only while BTC > its 50-day average AND everything sold at the next open when BTC closes below it (324 combinations incl. take 8 %): that family has 36 combinations, **33 positive (92 %)**, median +18.0 %, 10th percentile +3.3 %, 90th +35.0 %; by take profit: 2 % median +3.4 % (6 of 9 positive), 3 % +13.1 % (9 of 9), 5 % +24.2 % (9 of 9), 8 % +34.5 % (9 of 9). Forced exit 'BTC < 50-day' mean over all combinations +6.4 % vs -29.5 % without it.
* Best settings: K 3, s 3 %, take 8 %: +43.3 %, max drawdown -23.4 %; K 5, s 8 %, take 8 %: +35.6 %, max drawdown -14.1 %, 92 % of the coins positive; K 8, s 5 %, take 8 %: +34.5 %, max drawdown -14.2 %, 92 %; K 8, s 8 %, take 8 %: +25.9 %, max drawdown -9.4 %. Return by eighth of the period (K 5, s 8, t 8): +22.7, -4.0, +5.0, -1.9, -0.9, +0.3, +2.7, +9.4 % (7 of 8 eighths: 2 negative of the first four, the loss stretches are small, the first eighth (the 2024-11 .. 2025-01 bull run) carries +22.7 %).
* Stress: costs x2: K 5 s 8 t 8 +26.9 % (maxDD -15.2 %), K 8 s 5 t 8 +27.4 %, K 3 s 5 t 8 +24.7 % (maxDD -28.9 %), K 5 s 5 t 5 +9.1 %; fills only when the low is 0.5 % through the level: +28.2 % / +24.9 % / +26.3 % / +8.0 %.
* Single coins (K 5, s 8 %, take 8 %, same regime rule): BTC +21.1 % (max drawdown -3.0 %, buy and hold -33.0 %), ETH +14.1 % (-11.4 %, -44.8 %), XRP +46.7 % (-17.2 %, +42.2 %), SOL +18.1 % (-14.0 %, -66.4 %).
* Limits: the regime exit is the strategy; 324 combinations were tried and the best are in-sample (the neighbours are positive: 33 of 36 in the family); today's liquid coins with the full history (survivorship); the regime exit sells at the open after the BTC close below the 50-day average (a gap below that price is paid); the unrealised loss of a coin can reach -50..-68 % before the exit fires (worst coin drawdown), the portfolio drawdown -9 to -26 %; first eighth +22.7 % (bull run) means the result depends on at least one bull stretch; no income while BTC < 50-day (about half of the days).

## 18. Candidate 3 + candidate 1 alternated by BTC above / below its 50-day average, month by month in won (owner 2026-12-06; `capcombo.py`)
Seed 2,000,000 won per sleeve; candidate 3 (Upbit hourly prices) is marked to market at every month end, candidate 1 (Binance perpetual prices + realised funding) is booked in the month of the entry. 2025-01 .. 2026-11.
| month | candidate 3 | candidate 1 trades | candidate 1 | together |
|---|---|---|---|---|
| 2025-01 | +21,234 won | 2 | +86,463 won | +107,697 won |
| 2025-02 | -163,477 won | 7 | +213,923 won | +50,447 won |
| 2025-03 | 0 won | 6 | +413,731 won | +413,731 won |
| 2025-04 | +42,937 won | 1 | -159,215 won | -116,278 won |
| 2025-05 | +15,626 won | 0 | 0 won | +15,626 won |
| 2025-06 | -35,024 won | 0 | 0 won | -35,024 won |
| 2025-07 | +74,494 won | 0 | 0 won | +74,494 won |
| 2025-08 | +115,173 won | 0 | 0 won | +115,173 won |
| 2025-09 | -28,679 won | 3 | -34,794 won | -63,473 won |
| 2025-10 | -81,093 won | 0 | 0 won | -81,093 won |
| 2025-11 | 0 won | 8 | +263,191 won | +263,191 won |
| 2025-12 | 0 won | 7 | -93,390 won | -93,390 won |
| **2025** | -38,809 won | | +689,909 won | **+651,101 won** |
| 2026-01 | -22,886 won | 1 | +339 won | -22,547 won |
| 2026-02 | 0 won | 5 | +86,919 won | +86,919 won |
| 2026-03 | -13,137 won | 5 | +110,657 won | +97,520 won |
| 2026-04 | +11,143 won | 1 | -117,607 won | -106,464 won |
| 2026-05 | +7,669 won | 1 | -42,088 won | -34,419 won |
| 2026-06 | 0 won | 9 | +125,521 won | +125,521 won |
| 2026-07 | -16,883 won | 6 | -14,752 won | -31,635 won |
| 2026-08 | +52,064 won | 0 | 0 won | +52,064 won |
| 2026-09 | +317,047 won | 0 | 0 won | +317,047 won |
| 2026-10 | -51,391 won | 0 | 0 won | -51,391 won |
| 2026-11 | 0 won | 4 | +444,402 won | +444,402 won |
| **2026** | +283,625 won | | +593,392 won | **+877,017 won** |
| **total** | +244,816 won | | +1,283,301 won | **+1,528,118 won** |
Both sleeves hold positions at the same time in 351 of 16,848 hours (2.1 %); the largest amount invested at once was 2,000,000 won (100 % of the seed). The result of candidate 3 in this window (+244,816 won) is lower than its +35.6 % over the full period because the strongest stretch (2024-11 .. 2025-01) lies before candidate 1's data start.

## 19. Why candidate 3 loses in 2025 (owner question 2026-12-06; instrumented `capgrid.py` run, seed 2,000,000 won, 25 coins, 5 tranches, 8 % spacing, +8 % take)
2025 total -38,809 won = months with a gain (Jan +21,234, Apr +42,937, May +15,626, Jul +74,494, Aug +115,173 = +269,464 won) minus months with a loss (Feb -163,477, Jun -35,024, Sep -28,679, Oct -81,093 = -308,273 won); Mar, Nov, Dec: BTC below its 50-day average, 0 trades.
Cause (per month: cycles started / take-profit sells (gain) / forced exits when BTC closed below its 50-day average (loss)): Feb 61 / 14 (+31,845 won) / 75 (-250,306 won), BTC -20.5 % in the month; Jun 254 / 29 (+35,713 won) / 250 (-205,415 won), BTC -1.5 % (it swung around the line, cycles start above it and are sold below it again and again); Sep 117 / 17 (+22,190 won) / 75 (-47,472 won); Oct 137 / 37 (+55,523 won) / 125 (-140,013 won). In the good months the take-profit gains were larger (Jul +148,971 won vs -3,668 won, Aug +94,962 won vs -50,598 won).
Fix attempts on 2 years (same settings): a buffer around the line (start only 1 / 2 / 3 / 5 % above, sell only when 1 / 2 / 3 / 5 % below): 2-year result +386,541 / +349,805 / +159,578 / +26,621 won vs +712,053 won without a buffer, 2025 -287,875 / -291,831 / -401,879 / -497,413 won vs -40,661 won (worse: the later exit pays a bigger drop); waiting 1 / 3 / 7 / 14 / 30 days after a forced exit before a new start: 2-year +712,053 / +614,126 / +583,155 / +629,796 / +769,159 won, 2025 -40,661 / -89,199 / -167,767 / -163,426 / -25,206 won (not monotone, no robust fix). Both are recorded as tried; candidate 3 keeps the plain 50-day rule. (The -40,661 won of the 2025 line here differs from -38,809 won of §18 by the one-day boundary of the calendar year.)

## 20. Candidate 3 with a "no new start while BTC chops around its 50-day average" rule (owner 2026-12-06; `capchop.py`, seed 2,000,000 won)
Rule: a new anchor may start only if BTC (KRW, hourly closes) crossed its 50-day average fewer than K times (up or down) in the last L days; everything else as candidate 3.
| rule | 2 years | 2025 | 2026 (to November) | start-enabled transitions | max portfolio loss |
|---|---|---|---|---|---|
| none (current) | +712,053 won | -40,661 won | +283,625 won | 130 | -14.1 % |
| L 3 days, K 2 | +574,933 won | -156,148 won | +269,262 won | 25 | -16.4 % |
| L 7 days, K 2 (the rule the owner agreed to test) | +600,473 won | -157,457 won | +296,111 won | 15 | -16.0 % |
| L 7 days, K 3 | +510,624 won | -225,249 won | +274,054 won | 26 | -18.8 % |
| L 14 days, K 2 | +701,660 won | -87,935 won | +327,776 won | 11 | -14.4 % |
| L 14 days, K 3 | +645,278 won | -129,818 won | +313,277 won | 19 | -15.4 % |
| L 14 days, K 4 | +641,123 won | -132,013 won | +311,317 won | 23 | -15.0 % |
| L 30 days, K 3 | +713,966 won | +68,938 won | +183,210 won | 13 | -9.5 % |
| L 30 days, K 5 | +703,478 won | +58,922 won | +182,737 won | 21 | -9.5 % |
Verdict: the 7-day rule does NOT help (2025 worsens to -157,457 won). Only the 30-day variants turn 2025 positive with an unchanged 2-year total and a smaller maximum loss, but 2026 profit falls (+183,210 won vs +283,625 won). One of nine variants tried on one 2-year window, two crossing years only: SELECTION CAUTION, not adopted; candidate 3 stays unchanged and dormant.

## 21. Few-trade long search (owner 2026-12-06: 'few trades but certain profit like Candidate 1; Candidate 3 trades too much'; `capfew.py`, seed 2,000,000 won, 500,000 won per entry)
R23 announced first: candidates 1 / 2 (short), candidate 3 (long ladder, 2,861 entry fills in 23 months) and the dormant long config A. Search: RSI(2) threshold 5/10/15/20, coin trend none/MA50/MA150, BTC regime none / > 50-day / > 200-day / 50-day > 200-day, market sell-off breadth 0/3/6/10 coins, resting limit 1-4 % below the close (0.4 % through), exit close > MA5 / MA10, capital-limited book (<= 2 entries a day, <= 4 open, 25 % per entry). 371 combinations robust (>= 50 signals, all thirds positive).
Closest to the owner's wish: RSI(2) < 20, BTC > 200-day, >= 6 coins down >= 5 %, limit 2 % below, exit close > MA5: 616 signals, win 70 %, mean +2.20 %, 82 entry fills in 2 years, +1,028,157 won; 2025 +718,456 won (only 1 losing month, 2025-04 -44,131 won), 2026 +309,701 won but entries only 2026-08..10 (dormant 2026-01..07 while BTC < 200-day). Highest profit without breadth (RSI(2) < 5, BTC > 50-day, limit 4 %, exit MA10): 93 entries, +1,502,136 won over 2 years but win 58 %, 2025-02 -148,431 won, 2026-10 -272,754 won: not 'certain'. With coin > MA50 and BTC > 50-day (breadth 6, limit 3 %): 76 entries, +456,361 won, 2026 only +71,167 won.
SELECTION CAUTION: best of 371 robust out of about 1,700 tried on one 2-year window; not built, not named a candidate.

## 22. Swapping book: few-trade long while BTC > 50-day, candidate 1 short while BTC < 50-day (owner 2026-12-06; `capswap.py`, seed 2,000,000 won, 500,000 won per entry)
Long sleeve search restricted to BTC > 50-day: 95 robust configs, 87 with <= 100 entries. Two chosen: A = RSI(2) < 5, no breadth, limit 4 % below, exit close > MA10: 93 entry fills, +1,144,792 won (2025 +608,229 won, 2026 +536,564 won), 6 losing months. B = RSI(2) < 20, coin above MA150, >= 6 coins down >= 5 %, limit 1 % below, exit close > MA5: 57 entry fills, +677,746 won (2025 +304,013 won, 2026 +373,732 won), 3 losing months. Candidate 1 short sleeve 66 entry fills +1,283,301 won (2025 +689,909 won, 2026 +593,392 won). Swapped totals: A + candidate 1 +2,428,094 won (2025 +1,298,138 won, 2026 +1,129,955 won; maximum amount invested at once 2,500,000 won = 125 % of the seed, 16 days both sleeves hold); B + candidate 1 +1,961,047 won (2025 +993,923 won, 2026 +967,124 won; maximum 2,000,000 won, 2 days both hold). Losing months of the combination: A 7 of 23 (2025-04 -159,215 won, 09, 10, 12; 2026-03, 05, 10 -272,754 won), B 6 of 23 (2025-04, 06, 12; 2026-04 -170,162 won, 05, 07). Positions are not force-closed when the regime flips.
SELECTION CAUTION: best of 87 robust long configs on one 2-year window; not built.

## 23. Is the long sleeve of the swapping book chance? + force-closing open longs at the regime flip (owner 2026-12-06; `capproof.py`, seed 2,000,000 won)
Fast engine reproduces `capswap.py` exactly (A 93 entries +1,502,136 won on the whole sample incl. 2024-09..12, B 57 entries +677,746 won).
**Shuffle test with the search included** (400 worlds; every day's bar of all coins and BTC moved to a random date, same permutation for all coins; the same 384-config search and robustness filter on each world): real best +1,502,136 won (87 robust configs). Shuffled worlds: best profit mean +417,333 won, median +230,329 won, 95th percentile +1,378,821 won, 99th +1,862,583 won; 15 of 400 (3.75 %) reach +1,502,136 won or more; 17 of 400 (4.25 %) have 87 or more robust configs; 159 of 400 have none. Config A alone reached it in 0 of 400 (robust in 5), config B alone reached +677,746 won in 4 of 400 (robust in 12). Day-clustered mean per signal day: A +2.54 % (t 1.69, bootstrap 95 % range -0.30 .. +5.49 %, 77 days), B +1.68 % (t 1.81, range -0.06 .. +3.47 %, 33 days).
**Hold-out**: choose on 2024-09..2025-10 (113 robust configs, <= 60 entries), judge on 2025-11..2026-12: 27 of 113 earned money, median -126,587 won; best three of the training part: -245,873 won, -438,273 won, +71,167 won. Reversed (choose on 2025-11.., judge on the earlier part): 10 of 10 configs positive, median +249,107 won (only 10 robust in training).
Verdict: p about 0.04 for 'the best of this search is as good as noise' (borderline, before counting the many other searches of this research line), t about 1.7-1.8 (< 2), forward hold-out FAILED for most configs: NOT PROVEN, and not proven to be chance either.
**Flush rule** (open longs closed at the next open after BTC closes below its 50-day average): B long +677,746 -> +524,139 won, with candidate 1 +1,961,047 -> +1,807,441 won, losing months 6 -> 8 of 23; A long +1,144,792 -> +508,980 won, with candidate 1 +2,428,094 -> +1,792,281 won, losing months 7 -> 8. Worse in both: not adopted.

## 24. Decision on 'swapping' (= candidate 1 short while BTC < 50-day, candidate 3 long while BTC > 50-day; owner 2026-12-06: 'judge conservatively: adopt or not'; `capproof1.py`)
**Chance test of candidate 1's search** (400 shuffled worlds, same 324-config search incl. funding, same permutation for all coins, funding left at its true dates): real 110 robust configs, best smallest-third mean +3.86 %, best capital-limited profit +1,826,734 won. Shuffled worlds: robust count median 2, 95th percentile 98, >= 110 in 4.0 %, none at all in 44 %; best smallest-third mean median +0.20 %, 95th percentile +2.56 %, >= +3.86 % in 0.5 % (2 of 400); best profit median +286,785 won, 95th percentile +1,804,062 won, >= +1,826,734 won in 4.5 %.
**Hold-out of candidate 1's search**: train until 2025-10 -> test from 2025-11: 7 robust configs in training, 5 profitable in test, median +187,368 won, best three +375,466 / +413,955 / +187,368 won; candidate 1's own config: training +3.58 % (+763,193 won) -> test +5.13 % (30 entries, +520,108 won). Reversed (train from 2025-11, test before): 123 robust, 50 (41 %) profitable, median -76,050 won.
**Swapping book** (§18): +1,528,118 won in 23 months = candidate 1 +1,283,301 won (84 %) + candidate 3 +244,816 won (16 %); 10 of 23 months negative, worst month -116,278 won (2025-04); candidate 3 alone -40,661 won in 2025, 2,861 entry fills, no chance test, chop filters not robust (§20). Candidate 3's leg was replaced in later searches by few-entry longs (§21-23: not proven, hold-out failed).
**Decision (conservative): swapping is NOT adopted as an official strategy.** Candidate 1 stays the only piece with evidence (chance test p 0.5-4.5 %, forward hold-out positive for its own config) but it is still one in-sample search of 44 signal days, Binance perpetuals as the Bybit proxy, no stop (worst trade -37.9 % = -189,500 won per 500,000 won), 6 of 15 trading months negative. Candidate 3 has no evidence strong enough. Path: candidate 1 as a forward shadow record first; adoption only if the forward record shows >= 20 entry fills, positive mean after funding and costs, no single trade worse than -25 %.

## 25. Candidate 4 (long while BTC > 50-day, few fills), more chance tests of candidate 1, candidates 1 + 4 together (owner 2026-12-06; `capcand4.py`, `capextra.py`; seed 2,000,000 won, 500,000 won per entry)
R23 announced first: candidate 1 / 2 (short), candidate 3 (long ladder, dormant), swapping (candidate 1 + 3, not adopted), config A and the unnamed few-entry longs.
**Candidate 4 (selection rule fixed before looking: of the 384 long configs with BTC > 50-day, robust = >= 50 signals and three thirds positive, take the largest smallest-third mean):** RSI(2) < 20 AND coin close above its 150-day average AND >= 6 coins down >= 5 % that day AND BTC close above its 50-day average (signal at the daily close, UTC day = 09:00 KST); resting buy limit 4 % below the signal close (filled only if the next day's low trades through it by 0.4 %); exit when the close is above the 5-day average (sold at the next open) or after 10 days; no stop; <= 2 entries a day, <= 4 open, 25 % of the seed each, 1x. Record (2024-09 .. 2026-12-04): 104 signals on 19 days, win 84 %, mean +4.10 % net of cost, thirds +5.29 / +4.20 / +3.12 %, 30 entry fills, +312,591 won (2025 +175,992 won, 2026 +136,599 won).
**Chance tests candidate 4:** search with shuffle (400 worlds): its statistic (best smallest-third mean +3.12 %) reached in 9.5 %; robust-config count (87) reached in 3.0 %. Fixed rule on shuffled worlds (no search, 400): mean >= +4.10 % with >= 50 signals in 1.25 %, profit >= +312,591 won in 10.25 %. Day-clustered: 19 signal days, +2.12 % per day, t 1.34, bootstrap 95 % range -1.15 .. +4.81 %. Split in time: before 2025-11 55 signals mean +5.65 % win 95 % +175,992 won (13 entries); from 2025-11 49 signals mean +2.35 % win 71 % +136,599 won (17 entries). Choosing by training part (until 2025-10): 120 robust, only 21 (18 %) profitable afterwards, median test mean -0.34 %. => WEAK evidence.
**Candidate 1 extra tests:** fixed rule on 400 shuffled worlds (no search): mean >= +4.00 % with >= 80 signals in 0.5 % (2 of 400), profit >= +1,283,301 won in 1.5 %. Block-shuffled worlds (7-day blocks, 200, whole search): smallest-third mean >= +3.86 % in 0 of 200, robust count >= 110 in 4.0 %, best profit >= +1,826,734 won in 6.5 %. Earlier (§24, 400 worlds with search): 0.5 % / 4.5 % / 4.0 %. Day-clustered: 44 signal days, +3.31 % per day, t 1.90, bootstrap 95 % range -0.13 .. +6.59 %; hold-out of its own config +763,193 -> +520,108 won. => chance unlikely (0.5 - 1.5 % on the rule-specific tests), not proven.
**Candidates 1 + 4 together** (long while BTC > 50-day, short while BTC < 50-day; no positions held in both sleeves on any of 699 days, peak 2,000,000 won = 100 % of the seed): 23 months +1,595,892 won (2025 +865,901 won, 2026 to November +729,991 won) = candidate 1 +1,283,301 won (66 entry fills) + candidate 4 +312,591 won (30 entry fills); 96 entry fills in total; 8 of 23 months negative (2025-04 -159,215, 2025-06 -60,856, 2025-09 -34,794, 2025-12 -93,390, 2026-04 -140,367, 2026-05 -37,255, 2026-07 -14,752, 2026-08 -4,508 won); worst month -159,215 won. Swapping (candidate 1 + 3) for comparison: +1,528,118 won with 2,861 + 66 entry fills, 10 of 23 months negative.

## 26. Slot limit check (owner 2026-12-06: 'while holding, other coins cannot be entered - is that in the profit?'; `capslots.py`)
Yes: `capnew2.book()` skips an entry when 4 positions are open or 2 entries were already taken that day, and all profits of candidates 1 / 4 / 1 + 4 are after this skipping. Candidate 4: 104 signals, 30 entered, 74 skipped (71 %); every signal enterable would give +2,131,207 won, the book +312,591 won; taken trades +2.08 % each, skipped +4.92 % each (the book takes candidates in the arbitrary list order of the coins). Random order inside a day (500 draws): median +380,084 won, 5 % +252,588 won, 95 % +513,849 won. Candidate 1: 110 signals, 66 entered, 44 skipped (40 %); every signal enterable +2,201,001 won, book +1,283,301 won; taken +3.89 %, skipped +4.17 %; random order median +1,307,225 won, 5 % +1,151,913 won, 95 % +1,562,902 won. The choice among same-day candidates is not a skill in these numbers; a priority rule fixed in advance (not tuned on this window) is untested.

## 27. The two sleeves of candidates 1 + 4 used two different BTC 50-day lines (owner 2026-12-06: 'some months BTC is above the 50-day line and also goes below it - does the table make sense?'; `capregime.py`)
Finding: the long sleeve (candidate 4, and candidate 3 before it) used the Upbit KRW BTC 50-day line, the short sleeve (candidate 1) the Binance BTCUSDT 50-day line. Over 746 days both lines allowed both sleeves on 41 days and neither sleeve on 49 days (90 days = 12 % of the days where 'swapping' was not one switch); worst months: 2026-08 Upbit above 13 days / below 18 days but Binance below only 4 days (14 days neither), 2025-06 Upbit below 13 days vs Binance below 3 days (10 neither), 2026-07 9 neither, 2025-10 13 both. A month can legitimately contain both regimes (above for some days, below for others); that is not the error.
One line for both sleeves (rules unchanged, not re-searched; seed 2,000,000 won, 500,000 won per entry; 23 months): Upbit KRW BTC for both: candidate 4 +312,591 won (30 entry fills) + candidate 1 +1,382,358 won (73 entry fills) = +1,694,949 won (2025 +738,621 won, 2026 +956,328 won), 7 of 23 months negative, sleeves held together on 1 day, peak 2,000,000 won; Binance BTCUSDT for both: candidate 4 +185,913 won (31 fills) + candidate 1 +1,283,301 won (66 fills) = +1,469,215 won (2025 +783,262 won, 2026 +685,952 won), 8 of 23 months negative, 0 days together. Earlier mixed-line result +1,595,892 won (§25).

## 28. Candidates 1 + 4, one BTC line, compounding, 2 positions at once, each entry = 1/2 of the equity (owner 2026-12-06; `capcompound.py`)
Account of 2,000,000 won from 2025-01-01 to 2026-11; every entry takes 1/2 of the current realised equity (capped by the free cash); at most 2 positions open at once (long and short together), at most 2 entries a day; profit = size x net return (shorts incl. funding and costs); profits booked at the exit day, monthly table by exit month; same-day candidates in fixed coin-list order.
**Upbit KRW BTC 50-day line for both:** 245 signals, 79 entered (25 long, 54 short), 166 skipped; final 5,032,043 won (+151.6 %); month-end maximum fall 20.2 %; 7 of 23 months negative; worst month 2026-01 -534,651 won; 2025-04 -530,022 won; 2026-11 alone +1,673,749 won (without it the final would be 3,358,294 won, +67.9 %); 500 random same-day orders: median 4,495,456 won, 5 % 3,450,327 won, 95 % 6,218,191 won.
**Binance BTCUSDT 50-day line for both:** 218 signals, 74 entered (24 long, 50 short); final 4,007,336 won (+100.4 %); maximum fall 32.1 %; 9 of 23 months negative; worst month 2026-01 -617,562 won; random orders median 3,946,127 won, 5 % 3,251,112 won, 95 % 5,222,995 won.
Caveat: one-third of the final of the Upbit run comes from one month (2026-11, four shorts at half of a 3.3 million won equity); the worst single short trade of candidate 1 was -37.9 %, i.e. about -19 % of the equity at half-size; compounding magnifies the dependence on the last month; same selection caution as before.

## 29. Size and short-stop comparison of the compounded 2-slot account (owner 2026-12-06 'yes'; `capcompound.py scen`; Upbit KRW BTC line, seed 2,000,000 won, 2 positions at once)
| short stop / size per entry | final | return | month-end max fall | losing months | worst month | entries | median of 300 random same-day orders |
| none / 1/2 | 5,032,043 won | +151.6 % | 20.2 % | 7 | -534,651 won | 79 | 4,536,807 won |
| none / 1/3 | 3,853,462 won | +92.7 % | 13.5 % | 7 | -316,723 won | 79 | 3,595,983 won |
| none / 1/4 | 3,317,609 won | +65.9 % | 10.2 % | 7 | -224,406 won | 79 | 3,150,060 won |
| 15 % / 1/2 | 3,658,432 won | +82.9 % | 19.2 % | 7 | -475,042 won | 83 | 3,205,803 won |
| 15 % / 1/3 | 3,089,637 won | +54.5 % | 13.0 % | 7 | -292,271 won | 83 | 2,815,765 won |
| 15 % / 1/4 | 2,799,715 won | +40.0 % | 9.8 % | 6 | -210,049 won | 83 | 2,610,050 won |
| 10 % / 1/2 | 2,877,647 won | +43.9 % | 23.0 % | 9 | -499,127 won | 87 | 2,752,242 won |
| 10 % / 1/3 | 2,620,197 won | +31.0 % | 15.2 % | 9 | -314,028 won | 87 | 2,546,978 won |
| 10 % / 1/4 | 2,471,499 won | +23.6 % | 11.4 % | 9 | -228,279 won | 87 | 2,419,299 won |
Reading: the size per entry scales profit and fall almost in proportion (return / fall 7.5 / 6.9 / 6.5 for 1/2 / 1/3 / 1/4 without stop); a 15 % or 10 % stop costs a lot of profit and does not shrink the month-end fall (the bad months are several ordinary losses, not one tail trade); stops are judged on daily highs (gaps not modelled); the sample contains no month with a squeeze beyond the -37.9 % worst trade, so a stop is insurance against an event not in the data.

## 30. Candidates 1 + 4, half of each month's profit added to the next month's seed (owner 2026-12-06; `capwithdraw.py`; Upbit KRW BTC line, 2 positions at once, each entry 1/2 of the account at the start of the month, seed 2,000,000 won)
At every month end the month's realised profit P: if P > 0, 50 % of P stays in the account and 50 % is set aside; if P < 0 the loss stays in the account. Result: account 2,475,893 won + set aside 1,604,463 won = 4,080,356 won (+104.0 %), 79 entry fills, 7 of 23 months negative, month-end maximum fall of the total 17.0 %; see the random-order range below.
Comparison (same trades, month-start sizing): all profit reinvested 4,889,610 won; 50 % reinvested 4,080,356 won; none reinvested (all profit set aside) 3,544,358 won (account 1,160,676 won + set aside 2,383,682 won: losing months are paid from the account, so the account shrinks). Random orders of 300 draws, 50 % rule: median 3,673,340 won, 5 % 3,045,934 won, 95 % 4,571,625 won. Month detail: 2026-11 +900,254 won (half set aside 450,127 won).
