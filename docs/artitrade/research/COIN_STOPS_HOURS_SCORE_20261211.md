# Coin stop exits, buy hour / weekday, market score at buy, held-exit blocks — 2026-12-11 (owner questions A–D via "1.4.7 이후")

**Scope (first):** after the 2026-12-04 ledger reset this export holds only **47 closed coin positions: coin MA 30m 36 (12-04..12-11) + coin MarketTrend 11 (12-05..12-09; 30m / 60m / day)**; coin reference bar, stock and 수급 have 0 closed positions here (stock MarketTrend 9 exist but are not coin). Everything below is n = 47 or smaller in each cell, ONE falling-market week (hindsight, not a rule). Tools: `tools/artitrade/analysis/coinstops.py` (+ `lossreturn.py` for candles). P&L = the ledger's `net_pnl` summed per position (won, after fees). "Today" for the candle path = the moment of the run (2026-12-11 12:xx KST), so no window reaches 168 h yet (max 148 h).

## A. Stop-type sales (price below the buy price): did the price come back to the buy price, and to the first target?
Stop-type = reason with `STOP` (look-back-low-close stop, −15 % stop) or `HOLD_EXPIRY` sold at a loss; kept apart in the table. Protective sales above the buy price (first-target floor, second-target trail, entry +1 %) are NOT counted (they are profits). Return / target = first public Upbit 5-minute candle after the sale with high ≥ buy price / ≥ the position's own first target.

| Reason | Frame | n | Returned to buy price | Reached own first target |
|---|---|---|---|---|
| Look-back low close stop | MA 30m 5, trend 30m 1 | 6 | 1 (NCT 21.1 h) | 1 (NCT 21.2 h) |
| −15 % stop | MA 30m 1, trend 30m 1, trend day 1 | 3 | 1 (MEME2 8.5 h) | 1 (MEME2 8.5 h) |
| Hold expiry at a loss (80 h) | MA 30m | 3 | 1 (SAHARA 0.2 h) | 0 |
| **All** | | **12** | **3 (25.0 %)** | **2 (16.7 %)** |

Time to return of the 3: 0.2 h, 8.5 h, 21.1 h (median 8.5 h; < 1 h 1 · 1–3 h 0 · 3–6 h 0 · 6–12 h 1 · 12–24 h 1 · 1–3 d 0 · ≥ 3 d 0 · not returned 9). Of the 9 not returned: observed 4–148 h (VANA 85 h, MT XPL 131 h, the others 4–28 h) — **"not returned" = still observing, none has the full 168 h.** n < 30 everywhere.

| Strategy · frame | Coin | Buy price → sale price (vs buy) | Sale time (KST) | Reason | Return to buy price (time / hours after the sale) | First target reached |
|---|---|---|---|---|---|---|
| MA 30m | VANA | 901원 → 765원 (-15.1%) | 2026-12-07 22:50 | -15% 손절 | 미복귀(관측 85시간) | 아니오 |
| MA 30m | SAHARA | 5.1원 → 5.03원 (-1.4%) | 2026-12-09 21:59 | 보유만료(손실) | 12-09 22:10 / 0.2시간 | 아니오 |
| MA 30m | LINK | 10490원 → 10150원 (-3.2%) | 2026-12-10 08:29 | 보유만료(손실) | 미복귀(관측 28시간) | 아니오 |
| MA 30m | ONDO | 323원 → 312원 (-3.4%) | 2026-12-10 08:29 | 보유만료(손실) | 미복귀(관측 28시간) | 아니오 |
| MA 30m | O | 1188원 → 1080.2979원 (-9.1%) | 2026-12-10 10:03 | 룩백저가종가 손절 | 미복귀(관측 26시간) | 아니오 |
| MA 30m | NCT | 8.88원 → 8.51원 (-4.2%) | 2026-12-08 11:55 | 룩백저가종가 손절 | 12-09 09:00 / 21.1시간 | 도달 (21.2시간 후) |
| MA 30m | ADA | 174원 → 169원 (-2.9%) | 2026-12-11 08:30 | 룩백저가종가 손절 | 미복귀(관측 4시간) | 아니오 |
| MA 30m | DOGE | 66.8원 → 63.9원 (-4.3%) | 2026-12-11 08:00 | 룩백저가종가 손절 | 미복귀(관측 4시간) | 아니오 |
| MA 30m | XLM | 166원 → 160원 (-3.6%) | 2026-12-10 23:00 | 룩백저가종가 손절 | 미복귀(관측 13시간) | 아니오 |
| 추세 30m | MEME2 | 0.53원 → 0.45원 (-15.1%) | 2026-12-05 08:07 | -15% 손절 | 12-05 16:35 / 8.5시간 | 도달 (8.5시간 후) |
| 추세 30m | XPL | 40.3원 → 35.2원 (-12.7%) | 2026-12-06 01:00 | 룩백저가종가 손절 | 미복귀(관측 131시간) | 아니오 |
| 추세 day | ENA | 148원 → 125원 (-15.5%) | 2026-12-11 07:44 | -15% 손절 | 미복귀(관측 4시간) | 아니오 |

## B. Buy hour (KST) and weekday — "if every buy of this bucket had not been made" (n = 47, won)
Net change = − (sum of the bucket's P&L); gave up = profit of the winners removed; avoided = loss of the losers removed. First / second half = chronological halves of the 47 buys (first 23 / last 24); p = permutation test (20,000 random subsets of the same size; two-sided), 12 buckets + 7 weekdays tested, so p ≈ 0.05 is expected by chance.

| Buy time | n | wins | P&L | gave up | avoided | **net change if skipped** | first half | second half | p |
|---|---|---|---|---|---|---|---|---|---|
| 00-02 | 3 | 1 | -6,553 | 7,128 | 13,681 | 6,553 | 0 | -6,553 | 0.603 |
| 02-04 | 8 | 7 | 8,433 | 38,792 | 30,359 | -8,433 | -4,426 | 12,859 | 0.879 |
| 04-06 | 2 | 1 | -2,484 | 15,830 | 18,314 | 2,484 | 0 | -2,484 | 0.643 |
| 06-08 | 3 | 3 | 31,737 | 31,737 | 0 | -31,737 | 31,737 | 0 | 0.022 |
| 08-10 | 4 | 2 | -66,584 | 4,441 | 71,025 | 66,584 | 4,441 | -71,025 | 0.05 |
| 10-12 | 2 | 2 | 10,180 | 10,180 | 0 | -10,180 | 0 | 10,180 | 0.622 |
| 12-14 | 2 | 1 | 5,907 | 7,259 | 1,352 | -5,907 | 5,907 | 0 | 0.983 |
| 14-16 | 8 | 7 | 25,727 | 33,148 | 7,421 | -25,727 | 23,151 | 2,576 | 0.477 |
| 16-18 | 7 | 6 | 31,134 | 37,075 | 5,941 | -31,134 | 17,519 | 13,615 | 0.308 |
| 18-20 | 4 | 2 | -49,843 | 6,000 | 55,843 | 49,843 | -55,843 | 6,000 | 0.13 |
| 20-22 | 1 | 0 | -8,874 | 0 | 8,874 | 8,874 | 0 | -8,874 | 0.252 |
| 22-24 | 3 | 3 | 9,108 | 9,108 | 0 | -9,108 | 2,530 | 6,578 | 0.842 |

Single hours (n ≥ 3): 02 h 7 buys −1,619원; 09 h 3 buys −58,059원 (p 0.054); 14 h 6 buys +11,167원; 16 h 5 buys +29,838원; 18 h 3 buys −52,778원 (p 0.09). Full hour table in `coinstops.json` (not committed).

| Weekday | n | wins | P&L | gave up | avoided | **net change if skipped** | first half | second half | p |
|---|---|---|---|---|---|---|---|---|---|
| 금 | 1 | 1 | 2,530 | 2,530 | 0 | -2,530 | 2,530 | 0 | 0.689 |
| 목 | 3 | 2 | 2,576 | 9,997 | 7,421 | -2,576 | 0 | 2,576 | 0.849 |
| 수 | 7 | 4 | -48,361 | 28,954 | 77,315 | 48,361 | 0 | -48,361 | 0.207 |
| 월 | 8 | 6 | 20,249 | 33,930 | 13,681 | -20,249 | 0 | 20,249 | 0.607 |
| 일 | 20 | 19 | 111,034 | 112,386 | 1,352 | -111,034 | 98,594 | 12,440 | 0.003 |
| 토 | 5 | 2 | -76,108 | 10,094 | 86,202 | 76,108 | -76,108 | 0 | 0.043 |
| 화 | 3 | 1 | -24,032 | 2,807 | 26,839 | 24,032 | 0 | -24,032 | 0.283 |

Reading: skipping 08–10 h buys would have changed the P&L by +66,584원 (avoided 71,025 vs gave up 4,441; p 0.05) but it is **all in the second half (first half +4,441원 given up)** and ONE position carries it (ENA, coin MarketTrend day frame, bought at the 09:00 daily open on 12-09, −15 % stop, −62,500원; the other three of the bucket: NCT −8,525, XCN +2,307, CPOOL +2,134); skipping 18–20 h is +49,843원 but the first half carries it. Skipping Saturdays +76,108원 is all in the first half (5 buys). Skipping Sunday would have cost 111,034원 (p 0.003, 19 of 20 won) — **but all 20 Sunday buys are from ONE day (12-06), so the weekday result is one market day, not 20 independent observations**; the same holds for Saturday (12-05, 5 buys) and the other weekdays (each is 1–2 calendar days). **No bucket is consistent in both halves with n ≥ 10 → not a usable rule (WEAK). C21 (213 positions, no bucket differed) is confirmed again, not contradicted.**

## C. Market score at the buy (`market_score_at_buy` of the position; the score of the market-research history at that moment) (n = 47)
| Score | n | wins | mean P&L (won) | mean % | reached first target | P&L sum (won) |
|---|---|---|---|---|---|---|
| <=-20 | 0 | - | 0 | - | - | 0 |
| -20~-10 | 5 | 3 | -5,051 | -2.53 | 3 | -25,253 |
| -10~0 | 0 | - | 0 | - | - | 0 |
| 0~10 | 15 | 13 | 1,716 | 0.89 | 13 | 25,736 |
| 10~20 | 7 | 5 | -5,240 | -0.61 | 5 | -36,680 |
| >=20 | 20 | 14 | 1,204 | 0.68 | 14 | 24,085 |
(≤ −20 and −10~0: no buys; the ledger has no entry below −13.5.)

Filters (R26: effective only if the loss avoided is larger than the profit given up; net change = avoided − gave up, won):
| Rule | buys removed | gave up | avoided | **net change** | first half | second half |
|---|---|---|---|---|---|---|
| no buy at score <= -10 | 5 | 12,527 | 37,780 | 25,253 | 27,829 | -2,576 |
| no buy at score >= -10 | 42 | 188,171 | 175,030 | -13,141 | -52,845 | 39,704 |
| no buy at score <= 0 | 5 | 12,527 | 37,780 | 25,253 | 27,829 | -2,576 |
| no buy at score >= 0 | 42 | 188,171 | 175,030 | -13,141 | -52,845 | 39,704 |
| no buy at score <= 10 | 20 | 94,106 | 93,623 | -483 | 15,908 | -16,391 |
| no buy at score >= 10 | 27 | 106,592 | 119,187 | 12,595 | -40,924 | 53,519 |
| no buy at score <= 20 | 27 | 125,867 | 162,064 | 36,197 | 15,908 | 20,289 |
| no buy at score >= 20 | 20 | 74,831 | 50,746 | -24,085 | -40,924 | 16,839 |

Reading: "no buy at score ≤ −10 (or ≤ 0)" removes the same 5 buys: gave up 12,527원, avoided 37,780원, net **+25,253원**, but the first half +27,829원 and the second half −2,576원 (one half only, n = 5 < 30). "No buy at score ≥ 20" loses 24,085원 (first half −40,924, second +16,839). The 0–10 and ≥ 20 bins won 13/15 and 14/20, −20~−10 and 10~20 less. **Not significant; the mid-score bins are not ordered. Against C12 (score ≤ −20 predicts a 24 h rebound) / C21: cannot be tested (no buys ≤ −20); the −20~−10 bin lost on average 5,051원 (n = 5), the same direction as the "not a buy signal" reading, WEAK.**

## D. Errors linked to profit (association only, no causation)
1. **Held-exit blocks (`MA_V014_HELD_EXIT_BLOCK`) in the 36 coin MA positions:** 31 of 36 had ≥ 1 block while held; 2,541 block rows in total (NATIVE_BOOK_PROCESSING_TIMEOUT 2,248, BOOK_STALE 271, BOOK_MISSING_AFTER_TICKER 12, BOOK_STALE_AFTER_TICKER 10); most per position LINK 274, ONDO 272, SAHARA 245, O 234, WLFI 227. For each sale with a block in the 2 h before it, price at the first block (5-minute path of the ledger) vs the sale price: **8 stop-type sales (look-back stop 5, −15 % stop 1, hold expiry 2 listed with blocks): price at the first block was above the sale price by 0.0–1.25 %, together 7,455원 (VANA 1,109 · O 791 · NCT 1,351 · DOGE 1,796 · XLM 2,408 · ADA 0 · SAHARA 0 · LINK 0)** = an UPPER bound of the delay cost, because the normal fall to the stop level is included (first blocks were 20–119 minutes before the sale). Protective sales (floor / trail / entry+1, 20 sales): +17,427원 on the same measure, take-profit sales (26): −49,502원 (the price rose after the block: no cost). Total of the 54 sales: positive 32,093원, negative −56,713원. **So no measurable loss from the blocks in this sample; the stop-type upper bound is 7,455원 of the 36 positions' P&L (−) … UNVERIFIED as a cause.**
2. **Errors / blocks in the 30 minutes before a buy (same coin, not INFO):** 1 of 36 MA buys (a held-exit-block row, P&L +2,935원) vs 35 without (mean +1,544원) → no association (n = 1).
3. **Other error kinds with a possible link to profit:** none measurable. The two coin bugs of 11-21 (`KeyError 'high'`, `RESTING_SELL_MISMATCH`) hit positions deleted by the 12-04 reset (UNVERIFIED); the Kiwoom errors are stock-side (no coin effect); `MA_V061_OFFICIAL_CANDLE_VERIFY_RETRY` (42 rows) has no estimate. **UNVERIFIED** beyond item 1.
