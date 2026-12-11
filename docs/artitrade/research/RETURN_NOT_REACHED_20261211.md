# Dip → back to the buy price → first target never reached (coin MA 30m), 2026-12-11

Owner question (via the "1.4.7 이후" session). Source: error-history export 2026-12-11 09:02 (65 parts), `coin/ma_epoch_v067/upbit_paper.sqlite3` (36 closed positions, entries 2026-12-04 .. 12-11, all 30m, target +3 %) with `coin_trade_price_path` (5-minute low/high buckets of the hold). Restore by `analysis/bundle_index.json` fragments, read-only.

## What can and cannot be answered (read first)
* **All ledgers were reset on 2026-12-04 23:13 (`A_LEDGER_RESET_EXCEPT_GMO_V114`, deleted: coin MA 198 positions, coin reference 96, stock AT 39, stock MA 1).** This export therefore holds **only 36 closed coin positions** (coin MA 30m); stock AT 0, 수급(GMO) 0 closed, stock MA 0, coin reference 0. Stock numbers: **UNVERIFIED (n = 0)**. The older studies (S1/S2 etc.) came from exports taken before the reset.
* Definitions (one line): *loss interval* = a bucket low at or below entry × (1 − X); *returned* = a LATER bucket high ≥ entry price; *first target reached* = a first-target sale exists or a bucket high ≥ target inside the hold (entry → last sale); *drop before return* = lowest bucket low from the first dip to the return, as % of entry. Noise threshold X is shown at 0 / 0.5 / 1 / 2 / 5 % because at X = 0 the price just flickers around the entry price.

## Question A — coin MA 30m, n = 36 (hindsight descriptive, no rule tested)
| X (dip depth) | positions with a loss interval | returned to entry | returned but first target NEVER reached | share of all 36 | share of the positions with a loss interval |
|---|---|---|---|---|---|
| ≥ 0 % | 36 | 36 | 9 | 25.0 % | 25.0 % |
| ≥ 0.5 % | 30 | 29 | 8 | 22.2 % | 26.7 % |
| **≥ 1 %** | **19** | 18 | **8** | **22.2 %** | **42.1 %** |
| ≥ 2 % | 15 | 12 | 6 | 16.7 % | 40.0 % |
| ≥ 5 % | 8 | 6 | 3 | 8.3 % | 37.5 % |

At X = 1 %: 8 positions (VANA −5.7 %, SAHARA −2.4 %, LINK −1.0 %, ONDO −3.7 %, O −2.4 %, ADA −1.1 %, DOGE −3.4 %, XLM −1.2 % = max drop before the return). **Average 2.61 %, median 2.4 %, max 5.7 %**; by max drop: < 2 % 3 positions, 2–3 % 2, 3–5 % 2, ≥ 5 % 1. After the return all 8 ended below the buy price: 4 look-back-low-close stops, 3 hold expiries (80 h), 1 −15 % stop. For comparison, the 10 positions that dipped ≥ 1 %, returned AND reached the first target dropped on average 2.26 % (median 1.8 %) before the return, so depth alone does not separate them. One more position (NCT, −4.1 %) never returned. Stock: UNVERIFIED (no closed stock positions in this export). By strategy/time frame: only coin MA 30m exists here, no split possible.

## Question B — coin MA, bought price reached, sold back at the buy price before the first target
* **In this export: 0 of 36.** No sale has the reason `MA_V065_UP_PRE_FIRST_ENTRY_RETURN` / `PRE_FIRST_ENTRY_RETRACE`; the 13 "entry +1" exits (`UP_AFTER_FIRST_ENTRY_PLUS_1`) happen AFTER the first-target sale, so they are not this case.
* **Older cases (11-20 .. 12-04): UNVERIFIED.** `POST_EXIT_HIGH_V053.sqlite3` keeps 1,092 cases (coin MA 397 confirmed fills) but no exit reason and no exit price, and its stored high history / minute path begins days after the exit (compact store), so a "return exit" cannot be separated from other sales; the executions that name the reason were deleted by the 12-04 reset. Tracking window of the store: 120 h after the exit; coin MA 5m 146 of 254 cases EXPIRED_NO_OBSERVATION (no tracking) — a probability from it would be biased anyway.
* So: histogram "4 %: 4 cases, 7 %: 1 case …", the mean, and the probability that the post-sale high reaches the position's OWN first target **cannot be given from this data**. To answer it: the sale reason and price must stay in the post-exit store (a one-line addition in the post-exit writer) and 20+ such exits must accumulate.

## Against earlier findings
* S2 (stock AT, older export): after 29 return-to-entry exits 24 reached the first target later (median ~50 h, median low −3.2 %) — a different population (exit AT the buy price, stock, before the reset); **cannot be tested again here (UNVERIFIED)**.
* C6 (coin MA 30m/60m, 13 trades, extra stops all lose): consistent in direction — here 8 of 18 returned positions still ended below the buy price, but n = 36, one week, falling market (hindsight; do not turn into a rule).

## Addendum (same day, owner follow-up): how fast the price came back to the buy price — coin MA 30m, n = 36
Definition: *return* = the start of the first 5-minute bucket after the first dip of depth X whose high is ≥ the buy price (resolution 5 min); *low point* = the lowest bucket low between the first dip and that return (a deeper fall AFTER the first return is not counted here); days = hours / 24. Groups: "hit" = reached the first target later, "miss" = never (see above).

| X (dip) | group | n | buy → return, median / mean / max | low point → return, median / mean / max | distribution buy → return (<0.5 d / 0.5–1 / 1–2 / 2–3 / ≥3 d) |
|---|---|---|---|---|---|
| ≥ 0.5 % | hit | 21 | 0.0 / 0.0 / 0.2 d (0.1 / 0.5 / 5.1 h) | 0.0 / 0.0 / 0.2 d (0.1 / 0.3 / 3.7 h) | 21 / 0 / 0 / 0 / 0 |
| ≥ 0.5 % | miss | 8 | 0.0 / 0.0 / 0.1 d (0.2 / 0.3 / 1.4 h) | 0.0 / 0.0 / 0.0 d (0.1 / 0.1 / 0.2 h) | 8 / 0 / 0 / 0 / 0 |
| ≥ 1 % | hit | 10 | 0.0 / 0.1 / 0.2 d (0.9 / 1.4 / 5.1 h) | 0.0 / 0.0 / 0.2 d (0.4 / 0.8 / 3.7 h) | 10 / 0 / 0 / 0 / 0 |
| ≥ 1 % | miss | 8 | 0.1 / 0.2 / 0.7 d (1.2 / 4.1 / 17.0 h) | 0.0 / 0.1 / 0.3 d (0.3 / 1.5 / 7.5 h) | 7 / 1 / 0 / 0 / 0 |
| ≥ 2 % | hit | 6 | 0.1 / 0.2 / 0.5 d (3.1 / 4.8 / 12.2 h) | 0.0 / 0.1 / 0.3 d (0.4 / 1.7 / 8.3 h) | 5 / 1 / 0 / 0 / 0 |
| ≥ 2 % | miss | 6 | 0.3 / 0.3 / 0.7 d (6.4 / 6.9 / 17.0 h) | 0.1 / 0.1 / 0.3 d (1.2 / 2.2 / 7.5 h) | 5 / 1 / 0 / 0 / 0 |
| ≥ 5 % | hit | 3 | 0.4 / 0.3 / 0.5 d (9.8 / 8.2 / 12.2 h) | 0.0 / 0.1 / 0.3 d (0.5 / 3.0 / 8.3 h) | 2 / 1 / 0 / 0 / 0 |
| ≥ 5 % | miss | 3 | 0.7 / 0.6 / 1.2 d (17.0 / 15.0 / 28.0 h) | 0.1 / 0.1 / 0.3 d (1.7 / 3.3 / 8.3 h) | 1 / 1 / 1 / 0 / 0 |

* **Every position that returned did so within 1.2 days of the buy (none ≥ 2 days) and within 0.3 days (8.3 h) of its low point; in days with one decimal almost every cell reads 0.0 – 0.3, so hours are given in brackets.** The all-positions table (hit + miss) is the sum of the two rows per X.
* One-line judgement: the "miss" group returns somewhat later (buy → return median 1.2 h vs 0.9 h at X ≥ 1 %, 6.4 h vs 3.1 h at X ≥ 2 %, 17.0 h vs 9.8 h at X ≥ 5 %) but the groups overlap and **n < 10 in every cell except X ≥ 0.5 % (n = 21 / 8) — recovery speed is NOT a usable separator (WEAK, hindsight, one week, falling market).**
* UNVERIFIED: stock and 수급 (no closed positions after the 12-04 reset); returns that happened after the last sale are not seen (the path is cut at the last exit).


## Correction (same day, owner): time from the LOSS EXIT until the price came back to the buy price — coin MA, all strategies/markets available
Question: for every closed position sold BELOW the buy price, how long after the exit did the high first reach the buy price (window max 168 h)? Definition: *return* = first public Upbit 5-minute candle that STARTS after the exit with high ≥ buy price (the candle containing the exit is not used, no look-ahead); tool `tools/artitrade/analysis/lossreturn.py` (reads the coin MA wallet read-only + public candles; max rise = highest 5-minute high after the exit vs the exit price, up to now). The earlier "buy → return" addendum above answered a different question.

**Scope / limits (UNVERIFIED parts):** loss exits in this export = **9** (all coin MA 30m; stock AT, 수급 (GMO), stock MA, coin reference have **0** closed positions after the 2026-12-04 reset; the older exits are deleted from the ledger and `POST_EXIT_HIGH` keeps neither exit price nor reason). **No position has the full 168 h yet** (exits 1.6–83 h before the export-time query, the price path is the PUBLIC candle path, not the engine's sampled path; ledger `coin_trade_price_path` ends 12-11 00:00 and differs: it gave SAHARA 1.8 h vs 0.2 h here). So "not returned" = **still observing**, not a final miss.

| Result | n |
|---|---|
| loss exits | 9 |
| returned within the window so far | 2 (22.2 %): SAHARA 0.2 h, NCT 21.1 h (median 10.7 h, mean 10.7 h, min 0.2 h, max 21.1 h; n < 10) |
| not yet returned (observed 1.6 .. 83.2 h) | 7 (77.8 %) |
| distribution of the 2 returns | < 1 h: 1 · 1–3 h: 0 · 3–6 h: 0 · 6–12 h: 0 · 12–24 h: 1 · 1–3 d: 0 · ≥ 3 d: 0 · not returned (still observing): 7 |

| By exit reason | n | returned | not yet |
|---|---|---|---|
| 룩백저가종가 손절 (look-back low close stop) | 5 | 1 (NCT 21.1 h) | 4 (O 24.0 h, XLM 11.1 h, ADA 1.6 h, DOGE 2.1 h observed) |
| 보유만료 (hold expiry, 80 h) | 3 | 1 (SAHARA 0.2 h) | 2 (LINK, ONDO 25.6 h) |
| −15 % 손절 | 1 | 0 | 1 (VANA, 83.2 h observed; highest 5-minute high 894 won = 99.2 % of the buy price 901 won) |

| By exit depth (exit price vs buy price) | n | returned |
|---|---|---|
| ≥ 0.5 % below | 9 | 2 |
| ≥ 1 % | 9 | 2 |
| ≥ 2 % | 8 | 1 (NCT) |
| ≥ 5 % | 2 (VANA −15.1 %, O −9.1 %) | 0 |

**All 9 cases** (every case is the full position exit; times KST; return price = the 5-minute high reached the buy price):

| Coin | Frame | Buy price | Exit price (vs buy) | Exit time | Exit reason | Return (time / hours after exit) | Max rise after exit (vs exit price) |
|---|---|---|---|---|---|---|---|
| VANA | 30m | 901원 | 765원 (-15.1%) | 2026-12-07 22:50 | -15% 손절 | 미복귀(관측 83.2시간) | 16.9% |
| SAHARA | 30m | 5.1원 | 5.03원 (-1.4%) | 2026-12-09 21:59 | 보유만료(80h) | 2026-12-09 22:10 / 0.2시간 | 3.4% |
| LINK | 30m | 10490원 | 10150원 (-3.2%) | 2026-12-10 08:29 | 보유만료(80h) | 미복귀(관측 25.6시간) | 0.8% |
| ONDO | 30m | 323원 | 312원 (-3.4%) | 2026-12-10 08:29 | 보유만료(80h) | 미복귀(관측 25.6시간) | 1.0% |
| O | 30m | 1188원 | 1080.2979원 (-9.1%) | 2026-12-10 10:03 | 룩백저가종가 손절 | 미복귀(관측 24.0시간) | 2.0% |
| NCT | 30m | 8.88원 | 8.51원 (-4.2%) | 2026-12-08 11:55 | 룩백저가종가 손절 | 2026-12-09 09:00 / 21.1시간 | 12.2% |
| ADA | 30m | 174원 | 169원 (-2.9%) | 2026-12-11 08:30 | 룩백저가종가 손절 | 미복귀(관측 1.6시간) | 0.6% |
| DOGE | 30m | 66.8원 | 63.9원 (-4.3%) | 2026-12-11 08:00 | 룩백저가종가 손절 | 미복귀(관측 2.1시간) | 0.9% |
| XLM | 30m | 166원 | 160원 (-3.6%) | 2026-12-10 23:00 | 룩백저가종가 손절 | 미복귀(관측 11.1시간) | 1.9% |

One-line judgement: with n = 9 and ≤ 83 h of watching, 2 of 9 loss exits came back to the buy price (0.2 h and 21.1 h); the deep exits (−15.1 %, −9.1 %) did not (VANA reached 99.2 % of the buy price). Not a result yet: re-run `lossreturn.py` after 168 h and after 30+ loss exits (R21: C74 = OPEN, WEAK).
