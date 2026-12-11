# Hard-stop level sweep (−5 … −12 %, ATR × k) — 2026-12-11 (owner via "1.4.7 이후")

**Limit (1 line):** (a) 47 closed coin positions (MA 30m 36 + MarketTrend 11: 30m 43 / 60m 3 / day 1) and (b) 79 CLOSED coin reference-bar SHADOW trials (5m 41 / 30m 22 / 60m 12 / day 4), one falling-market period (11-20 .. 12-11), hindsight replay on 1-minute candles (not the live engine), every cell n < 30 or biased. Tool: `tools/artitrade/analysis/stopsweep.py`.

**Conflict:** every level here replaces the NL1118 −15 % hard stop (owner rule); `-15 %` is the control row of the replay.
Method: stop = buy price × (1 − S) (or buy price − k × ATR14 of the position's own frame before the buy); active until the position's first-target sale; fills when a 1-minute low touches it (from the minute after the buy minute), price = stop − 0.1 % slippage, sell fee 0.05 %; earlier real sales keep their ledger result, the remaining quantity is sold; net = qty × (price − buy) − fee − entry-fee share. Whipsaw = the stop hit and the real position later reached its first target.

## (a) Coin real fills, n = 47 (real total −12,112원)
| Stop | changed | avoided loss | gave up profit | **net (won)** | halves 1st / 2nd | bootstrap 95 % | whipsaw n / loss | net without the best 1 gain | without the best 2 | positive after removing 2? |
|---|---|---|---|---|---|---|---|---|---|---|
| -5% | 12 | 104,737 | 83,374 | **21,363** | 51,643 / -30,280 | -101,418 … 157,664 | 4 / -72,876 | -20,377 | -40,356 | 아니오 |
| -6% | 9 | 92,761 | 61,733 | **31,028** | 49,075 / -18,046 | -81,962 … 157,517 | 2 / -50,662 | -6,720 | -24,703 | 아니오 |
| -8% | 7 | 68,809 | 33,047 | **35,763** | 37,099 / -1,336 | -48,209 … 128,338 | 1 / -23,355 | 5,998 | -7,993 | 아니오 |
| -10% | 5 | 46,903 | 27,347 | **19,556** | 25,123 / -5,566 | -60,260 … 93,806 | 1 / -27,347 | -2,224 | -12,223 | 아니오 |
| -12% | 4 | 26,943 | 0 | **26,943** | 13,147 / 13,796 | 1,132 … 62,325 | 0 / 0 | 13,147 | 7,139 | 예 |
| −15 % (replay of the real rule) | 2 | 1,840 | 0 | **1,840** | 19 / 1,820 | 0 … 5,500 | 0 / 0 | 19 | 0 | 아니오 |
| ATRx2 | 16 | 70,075 | 80,590 | **-10,514** | 46,381 / -56,895 | -106,520 … 80,177 | 6 / -80,590 | -30,359 | -44,052 | 아니오 |
| ATRx3 | 11 | 34,599 | 12,250 | **22,349** | 27,070 / -4,721 | -14,938 … 64,314 | 1 / -10,284 | 7,562 | 838 | 아니오 |
| ATRx4 | 7 | 12,063 | 19,493 | **-7,430** | 10,333 / -17,764 | -41,360 … 24,002 | 1 / -12,575 | -17,161 | -18,890 | 아니오 |

* The −15 % row is the **replay error margin: +1,840원 on 2 positions** (the real exits were filled a little below −15 %); anything below ≈ 2,000원 is noise.
* **Only −12 % passes all three tests** (net +26,943원, both halves +13,147 / +13,796, without the best gain +13,147, without the best two +7,139; bootstrap +1,132 … +62,325; no whipsaw) — **but it changes only 4 positions** (the three real −15 % stops VANA +6,007원, MEME2 +6,007원, ENA +13,796원 = 51 % of the total, and XPL +1,132원, a look-back-low-close stop); n = 4 ≪ 30. −5 / −6 / −8 / −10 % are positive in total (+21,363 / +31,028 / +35,763 / +19,556) but the second half is negative (−30,280 / −18,046 / −1,336 / −5,566), whipsaws 4 / 2 / 1 / 1 cut winners (−72,876 / −50,662 / −23,355 / −27,347원), and without the best one or two gains the net turns negative (−5 %: −20,377 / −40,356; −8 %: +5,998 / −7,993). **ATR:** ×3 +22,349 (halves +27,070 / −4,721; without the best two +838), ×2 −10,514, ×4 −7,430 → no volatility-scaled stop works; only the day-frame and 30m effects shown below.
* By frame (net, won): −5 %: 30m +8,428, 60m −28,805, day (1 position) +41,740; −8 %: 30m +5,998, day +29,764; −12 %: 30m +13,147, day +13,796. The day-frame part is ENA alone.

## (b) Coin reference-bar SHADOW (CLOSED only, n = 79; actual +60,126원; the shadow engine has no −15 % stop: "−15 %" = adding one)
| Stop | changed | avoided loss | gave up profit | **net (won)** | halves 1st / 2nd | bootstrap 95 % | whipsaw n / loss | without best 1 | without best 2 | positive after removing 2? |
|---|---|---|---|---|---|---|---|---|---|---|
| -5% | 35 | 566,469 | 325,833 | **240,636** | 133,670 / 106,966 | -191,023 … 776,112 | 0 / 0 | 40,579 | -52,034 | 아니오 |
| -6% | 31 | 497,036 | 333,111 | **163,925** | 102,531 / 61,394 | -258,419 … 691,638 | 0 / 0 | -31,142 | -118,766 | 아니오 |
| -8% | 27 | 377,699 | 321,706 | **55,993** | 50,171 / 5,822 | -346,473 … 558,985 | 0 / 0 | -129,094 | -206,737 | 아니오 |
| -10% | 17 | 294,372 | 239,995 | **54,377** | -20,480 / 74,856 | -316,241 … 515,775 | 0 / 0 | -120,730 | -188,393 | 아니오 |
| -12% | 11 | 241,220 | 265,060 | **-23,840** | -66,638 / 42,798 | -407,943 … 419,554 | 0 / 0 | -188,967 | -246,650 | 아니오 |
| −15 % (added) | 5 | 200,274 | 79,177 | **121,097** | -36,463 / 157,561 | -162,181 … 500,587 | 0 / 0 | -29,059 | -71,773 | 아니오 |
| ATRx2 | 30 | 335,336 | 392,671 | **-57,335** | -29,129 / -28,206 | -426,438 … 355,121 | 1 / -55,357 | -188,099 | -234,295 | 아니오 |
| ATRx3 | 18 | 146,982 | 227,125 | **-80,143** | -132,969 / 52,826 | -375,920 … 197,433 | 0 / 0 | -163,786 | -178,401 | 아니오 |
| ATRx4 | 11 | 42,215 | 84,245 | **-42,030** | -21,332 / -20,698 | -155,978 … 68,677 | 0 / 0 | -78,552 | -82,412 | 아니오 |

* −5 / −6 / −8 % are positive in both halves (+133,670 / +106,966; +102,531 / +61,394; +50,171 / +5,822) **but only −5 % survives removal of the best gain (+40,579) and none survives removal of the best two** (−52,034 / −118,766 / −206,737); every bootstrap interval contains 0; −12 % and ATR × 2 / 3 / 4 are negative. By frame the effect sits in the 60m shadows (+135,029 … +187,517 at −5 … −12 %) while the day frame loses at every level (−76,557 … −116,477, 4 trials). **Artefact warning:** CLOSED shadows exclude the unresolved large losers (the 18 trials ≤ −8 % of C82 were not closed), so the hard-stop effect on the real tail is UNDER-measured here, and the sample is dominated by 1–2 big trials.

## Verdict
**No level passes in both samples.** Real fills: −12 % is the only level with net > 0, same sign in both halves and positive after removing the best two gains — with 4 changed positions (WEAK, one week); the tighter levels (−5 … −10 %) lose to whipsaws and flip in the second half; ATR × k does not help. Shadow: nothing survives removing the best two. → **"채택 불가"; −12 % is a hypothesis to retest with 100+ positions and a stop that is measured on the real tail** (it would change the owner rule NL1118 −15 %). Consistent with C81 / C82: the profit of every tighter rule is two to four −15 % stops.
