# Parity: virtual shorts / MA entry observations / wait status (APK 1.8.4 -> PC feature `shorts`)

Code: `ARTITRADE_PC/artitrade_pc/ui/feature_shorts.py` (screens), `shorts_model.py` (logic, no Qt), tests `ARTITRADE_PC/tests/test_f_shorts.py` (+ `shorts_fixture.py`, synthetic data in the engine's real shape; one test builds a REAL short ledger with `short_ledger_v120` -> `short_hub_v115.ledger_record` and renders it).
Standing rules checked: R24 units on every number, R25 compact, R29 shapes (rule rows large, counts a slim line), R30 every waiting row says why, R32 / R37 (names, replaced strategies), "기준봉(S)/MA(S) are viewable only, in no profit figure anywhere" (owner 2026-12-06, #258): the pages read only `coin.sref|sma.ledger`, never touch `dashboard_list`, and a test pins that the dashboard list stays `swap / panic / ma`.

| Phone (Java) | PC | Status |
|---|---|---|
| `ShortBoardUi` header (title, link chip OK / STALE / wait, pause button) | `ShortBoard._build` | PORTED |
| `ShortBoardUi` hero (4 short rules only, `숏 4가지 규칙 합계 · 청산 n건 · 승률 · 진행`) | `SM.board_totals` / `hero_sub` | PORTED |
| rule order (short rules by result, no-trade rules in owner order, reference rows last) | `SM.order_rules` | PORTED |
| `ruleRow` (rank / `참`, diverging bar, win rate, avg %, profit factor, `표본 부족` < 30, `참고`) | `ShortBoard._rule_row`, `RuleBar`, `SM.rule_line` | PORTED |
| select / second tap closes / frame chips (전체, 5분, 30분, 1시간, 일봉) / remember selection | `select`, `select_frame`, `_SEL` | PORTED |
| detail: result curve (SparkView), latest 12 trades, empty texts | `_fill`, `widgets.Spark`, `SM.detail_*`, `trade_texts` | PORTED |
| `ShortBoardUi.BarView` / `SparkView` | `RuleBar` / existing `widgets.Spark` | PORTED |
| motion: numbers glide 650 ms Decelerate(1.6), bars 720 ms (1.7), curve draws itself, rows rise once per visit, detail opens/closes by height (320 / 240 ms) | `glide`, `RuleBar.set`, `fade_in`, `_expand`, `_collapse` (time based, `motion.py`) | PORTED |
| `renderShortBoard` (`short_shadow_v108_off` legacy flag + `ShortControl` pause) | `ShortBoardPage`, `SM.board_paused`, `toggle_pause` | PORTED |
| `isShortRow` holding card (USDT prices, `현재가 · priceAge`, no stop/target ladder, no manual sell) | `short_position_card` | PORTED (deviation: the % pill = KRW result / KRW notional; the phone divides the KRW result by the USDT notional) |
| short fills list (entry = BUY, exit = SELL) | `ShortBoardPage` table | PORTED (compact table, not the generic history cards: those belong to the `history` feature) |
| `ShortControl` (file `coin/short_control_v125.json`: paused, paused_frames, seed; seed 10,000-2,000,000,000; defaults) | `SM.control_*` (atomic replace, Windows retry, UTF-8) | PORTED; test: the ENGINE's `short_control_v125.normalise/Control` reads what the screen wrote |
| `operationShortCard` / `addShortOperationSection` / `saveOperationAll` short part | `OperationShortsPage` (own page `operation_shorts`) | PORTED (validates both strategies before writing; the phone could save the first and fail on the second) |
| short part of `showStrategyPauseDialog` (strategy / frame check boxes) | `OperationShortsPage` check boxes | PORTED on the operation page (the shared pause dialog lives in `dialogs.py`, not edited here) |
| `ShadowShortSummary` (read, link state, legs, best leg, ambiguous) | `SM.ShadowSummary` | PORTED |
| `renderShadowShort` + `shadowTile` / `shadowKindRow` / `shadowGroupTitle` / `shadowTileRow` / `shadowChip` / `shadowCell` / `shadowPct` / `shadowColor` / `holdText` | `ShadowShortBlock`, `shadow_short_block()`, `ShadowShortPage` (also reusable inside the analysis tab) | PORTED |
| `renderMaEntryObservations` (MA waiting list + `MA 매수 임박` cards, 60 s freshness, stopped frames hidden) | `MaWaitPage('coin'|'stock')`, `SM.ma_observations` | PORTED. The live price line uses `win.live_price(code, market)` when the `system` feature provides it, else `조회 중` |
| `strategyStopped` (`ma_wait_pause` result) | `SM.strategy_stopped` | PORTED |
| coin MA `wait_status.text` (why no buy-wait / holding, 1.8.0) | `SM.wait_status_text`, shown on `MaWaitPage('coin')` when the list is empty | PORTED (the same line on the generic strategy page is the `strategy_board` feature's job) |
| `isShortRow`, `usdt`, `priceAge`, `shortKst`, `HoldSessions.parseMillis/elapsed`, `tfLabel` | `SM.*` | PORTED |
| nav entries 기준봉(S) / MA(S) right of the coin strategies | `install()` pages `coin/sref`, `coin/sma`, `coin/ma_wait`, `stock/ma_wait`, `shadow_short`, `operation_shorts` | PORTED |
| `renderTrendWatchPending` (coin 마켓트렌드 RSI pre-watch) | - | N/A: the coin 마켓트렌드 is replaced (R37); the phone itself hides its tab (`isDiscardedStrategy`, 1.6.5), so the screen is unreachable there. Not built |
| `confirmManualTrend` / `set_trend_manual` toggle | - | N/A: no caller anywhere on the phone (dead code) and it switches the replaced 마켓트렌드 entry mode. `Bridge.set_trend_manual` stays available |
| Drafts of unsaved operation fields (`operationDraft`, `persistOperationDrafts`) | - | N/A for the short page (fields keep their text while the program runs) |

Not in this area / left to the other features: generic strategy page (frame cards, wait-status line there), history / policy history, live price overlay (`win.live_price`), the shared strategy-pause dialog, the analysis tab itself (embed with `shadow_short_block()`).
Found while checking (shared files, not edited): the global QSS has no `QLineEdit` style, so the white default field with near-white text is unreadable (the account-settings page has the same problem) - this page styles its own fields.
