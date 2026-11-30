# ARTITRADE effectiveness-analysis playbook (owner rule R21, 2026-11-30)

**Trigger:** the owner uploads a ledger / export (ANALYSIS_READY.json + ZIP parts, "원장 올려서 효과성 분석", "전략 분석", "최적화", "손실 원인", a question about score / trend / stop / target / filter effects).
**You must, without being told:** (1) read this file, (2) read `FINDINGS_INDEX.md`, (3) skim the section list of `STRATEGY_TUNING_20261130.md`, (4) reuse `tools/artitrade/analysis/` instead of rewriting the analysis, (5) say in the answer which earlier finding the new data **confirms / contradicts / cannot test**, (6) append the new result to a dated research doc and update `FINDINGS_INDEX.md` in the same commit (never only in chat).

## 0. Owner preferences for the answer (Korean, non-programmer)
* Short, plain words, **tables per strategy**; no statistics jargon (say "이긴 비율", "평균 수익률", "건수", not AUC / CI). One table shape for every strategy: 지금 성적 / 돈 잃는 곳 / 돈 버는 곳 / 바꾸면 좋은 것 / 믿을 만한가.
* Always give **n** (건수), say when it is small, and say what is **hindsight** (rule found in the same data). Never claim device or broker verification from CI or from a ledger replay.
* Do not put ledgers, account data, raw logs in the public repository (aggregated numbers and symbols in tables are fine).
* The owner stopped coin MA 5m and the 30m / 60m reference-bar strategies (stock and coin) on 2026-11-30; analyse them only to say "if resumed", and keep the remaining strategies in front.
* Strategy names: 코인/주식 MA, 기준봉(reference bar; stock AT = `NL1118` exit policy on AT entries), 마켓트렌드, 수급(GMO), 종가베팅(CW).

## 1. Data you get from an export (restored with `tools/artitrade/analysis/load.py`)
| What | Where in the restored tree |
|---|---|
| stock AT (reference bar) | `stock/ARTITRADE_D.sqlite3`: `positions`, `executions`, `signals` (+`features` JSON), `candidate_forward`, `nl1118_reference_positions.intent_json` (stop / first / second / trail / `entry_ctx` with trend, MA, `market_score`, `rr`), `bars` (1m,5m,30m,60m,day), `venue_minute_bars` (NXT / KRX minutes) |
| coin reference bar | `coin/base/upbit_paper.sqlite3` (`positions`, `executions`, `nl1118_reference_positions`, `coin_trade_entry_evidence`) |
| coin MA | `coin/ma_epoch_v067/upbit_paper.sqlite3` (`positions`, `ma_v067_positions.state_json`: `market_score_at_buy`, `buy_size_factor`, `rr_size`, `hard_stop`, `exit_intents`, `entry_ctx`) |
| MarketTrend | `coin/trend/market_trend_wallet_v054.sqlite3`, `stock/trend/...` (`positions.payload`: target1, `nl1118_stop`, `nl1120_stop_price`, `entry_ctx`) |
| stock MA | `stock/MA_EPOCH_V067/STOCK_MA_ENGINE_V1/ma_paper.sqlite3` (few trades so far) |
| market score history | `market_research_v033.sqlite3` `score_events(market,ts,score,band,meta)` (coin −31.6..+48.5 in the 11-18..11-30 window; stock −86.9..+85.8, sessions REGULAR / AFTER_HOURS) |
| post-sale high | `POST_EXIT_HIGH_V053.sqlite3` (0.9.2: guarded, compact; older exports may have a damaged header, see `post_exit_store_v092.repair_header`) |
| **fill quote / spread (new in 0.9.2)** | table `fill_quote_v092` in each wallet DB: bid, ask, qty, spread_pct, mid, fill_vs_mid_pct, book_age_ms, market_score, score_age_s, score_session. NULL = not recorded; exports from app < 0.9.2 have none |
| exchange candles | NOT in the export for coin positions: fetched from the public Upbit API (`fetch*.py`, proxy rules apply) |

## 2. Standard definitions (keep them, so numbers stay comparable)
* **Winner groups:** `W` = first target reached (a SELL reason with UP_FIRST / TP1 / AFTER_FIRST / AFTER_SECOND / TP2); `S` = stop-type exit before the first target (LOOKBACK_LOW_CLOSE_STOP, REFERENCE_HARD_STOP, STOP_15PCT); `M` = NL1118_MARKET_SCORE_MINUS_10.
* **ATR10** = mean of (high − low) / close over the 10 completed daily candles before the entry day (Upbit day = 09:00 KST); threshold 10 %.
* **Trend** = `entry_ctx.trend` of the position (strategy frame: close > MA20 > MA60 and MA20 above 5 bars ago = UP, mirror = DOWN, else SIDEWAYS); **long-term trend** = same rule on the symbol's daily candles; market long-term trend = BTC daily MA20/60/120.
* **Fibonacci depth** = (30-day high − entry) / (30-day high − 30-day low); levels 0, .236, .382, .5, .618, .786, 1.
* **Planned risk-reward** = first target % / (1 − stop / entry); stock AT sizes the buy by it (RR_SIZE).
* **Overlay simulations** replace the SELLs after a trigger by a sale at the trigger price (fee 0.05 % a side coin, 0.215 % stock sell cost) and compare with the actual SELLs of the same positions; ties inside one minute are resolved conservatively (stop first). They need **1-minute candles of the position window** (`fetch.py` / `fetchpre.py`).
* **Honesty checks every time:** n per cell; chronological first / second half; permutation or bootstrap interval for any difference you call real; say if the cell is dominated by one market day (clusters: 11-24 evening, 11-25).

## 3. Pitfalls found in the first study (do not repeat)
1. **Stale score:** stock evening NXT entries of 11-23..11-27 carried the 15:28 score because the app was older than 0.6.4. Check the app version of the export and `score_events.meta.session` before trusting an evening score; from 0.9.2 `fill_quote_v092.score_age_s / score_session` say it directly.
2. **Bar-based simulations are not the live engine:** a 1-minute-bar replay of the staged exit (trailing winners) did NOT reproduce the actual ledger (+38k actual vs +0.5k..20k simulated), so never use it to tune the trailing stop; the stock-AT return-to-entry replay reproduced 29 of 34 positions within 0.3 %p and is usable for relative comparisons.
3. **Time-based exits beat score-based exits for coin MA 5m** (1h/2h/4h exits +83k..+122k vs score exit +100k): a score rule must be compared with a plain time rule before it is called a score effect.
4. **Entry-score effects mostly vanish** once you compare the same strategy and trend; whole-market effects (BTC) are about next-day reversal, not hours.
5. **Same-minute data:** `bars` holds KRX; NXT evening minutes are in `venue_minute_bars` (venue label may read `KRX`).
6. A hit rate of 100 % on 3–10 trades is a candidate, not a result. The owner's regime was a falling market (BTC −6 % over the window, long-term trend DOWN every day): effects in rising markets are untested.

## 4. Order of work (token-minimal)
1. `python3 tools/artitrade/recurrence_check.py <words>` (R19) and read `FINDINGS_INDEX.md`.
2. Restore the export (`unzip` parts into one folder; repair a damaged `POST_EXIT_HIGH` header with `post_exit_store_v092.repair_header` if you need it). `export ARTITRADE_LEDGER_ROOT=<folder> ARTITRADE_ANALYSIS_WORK=<scratch>`.
3. Re-run the relevant toolkit scripts (see `tools/artitrade/analysis/README.md`) on the NEW export; compare with the numbers in `FINDINGS_INDEX.md`.
4. Answer in the owner's table shape (§0); write the dated section into `docs/artitrade/research/STRATEGY_TUNING_<date>.md` (or a new dated file) and update `FINDINGS_INDEX.md` (status column: CONFIRMED_AGAIN / CONTRADICTED / NEW / UNTESTED).
5. Policy changes only after the owner approves; then follow R14 / R19 / R20 and the release flow in `AGENTS.md` and `USER_STANDING_RULES.md`.
