# ARTITRADE — Functional dependency management

**Single source of truth for maintained critical flows:** [dependency_graph.json](dependency_graph.json). **Version/error status:** [version_issues.json](version_issues.json) and the repository [GitHub Issues](https://github.com/OHM1121/RESALE_ALPHA/issues?q=is%3Aissue+ARTITRADE).

> **2026-11-30:** this hand-drawn diagram was last updated for 0.0.20 and is HISTORICAL. The maintained map is the generated `DEPENDENCY_MAP_GENERATED.md` (module graph + data coupling, rebuilt by `tools/artitrade/render_dependency_map.py` and checked by the validator); the review tool is `tools/artitrade/impact_check.py` (rule R20).

## Main interdependencies (0.0.20, historical)

```mermaid
flowchart TD
 A[Android Activity UI] --> B[Trading Service]
 B --> MON[Service monitor loop: 2.5s turn]
 MON --> HUBP[Optional MSERVER probe 127.0.0.1:8765, backoff 2.5-30s]
 MON --> FL[Fault log: identical faults merged with count]
 B --> C[Fresh Epoch Gate]
 C --> D[Anti Rollback Verification]
 D --> E[StrategyRuntimeBridge]
 E --> F[Python Runtime + Original 8 Wallets]
 K[KRX Kiwoom 0B/0D, ONE socket, 200 slots] --> PARSE[parse_venue_real: drops codes not in market_map]
 PARSE --> F
 PLAN[Subscription planner: candidates first, whole-market floor 5/15] --> K
 RANK[KRX rank by trading value, every 30 min: AT universe] --> MAP[market_map identities]
 MAP --> TREND_STOCK[Stock MarketTrend candidates = AT universe]
 COIN_RANK[Coin MarketTrend TOP50 by 24h value] --> TREND_COIN[Coin MarketTrend candidates]
 TREND_STOCK --> PLAN
 AT_PEND[AT pending orders] --> LIMITX[Per-symbol budget check: unaffordable pending is excluded]
 MA_CAND[MA pending + watched codes] --> PLAN
 CW_CAND[CLOSE pinned + top40] --> PLAN
 MAP --> PARSE
 MAP --> PLAN
 U[Upbit WS / Verified Orderbook] --> F
 F --> G[SQLite Wallet / Orders / Fills]
 G --> H[Runtime.hub_records for_ui Contract]
 H --> I[Python Decorators: Trend / PostExit / MA / Quotes]
 I --> J[Java Display Snapshot]
 J --> A
 G --> L[Research + AI + Post Exit]
 G --> M[Daily Verified Backup]
 S[Market Score: AT/reference only] --> F
 S --> J
 WB[Owner workbook 11.20 rules] --> TR[MarketTrend entry: RSI watch + closed-bar close above Bollinger middle]
 TR --> F
```

## Critical contracts
- **APP_START:** FreshEpochGate → LedgerAntiRollback → Java StrategyRuntimeBridge → Python engine; failed startup may show an Activity but is not running trading.
- **STOCK_FEED:** single Kiwoom WS, official KRX 0B/0D freshness, original AT/MA/GMO/CLOSE/Trend wallets. Rest history is not an executable book. Stock MA preclose has a bounded latest-per-symbol queue.
- **COIN_FEED:** authenticated Upbit ticker/depth, same-market MA/Reference/Trend separate wallets; missing high/low source metadata must not abort other book decisions.
- **HUB_UI:** source SQLite ledger → `android_runtime_v078._hub_records_v078(for_ui)` → Trend → PostExit → PolicyChronology → MA V061 → MA V062 → Stock Quote wrapper → Java bridge → Activity. **Every decorator must retain and forward `for_ui`.** Missing one keyword broke 0.0.5 UI.
- **GMO_EMPTY:** verified zero balances/positions are a healthy fresh epoch, not corruption. Unavailable and actual failures have separate states.
- **BACKUP:** KST +09:00, source SQLite WAL snapshot, independent anti-rollback witness; backup is not a UI export.
- **MKT_TREND_5M:** retired for stock/coin new entry and research. This does **not** retire reference/MA 5m or erase old holdings' exit paths.

## Full-source graph scan
`tools/artitrade/build_source_graph.py` reads (without executing) **all current Python overlays, all 22-archive original EXE strategy Python files, all Java classes and dependency references**, emits `artitrade_source_graph.json`, and labels inferred/dynamic edges as not statically verifiable. The workflow `artitrade-dependency-governance.yml` regenerates and uploads a complete per-commit artifact. If a function is registered dynamically (monkeypatch/callback/serialized event), add it to the critical [dependency_graph.json](dependency_graph.json) manually.

Static references are not equivalent to a validated real broker execution flow. Every missing, unknown or dormant dependency must be disclosed as such, not silently claimed to be inspected.


## Position identity + one-cycle cleanup (0.0.15)
- **POSITION_UID_V015**: original 8 wallet positions/BUY/SELL receipts →
  private epoch-scoped UID sidecar → read-only hub/UI history; no strategy,
  quote, broker or original SQLite wallet writes. Historical closed rows are
  indexed from native source DB, not inferred from symbol+time alone.
- **CFG_SINGLE_PAPER_CLEANUP_V015**: after original old-policy migration and
  before native runtime startup, qualify exactly one historically reported
  coin MA 5m KRW-CFG PAPER position, backup native SQLite, reverse original
  cash/P&L, delete only that position's linked receipts, rebase independent
  witness. Zero or multiple matches are SKIPPED; never bulk ticker deletion.
- Both features require original native regression and Java CI; a GitHub CI
  pass does not prove phone-side migration ran or that any live fill exists.


## 0.0.16 verified preflight visibility and Trend original value provenance
- **PRELOAD_VERIFIED_V016**: original service startup + shared, existing
  Kiwoom/Upbit WS → native preload_gate + KRX 0B/0D / Upbit ticker/book
  + verified completed candle/RSI history → read-only 0.0.16 audit and
  work-item counts → Android status/%/ETA. No new socket/order. 40s UI
  escape leaves original background repair active and never declares ready.
- **TREND_COST_PROVENANCE_V016**: original MT54 position.entry/entry_fee/mark,
  exact native execution.position_id and SELL net_pnl → read-only snapshot
  joined buy unit price/source cost/realized_pct, per-frame PnL → original
  UID display enrichment and Java holdings/execution view. Saved stock mark
  is labelled LAST SAVED NOT LIVE and never controls native SELL orders.
  Original SQLite positions, funds, quantities and policy remain unchanged.

## 0.0.17 native KRX PENDING retry and stock-symbol loading count (Issue #104)
- `STOCK_PENDING_NATIVE_RETRY_V017`: original Kiwoom ONE client →
  verified native `d_multiframe_recovery_fix14.recover_frame` →
  source `v19_higher_frame_audit14` per original pending ID →
  original PAPER D19 BUY and NEW LEGACY signed score/orderbook gate.
  The 0.0.15 phone export showed original PENDING 181 and original
  `LIVE_PARENT_GAP` blocked audits 204. 0.0.16 original retry worker
  dropped DNS exceptions, could lose work before its own 55s throttle,
  and starved retries behind the nonempty scan queue. Fix adds bounded
  retries, pending-priority and preserves actual already VERIFIED
  per-position audits against a delayed global checkpoint; a
  `VERIFIED_RESTORED` frame response with blocked pending audits still
  retries. No original wallet, trade or quote policy changes; never
  turn REST history into a buy or create a synthetic fill.
- `PRELOAD_STOCK_SYMBOLS_V017`: original selected KRX universe `N`
  (459 only when native universe really has 459) →
  one-time native `VERIFIED_RESTORED` historical response per unique code →
  monotonic `loaded/N` Android progress. Variable network audit
  checklists are separate from displayed stock-symbol %; stable count
  persists through Activity recreation. Stock-loaded 100% is NOT a
  working same-venue 0B/0D quote, an eligible market-score BUY, nor
  authenticated broker fill. The pre-existing 40-second bounded UI
  escape may show incomplete background work without falsely saying 100%.
- Regressions: `test_v017_native_pending_retry.py`,
  `test_v017_stock_preload_progress.py`,
  `test_v013_stock_at_pending_to_native_buy.py`, original eight
  wallet PAPER suites and Java compile. CI and original keystore sign
  validation do not prove DEVICE_VERIFIED real buy/market session.

## 0.0.18 NEW LEGACY(11.18) rev1 red-text F6/F7 + critical coin MA POD held exit (#107)
- `NL1118_REV1_VERIFIED_LOW_STOP_V018`: the original **MA upward
  transition signal candle** and original **MarketTrend falling-entry
  signal candle** must be read from the same authentic native officially
  completed KRX or Upbit bars; its LOW is immutable reference. During
  TP1 pending, the signal bar or a later actually completed bar must
  evidence a touch of this LOW, and an officially CLOSED bar must CLOSE
  strictly below the original reference LOW. Only then may the original
  wallet attempt a FULL SELL using current authentic same-venue BID and
  nonzero capacity. Previous MA/Trend `seen_above_entry && bid <= entry`
  no longer authorizes full SELL. The reference-bar strategy remains
  unchanged. NO retroactive sell, candle-HIGH fill or source invention.
- `MA_COIN_HELD_EXIT_PRIORITY_V018`: existing coin MA open holdings
  are examined ahead of regular candidate exploration by a bounded
  independent `~0.12s` best-effort **book freshness observer**.
  It sees only new genuine Upbit WS orderbook BID, timestamp and
  executable depth from the original UpbitPaperRunner single WS,
  passing the intact native v067 policy, SQLite ledger, broker guard,
  dedupe and native execution receipt. There is **no second websocket,
  no standalone broker sell order and NO guarantee of 120ms SELL**:
  slow database/transport and missing BID are still blocking facts.
  A 1m candle HIGH=595 or original ASK=595 cannot fill TP1=594.66
  when original verified BID maxes at 593; the existing
  `nl1118_resting_sells` are PAPER plans, not submitted orders.
- Source scope includes `ma_v067_policy.py`,
  `new_legacy_1118_policy.py`,
  `new_legacy_rev1_low_close.py`,
  `ma_v067_coin_runtime.py`, `ma_v067_stock_runtime.py`,
  `market_trend_1118_runtime.py`,
  `ma_fast_held_exit_v018.py`, and existing runner integration.
  Regression includes original eight wallets, original reference F5,
  old CFG price/path sidecar, TP1/TP2 receipt and no-false-fill.
  DEVICE_VERIFIED requires actual phone and current orderbook evidence.


## 0.0.20 — how the changed parts connect (issues #111, #112, #113, #114, #115, #116)
Delivered as APK `0.0.20` (versionCode 142), based on the released 0.0.18.
Build: source `e24c1fb`, CI run 44716291848, APK SHA256 `94ded941…620d0f`, signer unchanged (`37967ed6…23c6`). CI-verified only; DEVICE_VERIFIED=false.
Build chain note: `network_security_config.xml` (loopback cleartext domains) is now checked by Android lintVital because the APK is no longer debuggable (#112); each `<domain>` must declare `includeSubdomains`.
Next version per owner rule R1: `0.1.0` (`tools/artitrade/next_version.py`).
Status: `SOURCE_FIXED`; CI result and device result are recorded in
`version_issues.json` (`candidate_020`). Nothing here is `DEVICE_VERIFIED`.

### Live stock quotes: who gets a price (#116, #117)
1. **Symbol map** (`LivePaperRunner.market_map` / `krx_market_map`): the stocks the
   feed is allowed to process = the **AT universe** (top-N per market by trading
   value, ETF/ETN excluded, plus pinned holdings), rebuilt every 30 min.
   `parse_venue_real` drops any 0B print whose code is not in it.
2. **Stock MarketTrend candidates = the AT universe** (owner decision, #117).
   `stock_trend_universe_v020` replaces the stock branch of
   `market_trend_runtime_v043._refresh_rank` (no separate Kiwoom ranking request,
   no mismatch with the map). The trading-value TOP50 list remains **coin only**.
   Identity only; no price, order or fill is created there.
3. **Subscription planner** (`stock_priority_runtime_v093.allocate_priority`):
   one Kiwoom socket, at most 200 live slots shared by AT (whole market),
   CLOSE, MA, MarketTrend and GMO with weights 5:4:3:2:1. Order of claims is
   *candidate lists first, whole-market list last*; the whole-market list keeps a
   floor of 5/15 of the free slots and takes the remainder. Held/pending symbols
   stay protected and first. Because stock Trend candidates are the whole
   universe, the Trend band carries only held symbols. Before 0.0.20 the
   whole-market list claimed everything first, so the CLOSE/MA/Trend/GMO lists
   became empty and their candidates were live only ~42% of the time (#116).
4. Who consumes the prices: MarketTrend (`observe_stock_tick`, fresh-quote gate 3 s),
   MA (`ma.watched_codes()` / pending), CLOSE (raw shared messages via
   `at_close_bridge`), AT/GMO (`_new_tick` chain). Market score gates **only**
   AT/reference buys.

### Unaffordable AT pending orders (#115, #117)
`D19PaperEngine._enqueue_signals` creates `v19_orders` (PENDING) →
`stock_limit_exclusion_v020.sweep` (same transaction) compares the one-share cost
(limit + buy fee) with `symbol_limit_won(tf)` (= timeframe seed / max positions,
set by `android_operation_bridge._apply_at`) → too expensive: order status
`EXCLUDED_ABOVE_SYMBOL_LIMIT`, signal `REJECTED`, audit event
`PENDING_EXCLUDED_ABOVE_SYMBOL_LIMIT`. Such orders leave the "buy pending" list and
the 0.0.17 history-repair priority set. Nothing else is touched.

### MarketTrend entry rule (workbook sheet 11.20, issue #114)
`RSI20 <= 30` starts a 24 h watch (unchanged) → Bollinger(20,1.5) MIDDLE slope
strictly inside (-15, +20) degrees **and** a COMPLETED bar that ended after the
watch began closes strictly above its MIDDLE (`new_legacy_1118_policy.closed_bar_entry_condition`)
→ fresh verified quote/book + fees + slot + wallet (`TrendWalletV054.buy`). The
11.19 trigger (a live price reaching the MIDDLE) is retired. `entry_signal_policy`
keeps its value because `legacy_purge_v012` protects NEW LEGACY positions by it;
the rule is stored as `entry_rule=NL1120_BAR_CLOSE_ABOVE_BOLL_MID`.

### Service monitor loop (#111)
`UnifiedTradingService.monitorLoop` (every 2.5 s) → one synchronized Python
`snapshot()` per turn (its result is reused by the end-of-turn disarm) → snapshot
preferences (the UI rejects a snapshot older than 8.5-10 s) → foreground
notification only when its text changes. The optional MSERVER probe uses
`ProbeBackoff` (2.5 s while healthy, 2.5→30 s while failing) and stays
fail-closed (both lease epochs 0). Faults go to `RuntimeCrashStore` through
`FaultLogPolicy`: identical (stage, type, message) faults become one row with a
count, so a repeating benign fault cannot push other diagnostics out of the
30-row buffer.

### Packaging (#112)
The signed user APK is built from the `debug` build type with the original
signer. It is **not debuggable** unless built with `ARTITRADE_DEBUGGABLE=1` or the
emulator smoke environment. Version identifiers are numeric only
(`USER_STANDING_RULES.md` R1).

### Diagnostics (#113, #115)
`tools/artitrade/at_pending_stall_audit.py` reads an exported stock AT SQLite
read-only and prints aggregate counts only (blocked audits, touched-but-not-bought
reasons, pending orders priced above the per-symbol budget). It touches no
runtime path.


## 0.1.0 — how the changed parts connect (issue #118)
Based on 0.0.20 (versionCode 143).

1. **Close-betting (종가베팅) coverage.** `AtCloseRunner` scans 80 symbols (top 40 KOSPI +
   40 KOSDAQ) and needs a fresh 0D book (<= 3 s) and 0B trade for each at the same time.
   `stock_priority_runtime_v093.close_window_codes` now protects that universe from 14:50 to
   15:20 (cap 100, like held symbols) inside `prioritized()` before `allocate_priority`.
   Outside the window nothing changes. The freshness gates in `at_close_engine.evaluate` and
   `at_close_runner` are untouched (no quote is ever invented).
   Evidence: 0.0.18 history, 70/90 `NO_FRESH_ORDERBOOK`, 157 live/trade skips, 0 signals.
2. **History export.** `android_research_bundle.DEFAULT_PART_BYTES` and
   `UnifiedVisualActivity.GPT_SAFE_ZIP_PART_BYTES` are 29,000,000 bytes (was 95,000,000):
   the analysis tool accepts less than 30 MB per file, so a 300 MB history becomes about 11
   parts. Every part is independently valid and restorable with `analysis/restore_parts.py`.
3. Not yet explained: stock reference-bar (AT), MA and MarketTrend order-level causes (their
   databases were in PART_001, not supplied).

Build: source `01d119c`, CI run 44718800394, APK SHA256 `01a8f0b6…8503a9`, signer unchanged. CI-verified only; DEVICE_VERIFIED=false. Release page upload returns HTTP 403 (read-only Actions token); the APK is handed over from the workflow artifact.


## 0.1.1 — how the changed parts connect (issue #119)
Based on 0.1.0 (versionCode 144 for this build).

1. **One export size contract.** 0.1.0 limited only the research/error history exports to 29 MB parts.
   The menu **전체 원장 백업** and the **AI 심층 정량자료 추출** still wrote one ZIP of the whole ledger
   (`make_backup`), which exceeds 30 MB. Both now call `android_research_bundle.make_bundle`
   (new kinds `ledger` and `ai`; AI reports go in via `reports_json`) through
   `UnifiedVisualActivity.exportBundleToFolder`, which asks for a **folder** and writes
   `ARTITRADE_ALL_LEDGER_BACKUP_*_PART_nnn_OF_mmm.zip` / `ARTITRADE_ALL_AI_DEEP_*` (each <= 29,000,000 bytes)
   plus the small `*_ANALYSIS_READY.json`.
2. The old single-ZIP writers in `UnifiedVisualActivity` were deleted so the route cannot come back.
3. Downstream: restore is `analysis/restore_parts.py` (needs all parts). The PC tool
   `verify_phone_backup` still understands only the old single-ZIP schema (not changed).
4. No trading, wallet, order or quote path is touched.

Status: SOURCE_FIXED, local Python tests passed (`test_v101_zip95_analysis_ready.py`), Java not compiled
locally (no Android SDK; CI does it), CI and device not yet verified.


## 0.1.2 — how the changed parts connect (issue #120, workbook sheet 11.20(2))
Based on 0.1.1 (versionCode 145 for this build). 0.1.1 was delivered: source `2fa969a`, CI run 44749126432, APK SHA256 `9febf25e…bafe60`, signer unchanged, GitHub release 0.1.1 published; CI_VERIFIED only.

1. **Lookback-low close stop (MA and MarketTrend, stock and coin).** At the first closed-bar observation after a BUY,
   `new_legacy_1120_policy.reconcile` fixes the stop from authenticated completed bars that ended before the buy
   (MA: lowest low of 50; Trend 30m/60m/day: mean low of 200/90/90) and stores it
   (stock/coin MA sidecar `ma_v067_positions.state_json`, Trend position payload). A later completed bar closing below it
   sets `nl1120_stop_confirmed`; `exit_signal` (Trend) and `ma_v067_policy.up_exit` (MA) then sell all at any stage, after the
   -15 % and expiry checks. Sources: stock MA `bars` (Kiwoom verified), coin MA `_HISTORY` cache, Trend `_history` plus a one-time deeper read
   (KRX store LIMIT 450 / Upbit 200 candles) in the observer thread, never in the order path.
2. **Retired:** the rev1 reference-candle-low exit for marked (new) positions; older positions keep it.
3. **MarketTrend entry:** `_entry_window` accepts only the FIRST completed bar after the RSI<=30 touch that closes above its MIDDLE
   (`first_close_above_middle_end`); a consumed cycle returns to READY only after RSI>30.
4. **Silent-failure guard:** the new reasons are in the coin MA accept-list and in `trade_decision_basis_v095`.
5. Not changed: AT/reference, GMO, CW, market-score scope, -15 %, holding periods, TP1/TP2/trailing, resting-sell planning.

Status: SOURCE_FIXED, local regression passed; CI and device not verified.


## 0.1.3 — how the changed parts connect (issues #121, #120)
Based on 0.1.2 (versionCode 146 for this build). 0.1.2 was delivered: source `f07bd85`, CI run 44750647399, APK SHA256 `5f00ab48…da4e9`, signer unchanged, GitHub release 0.1.2 published; CI_VERIFIED only.

1. **Ledger reset except GMO.** `LedgerAntiRollbackV002.verify` calls `ledger_reset_v0130.run_json` once per process, after the legacy cleanups and before
   `ledger_rollback_guard_v002.verify_json`. Per wallet it backs up, reverses each position's cash/realized exactly (helpers of `legacy_purge_v012`), deletes the
   position-linked rows and candidates, then rebases the independent witness only for the touched wallets and writes `ARTITRADE_NL1120_LEDGER_RESET_V0130_DONE.json`.
   GMO (`stock/PROJECTGMO_*`) is never opened; research/score journals stay. Failure is caught in Java and never blocks trading.
2. **Dashboard.** No separate cache exists: the UI recomputes from the wallets, so empty wallets give empty profit / target-reach figures (research-side panels keep their research rows).
3. **MarketTrend stop observer** reads deeper history only until the stop is fixed (at most once a minute) instead of every cycle.
4. **Guard test** pins that every sell reason the MA policy can emit is accepted by the coin ledger (a missing entry rejects sells silently).

Status: SOURCE_FIXED, local regression passed; CI and device not verified.


## 0.1.4 — how the changed parts connect (issue #123)
Based on 0.1.3 (versionCode 147). 0.1.3 was delivered: source `c179612`, CI run 44752332541, APK SHA256 `96c49a0d…9ac25`, signer unchanged, release 0.1.3 published; CI_VERIFIED only.

1. **Reset phase 2.** `LedgerAntiRollbackV002.verify` also calls `history_reset_v0140.run_json` once per process (after the ledger reset, before the guard check). It clears
   independent AI / research / audit / error files and counters (list in the contract of `HISTORY_RESET_V0140`) and, on the run that applied it, the app fault log.
2. **Why not the wallet research tables:** `d_candidate_history` back-fills `candidate_snapshots` from `signals`; clearing snapshots alone would be rebuilt from the old signals,
   clearing signals/pending changes engine state. Those and pending buys stay and expire by the engine's own rules.
3. The anti-rollback witness is unaffected (no execution table is touched).

Status: SOURCE_FIXED, local regression passed; CI and device not verified.


## 0.1.5 — how the changed parts connect (issue #124)
Based on 0.1.4 (versionCode 148). 0.1.4 was delivered: CI run 44753055761, APK SHA256 `0a02aea7…929e4`, release 0.1.4 published; CI_VERIFIED only.

1. `LedgerAntiRollbackV002.verify` also calls `candidate_reset_v0150.run_json` once per process (after the history reset, before the guard check) and clears candidate / signal-linked research and
   buy-pending rows (list in the contract of `CANDIDATE_RESET_V0150`). Rows only; schemas, ids, positions, executions, accounts, bars, market score and GMO stay.
2. Why safe: vendor `discover(complete_at, min_event=complete_at, ...)` handles only the just-completed bar, `restore_offline_references` is never called, the engine deletes `pending` itself in many branches and
   `candidate_snapshots` is back-filled from `signals` (so both go together).
3. Remaining behaviour: a NEW gap-repair may recreate a still-valid reference for one symbol (normal engine behaviour).

Status: SOURCE_FIXED, local regression on the real native stores passed; CI and device not verified.


## 0.1.6 — how the changed parts connect (issue #125)
Based on 0.1.5 (versionCode 149 for 0.1.6). Presentation only.

1. `UnifiedVisualActivity.renderIntegratedHome` / `renderIntegratedPositions` read the same `stats()`, `tradePnL`, `tradeReturnPct` values as before and hand them to `IntegratedVisualViews` (`SegmentBarView`, `ReturnGaugeView`, `SignedAmountBarView`) and `ArtitradeVisualViews` (`HorizontalStrategyBarsView`, `MetricProgressView`). Strategy colours come from `IntegratedPalette`.
2. `ChartStyle` is the single gradient/colour helper for all chart views (one shader per shape, no blur/software layer).
3. `bindFastVisiblePrice` still rewrites only the displayed current-price text (now the "현재가" column); the P&L pill, gauge and amounts come from the original ledger values and are not live-recomputed.
4. Unknown P&L is counted as "미확인" and drawn as an empty gauge; it is never summed or drawn as 0.

Status: SOURCE_FIXED, local source-level tests passed; CI, look and speed on the phone not verified.


## 0.1.7 — how the changed parts connect (issue #126)
Based on 0.1.6 (versionCode 150 for 0.1.7). Presentation only.

1. `UnifiedVisualActivity.buildHoldingCard` is the single holding card for the integrated page and every strategy page (`renderList` kind `positions`). It reads `tradePnL`, `tradeReturnPct`, `positionBuyPrice`, `positionMark` and draws via `ReturnGaugeView`.
2. `renderList` kind `executions` calls `groupExecutions(fullHistory, filteredHistory)` and `buildTradeGroupCard`. Group key = `position_uid`, else `market|source|frame|code|position_id`, else the single fill (`tradeEvidenceKey`). Filters/sort still run on individual fills; a group is shown when one of its fills passes and always lists all its fills. `TradeCycleView` draws buy -> sell timeline. Evidence query/keys (`queryTradeHistoryEvidence`, `tradeEvidenceKey`) are unchanged.
3. `bindFastVisiblePrice` still rewrites only displayed text; its status view is now a colour dot (`setQuoteDot`). Freshness (live/last/unknown) stays distinguishable; sentences are only in the accessibility description.
4. `PnlSparklineView` (realized P&L line), `HorizontalStrategyBarsView`, `MetricProgressView` measure text through `ChartStyle.ellipsize` so captions cannot overlap values.

Status: SOURCE_FIXED, local source-level tests passed; CI, overlap/readability and speed on the phone not verified.


## 0.1.8 — how the changed parts connect (issues #128 #129, open #130)
Based on 0.1.7 (versionCode 151 for 0.1.8). Source: coin error export 2026-11-21 (PIEVERSE).

1. `ma_v067_coin_runtime._process_v067_exits` now reads the book's visible bid levels (50% each, best first, <= 15) through `_exit_bid_levels` / `_take_levels`. A target stage only consumes levels at/above its own target price, the fill price is the volume-weighted price, and no order below `MIN_VIRTUAL_ORDER_KRW` is placed unless it completes the stage or empties the position. The vendor `_sell` wallet path and the policy (`ma_v067_policy.up_exit`) are unchanged; the policy is now given the full position quantity and liquidity caps the order afterwards.
2. `new_legacy_1118_resting.place()` is idempotent AND self-healing: an unfinished plan follows `up_stage_quantities` / `up_targets` (called before every exit in both `ma_v067_coin_runtime` and `ma_v067_stock_runtime`). `confirmed_fill()` can no longer reject a genuine SELL: it grows the plan and writes `nl1118_resting_faults` (same transaction, bounded to 200 rows). A missing SELL receipt still raises.
3. `d_upbit.shadow_observe_book` is wrapped by `_install_shadow_guard`: V067 shadow trials without `high`/`low` become `FEATURES_INCOMPLETE_NOT_OBSERVED` before the vendor code can raise out of the real book transaction. Research tables only.
4. Not changed: entry rules, thresholds, fees, cash, resets, vendor engine hash, the 3 s held-exit book freshness gate (open observation #130).

Status: SOURCE_FIXED, replay test against a real SQLite wallet passes (fails on 0.1.7 code); CI and device not verified.


## 0.1.9 — how the changed parts connect (issue #131)
Based on 0.1.8 (versionCode 152 for 0.1.9).
1. `new_legacy_1120_policy.lookback_stop` returns the lowest low for MA and MarketTrend; `reconcile` fixes the stop once. For a MarketTrend position still on the old rule (`stop_needs_refix`) it re-fixes once, only when the full 200/90/90 window exists, and clears `nl1120_last_bar_end` so closed bars after the buy are judged again.
2. `market_trend_1118_runtime._nl1120_after_closed` gives such a position one more deep-history read (`nl1120_refix_deep_reset`), then persists the re-fixed stop via `save_position`. The SELL itself is still produced by the existing trend exit action from a fresh bid (`NL1120_LOOKBACK_LOW_CLOSE_STOP`); nothing here sells.
3. Stock MarketTrend shares the same functions; its deep rows come from the verified KRX bar store.

Status: SOURCE_FIXED, local regression passed; CI and device not verified.


## 0.2.0 — how the changed parts connect (issue #132)
Based on 0.1.9 (versionCode 153 for 0.2.0).
1. `market_score_size_v0200.evidence(root,market)` reads `at_market_score_gate_v107.score_evidence` (signed score, unknown stays None) and returns factor 0.5 when score <= -10. Consumers: coin MA `buy` wrapper in `ma_v067_coin_runtime` (caps `available`), `coin_partial_entry_v094` (MA ledger cap), `market_trend_wallet_v054.buy` + `trend_partial_entry_v094` + `market_trend_preplan_v099` (stock and coin Trend), `ma_v067_stock_runtime` (thread-scoped clamp of `shared_book.available` during the MA tick, and the top-up). Sells, AT, GMO, CW untouched.
2. `position_view_v0200` is called from `android_runtime_v078._position_facts` (after each `attach_buy_evidence`), from `phone_buy_evidence_v035.attach_buy_evidence` (buy basis) and from the Trend wallet snapshot (saved payload). It only adds view fields `first_profit_target`, `stop_loss_*`, `buy_basis`.
3. `UnifiedVisualActivity.buildHoldingCard` shows them for the integrated page and every strategy page; `renderMeasuredStartupProgress` draws the single measured preload progress from `work_audit`, the stock loading counter and screen readiness.

Status: SOURCE_FIXED, local regression passed; CI and device not verified.

## 0.2.1 — how the changed parts connect (issues #134, #135)
Based on 0.2.0 (versionCode 154 for 0.2.1).
1. `android_runtime_v078._ui_view_only_v104` (the phone's display window, newest 300 `executions`) now calls `ui_exec_window_v0210.linked_fills`, which re-adds the BUY rows (<=600) and other rows (<=1200) of every position that is visible in the window (identity: `position_uid`, else `position_id`/`source_position_id`). Reason: a position sold hundreds of times lost its older BUY row and `UnifiedVisualActivity.buildTradeGroupCard` showed sells without a buy. Display copy only; SQLite, ledgers and exports are unchanged.
2. `UnifiedVisualActivity.tradeGroupKey` accepts `symbol` as the code fallback (uid → position_id+market+source+frame+code → single row).
3. Drawer state (`expandedBuyReasons` for "매수 근거", `expandedTradeGroups`, `expandedTradeEvidenceKeys`) is held in activity sets, not in views, and is not cleared by the 3.5 s refresh, memory trim or a size cap. No timer closes a drawer.

Status: CI_VERIFIED (run 44863707282, source 43968fc, APK sha256 fc8a4685…f094a6); device not verified.

## 0.2.2 — how the changed parts connect (issues #136, #137)
Based on 0.2.1 (versionCode 155 for 0.2.2).
1. `UnifiedTradingService.monitorLoop` writes `artitrade_background_health_v1.last_heartbeat_ms` every ~2.5 s. `UnifiedVisualActivity.periodic` (3.5 s) now also calls `backgroundWatchdogTick`: stale heartbeat -> `ensureBackgroundServiceOnResume()` (idempotent START, 30 s throttle); stale >= 150 s -> `restartFeeds()` (service `RESTART_FEEDS` -> `safeRestartStrategy`), once per 10 min; evidence goes to `RuntimeCrashStore` (`ui_watchdog_engine_heartbeat_stale` / `ui_watchdog_engine_recovered`) and therefore into the error export.
2. `ProcessHealthV087.recordPreviousSystemExits` records every `ApplicationExitInfo` (named reasons, incl. battery-manager/freezer kills) as `SYSTEM_PROCESS_EXIT_*` in the same store.
3. Held-position order-book silence of 2.5-9 min (#137): root cause found in 0.2.3, see below.

Status: CI_VERIFIED (source 3965229, APK sha256 f57d60ad…b80292); device not verified. The cause of the 22:49 stop is UNKNOWN until an export contains an OS exit reason.

## 0.2.3 — how the changed parts connect (issue #137)
Based on 0.2.2 (versionCode 156 for 0.2.3).
1. Vendor `UpbitPaperRunner._ws` (socket reader) -> `_enqueue_ws_event('book', frame)` -> `Queue(4096)` -> single `_ws_event_worker` -> `_dispatch_public_book` -> `ledger.process_book` + `ma_ledger.process_book` (MA exits, shadow research, price path, resting fills). Previously every frame was queued; a slow worker filled the queue, the NEWEST frames were dropped and old ones processed.
2. `ws_book_coalesce_v0230.install` (called from `android_runtime_v078` right after the v081 preload wrapper) keeps only the newest frame per market and queues one token per market; `dispatch` hands the latest frame to the original dispatcher. Marks/ticker are unchanged. Held-exit gate `coin_held_depth_v014.book_sell_evidence` (book age <= 3 s) and the vendor arrival check (`MAX_BOOK_AGE_SEC`) are unchanged.
3. Evidence for the next export: `UPBIT_WS_BOOK_BACKLOG` (frame waited > 3 s, with received/coalesced/dispatched/queue_full counts), together with the existing `UPBIT_WS_EVENT_QUEUE_PRESSURE` and `UPBIT_WS_RECONNECT` rows.

Status: CI_VERIFIED (source b3f3bff, APK sha256 1ac48f87…beabb); install verified against the real vendor module; device not verified. The cost per frame (SQLite) is not measured; the 22:49 engine stop (#136) is a separate, still-unexplained event.

## 0.2.4 — how the changed parts connect (issue #138)
Based on 0.2.3 (versionCode 157 for 0.2.4). Display only; no ledger, order, stop or target is touched.
1. `PnlSparklineView` (the only time-series line chart; used by the integrated dashboard, every strategy tile and every strategy page) draws its curve twice, clipped at the zero line: green for 0 and above, red below. `ChartStyle.areaPaintDown` mirrors the area fade.
2. `UnifiedVisualActivity.renderIntegratedHome`: hero tiles "확정 손익 / 보유 손익" (`addLargeMoneyMetric` with a caption), `PnlSplitView` per strategy tile, `collapsibleHeader` per market (`home/stock`, `home/coin`). `renderIntegratedPositions`: per-strategy fold (`pos/<market>/<strategy>`) plus fold-all/unfold-all; `SignedAmountBarView` is added before the fold decision. Fold state: `artitrade_ui_navigation_v1.collapsed_groups_v1`.
3. `buildHoldingCard` (integrated page and every strategy holdings page): result row, `ReturnGaugeView`, `PriceLadderView(stop_loss_price, entry, first_profit_target, current)`, panels 청산 기준 / 투입 / 시점; `position_view_v0200` still supplies `stop_loss_price/pct` and `first_profit_target`.

Status: CI_VERIFIED (source f3f6544, APK sha256 6fe8fec0…966d18); compiled locally against the Android 15 platform jar; device not verified (rendering on the phone unseen).

## 0.2.5 — how the changed parts connect (issue #139)
Based on 0.2.4 (versionCode 158 for 0.2.5). Display plus one derived statistic.
1. Strategy dashboard (`renderHome`): hero figures without captions; only the win-rate donut remains (the 목표확인 donut and the 매매 흐름 bar were removed). "시간봉별 성과 · 추세" is one foldable card per frame (`addFrameCard`): header with `foldPill`, `PnlSplitView` always drawn, counts and the realized-P&L line only when open; fold-all / unfold-all buttons. Fold state shares `collapsed_groups_v1` with the other folds (`tf/<market>/<strategy>/<tf>`).
2. `foldPill` / `foldContainerStyle` are used by the integrated dashboard markets (`home/<market>`), the integrated holdings strategies (`pos/<market>/<strategy>`) and the frame cards.
3. `UnifiedVisualActivity` Stats builder, MarketTrend branch: win rate = wins / SELL fills with a known net result (`net_profit`/`net_pnl`...). Before 0.2.5 the branch returned before this code, so stock and coin MarketTrend showed "—".
4. `position_view_v0200._apply` adds `profit_stage` and `second_profit_target` (AT reference plan, MA state, MarketTrend payload); `buildHoldingCard` shows "2차 수익목표" + "1차 매도 완료" after the first sell.

Status: CI_VERIFIED (source e291988, APK sha256 6095f3c0…e822ca); compiled locally against the Android 15 platform jar; device not verified (rendering on the phone unseen).

## 0.2.6 — how the changed parts connect (issues #140, #141)
Based on 0.2.5 (versionCode 159 for 0.2.6). Trading behaviour changes (owner instructions 2026-11-22) plus a coverage fix.
1. `night_futures_gate_v0260` (NIGHT_FUTURES_GATE_V0260): worker fetches Yahoo EWY (1d, 5d) 06:05-15:30 KST, picks the latest complete US session closing after the previous KRX close, change = close/open-1, persisted to `stock/night_futures_gate_v0260.json`. Kiwoom REST has no night-futures path in this app (`/api/dostk/*` only).
   - BUY gate (VERIFIED and <= -3.0 %, regular open .. +30 min): wraps `d_engine.PaperEngine._buy_if_touch`, `d_v19_portfolio.D19PaperEngine._buy_limit_depth` (stock AT), `TrendWalletV054.buy` (market=stock), `ma_v067_stock_runtime._up_worker` (before the candidate insert), `at_close_engine.PaperEngine.open` (CW; 15:10-15:20 so never affected). GMO is not time-gated. Rows: `NIGHT_FUTURES_SEVERE_FIRST_30MIN_BUY_BLOCK`.
   - Pre-emptive exits (down night): `stock_holdings` -> `position_view_v0200` stops (AT reference plan / MA state / Trend payload) -> `preemptive_plan` (mark x (1+change) <= nearest stop) 5 min before the open -> from the open `android_manual_paper_sell_v085.perform` with `auto_reason=NIGHT_EWY_PREEMPTIVE_STOP` -> `stock_manual_v086` records reason `AUTO_NIGHT_EWY_PREEMPTIVE_STOP:<uuid>` (user sells keep `USER_SIM_MANUAL`). Rows `NIGHT_EWY_PREEMPTIVE_STOP_PLANNED/SOLD/RETRYING`.
   - GMO D+1 (`gmo_d1_preplan_v097._step`): ceiling `down_tick(D close x (1+change))` for KRX and NXT, `plan.night_futures`; Intent anchor = ceiling - 2 ticks; unverified night -> former OR rule.
2. `stock_ma_trend_coverage_v0260` (STOCK_NEAR_SIGNAL_COVERAGE_V0260): 15 s worker -> `near_codes()` -> `stock_priority_runtime_v093.prioritized` protects them after held/pending and the CW window (protected <= `NEAR_PROTECTED_LIMIT`=170) -> shared Kiwoom WS -> 0B/0D for the MA up-worker and Trend `_entry_window`. Wraps `Coordinator._preclose_candidates` (= 11.18 `_entry_window`): stock completed-bar RSI20<=30 watch start every 5 s and the just-closed-bar refresh for near symbols every 2 s.
3. Install order (`android_runtime_v078`): after `stock_pending_recovery_v017`: night gate, then coverage.

Status: SOURCE_FIXED; local regression (23 new tests, full-suite comparison: no new failure); CI and device not verified.

0.2.6 delivered: CI_VERIFIED (run 44982710034, source a11c0f5, APK sha256 8e3bd38c…5f4a2); device not verified.

## 0.2.7 — how the changed parts connect (issues #141, #142)
Based on 0.2.6 (versionCode 160 for 0.2.7).
1. Pre-emptive exits (`night_futures_gate_v0260.preemptive_step`): decide 07:55 -> `exit_venue(now)`: NXT 08:00-08:30 (`d_v19_portfolio.live_session`, not on NXT-closed days) else KRX open..+30 min -> `android_manual_paper_sell_v085.perform(venue=...)` -> `stock_manual_v086._bid_for`: NXT only with an AUTO reason (`_nxt_ws_bid`, book key (code,'NXT'), `VerifiedDepth(venue='NXT')` maps the owners' literal 'KRX' to its own key), KRX otherwise -> native owner sell (`PaperEngine._sell` / `StockMAService._sell` / `TrendWalletV054.sell`, which accepts `MANUAL_REASON_PREFIXES`).
2. Close-betting feed (`close_feed_coalesce_v0270`): `at_close_bridge.publish` -> `CoalescingCloseQueue` (newest row per (item,type)) -> `AtCloseRunner._shared_thread_main` -> `valid_broker_frame` (3 s) -> `_on_real` -> BookTracker -> `_scan_once` 15:00-15:20 -> `PaperEngine.open` 15:10-15:20.
3. Install order: night gate -> coverage -> close feed (end of `android_runtime_v078`).

Status: SOURCE_FIXED; local regression (10 new tests; full-suite comparison: no new failure); CI and device not verified.

0.2.7 delivered: CI_VERIFIED (run 44983487732, source 494980d, APK sha256 7f3a9ae7…89524); device not verified.

## 0.2.8 — how the changed part connects (issue #143, follow-up of #141)
Based on 0.2.7 (versionCode 161 for 0.2.8).
1. Pre-emptive exits (`night_futures_gate_v0260`): `state(now)` VERIFIED and `change_pct <= PREEMPT_MAX_PCT` (= `SEVERE_PCT` = -3.0 %) -> `preemptive_plan` (stop-distance test unchanged) -> 07:55 decision -> `exit_venue` (NXT 08:00-08:30, else KRX open..+30 min) -> wallet sell path unchanged. A down night above -3 % plans nothing.
2. Unchanged consumers: AT/MA/Trend buy block (`blocked_now`, same -3 % threshold), GMO `gmo_ceiling` (any verified night), close-betting.

Status: SOURCE_FIXED; local regression (6 new tests); CI and device not verified.

0.2.8 delivered: CI_VERIFIED (run 44986172411, source 16a953f, APK sha256 f93ebb07…a161c); device not verified.

## 0.2.9 — how the changed parts connect (issue #144, owner sheet 11.22)
Based on 0.2.8 (versionCode 162 for 0.2.9).
1. `market_regime_v0290` (MARKET_REGIME_V0290): background worker (started at the end of `android_runtime_v078`) -> Yahoo ^KS11 / Upbit KRW-BTC completed daily closes -> `classify` -> cached state + `market_regime_v0290.json`. Buy paths read the cache only.
2. MA / MarketTrend sizing: `market_score_size_v0200.decision/evidence/new_buy_block` -> `ma_trend_decision(root,market)` (score from `at_market_score_gate_v107.score_evidence`).
   - NEW entries: stock MA `_install_score_size_clamp.available` (pending MA candidate at that limit -> `(None, block)`), coin MA `MACoinLedger._buy` (`_new_buy_block` -> 0, issue row `MA_REGIME_NO_NEW_BUY_V0290` once per order), `TrendWalletV054.buy` (`return None, block`).
   - Factor only: trend/coin/stock top-ups, Trend preplan budget.
3. AT score gate: `at_market_score_gate_v107.buy_allowed` (3 native wrappers) and `reference_1118_runtime` (`buy_d19`, `buy_legacy`, `buy_coin`): positive score OR `regime.state(market)=='UP'`; `_BUY_CTX.positive` -> `_mark` `score_positive_at_buy` -> `nl.exit_signal` score exit only for positive-score buys.
4. AT surge filter (AT_SURGE_FILTER_V0290): stock `reference_1118_runtime.buy_d19` (ref_ts via `signals.id = v19_orders.signal_id`) / `buy_legacy` (`pending.ref_ts`) -> `at_surge_filter_v0290.stock_check` (bars table, 10 bars + 1 prior); coin `d_upbit.ref_features` wrapper -> `coin_violates` (scanner candidate never formed; shadow `allow_strong_bear=True` and `coin_ma_engine` unchanged).
5. Unchanged consumers: close-betting, GMO, night EWY gate, exits.

Status: SOURCE_FIXED; local regression (26 new tests, CI test list: no new failure); CI and device not verified.

0.2.9 delivered: CI_VERIFIED (run 44992329644, source 574f176, APK sha256 591c5c3e…98a7c); device not verified.

## 0.3.0 — how the changed parts connect (issue #145, owner: judge each bought symbol on its own timeframe)
Based on 0.2.9 (versionCode 163 for 0.3.0).
1. `market_regime_v0290.symbol_regime(market,symbol,frame,conn)` -> `closes_for`: stock `bars` (given SQLite connection or read-only `stock/ARTITRADE_D.sqlite3`) else `rt.market_trend._history[(market,symbol,frame)]`; coin `_COIN_BARS` (filled by the `d_upbit.point_in_time_bars` wrapper only for the current time) else Trend history -> `classify`. The 0.2.9 KOSPI/BTC index fetch worker is removed (no network).
2. Callers pass the bought symbol and its frame: stock MA clamp (each pending MA `candidates.tf`) and top-up (`p['tf']`), coin MA `_buy` (`order.market/tf`), `TrendWalletV054.buy` (`symbol, frame`), Trend preplan and top-up, coin MA top-up, AT gates (`at_market_score_gate_v107.buy_allowed(root,market,symbol,frame,conn)`, `reference_1118_runtime._up_market`).
3. Install: `market_regime_v0290.install()` at the end of `android_runtime_v078` (replaces `start_worker`).

Status: SOURCE_FIXED; local regression (26 tests in test_v0290; CI test list: no new failure); CI and device not verified.

0.3.0 delivered: CI_VERIFIED (run 45017368198, source a3da48a, APK sha256 ff69e703…59307); device not verified. (Run 45017012634 named 0.2.10 stopped at the R1 version check; nothing built.)

## 0.3.1 — how the changed parts connect (issue #146, follow-up of #136)
Based on 0.3.0 (versionCode 164 for 0.3.1).
1. Supervisor (`UnifiedTradingService.engineSupervisorLoop`, started with the service, daemon): reads `artitrade_background_health_v1.last_heartbeat_ms` (written by `monitorLoop` before `strategy.snapshot()`) -> `EngineHangPolicy.step(...)` (pure Java) -> `DUMP` (90 s) / `RESTART` (240 s). It never calls `strategy.snapshot/restart/stop` (those are `synchronized` on the bridge monitor held by a blocked `snapshot()`).
2. Dump: `StrategyRuntimeBridge.dumpThreadsV0310()` (not synchronized, uses the volatile `module`) -> `android_runtime_v078.dump_threads_v0310` -> `engine_stall_dump_v0310.dump_threads()` (reads `sys._current_frames()` only) + Java thread states -> `RuntimeCrashStore.add("engine_hang_dump_v0310", HangReport)` (9,500-char limit for `engine_hang*` stages) -> exported in `error_history_summary.json`.
3. Restart: fault `engine_hang_restart_v0310` -> `restartProcessAfterHang()`: persist timestamp (`artitrade_engine_hang_v0310`), flush the fault log with `commit()`, best-effort `AlarmManager` START, `Process.killProcess` -> START_STICKY brings `UnifiedTradingService` back -> `safeStartStrategy` re-reads the SQLite ledgers.
4. `market_regime_v0290`: Trend history read only tries `Coordinator.lock`; sqlite reads use `closing()` (also the stock MA clamp in `ma_v067_stock_runtime`).
5. Unchanged: UI watchdog (`UnifiedVisualActivity.backgroundWatchdogTick`) keeps its `restartFeeds()` request, which can help when only the feeds are down but cannot recover a frozen bridge.

Status: SOURCE_FIXED; local regression (17 Python tests, JVM `EngineHangPolicyTest`); the Android-dependent Java compiles only in CI; CI and device not verified. The blocking lock of the 2026-11-22 19:39 freeze is NOT proven; the next export will carry the dump.

0.3.1 delivered: CI_VERIFIED (run 45019130055, source 7fc6c64, APK sha256 163068dc…8ba1b); device not verified.

## 0.3.2 — how the changed parts connect (issue #147)
Based on 0.3.1 (versionCode 165 for 0.3.2).
1. D selection: `GMOService._maintenance_loop` (vendor) -> wrapped `_scan_one` -> `gmo_d_universe_v0320.allowed(svc, code, D)`: before `selection_cutoff(D)` (next trading day 07:45, `d_gmo_runtime._next_day`) -> vendor scan; after it only codes in `close_universe(stock/ARTITRADE_D.sqlite3 rank_snapshots, ts >= D 15:20)` or `gmo_scan` rows for D checked before the cutoff; others -> `gmo_scan` COMPLETE `OUTSIDE_D_CLOSE_UNIVERSE_V0320`.
2. Cleanup: wrapped `GMOService.start` -> daemon thread (20 s, then every 10 min) -> `cleanup()` -> `GMOService.dismiss(code)` + `_log(GMO_D_UNIVERSE_EXCLUDED_V0320)` for late outside candidates without position/open BUY.
3. Pending view: wrapped `GMOService.snapshot` (outermost, after `gmo_d1_preplan_v097`) -> `enrich_pending` -> `buy_rule(signal)` -> `night_futures_gate_v0260.gmo_ceiling(event_close, now)` on the entry date only -> `limit_price` / `gmo_buy_ceiling` / `gmo_buy_wait_label` / `gmo_buy_rule` / `at` / `status` / `reason` -> `android_runtime_v078` ledger `pending` -> `UnifiedVisualActivity` pending card (매수대기 tile + rule line).
4. Unchanged: D+1 buy (`gmo_d1_preplan_v097._step`, EWY ceiling), vendor selection rules, wallets.

Status: SOURCE_FIXED; local regression (14 new tests, replay on the private backup); CI and device not verified.

0.3.2 delivered: CI_VERIFIED (run 45095721653, source bbb09fa, APK sha256 17c35868…b3f68); device not verified.

## 0.3.3 — how the changed parts connect (issue #148)
Based on 0.3.2 (versionCode 166 for 0.3.3).
1. Ledger view lock: `UnifiedTradingService.scheduleUiRecordsIfDue` worker `artitrade-v087-view-snapshot` (and the start-up read) -> `StrategyRuntimeBridge.hubRecordsUi()` / `hubRecords()` -> NOT on the bridge monitor any more; own `hubRecordsLock` (view builds never overlap), local `module` copy -> Python `android_runtime_v078.hub_records_ui` / `hub_records` (unchanged). `snapshot()`, `restart()`, `manualPaperSell`, `setLive`, `stop` stay `synchronized` on the bridge, so the monitor loop heartbeat no longer waits for a view build.
2. Pacing: `UiRecordPacingV0330.due(now, visible, lastStarted, lastFinished, lastDuration)`: 6.5 s visible / 17 s hidden since the last START (unchanged) AND 4 x last duration (cap 300 s) since the last END. The worker's `finally` stores duration and finish time. A successful manual sell resets both (one immediate refresh).
3. Network environment: monitor loop -> `recordNetworkEnvironmentIfChanged()` -> `NetworkEnvironmentV0330.describe()` (battery-optimisation exemption, background restriction, transport, validated, private DNS state, DNS server count; no address/host/SSID) -> prefs `artitrade_network_env_v0330` + error history stage `network_environment_v0330` only on change, >= 60 s apart.
4. Unchanged: trading decisions, wallets, orders, vendor engine (hash 0daf09fe…), 0.3.1 supervisor thresholds.

Status: SOURCE_FIXED; local regression (10 Python tests + JVM `UiRecordPacingTest`, all 75 CI test files pass); CI and device not verified.

0.3.3 delivered: CI_VERIFIED (run 45097454974, source 7751f19, APK sha256 6113b988…ba758); device not verified.

## 0.3.4 — how the changed parts connect (issue #149)
Based on 0.3.3 (versionCode 167 for 0.3.4).
1. Coin GEN return-to-entry: `reference_1118_runtime` (coin book / minute exits) -> `new_legacy_1118_policy.exit_signal(plan)`: for `kind=reference` and `market=coin`, `rte_armed_v0340` is set only when bid >= entry x 1.015 (`RTE_ARM_GAIN_COIN`); `NL1118_PRE_FIRST_RETURN_TO_ENTRY` needs that flag. Stock AT reference keeps `seen_above_entry` (any rise). `_save(plan)` persists the flag; `position_view_v0200.stops_reference` shows "상승 후 매수가 복귀" only when armed; `trade_decision_basis_v095` label updated.
2. Reward/risk size: `rr_size_v0340.evaluate(entry, first, stop)` -> factor = 1 if gain/loss > 0.5 else max(0.1, ratio/0.5).
   - GEN: `reference_1118_runtime.buy_coin` -> `rr_size_v0340.gen_coin(candidates.features low/high)` -> caps `available` (vendor `CoinLedger._buy` buys qty <= available/price) -> after `_mark`, plan `rr_size_factor`/`rr_size`.
   - MA: `ma_v067_coin_runtime.buy` (REVERSAL_UP only) -> `rr_size_v0340.ma_coin(ma_v061_coin_runtime._HISTORY, 0.2 s lock try, new_legacy_1120_policy.lookback_stop 50 bars, max with -15 %)` -> caps `available` (x market-score factor) -> `_record_buy_size(..., rr)` into the MA sidecar.
   - Trend: `market_trend_wallet_v054.buy` (coin only) -> `rr_size_v0340.trend(rt.market_trend._history, lock tried, lookback min low, max with -15 %)` -> caps `budget` -> `pos.__dict__` (payload) `rr_size_factor`.
   - Top-ups: `coin_partial_entry_v094` cap x `stored_coin_factor` (MA sidecar / GEN plan); `trend_partial_entry_v094` per-symbol x payload `rr_size_factor`.
3. Unchanged: entries, targets, stops, other exits, stock wallets, vendor engine.

Status: SOURCE_FIXED; local regression (23 new tests; 2 old tests updated to the new owner rule; all 76 CI test files pass); CI and device not verified.

0.3.4 delivered: CI_VERIFIED (run 45099481587, source 47b5af7, APK sha256 a0a662f1…ec813); device not verified.

## 0.3.5 — how the changed parts connect (issue #150)
Based on 0.3.4 (versionCode 168 for 0.3.5). Extends the 0.3.4 reward/risk buy size (`rr_size_v0340`) from coin to STOCK AT / MA / Trend (owner: "주식 일반 ma 추세는 왜 안해").
1. Stock AT (D19): `reference_1118_runtime.buy_d19` -> `rr_size_v0340.at_stock(engine, c, order)` (reference candle from `D19PaperEngine._reference_parent`, hard stop `nl.at_hard_stop`, entry = order limit, first target `FIRST_GAIN[tf]`) -> thread-local `_RR_CTX.limit` -> module-level `d_v19_portfolio.symbol_limit_won` replaced by `symbol_limit_rr` (returns the reduced per-symbol KRW only inside that BUY / top-up call and only for that timeframe; the vendor reads it for the amount AND for its own allocation-cap assertion, so both agree). Floor: never below one share (`stock_limit_won`). After the BUY the factor is stored in the `nl1118_reference_positions` plan (`rr_size_factor`, `rr_size`). `D19PaperEngine._topup_open_position` is wrapped (`topup_rr`) so top-ups never refill above it.
2. Stock MA (REVERSAL_UP only): the `book.available` clamp in `ma_v067_stock_runtime._install_score_size_clamp` also reads `candidates.features`, evaluates `rr_size_v0340.ma_stock` (KRX bars table, 50-bar lookback low, bounded by -15 %) per pending frame and caps the quantity (x market-score factor); `_join_new_positions` stores the same evaluation in the MA sidecar; `_topup_partial_stock` caps the per-symbol amount with `stored_coin_factor(c, id, 'ma')`.
3. Stock Trend: `market_trend_wallet_v054.buy` now evaluates `rr_size_v0340.trend` for coin AND stock (same in-memory coordinator bars, lock tried); `trend_partial_entry_v094` top-up already caps with the stored `rr_size_factor`.
4. Changed together: lookback not available (too few bars / no bars / busy lock) -> factor 1 and a recorded reason `RR_LOOKBACK_*` for coin and stock alike (0.3.4 shrank on the -15 % hard stop alone; that was unverified and is removed). A stop above the entry is still bounded by the -15 % hard stop.
5. Unchanged: GMO (수급매매), entries, targets, stops, exits, vendor engine.

Status: SOURCE_FIXED; local regression (28 tests in `test_v0340_rr_size_and_gen_rte.py`, 3 older fixtures updated: `candidates.features` column, AT end-to-end fixture 76 -> 14 shares by the rule; all 77 CI test files pass); CI and device not verified.

0.3.5 delivered: CI_VERIFIED (run 45101579398, source 63ffea9, APK sha256 8cadcc07…eccafe); device not verified.

## 0.3.6 — how the changed parts connect (issue #151)
Based on 0.3.5 (versionCode 169 for 0.3.6).
1. KRX depth: Kiwoom 0D message -> `krx_depth_fallback_v0360.normalize_message` (wraps `d_v19_portfolio.Book.on_message` for the AT/MA book and `d_gmo_runtime.GMOService.on_book_message` for supply-demand): a KRX 0D row (plain 6-digit item) whose FID 6044 (6054) is zero/blank while FID 61 (71) is positive gets 6044 (6054) := 61 (71); NXT and every other guard (age, 50 % participation, reservation, GMO preplan) stay vendor code. Numeric FID samples -> `stock/depth_fid_samples_v0360.jsonl`.
2. EWY night value: `night_futures_gate_v0260.state()` -> `_ensure_loaded()` -> `_load(root)` once the runtime root is known (the import-time `start_worker(None)` never loaded it) -> `gmo_ceiling` (`gmo_d1_preplan_v097._step` ceiling D close x (1+EWY)) now also holds right after a process restart.
3. Heartbeat: `Runtime.snapshot` -> `unified_recovery_v092.RecoveryObserver.snapshot` -> `_held_symbols` -> `_bounded_watched(ledger)` (coin ledger lock tried 0.5 s, cached symbols otherwise) and `trend.lock.acquire(timeout=0.5)`.
4. Hang dump: `engine_stall_dump_v0310.format_dump` lists running threads (lock holders) first, lock waiters compact (3 frames), idle last.
5. Card facts: `android_runtime_v078._stock_at_v19_full` -> evidence read wrapped (error -> `stock_at_buy_evidence_v0360`), `_position_facts` logs failures (`position_facts_<kind>_v0360`), `position_view_v0200.remember_facts/restore_facts` reuse the last good target/stop/basis per open AT position; GMO positions get `first_profit_target` as a price (entry x (1 + fraction)) in the cost-basis loop.
6. MarketTrend daily watch: `new_legacy_1118_policy.rsi_track_hours(frame)` = 96 h for `day`, 24 h otherwise; `market_trend_1118_runtime._mark_rsi_watch` (stock and coin key `(market, code, frame)`) uses it for new watches and extends a daily WATCHING row armed under the 24 h rule once; `position_view_v0200.basis_trend` says "4일 이내" for daily.
7. Unchanged: entries, targets, stops, exits, sizing rules, vendor engine files.

Status: SOURCE_FIXED; local regression (17 new tests; engine-dump order test updated; all 77 CI test files pass); CI and device not verified.

0.3.6 delivered: CI_VERIFIED (run 45124443820, source 45f4bb7, APK sha256 7fa94236…8820d); device not verified.


## 0.3.7 — how the changed parts connect (issue #152)
Based on 0.3.6 (versionCode 170 for 0.3.7).
- **Reference-bar stop**: `new_legacy_1118_policy.targets(kind="reference")` -> `reference_stop(entry, ref_low, ref_high)` = BUY price - (bar high - low). Callers: `reference_1118_runtime._mark` (plan stored per position id), `rr_size_v0340.gen_coin` / `at_stock` (sizing uses the same stop), `position_view_v0200` (card shows `plan["stop"]`). MA / Trend stops are unchanged.
- **Stock MA**: `ma_v061_stock_runtime.tick` (legacy open-window hook) no longer touches candidates with `ma_v067_kind`; `ma_v067_stock_runtime._expire_old_or_rebounded` owns their 15 s window.
- **Stock MarketTrend**: `market_trend_runtime_v043._closed_series` (watch/journal path) accepts the previous session's last bar only for the first bar of a session; `market_trend_1118_runtime._entry_window` -> `_signal_blocked` -> `Coordinator._record_entry_block` -> decisions audit (`NL1118_SIGNAL_*`, wallet refusal reason).
- **Wording**: `HistorySelection.strategyTag` (trend -> 마켓트렌드), `UnifiedVisualActivity.trendWord` (기준봉 -> 전환봉 for trend rows).
- **Entry context**: `rr_size_v0340` public evaluators -> `entry_context_v0370.attach` -> `rr_size_v0340.record` writes `entry_ctx` beside `rr_size` into the per-position sidecar (GEN plan, MA state, Trend payload). GMO is not part of this path.
0.3.7 status: SOURCE_FIXED; CI and device not verified yet.

## 0.3.8 — integrated holdings key (issue #153)
Based on 0.3.7 (versionCode 171). `UnifiedVisualActivity.integratedHoldings()` de-duplicates by `market/strategy/timeframe/id/(position_uid or code)`; the vendor GMO snapshot gives every position the placeholder `id=-1`, which hid the second supply-demand holding. Display only. SOURCE_FIXED; CI and device not verified yet.

## 0.3.9 — book worker measurement (issue #154)
Based on 0.3.8 (versionCode 172). `ws_book_coalesce_v0230.dispatch` times `previous_dispatch` per frame (BACKLOG rows show `proc_avg_ms`/`proc_max_ms`) and runs a 25-frame cProfile window at most every 15 minutes while the lag is above 3 s (`UPBIT_WS_BOOK_PROFILE_V0370`). The held-exit gate (`coin_held_depth_v014`, 3 s) and every strategy are unchanged. SOURCE_FIXED (measurement); CI and device not verified yet. The 2026-11-26 21:22-11-27 00:24 coin feed outage was external (Upbit REST timeouts, then VPN connection errors) and recovered by itself.

## 0.4.0 — stock feed measurement (issue #155)
Based on 0.3.9 (versionCode 173). `android_runtime_v078` installs `stock_feed_diag_v0400` after the KRX depth fallback (a failure there never stops the app): it registers every `d_storage.TradePriorityRLock`, appends a `DIAG` suffix (gate holder, feed/tick queue, overflows, scheduling lag) to `d_live.LivePaperRunner._health` details of a disconnect, and a watchdog writes the stack of a gate holder that passes 5 s to `stock/db_gate_long_hold_v0400.jsonl`. No trading rule, order or price changes. SOURCE_FIXED (measurement); CI and device not verified yet.

## 0.4.1 — GMO fill grouping (issue #156)
Based on 0.4.0 (versionCode 174). `android_runtime_v078` (GMO hub snapshot) -> `gmo_exec_link_v0410.link` adds `entry_date` to GMO fills -> `position_uid_v015._identity_key` (negative placeholder ids are not native ids) -> one `entry:<code>|<entry_date>` uid for the position and its fills -> `UnifiedVisualActivity.tradeGroupKey` groups them. The D+1 no-buy case (tick pipeline starved at the open, `gmo_d1_preplan_v097` never evaluated) is diagnosed in #156 and NOT changed. SOURCE_FIXED; CI and device not verified yet.

## 0.4.2 — market-wide daily statistics off the ledger gate (issue #157)
Based on 0.4.1 (versionCode 175). `d_live._frame_repair_loop` -> `d_multiframe_recovery_fix14.recover_frame` -> `PaperEngine.discover` -> `d_engine.market_state_for_session` / `market_context_v11` (read every stock's prior daily closes) used to run for each symbol and frame while the SQLite ledger gate was held. `market_ctx_memo_v0420` (installed from `android_runtime_v078`) memoises both per (market, day) with identical results; the daily-frame recovery bypasses and clears the cache; a thread refreshes today's values on a private read-only connection. The same functions are called for pending-entry reviews in the activation path. Vendor engine and its SHA are unchanged. Consumers affected indirectly: tick pipeline (expired ticks), close-betting book freshness, MA / MarketTrend / reference-bar tick processing. Other long gate holders are still measured only (0.4.0 stack dump).

## 0.4.3 — owner pink text: coin blocks and the BUY-time trend / score record (issue #158)
Based on 0.4.2 (versionCode 176). `at_market_score_gate_v107.buy_allowed` (coin) -> `buy_record_v0430.coin_reference_allowed` (score >= +40 or negative: no buy). `market_regime_v0290.ma_trend_decision` (coin) -> `coin_score_block` (+40 blocks NEW MA / MarketTrend entries). `ma_v067_coin_runtime._buy_size_evidence` (NEW entries only) -> `coin_listing_block` (listing age < 90 days or unknown). `market_regime_v0290.closes_for` and `rr_size_v0340._finish` -> `buy_record_v0430.rest_closes` (public candle endpoint, only when the app holds fewer than 65 completed bars) -> regime and `entry_ctx` (`trend`, `market_score`). No order, fill or price is created; recording never gates.

## 0.4.4 — combined KRX+NXT stock candles, stage 1 (issue #159)
Based on 0.4.3 (versionCode 177). `stock_all_venue_bars_v0440` (installed from `android_runtime_v078`) -> `runtime.stock_runner.api.post('ka10080', '/api/dostk/chart', stk_cd=<code>_AL)` -> `stock/all_venue_bars_v0440.sqlite3` (`bars_all`, `probe_log`); compared read-only with `stock/ARTITRADE_D.sqlite3` `bars` and the owner's `ma_v067_policy.prewatch_upward_alignment`. No consumer reads the new file yet (stage 2). The probe shares the Kiwoom REST slot (`wait_market_rest_slot`), skips while the tick queue holds 24+ items and pauses after 3 failures.

## 0.4.5 — stock tick feed: reconnect pause, background yield, feed health (issue #160)
Based on 0.4.4 (versionCode 178). `stock_feed_resilience_v0450` (installed from `android_runtime_v078`): `LivePaperRunner._health('연결 끊김')` arms a 3 s reconnect pause that the `d_live.asyncio` proxy applies to the vendor's `await asyncio.sleep(backoff)` (only after a connection healthy for >= 15 s, only for ConnectionClosedError); the analytics entry points (`observe_live_batch`, `_process_completed_records`, `recover_frame`, `repair_missing_five_minute`, `store_official_one_minute`) wait (bounded) while `_feed_message_queue` >= 120, `_tick_queue` >= 24 or the `stock_feed_diag_v0400` scheduling-lag median >= 350 ms; `stock/feed_health_v0450.jsonl` gets one line per minute. Supply-demand (GMO) fill sizing is unchanged: `paper_match` uses the top-of-book ask size of a 0D book no older than 3 s, otherwise `paper_match_krx_print_proxy` (10 % of the print, minimum 1 share); the 11-23 shortfall (3 of 39) came from the KRX 0D zero-quantity rejection fixed by `krx_depth_fallback_v0360`.

## 0.4.6 — UI snapshots off the trading gate; D+1 order from a fresh 0D book (issue #161)
Based on 0.4.5 (versionCode 179). The 0.4.0 holder stacks showed the app's own screen refresh (`Runtime.hub_records` -> `_stock_at_ledger` / `_stock_at_v19_full`) holding the ledger gate for 5+ seconds (22 of 60). `ui_ledger_ro_v0460.ui_read` gives these display-only snapshots a private read-only connection; `stock_at_ledger_ro` is a verbatim, gate-free copy of the vendor function. `reference_policy.parse_timestamp` has a direct path for canonical 14-digit stamps. `gmo_d1_preplan_v097`: `GMOService.on_book_message` -> `Preplanner.on_book` -> `_step(place_only=True)` creates the original +2-tick PAPER order from a fresh valid 0D book; fills remain in `GMOService.on_live_tick` -> `paper_match` (fresh 0B + fresh 0D). Consumers affected indirectly: tick pipeline (fewer gate waits), GMO D+1 entries.

## 0.4.7 — end-to-end supply-demand simulation; one print's displayed size matched once; one snapshot per screen refresh (issue #162)
Based on 0.4.6 (versionCode 180). `ui_tests/sim_gmo_d1_v0470.py` builds the real `d_gmo_runtime.GMOService` with the `gmo_d1_preplan_v097` and `krx_depth_fallback_v0360` overlays and drives a synthetic D+1 candidate through plan -> wait -> order -> fill with scripted 0D books and 0B prints (no ledger needed). It found: `GMOService.on_live_tick` -> `Preplanner.on_tick` -> `_step` matched the displayed ask size a second time after `Engine.paper_match` had already consumed it for the same print (a 3-share book filled 6). `live_tick` now records the print that produced a fill (`_consumed_tick`) and `_step` skips its own matcher for that exact print (`_tick_already_matched`). `ui_ledger_ro_v0460.ui_read` now opens one read transaction (`BEGIN`, rolled back on exit) so every SELECT of one screen refresh sees one snapshot. Consumers: GMO D+1 fills, hub snapshots (`_stock_at_ledger`, `_stock_at_v19_full`, `_stock_at_ledger_v19`). Known and NOT fixed: one 0D snapshot's displayed size can be reused by several prints; the 10 percent print proxy only runs when no size is shown or the book is older than 3 s (corrected in 0.4.8, issue #163).

## 0.4.8 — displayed size of one 0D snapshot taken once in the GMO PAPER matcher (issue #163)
Based on 0.4.7 (versionCode 181). `gmo_d1_preplan_v097.consume_book_once(svc, eng)` (installed in `GMOService.start` next to the other engine wrappers) wraps the instance `Engine.paper_match`: per code and `GMOService.last_book[code]` receive time it subtracts the shares earlier prints already took from the displayed ask (BUY) and bid (SELL) size before calling the original matcher. A new 0D message (new receive time) brings new size. Measured in `ui_tests/test_v0480_book_liquidity_once.py` (real GMOService): a 5-share book with six prints filled 30 shares before, 5 now; one print per book and liquid symbols unchanged. `paper_match_krx_print_proxy` is untouched (it runs only when no size is shown or the book is older than 3 s). Vendor `projectgmo/engine.py` unchanged; only the GMO PAPER engine is affected (AT / MA / MarketTrend / coin use other engines); no order, price, print or broker path is created or changed.

## 0.4.9 — supply-demand PAPER BUY filled from two consecutive fresh 0D snapshots (issue #164, owner decision)
Based on 0.4.8 (versionCode 182). `gmo_d1_preplan_v097.Preplanner.confirm_book(code, placed)` is called from the `GMOService.on_book_message` wrapper after `on_book`: it keeps the first fresh valid book (B1) of a code with an open D+1 KRX PAPER order in `plan["_book_ref"]` and, on the next fresh valid book (B2, 1-60 s later, ask <= order limit), calls `Engine.fill` for min(B1 size left, B2 size, remaining, affordable) at the higher ask + paper slippage; the shares are recorded in the 0.4.8 `eng._v0480_take` accounting so no print re-takes B2. A message with no newer valid book (zero / crossed / stale) or an ask above the limit clears the reference. Never in real mode (`ARTITRADE_REAL_MODE`), outside the regular KRX session or the engine D+1 window guard. The print path (`on_live_tick` -> `paper_match`) is unchanged. Policy conflict recorded in USER_ACTIVE_POLICY (2026-11-27). Consumers: GMO D+1 PAPER fills only.

## 0.5.0 — paper fills follow the real-trading process (issue #165, owner rule R15)
Based on 0.4.9 (versionCode 183). `real_parity_v0500` (installed from `android_runtime_v078`, failure-tolerant): `install_book_depth()` replaces `d_v19_portfolio.Book.available / available_sell / reserve` so the whole displayed best ask / bid size is takeable (was 50 %; `BOOK_PARTICIPATION` itself and the resting-order print proxy are untouched; one snapshot is still shared by all wallets through `_reserved`); `real_price_cfg(engine)` (called from `gmo_d1_preplan_v097` `GMOService.start`) sets `Engine.cfg.paper_buy_slip / paper_sell_slip` to 0 (Settings is frozen, so `cfg` is replaced). Consumers: AT / MA / MarketTrend stock paper fills (`D19PaperEngine._buy_limit_depth`, sell liquidity) and GMO paper fills (`Engine.paper_match`, `paper_match_krx_print_proxy`, 0.4.9 `confirm_book`). Audit of the remaining paper-only assumptions: `docs/artitrade/REAL_PARITY_AUDIT.md`.

## 0.5.1 — supply-demand D+1 entry is a three-rung split BUY decided before the open (issue #166, owner decision)
Based on 0.5.0 (versionCode 184). `gmo_d1_preplan_v097`: `compute_ladder` (condition price, fractions 30 / 35 / 35 % because 30 + 35 + 40 would exceed the per-stock limit, drops 1 % and 2 %, tick floored); `Preplanner._ensure_ladder` (called from `prepare` and `retry_ladders`, the latter from the `background` loop) computes it once per code and day from `night_futures_gate_v0260.gmo_ceiling` (EWY) or, when that value is unverified at 08:00, D close minus one tick, and records it in `plan["ladder"]`, the audit log `GMO_D1_LADDER_V0510` and the order purposes; `_step` hands over to `_ladder_step` (switch `LADDER_ENABLED`) which places `engine._order` per rung (`D+1_V097_<venue>_L1..L3`, limit = rung price, `reference` = price seen at placement) or one `_GAP` order when the first price is below every rung; marketable rungs are matched by the existing displayed-book paths (`paper_match` with fresh 0D + 0B, `confirm_book` two snapshots, NXT displayed ask), a resting rung (limit below `reference`) only by the price-reached rule at its own price and is hidden from `paper_match` / the print proxy (`consume_book_once`); a NXT -> KRX handover orders only what is left and waits while an earlier order is cancel-requested (`WAIT_CANCEL_CONFIRMATION`). Position identity unchanged: one engine position, `entry:<code>|<entry_date>` (0.4.1). NXT displayed size is whole (R15). Consumers: GMO paper fills and the GMO UI snapshot rows (`d1_preplans_v097` now carries `ladder`, `order_ids`).

## 0.5.2 — split BUY: a rung at or above the start price is bought now at the current price (issue #167, owner decision)
Based on 0.5.1 (versionCode 185). `gmo_d1_preplan_v097.Preplanner._ladder_place`: for a rung whose price is at or above the price seen at placement, the order quantity is `floor(per-stock limit x rung share / (current price x (1 + fee)))` (minus shares of that rung already filled on an earlier venue) with limit = current price (`reference` = current price, so it is not a resting rung and is matched by the displayed-book paths); log `GMO_D1_LADDER_RUNG_AT_CURRENT_PRICE_V0510`. Lower rungs stay resting at their own prices; every rung passed = the 0.5.1 gap-down `_GAP` order. Total committed amount stays within the per-stock limit (shares are bought at or below the rung price, shares of resting rungs are computed at their own price).

## 0.5.3 — no top-up after a sell; supply-demand pre-setup; quiet-hours candle completion (issue #168, owner rule R16)
Based on 0.5.2 (versionCode 186). `gmo_d1_preplan_v097`: `_ladder_step` cancels (`engine._cancel` + `acknowledge_cancel`) every active ladder order of the code when a sell fill exists or the position's exit has started (`pending_sell_id`, `first_filled_qty`, `second_filled_qty`, `first_profit_triggered`, `exit_stage`); `consume_book_once.hide_resting` also hides ladder orders (and the `_GAP` order) from `paper_match` and the print proxy once the exit started; `Preplanner.presetup` (called every `background` loop, idempotent) creates the plans and ladders from 06:00 until each venue's preparation window once `night_futures_gate_v0260.state` is VERIFIED (`prepare(preset=True)`, `plan["preset_at"]`). New module `offhours_prework_v0530` (installed from `android_runtime_v078`, failure-tolerant, daemon thread `ARTITRADE_V0530_OFFHOURS`): from 20:05 of a trading day until 07:45 it asks `runner.api.history_bars` for each stock with live bars of that day and inserts the missing finished regular-session candles with `INSERT OR IGNORE` into `bars` (source `KIWOOM_REST_OFFHOURS_V0530`, same checks as `d_multiframe_recovery_fix14.recover_frame`: regular KRX slot, closed, volume > 0, OHLC, code, day); yields when `runner._tick_queue.qsize() >= 24`; state `stock/offhours_v0530.json`, log `stock/offhours_v0530.jsonl`. No signal discovery, order or ledger write. Consumers: next-morning MA / trend history of AT, MA, MarketTrend (bars), GMO D+1 entry. Open list: `docs/artitrade/OFFHOURS_PREWORK_PLAN.md`.

## 0.5.4 — BUY-time reward / risk in the execution history (issue #169)
Based on 0.5.3 (versionCode 187). `entry_rr_v0540` (called from `position_uid_v015.install` -> `with_position_uid`, right after `annotate_packet`, on the already parsed hub packet): for each wallet owner (`stock/at`, `stock/ma`, `stock/trend`, `coin/general`, `coin/ma`, `coin/trend`; supply-demand has no stop and is excluded) it reads the per-position sidecar written at the BUY since 0.3.4 / 0.3.7 (`rr_size`, `entry_ctx.rr`) from the wallet database through a READ-ONLY connection (no trading gate, 20 s cache) and adds `entry_rr` {ratio, gain_pct, loss_pct, stop_source} to the position and execution rows by the native position id. `UnifiedVisualActivity.buildTradeGroupCard` shows "매수시 손익비 1 : r" and "1차 익절 / 손절" from the first fill of the trade that carries it ("기록 없음" otherwise). Nothing is written or estimated.


## 0.5.5 — stock MarketTrend history preload (issue #170) and held supply-demand exit watchdog (issue #171)
Based on 0.5.4 (versionCode 188). `market_trend_history_v0550` (installed from `android_runtime_v078`, failure-tolerant): wraps `market_trend_runtime_v043.Coordinator._raw_history` (stock only: local `bars` first; the previous session's last bar counts as current until the first bar of today can have completed; the broker history call only for a really missing bar, one call per second in total and one per symbol/frame per 120 s, a throttled call returns the local bars) and `Coordinator.start` (a preload thread copies local bars into empty `_history` slots every 30 s, pre-open included, never over a longer/fresher series; counters in `stock/mt_history_v0550.json`). Entry rules and the vendor `_closed_series` / `_confirmed_recent` contiguity tests are unchanged. `gmo_held_exit_v0550` (installed from `android_runtime_v078`, failure-tolerant): wraps `d_live.LivePaperRunner._new_tick` (lock-free ingress counters of held GMO codes), `_start_market_workers` (watchdog thread, every 0.4 s: the newest in-memory KRX print of each held code, if still fresh by `exchange_stamp_is_fresh` (3 s) and newer than the last one offered, goes to `GMOService.on_live_tick`; the engine's `q.at <= last_at` guard makes a duplicate harmless) and `GMOService.on_live_tick` (engine call counter); a print at or above the first target that did not start the exit within 5 s writes the issue `GMO_HELD_TP_TOUCH_UNPROCESSED` once per code and day; counters in `stock/gmo_held_lane_v0550.json`. Dependencies: `STOCK_FEED` (queue, freshness gate), `STOCK_GMO` (engine), `STOCK_TREND`. No order, fill, price or rule is created or relaxed. Evidence and limits: `docs/artitrade/MT_HISTORY_V0550.md`.

## 0.5.6 — supply-demand first take-profit as a resting sell (issue #172)
Based on 0.5.5 (versionCode 189). `gmo_resting_tp_v0560` (installed from `android_runtime_v078` before `gmo_held_exit_v0550`, failure-tolerant) replaces the vendor `Engine._trigger_first_tp`: when a held position in stage NORMAL meets a print at or above `entry x (1 + first_profit_target)`, the remaining split-buy orders are cancelled, a SELL `TP<n>_FIRST_20PCT` is created with limit `up_tick(target)` and filled at that limit by `Engine.fill` (fees and tax from the engine config); the stage moves as after any first-target fill. No book and no 3 s freshness gate: the order rests at the exchange in real trading. `gmo_held_exit_v0550.record_ingress` (feed worker, lock-free) keeps the first qualifying print of a held code; the watchdog thread (`apply_touches`) applies it under the GMO lock, only if the print is newer than the latest BUY fill of the code (`gmo_resting_tp_v0560.placed_at`). The same replacement serves prints that reach the engine through the tick consumer. Dependencies: `STOCK_FEED` (ingress, parse bounds: positive price and volume, exchange time within 115 s), `STOCK_GMO` (engine, cash, fills). Later exit rules, D+16, the ladder BUY and every other strategy are unchanged. Open: queue position / quantity of a resting order is not modelled; a phone that is off sees no prints.

## 0.5.7 — resting take-profit recovery from candles (issue #173) and supply-demand dashboard counts (issue #174)
Based on 0.5.6 (versionCode 190). `gmo_resting_tp_v0560.catch_up` (called every 30 s from the `gmo_held_exit_v0550` watchdog thread, so also right after the app starts): for each held GMO position in stage NORMAL it reads the finished 1m / 5m candles of the stock `bars` table (official Kiwoom 5m `FIX15_VERIFIED_KIWOOM_REST` and 1m, or live 1m) through `runner.store.connect()` and takes the earliest candle that started AFTER the latest BUY fill and whose high reached `up_tick(target)`; the resting sell is filled at its limit at that candle's end through the engine (`_trigger_first_tp` -> `fill`), `protected_peak` is set to the highest high since, the evidence (frame, candle, source) goes to the engine audit `RESTING_TP_CATCHUP_V0560`. The app-evaluated exits after the first target (+2 % floor, peak -3 %, second target, trailing, D+16) are not replayed. `UnifiedVisualActivity.calculateStats` (stock/gmo only): `flowBought` counts a BUY once per position (position uid, else code + entry date) and `flowSold` a SELL once per order id; other strategies keep the row count.

## 0.5.7 — after-close collection status on the market feed card (issue #175)
`offhours_prework_v0530.status(root)` (read-only; phases running / done / paused / waiting, only inside the 20:05-07:45 quiet window; `_STATE.running/progress` are set by `run`) is put into the snapshot as `stock_feed.offhours` by `android_runtime_v078._phone_runtime_snapshot`; `UnifiedVisualActivity.feedCard` adds one line under the feed state (teal, amber when paused) and lets the card grow only when the line exists. Display only; no order, ledger or collection change. `DashboardCountPolicyV0570` (pure Java, JVM-tested by `DashboardCountPolicyTest`) holds the supply-demand buy/sell counting of issue #174.

## 0.5.8 — current-book confirmation for quiet stocks (issue #176)
Based on 0.5.7 (versionCode 191). `rest_book_confirm_v0580` (installed last from `android_runtime_v078`): `confirm()` makes at most one official `ka10004` inquiry per (stock, decision token) through `LivePaperRunner.api` (>= 0.5 s apart, 2 s cache, result accepted only when the code matches, `return_code` 0, the book time is today's, ask >= bid > 0, ask quantity > 0 and the last trade price lies inside [bid, ask]); `inject_book()` writes the snapshot into `runner.engine.book` (`_items`, `_bid_depth`, fresh reservation) with the fetch time. Consumers: MA - `ma_pass` (thread started by the `_start_market_workers` wrapper) offers one REST-stamped tick (marker `REST_CONFIRMED_LAST_TRADE`) to the `ma_v067_stock_runtime` entry queue only for a watched stock whose rule already fires at its last trade inside the close-minus-10..2 s window (`ensure_ma_worker` starts the queue/worker when needed); MarketTrend - wrapper of `Coordinator._preclose_candidates` (`trend_pre_step`) renews the stock quote stamp of armed (WATCHING) quiet stocks; close-betting - `close_pass` renews `BookTracker` and the latest-trade record of the quiet focus stocks 15:05-15:19 once per 60 s. Strategy rules, limits, wallets, slots and the paper fill (displayed ask quantity) are unchanged; real orders stay disabled.

## 0.5.9 — weekend deep audit of the managed stock candles (issue #177)
Based on 0.5.8 (versionCode 192). `offhours_prework_v0530.target_day`: a non-trading day is quiet window all day and refers to the previous trading day; `long_window()` is true when the next trading day is two or more days away. `offhours_weekend_v0590.run_audit` (called by the v0530 thread loop only in a long window, after the day's `bars_completion`): for the stocks with 5m bars in the last 5 trading days and for 5m / 30m / 60m it calls `ka10080` deeply (up to 12 pages, `deep_history`) and inserts the missing finished regular-session candles (`audit_code`, `INSERT OR IGNORE`, vendor reference-slot / closed / OHLC / code / day checks, source `KIWOOM_REST_OFFHOURS_V0590`), retrying a failed stock in later rounds (3 attempts, then `unresolved`); `backlog_inventory` counts the vendor diagnostics "검증 미완료 / 대기 초과 / 지연" of the last 7 days at the start and the end, `coverage` the stored vs expected candle counts; state `stock/offhours_v0590.json`, log `stock/offhours_v0590.jsonl`. Yields to a busy tick queue (>= 24), 8,000 requests per window, 0.4 s between requests, three failures in a row pause 30 min. `offhours_prework_v0530.status` shows the audit line on the market feed card. No signal, order, position or ledger write.

## 0.6.0 — entry context backfill (issue #178) and combined candles completion (issue #179)
Based on 0.5.9 (versionCode 193). `entry_ctx_backfill_v0600.run` (called every round by the `offhours_prework_v0530` thread in the quiet window; local SQL, no network): for the stock positions of AT (`nl1118_reference_positions.intent_json`), MA (`ma_v067_positions.state_json` in the MA database) and MarketTrend (`positions.payload` of `stock/trend/market_trend_wallet_v054.sqlite3`) it rebuilds `entry_ctx` (MA 5/10/20/60/120 value, slope, entry above/below; trend; `rr` copied from `rr_size`; market score `None`, basis NOT_RECORDED_AT_BUY_BACKFILL) from the `bars` rows of the position's frame whose candle end is at or before the BUY time (`rr_size_v0340.stock_bars_before`, newest 140) and writes it only when it rests on more completed bars than the stored one; every unresolved position id with its reason is in `stock/entry_ctx_backfill_v0600.json`, each written position in the `.jsonl`. Supply-demand (GMO) has no sidecar and is excluded. `all_venue_complete_v0600.run` (same thread): for every managed stock (5m bars in the last 5 trading days) it asks `ka10080` with `stk_cd + _AL` for 5m and 30m (2 pages, 6 on a weekend / holiday, not older than 45 days) and `INSERT OR IGNORE`s the completed candles into `bars_all` of `stock/all_venue_bars_v0440.sqlite3` (1.0 s between requests, 40 stocks per round, 600 s rest, three attempts, yields to a busy tick queue); the shared `bars` table and every strategy are untouched. `offhours_weekend_v0590` is paced the same way (1.0 s, 40-stock rounds, 600 s rest, 10 trading days, 20 pages). The market feed card line also reports the combined work.

## 0.6.1 — daily-bar verification backlog cleared in the quiet hours (issue #180)
Based on 0.6.0 (versionCode 194). `blocked_day_repair_v0610.run` (called every round by the `offhours_prework_v0530` thread, window 20:05-07:45): stocks with a BLOCKED row of `v19_higher_frame_audit14` (tf day) or a PENDING `daily_ohlcv_revision_cases` row get the vendor `d_multiframe_recovery_fix14.recover_frame(store, engine, api, code, 'day', at=stamp)` twice, with two stamps of the target trading day (20:05:00 and +10 s, moved after the newest `v19_frame_revision_confirm` stamp of the stock when that is later) and a real 6 s pause, so the vendor's own two-snapshot rule is met by two independent official requests. Cause: the vendor `_frame_repair_loop` only works on weekdays 08:55-15:40 while the official candle of the day changes until 20:00. 10 stocks per round, 600 s rest, 3 attempts, yields to a busy tick queue; REVIEW cases (tied to a signal or position) are not touched; before/after counts and new pending orders in `stock/blocked_day_repair_v0610.json(l)`. New day-reference pending orders it may create are the ones the vendor creates at the same as-of time and fill only in a live KRX session. 5m/30m/60m references are session bound and not touched.

## 0.6.2 — BUY-time context of coin positions and the stock market score recorded after the close (issue #181)
Based on 0.6.1 (versionCode 195). `entry_ctx_backfill_v0620.run` (called every round by the `offhours_prework_v0530` thread, window 20:05-07:45): for every position of the three coin owners (reference `coin/base` `nl1118_reference_positions.intent_json`, MA `coin/ma_epoch_v067` `ma_v067_positions.state_json`, MarketTrend `coin/trend` `positions.payload`) without a context written by this backfill, one official public Upbit candle request (`/v1/candles/minutes/{5,30,60}` or `/v1/candles/days`, 200 candles ending at the frame boundary at or before the BUY, 0.5 s between requests, 400 per round) gives the completed closes before the BUY; `entry_ctx_backfill_v0600._process` (shared with the stock owners) builds `entry_ctx` (MA 5/10/20/60/120 above-below and slope, trend, the stored `rr_size` copy, the market score) and writes it into the sidecar only; a context of the real-time recorder is replaced only by one with more bars or one that adds the score. Market score: the value the strategy stored at the BUY (`market_score_at_buy`), else the last score recorded before the BUY with its age (`ScoreBook`: coin `coin/ai/AI_RESEARCH_V040.sqlite3 market_score_observations` max 1 h, stock `market_research_v033.sqlite3 score_events` max 20 h; never from the future). The reference-bar coin owner's missing RR is recomputed from its stored plan (entry / stop / first target, same formula as the recorded `rr_size`); MA and MarketTrend coin RR stay empty with a reason. Unresolved positions are listed in `coin/entry_ctx_backfill_v0620.json`. No order, fill, price or wallet is touched.

## 0.6.3 — no pending orders after the close, NXT evidence, requests ledger (issue #182)
Based on 0.6.2 (versionCode 196). `blocked_day_repair_v0610._recover` calls the vendor `recover_frame(store, NoOrderEngine(engine), api, code, 'day', at=stamp)`; `NoOrderEngine` forwards every attribute read and write to the real engine and replaces only `_enqueue_signals` (the creation of `v19_orders` rows) by a counted no-op, so the repair verifies and corrects daily bars and re-classifies existing orders as of 20:05 of the trading day but queues nothing; the vendor's own enqueue in the next trading hours creates the orders from the `NEW` signals. Finding (device database): the official daily candle includes NXT after-market volume (167 of 206 same-day cases kept growing after 18:05); the stored daily bars are a mix of bases (corrections taken between 15:xx and 19:xx) while 5m/30m/60m are KRX regular session only. New file `docs/artitrade/OPEN_REQUESTS.md`: the owner-request ledger every agent updates in the same commit as the work. The KRX + NXT integration is at stage 1 (combined candles collected); stage 2 (strategies on combined bars, orders after 15:30) is not done.

## 0.6.4 — stock market score recorded after the close (issue #183)
Based on 0.6.3 (versionCode 197). `market_research_v033._MarketWorker._fetch_loop` (stock): when `krx_session_v041.status` says the regular session is closed it still closes the band accounting and publishes the closed display as before, and then calls `_record_after_hours`: on a trading day between the KRX close and 20:00 (`krx_session_v041.after_hours_status`; not on the NXT closed day 2026-11-19) the same `_fetch_stock` score is computed every 3 minutes and written with `ScoreLedger.record_score_event_only` into `score_events` (`meta.session = AFTER_HOURS`) without any band / cohort row. `display_snapshot` (no score outside the regular session) and `at_market_score_gate_v107` (fresh strictly positive score or UP regime) are unchanged, so no buy permission changes. Readers of `score_events` (BUY record `buy_record_v0430.score_snapshot`: a recorded score younger than 10 minutes is the score of that moment; the backfill `ScoreBook`; the AI analysis tables) now find after-close points. Open owner decision: whether the AT gate should use the after-close score.

## 0.6.5 — KRX + NXT integration stage 2: after-hours 5m / 60m signals, day-bar alignment, impact report (issue #184)
Based on 0.6.4 (versionCode 198). Engine session table (vendor `d_v19_portfolio`): KRX regular 09:00-15:30, POST (venue KRX) 16:00-20:00, NXT PRE 08:00-08:30, nothing 15:30-16:00. `on_extended_minute` builds separate completed POST / PRE frames (`v19_venue_frames`) and signals; it now needs 3 previous 5m / 2 previous 30m-60m bars of the same session (`patch_v065_post_session_lookback.py`, appended to the proven patch chain after `patch_v010`, shipped engine sha `6368a9d7...3a86`; before: 100 / 48 bars, impossible, so only 30m signals existed). Everything after the signal (volume 2x and above the maximum, shape rejection, DIVERSE gate, upper-wick gate, fresh 0D book, one position per code, limits) is unchanged. `blocked_day_repair_v0610` (wrapper without order creation) additionally aligns every managed stock's day bars of the last 3 trading days to the final official candle after 20:05 (batch 25, 300 s rest); `combined_impact_v0650.run` (quiet window, local reads) compares the trend label, the MA20 side and the volume of the regular `bars` with the combined `bars_all` and writes `stock/combined_vs_regular_v0650.json` (+ readiness share); `krx_session_v041.after_hours_status` is NXT PRE 08:00-08:30 and POST 16:00-20:00 and is tested equal to `live_session`. Regular-session 5m / 30m / 60m bars and every strategy decision stay on the KRX series (stage 2 step 3 not switched; device export: trend label differs for 2 of 11 stocks).

### 0.6.5 additions (issue #184): after-hours buy permission, closing auction, after-close work resilience
* After-hours score = regular score (owner "똑같이 써"): inside NXT PRE 08:00-08:30 and POST 16:00-20:00 `market_research_v033._after_hours_display` publishes the stock score recorded within the last 10 minutes as the current score (not stale, `session = AFTER_HOURS`); `at_market_score_gate_v107.score_evidence` / `buy_allowed` (fresh strictly positive score, or an UP regime of the bought stock on its frame) therefore works exactly as in the regular session; without a fresh recorded score the closed display stays.
* Closing auction (KRX 15:20-15:30, owner 2026-11-27: quote frozen, nothing matched, single price at 15:30): `krx_session_v041.status` says "종가 단일가" (still open for the score), `in_closing_auction`, `in_regular_clock(KRX)` = continuous time; the engine `live_session(KRX)` = 09:00-15:20 and 16:00-20:00 (patch_v065), so no fill, exit or entry is decided on the frozen quotes. Open: the fill at the single closing price at 15:30 is not modelled (orders wait for the after-hours session or the next day).
* After-close work (`offhours_prework_v0530`, `offhours_weekend_v0590`, `all_venue_complete_v0600`, `blocked_day_repair_v0610`): errors of kind AUTH (not-allowed IP, token), RATE, NETWORK pause 5 minutes (was 30), the card says why and in how many minutes, the attempts of the stock are not burnt; first start 60 s after the app starts (was 5 minutes); on trading days 15:30-20:05 the card says the work starts at 20:05 because the after-hours session trades until 20:00.
* Shipped engine sha after the chain v092..v010 + v065: `6368a9d75b1bc7e4ed9ebbd9df37cb289a361a6a9293f8bbfcb0b52e1b363a86`.

## 0.6.6 — after-hours trading for MA / MarketTrend / supply-demand, unified KRX+NXT bar series (issue #185)
Based on 0.6.5 (versionCode 198), versionCode 199. Owner 2026-11-27: KRX and NXT are one market; MA, MarketTrend and supply-demand (GMO) must also trade after hours; the reference-bar after-hours volume history must be the unified series.
* Engine patch `patch_v065_post_session_lookback.py` (still appended after `patch_v010`; shipped engine sha **327515cf0b2ed0bbcb4106aa4b43078b06e1da6c82502e547e6c339508593fb8**, replaces `6368a9d7...` as the current sha): (1) `on_extended_minute` reference volume history = UNION of `bars` (regular, no `EXT_` source) and `v19_venue_frames` ordered by time, latest `reference_volume_lookback` rows (required counts 100 / 48 / 2 unchanged); (2) completed extended frames are also written to `bars` with source `LIVE_EXT_<venue>_<period>`; (3) `live_session` KRX continuous end = `krx_session_v041.CLOSING_AUCTION_MINUTES` before 15:30; (4) `projectgmo/engine.py`: the 6 `in_regular_clock` sites use `in_tradable_clock`; (5) `stock_ma_engine.py`: new entries also in 16:00-19:59:15.
* `krx_session_v041`: `in_post_clock`, `in_tradable_clock` (= continuous regular time or POST 16:00-20:00, KRX), `is_tradable_session`; POST exists from 2026-09-14, weekdays only, not on CLOSED dates, ends 17:00 on 2026-11-19.
* MarketTrend (`market_trend_runtime_v043`, `market_trend_1118_runtime`, `market_trend_preplan_v099`): entry scan, outage loop, missed-entry loop, readiness use `is_tradable_session`; `_end_clock` continues the 30m / 60m grid through POST (last end 20:00), day frames unchanged.
* `after_hours_bars_v0660` (called every round by `offhours_prework_v0530._loop` before `combined_impact_v0650`): copies `v19_venue_frames` -> `bars` (`LIVE_EXT_*`) and the official combined 08:00-08:30 / 16:00-20:00 5m, 30m bars (`bars_all`) -> `bars` (`AL_EXT_OFFICIAL`) only where missing; report `stock/after_hours_bars_v0660.json`. `combined_impact_v0650` regular series exclude `EXT_` sources.
* Not changed: closing auction 15:20-15:30 (no decisions), 15:30-16:00 nothing, close-betting buys only 15:10-15:20. Not verified on a device; after-hours 5m / 60m signals stay rare under the strict unified rule.

## 0.6.7 — closing auction is not a missing candle; combined-candle fill on its own thread (issue #186)
Based on 0.6.6 (versionCode 199), versionCode 200. Owner 2026-11-28: the single-price fill at 15:30 is NOT wanted; the time 15:20-15:30 must not count as missing candles; why is the combined candle not complete.
* Engine patch `patch_v065_post_session_lookback.py` (still after `patch_v010`; shipped engine sha **6d08ccd0cd25ca571e5358d54fc90843347389eb12924a147925b696703de645**, replaces `327515cf...`): `d_candidate_history` counts a 380 minute session (09:00-15:20; was 390, +10 "unobserved" minutes every night shown as "미관측 N분" / DATA_GAP); `d_minute_repair_fast.is_closed_regular_minute` no longer queues minutes 15:20-15:29. Already correct: expected 5m candles end with the 15:15 candle, 30m with 15:00 (`is_krx_regular_reference`, `offhours_weekend_v0590.expected_slots`).
* `offhours_prework_v0530._combined_loop` (own thread `ARTITRADE_V0670_COMBINED`, every 60 s in the quiet window): `all_venue_complete_v0600.run` (BATCH 60, ROUND_REST 120 s, one request per second unchanged) then `combined_impact_v0650.run`. They were the last steps of the shared `_loop` (behind up to 1500 requests of the bar completion, the weekend audit, 5 min sleep).
* `combined_impact_v0650`: the readiness report was taken once per day at the first turn of the night and stayed there; it is now repeated every 30 minutes until the fill of the day is finished, then final (`final`, `fill` {done,total,finished}).
* Not done: strategies deciding on the combined candles (needs live KRX+NXT merged candles; regular live candles are KRX trades only; on the device export 88 % of 2,978 five-minute candles of 11 stocks were identical, 12 % differ). Not verified on a device.

## 0.6.8 — one freshness rule for every strategy, stock and coin, buy and sell (issue #187)
Based on 0.6.7 (versionCode 200), versionCode 201. Owner 2026-11-28: apply the removal of the 3 second rule to ALL strategies, stock and coin, and sell without the 3 second rule when the quantity exists at the target price.
* `fresh_rule_v0680` (overlay, imported by name from the vendor engine): `touch(market)` (the stream receiver got any message), `alive(market)` (20 s stock / 15 s coin), `book_ok(age, market, limit)` (<= limit as before, or the line is alive and the snapshot is <= 120 s old), `print_ok(age, market, limit)` (<= limit as before, or alive and <= 115 s). A dead line = the old 3 s behaviour.
* Engine patch `patch_v065_post_session_lookback.py` section 7 (shipped engine sha **7e2b350e782311083df5e74de1c6fac14a2991af3f7d6637c88b557a327c630c**, replaces `6d08ccd0...`): `d_minute_repair_fast.exchange_stamp_is_fresh`, `d_v19_portfolio` (Book.available / available_sell / reserve, process_realtime_tick), `d_live` (tick worker delay, GMO book re-registration, feed lag drop, `touch('stock')` at the ingress `_v071_enqueue_feed`), `d_gmo_runtime` (quote age, priority book, tick book), `at_close_engine` / `at_close_runner` / `at_close_bridge`, `d_upbit` (trade 10 s, book 6 s, tick queue 0.75 s, `touch('coin')` per frame, book event age).
* Overlays switched to the rule: `real_parity_v0500`, `market_trend_runtime_v043`, `market_trend_preplan_v099`, `rest_book_confirm_v0580`, `ma_v061_fast_entry`, `ma_v061_stock_runtime`, `ma_v067_stock_runtime`, `ma_v067_coin_runtime`, `coin_held_depth_v014`, `coin_partial_entry_v094`, `trend_partial_entry_v094`, `gmo_d1_preplan_v097`, `gmo_partial_entry_v094`, `reference_1118_runtime`, `android_runtime_v078`, `unified_recovery_v092`.
* Deliberately NOT changed: manual sales (`android_manual_paper_sell_v085`, `stock_manual_v086`: a person's own tap, the price on the screen is the price sold), screens / diagnostics (`market_feed_health_v004`, `stock_quote_truth_v066` display), candle counts (3 frames), the broker transport check (receipt vs exchange stamp <= 3 s), AI research records.
* Not verified on a device or with the broker.

## 0.6.9 — coin MarketTrend entries lost to a late candle; coin book path without write locks for unheld markets (issue #188)
Based on 0.6.8 (versionCode 201), versionCode 202. Engine unchanged (shipped engine sha stays `7e2b350e782311083df5e74de1c6fac14a2991af3f7d6637c88b557a327c630c`). Owner 2026-11-28: no new MarketTrend coin buys since the day before; is it the market or the code, and fix the other coin errors.
* Finding (device export 2026-11-28 22:06; Upbit candles replayed through the 11.20 rule): at least 4 coin signals fulfilled the rule in 2 days (DOS 60m, ETH 30m, USD1 30m / 60m) and none bought. Causes: the just-closed candle arrived 45-80 s late at every boundary (`OPERATIONAL_WATCH_HISTORY_MISSING`, ~2,000 / day), a print was consumed before the candle was there (quiet coins were never evaluated again), and two fixed 10 s / 3 s tests in `market_trend_1118_runtime` the 0.6.8 sweep had missed.
* `mt_coin_boundary_v0690` (used by `market_trend_runtime_v043.Coordinator._prefetch`, coin only): lap order held > armed RSI watches (`_nl1118_watches` status WATCHING) > incomplete > rest; the lap restarts at every candle boundary (`lap_token`); a complete series that is behind its candle is asked again after 1.5 s (armed / held) or 8 s (others) instead of 45 s.
* `market_trend_1118_runtime._entry_window`: a print is consumed only when at least one frame had a completed candle (`evaluated`); the two fixed tests use `fresh_rule_v0680`.
* `coin_book_gate_v0690` (`nobody_holds`, 0.5 s cache of the markets with an OPEN position, cleared by every book that filled something): `coin_partial_entry_v094.topup_verified_coin_book`, `reference_1118_runtime.book_coin` and `ma_v067_coin_runtime._process_v067_exits` no longer open a `BEGIN IMMEDIATE` write transaction for a market nobody holds (device: a book waited 3-4 s, 140 ms average, 11 s maximum). The vendor `d_upbit.CoinLedger.process_book` is unchanged (still one write transaction per book).
* Unchanged on purpose: the MarketTrend entry rule, the one-position-per-coin policy (a coin MA already holds is refused for MarketTrend), the sheet-11.22 regime blocks (owner workbook). Not verified on a device.

## 1.0.7 - 1.1.8 - the virtual-short strategies 기준봉(S) / MA(S) and everything connected to them (issues #231 - #243)

Chain (data flows left to right, nothing flows back into a trading ledger):

`bybit_public_v108` (public REST, no key) -> `short_shadow_v108` (one thread `ARTITRADE_V108_SHORT_SHADOW`, started from `android_runtime_v078.hub_records_ui_v104`; signals from the Upbit reference / MA pure functions `d_upbit.ref_features`, `coin_ma_engine.ma_reference_decision`, exits from `new_legacy_1118_policy` through `short_full_mirror_v111`) -> `short_ledger_v120` (single writer, own SQLite files `coin/short_ref/short_paper.sqlite3`, `coin/short_ma/short_paper.sqlite3`: wallets 4 frames x 6 rules, positions, executions, market score at buy / sell) -> `short_hub_v115` (read-only connection; hub keys `coin.sref.ledger` / `coin.sma.ledger` in the coin ledger shape + rule_summary / rule_table / rule_series / cell_series / cell_trades) -> Java: `UnifiedVisualActivity` (`strategyList`, `ledger()`, `research()` empty for the short tabs, `renderHome` branch) -> `ShortBoardUi` (tabs) and `IntegratedBoardUi` (integrated dashboard).

Linked places (what reads the short strategies): strategy tabs (`strategyBar`, 5 coin tabs); holdings (`buildHoldingCard`: USDT prices, no force-sell button for a virtual position); fills history (entry = BUY / exit = SELL, `side_real` keeps the real side); frame charts / ledger history (generic code through `strategyList`); market score at buy and sell (`buy_score` / `sell_score`, written by `short_ledger_v120` from the market-score journal); integrated dashboard (3 groups, six rule columns); integrated holdings (`integratedHoldings()` loops `strategyList`, distinct `position_uid` SREF:n / SMA:n); integrated daily profit and analysis (loop `strategyList`, execution rows with `net_pnl`); pause switch (flag file `coin/short_shadow_v108_off`, read by the shadow loop each cycle, written by the board); export / backup (`android_ledger_backup._candidate` takes every `.sqlite3` / `.json` / `.jsonl` under `coin/`, so both ledgers and the shadow files travel with the error-history ZIP, test `test_v1150_short_screens.py`).

Resets (who deletes what): `ledger_reset_v114` (1.1.4 / 1.1.6, hook in `LedgerAntiRollbackV002` before the guard check, once) empties every trading wallet incl. both short ledgers and, through `run_gmo_once`, the supply-demand JSON state; the anti-rollback witness is rebased only for the touched SQLite ledgers; research / candles / market-score journal are kept. `fresh_epoch_reset_v106` deletes `coin/**` history files including the short ledgers (they are recreated at the next start); `history_reset_v0140` does not list them.

Locks and files: the short chain imports nothing of the vendor store and takes no ledger gate (tests: a locked ledger file fails soft, a reader never waits). `stock_gate_split_v116` is separate: it splits `DStore.lock` of the stock D store into a trading gate and a data gate (research, screen snapshot, rank bookkeeping, KRX probe, after-hours copy on the data gate); the short chain does not use that store.

Not connected (on purpose or open): the short strategies have no entry in `ANDROID_OPERATION_V074.json` / the operation page (no per-frame settings, one switch for both); the Upbit pause state (`strategy_pause_hooks_v0730`) does not affect them; the stock ledger is not physically split (the gate is); the instrument tick size is inferred from the printed decimals (`instruments-info` not used); the funding rate is taken from the ticker at the time of each poll.

Tests of this chain: `test_v1070_hold_sessions`, `test_v1080_short_shadow`, `test_v1110_full_mirror`, `test_v1200_short_ledger`, `test_v1140_ledger_reset`, `test_v1150_short_hub`, `test_v1150_short_screens`, `test_v1160_gate_split`, `test_v1180_integrated_board` (+ `ShadowShortSummaryTest`, `HoldSessionsTest` in Gradle).
