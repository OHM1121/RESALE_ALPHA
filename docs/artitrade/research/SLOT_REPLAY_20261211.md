# 30 h time exit + slot-rotation replay, coin MA 30m — 2026-12-11 (owner via "1.4.7 이후"; R32 real fills and real candidates only)

## Sample first
| | ① decision basis: entries from 12-06 00:00 KST | ② reference: from 12-04 |
|---|---|---|
| real positions (MA 30m) | **33** (real total +78,069원) | 36 (+56,975원) |
| candidates (30m, after the 12-04 reset) | 96: BOUGHT 33, EXPIRED 17, ALREADY_HELD 30, **POSITION_LIMIT 16** | 104 |
| blocked signals | **16 on 2 days: 12-06 14, 12-07 2** (the same 16 in both lines) | 16 |
| independent observation days | **5 days with real entries (12-06 … 12-10); the 16 blocked signals come from 2 days (12-06, 12-07)** | 7 days (12-04 … 12-10) |
| market regime (one line) | BTC fell from 79,566,000원 (12-03 open) to 59,357,000원 (12-05 close), then a rebound / range 12-06 … 12-11: 59,357,000원 → 63,566,000원, high 68,073,000원 on 12-09 (daily closes) | same |

Halves are split by DATE: first half = entries 12-06 … 12-08, second half = entries 12-09 and later (boundary 12-09 00:00 KST); the same boundary is used for ②. App settings (this app version): seed 2,000,000원, **max 10 positions per frame**, size = allocated ÷ max positions = 200,000원 fixed (mean real size 191,081원; not compounding — profit stays in cash 2,056,977원 and is not re-invested), so the cash limit equals the slot limit in the 30m wallet (`NO_CASH` rows exist only for the 5m wallet on 12-01 / 12-02). **Limit orders live 15 seconds** (not 2 hours: the forward estimate for the 16 blocked entries in HOLD_TIME assumed a 2-hour fill and is too optimistic).

## 1) T = 30 h (and 18 / 24 / 27 / 33 / 36 h) time exit on the real positions (first target not reached → sell all at the 1-minute close −0.1 % slippage, fee 0.05 %)
| Line | T | changed | avoided loss | gave up profit | **net (won)** | halves 12-06~08 / 12-09~ | day-block bootstrap 95 % | whipsaw n | without the best 1 | without the best 2 | passes all four? |
|---|---|---|---|---|---|---|---|---|---|---|---|
| ① 12-06~ | 18h | 8 | 41,838 | 25,820 | **16,018** | 4,393 / 11,625 | -24,354 … 58,006 | 2 | -552 | -7,589 | 아니오 |
| ① 12-06~ | 24h | 8 | 28,624 | 28,743 | **-120** | -9,653 / 9,533 | -72,556 … 57,271 | 2 | -19,210 | -24,751 | 아니오 |
| ① 12-06~ | 27h | 8 | 23,326 | 21,449 | **1,877** | -7,560 / 9,437 | -52,635 … 47,186 | 2 | -11,165 | -19,000 | 아니오 |
| ① 12-06~ | 30h | 8 | 21,436 | 19,857 | **1,579** | -7,656 / 9,235 | -47,996 … 44,669 | 2 | -10,623 | -16,164 | 아니오 |
| ① 12-06~ | 33h | 8 | 21,921 | 25,683 | **-3,762** | -11,802 / 8,039 | -63,791 … 43,843 | 2 | -17,644 | -23,185 | 아니오 |
| ① 12-06~ | 36h | 7 | 15,814 | 27,124 | **-11,311** | -13,410 / 2,100 | -74,083 … 38,712 | 2 | -25,024 | -27,124 | 아니오 |
| ② all | 18h | 9 | 60,720 | 25,820 | **34,901** | 23,276 / 11,625 | -16,058 … 85,163 | 2 | 16,018 | -552 | 아니오 |
| ② all | 24h | 9 | 42,633 | 28,743 | **13,889** | 4,356 / 9,533 | -67,140 … 78,312 | 2 | -5,201 | -19,210 | 아니오 |
| ② all | 27h | 9 | 38,000 | 21,449 | **16,551** | 7,113 / 9,437 | -47,310 … 66,930 | 2 | 1,877 | -11,165 | 아니오 |
| ② all | 30h | 9 | 39,654 | 19,857 | **19,797** | 10,562 / 9,235 | -40,885 … 73,293 | 2 | 1,579 | -10,623 | 아니오 |
| ② all | 33h | 9 | 36,373 | 25,683 | **10,690** | 2,650 / 8,039 | -57,949 … 65,277 | 2 | -3,762 | -17,644 | 아니오 |
| ② all | 36h | 8 | 30,044 | 27,124 | **2,920** | 820 / 2,100 | -65,229 … 57,659 | 2 | -11,311 | -25,024 | 아니오 |

* ① (decision basis): **no T passes the time exit alone**; T = 18 h +16,018원 (halves +4,393 / +11,625) but −552원 without the best gain; T = 24 … 33 h are ≈ 0 or negative with a negative first half; **T = 30 h: +1,579원, first half −7,656, −10,623원 without the best gain → 채택 불가 on this basis.** The larger 12-04~ result (T = 30 h +19,797원) is carried by the early positions that ① excludes.
* ②: all T from 18 to 36 h are positive in both halves except 36 h, T = 30 h +19,797원, but without the best two every T is negative except none: every T fails the two-removal test (T = 18 h −552원).
* Sensitivity: in ② the effect is NOT a single lucky T (all T 18 … 36 h ≥ 0); in ① only T = 18 h is clearly positive (24 … 36 h ≤ +1,877원).

## 2) Slot-rotation replay (hybrid: real positions with their real exits, cut at T; the 16 blocked candidates are admitted when ≤ 9 slots are in use at their time, the coin is not held and the creation minute touches the limit; an admitted position pays the mean real winner P&L +5,687원 when it reaches +3 % first, otherwise its explicit T-exit / stop / 80 h result)
**Replay error first:** the hybrid baseline keeps the real positions, so the baseline equals the real total (error 0원: +78,069원 ① / +56,975원 ②) and admits 0 of the 16 (the real limit holds). The weak part is the fill model: for the 50 non-blocked candidates of ① it predicts "filled" for 40 and is right for 26 of the 33 real BOUGHT and wrong for 14 of the 17 EXPIRED (accuracy 58 %; real fill rate 33 / 50 = 66 %, model 80 %) → admitted entries are probably over-counted by about one fifth.

| Line | Rule | filled (admitted) | still blocked / no fill | total (won) | position-days | **net vs real (won)** | halves | day-block bootstrap 95 % | without the best 1 | without the best 2 | excluding 12-06 | coin repeats removed | passes all four? |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| ① 12-06~ | baseline (80 h expiry) | 33 (+0) | 16 | 78,069 | 28.1 | **0** | 0 / 0 | 0 … 0 | 0 | 0 | 0 | 0 | 아니오 |
| ① 12-06~ | 18h | 35 (+2) | 14 | 105,461 | 15.9 | **27,392** | 15,767 / 11,625 | -3,963 … 61,335 | 10,822 | 3,785 | 25,035 | 27,392 | 예 |
| ① 12-06~ | 24h | 35 (+2) | 14 | 89,324 | 17.8 | **11,255** | 1,721 / 9,533 | -53,425 … 64,505 | -7,836 | -13,523 | 7,638 | 11,255 | 아니오 |
| ① 12-06~ | 30h | 34 (+1) | 15 | 85,335 | 19.7 | **7,266** | -1,968 / 9,235 | -30,935 … 44,669 | -4,936 | -10,623 | 8,437 | 7,266 | 아니오 |
| ① 12-06~ | 36h | 33 (+0) | 16 | 66,758 | 21.2 | **-11,311** | -13,410 / 2,100 | -74,083 … 38,712 | -25,024 | -27,124 | -8,881 | -11,311 | 아니오 |
| ② all | baseline (80 h expiry) | 36 (+0) | 16 | 56,975 | 30.3 | **0** | 0 / 0 | 0 … 0 | 0 | 0 | 0 | 0 | 아니오 |
| ② all | 18h | 38 (+2) | 14 | 103,094 | 16.7 | **46,119** | 34,494 / 11,625 | 4,189 … 89,211 | 27,236 | 10,666 | 43,839 | 46,119 | 예 |
| ② all | 24h | 38 (+2) | 14 | 82,082 | 18.9 | **25,107** | 15,574 / 9,533 | -44,126 … 82,204 | 6,017 | -7,992 | 21,569 | 25,107 | 아니오 |
| ② all | 30h | 37 (+1) | 15 | 82,381 | 21.0 | **25,406** | 16,171 / 9,235 | -27,908 … 73,293 | 7,188 | -5,014 | 26,577 | 25,406 | 아니오 |
| ② all | 36h | 36 (+0) | 16 | 59,895 | 22.7 | **2,920** | 820 / 2,100 | -65,229 … 57,659 | -11,311 | -25,024 | 5,350 | 2,920 | 아니오 |

Average concurrent holdings (①, 5.1 days): baseline 5.54, T = 18 h 3.13, 24 h 3.51, 30 h 3.87, 36 h 4.16 (position-days 28.1 → 15.9 / 17.8 / 19.7 / 21.2).
* The earlier statement "an 18 h exit frees every blocked 30m entry (16 / 16)" was a NECESSARY condition only: the sequential replay admits **2 of the 16 at T = 18 h and 24 h, 1 at 27 / 30 h, 0 at ≥ 33 h** (the others are the same coins already held, the slots still used, or no fill).

## 3) Day-block bootstrap, independent days, repeats
* Days that carry a change: ① 12-06, 12-07, 12-08, 12-09 (4 days); ② 12-05 … 12-09 (5 days). The interval resamples DAYS: ① T = 18 h -3,963 … 61,335원 (zero inside), ② T = 18 h 4,189 … 89,211원 (zero outside), T = 30 h -27,908 … 73,293원.
* Excluding 12-06 (the day of 14 of the 16 blocked signals): ① T = 18 h +25,035원 (still positive), ② T = 18 h +43,839원; T = 30 h ① +8,437원, ② +26,577원.
* Coin repeats removed: the admitted signals are different coins, the net is unchanged (① T = 18 h +27,392원).

## Verdict
* **T = 30 h: 채택 불가** — ① replay +7,266원 but first half -1,968원 and -10,623원 without the best two; ② fails the two-removal test (-5,014원).
* **T = 18 h is the only rule that passes all four conditions in the ① replay** (+27,392원, halves +15,767 / +11,625, +10,822원 without the best gain, +3,785원 without the best two, +25,035원 without 12-06; ②: +46,119원, bootstrap +4,189 … +89,211원) — **but 판단 불가 / 표본 부족, not "adoptable"**: 33 positions, 5 independent days, only 2 admitted signals (+11,374원 of the +27,392원) with a fill model 58 % accurate; the time exit alone fails the best-gain test in ① (−552원); the ① bootstrap interval contains zero; the sample is one rebound week after a 25 % fall.
* Needed to decide: 100+ MA 30m entries and 20+ independent days over at least 2 regimes, and a fill model validated against the 15-second book (the real fills), not a 1-minute low.
