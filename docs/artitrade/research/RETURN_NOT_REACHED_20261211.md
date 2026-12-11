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
