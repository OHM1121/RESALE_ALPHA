# "Extremely cheap" (owner 2026-12-11): five participant-style criteria on 3 years of daily bars - `cheap_study.py`
Criteria at the close of day t, from the past only: c1 >= 95 % of the last 90 days' volume traded above today's close (trapped holders); c2 close <= 65 % of the 365-day volume-weighted average price; c3 close <= 0.70 x the 200-day mean; c4 today's 2 % price bin is in the top 20 % by volume of the last 750 days (old trading zone); c5 volume >= 2.5x the previous 20 days and daily RSI(14) <= 30 (capitulation).
Data: Upbit daily candles, the 12 of the top-30 coins with >= 800 days of history, last 3 years (10,410 coin-days; the latest 30 days are not evaluable because the forward window is missing, so the 12-05 event itself is not in the table).
| Rule | days | independent episodes | 3-day return / up | 7-day | 14-day | 30-day | further fall in 30 d |
|---|---|---|---|---|---|---|---|
| all days | 10,410 | - | +0.05 % / 44.7 % | +0.15 % | +0.35 % | +1.30 % | -15.7 % |
| 30-day drop >= 40 % (naive) | 247 | - | +1.43 % / 52.2 % | -0.49 % | -3.89 % | -4.18 % | -18.7 % |
| >= 3 of 5 | 933 | 67 | +0.01 % / 48.9 % | -0.29 % | -0.21 % | +0.80 % | -14.3 % |
| >= 4 of 5 | 49 | 33 | +3.16 % / 65.3 % (episodes +3.85 % / 69.7 %) | -0.70 % (+0.16 %) | +1.15 % (+0.68 %) | +2.14 % (+0.79 %) | -13.1 % |
| 5 of 5 | 0 | 0 | - | - | - | - | - |
Single criteria: none stands out (c1 trapped holders 30-day -0.94 %, c5 capitulation 3-day +0.72 % then 7-day -1.15 % / 14-day -1.67 %).
Reading: when most criteria hold together the crowd buys together and the market bounces for 1-3 days (up in 65-70 % of the cases against 45 %), but it is no durable bottom: after 7-30 days the result is back to the baseline and the price still falls a further 13 % on average within 30 days. One criterion alone or the plain "fell 40 %" rule has no edge (the latter keeps falling: 14-day -3.9 %).
Limits: 12 coins, 33 independent episodes that are not independent across coins (market-wide days), no significance test beyond counts, BTC reached 4 of 5 on one evaluable day (2026-02-05: +13.0 % after 1 day, +12.6 % after 3 days). Not an entry rule; it describes the synchronised-buying bounce seen on 12-05.

## 2. Which dates in the last year met the criteria (2026-12-11)
Script `tools/artitrade/analysis/cheap_dates.py`, result `cheap_dates_20261211.json` (12 coins with >= 800 daily bars).
- BTC met >= 4 of 5 criteria on only three days: 2026-02-05 (92,920,000원), 2026-12-04 (62,886,000원), 2026-12-05 (59,357,000원).
- Most coins at once (>= 4 criteria): 2026-02-05 (7 of 12), 2026-12-04 and 2026-12-05 (4 of 12 each), 2026-01-31 (3 of 12), 2026-06-05 (3 of 12).
- 2025-12-16 .. 12-24: 7 of 12 coins met >= 3 criteria for many days while BTC met 0 (alt-coin-only cheapness).
- Follow-up of BTC: 2026-02-05 +13.0 % (1 d), +4.7 % (7 d), +7.0 % (30 d); 2026-01-31 -12.8 % (7 d), -14.5 % (30 d); 2026-02-04 -13.9 % (1 d).
UNVERIFIED: daily bars, 12 coins, survivorship bias.

## 3. As a strategy, 3 years of daily bars (2026-12-11)
`tools/artitrade/analysis/cheap_strategy.py`, result `cheap_strategy_20261211.json`. Buy at the close when >= K of 5 criteria hold; from the first target +T1 track the peak; sell all when price falls X % from the peak; stop none or -15 %; 200,000원 per trade; fee 0.05 %/side, slippage 0.1 % on market-type exits; 12 coins; one position per coin.
- K >= 3: negative in all 32 combinations (-49,265원 .. -469,268원). Buying every day with the same exit: -181,029원 .. -2,168,181원.
- K >= 4 (33-45 trades): positive in all 32 combinations, +40,983원 .. +318,056원 (best T1 8 % / X 5 %: +318,056원, win 81.6 %, minus top 2 trades +223,653원, worst trade -33.2 %). With a -15 % stop: +60,594원 .. +198,455원, 3 combinations turn negative after removing the 2 best trades.
UNVERIFIED: ~40 trades, 12 coins, trades cluster on the same days (2026-02, 2026-12), 16 combinations tried, survivorship bias.

## 4. Threshold tuning and extra evidence (2026-12-11)
`cheap_tune.py` (5,184 threshold sets, train = entries before 2025-12-11 incl. all older history of each coin, test = from 2025-12-11, exit T1 8 % / X 5 %), `cheap_extras.py` (`cheap_extras_20261211.json`).
- Choosing the thresholds on train overfits: the five best train sets (train +1,024,696원 .. +1,090,807원) all lose in test (-54,044원 .. -329,143원).
- Original, untuned criteria (K>=4): train +323,166원 (29 trades), test +189,031원 (28 trades, win 75 %). Over all K=4 sets, test median +173,153원 and 79 % positive (no stop); with -15 % stop median +52,425원 and 64 % positive. K=3 sets: median -354,923원 (no stop).
- One extra condition at a time on top of K>=4: none beats the base test net (189,031원); K>=3 plus an extra stays near 0 or negative.
UNVERIFIED: 28 test trades, the test year holds the 2026-02 and 2026-12 crashes.

## 5. All-market sample, free hand on entry and exit (2026-12-12; owner R33 free hand)
Scripts `upbit_daily_all.py`, `cheap_wf.py`, `cheap_exit_years.py`, `cheap_robust.py`; data = daily bars of 166 Upbit KRW markets with >= 500 bars (currently listed only: SURVIVORSHIP BIAS, delisted coins missing). Costs 0.05 %/side + 0.1 % slippage, 200,000원/trade, one position per coin.
- Entry found: >= 3 of the 5 criteria (original thresholds except tighter: >= 98 % of 90-day volume above, <= 0.65 x 365-day average price, <= 0.60 x 200-day mean, bottom 10 % old-zone rank, volume >= 4x with RSI <= 30) AND 5-day fall <= -15 %.
- Original (K>=4, T1 8 % / X 5 %, no stop): 2024 +1,395,616원 (105), 2025 +1,523,798원 (179), 2026 -1,734,948원 (289, 43 open).
- Walk-forward picks (chosen before each test year): 2024 +1,738,240원 (85, win 98.8 %), 2025 +1,662,283원 (184), 2026 -1,169,309원 (275, 55 open, worst -74.4 %): the wide trail (T1 12 % / X 8 %, no stop) loses in the 2026 grind.
- Exit positive in EVERY year 2021-2026 for that entry (hindsight choice, 14 of 192 exits share this): T1 5 % / X 3 % / no stop / no time stop: 2021 +327,734원 (49), 2022 +3,035,869원 (393), 2023 +146,452원 (14), 2024 +641,952원 (100), 2025 +791,270원 (199), 2026 +771,902원 (352, 23 open). Total +5,715,179원 on 1,107 trades.
- Robustness of that exit: slippage 0.5 % -> 2026 +506,639원; only coins with daily value >= 1,000,000,000원 -> 2026 +209,229원 (slip 0.1 %), +30,216원 (slip 0.5 %), minus top 2 trades -211,775원 (0.5 %); only >= 3,000,000,000원 -> 2026 -19,263원 / -102,405원. Worst single trade -72.1 % / -74.4 % (no stop).
- Not improved (kept here only): K>=3 without the 5-day condition; K>=4 original; wide-trail exits in 2026; liquid-only coins in 2026.

## 6. Stop combinations (2026-12-12, owner free hand)
`cheap_stops.py`: 672 exits (T1 3/5/8 %, trail 3/5 %, fixed stop none/8/10/12/15/20/25 %, pre-target trailing stop none/10/15/20 %, time stop none/10/20/45 days) on the entry of section 5, stress case (day value >= 1,000,000,000원, slippage 0.5 %), per year 2021-2026 (`cheap_stops_stress_20261212.json`).
- Only 7 of 672 exits are positive in every year in the stress case; none of them has a fixed or pre-target trailing stop (those stops cut positions that later reach +5 %).
- Time stop after 45 days without the +5 % target (T1 5 % / X 3 %): base 2026 +947,035원 (371, worst -58.3 %, minus top 2 +702,461원), stress 2026 +360,819원 (255, worst -46.8 %, minus top 2 +118,828원) vs no time stop base +771,902원 / stress +30,216원 (worst -74.4 %, minus top 2 -211,775원). Six-year sum falls 5,715,179원 -> 5,321,214원 (base), 3,994,087원 -> 3,718,012원 (stress).
- Time stop after 10 days: base 2026 +1,171,785원 (394, worst -30.9 %), stress 2026 +547,399원 (270, worst -31.2 %, minus top 2 +305,408원); six-year sum 4,158,995원 (base), 2,604,892원 (stress).
- Walk-forward (exit chosen on 2021-2025, judged 2026) picked an exit without time stop: -836,214원. The time-stop choice is therefore a hindsight choice made after seeing the 2026 grind.
UNVERIFIED: survivorship bias, daily bars, 672 variants tried.

## 7. Re-search of improved conditions (2026-12-12; R34 base = section 6 "45-day time stop")
`cheap_stops3.py`: 1,344 variants (5-day fall <= -10/-15/-20/-25 %, K 3/4, 200-day ratio 0.6/0.7, T1 4-7 %, X 2-4 %, time stop 15-90 days / none), stress case (day value >= 1,000,000,000원, slippage 0.5 %), constraint: positive in every year 2021-2026 and 2026 minus top 2 trades > 0.
- New best with the better tail: 5-day fall <= -20 %, >= 3 of 5, 200-day ratio <= 0.70, T1 7 %, X 2 %, 30-day time stop: years +316,056 / +2,907,420 / +112,511 / +456,818 / +390,256 / +519,902원 (sum +4,702,963원; 2026: 139 trades, minus top 2 +277,910원, worst -44.6 %) vs base sum +3,718,012원, 2026 +360,819원, minus top 2 +118,828원, worst -46.8 %.
- Highest sum (worst -68.5 %): same entry, T1 7 % / X 2 % / no time stop: +5,197,106원 (2026 +364,513원).
UNVERIFIED: hindsight choice among 1,344 variants, survivorship bias, daily bars, fewer trades (2026: 139).

## 8. Capital-limited portfolio vs 스와핑 (2026-12-12, R27; owner free hand "build a strategy that beats every adopted one")
`cheap_portfolio.py`, `cheap_portgrid.py`. Execution order: signal at the daily close -> market buy at the NEXT open (+0.5 % slippage, 0.05 % fee) -> +T1 touch then trail X, D-day time stop; seed 5,000,000원 fixed, each trade = size x seed, max open, max new per day, strongest first. Window 2024-01 .. 2026-11 (same as the 스와핑 record: +5,013,344원 / +100.3 % / 7 losing months of 35 / max fall 7.3 %).
- Rule of section 7 with the 스와핑 sizing (25 % per trade, 4 open, 2 new a day): -862,779원 (-17.3 %), 10 losing months, max fall -29.3 %, 58 trades (2021-2023: +2,075,885원, +41.5 %). The per-trade averages of sections 5-7 do not survive capital limits: slots fill with the deepest-fallen coins.
- 192 portfolio settings (size / open limit / new per day / ranking / exit / liquidity), tuned on 2021-2023 and judged on 2024-01 .. 2026-11: best train pick +14.9 % (+746,418원, 6 losing months, max fall -18.3 %, 93 trades); best of all validation results +29.2 % (12.5 % per trade, 8 open, 5 new a day, ranking by 5-day fall, T1 8 % / X 3 % / 30 days, day value >= 3,000,000,000원: 6 losing months, max fall -17.4 %). 125 of 192 settings positive.
- Verdict: NOT better than 스와핑 (+100.3 %, 7 losing months, max fall 7.3 %). Nothing adopted. UNVERIFIED: survivorship, daily bars, settings chosen with hindsight.

## 9. Resting buy limit below the next open (2026-12-12; owner: "better than the other strategies, not necessarily 스와핑"; R34 base = section 8)
`cheap_portlim.py`, `cheap_portlim2.py`; engine of section 8 plus: after the signal close, at the next open a resting BUY limit `lim` below that open (filled only if the day's low trades 0.4 % through it, else no trade); 0.5 % slippage kept on the fill; liquidity >= 3,000,000,000원; 12.5 % of 5,000,000원 per trade, 8 open, 10 new a day, strongest 5-day fall first; exit +10 % touch then trail 3 %, 30-day time stop. 288 settings (lim 0/2/4/6 %, T1, X, D, size, new per day, ranking), train 2021-2023, test 2024-01 .. 2026-11: 287 of 288 positive in test.
- Train-picked (lim 2 %): test +30.7 % (+1,535,394원), 7 losing months, max fall -14.4 %, 77 trades; years 2024 +9.1 %, 2025 +15.6 %, 2026 -1.5 %. Base section 8 train-picked: +14.9 %, 6 losing months, max fall -18.3 %.
- Best (lim 4 %, chosen after seeing the test): +50.6 % (+2,528,815원), 5 losing months, max fall -8.6 %, 71 trades, win 80.3 %, worst trade -42.1 %; years 2024 +5.4 %, 2025 +33.1 %, 2026 +8.9 %; 2021-2023 +33.3 % (max fall -24.0 %). Base section 8 best: +29.2 %, 6 losing months, max fall -17.4 %.
UNVERIFIED: survivorship (today's coins), daily bars (fill judged on the day's low), 288 settings tried, 71 trades; below 스와핑 (+100.3 %, 7 losing months, max fall 7.3 %).

## 10. Goal search: seed 2,000,000원, >= 1,200,000원 a year (+60 %), <= 2 losing months of 12 (owner 2026-12-12)
`cheap_goal.py`: 972 settings of the section 9 engine with looser entries (5-day fall -10/-15/-20 %, >= 2 or 3 of 5, 200-day ratio 0.7-0.9, limit 2/4/6 % below, 5-20 open, three exits), seed 2,000,000원 fixed, years 2024 / 2025 / 2026 (to 11).
- No setting reaches 1,200,000원 in ANY single year. Best worst-year setting (-20 %, >= 3 of 5, ratio 0.7, 1,000,000,000원, limit 4 %, 10 % x 10 open, +10 % / 3 % / 30 days): 2024 +230,534원 (1 losing month, fall -7.2 %), 2025 +691,694원 (1, -6.0 %), 2026 +214,513원 (3, -18.7 %).
- The target is about 1.8x the 스와핑 pace (+34 % a year); the relative-value family reached +121 % in 2024 only (2025 -12.6 %). Nothing adopted.

## 11. Goal search with relaxed monthly / drawdown conditions (owner 2026-12-12: only the net profit stays: >= 1,200,000원 a year on 2,000,000원)
`cheap_goal2.py`: 152 concentrated settings (25 / 33 / 50 % per trade, 2-4 open) of the relative-value family (section SHORT_TERM_SEARCH, z <= -2 / -2.5) and the limit-buy panic family (section 9), seed 2,000,000원 fixed.
- Best single year of any setting: 2024 +2,386,372원 (relative value), 2025 +720,837원 (limit-buy), 2026 +1,071,582원 (relative value). No setting reaches 1,200,000원 in all three years; 2025 is out of reach even with a perfect switch between the two families.
UNVERIFIED: survivorship, daily bars. Leverage (perpetual-style long) is not tested and is not allowed without an owner decision (R28).

## 12. Holding period / first target of the limit-buy panic strategy (2026-12-12; R34 base = +1,144,664원, max fall -14.4 %, 5 losing months with +10 % / 30 days)
`cheap_hold.py`: first target 7 / 10 / 15 % x time exit 10-150 days (24 variants), seed 2,000,000원, 10 % per trade, 10 open, limit 4 % below the next open, 2024-01 .. 2026-11, train 2021-2023.
- +15 % / 14 days: +1,296,550원 (+64.8 %), max fall -12.7 %, 5 losing months, 105 trades, win 71.4 %; years 2024 +289,559원, 2025 +724,400원, 2026 +260,202원 (base: +230,534 / +691,694 / +214,513원); train 2021-2023 +55.9 % (base +41.8 %). +15 % / 30 days: +1,293,731원 (-13.8 %, 6 losing months). 
UNVERIFIED: survivorship, hindsight choice among 24 variants.

## 13. Target fine tuning, compounding and overlap with 스와핑 (2026-12-12)
- All portfolio runs above use a FIXED seed (size = share of the starting seed); compounding is an option (`comp=True`): +15 % / 14 days compounded: +1,592,260원 (+79.6 %), max fall -18.7 %, 6 losing months vs fixed +1,296,550원 (-12.7 %, 5).
- Overlap with 스와핑 (`cheap_overlap_swap.py`; swap_engine rules on the same daily data, top-50 by 30-day value, no slot limit; 842 LONG + 400 FLUSH entries in 2024-01 .. 2026-11): of 105 trades of the panic strategy 26 (25 %) hold the same coin during overlapping days (2024 8 of 23, 2025 10 of 49, 2026 8 of 33), 22 enter within one day of a 스와핑 long entry; 71 coins traded by the panic strategy, 69 of them also traded by the 스와핑 long legs. 후보6 (FLUSH) is the closest relative.
- Fine grid (`cheap_fine.py`, 300 settings: first target 12-25 %, trail 2-5 %, time exit 10-21 days, limit 3-5 %): best +20 % / trail 2 % / 14 days / limit 5 %: +1,454,881원 (+72.7 %), max fall -8.5 %, 5 losing months, 95 trades, win 74.7 %; years +330,419 / +869,516 / +220,553원; train 2021-2023 +64.6 %. 12 neighbouring settings: mean +1,379,223원, minimum +1,310,877원. Base (+15 % / 3 % / 14 days / limit 4 %): +1,296,550원, -12.7 %.
UNVERIFIED: survivorship, daily bars, hindsight choice among 300 variants.

## 14. 50-day line filters on the panic strategy (2026-12-12; base +1,454,881원 / -8.5 % / 5 losing months / 95 trades)
`cheap_ma50.py` (`extra` mask in `cheap_portfolio.run`). Coin above its 50-day mean: 0 signals (every signal is already below it, the 200-day / old-zone criteria imply it). Coin >= 10 % below its 50-day mean: +1,457,342원 (+2,461원), -8.4 %, 96 trades (noise); >= 20 % below: +1,410,360원; >= 30 % below: +1,279,506원. BTC above its 50-day mean: +210,873원 (25 trades); BTC below: +1,244,008원 (70 trades). No filter improves the base.

## 15. Search for >= +50 % in every one of 2024, 2025, 2026 (owner 2026-12-12)
`yr50_combo.py`: event streams = coin MarketTrend core (354 entries) / MarketTrend + 72-hour-high condition (196), panic limit-buy (95), BTC-relative value (58); one account, seed 2,000,000원 re-started each year, per trade size x seed (fixed), no leverage (open cost <= equity), at most 4-15 open, one per coin; 270 stream / size / open-limit combinations.
- None reaches +50 % in all three years. Best minimum year: MarketTrend-B + panic + relative value at 25 % per trade: +204 % (2024), +33.0 % (2025), +27.4 % (2026), max fall -20.4 %; at 10 % per trade: +115.8 % / +41.6 % / +23.9 %, max fall -8.1 %. The limiting years are 2025 and 2026 (BTC -9.4 % / -37.7 %). Without the cash check the same sizes showed +100 % to +3,000 % because up to 15 positions of 50 % were open at once (leverage), which is not allowed.
UNVERIFIED: survivorship, hindsight choice of the streams, relative value earns 2024 almost alone.

## 16. Bear market (2025 -9.4 %, 2026 -37.7 % BTC): target >= +40 % a year, else >= +35 %, long only, no leverage (owner 2026-12-12)
`bear_long3.py`, `bear_long4.py` (streams: MarketTrend core / B, panic limit-buy variants p1-p5, BTC-relative value; cash check, one per coin, seed 2,000,000원 per year; 720 grid + 5,000 random size sets).
- Best minimum of 2025 / 2026: +31.5 % (MarketTrend-B 10 % + panic p5 10 % + relative value 15 %, 12 open): 2025 +36.0 % (fall -8.6 %), 2026 +31.5 % (fall -5.3 %), 2024 +155.5 %. No configuration reaches +35 % in both years; none reaches +40 %.
- Outside the allowed scope (owner: no short, no leverage), kept only as a record: a bear-regime short fade (`bear_short_fade.py`: BTC below its 50-day mean, coin +8 % in 3 days and below its own 50-day mean, short next open, stop +15 %, 20-day exit, funding 0.03 % a day assumed) gave 2022 +146.6 %, 2025 +83.3 %, 2026 +106.4 % (10 % per trade, 10 open), 2024 -5.3 %; proxy prices from Upbit, UNVERIFIED.

## 17. Panic (패닉) with BTC as a reference indicator (owner 2026-12-12)
`panic_btc.py` (440 panic trades of 2021-2026 with the BTC state at the signal day, costs included), `panic_btc_scale.py` (size scaling by BTC regime, seed 2,000,000원, 10 % base, at most 10 open, no leverage).
- Mean net return per trade by BTC close vs its 50-day mean: <= -25 %: +15.4 % (92 trades, win 93 %; test years +17.7 %); -25 .. -15 %: +6.0 %; -10 .. -5 %: +11.7 %; -5 .. 0: -1.45 %; 0 .. +5 %: +2.4 %. By BTC drop from its 90-day high: <= -50 %: +16.6 % (win 95 %); -50 .. -40 %: +14.8 % (win 95 %); -30 .. -20 %: +3.1 % (win 55 %). BTC 7-day return -3 .. 0 %: +1.9 % (win 59 %).
- Scaling the size 2.5x (25 % per trade) when BTC is >= 25 % below its 50-day mean: 2022 +39.0 %, 2024 +16.5 %, 2025 +41.4 % (all unchanged vs the flat 10 %), 2026 +23.5 % vs +15.9 % (max fall -3.7 % both). Skipping trades when BTC is within 5 % of its 50-day mean lowers 2024 / 2025 (+14.9 % / +32.6 %).
UNVERIFIED: deep-BTC-regime trades are few outside 2022 and 2026 (test years: 31); exits and limit depth were not varied by regime.

## 18. 마켓패닉 2조각(패닉 + 상대 저평가), 앱 엔진 그대로 재생 (2026-12-12)

The coin MarketTrend sleeve is dropped (owner order). Honest record: the leave-one-out test was NOT run when the 3 sleeves were assembled; the MT sleeve contributed +153,423원 (2024), +195,805원 (2025), -45,813원 (2026) of the research streams, so
"2 sleeves is better" holds for 2026 only (research, sizes 10/10/15 %: 3 sleeves +155.5 / +36.0 / +31.5 %, 2 sleeves +147.8 / +26.2 / +33.8 %).
Engine of the app (`market_panic_engine_v159`, signals verified identical to the research on 7,200 coin-days; PANIC entries 40 of 41 identical, the 41st blocked by the compounding cash check), seed 2,000,000원 restarted each year, fee 0.05 %, slippage PANIC 0.5 % / REL 0.3 %:
| year | compounding (10 % / 15 % of equity) | fixed 200,000원 per buy |
| 2024 | +2,769,823원 (+138.5 %), 50 entries | +2,652,705원 (+132.6 %), 61 entries |
| 2025 | +407,938원 (+20.4 %), 46 entries | +630,408원 (+31.5 %), 52 entries |
| 2026 (to 12-10) | +965,996원 (+48.3 %), 50 entries, 60.0 % win | +680,428원 (+34.0 %), 53 entries, 60.9 % win |
Monthly 2026 table: see the chat answer of 2026-12-12 (script `tools/artitrade/analysis/market_panic_two_sleeves.py`). Realized only (5 / 7 open positions at the end). Reading: 2025 compounding < fixed because the larger orders hit the cash limit.

## 19. Limit fills carry no slippage (owner 2026-12-13: "a resting limit order has no slippage")
Before: the panic limit buy was filled at limit +0.5 % (research and `market_panic_engine_v159.PANIC_SLIP` on entry). A resting limit fills at the limit price; the only guard kept is the 0.4 % trade-through rule. Market-type exits (trail, time) keep their slippage.
`cheap_limslip.py` (seed 2,000,000원, 2024-01 .. 2026-11): best earlier setting (+20 % / trail 2 % / 14 d / limit 5 % under the open) +1,454,881원 (+72.7 %, max fall -8.5 %) -> +1,562,055원 (+78.1 %, -8.2 %; 2024 +356,663 / 2025 +892,059 / 2026 +277,768원). Grid 320: best +1,673,326원 (+83.7 %, -8.4 %, 4 losing months; target +25 % is the grid edge, neighbours +1.60 .. 1.67 millions). UNVERIFIED: survivorship, daily bars.
