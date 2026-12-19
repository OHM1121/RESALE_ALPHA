# Strategy effectiveness review of every running strategy, 2026-12-19 (owner request, R21 / R26 / R33)

Owner: "check the ledgers, find in detail what is wrong with every strategy, what to change, and the backtest result after the change; do not judge a strategy by its current result."
Live ledger: `ledger_summary.json` 2026-12-19 20:06 KST, EXE 0.3.37 (PAPER). Scripts: `tools/artitrade/analysis/rev1219_*.py` (data paths are arguments; candles fetched from the public Upbit / Bybit API, stock bars read from the app's own stores, nothing committed).

## Live ledgers (2026-12-19 20:06)
| strategy | closed | realised | open P/L | note |
|---|---|---|---|---|
| 스와핑 | 24 | +18,802 won | -216,170 won | 3 open shorts (MMT +46 % against the short) |
| 마켓패닉 | 11 | +42,899 won | -18,427 won | 3 panic entries, the rest 채움 |
| 코인 MA | 38 | +66,091 won | 0 | 12-04 .. 12-16 |
| 수급매매 | 1 | +9,105 won | +10,203 won | |
| 종가베팅 | 2 | +13,220 won | 0 | |
| 주식 MA | 1 | +592 won | +1,022 won | 20 shares |
| 마켓트렌드 (stock) | 11 | +82,545 won | -6,070 won | left alone (owner) |

## 1. 스와핑 - program engine replay (`rev1219_swap_replay.py`, swap_engine_v133.scan day by day)
* Today's top-60 Upbit KRW coins + their Bybit perpetuals, 2025-01-01 .. 2026-12-18, funding 0, caps on: realised +12,099,759 won (compounding, seed 2,000,000 won), 222 trades, 5 of 23 losing months, open at the end -1,488,399 won.
* Fixed 400,000 won per trade: short +1,711,145 won (94, halves +692,090 / +1,019,055, worst -48.9 %), long +147,489 won (38, halves -15,501 / +162,990), 후보6 +2,617,008 won (90, halves +1,676,571 / +940,436).
* Short stop overlay 15 / 20 / 25 / 30 / 40 %: net -650,895 / -771,141 / -626,032 / -689,016 / -837,961 won (loss avoided < profit given up) -> NOT adopted (R26). The no-stop short of 후보1 stays (CONFIRMS C1-family evidence: stops cut the squeezes that later revert).
* Listing age at entry (< 180 / 180-365 / >= 365 days): no consistent sign (short 180-365 d -269,000 won on n 11 only) -> no filter.
* Live vs replay: the live 후보6 losses of 12-13 (KITE, MNT, ZETA, all TIME exits, -105,486 won) are not in the replay because the live universe (daily top 60 by turnover) differs from today's top 60; the replay's December is positive. Result: 개선 사항 없음; the live loss is inside the replay's normal swings.
* Limits: survivorship (today's coins), funding 0, daily candles.

## 2. 마켓패닉
* 3 panic entries since the build (FF +19,838 won, ZETA / KITE open), 10 채움 trades +22,067 won. Too few to test anything new; the research record (CANDIDATES.md, 2026 +629,304 won) cannot be confirmed or contradicted yet (UNTESTED).

## 3. 코인 MA 30m (`rev1219_ma30_bt.py`, entry / exit copied from capbt30.py)
* 59 coins (today's top 60), 2024-12-15 .. 2026-12-19, 200,000 won per trade: 6,417 trades, win 54 %, mean -0.57 % per trade, total -7,276,874 won (halves -3,989,565 / -3,287,309), 21 of 25 months negative.
* Time exits 18 / 24 / 48 h: -7,347,533 / -7,252,281 / -6,734,867 won: still negative every way.
* The live window 12-04 .. 12-16 in the backtest: +26,224 won (206 trades) - the live +66,091 won fell in one of the few good stretches.
* Live losses: all six positions held >= 48 h -60,148 won (= C84, CONFIRMED_AGAIN on the same positions, 2 new trades only).
* Result: CONFIRMS C71 / C76 / C77: the entry itself has no edge; no exit change makes it positive. 개선 사항 없음.

## 4. 수급매매 (`rev1219_gmo_bt.py`, projectgmo/selector.py + engine.py exits, daily bars)
* gmo_flow (853 codes, 2025-03-31 ..) x ARTITRADE_D day bars (774 codes, 2026-02-11 ..): 363 signals 2026-05-27 .. 2026-12-07, mean +1.02 %, median +2.19 %, but the program account (4 slots, 500,000 won each, one per code) -605,441 won (59 trades, worst -37.3 %).
* Cause: signals on days with >= 5 signals (market-wide sell-offs absorbed by foreigners and institutions) mean +2.64 % (233); days with < 5 signals mean -1.88 % (130). Lone signals fill the 4 slots and, with no stop and a 16-session hold, keep them busy on the cluster days.
* Rule tested: buy only when the D-day has >= 5 signals (known at the D close, no look-ahead): 30 trades, win 77 %, +450,099 won (change +1,055,539 won), halves +302,707 / +147,392 won, 1 of 4 months negative, worst -16.5 %, 12 entry days, without the best day +229,150 won. R26 on the current account: profit given up 434,339 won, loss avoided 1,255,690 won.
* Not better: stops -5 / -8 / -10 % (-626,511 / -441,158 / -459,166 won), stage-0 time stops 3 / 5 / 8 days, score-first order.
* Limits: found and tested on the same 6 months (hindsight), 12 entry days, daily-bar approximation of the D+1 entry and the staged exits, the program's D-close universe filter not applied. NEW.

## 5. 종가베팅 (`rev1219_close_bt.py`)
* Daily-candle core of the rule (lower wick >= 0.35, close position >= 0.65, low <= 20-day average -0.5 %, rebound >= 2 %, green), research_bars day (124 codes, 2024-06 .. 2026-12): 2,798 signals; all 18 exit variants (target 1.2 / 2 / 3 %, stop 2 / 3 % / none, 2 / 3 sessions) negative, mean -0.26 .. -0.46 % per trade. The 3-minute / order-book parts of the rule cannot be replayed -> any edge must come from them (UNTESTED).
* Data defects found: research_followups 1D / 3D / 15D have 0 DONE rows (last DONE observation 11-30); research_scan_skips holds 2,222 STALE_TRADE_PRE_SCAN / NO_LIVE_TRADE skips against 312 evaluated candidates (feed freshness, FEED_PIPELINE_SATURATION family).

## 6. 주식 MA 5m (`rev1219_stockma_bt.py`)
* Core rule (coin MA entry, first +2 %, staged exit, next-session close) on all_venue_bars 5m (726 codes, 2026-05-28 .. 2026-12-18): 18,870 trades, mean -0.567 % (median +0.799 %), halves negative; first +3 %: -0.605 %. 개선 사항 없음 (the live rule has more filters than the core).
