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
