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
## 4) Step 3 (owner: also in profit - take profit earlier / hold longer) - `scenario_study2.py`, same data, split and baseline
Actions learned on the first 2 years and tested on the last year (6,060 entries, baseline mean -0.742 %): A = exit before the first target (9 states), B = PROFIT PROTECTION after the first target (sell the rest at 1 / 3 / 6 / 12 / 24 h after it when the learned continuation is worse), C = HOLD LONGER (at the first target do not sell the 30 %: runner with a trailing stop from the peak, trail 3-6 %).
| Action | changed | net on 200,000 won units | halves | without best 1 / 2 | bootstrap 95 % |
|---|---|---|---|---|---|
| A exit early | 562 | +741,043 | +349,579 / +391,464 | +708,532 / +682,179 | +243,629 .. +1,257,515 |
| B profit protection | 19 | +2,603 | -9,022 / +11,625 | -415 / -3,196 | -28,198 .. +30,242 (nothing learnable) |
| C hold longer | 536 | +631,265 | +275,811 / +355,454 | +483,757 / +418,403 | +209,139 .. +1,125,058 |
| A + C + B | 996 | +1,368,639 | +588,205 / +780,433 | +1,221,131 / +1,155,777 | +696,796 .. +2,070,592 |
Mean per entry -0.742 % -> -0.629 % with all three. Train: A +846,564, C +787,489, ABC +1,565,004 won.
C states (hours to reach the first target | deepest dip before it | momentum in the last hour): hold longer when the price SURGED into the target (last-hour gain > 2 %): reached within 1 h with almost no dip (+0.35 %p versus the baseline sale), 1-3 h (+0.37), > 12 h after a dip of -5..-3 % (+0.96) or <= -5 % (+0.71) or no dip (+0.51). Sell as planned when the momentum was weak (e.g. > 12 h, dip -5..-3 %, momentum 0.3-1 %: -0.92 %p).
B: only one state passed (n = 39, -0.36 %p): selling earlier after the first target has no learnable edge beyond the baseline trailing stop.
Reading: the 'hold longer after a surge into the first target' signal is stable across halves, survives removing the best 1 / 2 entries and the day-block bootstrap; the early-profit-taking idea found no edge. Same limits as section 3 (simplified baseline, 30 coins, 5 m, no entry filters). Not adopted; owner approval and a record-only stage 1 first.
## 5) Per-scenario countermeasures and recognition (`scenario_playbook.py`, test = last year, 6,060 entries, 200,000 won units)
| Scenario | share | baseline | A early exit (changed / net) | C hold longer (changed / net) | countermeasure |
|---|---|---|---|---|---|
| S1 +3 % with almost no dip | 11.2 % | +3.08 % | 0 / 0 | 82 / +308,171 | never cut; at the first target with a last-hour surge > 2 % hold the runner |
| S2 dip then +3 % | 30.2 % | +1.60 % | 169 / **-941,402** | 278 / +283,814 | a dip alone is NOT a sell signal (the early exit loses here); hold longer after the surge into the target |
| S3 sideways | 21.7 % | -1.49 % | 103 / +81,394 | 18 / -9,173 | small gain from the exit states; otherwise nothing found |
| S4 slow fall -3..-8 % | 7.7 % | -3.74 % | 80 / +457,779 | 5 / +26,159 | early exit |
| S5 return to the entry within 72 h | 5.0 % | -3.37 % | 35 / +142,291 | 34 / +67,336 | do not wait for the return: only 17-21 % of deep falls come back |
| S5 no return | 24.2 % | -3.27 % | 175 / **+1,000,982** | 119 / -45,042 | early exit (largest gain) |
A earned +1,682,446 won in S3-S5 and lost -941,402 won in S2 (false alarms): net +741,043 won.
Recognition (learned on train, accuracy on test; always guessing the most common scenario = 30.2 %): 2 h 35.6 %, 6 h 42.1 %, 12 h 48.3 %, 24 h 55.9 %, 48 h 67.8 %. Early recognition is weak: a scenario is reliable only late (24 h: return > 3 % with a shallow dip -> S1 80 %; 48 h: return <= -6 % and dd <= -8 % -> S5 no return 92 %; return > 3 % with dd -3..-1.5 % -> S2 98 %). At 2-12 h the dip states split between S2 and S5 (e.g. 2 h, return -3..-1 %, dd -3..-1.5 %: S2 40 %, S5 no return 33 %).
Reading: the value comes from the learned state tables (A, C), not from naming the scenario early; matching a scenario at entry is not possible with these features.

## 6. Causal last-year replay at 1-minute resolution (2026-12-11)
`scenario_year.py ... upbit1m 1`: tables learned only from entries before 2025-12-11, 6,006 entries x 200,000원 (1-minute bars for the exit path). Result in `scenario_year_1m_20261211.json`; compare `scenario_year_5m_20261211.json`. UNVERIFIED, entry filters / slots not replayed.
