# Strategy candidates kept by the owner decision of 2026-12-05 (read FIRST in every new research session; rule R23)

Owner: "the S1 strategy is called Candidate 1 (후보1), S2 is Candidate 2 (후보2); keep them. Because their record is good, the next time you research, tell me FIRST that these strategies exist."
Both are the funding-aware SHORT found in `ENTRY_EDGE_20261205.md` §15 (`capshort2.py`; data = Binance USDT-M perpetual 1-hour klines + realised 8-hour funding as the Bybit proxy, 60 coins, 2024-09 .. 2026-11, costs 0.21 % round trip; price proxy check against Bybit ticks: mean |close difference| 0.034 %).
Active only while BTC is below its 50-day average (true on 2026-12-04: BTC 62.9 M vs 95.8 M). Nothing here is device- or broker-verified; NOT built into the app.

## 후보1 (Candidate 1, S1) - short, no stop
* Signal at the daily close (UTC day = 09:00 KST): RSI(2) of the coin's daily close > 95 AND BTC perp daily close < its 50-day average AND >= 6 of the 60 coins closed up >= 5 % that day.
* Entry next day: resting SELL limit 1 % above the signal close (counts as filled only if the day's high traded 0.4 % through it). Exit: the daily close falls below the coin's 5-day average (sold at the next open), or day 10 close. No stop.
* SIZING OF THE TEST (owner question 2026-12-06): the 'seed of 200' of the test is a unit-less NUMBER, not won. Rules: each trade takes 25 % of the seed, at most 4 positions open at once (= 100 % of the seed), one position per coin, at most 2 new trades a day, 1x (no leverage), no compounding. Everything scales linearly: with the app's virtual-short wallet (seed 2,000,000 won, 25 % = 500,000 won per trade) the 15-month result is +1,283,300 won, the largest equity drop -218,000 won, the worst single trade -189,500 won; with 100,000 won per trade (seed 400,000 won) +256,660 won, -43,600 won, -37,900 won.
* Record: 110 signals on 44 days, win 78 %, mean +4.00 % after funding (-0.38 % per trade) and costs; thirds +4.17 / +3.94 / +3.86; capital-limited (<= 2 new a day, <= 4 open, 25 % of a seed of 200, 1x): 66 trades, +128.3 on 200 (+64.2 %), max equity drop -10.9 %, worst trade -37.9 %, 6 of 15 months negative.
## 후보2 (Candidate 2, S2) - short, 15 % stop
* Same signal; entry limit 0 % (next open, the day's high must trade 0.4 % above the signal close); stop 15 % above the entry; same exit.
* Record: 146 signals on 48 days, win 75 %, mean +2.48 %; capital-limited 74 trades, +62.3 on 200 (+31.1 %), max drop -15.5 %, worst trade -22.4 %.
## Also kept (long side, dormant while BTC < 200-day average): RSI(2) < 15 + BTC > 200-day + >= 6 coins down >= 5 % + resting buy limit 2 % below + exit close > MA5 (§15, config A: 529 signals / 44 days, win 72 %, +2.77 %, capital-limited +34.4 % with a 0.4 % through-fill).
Open questions: Bybit's own funding history (API 403 from the sandbox), the real fill rate of a limit 1 % / 0 % above in a squeeze, liquidation-free 1x only, 44-48 signal days.

## 후보3 (Candidate 3) - long ladder with the BTC 50-day regime (ENTRY_EDGE §17 / §18, `capgrid.py`, `capcombo.py`)
* 25 liquid coins (equal weight, each coin 1/25 of the seed), 5 tranches per coin (one tranche = seed / 125; seed 2,000,000 won -> 16,000 won), first tranche at the anchor open, the other four as resting buy limits 8 % apart below the anchor, everything sold at the average cost + 8 %; new anchors only while BTC (KRW) is above its 50-day average; when BTC closes below it everything held is sold at the next open and no new anchor starts until it is above again.
* Record (2024-10-24 .. 2026-12-05, same coins buy-and-hold -60.4 %): +35.6 % of the capital, largest portfolio drawdown -14.1 %, 92 % of the coins positive; cost x2 +26.9 %; fills needing 0.5 % through the level +28.2 %. Last 30 days (BTC below its 50-day average since 2026-10-22 10:00): 0 trades, 0 won. Dormant now.
* Chop filter tested 2026-12-06 (ENTRY_EDGE §20): the 7-day / 2-crossing rule does not help; 30-day / 3-crossing is the only variant with positive 2025 (+68,938 won) but is one of nine tries and lowers 2026 (+183,210 won vs +283,625 won). Not adopted.
## 후보1 + 후보3 alternated by BTC above / below its 50-day average (owner request 2026-12-06)
* Seed 2,000,000 won for each sleeve (the same money is used by whichever sleeve is active; both sleeves hold positions at the same time in 2.1 % of the hours, the largest amount invested at once was 100 % of the seed = 2,000,000 won). 2025-01 .. 2026-11 (23 months): candidate 3 +244,816 won, candidate 1 +1,283,301 won, together **+1,528,118 won** (2025 +651,101 won, 2026 (to November) +877,017 won). Month table in `ENTRY_EDGE_20261205.md` §18.


## 스와핑 (swapping) = 후보1 while BTC < 50-day average, 후보3 while BTC > 50-day average (owner name 2026-12-06)
* Decision 2026-12-06 (conservative): NOT adopted as an official strategy. Evidence: ENTRY_EDGE §24 (candidate 1 chance test p 0.5-4.5 %, forward hold-out of its own config positive; candidate 3 untested for chance and 16 % of the profit). Next step: candidate 1 as a forward shadow record; adoption criteria >= 20 entry fills, positive mean after funding and costs, no single trade worse than -25 %. Candidate 3 stays dormant.

## 후보4 (Candidate 4) - long while BTC is above its 50-day average, few fills (owner 2026-12-06; ENTRY_EDGE §25, `capcand4.py`, `capextra.py`)
* Signal at the daily close (UTC day = 09:00 KST): RSI(2) < 20 AND the coin's close above its 150-day average AND >= 6 of the 60 coins closed down >= 5 % that day AND BTC (KRW) close above its 50-day average. Entry next day: resting BUY limit 4 % below the signal close (filled only if the day's low traded 0.4 % through it). Exit: the close is above the coin's 5-day average (sold at the next open) or day 10. No stop. <= 2 new entries a day, <= 4 open, 25 % of the seed per entry (seed 2,000,000 won -> 500,000 won), 1x, no compounding.
* Record: 104 signals on 19 days, win 84 %, mean +4.10 % after cost, thirds +5.29 / +4.20 / +3.12 %, 30 entry fills in 23 months, +312,591 won (2025 +175,992 won, 2026 +136,599 won). Chance tests: WEAK (selection test 9.5 %, fixed rule 1.25 %, day-clustered t 1.34, only 19 signal days). NOT built; dormant while BTC is below its 50-day average.
* Candidates 1 + 4 together: +1,595,892 won in 23 months, 96 entry fills, 8 of 23 months negative, never held in both sleeves at once.

* Regime-line correction 2026-12-06 (ENTRY_EDGE §27): candidates 1 and 4 must switch on ONE BTC 50-day line. Mixed lines (Upbit for the long, Binance for the short) disagreed on 90 of 746 days. One line: Upbit KRW BTC +1,694,949 won, Binance BTCUSDT +1,469,215 won (23 months, rules not re-searched). Which line the app would use is an owner decision.
