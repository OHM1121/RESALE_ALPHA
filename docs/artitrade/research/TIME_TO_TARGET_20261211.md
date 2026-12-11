# Owner hypothesis: "good coins reach the first target in 1–2 days, the rest exit at break-even or lose big" — 2026-12-11 (via "1.4.7 이후")

**Limit (1 line):** coin real fills n = 47 (MA 30m 36 + MarketTrend 11, 12-04 .. 12-11, one falling week, public 1-minute candles, hindsight); the two shadow samples are separate and artefact-prone; every cell n < 30 or biased. Tools: `timeexit.py` (reuses `rulesim.py` cache). First target = a real sale at ≥ the position's own target (−0.5 %); time from the buy.

## (a) Coin real fills, n = 47 (total −12,112원)
**Q1 time to the first target (35 of 47 reached it):**
| Time | n | cumulative % of the 35 |
|---|---|---|
| < 6 h | 22 | 62.9 |
| 6–12 h | 6 | 80.0 |
| 12–24 h | 5 | 94.3 |
| 24–48 h | 1 | 97.1 |
| ≥ 48 h | 1 | 100 |
Median 5.3 h; within 24 h: 33 of 35 (94.3 %; 70.2 % of all 47); within 48 h: 34 of 35 (97.1 %; 72.3 % of all 47).

**Q2 final result of the 13 positions without the first target inside 48 h (12 never reached it):**
| Final result | n | Sum (won) |
|---|---|---|
| ≥ +3 % | 0 | 0 |
| 0 … +3 % | 1 | +3,558 |
| −0.5 … 0 % (break-even) | **0** | 0 |
| −3 … −0.5 % | 2 | −7,293 |
| −3 … −8 % | 5 | −38,501 |
| ≤ −8 % | 5 | −167,016 |
Verdict on the two-sided structure: **only the "big loss" half is supported** — 10 of 13 ended ≤ −3 % (−205,517원, about 17 times the real total); **no break-even exit at all (0 of 13)** and the middle −3 … −0.5 % is not empty (2). So "most of the rest exits at break-even" is NOT supported by these 47.

**Q3 conditional survival (first target not yet reached and still held at T hours after the buy):**
| T | still held | reached the target later | share | mean final % / won of the group | later-reached mean % | never-reached mean % |
|---|---|---|---|---|---|---|
| 12 h | 15 | 7 | 46.7 % | −2.39 % / −6,872원 | +2.83 % | −6.96 % |
| 24 h | 10 | 2 | 20.0 % | −5.03 % / −13,023원 | +2.70 % | −6.96 % |
| 48 h | 6 | 1 | 16.7 % | −5.15 % / −10,025원 | +1.78 % | −6.53 % |
The chance of still reaching the target drops from 46.7 % (12 h) to 20 % (24 h) and 16.7 % (48 h); the n of the later cells is 10 and 6.

**Q4 counterfactual time exit — sell everything at T hours after the buy if the first target is not yet reached and the position is still open (1-minute close, fee 0.05 %, slippage 0.1 %):**
| T | changed | avoided loss | gave up profit | **net change (won)** | halves 1st / 2nd | bootstrap 95 % | reached the target later (whipsaw) |
|---|---|---|---|---|---|---|---|
| 12 h | 15 | 80,312 | 55,931 | **+24,382** | −4,292 / +28,674 | −57,756 … +119,299 | 7 |
| 24 h | 10 | 71,966 | 28,743 | **+43,222** | +11,939 / +31,283 | −32,038 … +129,502 | 2 |
| 48 h | 6 | 12,554 | 20,929 | **−8,375** | +7,978 / −16,353 | −39,488 … +20,893 | 1 |
| 72 h | 3 | 4,654 | 811 | **+3,843** | −811 / +4,654 | −1,622 … +12,013 | 0 |
Current app: MA hold expiry after 80 h (3 `HOLD_EXPIRY` exits in this ledger), MarketTrend deadline ≈ 100 h. **T = 24 h is the only rule with net > 0 and the same sign in both halves, but 29,333원 of its +43,223원 is ONE position (ENA, a daily-frame MarketTrend buy stopped at −15 %, −62,500원): without it +13,890원, without the two largest −5,200원; the interval contains zero; a 24 h exit on a day-frame strategy is also inconsistent with its own horizon.** T = 12 h and 48 h change sign between the halves, T = 72 h changes 3 positions.

## (b) Shadow samples (separate; never mixed)
* **Stock shadow trials (n = 241):** all 241 have a first-target sale (the sample is "trials that already sold", so the first target is guaranteed) → Q1 only: median 24.5 h; < 6 h 67 (27.8 %), 6–12 h 0, 12–24 h 51 (49.0 %), 24–48 h 25 (59.3 %), ≥ 48 h 98 (100 %). **Artefact: nothing can be said about the positions that did not reach the target (Q2–Q4 UNVERIFIED).**
* **Coin reference-bar shadow trials (n = 160, total −1,157,108원):** 39 (24.4 %) reached the first target: < 6 h 30 (76.9 %), 6–12 h 5 (89.7 %), 12–24 h 1 (92.3 %), 24–48 h 3 (100 %), median 1.4 h. The other 121 never reached it; their final result: ≥ +3 % 6 (+116,743원), 0 … +3 % 23 (+84,711), −0.5 … 0 % 29 (−31,702), −3 … −0.5 % 33 (−198,911), −8 … −3 % 12 (−196,323), ≤ −8 % 18 (−1,094,857). Here the break-even bin is NOT empty (29) and the big-loss tail is large (30 positions ≤ −3 %, −1,291,180원 = 112 % of the sample's loss) — direction supports the owner's feeling for the reference-bar shadow set (its exits are the shadow recovery rules, not the live engine). Q3–Q4 would need the shadow 1-minute paths (not built): UNVERIFIED.

## Verdict
* "Good ones reach the first target within 1–2 days": **plausible (real fills: 94 % of the reaching positions within 24 h, 97 % within 48 h; reference shadow 92 % within 24 h)** — but it is the tautology of the sample too: positions that stay open longer are mostly the ones that never reached it.
* "The rest exits at break-even or loses big": **big loss yes, break-even not in real fills (0 of 13), present in the reference shadow (29 of 121)** → half supported.
* **Improvement: "채택 불가" for a time exit** — T = 24 h is positive in both halves but carried by one position and zero inside the interval; keep as a hypothesis to retest with 100+ positions and a frame-dependent T (e.g. a multiple of the frame length). C81 (return rules) and this result both say the same: n = 47 cannot separate a rule from two big stops.
