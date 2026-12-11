# Wide screen of the records for profit-improving rules — 2026-12-11 (owner via "1.4.7 이후": D')

Verdict first: **no usable rule found ("없음").** 271 filter hypotheses were tested in three samples; the only results that survive the correction are mechanical (a larger target pays more won per win) or one market day. Nothing here is a finding. Scope limits: after the 12-04 ledger reset the export holds 47 closed coin positions; the 5.1 GB observation DB was NOT opened (restoring it needs 5.2 GB, the session has 2.1 GB free), and no forward results were attached to unfilled candidates (needs ~3,500 public-candle requests; not done).

## 1. What records exist (65-part error export, 2026-12-11 09:02; window 11-19 .. 12-11)
| File | Size | Content (rows) | Period / market | Opened here |
|---|---|---|---|---|
| `stock/ANDROID_RESEARCH_OBSERVATIONS.sqlite3` | 5.1 GB (387 fragments) | stock market observations | stock | **no** (disk), schema unread |
| `coin/base/upbit_paper.sqlite3` (reference-bar wallet) | 1.4 GB | positions 0 after the reset; candidates 445, shadow trials 445 (160 with a result), shadow book path 855,036, shadow 1-minute 621,831, scan decisions 558,932, top-35 snapshots 17,837 / members 747,745, issues 31,725 | coin, 11-20 .. 12-10 | yes |
| `execution_decisions_v074.sqlite3` | 557 MB | `decisions` 966,826 | both | counts only |
| `coin/ma_epoch_v067/upbit_paper.sqlite3` (MA) | 513 MB | positions 36, executions 113, candidates 710, shadow trials 710 (680 `FEATURES_INCOMPLETE_NOT_OBSERVED`, 14 actual, 16 not filled), price path 74,091, fill_quote 113, scan decisions 557,199, issues 136,075 | coin, 11-21 .. 12-11 | yes |
| `stock/ARTITRADE_D.sqlite3` | 814 MB | bars 2.74 M, venue minute bars 457 k, rank snapshots 437,500, signals 3,248, candidate snapshots 3,248 / forward 2,759 / milestones 17,554, stock shadow trials 2,880 / fills 798, v19 orders 944, issues 13,652, audit 41,632 | stock, 11-23 .. 12-11 | yes |
| `market_trend_v043.sqlite3` | 269 MB | `watch_observations` 2,043,781, `latch` 4,010, events 61 | both | counts only |
| `POST_EXIT_HIGH_V053.sqlite3` | 223 MB | cases 1,092, minute path 1,016,649, high history 20,694 | both, 11-20 .. 12-10 | yes (see RETURN_NOT_REACHED) |
| `spread_blackbox_v0104.sqlite3` | 100 MB | `bb_events` 17,178, `bb_samples` 1,503,088 | both | counts only (not linked to outcomes) |
| `market_research_v033.sqlite3` | 38 MB | `score_events` 32,137 (coin 29,436, stock 2,701), band slices 38,287, `trade_scores_v104` 2,535 | both | score at the buy only |
| `stock/PROJECTGMO_V1.0_research.sqlite3` | 38 MB | gmo_flow 269,057, scan 4,971, issues 3,404, candidates 8 | 수급 | yes (errors) |
| `execution_entry_plans_v107.sqlite3` | 0.6 MB | `entry_plans` 431 | both | counts only |
| `phone_buy_evidence_v035.sqlite3` | 0.09 MB | `buy_evidence` 365 | stock | counts only |
| `coin/trend` / `stock/trend` MarketTrend wallets | 0.3 / 0.14 MB | positions 11 / 9, executions 34 / 28 | coin / stock | coin yes |
| `stock/runtime_errors.jsonl`, `runtime_diag_v104.jsonl`, feed health etc. | 17.5 / 1.7 / 4.1 MB | error rows | stock | errors only |

## 2. Method
Three samples with a result in won, features known at the entry only (no future information): (a) **stock shadow trials** with a SELL fill (n = 241; features: the candle's own values — range, body, wicks, volume ratio, proxies, universe rank, target %, entry hour / weekday, frame; 37 features, 126 hypotheses); (b) **coin reference-bar shadow trials** with an estimated P&L (n = 160; 32 features, 109 hypotheses); (c) **coin MA + MarketTrend real fills** (n = 47; market score, score age, spread, book age, bid/ask quantity ratio, fill vs mid, target %, hour, weekday; 11 features, 36 hypotheses). Each feature: skip the lowest third / highest third / below the median / above the median. R26 numbers per rule (gave up, avoided, net change in won), chronological halves (same sign required), permutation p (4,000 shuffles) and the **max-statistic p over all hypotheses of the sample** (corrected for the family). Total tested: 126 + 109 + 36 = **271**. Tools: `tools/artitrade/analysis/explore.py`. Single-variable filters only — **pair combinations were NOT tested.**

## 3. Result
| Sample | n | Total P&L (won) | Hypotheses | Survive (corrected p < 0.05 and same sign in both halves) | Best rule (corrected p) |
|---|---|---|---|---|---|
| Stock shadow trials | 241 | +6,356,396 | 126 | 21 | skip highest-third `range_pct`: net −2,872,800 (corrected p 0.0007) |
| Coin reference-bar shadow | 160 | −1,157,108 | 109 | **0** | skip lowest-third `prior5_return_pct`: net −108,206 (corrected 0.30) |
| Coin MA + MarketTrend real | 47 | −12,112 | 36 | 1 | skip the highest-third weekday (Sunday): net −111,034 (corrected 0.048) |

Top candidate rules (what to skip → net change if skipped; negative = skipping would lose money):
| # | Rule (sample) | Removed | Gave up / avoided (won) | Net (won) | Halves | Corrected p | In the app at entry? | Judgement |
|---|---|---|---|---|---|---|---|---|
| 1 | skip highest-third `range_pct` (stock shadow) | 81 | all winners removed | −2,872,800 | −1,541,307 / −1,331,493 | 0.0007 | yes (candle range) | **artefact:** 240 of 241 trades won, the win in won grows with the target distance, so wide-range / high-target candidates pay more per win; skipping them only removes winners. The opposite reading ("prefer wide range") is also mechanical, not a filter. Sample is biased: only trials that already have a SELL fill (open / unsold trials excluded) |
| 2 | skip highest-third `target_pct` = `target_upside_pct` (stock shadow) | 81 | winners only | −2,746,042 | −1,600,827 / −1,145,215 | 0.002 | yes | same artefact |
| 3 | skip highest-third weekday (coin real) | 20 | 112,386 / 1,352 | −111,034 | −98,594 / −12,440 | 0.048 | yes | **one market day:** all 20 Sunday buys are from 12-06 |
| 4 | skip highest-third `score_age_s` (coin real) | 16 | — | −84,040 | −36,068 / −47,972 | 0.12 | yes (score age is recorded) | not significant |
| 5 | skip lowest-third `prior5_return_pct` (coin reference shadow) | 54 | — | −108,206 | −65,799 / −42,407 | 0.30 | yes | not significant |

**Spread / depth / quantity imbalance / book age (coin real fills, fill_quote):** none of the 11 coin features came close after the correction (best non-weekday: score age, corrected p 0.12); spread_pct, bid/ask quantity ratio, fill vs mid and book age are not in the top list. n = 47 is too small to see anything moderate: UNVERIFIED for the spread black box (`bb_events` 17,178 were not linked to outcomes) and for BTC trend / ATR / listing age / concurrent holdings (not built here).

## 4. Against earlier findings
C12 / C21 (score and hour have no stable effect) — **consistent**; the market-score and hour screens again show nothing consistent in both halves (C78, C77). C30 / C32 style entry-feature effects — **cannot be tested** with these samples (UNVERIFIED). The shadow results are hindsight and not fills.

## 5. What would make a real answer possible
(1) restore the 5.1 GB observation DB on a machine with disk; (2) attach forward outcomes (first of +target / −stop in 5-minute candles) to every candidate, not only to those with a fill (the coin MA candidates have 710 rows but 680 `FEATURES_INCOMPLETE_NOT_OBSERVED`); (3) keep the sell reason and price in the post-exit store; (4) 100+ closed positions per strategy.
