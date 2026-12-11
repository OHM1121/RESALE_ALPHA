# Scenario study (owner 2026-12-11): what happens after a coin MA / MarketTrend entry (3 years, Upbit 5-minute candles)
Data: Upbit KRW top-30 coins by 24 h value (today's ranking), 5-minute candles 2023-12..2026-12 (4.35 M candles; only BTC, ETH, XRP, SOL, NEAR, XLM, ALGO have the full 3 years, ONDO / AHT / ZETA 2.2-2.5 years, the rest 2 days..1.2 years = listing date; delisted coins are missing).
Entries: the app's own policy functions replayed (`scenario_entries.py`): coin MA REVERSAL_UP and MarketTrend (RSI20<=30 watch + closed bar above Bollinger(20,1.5) middle, slope (-15,+20)), 30m / 60m / day: 14,129 entries (MA 10,590, MT 3,539).
Baseline exit B0 (simplified, UNVERIFIED vs the engine): 30 % at the first target, 35 % at the second, trailing rest, -15 % hard stop, lookback-low-close stop (50 bars MA / 200-90-90 MT), hold 80-360 h, fee 0.05 % per side, slippage 0.1 % on market-type exits. NOT replayed: score gates, listing-age, ATR/regime blocks, slots/cash, 15-second limit fill.
Learning: first 2 years (7,938 entries); test: last year 2025-12-11..2026-12-11 (6,060 entries), never used while learning.
## 1) Scenario types of the 72 hours after the entry (train / test share of entries; baseline mean result)
| Type | train | test | baseline mean (test) |
|---|---|---|---|
| S1 +3 % reached with almost no dip (> -1.5 %) | 1,301 (16 %) | 680 (11 %) | +3.08 % |
| S2 dip (-1.5 % or more) then +3 % reached | 2,495 (31 %) | 1,830 (30 %) | +1.60 % |
| S3 sideways (-3 %..+3 %, target not reached) | 1,689 (21 %) | 1,312 (22 %) | -1.49 % |
| S4 slow fall (-3 %..-8 %) | 477 (6 %) | 464 (8 %) | -3.74 % |
| S5 deep fall (<= -8 %) and back at the entry within 72 h | 413 (5 %) | 306 (5 %) | -3.37 % |
| S5 deep fall (<= -8 %) and NOT back | 1,563 (20 %) | 1,468 (24 %) | -3.27 % |
The owner's example holds: after a fall of 8 % or more the price returned to the entry price within 72 h in only 17 % (test) / 21 % (train) of the cases.
## 2) Learned exit rule (checkpoint hour, return so far, deepest drawdown so far; stage 0 only): 11 exit states (n >= 30 each, expected continuation worse than selling now by > 0.5 %)
6 h: -6..-3 % (dd -5..-3 %); 12 h: -3..0 % with dd -5..-3 %; 24 h: -3..-1 % with dd -8..-3 %, and +1..+3 % with dd -5..-3 %; 48 h: <= -3 %, or 0..1 % with dd -5..-3 %; 2 h: +1..+3 % with dd -3..-1.5 %.
Test (never seen): 871 of 6,060 entries changed; avoided loss 3,906,253 won, given-up profit 2,939,598 won, net +966,654 won on 200,000 won per entry; mean per entry -0.742 % -> -0.662 % (+0.08 %p). Halves +494,597 / +472,057 won; without the best 1 / 2 changed entries +934,144 / +907,344 won; day-block bootstrap 95 % +261,293 .. +1,685,439 won; 272 independent days with a change. Train net +888,845 won.
By group (test, mean per entry baseline -> rule): MA 30m -0.51 -> -0.46 %, MA 60m -1.05 -> -0.94 %, MT 30m -0.76 -> -0.69 %, MT 60m -1.18 -> -1.00 %, MA day (n 83) -0.56 -> -0.34 %, MT day (n 11) -0.20 -> -0.35 % (n too small).
## 3) Reading
* The scenario pattern is stable between train and test and the learned exit rule passes the four conditions, but the gain is small (+0.08 %p per entry) and the replayed baseline itself is NEGATIVE on this universe (-0.74 % per entry, win rate about 50 %) because no entry filter of the app is replayed. The rule trims a negative-expectancy exposure; it does not make the strategy profitable.
* Limits: 30 coins by today's ranking (survivorship), 5-minute resolution (stop / target order inside a bar assumed worst case), simplified exits, one market regime sequence.
* Not adopted. Planned stage 1 (record only): write the scenario type and the matched state at each checkpoint for every live entry, compare with the realised path; stage 2 (PAPER action) only after the owner approves the conflict with F6 / the 80 h hold / the -15 % stop.
Reproduce: `upbit_fetch.py`, `scenario_entries.py`, `scenario_study.py` (tools/artitrade/analysis).
