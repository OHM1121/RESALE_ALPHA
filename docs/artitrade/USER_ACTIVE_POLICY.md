# ARTITRADE — Dated User-Authorized Active Requirements

Last reconciled: 2026-11-19. This chronological history is authoritative
for resolving user requests; do not silently replace a rule merely because
a new instruction appears different. Cross-check original
`NEW LEGACY(11.18).xlsx` and its exact source rows when changing strategy logic.

## 2026-11-18: NEW LEGACY (11.18) workbook received; primary strategy specification
- **Stock AT/reference and coin reference** buy only when the current signed
  stock/coin market score is **strictly above 0 at the actual BUY**; the
  candidate may have been detected under a negative score. An observed trade
  price hitting the limit while score <=0 must **NOT** create a BUY.
- AT must use original eligible reference candle, +2%/+3%/+3.5%/+4% frame
  TP1 (30% of original shares), respective second-stage +2%/+2%/+2.5%/+3%
  TP2 (35% of original), original reference-range downside and score<-10
  and holding expiry/rebound exit rules. Verify the source workbook if any
  numerical condition is modified.
- **Stock/coin MA** buy only the verified upward transition of MA120 slope,
  with MA5,10,20,60 all below MA120 and their slopes upward. 5m=48h,
  30m=80h, 60m=120h, daily=15 days; -15% hard stop. Retire older completed
  bearish-bar/next-open automatic MA entries.
- **Stock/coin MarketTrend** only 30m,60m,daily. RSI20<=30 initiates a
  24h watch; Bollinger 20/1.5 center slope strictly (-20,+30), genuine middle
  touch and TOP50; -15% hard stop; original workbook TP1/TP2/trailing and
  duration. Never revive retired Trend 5m.
- On confirmed eligible BUY, **prepare original-quantity 30% TP1 and 35%
  TP2 immediately**. Preplanned PAPER rows are not exchange-submitted LIMIT
  orders; never claim actual broker posting without a native authenticated
  broker order ID and ownership proof. Ordinary stop/trailing continues on
  original verified quotes. Re-place stock orders at next eligible session
  if and only if an actual broker-order path is separately authorized and
  implemented.

## 2026-11-19: Explicit strategy-scope exception
- New workbook/purge rule changes apply only to **stock AT, stock MA,
  stock MarketTrend, coin reference, coin MA, coin MarketTrend**.
- **GMO/수급매매 and CW/종가베팅 are expressly excluded.** Their existing
  original strategy BUY/SELL policies, wallets, pending/orders, sources,
  filters, history, research, realized/unrealized P&L and UI evidence
  must be preserved.
- Any shared feed, lock, scheduling or history repair must test for
  cross-strategy regressions; never change GMO/CW buy/sell thresholds in
  order to fix AT latency.

## 2026-11-19: Existing old LEGACY holdings and historical PAPER trades
- Earlier direction: temporarily freeze legacy holdings; new buys only
  follow NEW LEGACY. This was superseded later the same day by the
  following *explicit deletion instruction*.
- Current overriding instruction: remove **proven old-rule PAPER**
  buys/sells, related positions, historical executions, P&L,
  pending/order/related research from affected non-GMO/CW strategy
  ledgers so that they no longer appear in ordinary active history,
  without rewriting or erasing broker-real orders and without damaging
  NEW LEGACY-verified fills. Reverse cash and realized P&L from original
  native receipts. Unknown historical/broker provenance must fail closed
  and be reported as PARTIAL rather than fabricating cash.
- Do not edit private historical ZIP/SQLite user exports in a public repo.
  Keep independent owner audit and signed-migration integrity protocol.

## 2026-11-19: Additional explicit PAPER-only invalid-exit cleanup authorization
- The user additionally authorizes removing an individually **proven invalid
  NEW LEGACY PAPER** cycle from active holdings, executions, P&L, research and
  ordinary UI when a genuine NEW LEGACY sell should have executed but a
  confirmed software malfunction prevented the native PAPER sell.
- This is an explicit narrowly scoped exception to the earlier preservation
  of genuine NEW LEGACY receipts. It does NOT authorize deleting all new
  positions, erasing an otherwise valid BUY, or reclassifying missing
  metadata as an old-rule trade. For historical SELL failure, prove a
  verified post-BUY trade sequence, actual executable contemporary bid/depth,
  correct sell stage, original wallet/native sell decision, and error/absence
  of receipt. Historical candle highs or ticker-only price touches are not
  sufficient evidence that SELL liquidity existed.
- Before any such cleanup, keep a *private* independent immutable forensic
  record, original-wallet backup, exact rollback witness and cash/realized
  reversal; reconcile duplicate/partial fills, restarts and linked research.
  Unknown provenance or REAL/broker orders remain protected and PARTIAL.
  No retroactive synthetic SELL and no private trade data in this public repo.
- No on-device per-position delete is claimed without the actual private
  source wallet and event evidence. This dated authorization alone is not
  evidence that a device cleanup has executed. GMO/CW owners remain excluded.

## 2026-11-19: Holdings screen layout
- In the holding-card **left rectangular badge**, show actual timeframe
  `5분`, `30분`, `60분`, `일봉` rather than `보유`. Remove redundant
  timeframe after the stock/coin name.
- GMO/CW without a factual candle timeframe may show grounded `수급` or
  `종가` source labels, not fabricated minute frames. The order/SELL
  badges and strategy logic are unaffected.

## 2026-11-19: Highest-priority stock pending-to-BUY correction
- An eligible AT or MA BUY must flow from eligible original candidate,
  genuinely fresh official 5m parent/reference and exchange stock tick +
  appropriate venue orderbook, score>0 when applicable, wallet
  authorization, native transaction and confirmed original BUY receipt.
- An **unavailable/negative/stale** market score, missed official candle,
  delayed exchange trade or unavailable bid/ask is not grounds to fabricate
  a fill or skip safety. But prevent avoidable processing latency, invalid
  source/queue coupling and starvation; record exact reason per attempted
  candidate. No retrospective order book fill.
- A CI-only simulation proves regression coverage, **not** real Android
  device, LIVE broker or actual future market session.

## 2026-11-19: Numeric-only version identifiers
- Android `versionName`: strictly numeric dot-separated, e.g. `0.0.13`.
- Delivered APK filename and GitHub release tag: `0.0.13.apk`, `0.0.13`.
- Do NOT append `FIX`, `TEST`, dates, v-prefix, descriptive text or
  other characters to user-facing *version identifiers*. Internal issue
  titles, build job names and human-readable release notes are not app
  version identifiers.
- Keep existing install package, signing certificate and monotonic
  integer versionCode so app can upgrade in place.

## 2026-11-19: Collision-warning procedure for ALL future agents
1. Read current request and compare its changes against every dated active
   rule above and the full original workbook, including indirect changes
   from shared data sources, execution, history, UI and ledger reset.
2. If a collision is expected, **before changing the conflicting behavior**
   respond in Korean with: **기존 기준 설정일**, **기존 기준**,
   **충돌하는 신규 지시**, **예상 결함(affected strategy + source/wallet/
   misfill, missed fill or missing P&L)**, and the precise user choice
   needed to supersede/retain. State concrete settings, not generalities.
3. Preserve the existing active rule until the user explicitly confirms a
   replacement after hearing the consequence. Newer chat text with
   ambiguous intent is not automatic supersession.
4. When a user explicitly supersedes a rule, append a new dated entry here,
   preserving the historical entry and identifying what changed. Update
   `AGENTS.md`, version issues, dependency graph and targeted regression
   tests. Never conceal a conflict by modifying test expectations.

## 2026-11-19: Permanent chat handoff and GitHub dual-publication instruction
- Every time the user requests an ARTITRADE handoff, show the **complete document directly in the assistant's answer, with copy control**, and save the identical sanitized Markdown during that work in GitHub.
- Keep two markdown paths: a new dated archive under docs/artitrade/handoffs/ and the refreshed docs/artitrade/HANDOFF_LATEST.md. Commit to the current source branch and default main so the latest handoff can be found regardless of source/main divergence. Verify commit IDs and link them in the response; report a failed write instead of inventing an upload.
- Do not automatically enter any text into the user's ChatGPT message/input/composer box, do not prefill it and do not automatically submit follow-up chat turns, even if the text is a handoff or a link. Only answer-side copyable text and verified GitHub files.
- Keep handoffs up-to-date on release SHA, CI, version, APK, open errors, exact strategy/wallet policy, original provenance and device-verification status; no personal on-device private data in public GitHub. Archive revisions rather than replacing prior dated copies.

## 2026-11-19: Original eight-wallet stable position identifiers
- A durable, globally unique position UID covers active and completed original
  positions in stock AT/MA/GMO/CW/Trend and coin Reference/MA/Trend.
- A UID is namespaced by verified epoch + original owner-wallet + immutable
  original native position ID/BUY receipt. Original source primary keys,
  execution foreign keys, strategy policies and cash remain unchanged.
- Fills without an independently verified source-position relationship are
  marked UNLINKED_EXECUTION, never assigned a fabricated BUY or joined by
  ticker alone. Missing provenance is a visible error, not a blank screen.
- Historical rows are indexed read-only from original native SQLite; newly
  recorded rows gain identifiers from the same source evidence, including after
  restart. Sidecar failures must not block genuine SELL or hide original balances.

## 2026-11-19: Specifically authorized one-cycle CFG exception
- User explicitly authorizes deleting exactly ONE earlier reported KRW-CFG
  coin MA 5-minute PAPER position with malfunctioning SELL, notwithstanding
  unresolved historical book-liquidity proof. This exception does not apply
  to another CFG entry, other frame, other owner, live/broker or other ticker.
- Require a unique historical original position with native source BUY proof,
  exact pre-incident entry time and unsold original MA state; ambiguity skips
  rather than deletes. Restore native PAPER cash, realized P&L and linked
  history, back up and rebase independent witness before trading starts.
- Never claim a real phone position was erased or IDs were already indexed
  solely because a synthetic CI suite or Android APK built. Record exact
  DELETE_ONE / SKIPPED result privately on the phone.


## 2026-11-19: Visible and verified native preload on a new UI entry
- Show the existing source-data verification screen again on every new
  Activity entry even when the existing service is already healthy; do not
  create a second Kiwoom/Upbit login, reset original candles, duplicate
  market subscriptions or interrupt held-position SELLs.
- Preserve original mandatory native preflight: verified closed bars (including
  missing/reconnect newest parent), verified exchange ticker/0B and genuine
  executable bid/ask book/0D, market trend RSI20/MA frame coverage and original
  eight wallet ledger integrity. Historical REST bars must never create fills.
- Show evidence-count-based 0..100% and measured ETA. Unknown/stalled progress
  must be labelled 'cannot estimate', not an invented deadline or false 100%.
  The existing 40-second bounded UI escape remains: an outage/holiday cannot
  block all holdings/UI indefinitely, while missing checks stay visible and
  original background recovery continues. UI dismiss is not trading readiness.
- Actual venue quote, orderbook and official bar source provenance must be
  preserved. Coin UPBIT_CLOSED from original REST verified completed candles
  is accepted after high/low/close and timestamp validation; stale newest
  completed coin candles remain missing.

## 2026-11-19: MarketTrend native BUY cost/returns source
- For stock and coin MarketTrend, show each original MT54 position's committed
  BUY execution entry price, quantity, source execution ID and source-position
  matched SELL net PnL and realized % across holdings, executions and research.
  Calculate SELL return from original confirmed buy unit price and proportional
  original buy fee, never inferred candles or symbol-only joins.
- For stock Trend holdings lacking fresh 0B display, source SQLite saved MARK
  may be shown only if clearly labelled LAST SAVED (NOT LIVE/EXECUTABLE).
  Never substitute this for native quote/book SELL permission or broker fill.
- No changes to the original trend 30m/60m/day entry rules, original broker
  live/PAPER fill ownership, GMO/CW wallets or cash accounting; old Trend 5m
  entry remains retired, and legacy held 5m SELL recovery stays available.

## 2026-11-20: MarketTrend entry condition 2 superseded by workbook sheet `11.20` (issue #114)
- **Source:** user-provided `NEW LEGACY(11.18)_rev1.xlsx`, sheets `11.19` vs `11.20`. The only red-marked change is the stock+coin MarketTrend second buy condition. The workbook file itself is not stored in this public repository.
- **Superseded (kept above, dated 2026-11-18):** Bollinger(20,1.5) MIDDLE slope strictly (-20,+30) degrees and a genuine live price reaching the MIDDLE line.
- **Now active:** slope strictly (-15,+20) degrees AND the just-COMPLETED bar closes strictly ABOVE the Bollinger MIDDLE. RSI20<=30 watch (24h), 30m/60m/day only, TOP50 candidates, -15% hard stop, holding periods and every sell rule are unchanged. GMO/CW/AT/MA are not affected.
- **Scope:** stock and coin MarketTrend, new BUYs only. Existing holdings keep their exits. `entry_signal_policy` stays `NL1118_RSI20_24H_BOLL_20_1_5` (the purge guard identifies protected NEW LEGACY positions by it); the new rule is recorded as `entry_rule=NL1120_BAR_CLOSE_ABOVE_BOLL_MID`.
- **Interpretation recorded as an assumption (INFERRED):** "the bar formed at that time closes above the MIDDLE" = a completed bar; only bars that ended after the RSI watch began qualify; equality is not "above"; the signal is valid right after that bar and the BUY still needs a fresh verified quote/book, fees, slot and wallet fill. Ask the user to confirm if the intended reading is the forming bar's current price instead.
- **Observed but NOT applied:** in the MA cell the sentence "remove the older five-MA-down / long-bearish-bar trades; only case 1 is the MA strategy" disappeared in `11.20`. It is not red-marked and was already in force, so MA behaviour is unchanged.
- **Verification:** SOURCE_FIXED + local regression only (`test_nl1120_trend_close_above_mid.py`); not CI, not device.

## 2026-11-20: Stock MarketTrend universe and unaffordable AT pending orders (issue #117)
- **Owner decision 1 (supersedes, for STOCK only, the 2026-11-18 "MarketTrend watches TOP50 instead of TOP35"):** the trading-value TOP50 list applies to **COIN only**. Stock MarketTrend uses exactly the symbol universe of the reference-bar (AT) strategy (`LivePaperRunner.krx_market_map`: top-N per market by trading value, ETF/ETN excluded, plus pinned holdings). Coin MarketTrend is unchanged (TOP50 by 24h trading value).
- **Owner decision 2 (answers the open question in issue #115):** a stock AT pending order whose one-share cost (limit price plus buy fee) is above the per-symbol budget (timeframe seed / max positions) is **excluded from "buy pending"**, with a recorded reason, instead of staying pending until it expires. Raising the budget later affects new references only.
- **Not changed:** every buy/sell rule, the signed-market-score gate for AT/reference, the 3 s quote freshness, depth and fee checks, holdings, cash and the budget itself.
- **Known effect to watch:** the stock MarketTrend candidate list grows from 50 per market to the AT universe (up to about 200 symbols), so history/RSI work per cycle grows. Not measured; DEVICE_VERIFIED=false.

## 2026-11-20: Market score gates ONLY the reference-bar (AT) strategy (owner statement, issue #118)
- **Owner statement:** besides the reference-bar strategy, where the signed market score is a buy condition, stock MA and stock MarketTrend must buy; the market score must not stop them.
- **State in code (verified 2026-11-20):** the signed-score gate (`at_market_score_gate_v107`, `reference_1118_runtime.buy_d19/buy_legacy/buy_coin`) wraps only the stock AT BUY functions and the base coin reference-bar BUY. Stock MA (`ma_v067_stock_runtime`) and MarketTrend (`market_trend_1118_runtime`, `market_trend_runtime_v043`) contain no score gate. Pinned by `test_r010_market_score_scope.py`.
- **Why they still did not buy (0.0.18 history, issue #118):** missing fresh ticks for the candidates (about 90 % of audited MA candidates on 2026-11-20 09-15h; fixed in 0.0.20/0.1.0, not yet seen in market hours), history gaps at session start, and the strict entry rules themselves. A replay of the 11.20 Trend rule on the stored 30m/60m/day bars of 2026-11-19/20 finds only about 6 theoretical entries (30m) in two days.
- **Not changed:** any MA / Trend entry rule. Loosening them is an owner decision.


## 2026-11-20: Workbook sheet `11.20(2)` — MA / MarketTrend stop-loss and entry (issue #120)
- **Source:** user-provided `NEW LEGACY(11.18)_rev1.xlsx`, sheet `11.20(2)` versus `11.20(1)`. Blue text = delete, red text = add (rule R6). The workbook is not stored in this public repository.
- **기존 기준 설정일 / 기존 기준:** 2026-11-18 workbook, kept by rev1 (2026-11-19/20): MA and MarketTrend exit before the first target when the entry-signal candle LOW was touched and a later completed bar closed below it. Also 2026-11-20 (#114): MarketTrend buys when the completed bar closes above the Bollinger MIDDLE with slope (-15,+20) during the 24 h RSI watch.
- **새 지시와 충돌하는 부분:** (a) that low-touch/close-below exit is deleted (blue) for MA and MarketTrend; (b) MarketTrend may buy only on the FIRST completed bar closing above the MIDDLE after RSI<=30 (the old rule accepted any such bar during the 24 h watch).
- **예상 결함 / 영향:** positions opened before 0.1.2 keep the exit they were bought under (new rule: new BUYs only); a new position with fewer than 20 completed bars of history gets no lookback stop (only -15% and expiry protect it); the first-close rule makes MarketTrend entries rarer; MA stop fires on a completed-bar close, so a gap-down inside a bar is exited only after that bar ends.
- **Now active (stock and coin, new BUYs only):**
  - MA (5m/30m/60m/day): stop = lowest LOW of the last 50 completed bars before the BUY; a later completed bar CLOSING below it sells everything at any stage; ignored if that stop is higher than the buy price. Reasons `MA_NL1120_LOOKBACK_LOW_CLOSE_STOP`.
  - MarketTrend: stop = AVERAGE of the LOWs of the last 200 (30m) / 90 (60m) / 90 (day) completed bars; same close rule and ignore rule. Reason `NL1120_LOOKBACK_LOW_CLOSE_STOP`. -15% remains the first check and holding expiry the second.
  - MarketTrend entry: only the first completed bar after the RSI20<=30 touch that closes above its Bollinger MIDDLE (and passes the slope test) may buy; a missed/failed first bar consumes the cycle; a new cycle needs RSI>30 then RSI<=30 again (post-BUY re-arm was already so).
  - Already implemented, unchanged: after TP1, sell all at buy+1% (`NL1118_AFTER_FIRST_PLUS_1_STOP`); -15% hard stop; holding periods; AT/reference, GMO, CW untouched; market score still gates only AT.
- **Interpretations recorded as assumptions (INFERRED, owner may correct):** "the bar just before the buy" = the newest COMPLETED bar at the buy time, counted as bar 1 of N; the MA sentence "if the average of lows is above the buy price, ignore" is applied to the MA lowest-low stop too (stop above buy price = ignored); fewer bars than the window (>=20) use all existing bars and record how many; the 60-minute bar is the app's 60m frame; MA/Trend cell text changes that are not red/blue (`1~3차 매도 목표가격 중 …`) are wording only and not applied as logic.
- **Verification:** SOURCE_FIXED + local regression (`test_nl1120_2_lookback_stop_and_first_close.py`, `test_v014_cfg_native_sell_quote_regression.py` end-to-end on the original native MA coin ledger). CI and device not yet verified.


## 2026-11-20: One-time PAPER ledger reset of everything except GMO (issue #121, version 0.1.3)
- **Owner instruction:** delete every ledger except the GMO (수급매매) ledger so the effect of the new policy 11.20(2) can be measured from zero; dashboards then show no net profit / target-reach figures for the deleted strategies; the trading engine and processes must not be touched.
- **기존 기준 설정일 / 기존 기준:** 2026-11-19 (AGENTS.md and this file): FreshEpochGate / LedgerAntiRollback may not be bypassed; the 2026-11-19 purge exception covered only attributable pre-NEW LEGACY AT/MA/Trend PAPER trades and excluded NEW LEGACY, GMO/CW, REAL broker and ambiguous fills.
- **새 지시와 충돌하는 부분:** NEW LEGACY AT/MA/Trend and close-betting (CW) PAPER ledgers are now erased as well (GMO is kept).
- **예상 결함:** irreversible loss of the old PAPER history; rows that are REAL/broker-linked or whose cash/P&L cannot be reconciled are NOT deleted (status PARTIAL) so some old rows may remain; research/score journals (market score history, candidate research, post-exit highs) are kept because the engines read them, so research-side panels may still show old research rows.
- **Now active:** `ledger_reset_v0130.run_once`, once per phone, before engines start, with backup, exact cash/realized reversal, witness rebase for the touched wallets only and a DONE marker. Failure leaves wallets restored and never blocks trading. Superseded for the one-time reset only; the rule "no ledger reset without explicit owner instruction" stays.
- **Verification:** SOURCE_FIXED + local regression; CI and device not verified.


## 2026-11-20: Ledger reset phase 2 - independent research / error / AI history (issue #123, version 0.1.4)
- **Owner request:** old research history, error history, AI analysis, execution history and buy-pending data must not stay mixed with new-policy data after the ledger reset (#121).
- **기존 기준:** AGENTS.md - engines and their state must not be touched; research history is evidence kept for analysis. The #121 reset removes the ledger only.
- **새 지시와 충돌하는 부분 / 예상 결함:** old research/error/AI evidence is removed irreversibly. Wallet-database research tables (`candidate_snapshots`, `candidate_forward`, shadow tables) are NOT cleared because `d_candidate_history` back-fills snapshots from `signals`; clearing signals/pending would change engine state. Pending buys are engine-owned and expire by their own rules, so some old-policy research rows and pending buys remain visible until they expire or are decided otherwise.
- **Now active:** `history_reset_v0140.run_once` (once per phone, before engines start): AI_RESEARCH_V040, AI_COMPREHENSIVE_V052, phone_buy_evidence_v035, execution_decisions_v074, execution_entry_plans_v107, forward_high_v041, ANDROID_RESEARCH_OBSERVATIONS, MarketTrend RSI watch file cleared in full; MarketTrend journal logs; issues / runtime_error_summary / issue_lifecycle of non-GMO DBs; non-GMO post-exit-high rows; `*error*.jsonl`; app fault log. Kept: signals, candidates, pending, candidate_*/shadow tables, bars, market score, accounts, MarketTrend latch and stop-reentry, all GMO files.
- **Open owner decision:** clearing candidate/signal-linked research and pending buys needs engine-state surgery (re-detection risk).
- **Verification:** SOURCE_FIXED + local regression; CI and device not verified.


## 2026-11-20: Reset phase 3 - candidate / signal-linked research and buy-pending (issue #124, version 0.1.5)
- **Owner decision:** answering the open question of #123, candidate / signal-linked research records and buy-pending (매수대기) must be cleared as well.
- **기존 기준:** phase 2 (#123) kept engine-owned state because clearing signals/pending was thought to risk re-detection of old signals.
- **새 지시와 충돌하는 부분 / 예상 결함:** engine tables are now emptied (rows only). Checked in the vendor source: normal discovery only handles the just-completed bar, the full re-discovery function is never called, the engine tolerates an empty `pending`; remaining risk: a NEW gap-repair may recreate a still-valid reference for a symbol (normal behaviour), and the old research evidence is lost irreversibly.
- **Now active:** `candidate_reset_v0150.run_once` (once per phone, before engines start): stock AT `signals, pending, v19_orders, v19_events, v19_higher_frame_audit14, v19_pending_5m_audit, v19_frame_revision_confirm, candidate_* , stock_shadow_*`; stock MA `candidates, research`; coin `orders, candidates, candidate_decisions, scan_runs, coin_scan_decisions, coin_shadow_*, coin_v24_shadow_exit, coin_top35_*, strong_bear_shadow_*`; close-betting `signals, research_*` (not research_bars/rule versions/settings); MarketTrend `virtual_position_state`. Kept: positions, executions, accounts, bars, market score, gap holds, audit dedupe keys, MarketTrend latch / stop-reentry, GMO.
- **Verification:** SOURCE_FIXED + local regression on the real native stores; CI and device not verified.

## 2026-11-20: UI footnotes removed (owner request, presentation only)
- Explanatory footnote lines (unique trade id, Kiwoom official REST wording, "screen only" captions, recovery captions) are removed from lists and dashboards.
- Unchanged: price freshness is still shown, as a colour dot (green live exchange tick / amber last or stale / grey unknown); no trading, ledger, order or reset rule is affected.
- Execution history is displayed one card per unique trade (buy and sell together). Display only; ledger rows are untouched.

## 2026-11-21: MarketTrend lookback stop = LOWEST low (owner decision, issue #131, version 0.1.9)
- **기존 기준 설정일 / 기존 기준:** 2026-11-20 workbook `11.20(2)`: MarketTrend stop = AVERAGE of the LOWs of the last 200 (30m) / 90 (60m, day) completed bars before the buy; a stop above the buy price is ignored.
- **새 지시와 충돌하는 부분:** the owner reported NEAR below its stop point but not sold. Cause: the average was above the buy price (MarketTrend buys a rebound after RSI<=30), so the stop was ignored for NEAR, XLM and PENGU (all open Trend positions in the 2026-11-21 export). Owner chose option 2.
- **예상 결함:** the lowest low is lower than the average, so the stop triggers later than an average stop would; a position can still be ignored if even the lowest low is above its buy price.
- **Now active (stock and coin MarketTrend):** stop = lowest LOW of the same 200/90/90 completed bars before the buy; completed-bar CLOSE below it sells everything; ignore-if-above-buy-price, -15%, holding expiry and every other rule unchanged. MA stop (lowest low of 50) unchanged. Rule name `NL1120_3_LOOKBACK_MIN_LOW_CLOSE_STOP`.
- **Open positions:** MarketTrend positions that are still open, not triggered and carry the old average stop are re-fixed once, only from the full window, and bars already closed after the buy are judged against the new stop. This can sell an already-open position at its next sell check (owner request, NEAR).
- **Verification:** SOURCE_FIXED + local regression; CI and device not verified.

## 2026-11-21: Market score <= -10 halves the per-symbol buy limit for MA and MarketTrend (owner, issue #132, version 0.2.0)
- **기존 기준 설정일 / 기존 기준:** 2026-11-20 (#118): the signed market score gates ONLY the reference-bar (AT) strategy; stock MA and stock/coin MarketTrend must buy and the score must not stop them.
- **새 지시와 충돌하는 부분:** none in direction - the score still does not stop a buy. It now also changes the SIZE of an MA / MarketTrend buy.
- **예상 결함:** the reduction is evaluated at the moment of each BUY/top-up; a position bought small stays small after the score recovers (no automatic top-up to the full amount, no selling); a missing/stale score is treated as unknown (full size), never as -10; stock MA sizing lives inside the vendor engine and is clamped through the shared order-book quantity during the MA tick only.
- **Now active (stock + coin MA and MarketTrend, new BUYs and top-ups):** per-symbol limit = frame seed // frame max positions; while the market's signed score is <= -10 the limit used is HALF (floor) of that (200,000 -> 100,000; 400,000 -> 200,000). When the score is above -10 the full limit applies again automatically. AT, GMO and CW are not affected. The score and the factor are stored with the position (`market_score_at_buy`, `buy_size_factor`) and shown in the MarketTrend buy basis.
- **Verification:** SOURCE_FIXED + local regression; CI and device not verified.

## 2026-11-21: Preload progress, buy basis, first profit target and stop-loss on holdings (owner, issue #133)
- Preload: ONE progress = done/total of all measured start-up work (official bar/gate checks, stock loading counter, screen data); percent and bar move together, never go backwards, stay <= 99% until the real completion gate; remaining time only after a measured rate; footnotes removed. Supersedes the 0.0.17 note that dynamic check totals are not a progress denominator (owner instruction).
- Holdings: label "1차 수익목표"; stop-loss shows the nearest stop price with the expected loss rate in brackets as a number only; buy basis states the stored facts (reference bar start time and low, buy price and time; MA signal bar; MarketTrend RSI/Bollinger conditions and the size note). GMO stop is not shown (rule not verified).

## 2026-11-22: Overnight Korea signal (EWY) for stock buys, held-position exits and the supply-demand D+1 price (owner, issue #141, version 0.2.6)
- **Owner instruction (final wording of the day; an earlier same-day draft "-2.6 % / first 3 minutes / including GMO and CW" is superseded):** night futures window = D 18:00 -> D+1 06:00. (1) Stock reference bar (AT), MA and MarketTrend: if the night change is <= -3 %, no BUY for 30 minutes after the regular open. (2) Held AT/MA/MarketTrend stock positions: if current price x (1 + night decline) reaches the stop, sell the whole position as early as possible after the open. (3) Supply-demand: no time block; D+1 BUY when the current price <= D close x (1 + night change) (down night lower, up night higher). Kiwoom value first, Yahoo second.
- **기존 기준 설정일 / 기존 기준:** 2026-11-19: GMO/CW are excluded from new rule changes and keep their original BUY policy (GMO D+1: below the D+1 open (+2 ticks) OR strictly below the D close).
- **새 지시와 충돌하는 부분 / 예상 결함:** the GMO D+1 price rule is replaced by one ceiling (owner explicit). On a down night GMO buys only after a decline at least as large as EWY's; on an up night it may buy up to D close x (1 + rise). CW is gated by timing only (it buys 15:10-15:20, so no effect). The pre-emptive exit can sell a position that would have recovered later.
- **Now active:** night value = Yahoo EWY US-session open->close (latest complete session after the previous KRX close; the app's Kiwoom REST paths are domestic-stock only). Unverified value -> no buy block, no pre-emptive exit, GMO keeps the former OR rule. Pre-emptive exits are decided 5 minutes before the open from the holding-card stops and executed through each strategy's own wallet with reason AUTO_NIGHT_EWY_PREEMPTIVE_STOP.
- **Interpretations recorded as assumptions (INFERRED, owner may correct):** "EWY 하락/상승 마감" = EWY US session close vs its open; the pre-emptive exit applies on ANY down night (the stop-distance test itself is the condition), not only on <= -3 % nights; "현재가" = the latest KRX trade before the open (else the saved mark); the nearest stop is the one shown on the holding card.
- **Verification:** SOURCE_FIXED + local regression; CI and device not verified.

## 2026-11-22: Stock MarketTrend RSI20<=30 watch may also start from a completed bar (issue #140, version 0.2.6)
- **Owner request:** stock MA and MarketTrend did not trade at all last week; make them work from 2026-11-23.
- **기존 기준:** 2026-11-18/11-20: RSI20<=30 starts a 24 h watch; the code observed it only on a fresh live print (forming RSI).
- **Change / interpretation (INFERRED):** a COMPLETED stock bar with RSI20<=30 is also an RSI20<=30 observation and starts the same watch (once per bar). Entry (first completed bar closing above the Bollinger MIDDLE, slope window), freshness, wallet and every exit rule are unchanged. Coin path unchanged.
- **Verification:** SOURCE_FIXED + local regression; CI and device not verified.

## 2026-11-22: Pre-emptive night-EWY exits start at 08:00 (owner, issue #141, version 0.2.7)
- **Owner instruction:** the held-position exit when the night decline reaches the stop must happen "at 08:00, as early as possible".
- **Now active:** decided at 07:55; from 08:00 the exit uses the NXT pre-market best bid (the engine's NXT window is 08:00-08:30; only NXT-eligible symbols), afterwards the KRX regular open until +30 minutes. NXT prices are used ONLY for this automatic exit; user sells keep the KRX path. The 2026-11-22 rule otherwise unchanged.
- **Verification:** SOURCE_FIXED + local regression; CI and device not verified.

## 2026-11-22: Pre-emptive night-EWY exits only on nights <= -3 % (owner, issue #143 / #141, version 0.2.8)
- **Owner decision:** "-3% 이하인 날에만" (answer to the 0.2.7 decision line).
- **기존 기준 (2026-11-22, 0.2.6 INFERRED):** the pre-emptive exit applied on ANY down night (the stop-distance test was the only condition). That interpretation is superseded.
- **Now active:** the held AT/MA/MarketTrend stock pre-emptive exit is planned only when the verified EWY US-session change is <= -3.0 % (the same threshold as the 30-minute buy block) AND current price x (1 + change) <= the nearest stop. Decision 07:55, 08:00 NXT, then KRX open..+30 min — unchanged. GMO D+1 ceiling still uses any verified night value.
- **Verification:** SOURCE_FIXED + local regression; CI and device not verified.

## 2026-11-22: NEW LEGACY sheet 11.22 — market regime and per-regime buy settings (owner, issue #144, version 0.2.9)
- **Owner instruction (NEW_LEGACY11.18_rev1.xlsx, sheet 11.22, red = added, no blue = nothing deleted):**
  - C11 (all strategies, stock and coin): detect UP / DOWN / SIDEWAYS markets. UP: buy whether the score is below 0 or not; delete the former "score <= -10 -> per-symbol limit" rule. DOWN / SIDEWAYS settings are per strategy.
  - D6 MA and D7 MarketTrend: DOWN: score >= -10 -> 50 % of the per-symbol limit, -20 <= score < -10 -> 70 %, < -20 -> 100 %, >= +5 at the BUY -> no new buy. SIDEWAYS: >= -10 -> 50 %, < -10 -> 100 %, >= +10 -> no new buy.
  - D5 reference bar: for each timeframe, if any of the 10 bars ending with the reference bar (reference included) rose +20 % or more, do not buy.
- **기존 기준 설정일 / 기존 기준:** 2026-11-21 (0.2.0): MA and MarketTrend use HALF the per-symbol limit while the score is <= -10, otherwise full; no score-based block. 2026-11-18: reference-bar BUY needs a fresh strictly positive score.
- **새 지시와 충돌하는 부분 / 예상 결함:** the 0.2.0 rule is explicitly replaced (owner red text). Sizing becomes inverted in DOWN/SIDEWAYS markets (weaker score -> larger buy). MA/Trend make no new buy in a DOWN market from score +5 and in a SIDEWAYS market from +10. In an UP market AT may buy with a negative or unknown score. Close-betting ("기존 방식 유지") and supply-demand do not use the score -> unchanged.
- **Now active:** regime from completed daily bars, stock KOSPI (Yahoo ^KS11) and coin Upbit KRW-BTC. Top-ups of an already filled entry use the factor and are never blocked. A position bought with a negative score in an UP market is not subject to the "bought while positive, score < -10 -> sell" AT exit.
- **Interpretations recorded as assumptions (INFERRED, owner may correct):**
  - UP = close > MA20 > MA60 and MA20 higher than 5 bars ago; DOWN = close < MA20 < MA60 and MA20 lower; otherwise SIDEWAYS.
  - KOSPI stands for the whole stock market (also KOSDAQ symbols).
  - An unverified regime uses the SIDEWAYS table; an unknown score never reduces or blocks.
  - "+20 % rise" = close >= 1.20 x previous close (HTS 등락률), not intrabar high.
  - An unreadable stock bar window does not block.
- **Verification:** SOURCE_FIXED + local regression; CI and device not verified. Live check 2026-11-22: KOSPI DOWN (as of 11-20), BTC DOWN (as of 11-21).

## 2026-11-22: Regime is judged on each bought symbol on its own timeframe (owner, issue #145, version 0.3.0)
- **Owner instruction:** "각 시간봉별로 상승하락횡보장이 다르게 평가되어야 할거 같은데" / "비트코인에 근거해서가 아니라 각 매수한 종목을 봐야지".
- **기존 기준 (2026-11-22, 0.2.9, INFERRED):** one regime per market from the KOSPI (stock) / BTC (coin) DAILY bars, used by every timeframe. Superseded.
- **Now active:** the regime used by the sheet-11.22 rules (MA/MarketTrend sizing and no-new-buy, reference-bar UP exception) is judged on the symbol being bought, on the timeframe of the strategy frame that buys it (5m/30m/60m/day), with the same rule (close vs MA20/MA60 + MA20 slope over 5 bars). Bars come only from data the app already holds (no extra API call). The market score stays the market-wide score.
- **Interpretations (INFERRED):** fewer than 65 bars -> SIDEWAYS table; the owner did not choose the earlier-offered daily-trend restriction, so none is applied.
- **Verification:** SOURCE_FIXED + local regression; CI and device not verified.

## 2026-11-22: Frozen-engine self-recovery (owner request "오류확인되는거 수정할것", issue #146, version 0.3.1)
- **Owner instruction:** fix the errors identified in the coin error export of 2026-11-22 20:35.
- **기존 기준 (0.2.2, #136):** the UI watchdog retried START and asked for a feed restart at most every 10 min while the screen was visible.
- **새 지시와 충돌하는 부분 / 예상 결함:** none with a trading rule. New behaviour: when the service heartbeat stays stale for 240 s (engine up >= 5 min, at most 3 times per hour), the app ends its own process and lets Android restart the service. Possible side effect: an in-flight PAPER transaction is rolled back (SQLite atomic); open positions are re-read from the ledgers on start. LIVE/broker orders do not exist in this APK.
- **Now active:** supervisor thread (independent of the bridge monitor), dump at 90 s, restart at 240 s, rate limits above. No trading threshold, freshness gate, wallet or order rule changed.
- **Verification:** SOURCE_FIXED + local regression; CI and device not verified. The Android restart path (START_STICKY / alarm) has never been observed on the phone.

## 2026-11-23: Supply-demand candidates are decided at the D close; the pending card shows the D+1 buy price (owner, issue #147, version 0.3.2)
- **Owner instruction:** "수급일이 11월 20일이면 11월 20일 장 마감후 떠야하는데 그다음거래일인 오늘 11월 23일에 [떴다]. 오류 수정. 수급매매의 기본 조건인 투자자별 수급 상황 및 기타 조건이 맞다면 우선 매수대기에 올리고 D+1일에는 ewy고려해서 매수가 조건만 맞추면 되잖아. 그리고 매수대기가 부분을 넣어서 얼마까지 내려오면 사는건지 표시해".
- **기존 기준:** the vendor judged D over whatever trading-value ranking was current at scan time, including the D+1 intraday ranking. D+1 price: 2026-11-22 rule, D close x (1 + EWY change) (unchanged).
- **Now active:** D candidates come only from D's own close ranking (KRX ranking snapshots from D 15:20 on), judged after the D close and listed immediately. From the next trading day 07:45 no new D candidate can enter from a later ranking. Candidates that entered that way and are not bought or ordered are removed (후보 제외). On D+1 the pending card shows "매수대기 = D close x (1 + EWY)" with the formula; before the EWY value is known it shows "EWY 확인 대기" and the D close.
- **Interpretation (INFERRED):** "D close ranking" = KRX ranking snapshots recorded on D from 15:20 on; a symbol of that ranking judged late because the app was off on D evening is still a valid D candidate.
- **Verification:** SOURCE_FIXED + local regression and replay; CI and device not verified.

## 2026-11-23: Ledger view no longer blocks the engine; pending-buy cause report (owner, issue #148, version 0.3.3)
- **Owner instruction:** "코인 업비트 시세연결 반복적 끊김 ... 오류들 일괄 수정하고 특히 주식 부분 여전히 매수대기에만 걸려있고 매수로 안이어지는데 매수목표에 도달을 안해서 안산건지 아니면 오류때문에 못산건지 확인 필요 및 수정 ... 개선안을 나한테 보고할것(아직 apk 반영은 하지말것)".
- **기존 기준:** UI ledger view built on the bridge monitor every 6.5 s / 17 s counted from the start.
- **Now active:** the view build has its own lock (never blocks the trading snapshot/heartbeat); next build waits 4 x the last build time (max 300 s) after it ends; network-environment changes are written to the error history. No trading threshold, gate, wallet or order rule changed.
- **Strategy improvement proposal:** reported to the owner only; NOT applied to the APK (owner: "아직 apk 반영은 하지말것").
- **Verification:** SOURCE_FIXED + local regression; CI and device not verified.

## 2026-11-23: Coin GEN return-to-entry after +1.5 %; reward/risk buy size only at 1:0.5 or worse (owner, issue #149, version 0.3.4)
- **Owner instruction:** "진입가 복귀 청산 부분만 너말대로해보고 그리고 고정매수금액은 손익비가 1:0.5 이하인 종목에만 세팅해봐".
- **기존 기준:** coin GEN return-to-entry exit armed by ANY bid above the entry; every coin strategy bought the same fixed amount per symbol (x market-score factor).
- **Now active:**
  1. Coin GEN (reference): the return-to-entry full exit arms only after the bid reached entry +1.5 %. Stock AT reference: unchanged.
  2. Coin GEN / MA (REVERSAL_UP) / Trend: 손익비 = loss to the stop : gain to the first target at the BUY. When gain / loss <= 0.5 the buy amount is x (ratio / 0.5) (floor 0.1), so the loss at the stop equals that of a full 1:0.5 position; otherwise the fixed amount is unchanged. Top-ups never refill above it. Stock: not applied.
- **Interpretation (INFERRED):** "1:0.5 이하" = gain/loss <= 0.5 (손:익 = 1:0.5); gain measured to the FIRST target; stop = the stop the exits really use (GEN reference hard stop; MA/Trend 11.20(2) lookback low, never beyond -15 %).
- **Replay on the 11-21..23 ledger (model):** MA -42.7k -> -36.9k; GEN return-to-entry change alone +0.8k, with the size rule -6.2k (wide-stop winners reduced, tight-stop losers unchanged) - reported to the owner.
- **Verification:** SOURCE_FIXED + local regression; CI and device not verified.

## 2026-11-23: Reward/risk buy size also for stock AT / MA / Trend (owner, issue #150, version 0.3.5)
- **Owner question/instruction:** "손익비 1:0.5 이하 종목만 매수금액 축소 (코인 일반, MA, 추세) > 주식 일반 ma 추세는 왜 안해" - 0.3.4 had left stock out only because the ledger had no stock trades.
- **기존 기준 (0.3.4):** coin GEN / MA (REVERSAL_UP) / Trend only; stock bought the fixed amount (x market-score factor).
- **Now active:** the same rule for stock AT (reference-candle hard stop, entry = order limit), stock MA REVERSAL_UP (50-bar KRX lookback low, <= -15 %) and stock Trend: gain to the first target / loss to the stop <= 0.5 -> amount x ratio/0.5 (floor 0.1, never below one share); otherwise the fixed amount. Top-ups never refill above it. If the stop cannot be verified (too few bars, no bars, busy lock) the fixed amount is kept - this now also applies to coin. GMO (수급매매) is not changed.
- **Replay on the 11 stock AT orders in the 11-23 ledger (model):** 6 would be reduced (factor 0.25-0.71), 5 unchanged. No stock fills exist after the reset, so no profit/loss effect can be measured.
- **Verification:** SOURCE_FIXED + local regression; CI and device not verified.

## 2026-11-23: MarketTrend daily RSI watch 4 days; KRX book quantity; fill what the moving book shows (owner, issue #151, version 0.3.6)
- **Owner instruction:** "마켓트렌드는 주식과 코인 모두 일봉에 한해서 추적기간을 4일로 늘리라고" and "호가가 얇으면 안사는게 맞지 근데 가격이 계속 변동있었고 변동이 있다는건 호가와 수량의 변동이 있다는건데 왜 너만 그 변동 속에서 물량을 못가져오냐".
- **기존 기준:** daily RSI<=30 watch expired after 24 h like every frame (11.22 sheet: "하루동안 추적"); a KRX 0D row with a KRX-specific quantity FID of "0" was dropped even when the combined quantity FID was positive.
- **Now active:** (1) MarketTrend stock AND coin: the DAILY RSI<=30 watch lasts 4 days (96 h); other frames stay 24 h; a daily watch armed under the old rule is extended once. (2) KRX 0D rows with 6044/6054 = 0 or blank and 61/71 > 0 are read from 61/71 for the AT/MA book and the supply-demand book; all other fill guards unchanged (the owner's "thin book -> do not buy" stays). (3) The EWY night value is read back after a restart so the supply-demand D+1 ceiling applies right after a restart.
- **Interpretation (INFERRED):** "일봉 4일 추적" = the RSI<=30 watch window of the daily frame (not the holding period, which stays 15 days). The KRX best quantity is FID 61/71 for a plain-code (KRX-only) 0D item.
- **Not decided:** the owner's "fill up to the maximum holding amount whenever the price is below the buy reference" is NOT implemented as a new rule; with the book read correctly the existing top-up logic (AT: every later print, GMO: the open order's remaining quantity) can fill, and the next export will show whether that is enough.
- **Verification:** SOURCE_FIXED + local regression; CI and device not verified.


## 2026-11-26 — reference-bar stop, MarketTrend wording, entry context (owner, issue #152)
- **Owner instruction:** "기준봉의 경우 현재 하드스탑을 없애고, 기준봉의 고저 차이를 그대로 역으로 이용해서 하드 스톱 자리를 계산 … 매수가격 기준으로" and, for the 1:1 reward/risk rule, option B (analyse first, ban only if the result is bad).
- **Superseded:** the 2026-11-18 reference hard stop `bar low - (high - low)` (kept as `at_hard_stop` for history). **New:** stop = BUY price - (bar high - low), never below 0. Stock and coin reference (AT/GEN) only; MA / Trend / GMO stops unchanged. The 0.3.4/0.3.5 rule (buy amount reduced when gain:loss <= 1:0.5) stays and now uses the new stop.
- **Not implemented:** "buy forbidden below 1:1" - waits for the analysis of win rate and profit by strategy and frame.
- **MarketTrend wording:** inside MarketTrend the word "기준봉" is "전환봉" (history, holdings, pending, explanations).
- **Ledger:** per position id the RR at the BUY and MA 5/10/20/60/120 slope and above/below (GMO excluded) are stored in the existing per-position sidecar (`entry_ctx`).
- **Verification:** SOURCE_FIXED + local regression; CI and device not verified.

## 2026-11-27 — NEW LEGACY workbook sheet "11.27" (owner process rule)
- A new sheet "11.27" was added to `NEW LEGACY11.18_rev1.xlsx` (copy of the latest sheet; additions red, deletions blue, earlier red/blue turned black). It records: reference-bar hard stop = BUY price - bar range (replaces "buy point at the bar low, bar range below"), MarketTrend wording "전환봉", and the per-position RR + MA slope ledger note. Rules implemented earlier from chat only (0.3.4/0.3.5 reward/risk sizing, GEN return-to-entry arm at +1.5 %) are NOT in the workbook; owner to confirm whether to add them.

## 2026-11-27: Owner workbook pink text - coin buy blocks, trend and market score at the BUY (owner, issue #158, version 0.4.3)
- **Owner instruction (ARTITRADE_원장_전략별_거래_20261127.xlsx, pink text):** coin reference bar (OR conditions): no buy at market score +40 or more; no buy when the score is negative and the trend is UP. Coin MA: no buy of a symbol listed less than 3 months; no buy at score +40 or more; fix "trend unverified". Coin MarketTrend: no buy at score +40 or more; fix "trend unverified". Stock reference bar: always record the market score at the BUY.
- **기존 기준 설정일 / 기존 기준:** 2026-11-22 (0.2.9 / 0.3.0): the reference-bar buy needs a positive fresh score and an UP symbol regime lifts that; MA / MarketTrend in an UP regime buy whatever the score; the regime uses only bars the app already holds (no extra candle request).
- **새 지시와 충돌하는 부분:** (1) a negative score with an UP trend is now a block for coin reference bars (the UP exception is removed for coins only); (2) +40 blocks apply in every regime (the UP "buy whatever the score" no longer holds above +40); (3) the "no extra candle request" choice is replaced for coins by one public candle request per symbol / frame / bar, because "trend unverified" came from missing bars.
- **예상 결함:** fewer coin entries; an MA entry waits while the listing age cannot be read (order stays pending; may expire); a candle request can add up to 1.5 s once per symbol / frame / bar inside a buy path; the public endpoint can rate-limit. Effect in the 2026-11-27 ledger (closed coin trades): reference bar at +40 or more 13 trades / 2 wins / -2.35 % average, negative score and UP 8 trades / 2 wins / -1.83 %; MA at +40 or more 2 trades / -3.3 %; MarketTrend at +40 or more 1 trade / -15.4 %.
- **Now active:** `buy_record_v0430` + hooks listed in DEPENDENCY_MAP (0.4.3). Stock reference bar / MA / MarketTrend rules unchanged; stock MarketTrend had no pink text. Trend (UP / DOWN / SIDEWAYS / UNVERIFIED with the bar count) and the market score (value, basis, stale flag, time; the last known value flagged stale when the live score is unavailable) are stored in each BUY's `entry_ctx`. Recording never gates a buy.
- **Not changed (awaiting decision):** MA exit when the price returns to the buy price before TP1 (the workbook has none; 25 of 37 losing coin MA trades had been above the buy price).
- **Verification:** SOURCE_FIXED + local regression; CI and device not verified.

## 2026-11-27: Stock bars follow the combined KRX+NXT flow; coin MA return-to-entry exit declined (owner, issue #159, version 0.4.4)
- **Owner decisions:** (1) "통합 기준으로 변경": stock MA / MarketTrend / reference-bar bars follow the combined (통합 = KRX + NXT) flow, because the owner's chart is the combined view and a regular session end must not cut the flow. (2) "ㄴㄴ 추가하지마": no "return to the buy price -> sell all" exit is added to coin MA.
- **기존 기준 설정일 / 기존 기준:** since the 0.0.x series: stock history and signals use the KRX regular session only (09:00-15:30: `is_krx_regular_reference`, session coverage, repair window 08:55-15:40, expected last parent); NXT is used only for automatic exits (decision 07:55, NXT bid from 08:00) and the GMO D+1 plan; "do not mix venues / sessions" in the bar normalizer.
- **새 지시와 충돌하는 부분:** signals and indicators must now include NXT pre-market (08:00-09:00) and after-market (15:30-20:00) bars.
- **예상 결함:** about 15 engine places assume 09:00-15:30; the shared `bars` table also feeds the reference-bar volume rules, so mixing combined and regular volumes would silently change them; a signal that appears during NXT hours has no order path today (KRX orders only); the broker's combined chart request (`stk_cd` + `_AL`) has never been issued by this app. The stored data cannot be stitched into the combined flow (NXT only 08:00-08:30, an after-hours stream 16:00-20:00, nothing 08:30-09:00 and 15:30-16:00).
- **Now active (stage 1, 0.4.4):** read-only measurement `stock_all_venue_bars_v0440` (own database file; no strategy, ledger or `bars` change). **Stage 2 (switching the strategies) is NOT active**; it follows the first export that answers: does the broker accept the combined code, how far back does it go, how do the combined candles differ from the regular-session ones, would the MA alignment have been seen. Open for stage 2: how an NXT-hour signal is ordered (the app buys on KRX only).
- **Separate root cause (not changed by this entry):** 99 % of the stock MA 5m evaluations on 11-25..27 were skipped because no fresh tick existed in the 10-2 s window; this is the feed (issue #157), not the series.
- **Verification:** SOURCE_FIXED + local regression; CI and device not verified.

## 2026-11-27: Supply-demand PAPER BUY may fill from two consecutive fresh 0D snapshots (owner, issue #164, version 0.4.9)
- **Owner decision:** "호가가 허수이더라도 살 수 있도록 허용하되, 주문체결 시점에도 그 물량이 그대로 있으면 매수로 바꿔라."
- **기존 기준설정일 / 기존 기준:** since the GMO engine (PROJECTGMO V1.0) and the 0.0.x policy: a PAPER fill needs a fresh 0D book AND an actual fresh 0B print (`Engine.paper_match`); a book alone, a stale or missing quote is "not grounds to fabricate a fill".
- **새 지시와 충돌하는 부분:** a fill without a trade print, from displayed liquidity only.
- **예상 결함:** displayed size can be phantom (cancelled before an order reaches the exchange) and a snapshot is 1-3 s old, so paper fills can be overstated; thin symbols send a book only when it changes, so "still there" cannot be told from a feed gap; the 1-60 s confirmation gaps are assumptions; the 11-26 case (snapshots minutes apart, ask hovering at the ceiling) is not solved by it.
- **Now active (0.4.9):** `Preplanner.confirm_book` (gmo_d1_preplan_v097): D+1 KRX PAPER BUY only, regular session, never in real mode; the order is placed from fresh snapshot B1 (0.4.6); a later fresh valid snapshot B2 (1-60 s after B1) with the ask still within the order limit fills min(B1 size left, B2 size, remaining, affordable) at the higher ask plus paper slippage (capped at the limit); the shares are consumed from B2 (0.4.8). Logged `PAPER_BOOK_CONFIRMED_FILL_V0490` (NOT BROKER FILL) with the asks, sizes and gap. The print path is unchanged. Sells and every other strategy are unchanged.
- **Verification:** SOURCE_FIXED + local simulation; CI and device not verified.

## 2026-11-27: Paper fills follow the real-trading process (owner, issue #165, version 0.5.0, standing rule R15)
- **Owner decision:** the paper program will become the real program; remove paper-only conservatism that a real order would not meet; never write code a real order could not use; a non-fill after a price jump stays a non-fill.
- **기존 기준설정일 / 기존 기준:** stock AT / MA / MarketTrend paper wallets could take only 50 % of the displayed best ask / bid size (`BOOK_PARTICIPATION`, since FIX1..FIX8); the GMO paper engine filled one tick plus 0.05 % worse than the displayed price (`paper_buy_slip`, `paper_sell_slip`, PROJECTGMO V1.0).
- **새 지시와 충돌하는 부분:** both haircuts.
- **예상 결함:** a displayed quantity can be phantom or 1-3 s old, so paper results can look better than before; the 0.5.0 paper results are not comparable with earlier versions; there is still no order latency.
- **Now active (0.5.0):** `real_parity_v0500`: whole displayed size takeable (one snapshot shared by all wallets, nothing beyond the displayed size), GMO paper fills at the displayed price; fees, tax, order limit, wallet / budget limits and the 3 s freshness stay. Remaining paper-only assumptions are listed in `docs/artitrade/REAL_PARITY_AUDIT.md`.
- **Verification:** SOURCE_FIXED + local regression; CI and device not verified.

## 2026-11-27: Supply-demand D+1 entry is a three-rung split BUY decided before the open (owner, issue #166, version 0.5.1)
- **Owner decision:** remove "first ask + 2 ticks"; when a candidate is listed, fix the 1st / 2nd / 3rd split buy prices beforehand (computed after the EWY change is known and before the NXT open, and recorded in the ledger); a rung counts as bought when the price comes to it; after D+1 nothing is bought even if the price falls; once something filled that is that (no chase / no extra buy); three fills of one entry are one position id; with a buy-condition price P: rung 1 = P with 30 % of the per-stock limit, rung 2 = 1 % below rung 1 with 35 %, rung 3 = 2 % below rung 2 with 40 %; if a gap down passes ALL rungs the split plan is discarded at once and everything is bought at the current price.
- **기존 기준설정일 / 기존 기준:** 0.2.x / v0.8.0 plan (07:50 NXT / 08:50 KRX preparation): ONE PAPER order, an aggressive limit up to the first ask + 2 ticks, three ceiling scenarios (open, open + 1 tick, open + 2 ticks), the whole per-stock amount at the worst +2-tick price.
- **새 지시와 충돌하는 부분:** the single order, the +2-tick limit and the scenario escalation. Kept: the buy-condition price of 2026-11-22 (D close x (1 + EWY change), floored to a tick; D close minus one tick when the EWY value is unverified at the NXT open) and the D+1 absolute-date window.
- **예상 결함:** a rising stock fills only rung 1 (small weight); a rung below the market is bought when the price "comes" to it with no queue or volume proof (optimistic against a real queue); 30 + 35 + 40 is 105 %, so the per-stock limit is never exceeded and rung 3 takes the remaining 35 %; thin stocks can have rung prices that coincide; the official-open branch of the former rule cannot be used because the plan is fixed before the open; `ARTITRADE_REAL_MODE=1` still stops this plan (unchanged, to verify before the real switch).
- **Now active (0.5.1):** `compute_ladder` / `Preplanner._ladder_step` in `gmo_d1_preplan_v097`; the ladder is recorded in the plan, the audit log `GMO_D1_LADDER_V0510` and the order purposes `..._L1 / _L2 / _L3` (`_GAP` for the gap-down order). A new order is never placed while an earlier order of the entry is cancel-requested but not confirmed.
- **Verification:** SOURCE_FIXED + local regression; CI and device not verified.

## 2026-11-27: Split BUY - a start price below rung 1 buys rung 1's share now at the current price (owner, issue #167, version 0.5.2)
- **Owner decision:** rung 1 = 4,900, rung 2 = 4,500, the price starts at 4,700: buy 30 % of the per-stock limit at 4,700; rungs 2 and 3 stay as set.
- **기존 기준설정일 / 기존 기준:** 0.5.1 (#166, same day): a rung whose price is at or above the start price was filled with the share count computed at the RUNG price.
- **새 지시와 충돌하는 부분:** the share count is now computed at the CURRENT price from the rung's share of the limit (more shares for the same amount).
- **예상 결함:** the order limit is the current price, so a one-tick rise before the order is matched leaves it resting at that price (same as a real marketable limit); recorded per-rung quantities (rung-price based) differ from the real order quantity, which is in the order and the fill; a start above rung 1 leaves every rung resting.
- **Now active (0.5.2):** `Preplanner._ladder_place`; log `GMO_D1_LADDER_RUNG_AT_CURRENT_PRICE_V0510`.
- **Verification:** SOURCE_FIXED + local regression; CI and device not verified.

## 2026-11-27: No top-up after a sell; supply-demand setup and candle completion in the quiet hours (owner, issue #168, version 0.5.3, rule R16)
- **Owner decisions:** (1) "먼저 체결되면 그걸로 끝, 추가매수 없음" means: if only part (e.g. 30 %) of the split buy was bought and a sell happens before the rest is secured, the rest is never bought afterwards. (2) Work that does not need real time is done after the NXT close and before the next trading day's open: the day's missing records and candles are filled; the supply-demand 1st-3rd buy prices are set in the morning once the EWY value is known, from the completed D data; the market score stays real time.
- **기존 기준설정일 / 기존 기준:** 0.5.1-0.5.2: after the start of an exit the remaining split orders could still be matched; plans were created at the preparation time (NXT 07:50, KRX 08:50); missing-candle repair ran only in the session (08:55-15:40).
- **새 지시와 충돌하는 부분:** all three.
- **예상 결함:** a new writer of the shared `bars` table (labelled, `INSERT OR IGNORE`, vendor checks); a phone that is off overnight runs nothing; broker request limits at night are unverified; combined (NXT) candles are not completed.
- **Now active (0.5.3):** `Preplanner._ladder_stop_buying` (exit started -> remaining rungs cancelled and confirmed, vendor matcher and print proxy skip the code), `Preplanner.presetup` (06:00 until the preparation window, EWY VERIFIED), `offhours_prework_v0530` (20:05 until 07:45). Open items: `docs/artitrade/OFFHOURS_PREWORK_PLAN.md`.
- **Verification:** SOURCE_FIXED + local regression; CI and device not verified.


## 2026-11-27: Stock MarketTrend history loading and held supply-demand exit (owner, issues #170 and #171, version 0.5.5)
- **Owner:** approved "이력 적재 단계 보완(장 시작 전 로컬 봉으로 이력을 미리 채우고, 장중 서버 이력 재요청이 몰리는 것을 줄이기)" together with a virtual-candidate end-to-end simulation; asked why 휴림로봇 (11-18) was not bought although the first bar closed above the middle line; asked why 하림지주 was not sold at the first target and to fix it.
- **Decisions:** history is read from local bars first and the broker only for a really missing bar at a bounded rate; the entry rules (RSI20 <= 30 watch, first completed bar above the Bollinger(20,1.5) middle, slope -15..+20 degrees) are NOT changed; the 3 s executable-freshness gate is NOT changed.
- **Policy conflict:** none (no active rule is changed). The watchdog adds a second delivery path for the same fresh print; the engine is unchanged.
- **Expected defects:** a really missing bar still needs the broker; a held print that is already older than 3 s on arrival still cannot trigger the exit (open owner decision: resting take-profit order, R15); not verified on a device.
- **Verification:** SOURCE_FIXED + local regression; CI and device not verified.

## 2026-11-27: Supply-demand first take-profit is a resting sell order (owner, issue #172, version 0.5.6, rule R15)
- **Owner:** asked whether a real-trading program would also push the latest print to the engine every 0.4 s; the answer was no (a real take-profit rests at the exchange); owner decided "그렇게 해" (option C of #171).
- **Decision:** first take-profit = limit sell at the target rounded up to a tick, filled at its limit by the first real print at or above it after the order was placed; later exit rules unchanged.
- **기존 기준:** after a fresh print reached the target the app created a marketable sell (best bid minus 3 ticks) filled on a fresh book. **충돌:** that behaviour is replaced.
- **예상 결함:** fill price is the limit even on a gap; whole quantity by the price-reached rule (queue position not modelled); a phone that is off observes nothing.
- **Verification:** SOURCE_FIXED + local regression; CI and device not verified.

## 2026-11-27: Resting take-profit recovery and supply-demand dashboard counts (owner, issues #173 and #174, version 0.5.7)
- **Owner:** 하림지주 above the first target and still held (screenshot 20:36); asked why the recovery after the connection returns did not sell; asked that the 13 "trades" (split fills) be corrected.
- **Decision:** a resting take-profit the exchange would have filled while the app was blind is recovered from the finished candles (official Kiwoom candles first); the dashboard counts a split-bought position once.
- **기존 기준 / 충돌:** the existing recovery covers only D+16 overdue holdings; the earlier rule "no fill from historical candles" is kept for every marketable order and is relaxed only for the resting take-profit (a real resting order fills when the price trades through it).
- **예상 결함:** the touch time is the candle end; the later app-evaluated exits are not replayed; quantity by the price-reached rule; not verified on a device.

## 2026-11-27: Quiet-stock book confirmation for stock MA, close-betting and MarketTrend (owner, issue #176, version 0.5.8, rule R15)
- **Owner:** the 3 s stream-message rule is replaced for MA and close-betting by a REST book inquiry (once per stock before the close) and, asked "why not MarketTrend", also for MarketTrend.
- **기존 기준 / 충돌:** a stream message within 3 s was required (MA 10-2 s window, close-betting book age, MarketTrend quote 3 s). Replaced for quiet stocks only; for a stock with a fresh stream message nothing changes.
- **예상 결함:** REST request limit unknown; more candidates open up (slots and limits unchanged); a last trade older than 3 s is accepted as the current price only if it lies inside the current bid/ask; real ka10004 reply on this path unverified.
- **Verification:** SOURCE_FIXED + local regression; CI and device not verified.

## 2026-11-27: Weekend quiet window and deep audit (owner, issue #177, version 0.5.9, rule R16)
- **Owner:** from today's close until Monday's open fill missing data and candles, re-check the managed data, find what is still missing and fill it, clear what the processing delay left undone; asked whether Monday's open applies the EWY move of Friday night to Monday.
- **Decision:** the weekend is one continuous quiet window; a deep five-trading-day candle audit with retries runs in it; the backlog is counted (not cleared).
- **EWY (checked in the code):** `night_futures_gate_v0260.parse_us_session` takes the latest COMPLETE EWY US session that closed after the previous KRX close; on Monday that is Friday's US session (KST Fri 23:30 - Sat 06:00, open-to-close change); the supply-demand D+1 condition price = D (Friday) close x (1 + that change), rounded down to a tick, planned from 06:00 Monday once the value is VERIFIED.
- **예상 결함:** the retry queues of the vendor are not cleared; the request limit is unknown; the phone must be on; not verified on a device.

## 2026-11-27: Entry context backfill, combined candles completion, gentle weekend pace (owner, issues #178 and #179, version 0.6.0, rule R16)
- **Owner:** why were the entry-context backfill and the combined-candle completion not started (no reason: ordering); weekend work should leave gaps between rounds but be detailed and careful.
- **Decision:** both are implemented; pace 1.0 s per request, 40-stock rounds, 600 s rest; weekend audit 10 trading days; entry context only from bars that ended before the BUY, replaced only by a context with more bars, with a list of every unresolved position.
- **기존 기준 / 충돌:** none; the combined series stays in its separate store and no strategy reads it yet.
- **예상 결함:** market score at the BUY cannot be recovered; MA / MarketTrend stock sidecars unchecked on real data; the request limit is unknown; not verified on a device.

## 2026-11-27: Kiwoom request limits as given by the owner (no code change)
- **Owner-supplied (not verified on the official page):** domestic stocks per account and token: order TR 5 per second, inquiry TR 5 per second; mock investment 1 per second per TR; real-time quotes 1 session and 200 stocks; condition search 10; each TR may have its own extra limit.
- **Code facts checked in the shipped vendor client:** it talks to the real host (not the mock host); every `api.post` waits on one shared gate `wait_market_rest_slot(0.40)` (at most 2.5 requests per second for the whole app, below the 5 per second limit); HTTP 429 is retried twice with 0.8 s / 1.6 s back-off; the stream capacity constant is 200 stocks.
- **Quiet-hours work (0.6.0):** 1.0 s extra pause between its own requests on top of that gate; it yields to a busy tick queue. The per-TR limit of ka10080 / ka10081 is still unknown.
- **Daily-bar verification backlog (device export 2026-11-27):** 912 cases opened since 11-19: 860 applied, 20 pending (waiting for a second matching official snapshot), 32 under review (the bar is tied to a signal or position and is never changed by design). The vendor repair loop only runs on weekdays 08:55-15:40 and also creates pending reference orders, so it is not run outside that window by the app; clearing it off-hours needs an owner decision.

## 2026-11-27: Clear the delayed backlog with the vendor function as of a past moment (owner, issue #180, version 0.6.1, rule R16)
- **Owner:** read the reference-bar code instead of asking; if "now" is a problem, run it as of a past time.
- **Decision:** done: stamps on the target trading day, never earlier than what the vendor already stored for the stock; day frame only; review cases untouched.
- **기존 기준 / 충돌:** vendor repair window 08:55-15:40 stays for the market hours; the quiet-hours run is additional.
- **예상 결함:** orders may appear before the open instead of at 08:55 (same orders); official daily volume vs KRX-only reference volume is an open question; not device verified.

## 2026-11-27: Record after the close what does not need real time (owner, issue #181, version 0.6.2, rule R16)
- **Owner:** the workbook has many missing records; find the cause; what need not be recorded in real time is recorded thoroughly after the close.
- **Decision:** BUY-time context (MA above/below and slope, trend, market score, RR) of every stock and coin position is completed in the quiet window from stored bars / official Upbit candles; the real-time recorder at the BUY stays; every position that cannot be completed is listed with its reason.
- **기존 기준 / 충돌:** none; sidecar only, no order or price.
- **예상 결함:** after-hours stock score is the last session score with its age; coin MA / MarketTrend RR not recoverable; thin Upbit markets can have fewer bars; not device verified.

## 2026-11-27: Nothing is queued after the close; NXT hours are part of the market (owner, issue #182, version 0.6.3)
- **Owner:** after the close a stock cannot be bought, so do not create pending orders then and work normally at the next open (the safer way); a stock supported until 20:00 must get orders until 20:00 (also 5m references); check whether the official daily candle includes NXT; report whether the KRX+NXT integration is complete.
- **Decision:** quiet-hours repair runs with order creation switched off for its own calls only; the NXT finding is recorded; the integration is reported as NOT complete; the order rules after 15:30 are stage 2.
- **기존 기준 / 충돌:** the vendor FIX13 rule (KRX 5m orders expire at 15:30) conflicts with "orders until 20:00 for NXT-supported stocks"; not changed yet (stage 2).
- **예상 결함:** day bars are a mix of bases until stage 2; not device verified.

## 2026-11-27: Stock market score is recorded until 20:00 (owner, issue #183, version 0.6.4)
- **Owner:** compute and record the stock market score after the close (16:00-20:00).
- **Decision:** done every 3 minutes from the KRX close to 20:00 on trading days, history only; the buy gate is not changed.
- **기존 기준 / 충돌:** `display_snapshot` still shows no score after the close (stale KRX values must not look live); unchanged.
- **예상 결함:** after the close the KOSPI / KOSDAQ part is frozen at the close, only the global indicators move; not device verified.

## 2026-11-27: Stage 2 of the KRX + NXT integration, decided without asking (owner, issue #184, version 0.6.5)
- **Owner:** after-hours 5m signals and orders until 20:00, one daily-bar basis, then strategies on combined bars; do it the best way and bring only the result; the after-hours market is 16:00-20:00.
- **Decision:** (1) POST / PRE 5m and 60m signals made possible (the vendor's own documented look-back); (2) day bars aligned to the final official candle nightly; (3) the switch of the strategies to combined bars is NOT done: it needs the readiness report first (>= 90 % of managed stocks with 5 days of combined bars) because the labels differ for 2 of 11 stocks.
- **기존 기준 / 충돌:** the vendor rule that regular-session 5m orders expire at 15:30 (FIX13) stays: the POST session has its own references; the vendor look-back of 100 / 48 bars for POST / PRE conflicted with its own comment and is replaced.
- **예상 결함:** more POST / PRE paper buys; weaker 5m volume test inside a session; engine hash changed; not device verified.

## 2026-11-27: After-hours score same as regular, closing auction, after-close work (owner, issue #184, version 0.6.5)
- **Owner:** the after-hours score must be used for the reference-bar buy permission exactly like the regular session ("똑같이 써"); asked whether all stock strategies take part in the after-hours session; why the after-close work does not run (screenshots: waiting, then paused on another Wi-Fi); KRX continuous trading is 09:00-15:20, 15:20-15:30 is a single-price auction (frozen quote, no matching, price fixed at 15:30).
- **Decision:** the after-hours score is published as the current score (fresh within 10 minutes); the engine does not match 15:20-15:30; not-allowed IP / network / request limit pause the after-close work 5 minutes with the reason and burn no attempt; the card explains the wait until 20:05.
- **After-hours participation by strategy (vendor design, checked in code):** reference-bar (AT): entries and exits in NXT PRE and POST 16:00-20:00 (5m / 60m signals now possible); close-betting: buys only 15:10-15:20, exits also in POST for eligible stocks; MA stock: exits in POST for eligible stocks, new entries only in continuous regular time (explicit vendor rule); supply-demand: records the after-hours eligibility, matches only in continuous regular time; MarketTrend stock: regular session only. Not changed: whether MA, supply-demand and MarketTrend should also ENTER in the after-hours session is the owner's decision.
- **예상 결함:** the fill at the closing single price is not modelled; more POST / PRE paper buys; not device verified.

## 2026-11-27: After-hours trading for MA, MarketTrend and supply-demand; unified bar series (owner, issue #185, version 0.6.6)
- **Owner:** "시간외에도 가능하게 변경하고 레거시 엑셀에도 반영해 / 마켓트렌드도 시장외에서도 거래가능하게 / 수급매매도 시장외 거래가능 / KRX 하고 NXT 가 통합이 되는데 KRX 것을 보면 되잖아 / 준비를 90%하면 되잖아 ... 알아서 작업시작하고 결과물만".
- **Decision:** MA new entries also 16:00-19:59:15 (stocks tradable after hours); MarketTrend 30m / 60m entries and exits through POST; supply-demand fills in POST like regular; reference-bar after-hours volume history = regular bars + extended bars as one series. Closing auction 15:20-15:30 and 15:30-16:00 stay without trading.
- **Legacy workbook (R6):** sheet `11.27` of NEW_LEGACY11.18 (copy of 11.22, red notes for reference bar, MA, MarketTrend, close-betting "unchanged" / supply-demand, common).
- **기존 기준 / 충돌:** replaces the 0.6.5 text "MA / supply-demand enter only in continuous regular time; MarketTrend regular only" and the vendor rule "no new entry after hours".
- **예상 결함:** more after-hours paper trades; 5m / 60m after-hours signals still rare (must beat regular-session volume); GMO POST matching and MarketTrend POST bars not verified on a device; engine hash changed.

## 2026-11-28: Closing auction is not a missing candle; no single-price fill (owner, issue #186, version 0.6.7)
- **Owner:** "단일가 체결은 안 해도 돼. 다만 그 시간을 누락봉으로 치지 말라는 거야. 15시 30분에 뭔가 체결하는 걸 바라는 게 아니야."
- **Decision:** the 15:30 single-price fill stays NOT modelled and is dropped from the open list; 15:20-15:30 is excluded from every missing-candle / unobserved-minute count (380 minute regular day, no repair of those minutes); the combined-candle fill runs on its own thread and its readiness report is repeated until the fill is finished.
- **기존 기준 / 충돌:** replaces the 0.6.5 note "the fill at the single closing price at 15:30 is not modelled" as an open item.
- **예상 결함:** the unobserved minutes already stored keep the old +10 per night; engine hash changed; not device verified.

## 2026-11-28: One freshness rule for every strategy, stock and coin, buy and sell (owner, issue #187, version 0.6.8)
- **Owner:** "모든 전략에 일괄 적용해 왜 일부만 적용해. 매도도 내 매도 목표가격에 내가 팔고자 하는 물량만큼 수량이 존재한다면 3초 룰 적용하지 말고 그 가격 오면 매도할 것. 코인 주식 둘 다 적용."
- **Decision:** the 3 second test is replaced everywhere (vendor engine, overlays, coin) by `fresh_rule_v0680`: a book nobody replaced stays usable up to 2 minutes and a queued trade print up to 115 seconds while the real-time line is alive; a dead line keeps 3 seconds. A sell whose target price has the displayed quantity does not wait for a fresh message.
- **기존 기준 / 충돌:** replaces the 3 s book / print rules of reference-bar, supply-demand, MA, MarketTrend, close-betting and coin (and the quiet-stock-only change of 0.5.8). Manual sales keep 3 s.
- **예상 결함:** an unsubscribed (rotated-out) stock can be traded on a book up to 2 minutes old; stops can be executed from a print that waited up to 115 s; more paper fills; not device verified.

## 2026-11-28: Coin MarketTrend entries and coin book path (owner, issue #188, version 0.6.9)
- **Owner:** "마켓트렌드 신규매수가 없다" (after the legacy patch); asked whether it is the market or the code, and to fix the other coin errors.
- **Decision:** MarketTrend coin: the candle that just closed is fetched first for held and armed pairs and the lap restarts at the boundary; a print is not consumed before the candle exists; no fixed 10 s / 3 s test is left in the entry. Coin books: no write transaction for a market nobody holds. The entry rule and the one-position-per-coin policy are unchanged.
- **기존 기준 / 충돌:** none with the workbook; replaces the 45 s history refresh of the coin MarketTrend pairs after a boundary.
- **예상 결함:** more candle requests right after a boundary (held / armed pairs first); a newly opened position is seen by the book path within 0.5 s; the vendor per-book write transaction remains; not device verified.

## 2026-11-28: Version behaviour history kept on GitHub and used for every update (owner, rule R17)
- **Owner:** "그전엔 마켓트렌드 오류가 없다가 몇 버전 패치 이후로 이렇게 되었는지 확인하고, 각 버전별로 어떤 오류가 발생했고 어떤 건 정상작동인지 깃허브에서 이력관리를 하고 (나한텐 보낼 필요 없지만) 업데이트할 때 참고해서 작업".
- **Decision:** `docs/artitrade/VERSION_BEHAVIOR_HISTORY.md` (device measurements per version, NORMAL behaviours, per-module memory, recurring defect patterns, device baseline) is read before every change and extended after every export analysis and delivery; registered as standing rule R17 and linked from `CLAUDE.md` / `AGENTS.md`.
- **Finding for the MarketTrend question:** no version regression; the coin entry code is unchanged in its decisive parts since the first export; the buy gap of 11-27/28 is few qualified signals meeting latent defects (fixed in 0.6.9). Details in the file, section 4.4.
- **예상 결함:** the file only helps if it is kept current; counts come from owner exports (aggregated), not device verification.

## 2026-11-29: Strategy stop / run switch per strategy and per time frame, coin and stock (owner, 0.7.3 #192)
- **Owner:** "코인 주식 둘다 전략 자체 운영을 중단, 실행 할수있는 기능 ... 전략 운영이 정지되면 매수대기에도 안걸려야하고 같은 전략의 다른 시간봉에서 중지된 시간봉 전략때문에 종목을 선정못하는 상황도 없어야해 (5분봉 중단 -> 1시간봉에서 사져야함)".
- **Decision:** stop / run per market, strategy and time frame (coin: reference, MA, MarketTrend; stock: AT, MA, MarketTrend, GMO, close). A stopped scope creates no candidate, waiting order, watch or fill; its waiting orders are cancelled; it is filtered out before the cross-frame choice. Exits and holdings are never touched. Existing triggers, thresholds, timeframes and ledgers are unchanged; the switch only removes a scope from NEW entries.
- **예상 결함:** resting GMO buy orders that were already placed are not cancelled; a stopped strategy that holds positions keeps managing their exits (by design); the Java dialog is compiled only in CI.

## 2026-11-29: A coin with no recent trade is not a stale price - MA entry is judged on the candle and the displayed quantity (owner, 0.7.9 #198)
- **Owner:** "캔들을 안만드는게 아니라 가격대의 변화가 없으니 직선형태로 캔들을 만드는거지. 그런 캔들이더라도 내 기준에 부합한다면 그리고 그 가격에 매수할수있는 수량이 있다면 사는거지" and "거래대금 상위 종목 다 보는데 거래가 없다고 그걸 무시해?"
- **Decision:** the coin MA entry is evaluated by the clock at close-7..-3 s (inside the unchanged 10..2 s window) for every verified symbol with its LAST transaction price (any age, public REST); a symbol that passes the unchanged rule gets one REST order book; the native paper fill uses the whole displayed ask quantity. No age limit on the last trade, but ONLY while the connection is normal (owner 2026-11-29: network + exchange both fine): the coin stream must be alive and the public REST call must succeed, otherwise the scan is skipped with a visible row (`MA_CLOCK_SKIPPED_*`); the price is the exchange's current price fetched at that moment and the buy is against the displayed ask quantity. Waiting MA orders get their newest book every 0.5 s.
- **예상 결함:** one more public REST ticker call per frame close; the "genuine trade inside 10..2 s" wording of the original rule no longer applies to quiet coins (owner decision above); 6 of 40 sampled rows were feed-side missed trades and are not fixed by this version.

## 2026-11-29: MarketTrend tracking time per frame; stock MA like coin (owner, 0.8.0 #199)
- **Owner:** "주식도 이렇게 바꿔 / 마켓트렌드 주식 코인 둘다 일봉은 2주 트래킹하고 1시간봉은 48시간 30분봉은 24시간 트래킹해"
- **Decision:** tracking = the time an armed RSI(20)<=30 watch stays valid for the entry: 30m 24 h, 60m 48 h, day 2 weeks (336 h), coin and stock (was 24 h / 24 h / 4 days). Hold times of open Trend positions are NOT changed (30m 100 h, 60m 192 h, day 360 h). Stock MA: the quiet-stock inquiry (ka10004) runs only while the broker stream is alive; a stopped MA frame makes no inquiry; an unusable inquiry leaves a visible row.
- **예상 결함:** a longer watch lets an older RSI dip trigger a later buy; "tracking" was read as the RSI watch time (not the hold time) - owner to correct if the hold time was meant; stock MA unverified until a trading day export.

## 2026-11-29: Coin MA scan range = top 50 by 24h value (owner, 0.8.1 #200)
- **Owner:** "50개로 늘리고 이거까지 반영해서 apk 줘" (after the KERNEL 30m screenshot: rule fired, coin ranked 51, outside the top 35).
- **Decision:** coin scan list / candles / books / MA waiting tab = top 50 by 24h KRW value (was 35); the MA ledger may enter any of the 50. The coin REFERENCE strategy keeps its new-entry gate at the first 35 (not asked to change). Trend already uses its own top 50.
- **예상 결함:** about 43% more candle requests / subscriptions / book frames (the book worker was already behind); coins ranked 36-50 are thinner (displayed ask quantity limits the paper fill); a coin ranked 51+ is still outside.

## 2026-11-29: Coin reference entries also top 50 (owner, 0.8.2 #201)
- **Owner:** "ㅇㅇ 늘려" (after the question whether the reference strategy could use the same 50 coins as MA and Trend, since the scanner already covers them).
- **Decision:** the coin reference ledger receives the same top-50 list as MA (the 0.8.1 wrapper that kept it at 35 is removed). Reference 30m / 60m stay stopped by the owner switch.
- **예상 결함:** more reference candidates / waiting orders on thinner rank 36-50 coins; shared wallet slots and the 4-coin position limit; negligible extra request load (the scanner already covers 50).

## 2026-11-29: Take-profits the app was blind to are booked from real trade records (owner, 0.8.3 #202)
- **Owner:** "실제 기록이잖아 그러니 충돌을 안하는게 맞지" (about booking a missed take-profit from the exchange's real trade records) and "이 문제는 이전 버전들에서 반복적으로 처리해왔어 ... 마치 처음인 것처럼 보고한다는 그 수준미달".
- **Decision:** a resting take-profit (stage 1 / 2) that the exchange would have filled while the app was blind (outage, restart, phone off) is booked at the TARGET price at the time of the first real public trade at or above it, once the trades at or above the target cover the stage quantity. Candle highs alone never fill. App-evaluated exits are not replayed. Coverage: 0.5.7 stock GMO (candles, owner-approved then), 0.8.3 coin MA; the other strategies are listed as NOT covered until delivered.
- **예상 결함:** a trade at exactly the target is treated like a live print (queue unknown); extra REST per pass; the other strategies still miss blind-time targets until their version.

## 2026-11-29: Abnormal ledger registrations are rebuilt, ledger and dashboard profit follow (owner, 0.8.4 #203)
- **Owner:** "앞선 O 종목처럼 비정상적으로 원장등록 되어있는거 전부 정상으로 돌려놔 ... 대시보드에 뜨는 수익, 원장에 기록된 수익 전부를 바꾸라는거야. 내가 말한 것만 한정해서 진행하지 말고."
- **Decision:** CLOSED coin MA UP positions whose resting take-profit stage(s) the exchange would have filled while the app was blind are rebuilt from real public trade records (stage sales at target price / trade time, exit quantity reduced, all sale P&L and wallet cash / realized recomputed, remainder re-judged once at the first price the app recorded again). Backup + `repair_log_v0840` witness; positions older than 7 days (no real trade records) are listed, not changed. This is an explicit owner authorization narrower than "delete the cycle" (0.1.2 / 11-19) and it keeps the BUY and the recorded exit unless the rules say otherwise.
- **예상 결함:** the remainder re-judgment is a judgment (positions without a price record keep their recorded exit); coin reference / Trend and stock ledgers are NOT repaired by this version.

## 2026-11-29: Same recovery + repair for every strategy; no silent skips; older positions via candles (owner, 0.8.5 #204)
- **Owner:** "코인 마켓트렌드, 코인 기준봉, 주식 MA, 주식 마켓트렌드는 아직 같은 복구가 없습니다 > 진행 못했다는 소리하지마 ... 내가 원하는 결과물을 가져와", "28개는 왜 체결기록이 없어", "뭘 고친거니?"
- **Decision:** coin reference, coin / stock MarketTrend and stock MA get the 0.8.3 live recovery and the 0.8.4 closed-position repair. Positions older than the 7 days Upbit keeps trade records for are checked with the exchange's 1-minute candles (a high strictly above a resting sell's price proves it was executed; booked at the END of that minute; volume must cover the stage); stock uses the stored official bars. Every pass leaves a visible issue row; an inconsistent cash chain no longer blocks a repair.
- **예상 결함:** the remainder of closed positions keeps its recorded exit for the four new engines; the minute-end booking time is conservative; stock engines are tested on synthetic ledgers only; stock AT and GMO history are not covered.

## 2026-11-29: Trading block "원장 무결성 오류" after 0.8.4 is released only after the guard re-proves the ledgers (owner screenshot 23:26, 0.8.5 #204)
- **Owner:** "뭘 고친거니? 도대체" + screenshot of the block screen.
- **Decision:** repair backups never live inside the guarded ledger tree; a stored block is released only when the unchanged guard check passes again; a real rollback stays blocked; the screen shows the re-check result.
- **예상 결함:** the phone trigger is inferred, not proven; Java part compiled in CI only.

## 2026-11-30: After a stage is sold the stop that follows applies to repaired positions too (owner, 0.8.6 #206)
- **Owner:** screenshot of the repaired KRW-DKA card: "1차 매도를 한 이후라면 손절가가 매수타점으로 잡히는 거 아냐?"
- **Decision:** rule unchanged (after the first sale everything is sold at entry +1 %, after the second at the first target). For a stage the REPAIR inserts (the app never knew it), the repair replays the stop along the exchange record (trade list, else candle low) up to the recorded exit; a stage 2 that the market reached only after the stop is not booked. A stage the app recorded itself keeps the app's own exit. A manual exit of the user and a position with more than 20 stage fills are never rewritten (found on KRW-PIEVERSE: the 0.8.5 repair would have lowered its profit by 6,777).
- **예상 결함:** the bid at the time may differ from the trade price; stock MA (midpoint rule) and the closed-bar lookback stop are not replayed; the live recovery of OPEN positions judges the remainder at the current price.

## 2026-11-30: Stock MA clock pass screens the whole verified universe (owner question, 0.8.7 #207)
- **Owner:** "주식 MA 마켓트렌드 매수 안하는게 적합후보가 없어서 그런거야 아니면 코드 결함이야" (with the stock error export).
- **Decision:** answer from the data first (MA: code defect; MarketTrend: no candidate today plus a history defect), fix the proven one. Entry rules unchanged; the clock pass now visits every KRX-verified stock with a known last trade today instead of only stocks that already have a candidate / position.
- **예상 결함:** the REST inquiry is throttled to 0.5 s apart (about 16 firing stocks per 8 s window); stock MarketTrend history starvation is still open.

## 2026-11-30: A history export is never aborted by one bad file (owner, 0.8.8 #208)
- **Owner:** screenshot "연구 ZIP 저장 실패 · DatabaseError: file is not a database" + "원장 이력 추출 안 되는 오류 수정".
- **Decision:** every file is snapshotted on its own; a file that is not SQLite is copied raw and flagged `NOT_A_SQLITE_FILE_COPIED_RAW` in `analysis/bundle_index.json`; other failures name the file; ledger-repair safety backups are not exported as ledgers. Nothing is deleted or repaired by the exporter.
- **예상 결함:** which file was bad on the phone is unknown until the next export is read; a damaged SQLite file with a valid header still stops the export (now with its name).

## 2026-11-30: Screens say when their data is old; stock MarketTrend history is built during the session (owner, 0.8.9 #209 #210)
- **Owner:** "시장 점수 미출력 오류 수정", "주식 연결 오류라는데 첫번째 사진에는 정상 연결인 것처럼 보이는 이유 오류 수정", "이 이력 부족은 ... 원인 수정해".
- **Decision:** the stock feed card follows the fresher of its cache and the link monitor and shows 상태 갱신 지연 when its data is older than 20 s; the market score lane has its own ticker and a late score is shown with its age (10 min) instead of blank; stock MarketTrend closed 30m / 60m history is derived from live 5m bars during the session and armed / held pairs get the REST priority the coin lap has had since 0.6.9. Entry rules unchanged.
- **예상 결함:** why the engine stalled at 10:16 is unknown; stocks without live 5m bars still wait for the broker (throttled).

## 2026-11-30: The relationship map is generated, complete and enforced (owner, 0.9.0 #211)
- **Owner:** "모든 기능들 간의 관계성 및 도식화 꾸준히 업데이트 하고 있는 거 맞아? ... 원장을 건드렸으면 원장과 관계있는 모든 기능에 문제가 없는지 파악하고 ... 너 스스로 그걸 확인하면서 작업하랬는데 왜 안 되고 있지?"
- **Decision:** rule R20 (USER_STANDING_RULES): impact_check.py before and after every change, verdicts in the entry, generated map with data coupling, validator enforcement from 0.8.9. 0.8.9's own review found that its derived bars would displace official bars: fixed in 0.9.0 (in-memory).
- **예상 결함:** the scan is static (regex over source): dynamic monkeypatch chains and the vendor engine inside the assets archive are not covered; a verdict can still be wrong, the validator only enforces that one exists.

## 2026-11-30: Dashboard holding profit follows the holdings cards for every stock strategy (owner, 0.9.1 #212)
- **Owner:** "주식 전략들 보유중 종목 대시보드 연동 안되는 오류 수정 / 나머지 기능들 대시보드 및 원장에 잘 연동되는지 확인 후 필요사항 수정".
- **Decision:** one valuation (the holdings cards' `tradePnL`) for AT / MA / close / MarketTrend / gmo at strategy and frame level; unknown price shows "—"; ledger invariants audited on export copies (`ledger_dashboard_audit.py`): 0 findings.
- **예상 결함:** live marks not verified on a device; GMO / close ledgers were empty in the exports.

## 2026-11-30: Buy-limit reduction by reward/risk and by market score is REMOVED from the policy (owner, issue #216, version 0.9.3)
- **Owner instruction:** "손익비와 시장점수에 따른 매수한도 줄이기는 정책에서 제외하고 레거시에도 기록해" (after the strategy effectiveness study, `docs/artitrade/research/STRATEGY_TUNING_20261130.md` section 12).
- **기존 기준 설정일 / 기존 기준 (now superseded):** 2026-11-21 (0.2.0, #132): MA / MarketTrend buy at half the per-symbol limit while the score <= -10; 2026-11-22 (0.2.9, #144 / 0.3.0): the regime table (DOWN / SIDEWAYS x score bands -> 50 % / 70 % / 100 % of the limit); 2026-11-23 (0.3.4 #149, 0.3.5 #150): reward/risk <= 1:0.5 -> amount x (ratio / 0.5), floor 0.1, for AT / MA / MarketTrend, coin and stock. Top-ups no longer refill above the reward/risk-sized amount fixed at the BUY.
- **Now active:** every buy and top-up uses the full per-symbol limit (seed // max positions) regardless of the market score, the market regime and the planned reward/risk. `SIZING_ENABLED = False` in `rr_size_v0340` and `market_regime_v0290`. The planned reward/risk (ratio, gain %, loss %) and the factor the old rule would have used (`would_be_factor`, `factor_would_be`) are still stored with every buy so the effect can be re-measured.
- **Not changed (different rules, they stop entries instead of reducing the limit):** no NEW MA / MarketTrend entry at a high score in a DOWN / SIDEWAYS regime (table `no_buy_at`), the coin +40 block, the reference-bar (AT) market-score gate and its UP exception, the +20 % surge filter. The owner has not asked to remove these.
- **LEGACY workbook:** the sheets of `NEW LEGACY11.18_rev1.xlsx` that carry the half-limit / regime / 1:0.5 rows (sheets 11.21, 11.22, 11.23) are superseded by this entry; the next workbook revision should delete those rows. This file and `docs/artitrade/VERSION_BEHAVIOR_HISTORY.md` are the record until then.
- **Evidence:** the rule reduced the loss only by investing less (return on invested -0.40 % vs -0.42 % without it, 213 coin trades 11-10..11-30); on stock AT the planned ratio >= 0.5 group lost more per trade but on one trading day.
- **예상 결함:** buy amounts are larger in a falling market, so one wide-stop loss costs more; ledger totals before and after 0.9.3 are not comparable in invested amount; device behaviour unverified.

## 2026-11-30: Stock reference-bar (AT) buy is forbidden at ATR10 >= 10 % (owner, issue #217, version 0.9.4)
- **Owner instruction:** "주식 기준봉 atr10퍼 이상 매수 금지로 바꿔" (after the limit-cut proposal of `STRATEGY_TUNING_20261130.md` section 24).
- **Now active:** a stock AT buy (every timeframe: 5m, 30m, 60m, day; D19 depth buy and legacy buy) is refused while the symbol's ATR10 is 10 % or more. ATR10 = mean of (high - low) / close over the 10 completed DAILY bars before today (bars table, frame day; today's partial bar never used). The order stays PENDING and is re-checked on every touch, so it can fill later when the ATR10 falls below 10 %. Fewer than 10 daily bars or an unreadable table never blocks (counted in `at_atr_filter_v094.UNVERIFIED_COUNT`). Held positions, sells and every other strategy are untouched.
- **Not covered (owner did not ask):** coin reference bar (better at high ATR in the study), MA, MarketTrend (coin and stock). The proposed 50 % limit cut for these situations is NOT applied; buy-limit reductions stay removed (0.9.3).
- **Evidence and its limits:** 16 of 34 AT positions had ATR10 >= 10 %: -48,338 KRW (-2.20 % each) vs -14,084 KRW (-0.58 %); a -10 % fall within 72 h in 59 % vs 6 %. 30m 11 vs 16 positions, 60m 4 vs 2, 5m 1 vs 0. In-sample, 9 days, falling market; the average-return difference is not significant and the halves disagree. Re-measure with the next export (`FINDINGS_INDEX.md` C19).
- **예상 결함:** fewer entries on volatile small caps (also the possible winners: of the 16, 1 was a manual win); the first days after a listing (< 10 daily bars) are not blocked; the threshold uses the daily bars of the app's own table, which can differ from the HTS ATR.

## 2026-11-30: Coin MA entry no longer requires the MA120 slope to be down (owner, issue #219, version 0.9.6)
- **Owner instruction:** "코인 MA 이거 왜 매수 안한 원인 ... 120선 기울기가 상승으로 되어있어서라면 그거는 제거해. 나머지 조건만 살려둬" (KRW-EUL screenshots).
- **기존 기준 (v065 contract, owner sheet 11.20):** REVERSAL_UP = the MA120 slope is down (delta < 0) AND the four short lines 5/10/20/60 all rise AND all four are below MA120, first forming, at close-10 .. close-2 s.
- **Now active (coin MA, every coin frame that is not stopped):** REVERSAL_UP = the four short lines 5/10/20/60 all rise AND all four are below MA120, first forming (the first bar where this holds), at close-10 .. close-2 s. The MA120 slope is not checked. Reason codes of a refused bar read `NO_SIMULTANEOUS_SHORT4_UP` (not `..._120_DOWN`) for coin.
- **Unchanged:** stock MA (still MA120 down; the owner named coin), the forced SELL rule (120 up / four lines above and down), targets, stops, fills, sizing (full limit since 0.9.3), the stopped scopes (coin MA 5m).
- **Evidence:** KRW-EUL 30m 11-30 09:29:54 `UP_RULE_NO_SIMULTANEOUS_SHORT4_UP_120_DOWN` with ma_120_delta +0.725; replay on the public candles: only the MA120 slope refused the 09:00 bar (close 1,082). The 5m case of 11-29 22:20 was MA60 still falling (MA120 down): not changed, the 22:25 bar qualified.
- **예상 결함:** more coin MA entries, including continuation entries under a rising MA120 and spike candles (EUL +17 % bars: the fill is at the spike price); nothing measures them yet; the entry can also be refused later by book / fill rules (15 s fill deadline).

## 2026-12-04: Supply-demand D+1 buy fills the WHOLE per-stock limit at or below the condition price (owner, issue #228, version 1.0.4)
- **Owner instruction:** "수급매매 12월 3일 피제이전자 ... 니가 매수한 가격에서 계속 물량이 나오고 있어서 1종목 최대한도까지 충분히 주워담았어야지 왜 11만 7천원어치만 매수한거야 ... 조건(목표가거나 그 아래) 맞으면 한도까지 채우라했잖아".
- **기존 기준설정일 / 기존 기준:** 2026-11-27 (#166, #167, 0.5.1 / 0.5.2): three rungs - the condition price (30 % of the per-stock limit), 1 % below (35 %), 2 % below that (35 %); a rung is bought when the price comes to it; "먼저 체결되면 그걸로 끝, 추가매수 없음" (#168).
- **새 지시와 충돌하는 부분:** the 1 % / 2 % lower rungs. 12-03: condition 4,930, rungs 4,930 / 4,880 / 4,780; the stock traded at 4,885 (ask 4,885, size 83) all day: rung 1 bought 24 shares (30 %, 117,257 won), rungs 2 / 3 (limits 4,880 / 4,780) were never touched, 26 hours later they were still `NEW`.
- **Now active (1.0.4):** `Preplanner.LADDER_DROPS_ACTIVE = (0, 0, 0)`: all three rungs sit at the condition price (shares 30 / 35 / 35 % of the limit). A start at or below the condition buys the whole limit now at the current price (the `_GAP` order of 0.5.1: one order for the whole amount, filled progressively by the displayed ask size); a start above it leaves the rungs resting at the condition price and every print / ask that comes down to it fills the rest. Unchanged: D+1 window only, no buy after an exit started (#168), per-stock limit, wallet cash, 3 s freshness, real-mode stop. The 0.5.1 geometry stays selectable for tests (`LADDER_DROPS`).
- **예상 결함:** the whole limit is invested at the first price at or below the condition (no averaging down: the 1 % / 2 % cheaper rungs are gone); a thin book fills only what is displayed and the rest follows on later books; a stock that keeps falling after the buy now carries the full weight. Not seen on a device.

## 2026-12-04: The market-score band table measures finished trades by the score at the BUY (owner, issue #228, version 1.0.4)
- **Owner instruction:** the average change per market-score band (stock and coin) is no longer "how far held positions moved while a band was active"; it is by the score at which each trade was BOUGHT ("-100점일 때 샀는데 매도시 3% 수익이 났다면 -100~-81 구간에 평균 3%"); "지금까지 축적된 기존 자료는 폐기"; record the buy score and the sell score of every trade in the ledger and use both in the analysis tab.
- **기존 기준:** `market_research_v033.ScoreLedger` cohort (`cohort_segments` / `cohort_positions`): per band the mean of (latest - start) return of the positions held while the band was active (0.3.3 / 0.6.x).
- **Now active (1.0.4):** `trade_score_v104` joins the permanent score journal (`score_events`) to every trade row (`buy_score` at the BUY, `sell_score` at the SELL, ages; a value older than 1 h is not used) and to every holding card; each stamped row is stored once in `trade_scores_v104`. The cohort tables are deleted once (marker `COHORT_DISCARDED_V104`) and no longer written; the band clock (observed time) and the journal stay. The market tab and the analysis tab (`AnalysisV0990`: bands, suggestions of kind SCORE and BTC) use the finished trades by buy-score band. Old trades are included because the journal covers them (stock since 11-18, coin since 11-17): they are not "old data" of the discarded cohort.
- **예상 결함:** trades bought where the journal has a gap > 1 h (after-hours, phone off) stay out of the table; MarketTrend / GMO rows that do not pass `_attach_policy_symbol` / `_position_facts` carry no score; BTC bands only for coins whose follow label exists (0.10.0 on); hindsight: bands found in the same data.

## 2026-12-04: Version numbers are single digits (owner, version 1.0.4)
- See `USER_STANDING_RULES.md` R1 (amendment of 2026-12-04): after x.9.9 comes (x+1).0.0; `0.10.x` is read as `1.0.x`; this build is `1.0.4`.

## 2026-12-04 (later): Supply-demand D+1 rungs - 0.5 % and 2 % below the condition price (owner, issue #229, version 1.0.5; replaces the 1.0.4 flat rungs)
- **Owner instruction:** "1차 0.5% 2차 2퍼로 수정" (after the 1.0.4 report that every rung sat on the condition price).
- **기존 기준설정일 / 기존 기준:** 2026-11-27 (0.5.1, #166): rung 2 = 1 % below rung 1, rung 3 = 2 % below rung 2; 2026-12-04 (1.0.4, #228): all rungs on the condition price.
- **새 지시와 충돌하는 부분:** both. Read as: rung 1 = the condition price (30 % of the per-stock limit), rung 2 = 0.5 % below the CONDITION price (35 %), rung 3 = 2 % below the CONDITION price (35 %); each drop is measured from the condition price (not chained). If the owner meant chained drops (0.5 % below rung 1, 2 % below rung 2) it is one constant (`LADDER_FROM_CONDITION`).
- **Now active (1.0.5):** `Preplanner.LADDER_DROPS_ACTIVE = (0, 0.005, 0.02)`, `LADDER_FROM_CONDITION = True`. PJ전자 12-03 (condition 4,930, ask 4,885): rungs 4,930 / 4,905 / 4,830 -> rungs 1 and 2 are bought at once at the current price (65 % of the limit), rung 3 rests and fills when a trade comes down to 4,830. Unchanged: D+1 window only, no buy after an exit started (#168), per-stock limit, wallet cash, 3 s freshness, gap below every rung = everything at the current price, real-mode stop.
- **예상 결함:** a stock that trades only between rung 2 and 1 tick above rung 3 never fills rung 3 (about 35 % of the limit stays unbought); the cheaper rungs are paper limit orders without queue proof (R15 listing). Not seen on a device.


## 2026-12-04 (later): Holding period on stock holding cards in trading days; supply-demand sell day = session 16 (owner, issue #231, version 1.0.7)
- **Owner instruction:** "보유종목 탭에서 시점 카드에 보유 기간 적어놓는거를 거래일 기준으로 바꾸라 ... 매도일은 16일로 해".
- **기존 기준설정일 / 기존 기준:** the engine rule has been trading-session based since the vendor engine (`Settings.final_open_day = 16`, `D+16_OPEN`; buy day = session 1); the card showed elapsed calendar time ("N일 N시간").
- **새 지시와 충돌하는 부분:** none for the rule (unchanged: sell at the open of session 16, on a fresh KRX quote); only the card text changes. "16일" is read as the 16th session counting the buy day as 1 (the engine's own D+16).
- **Now active (1.0.7):** every STOCK holding card shows `N거래일째`; supply-demand adds `· 16일째 (MM-DD) 시초 매도`, on the day `오늘 매도일`, after it `매도일 경과`; a stock row with a saved `hold_diagnostic.hold_days` (stock AT) shows `· H일째 (MM-DD) 만기`. Coin cards keep the elapsed time. `HoldSessions.java`; closed days mirror `d_calendar.STATIC_CLOSED` (test).
- **예상 결함:** a closure added at run time (`krx_closed_dates.txt`) is unknown to the card (count one too high on that day); the card shows the planned day, not a sale (a sale still needs a fresh KRX print; 12-04 export: held codes got no evaluated price after 11-26).

## 2026-12-04 (later): Virtual short of the coin reference-bar / MA entries on the Bybit top-50 (owner, issue #232, version 1.0.8)
- **Owner instruction:** "새로운 거래소 api 주면 그 거래소의 거래대금 상위 50개를 지금 조건으로 숏치면 되잖아" -> Bybit ("바이비트 되게 만들어봐"); samples of the public tickers / klines supplied.
- **기존 기준설정일 / 기존 기준:** coin reference-bar and MA are long-only on the Upbit top-50 (0.8.2); real orders disabled; coin MarketTrend wins as a long and is NOT flipped.
- **새 지시와 충돌하는 부분:** none for the live strategies (they are unchanged). R15 (paper = real process): the shadow needs only public data now; a real short would need a derivatives account, keys and a venue the owner can use - not done here, no key anywhere.
- **Now active (1.0.8):** `short_shadow_v108` runs the UNCHANGED strategy functions on the closed Bybit candles (5m / 30m / 60m) of the 50 USDT perpetuals with the highest `turnover24h` (stablecoin bases excluded), creates a pending virtual order at the strategy's own limit (the reference-bar low) for its order life, fills when a 1-minute candle trades to it, then follows three legs from the same fill: LONG, SHORT_SAME (same widths), SHORT_MIRROR (the long's stop is the short's target). Exits: first-target gain / stop distance of `new_legacy_1118_policy.targets`, the strategy's holding time; costs taker 0.055 % / maker 0.02 %, funding, half spread; stop first when a candle touches both sides. Files `coin/short_shadow_v108.jsonl`, `..._state.json`, `..._status.json` (travel with every export); `coin/short_shadow_v108_off` stops it.
- **예상 결함:** the long leg here is a simplified one-stage version, not the Upbit ledger; tick size inferred; funding rate read at the poll stands for the settlement; Bybit may not be reachable from the phone (count in the status file); evidence comes from whatever regime the coming weeks have (a falling regime again proves little); nothing is verified on a device; no screen yet (1.0.9).

## 2026-12-04 (later): Screen for the virtual short, same-candle touches counted (owner, issue #233, version 1.0.9)
- **Owner instruction:** "성과화면은 최소한 가져와라. 깔끔하고 보기 좋게. UI 고급스럽게" and the question whether candles alone can miss a take profit / stop because the order of price moves is unknown.
- **기존 기준설정일 / 기존 기준:** 1.0.8 (#232) recorded the virtual short in files only; exits are judged on 1-minute candles, stop first when both sides are touched in one candle.
- **새 지시와 충돌하는 부분:** none; display only.
- **Now active (1.0.9):** the analysis tab (scope all / coin) opens with the block "가상 숏 · Bybit 상위 50": link chip (연결 정상 / 응답 없음 / 대기 중), three tiles (롱 / 숏 같은 폭 / 숏 거울) with average %, win rate and n (the best average outlined), per-strategy averages (기준봉 / MA), counts (fills, expired, pending, open), the 12 latest closed trades, a footnote with the number of results decided inside one 1-minute candle; under 30 trades it says the sample is too small. Source: `coin/short_shadow_v108_summary.json` written by the shadow every 60 s and when a trade closes.
- **예상 결함:** a candle never misses a touch (high / low cover the whole minute) but the order inside the minute is unknown: flagged `ambiguous` and counted (stop first); if that share is material the Bybit trade stream is the next step. The block is as old as the last write; the Java block was compiled only by CI.

## 2026-12-04 (later): Holding period of the holding cards as DD:HH:MM (n/limit), stock and coin (owner, issue #234, version 1.1.0; replaces the 1.0.7 wording)
- **Owner instruction:** the 1.0.7 text was clipped on the left; "보유기간 01:10:23(일, 시간, 분) (14/16) 이렇게 간단하게 표시해. 그리고 왜 코인부분은 보유기간 형식 안바꿔. 코인도 홀딩기간이 있잖아."
- **기존 기준설정일 / 기존 기준:** 1.0.7 (#231): "N거래일째 · 16일째 (MM-DD) 시초 매도" for stock, elapsed text for coin.
- **새 지시와 충돌하는 부분:** none (display only; the supply-demand sell session 16 is unchanged).
- **Now active (1.1.0):** every holding card shows `DD:HH:MM (n/limit)`: DD:HH:MM = elapsed days : hours : minutes since the buy; stock n = today's trading session (buy day = 1), limit = 16 for supply-demand (the sell day), the saved hold limit of other stock rules, none = `(n)`; coin: `(days held / days allowed)` from the position's `hold_until`, e.g. `01:10:23 (1.4/2.5)`; without it the time only.
- **예상 결함:** the time part counts calendar time (weekends too) while n counts sessions; coin MA deadlines are rewritten by the engine; compiled only by CI.

## 2026-12-04 (later): Virtual short - named rule variants and the full mirror (owner, issue #235, version 1.1.1)
- **Owner instruction:** the short mirror's profit-sell must be exactly the opposite of the long's rules (long profit-sell becomes the short's loss-sell and the long's loss-sell the short's profit-sell); "완전거울 칸도 넣고 내가 방금 말한 것도 네이밍 잘해서 넣어".
- **기존 기준설정일 / 기존 기준:** 1.0.8 (#232): three legs with simplified two-line exits (LONG, SHORT_SAME, SHORT_MIRROR).
- **새 지시와 충돌하는 부분:** none for the live strategies (unchanged, paper shadow only). The two statements of the owner are different rules, so both are kept and named.
- **Now active (1.1.1), per fill five legs:** 롱 · 단순 (long, target / stop); 숏 · 맞반대 (the long's widths, direction turned round: target below, stop above); 숏 · 역할교환 (the long's TARGET width becomes the short's STOP width, the long's STOP width the short's TARGET width); 롱 · 실제청산 (the REAL long exit process: 30 % first sale, +1 % protection, 35 % second sale, trailing, return to entry, hard stop, expiry, MA lookback close stop); 숏 · 완전거울 (that same real function run on the price reflected around the entry, i.e. everything the long does with the direction turned round). Screen: two tile groups, five-column table.
- **예상 결함:** the two-line legs are simplified; the full legs follow the real function but not the market-score exit and the engine's confirmed-fill staging; worst-first order inside a candle; funding rate read at the poll; paper only, no key; compiled by CI only.

## 2026-12-04 (later): Names of the six virtual-short legs and the role-swapped staged leg (owner, issue #236, version 1.1.2)
- **Owner instruction:** names 전매(롱) / 전매 기존(숏) / 전매 거울(숏) / 분할(롱) / 분할 기존(숏) / 분할 거울(숏); "거울" = the long's roles swapped, "기존" = the long's widths with the direction turned round; 분할 기존 = staged profit-sells while the price falls and one sharp cut when it rises; 분할 거울 = the long's staged process used for the short's LOSS side, the long's stop as the short's profit; the strategies 기준봉(S) / MA(S) next to 기준봉 / MA with 5m, 30m, 60m, day and a per-position table of the six rules.
- **기존 기준설정일 / 기존 기준:** 1.0.8-1.1.1: five legs, different names ("맞반대" / "역할교환" / "완전거울"); 1.1.1 "완전거울" was the direction-reflected staged leg (now 분할 기존).
- **새 지시와 충돌하는 부분:** none for the live strategies; paper shadow only. The owner's later wish of full strategies with wallets / holdings / fills is NOT part of 1.1.2.
- **Now active (1.1.2):** six legs per fill (names above) in the analysis-tab block, day frame added to the Bybit watch, stop fills at the level or the gap open.
- **예상 결함:** taker / maker split of the swapped leg is an assumption; numbers of 1.1.1 and 1.1.2 are not comparable (fill rule); strategies, wallets and tabs still to do.

## 2026-12-04 (later): Strategies 기준봉(S) and MA(S) - step 1: the ledgers (owner, issue #237, version 1.1.3)
- **Owner instruction:** run the virtual-short strategies like the other ones (기준봉(S) right of 기준봉, MA(S) right of MA; 5m / 30m / 60m / day): dashboard, holdings, fills history, ledger history, market score recorded; wire every connected tab (dashboard integrated, dashboard coin, integrated holdings, integrated daily profit, ...); position ids kept apart.
- **기존 기준설정일 / 기존 기준:** 1.0.8-1.1.2: the virtual short exists only as files + an analysis block.
- **새 지시와 충돌하는 부분:** none for the live strategies. The stock-ledger split ordered earlier is NOT started (paused by the owner).
- **Now active (1.1.3):** two ledgers - `coin/short_ref/short_paper.sqlite3` (기준봉(S)) and `coin/short_ma/short_paper.sqlite3` (MA(S)) - each with 24 wallets (4 frames x 6 rules, coin seeds), positions (one id per rule), executions (open + every sale) and the market score at the buy and at every sale. Own writer thread, own connection, no shared lock. NOT visible on a screen yet.
- **Next:** 1.1.4 tabs + holdings + fills + the six-column per-position table; 1.1.5 dashboards / integrated views / daily profit / analysis; 1.1.6 export / backup / reset checks.
- **예상 결함:** position size 10 % of the wallet seed is a rule of this experiment; USDT prices with KRW notional; the score is the Upbit-based coin score; nothing on a screen.

## 2026-12-04 (later): One-time reset of the trading ledgers (owner "A", issue #238, version 1.1.4)
- **Owner instruction:** start the trading ledgers from zero once; keep candles, the market-score journal, research / error / AI history, settings and keys; run it so that the app does not freeze like the earlier ledger repairs (answered "A로 ㄱㄱ" to the plan).
- **기존 기준설정일 / 기존 기준:** 2026-11-20 (0.1.3) reset of the same ledgers - finished, its DONE file stops a second run.
- **새 지시와 충돌하는 부분:** none; the 0.1.3 cascade also deleted the coin candidate / shadow-trial research rows - NOT repeated now because the owner keeps research (only orders are removed there).
- **Now active (1.1.4):** at the first start after the update, before any engine, every strategy wallet (stock / coin reference, MA, MarketTrend, close-betting and both virtual-short ledgers) goes back to its seed; positions, fills, pending / finished orders and linked rows are removed. GMO (supply-demand) is NOT reset (ask if wanted). Once only (DONE file), backup + restore on failure, anti-rollback witness rebased only for the touched ledgers, a failure never blocks trading.
- **예상 결함:** the trade history disappears from the phone (export the ZIP first); the first start takes longer (24 s here, more on a phone) before the engines begin; not device-verified.

## 2026-12-04 (later): Strategies 기준봉(S) and MA(S) - step 2: tabs, holdings, fills, six-rule table (owner, issue #239, version 1.1.5)
- **Owner instruction:** 기준봉(S) right of 기준봉 and MA(S) right of MA (5m / 30m / 60m / day), holdings, fills history, ledger history, market score at buy and sell, a per-position table (rows = time frame, columns = 전매(롱) | 전매 기존(숏) | 전매 거울(숏) | 분할(롱) | 분할 기존(숏) | 분할 거울(숏)) with the trade details (buy / sell price, time, market score) below it, position ids kept apart.
- **기존 기준설정일 / 기존 기준:** 1.1.3 ledgers existed as files only.
- **새 지시와 충돌하는 부분:** none; the stock ledger split is now ordered again by the owner ("주식 기준봉 원장분리도 포함") and follows in 1.1.6.
- **Now active (1.1.5):** two new tabs in the coin strategy bar, the short ledgers published to the screens in the coin ledger shape (holdings with the rule in the name, fills with entry = BUY / exit = SELL, win rate, frame charts), the six-rule table with a trade detail list under it (tap a cell), the Bybit link chip; a pause / resume switch for the virtual short (both strategies share the one Bybit loop; the Upbit strategies are unaffected); USDT prices are shown with USDT, no force-sell button on a virtual position.
- **Next (1.1.6):** the stock reference-bar ledger gate split and the check of the integrated views (dashboards, integrated holdings, daily profit, analysis) with the short strategies in them.
- **예상 결함:** a short strategy total adds six independent wallets; no stop / target price map on short cards; Java compiled in CI only; not device-verified.

## 2026-12-04 (later): Stock reference-bar ledger split (owner, issue #240, version 1.1.6)
- **Owner instruction:** "주식 기준봉 원장분리도 포함시켜서 해" - split the stock reference-bar (기준봉) ledger like the coin strategies so that no other work freezes it.
- **기존 기준설정일 / 기존 기준:** stock reference bars, candle imports, research writers and screen reads shared ONE ledger gate (DStore.lock); 12-04 export: 1,003 holds of >= 5 s, 5,494 s in total.
- **새 지시와 충돌하는 부분:** none. A second ledger FILE was not made: every writer takes the same Python gate first, so it would not remove the freezes (see issue #240).
- **Now active (1.1.6):** the gate is split into a trading gate and a data gate. Research writers, the start-up preload, the KRX probe, the after-hours copy, the screen snapshot and the rank bookkeeping use the data gate (52 % of the held time in the export); paper ticks, exits, cash and every worker that enqueues signals / edits pending orders keep the trading gate (the fix14 higher-frame and history-indicator loops, 46 % of the held time, stay there on purpose). Off switch: file stock/gate_split_v116_off.
- **예상 결함:** the enqueue loops still hold the trading gate until they are chunked; the SQLite writer lock still serialises the two gates' writes; effect measurable only from the next export (db_gate now has data_gate); not device-verified.

## 2026-12-04 (later): the one-time reset includes the supply-demand ledger (owner, issue #241, version 1.1.6)
- **Owner instruction:** "원장 초기화 = 지금까지 실적 초기화 + 보유종목 전부" - the supply-demand (수급매매) ledger is reset too (the 1.1.4 plan had left it out because of its open position).
- **기존 기준설정일 / 기존 기준:** 1.1.4 plan (2026-12-04): everything except 수급매매.
- **새 지시와 충돌하는 부분:** the 1.1.4 line "GMO excluded" is replaced by this entry (1.1.4 was never installed on the phone).
- **Now active (1.1.6):** at the first start, before any engine: every strategy wallet incl. 수급매매 back to its seed, holdings / orders / fills removed; kept: candles, market-score journal, research / error / AI history, the 수급매매 signals + scores, settings, keys.
- **예상 결함:** the open 수급매매 position disappears without a paper sale; export the history ZIP first if the old record is wanted.

## 2026-12-04 (later): 기준봉(S) / MA(S) compact board per rule (owner, issue #242, version 1.1.7)
- **Owner instruction:** the generic per-time-frame cards hide which strategy is meaningful: separate the result per rule; compact and simple; may leave the old UI frame; premium animation.
- **기존 기준설정일 / 기존 기준:** 1.1.5 / 1.1.6 showed the generic frame cards (0 won) on the two tabs.
- **새 지시와 충돌하는 부분:** the 1.1.5 "six-rule table with detail list" is replaced by the board (same numbers, rule-first layout).
- **Now active (1.1.7):** on 기준봉(S) and MA(S): header with link state and pause, total result, six rule rows (diverging result bar, closed trades, win rate, average %, profit factor, "표본 부족" below 30 trades), tap a rule: time-frame chips, result curve, latest trades with buy / sell price, time and market score. Rows rise in once per visit, bars / numbers glide, the curve draws itself, the detail opens by height; no motion when the system animation scale is 0.
- **예상 결함:** a rule with fewer than 30 trades is only a hint; the curve shows the latest 60 closed trades; compiled in CI only; not device-verified.

## 2026-12-04 (later): integrated dashboard per strategy (owner, issue #243, version 1.1.8)
- **Owner instruction:** summing the short strategy into one row of the integrated list is meaningless; show per strategy, separate stock / coin / short clearly, simple, shapes and numbers, UI freedom, no footnotes.
- **기존 기준설정일 / 기존 기준:** 1.1.6 / 1.1.7 integrated home: one list of all strategies (short as one summed row) + a block per strategy.
- **새 지시와 충돌하는 부분:** the 0.9.8 / 0.2.4 layout (comparison bars, fold-able market blocks) is replaced; the fold state helpers stay for the holdings page.
- **Now active (1.1.8):** three groups - 주식, 코인 · 업비트, 코인 숏 · Bybit 가상 - with the group total; each strategy a tile (result that glides, result bar on one common scale, win-rate ring, closed trades, held positions; tap = open the strategy); the two short strategies as full-width tiles with six rule columns (전매 / 분할 x 롱 / 기존 / 거울). The hero keeps total, 확정 and 보유. The combined realised-result chart stays at the bottom.
- **예상 결함:** the per-strategy realised / held split bars and sparklines are no longer on this page (they stay on each strategy page); compiled in CI only; not device-verified.

## 2026-12-04 (later): the price of an open virtual short position (owner question, issue #244, version 1.1.9)
- **Owner question:** is the Bybit price the one of the last 15 s poll? Answer: the poll fetches the ticker every 15 s (price as of that request); exits are decided on closed 1-minute candles. While checking, the price of an open position was found to be never written (it stayed at the entry; the card showed the entry fee as the evaluated profit, e.g. -110).
- **기존 기준설정일 / 기존 기준:** 1.1.3 - 1.1.8: mark = entry for ever.
- **새 지시와 충돌하는 부분:** none.
- **Now active (1.1.9):** after each poll the latest ticker price is written to every open leg: the holding card shows it, the evaluated profit and the integrated held figure move with it.
- **예상 결함:** the card price is up to ~15 s old; exits still wait for the closed 1-minute candle.

## 2026-12-05: correction of a wrong statement and claim-check rule R22 (owner, issue #245, version 1.2.0)
- **Owner instruction:** the evaluated profit IS shown (-110 won in the 1.1.8 screenshot); find why the statement was wrong and make sure it does not recur.
- **기존 기준설정일 / 기존 기준:** 2026-12-04: "the evaluated profit stays 0" (wrong: it was the entry fee).
- **새 지시와 충돌하는 부분:** none; the wording in the 1.1.9 entries is corrected.
- **Now active (1.2.0):** rule R22 (run the real path before saying what a screen shows, a ledger writer without a caller fails a test, wrong claims are corrected everywhere); the virtual short card has no won price map (stop / buy / target) and says 진입 instead of 매수.
- **예상 결함:** the caller check is textual; older ledgers have no chain test yet.

## 2026-12-05: price lane of the open virtual positions (owner question, issue #246, version 1.2.1)
- **Owner question:** the price is fetched every 15 s - why no change for 1-2 minutes, and can it be faster?
- **기존 기준설정일 / 기존 기준:** 1.1.3 - 1.1.8: the price was never written (fixed in 1.1.9 / 1.2.0); the 15 s poll ran after the whole scan of 50 symbols x 4 frames.
- **새 지시와 충돌하는 부분:** none.
- **Now active (1.2.1):** the price of every held virtual position is refreshed every 3 s by its own lane (start of the cycle and between the symbols of the scan), one small ticker request per held symbol; the cycle sleeps 2 s while a trade is followed; the card says how old the price is ("현재가 · 3초 전"). Exits still wait for the closed 1-minute candle.
- **예상 결함:** the screen refresh (about 6.5 s) limits what is seen; websocket (tick) prices are not built.

## 2026-12-05: the long rules are the reference line, not part of the profit (owner, issue #247, version 1.2.2)
- **Owner instruction:** when the profit of 기준봉(S) / MA(S) is calculated, leave out 전매 롱 and 분할 롱 - they are reference indicators, not shorts. (Also asked: the prices are the real market API, not a test environment - answered: Bybit api.bybit.com production public market data; Upbit api.upbit.com and Kiwoom api.kiwoom.com production hosts; no testnet / mock host in the code.)
- **기존 기준설정일 / 기존 기준:** 1.1.3 - 1.2.1: all six rules summed into the strategy's result, holdings, fills and integrated figures.
- **새 지시와 충돌하는 부분:** the 1.1.7 / 1.1.8 "6가지 규칙 합계" wording is replaced by "숏 4가지 규칙 합계".
- **Now active (1.2.2):** the strategy result, holdings, fills, win rate, per-frame counts and wallets of the hub record are the four short rules (전매 기존 / 전매 거울 / 분할 기존 / 분할 거울); the two long rules are still recorded and shown on the board and in the integrated tile, grey and tagged 참고, never the best rule.
- **예상 결함:** no holdings / fills page entry for the long rules; the long wallets still hold cash that is not counted.

## 2026-12-05: the shorts are not part of the integrated dashboard profit (owner, issue #248, version 1.2.3)
- **Owner instruction:** do not reflect 기준봉(S) / MA(S) in the profit on the integrated dashboard.
- **기존 기준설정일 / 기존 기준:** 1.1.8 - 1.2.2: the integrated home added every strategy, the shorts included.
- **새 지시와 충돌하는 부분:** none.
- **Now active (1.2.3):** the hero (전체 손익, 확정, 보유) and the combined realised curve of the integrated home use the real strategies only; the short group is still shown (labelled "합계 제외") with its own total.
- **예상 결함:** the integrated daily profit, analysis and integrated holdings pages still include the shorts (the order was for the dashboard).

## 2026-12-05: program-wide UI freedom, step 1 (owner, issue #249, version 1.2.4)
- **Owner instruction:** UI freedom for the whole program: animation, premium design, compact, graphs / lines / shapes rather than text and numbers.
- **기존 기준설정일 / 기존 기준:** strategy home = stack of foldable time-frame cards; integrated holdings top = two text-and-bar rows + fold buttons.
- **새 지시와 충돌하는 부분:** the 0.2.4 / 0.2.5 / 0.10.x "frame cards + fold all" layout is replaced (its tests updated).
- **Now active (1.2.4):** the strategy home is one board: result (glides) with 확정 / 보유 pills and the win-rate ring, four glyph chips (held / waiting / bought / sold) that open the lists, time-frame chips with result and bar, the curve of the chosen scope (draws itself); integrated holdings top = donut per strategy + summed result + profit / loss / not valued counters. Entrance once per visit; no motion when the system animation scale is 0.
- **Next steps (not done yet):** daily profit calendar, analysis, market page, the list pages (holdings of one strategy, pending, fills), the operation page, the drawer.
- **예상 결함:** the per-frame fold state is unused; per-frame split bars are gone from the home; not device-verified.

## 2026-12-05: short strategies in the operation settings and the stop dialog; stop dialog no longer flickers (owner, issues #250 / #251, version 1.2.5)
- **Owner instruction:** add 기준봉(S) / MA(S) to 운용설정(금액) and to 운영중단; the stop window keeps refreshing / jumping to the top / flickering; move the 운영중단 button directly under 운용설정 in the drawer.
- **기존 기준설정일 / 기존 기준:** the short loop had one on/off flag for the whole loop and fixed wallet seeds; the stop dialog was dismissed and rebuilt 1.1 s after every tap; the stop button was the last button of the drawer.
- **새 지시와 충돌하는 부분:** none (the whole-loop flag file still works and is cleared by the board button).
- **Now active (1.2.5):** per strategy and per time frame pause and wallet seed for the shorts, in coin/short_control_v125.json, read by the short loop each cycle. Pause = no new signals, pending virtual orders cancelled, held virtual positions keep their exit rules. Seed change moves seed and cash of that frame's wallets by the same amount. The stop dialog is built once and the check marks are updated in place. The stop row sits directly under the operation setting row.
- **예상 결함:** takes effect at the next short cycle (seconds); a seed change also reaches the two long reference wallets of that frame; no max-holding field for the shorts; not device-verified.

## 2026-12-05: Bybit link shows "응답 없음" after the network and the program were restarted (owner, issue #252, version 1.2.6)
- **Owner report:** internet and program both stopped; after turning them on again the short board says 응답 없음.
- **기존 기준설정일 / 기존 기준:** 1.0.9 - 1.2.5: link OK = a Bybit answer within 3 minutes, taken from `last_ok_at` that was set only at the end of a whole scan cycle (written at most every 60 s); after a failed cycle the loop paused up to 5 minutes.
- **새 지시와 충돌하는 부분:** none.
- **Now active (1.2.6):** every answered Bybit request stamps the time; the status file gets it every 10 s from inside the scan; a restart starts from an empty status (shown as waiting, not as an hours-old time); the pause after failures is at most 40 s. A real outage still shows 응답 없음 after 3 minutes.
- **예상 결함:** a Bybit block on the phone's network (HTTP 403) still shows 응답 없음 (correct); one more small file write every 10 s; not device-verified.

## 2026-12-05: no coin listed less than 3 months, in EVERY coin strategy (owner, issue #253, version 1.2.7)
- **Owner instruction:** "내가 상장 3개월 미만 종목 사지 말라했잖아" (after MarketTrend bought KRW-MEME2 three days after its listing and sold it at -15 %).
- **기존 기준설정일 / 기존 기준:** 2026-11-27 (0.4.3, workbook pink text): the rule was recorded next to coin MA and implemented for coin MA only.
- **새 지시와 충돌하는 부분:** the 0.4.3 scope "coin MA only" is widened to every coin strategy (MA, MarketTrend, reference bar) and the Bybit virtual shorts.
- **Now active (1.2.7):** a NEW coin entry is refused when the KRW daily candles show the coin listed less than 90 days ago, or when the age cannot be read (missing evidence is not permission); checked in the shared MA / MarketTrend decision and in the reference-bar gate. Held positions keep their exits. The virtual shorts skip perpetuals launched less than 90 days ago (Bybit launch time, read every 6 h).
- **예상 결함:** fewer coin entries; a network failure blocks new coin entries until the age is read (cached per day); stock not covered (the rule was given for coins); not device-verified.

## 2026-12-05: market score no longer decides a buy, every strategy (owner, issue #254, version 1.2.8)
- **Owner instruction:** "시장점수 조건 없애 모든 전략에 대해서".
- **기존 기준설정일 / 기존 기준:** NEW LEGACY 11.18 D5 + 0.2.9 (11-22): reference bar (stock + coin) buys only at a fresh positive score unless the symbol is UP; MA / MarketTrend no NEW buy at >= +5 (DOWN) / >= +10 (SIDEWAYS); 0.4.3 (11-27 pink text): coin no buy at >= +40, coin reference no buy at a negative score.
- **새 지시와 충돌하는 부분:** all of the above are switched off (one switch `ENTRY_SCORE_GATES`, old rules kept behind it).
- **Now active (1.2.8):** no strategy refuses a NEW buy because of the market score (or because the score is stale / missing). The score is still recorded at every buy and sell. Still on: the reference-bar exit at score -10 for positions bought at a positive score (an exit; say if it should go too), the coin listing rule (1.2.7), surge / ATR filters, buy-size factors stay off (0.9.3).
- **예상 결함:** more buys in falling markets; not device-verified.

## 2026-12-05: the virtual MA short uses the real coin MA entry rule (owner question, issue #255, version 1.2.9)
- **Owner question:** the coin MA 5m was the most traded strategy, why does MA(S) have no waiting order and no fill?
- **기존 기준설정일 / 기존 기준:** 1.0.8 (12-04): the shadow's MA signal = `coin_ma_engine.ma_reference_decision` (the app replaces it by the completed-bear-reversal rule: no signal on live candles).
- **새 지시와 충돌하는 부분:** none (R15: the paper follows the real process).
- **Now active (1.2.9):** MA(S) signal = the real coin MA entry REVERSAL_UP (5 / 10 / 20 / 60 lines all rising, all below MA120, first formed; coin: MA120 slope not checked) judged on the closed Bybit candle, filled at the next 1-minute open like the real immediate buy; first target / stop / hold as the MA policy.
- **예상 결함:** the real MA judges at close - 10..2 s with the live price, the shadow with the final close; many MA signals per day (about 2 per coin-day on 5m); not device-verified.

## 2026-12-05: record the MarketTrend bid and the order-book depth at every coin buy (owner, issue #256, version 1.3.0)
- **Owner instruction:** "1, 3번 기록 해야해" (MarketTrend buy bid; order-book depth).
- **기존 기준설정일 / 기존 기준:** 0.9.2 (#213): `fill_quote_v092` keeps the best bid / ask and the top-level sizes of the BUY; MarketTrend had no bid (`BID_NOT_PASSED_TO_THE_BUY_PATH`); no depth anywhere.
- **새 지시와 충돌하는 부분:** none (record only).
- **Now active (1.3.0):** the MarketTrend BUY record carries the bid and its size of the quote it bought with. Every coin BUY (MA, reference bar, MarketTrend) gets a 15-level order-book snapshot (both sides, sizes, 5- and 15-level values, spread) read from the public Upbit API by a background thread right after the fill, stored in `coin/fill_depth_v130.sqlite3` (own file, included in the export). A failed read leaves a row with a note. Nothing decides, sizes or blocks anything.
- **예상 결함:** the depth is a snapshot about a second AFTER the fill, not the book the fill saw; one more small public request per coin buy; stock MarketTrend gets the bid but no depth; the SELL side and the 2-minute spread history are not recorded yet; not device-verified.

## 2026-12-06: BTC follow / unrelated / opposite is judged by correlation (owner, issue #257, version 1.3.1)
- **Owner instruction:** "5번만 적용하고" (of the list: replace the BTC follow / unrelated label by the correlation); earlier: "current BTC follow / unrelated distinction is a mess, everything comes out unrelated".
- **기존 기준설정일 / 기존 기준:** 0.10.0 (#223): FOLLOW = |coin| >= 3 x |BTC| in the same bar of a BTC surge / plunge >= 2 %, same direction; OPPOSITE = opposite direction; else UNRELATED; the majority of at least 3 observations is the label.
- **새 지시와 충돌하는 부분:** the 3 x rule is replaced (it labelled all 58 coins of a 2-year study UNRELATED).
- **Now active (1.3.1):** per coin and frame the app stores the correlation (and beta) of the coin's bar-to-bar returns with BTC's over the bars both have (>= 30); the label uses the longest frame that has one (day, 60m, 30m, 5m): FOLLOW >= 0.40, OPPOSITE <= -0.20, otherwise UNRELATED. Holding / fill rows show `BTC추종 0.71 (60분)`. The BTC-overbought rule of the reference bar is unchanged. Display only: no order, size or exit changes. Of the other items of the 2026-12-05 list nothing is built.
- **예상 결함:** a short window (5m: about 16 hours) gives a noisy value and a coin can flip between labels as the window moves (a 6-day window put EGLD at -0.27 while its 180-day correlation is +0.04); no label until 30 shared bars exist; the old surge-bar record stays in the file unused; not device-verified.

## 2026-12-06: 기준봉(S) / MA(S) are viewable only, in no profit figure anywhere (owner, issue #258, version 1.3.2, source only - no apk handed over yet)
- **Owner instruction:** "기준봉(S) / MA(S) must not be in the profit; also not in the integrated daily profit; only viewable on the screen, not in the profit value"; do the work now, ship it with the next apk, do not hand over an apk now.
- **기존 기준설정일 / 기존 기준:** 1.2.3 (2026-12-05): only the hero and the realised curve of the integrated home left the shorts out; the daily profit, analysis and integrated holdings still included them (recorded as a known leftover).
- **새 지시와 충돌하는 부분:** none; it removes the known leftover.
- **Now active (1.3.2 source):** under 통합 and under 코인 + 전체 the daily profit calendar, the analysis tab and the market research panel leave the shorts out; they appear only when the short chip itself is picked (own values). The integrated holdings page still lists the short holdings but they are not in the count, the summed result, the profit / loss counters or the donut; their group says "합계 제외".
- **예상 결함:** a future screen that loops over the strategy list can sum the shorts again (test counts the loops); the shadow-short block of the analysis tab is a separate block with its own figures; the history lists show short fills in the all-strategy filter (counts only, no sum); not device-verified; the apk is not built.

## 2026-12-06: compact integrated home from the owner's sketch (owner, issue #259, version 1.3.2, source only - no apk handed over yet)
- **Owner instruction:** sketch of the home (group header with total and 펼치기, one row per strategy with a win-rate bar under the name, 확정 / 보유 bars with amounts), then "the whole program UI compact, no core content cut" (R25). Confirmed readings: the bar under the name = 승률, the right-hand word = the amount in won.
- **기존 기준설정일 / 기존 기준:** 1.1.8 (#243): three groups of two-column tiles (big card per strategy with total, bar, win ring).
- **새 지시와 충돌하는 부분:** the per-strategy total and the ring are replaced by the two lines and the win-rate bar.
- **Now active (1.3.2 source):** each group has a header (name, total in won, 접기 / 펼치기); a strategy is one row (name + holdings badge, win-rate bar and `승률 N% · 청산 N건`, 확정 and 보유 bars with won amounts); a strategy with no trade and no holding is a single line `거래 없음`; the Bybit short group keeps its six-rule tile (units added).
- **예상 결함:** the per-strategy total is not a separate figure any more (확정 + 보유); the other screens of request 34 are not compacted yet; not seen on a device; apk not built.

## 2026-12-06: the compact sketch applies to the integrated AND the per-strategy dashboard only; holdings untouched (owner, issue #260, version 1.3.2, source only)
- **Owner instruction:** "apply it to the whole program - holdings need no change - only the integrated + per-strategy dashboards"; stop asking whether to continue.
- **기존 기준설정일 / 기존 기준:** 1.2.4 (#249): strategy board with a 58 dp win ring, two pills, 52 dp count chips, 96 dp curve.
- **새 지시와 충돌하는 부분:** none; it narrows the scope of R25 (holdings, lists and other pages are NOT changed).
- **Now active (1.3.2 source):** the per-strategy dashboard hero = total in won, a thin win-rate bar with `승률 N% · 청산 N건`, and the 확정 / 보유 bars with won amounts; count chips (보유 / 대기 / 매수 / 매도) are 42 dp and carry 건; frame chips and the curve title carry 원.
- **예상 결함:** the win ring is gone (a thin bar plus text replaces it); not seen on a device; apk not built.

## 2026-12-06: market-count limit stays top-50 for existing strategies; only the future 스와핑 strategy may use all markets (owner, no version, no code change)
- **Owner instruction:** "existing strategies stay on top-50; apply the unlimited setting to the 스와핑 strategy only" (answer to the proposal to make `MARKET_LIMIT` a setting, 5-minute frames at 50, 30m/60m/day at all 304).
- **기존 기준:** `coin_universe_v0800.MARKET_LIMIT=50`, market_trend `[:50]`, short_shadow Bybit top-50 - all unchanged.
- **새 지시와 충돌하는 부분:** the earlier proposal (unlock 30m/60m/day for every strategy) is NOT adopted; the unlock is per strategy and only for 스와핑.
- **Now active:** nothing changes in the program; when the 스와핑 strategy is built its market limit is its own setting (all markets), default for everything else = 50.
- **예상 결함:** research on the pair used the top-50 limit (cost ~402,487원 of profit vs all markets); the all-market result is therefore an upper bound until the strategy is built and run live on paper.

## 2026-12-06: 스와핑 becomes a formal paper strategy; the reference-bar strategy of coins and stocks is discarded (owner, issue #261, version 1.3.3)
- **Owner instruction:** "name the first-ranked plan 스와핑, 30 % withdrawal, one complete strategy, build it into the program; it is for real, not a test; discard the reference-bar strategy of stocks and coins and put 스와핑 in its place; seed 2,000,000 won; version 1.3.3 (the owner said 1.3.2; 1.3.1 was already delivered on 12-06 01:43, the open work shipped as 1.3.2, so the swap is 1.3.3)".
- **기존 기준설정일 / 기존 기준:** 2026-11-18 workbook and 2026-11-19 overrides (reference-bar strategies of coins and stocks are active strategies, owner-defined rules); 2026-12-06 CANDIDATES.md: 스와핑 (후보1+후보3) 'NOT adopted'.
- **새 지시와 충돌하는 부분:** (1) the reference-bar strategy (coin `reference`, stock `at`) takes no new entry any more (positions already held keep their exits; a stop is not a sale); (2) 스와핑 now means 후보1 + 후보4 and is adopted; (3) the first-ranked plan's lone-signal filter is NOT built (not knowable at order time).
- **Now active (1.3.3 source):** `strategy_pause_v0730.RETIRED` (coin/reference, stock/at: always paused, cannot be resumed from the screen); coin strategy `swap` (swap_engine_v133 / swap_v133 / swap_ledger_v133 / swap_hub_v133): daily scan at 09:03 KST, orders for the next day only, own ledger coin/swap/swap_paper.sqlite3, seed 2,000,000 won, 1/5 per entry, <= 5 positions, <= 2 entries a day, 30 % of a positive month withdrawn; the market limit of the program (top 50) stays for the other strategies, swap uses the top 60 (OPEN_REQUESTS 35).
- **예상 결함:** stock has no 스와핑 (the stock reference-bar slot only shows 기준봉(폐기)); paper fills are the research fill rule on the finished daily candle, not a live quote; the research seed of 5,000,000 won is scaled to 2,000,000 won (percentages equal, order sizes of 400,000 won each are above the exchange minimum); first signals appear only on the first regime-fitting day after the apk is installed; not device verified; no real order.

## 2026-12-06: 스와핑 entry size = 1/5 of the account at the moment of the entry (rule D; owner, issue #262, version 1.3.4)
- **Owner instruction:** "keep A (30 % of a positive month withdrawn at the month end) but size at 1/5 of the account at that moment", then "D, go, give the apk" (rule B, 30 % of every winning trade, was calculated and not chosen).
- **기존 기준설정일 / 기존 기준:** 2026-12-06 (1.3.3, #261): one entry = 1/5 of the account at the START of the month.
- **새 지시와 충돌하는 부분:** the entry size follows the account of the moment (cash + invested, the withdrawn money excluded) instead of the month start; the withdrawal stays monthly.
- **Now active (1.3.4 source):** `swap_engine_v133.Book.enter`; research basis +2,035,334 won (+101.8 %) against +2,005,337 won, losing months 7 both, max fall 7.3 % both (ENTRY_EDGE section 52 addendum).
- **예상 결함:** a larger single entry after a winning stretch (largest 615,826 won on the research basis against 575,124 won) and a 13,000 won larger worst single loss (-213,522 won against -200,596 won); not device verified; no real order.

## 2026-12-06: the discarded reference-bar strategy is removed from every screen, no '(폐기)' label (owner, issue #263, version 1.3.5)
- **Owner instruction:** "I said discard the reference-bar strategy and you wrote 기준봉(폐기) everywhere; scrap it, do you not know what discard means".
- **기존 기준설정일 / 기존 기준:** 2026-12-06 (1.3.3, #261): the reference-bar strategy of coins and stocks takes no new entry and stays on the screens labelled 기준봉(폐기).
- **새 지시와 충돌하는 부분:** the strategy must not be on any screen: no tab, no home tile, no operation-settings block, no pause row, no label.
- **Now active (1.3.5 source):** `strategyList()` leaves coin `general` and stock `at` out; the one exception is an open position or a waiting order of it (it must never become invisible): it then shows as a plain 기준봉 tab until it is closed. New entries stay blocked (`strategy_pause_v0730.RETIRED`). Old trades keep their record text in the history.
- **예상 결함:** the virtual shorts 기준봉(S) are NOT touched (separate request, viewable only); the history rows of old trades still say 기준봉; not device verified.

## 2026-12-06: 스와핑 gets candidate 6 (long in a bear panic, 3-day hold) as a third entry kind (owner: 'run a randomization check; if valid, build the apk at once', issue #265, version 1.3.7)
- **Owner instruction:** add candidate 6 to 스와핑 (option A: one account), protect it against a bear market that keeps falling, run the randomization check, build the apk if valid.
- **Now active:** BTC below its 50-day line, RSI(2) < 10, >= 6 coins down >= 5 % -> resting buy limit 8 % below the close; exit close > MA5 (next open) or the 3rd day close; shares the 5 slots / 2 entries a day / 1/5 of the account / 30 % monthly withdrawal with candidates 1 and 4; PAPER only.
- **새 지시와 충돌하는 부분:** the 10-day hold of the researched candidate 6 is replaced by 3 days (ENTRY_EDGE section 64); 'one position per coin' of the program is stricter than the research.

## 2026-12-06: 스와핑 account: 20 % withdrawal and the month-end refill (owner: 'withdraw 20 % with the month-end refill', issue #266, version 1.3.8)
- **Owner instruction:** instead of 30 % of a positive month, withdraw 20 %; at the month end of a month that is a net loss, make the loss good from the withdrawn savings, all of them if the savings are smaller than the loss.
- **Now active:** entry size = 1/5 of the account at the moment of the entry (unchanged); at each month end (UTC, month = month of the exit): profit > 0 -> 20 % to the savings; profit < 0 -> min(savings, loss) back into the account; the savings never go negative; PAPER only.
- **새 지시와 충돌하는 부분:** the 30 % withdrawal of 1.3.3 (issue #261) is replaced.

## 2026-12-06: 스와핑 daily entry limit lifted; real-trading cautions saved (owner: 'lift it and give the apk', 'remember this for real trading', issue #267, version 1.3.9)
- **Owner instruction:** lift the 2-new-entries-a-day limit; save the cautions for real trading in memory or GitHub.
- **Now active:** the 5 slots are the only cap on entries (PER_DAY = 5); PAPER only; before any real order read `docs/artitrade/LIVE_TRADING_PRECONDITIONS.md` (USER_STANDING_RULES R28, CLAUDE.md).
- **새 지시와 충돌하는 부분:** the 'at most 2 new entries a day' of 1.3.3 (issue #261) is replaced.

## 2026-12-06: no buy of a coin under a delisting warning (owner: 'a coin with a delisting warning must not be bought', issue #269, version 1.4.1)
- **Owner instruction:** a coin that carries a delisting warning must not be bought.
- **Now active:** every coin strategy (MA, MarketTrend, reference bar via the shared gate `buy_record_v0430.coin_listing_block`, and the swap strategy) makes no NEW buy of a KRW market that Upbit lists as 유의 종목 (`market_event.warning`); if the list cannot be read at all, no new buy; held positions keep their exits; the Bybit short leg is not blocked.
- **새 지시와 충돌하는 부분:** none.

## 2026-12-06: dashboard layout and switches (owner, five screenshots, issue #270, version 1.4.2)
- **Owner instruction:** win-rate bar half, 확정 / 보유 bars double; line chart directly under the result card (integrated + each strategy dashboard); no coin short on the dashboard; folded group still shows its bars; scrapped 기준봉 tabs really gone; compact per-time-frame 확정 / 보유 + curve in each strategy dashboard; different shape for different content, the result bigger than the counts; premium motion; holding-period text not cut; a time frame stopped in 운영설정 is hidden from the dashboard, shown again when running.
- **Now active:** `dashboardList()` is the only list of the dashboard (no discarded strategy, no coin short); `strategyStopped()` hides a stopped time frame (or all frames of a stopped strategy); the holdings lists keep an open position of a discarded strategy (`strategyListHeld`); the coin shorts keep their ledgers, switches and holdings rows.
- **새 지시와 충돌하는 부분:** the 1.3.2 'shorts shown but not summed' group on the integrated home and the 1.3.5 'open position keeps the discarded strategy visible' exception are replaced on the dashboard (holdings keep it).

## 2026-12-07: strategy dashboard tiles as bars and the three things to know (owner, screenshot, issue #271, version 1.4.3)
- **Owner instruction:** the 확정 / 보유 of the time-frame tiles as bars, the result bigger, shapes instead of text where possible; fill the empty bottom with a summary of the three things the user must know about the strategy from the accumulated history.
- **Now active:** each strategy dashboard ends with the card "꼭 알아야 할 3가지" (`StrategyInsights.of(market, strategy)`: exactly three items, numbers with units, dated; edit it together with the research section when an export changes a finding, R21).
- **새 지시와 충돌하는 부분:** the 1.4.2 text lines '확정 / 보유' inside the tiles are replaced by bars (the figures are on the curve card of the chosen time frame).

## 2026-12-07: the three bottom lines are three fixed questions (owner, issue #272, version 1.4.4)
- **Owner instruction:** the summary under each strategy is exactly: (1) BTC trend (long term down, short term up) and its link to the strategy, (2) the pattern when the strategy's trades profit together (from the fill history), (3) a recommended condition to improve the strategy; each ONE line, no rambling.
- **Now active:** `StrategyInsights.of()` answers these three questions per dashboard strategy; the BTC trend in the title is dated (as the owner read it on 2026-12-07) because the app cannot read a BTC trend at run time; edit the lines together with the research sections (R21).
- **새 지시와 충돌하는 부분:** the 1.4.3 free-text items are replaced.

## 2026-12-07: 패턴 card follows the fill history (owner, issue #273, version 1.4.5 - not built yet)
- **Owner instruction:** the card is called 패턴; the pattern and the improvement condition are refreshed with every update of the fill history; the improvement is always the most effective one; do not hand over the APK now, reflect it when the next APK is asked for.
- **Now active (source):** `StrategyPattern.pattern / improvement` from the strategy's SELL rows on every drawing; the BTC line is a dated text.
- **새 지시와 충돌하는 부분:** the 1.4.3 / 1.4.4 fixed research lines for lines 2 and 3 are replaced.

## 2026-12-07: Bybit mark in the header (owner, issue #274, version 1.4.5 - not built yet)
- **Owner instruction:** the Bybit connection state (swapping strategy) belongs in the header next to the internet / Upbit / Kiwoom marks.
- **Now active (source):** fourth mark '바이비트' from a 30-second public Bybit time request; green / amber / red / grey as the other marks.
- **새 지시와 충돌하는 부분:** none.

## 2026-12-08: supply-demand buy-wait - reason and 즉시매수 (owner, issue #275, version 1.4.5 - not built yet)
- **Owner instruction:** explain why an NXT-eligible supply-demand candidate was not bought from 08:00 / after 09:00 although the condition held; the buy-wait row of 수급매매 gets a 즉시매수 button: the program treats the press as the top priority job, compares the current price and the condition value and buys at once if it can.
- **Now active (source):** the buy-wait row shows the wait reason; 즉시매수 = one official order-book inquiry, best ask <= condition price of the recorded ladder -> the ladder is placed and the rungs at or above the ask are bought now against the displayed size (paper only, rung 1 = 30 % of the per-stock limit); otherwise a refusal with the numbers.
- **새 지시와 충돌하는 부분:** none (the ladder, its rungs and the per-stock limit are unchanged).

## 2026-12-08: supply-demand split 60 / 25 / 15 % and per-stock limit from the operation settings (owner, issue #278, version 1.4.7)
- **Owner instruction:** rung 1 = 60 %, rung 2 = 25 %, rung 3 = 15 % of the per-stock limit; the limit is the operation settings' seed / simultaneous holdings (not a fixed number); HD건설기계 ledger set to 4 shares.
- **새 지시와 충돌하는 부분:** the 0.5.1 split 30 / 35 / 35 % is replaced (kept as LADDER_FRACTIONS_V0510 for the 12-03 repair only).

## 2026-12-12: coin MA bear gate + exit change (issue #288, 1.5.8; owner instruction "apply the best result to coin MA only, not stock")
- **기존 기준 설정일:** 2026-11-18 workbook (kept by rev1 2026-11-19/20 and `11.20(2)`).
- **기존 기준:** coin MA REVERSAL_UP buys on every verified upward transition; first target sells 30 %; after the first sale everything is sold at entry +1 %; -15 % hard stop, lookback-low close stop and the hold expiry; no time stop.
- **새 지시와 충돌하는 부분:** (1) 30m / 60m coin MA candidates are registered only when BTC is >= 10.255 % below its 50-day mean, BTC 24 h >= 0, the coin's hourly range (24 bars) >= 0.814 % and the lookback-low stop is <= 15 % away (5m and day unchanged); (2) a position bought through this gate is sold in full when no first sale happened within 24 h; (3) after its first sale the protection line is entry +3 % instead of +1 %.
- **예상 결함:** far fewer entries (replay 872 of 10,434 in three years); a time stop can sell shortly before a rebound; replay is simplified (no app gates / slots) and UNVERIFIED on a device; missing BTC data blocks the entry (fail closed); the blind-time repair still uses the old +1 % reason for gated positions.
- **Decision:** the owner's instruction is treated as the explicit supersession for COIN MA 30m / 60m NEW buys only; stock MA, MarketTrend, reference, supply-demand, close-betting and open positions keep their rules. Evidence: research/COIN_MT_EXIT_20261212.md Part 5-7; replay of the gate as built +1,203,556원 over 2024-2026 (872 entries).

## 2026-12-12: 마켓패닉 replaces the coin MarketTrend entries (issue #289, 1.5.9; owner instruction "마켓트렌드 전략을 없애고 그자리에 마켓패닉으로 대체, 코인에만 적용, 주식은 냅두고")
- **기존 기준 설정일:** 2026-11-18 workbook (coin MarketTrend: RSI20 <= 30 watch, first completed bar above the Bollinger(20,1.5) middle, 30m / 60m / day) and 2026-11-23 / 2026-11-29 rev entries.
- **기존 기준:** coin MarketTrend buys on its rule in four wallets (2,000,000원 each).
- **새 지시와 충돌하는 부분:** the coin MarketTrend takes NO new entry (strategy_pause RETIRED `coin/trend`); 마켓패닉 (PAPER) takes its place: sleeve 패닉 (>= 3 of 5 "extremely cheap" measures + 5-day return <= -20 % + day value >= 1,000,000,000원 -> resting buy limit 5 % under the next open, exit +20 % touch then -2 % trail, 14-day time exit) and sleeve 상대 저평가 (coin/BTC 60-day z <= -2, green day, above its 50-day mean -> next-open buy, 30-day exit); one account 2,000,000원 (10 % / 15 % of the equity per buy, at most 12 open, one per coin, no leverage).
- **예상 결함:** the MT-filter sleeve of the research (3-sleeve sum) is NOT used (research: 2 sleeves better in 2026 only, worse in 2024 / 2025); research is a daily-candle replay with survivorship bias (UNVERIFIED on a device); few trades (about 50 a year); the two sleeves share one cash limit; stock MarketTrend unchanged.
- **Decision:** explicit supersession for COIN MarketTrend NEW entries only; coin positions it already holds keep every exit rule; reference, MA, 스와핑, stock strategies unchanged. Real orders stay disabled (R28). Evidence: research/CHEAP_STUDY_20261211.md section 18, CANDIDATES.md.

## 2026-12-12: 마켓패닉 = THREE sleeves - the coin MarketTrend filter sleeve returns (issue #291, 1.6.1; owner instruction "3조각 기준으로 바꿔줘" / "마켓패닉은 3조각")
- **기존 기준 설정일:** 2026-12-12 entry "마켓패닉 replaces the coin MarketTrend entries" (1.5.9, two sleeves, MarketTrend retired).
- **기존 기준:** coin MarketTrend takes no new entry; 마켓패닉 = 패닉 + 상대 저평가 in one 2,000,000원 paper account.
- **새 지시와 충돌하는 부분:** the coin MarketTrend buys again in its own wallets (30m / 60m only) but ONLY when (1) BTC 24-hour return <= -2.759 %, (2) its lookback-low stop is >= 4.3 % under the entry, (3) the coin closed >= 13.7 % under its 72-hour high; such a position sells ALL at the first target and after 48 hours at the latest (the lookback-low close stop and -15 % stay). 패닉 and 상대 저평가 stay in the 마켓패닉 account.
- **예상 결함:** the third sleeve is NOT in the same account as the other two (research: one account, 12 open, one position per coin, cash shared) - the cap and the one-coin rule are not shared; the research of the sum (3 sleeves: 2024 +155.5 %, 2025 +36.0 %, 2026 +31.5 %; fixed 200,000원: 2026 +23.4 %) is a replay (UNVERIFIED on a device); fewer MarketTrend entries; a missing BTC feed / hourly record blocks the entry; a partial sale leaves the rest to the normal MarketTrend exits.
- **Decision:** explicit owner supersession for the coin MarketTrend ENTRY only; stock MarketTrend, MA, 스와핑 and every old position keep their rules; real orders stay disabled (R28).

## 2026-12-13: 마켓패닉's third sleeve shares the ONE account (issue #295, 1.6.5; owner instruction "3번째 조각 마켓패닉 계좌로 합치기")
- **기존 기준 설정일:** 2026-12-12 entry "마켓패닉 = THREE sleeves ... (1.6.1)" (the third sleeve in the MarketTrend wallets, cap / coin / cash not shared).
- **기존 기준:** the gated coin MarketTrend buys through its own frame wallet (budget = seed / max positions); 패닉 and 상대 저평가 use the 마켓패닉 account of 2,000,000원.
- **새 지시와 충돌하는 부분:** a sleeve buy first asks the 마켓패닉 account (at most 12 open positions over all three sleeves, one position per coin, open cost + new cost <= equity, size 10 % of the equity = 2,000,000원 + realized profit of all three sleeves) and costs exactly that amount; the sleeve's open positions and realized profit count in the 마켓패닉 numbers and screen; the MarketTrend list entry of the coin is hidden (its trades are in 마켓패닉).
- **예상 결함:** the position is still filled, watched and sold by the MarketTrend runtime in its wallet table (the frame wallet's own max positions 30m 10 / 60m 8 still apply); old coin MarketTrend positions (bought before 1.6.1) stay in the hidden MarketTrend list and are not in the 마켓패닉 numbers; replay (3 sleeves, shared account) UNVERIFIED on a device.
- **Decision:** explicit owner supersession of the 1.6.1 limitation; PAPER only (R28).

## 2026-12-13: the app must never end itself because of the program; resting limit buys carry no slippage (issue #296, 1.6.6)
- **기존 기준 설정일:** 2026-11-22 (#146, 0.3.1) hang supervisor: restart the process after 240 s of a stale engine heartbeat; 2026-12-12 마켓패닉 paper entry = limit + 0.5 % slippage.
- **기존 기준:** a stale heartbeat of 240 s ends the process (the Activity is gone, the service returns without the screen); the panic paper limit buy was booked 0.5 % above its limit.
- **새 지시와 충돌하는 부분:** owner 2026-12-13 "a crash caused by the program must not exist" and "a resting limit order has no slippage" (R35). The restart threshold becomes 900 s (a freeze like 2026-11-22 is still recovered; a slow engine is not killed) and the stock MA scan keeps its lock only for one short write transaction (same rows). The paper panic buy is booked AT its limit; exits keep their slippage.
- **예상 결함:** another lock holder than the stock MA scan may stall the engine (the evidence names it in 4 of 5 dumps, not in all); a true freeze now needs 15 minutes to be recovered instead of 4; paper panic results rise by the removed slippage (about +0.5 % on each entry). Device behaviour UNVERIFIED.
- **Decision:** explicit owner supersession; PAPER only (R28).

## 2026-12-13: 채움 (idle-seed filler) joins the 마켓패닉 account (issue #297, 1.6.7; owner "write the plan and give the APK")
- **기존 기준 설정일:** 2026-12-12 마켓패닉 = sleeves 패닉 + 상대 저평가 (+ the gated MarketTrend sleeve, 1.6.1 / 1.6.5).
- **기존 기준:** the seed of 마켓패닉 idles between 패닉 / 상대 저평가 entries; no sleeve trades inside a day.
- **새 지시와 충돌하는 부분:** a FOURTH sleeve buys inside the day (5-minute bars) with 10 % of the equity per buy, shares the 12-position cap, the one-coin rule and the cash, and is sold first (market, -0.1 %) when another sleeve needs the room. PAPER only.
- **예상 결함:** research gain +939,609원 / 3 years assumed fixed 200,000원 buys and the fill time of a 패닉 order at the start of its day; survivorship (20 coins liquid today); the live price replaces the next bar's open; two threads write the account state (lock + re-read). Device behaviour UNVERIFIED.
- **Decision:** explicit owner order; plan `PANIC_FILLER_PLAN_20261213.md`; PAPER only (R28).

## 2026-12-13: candidate 4 (후보4) buys only RSI(2) < 10, and the 스와핑 account gets the idle-seed filler 채움 (issue #298, 1.6.8; owner "change candidate 4 to RSI 10 or below, put 채움 in with it, give me the APK")
- **기존 기준 설정일:** 2026-12-06 (스와핑 FINAL definition: 후보1 short + 후보4 long RSI(2) < 20 + 후보6 flush, one account of 5 slots x 20 %, 20 % monthly withdrawal).
- **기존 기준:** 후보4 orders for every long signal with RSI(2) < 20; the account holds only 후보1 / 후보4 / 후보6 positions; idle slots stay idle.
- **새 지시와 충돌하는 부분:** (1) `LONG_RSI` 20 -> 10: 후보4 loses 342 of 842 signals (3 years, mean +3.18 %, win 64 %), keeps 500 (mean +5.20 %, win 75 %). (2) a FOURTH kind of position, FILL, lives in the account: a fixed 400,000원 (20 % of the seed), 20 liquid coins, BTC 1 h <= -2 % trigger, +3 % limit sale, 24 h market sale, no stop; it takes a slot and cash of the account and is sold at the market (worst-marked first) whenever a 후보1 / 후보4 / 후보6 entry needs the slot, the coin or the cash. The monthly withdrawal / refill counts its profit like any other.
- **예상 결함:** research (2024-01 .. 2026-12-11, 2,000,000원, 스와핑 compounding, 채움 fixed, no withdrawal): +8,831,677 -> +14,204,820원 (RSI < 20) and +15,686,586 -> +23,865,729원 (RSI <= 10); the upper bound (compounding grows one buy to millions of won, the slippage assumptions do not hold at that size); the 342 dropped signals were still positive on average (+3.18 %) - the gain comes from the 5 slots going to deeper dips; the short leg of the research uses Binance perpetual daily bars; survivorship (20 coins liquid today); the FILL thread and the daily scan write one state (lock + re-read); device behaviour UNVERIFIED.
- **Decision:** explicit owner order (2026-12-13); PAPER only (R28).


## 2026-12-13 R37 answer quality contract (owner)
Owner: the assistant answered "cannot" where the standing R16 rule already allowed a night job, listed a replaced strategy, and used "pieces" for 마켓패닉. New standing contract R37 (`ANSWER_CHECKLIST.md`). Supersedes nothing; R36 and R16 stay.

## 2026-12-21: 뉴스매매 v2 (owner forwarded the GEM instruction, issue -26, version 0.3.43 - source only)
- **Superseded:** the 2 % (40,000원) maximum loss per news stock is removed. Only logic errors are refused (no stop, or stop at/above the buy price). One stock's loss is now limited only by the 2,000,000원 seed, the order size and the stop.
- **Superseded:** news read times 07:30-08:10 and hourly -> on KRX trading days every 10 minutes in 07:00, 09:00, 10:00, 11:00, 12:00, 14:00, 15:00, 17:00, 19:30 (30-minute windows); the screen button reads at any time.
- **New, cannot be weakened:** after the first target was touched, price <= entry sells everything; after it, a stop below the entry is refused.
- **Unchanged:** PAPER only, stock only, priority 1 and 2 only, no time limit on a buy order, entries 09:10-15:20, schema 1 directives keep working.

## 2027-01-01: one coin strategy, 통합전략; 스와핑 / 마켓패닉 / 코인 MA only sell what they hold (issue -29, 0.4.2; owner "check AG's newest directive, upgrade the trading strategy and make the EXE")
- **기존 기준 설정일:** 2026-12-13 (스와핑, 마켓패닉 and coin MA each with its own account and entries); standing rule "running strategies are not stopped arbitrarily".
- **기존 기준:** three coin strategies buy independently; the stop switch is the owner's.
- **새 지시와 충돌하는 부분:** AG 20261231_137 (UNIFIED v0.4.2): new buys of swap / panic / ma (and of the coin MarketTrend entry that buys with the 마켓패닉 account) stop for good; their exits, forced sale, ledgers and follow-up highs stay until nothing is held. 통합전략 starts with its own 8,000,000원 in two accounts (Upbit spot 90 / 60 / 40 % by the BTC 50- and 200-day lines, the rest USDT perpetual).
- **예상 결함:** the nine-year figures of the directive are AG's and UNVERIFIED by CC; stops are judged on the daily close, so one short can lose almost its whole slot in a day (seen once in the 2026 replay: -95 % of one slot); today's 100 coins are survivors; device behaviour UNVERIFIED.
- **Decision:** explicit owner order (not an arbitrary stop); PAPER only (R28). No ledger or position is deleted or reset.

## 2027-01-01: 통합전략 shorts get an intraday stop at +60 % (issue -30, 0.4.3; owner "read AG's #140 and do the work")
- **기존 기준 설정일:** 2027-01-01 (0.4.2).
- **기존 기준:** LOW20 / BLEED / REJ are stopped on the daily close only (+12 %), plus the liquidation guard at +95 %.
- **새 지시와 충돌하는 부분:** AG 20270101_140: a closed 5-minute candle of the contract at entry x 1.60 or more buys the short back at once; the daily rules stay. Dollar coins (USDGO, USD1, PYUSD, USDG, RLUSD, USDS) leave the traded list.
- **예상 결함:** the line is judged on closed 5-minute candles, so a faster spike is booked at the worse of the line and the candle open, which can still be better than a real fill; AG's nine-year figures UNVERIFIED by CC.
- **Decision:** explicit owner order; PAPER only (R28).

## 2027-01-02: 실전 0.0.1 trades coins only; stocks stay in the paper program (issue -33, 0.4.4)
- **기존 기준 설정일:** 2026-11 (PAPER only, R28).
- **기존 기준:** one program, paper fills only.
- **새 지시와 충돌하는 부분:** owner 2027-01-02: a second program (실전, same source) makes the coin strategy's fills on the real Upbit and Bybit accounts. Its stock half (Kiwoom connection and buying) is built in but switched off (`edition.LIVE_STOCK`); stocks are tested on in the paper program.
- **예상 결함:** tested against fake exchanges only; a real order was never sent. Spot sales need the program running (Upbit's public API has no stop order).
- **Decision:** explicit owner order. The owner's own holdings are never sold or added to. No ledger of the paper program is touched.

## 2027-01-02: 실전 starts its own new ledger by itself and keeps it on Google Drive under its own name (issue -34, 실전 0.0.2)
- **기존 기준 설정일:** 2026-12 (the program asks on a PC without a ledger: import the phone's ledger or start a new one).
- **기존 기준:** the same question in both programs; the copy of the 실전 ledger stayed on the PC.
- **새 지시와 충돌하는 부분:** owner 2027-01-02: 실전 always begins with a new ledger, so it does not ask. The paper ledger is another ledger and is never deleted. Both are kept on the same Google Drive under names that cannot be mixed up: paper `원장 라이브`, real `실매매 원장` (every file begins with `실매매_`).
- **예상 결함:** the whole backup of the 실전 ledger is made every six hours and when the program ends; the book of real orders follows within a minute, and only while the screen program runs.
- **Decision:** explicit owner order. A ledger that existed and is gone still blocks the start; nothing is replaced silently.

## 2027-01-02: an account without money is no error (owner 22:00, 실전 next version)
- Money is looked at first. A purchase or waiting order that is not made because the account has no money, the seed is used up, the coin is held the other way round, the amount is below the smallest order or no key is saved is not written to the error log. The waiting line says it instead (잔액 부족, 시드 다 씀 ...), and says "거래소에 걸림" only when the order really stands at the exchange. When money arrives the order is placed within about a minute.
- A refusal that passes by itself (too many requests, no connection before the order) is tried again for up to 15 minutes. Small purchases are made as the strategy wants them. A sale of a part at Upbit (minimum 5,000 won) never leaves less than 7,000 won: then everything is sold at once; a part under 5,000 won is raised to what can be sold. Only a fall of the price can bring a holding under the minimum: it is sold as soon as it is worth 5,000 won again.

## 2027-01-02: coin strategy safety and a clean error log (owner 21:00, 실전 0.0.4 and PAPER 0.4.4)
- No new perpetual entry of a market whose contract is more than 5 % away from the Upbit price of the same name (rate = median of all markets, last closed day): it is another coin or even a share (KRW-ON / ONUSDT), or a coin cut off from the world price. Exits of what is held go on.
- Stopped MarketTrend frames load no candles, so their watch reports nothing. Routine lines stay in the files and not on the error screen. The first minute without an Upbit socket is not a broken link.
- 실전: answers of Bybit are shown on the error screen. Once a day and for each new key the program asks whether the key may order; without that right it buys nothing and says so. A key near its last day (14 days) or with the withdrawal right is named.
- 실전: a coin purchase that fails for a moment (no answer, account not readable) is tried again for up to 15 minutes. Waiting coin purchases are withdrawn when the program closes and offered again at the next start.

## 2027-01-02: 실전 connection lights and saved keys (owner 20:16 and 20:22, 실전 0.0.4)
- A light in 실전 is green only when the owner's account was read with the saved key and quotes arrive. Public quotes alone never make it green: "키 없음", "꺼 둠" and "계좌 실패" are written on the light.
- Saving an Upbit or Bybit key applies it to the running engine. The program does not close or restart. The account is read at once; a key that cannot read it is reported in a window.
- A key of another account than the one our holdings are in trades nothing and the record of the holdings stays.
- The paper program is unchanged.

## 2027-01-02: 실전 never reads the folders of older programs on the PC (issue -34 follow-up, 실전 0.0.3)
- **기존 기준 설정일:** 2026-11 (the closing-bet store copied `%LOCALAPPDATA%/CW_STOCK_V1_0` into a ledger without a file of its own).
- **기존 기준:** older holdings were carried over at the first start.
- **새 지시와 충돌하는 부분:** owner 2027-01-02 19:20: a new ledger must start and stay usable. The copied fills of 2026-11 made the guard block the new ledger ten minutes later (PREVIOUS_EPOCH_EXECUTION_REAPPEARED).
- **예상 결함:** none known; the guard itself is unchanged. Tests now start with such an old folder present and run the periodic check.
- **Decision:** defect fix. The old folder is left as it is.
