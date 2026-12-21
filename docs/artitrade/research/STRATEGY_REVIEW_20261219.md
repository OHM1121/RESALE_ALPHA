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

## 7. Why the GEM / AG swapping study (2026-12-17, 1h) differs from ours, and a point-in-time re-run (`rev1219_swap_pit.py`)
* Re-run: the program engine with a POINT-IN-TIME universe (each day the top 60 Upbit KRW coins by the previous day's trade value, as swap_v133.gather does live; 307 current markets), Bybit daily perpetual bars, REAL Bybit funding history (243 symbols), 2025-01-01 .. 2026-12-18.
  * Fixed 400,000 won per trade: +6,177,639 won, 449 trades (short 269 / win 72 % / +4,483,102 won, long 73 / +413,241 won, 후보6 107 / +1,281,296 won), 4 of 24 months negative (2025-09, 2026-03 -657,876, 2026-04, 2026-08), halves +3,058,749 / +3,118,890 won, best two months 23.1 % of the total, max fall 16.4 % on a 2,000,000 won base; 2025 +2,361,726 / 2026 +3,815,913 won.
  * Compounding account (engine sizing, seed 2,000,000 won): realised +25,528,059 won, open at the end -3,769,937 won (BIRB / CFX / EGLD / MMT shorts - the same coins the live account held).
  * Real funding vs funding 0: -1,477,226 won on the fixed basis (shorts on overheated coins pay funding).
  * The SAME engine on AG's 10 coins (BTC ETH SOL XRP ADA DOGE NEAR ONDO ALGO): 45 trades, compounding +2,036,532 won vs AG's +2,175,725 won: the universe explains the gap (AG's 14 shorts in 24.5 months vs 269 here).
  * Trade-by-trade check against the live December ledger: FF, ZETA, PIEVERSE, TRUST, IOTX, MON, DATA, KITE, KAIA have the same result; the gaps are the start date (live from 12-07), slots / expired limits (PONS +27.5 %, CKB +25.1 %, O +14.0 % not taken live) and three manual sales (CAP, BIRB, CFX).
* GEM / AG limits: 10 large coins (the signals live in small overheated coins), funding 0 outside the last ~90-100 days, OKX as the Bybit proxy, 마켓패닉 verdict (-3 % stop) drawn from 8 panic + 4 REL trades.
* Our earlier limits: fixed research coin list / today's top 60 (look-ahead in the coin choice), Binance or zero funding, compounding headline numbers.
* Limits that remain: coins delisted before today are missing (Upbit / Bybit list only current markets), daily candles, fills judged by the 0.4 % trade-through rule.

## 8. GEM news directives 12-15 .. 12-18 (`rev1219_news_sim.py`, 5-minute KRX bars; 제너셈 from public minute closes)
* As written all 5 TRADE directives are INVALID in the program (limit_price 0 -> 'orders[0].limit_price: below 1'): 0 trades.
* With limit = previous close x 1.07 (the gap ceiling): 한화시스템 -8,781 won (stop), HD건설기계 +21,472 won (take profit + trailing), 제너셈 about -16,596 won (stop, 12-17 had already traded up to +22.8 % intraday), 삼성물산 -680 won (open, weekly hold to 12-25); 12-21 유진로봇 not yet traded. Sum -4,585 won on 4 directives (n tiny).

## 9. Re-run with the CURRENT program rules, only the running frames, seed 2,000,000 won compounding, fees and slippage (owner 2026-12-19)
Running scopes (strategy_pause_v0730.json): coin 스와핑, 마켓패닉, MA 30m + day; stock MA 30m, 수급매매, 종가베팅 (기준봉 retired, 마켓트렌드 left alone).
* Price source fix: the program's daily candles (Kiwoom) and Naver's are the INTEGRATED price whose close is the NXT 20:00 last (HD건설기계 2026-12-07: 82,900 won), while the
  rules use the KRX 15:30 close (82,000 won). The stock tests below use KRX-session daily prices (public Yahoo .KS/.KQ, close = KRX close) and the program's 5-minute bars.
* Minute data: the program keeps broad 5-minute / 30-minute stock bars only from 2026-10 (1-minute bars are sparse); intraday-exact stock results cover 2026-10-01 .. 12-18.
  Daily runs over 2025-2026 are shown with BOTH intrabar orders (low first / high first) because daily candles cannot order a target and a floor in the same day.
* 수급매매 (`rev1219_gmo_sim.py`, selector + scoring imported unchanged, EWY condition, 60/25/15 ladder, resting first TP, staged exits, D+16, no stop; top 400 by KRX value):
  5-minute 2026-10..12: 10 trades, 4 wins, -255,450 won (open +18,201); losses come from D+16 exits (-28.0 %, -24.6 %, -20.1 %, -13.8 %, -11.0 %).
  Daily 2025-05..2026-12: -587,544 .. +492,824 won depending on the intrabar order (99-101 trades): undecidable with daily data, worst trade -28.7 %.
* 종가베팅 (`rev1219_close_sim.py`, at_close_engine.evaluate CLOSE + POLICY; top 80 by value, market value >= 1조; book checks not replayable):
  5-minute 2026-10..12: 68 trades, 43 % win, -308,033 won (33 stops); the live 12-16 KB금융 / 신한지주 trades are reproduced exactly (+0.97 % / +1.50 %).
  Daily 2025-03..2026-12: -1,004,415 .. -1,568,770 won, 16-19 of 22 months negative. Gain capped at +0.97 % net, stops lose 2.2-5.5 % (gaps).
* 코인 MA (`rev1219_coinma_sim.py`): 30m with the 1.5.8 BTC gate +242,708 won (457 trades, 59 % win, 3 of 10 active months negative; 2025 +33,043 / 2026 +209,665 won;
  the gate thresholds were fitted on this same history on 2026-12-12, so this is in-sample); day frame -871,789 won (180 trades, 13 of 22 months negative, 41 x -15 % stops).
* 주식 MA 30m (`rev1219_stockma_sim.py`, 2026-10..12): 327 trades, 62 % win, -43,941 won (open +22,629): about break-even.
* 마켓패닉 (`rev1219_panic_sim.py`, market_panic_engine_v159.scan unchanged, 패닉 + REL): +840,298 won (open -44,443), 95 trades, 7 of 17 active months negative,
  max fall 15.5 %; 패닉 77 trades +845,547 won, REL 18 trades -5,249 won. AG's -3 % / -5 % stop: +640,629 / +345,561 won (worse). REL off: +1,090,708 won but
  2025 +608,049 / 2026 -357,639 won vs the base (not stable). FILL and the trend sleeve need 5-minute history: not replayed.
* 스와핑 compounding (section 7): +25,528,059 won realised, open -3,769,937 won.

## 10. 수급매매 / 종가베팅 executed history and the "80 %" figure (owner correction 2026-12-19)
* Executed history on this PC: the owner reset of 2026-12-04 23:14 (PAPER_LEDGER_RESET_V116 / A_LEDGER_RESET_EXCEPT_GMO_V114) removed 수급매매 3 positions
  (LS네트웍스 000680 11-19, 하림지주 003380 11-23 with a +5 % partial sale 11-25, 피제이전자 006140 12-03; 15 buy fills, 7 orders) and 종가베팅 2 positions / 4 fills.
  With 267270 (12-08) and the 2 closing bets of 12-16 that is 4 + 4 trades on the PC; earlier phone (APK) ledgers are not on this PC.
* The signal itself (KRX prices, 2025-05 .. 2026-12, 352 signals): +5 % touched within 15 sessions of the D+1 open 80 % (+4 %: 84 %), D+16 open vs D+1 open mean +4.66 %,
  24 % below -10 % at D+16. This is the target-touch rate (selector.historic_target_touched), not an account result.
* Account with simpler exits that daily candles can order (`rev1219_gmo_exit_variants.py`, same signals, ladder, 3 slots, compounding): hold to D+16 +493,874 won (60 trades, 45 % win);
  sell all at +4 % else D+16 +492,712 won (105 trades, 75 % win, 2025 +173,326 / 2026 +319,386, 2026-10..12 -201,875); +5 % +492,457 won; +7 % +268,626 won; worst trade -28.7 % (no stop).
  The current staged exit lies between -587,544 and +492,824 won on daily candles (section 9), so none of these is shown to be better; the loss in 2026-10..12 is in the signals, not the exit.

## 11. GEM news directives of 2026-11 (v3 file, 21 sessions, 6 buy orders) on the program's news bridge rules (`rev1219_news11_sim.py`)
Rules: buy 09:10 .. valid_until only when stop < price <= limit and price <= previous KRX close + 7 % (live quote's previous close); 50 % at entry x (1 + take_profit_pct)
(target_price is NOT used by the program), 3 % trailing, stop_loss_price, time stop next calendar day 15:15. 5-minute bars exist only for 케이씨텍 / 금양그린파워; the others use
KRX daily prices (Yahoo), intraday order shown both ways. Budget 400,000 won each, fee 0.015 %, tax 0.2 %.
* 브리지텍 11-09: opened 2,075 (below the stop 2,130), bought 187 x 2,135 when it rose over the stop, closed 2,130 = stop: -1,851 won.
* 아이크래프트 11-17: opened +19.9 % (6,510), fell to 5,500; bought 70 x 5,700 on the way down, low 5,500 under the stop 5,520: -13,491 won
  (+39,661 won only if it re-rallied to +9.6 % between the buy and the low).
* 케이씨텍 11-17 (5-minute): 5 x 73,300, 11-18 09:00 gap to 80,700: 50 % sale and trailing exit both at 80,700: +36,077 won.
* 금양그린파워 11-23: GEM's previous close 9,260 won is wrong, the KRX close of 11-20 is 7,400 won; the stock opened +17.0 % and closed at the +30 % limit:
  the +7 % chase ban blocks every buy (with GEM's wrong close it would have bought 9,430 and stopped out -5,940 won).
* 큐라티스 11-23: opened 3,940, high 4,000, never above the stop 4,100: not bought.
* 넥사다이내믹스 11-27: bought 82 x 4,850 at the open (+4.9 %), high 5,010, low 4,010: stop 4,795 = -5,415 won.
* Total: +15,320 won on 4 buys (1 win), or +68,472 won in the 아이크래프트 re-rally case. GEM's previous close differs from KRX in 3 of 6 orders
  (브리지텍 2,140 vs 2,105, 금양 9,260 vs 7,400, 넥사 4,710 vs 4,625); stops set 0.5-3 % under the limit sit inside the normal opening swing (4 of 5 buys hit the stop the same day).

## 12. 수급매매 condition search, seed 3,000,000 won compounding, goal 100,000 won every month from 2025-05 (owner 2026-12-19; `rev1219_gmo_search*.py`)
Pool 55,707 (code, D) with individual net selling, a down close and >= 5 earlier sell days; 3,240 selections x 120 exits x 3 / 5 slots. Exits that daily KRX candles CAN
order: buy D+1 open (or a limit at the D close), sell everything at +T % (resting), else the D+N open; a stop, when used, is checked before the target (cautious).
Chosen on 2025-05..2025-12, checked on 2026-01..2026-12-18.
* Train winners overfit: the train #1 (8 / 8 months >= 100,000 won, +2,784,577 won) lost -1,375,572 won in 2026. Stops made 2026 worse in every family.
* The family that held: individual sell multiple >= 3.0, foreign + institution together net buying (not both), D-day drop >= 1-2 %, KRX value rank <= 400,
  >= 3 such signals on the same D (market-wide selling absorbed), 3 slots, buy D+1 open, sell all at +4-5 %, else D+10 / D+16 open, no stop:
  2026 (unseen) +604,095 .. +1,279,696 won in all 6 variants; current-rule-like selection on the same exits: 2026 -575,193 .. -991,853 won.
* Best (drop >= 2 %, +5 %, 16 sessions): 2025-05..2026-12 +4,216,245 won (95 trades, signal win 90 %), months >= 100,000 won 16 / 20, negative 2
  (2026-06 -858,000, 2026-12 -103,000), no signal in 2026-02 and 2026-09, worst trade -40.5 %. +4 % version: +3,851,271 won, win 93 %, same months.
* Current-like rule (multiple 2.5, both buyers, 20-day veto, limit at the close, +4 %, D+16): -677,316 won, 8 / 20 months >= 100,000, 8 negative.
* Limits: daily candles; codes = today's flow table (delisted codes missing); 20 months; the monthly 100,000 won goal is not met in every month.

## 13. November news orders with CC buy prices (GEM's own +3 % / +5 % uplift on the REAL KRX previous close, stop at GEM's distance, GEM's take_profit_pct) (`rev1219_news11_cc.py`)
* Prices: 브리지텍 2,160 / stop 2,095, 금양그린파워 7,760 / 7,530, 넥사다이내믹스 4,855 / 4,710; the other three unchanged (GEM's close was right).
* With the stop: 브리지텍 -1,866, 아이크래프트 -13,491 (+39,661 only in the re-rally case), 케이씨텍 +36,077, 금양 not filled (opened +17.0 %), 큐라티스 not filled
  (never above its stop), 넥사 -12,370: total +8,350 won.
* Same prices without a stop (target 50 % / trailing / next-day time stop only): +6,747, +37,402, +36,077, -16,033 (큐라티스 bought at the open 3,940), -29,553: total +34,640 won.
* Only 2 of 6 orders reached GEM's target (아이크래프트 on 11-18, 케이씨텍 on 11-18); 4 of 5 stops were hit within the opening swing.

## 14. Overfitting check of the section 12 pick (`rev1219_gmo_overfit.py`)
* Null models (200 draws each): same signal dates with random stocks of the pool (rank <= 400, down day, individual selling) median +483,400 won (90th pct +1,879,310,
  max +3,542,065); same months, random dates median +247,454; the pick (+4,216,245) beats all 400 draws. The whole pool without flow filters: -162,443 won.
* Ablation (full / 2026): without multiple >= 3: -388,701 / -897,430; without >= 3 same-day signals: +532,202 / -110,842; without the D drop >= 2 %: +683,685 / +366,467;
  without rank <= 400: +1,399,133 / +415,467; without the absorption term: unchanged (not needed).
* Neighbourhood (multiple 2.5-4, drop 1-3 %, same-day 2-5, rank 300-600; 192 cells): 178 positive, median +1,200,341, 10th pct +214,082, min -1,002,698.
  The pick sits at the top: part of +4.2M is selection luck; the median +1.2M (20 months) is the honest expectation.
* Exits +3..+7 % x D+5..D+20: all 20 positive (+796,036 .. +4,216,245); +3..+6 % with 10-20 sessions are flat (+2.4M .. +4.2M).
* Quarters: +685,282 / +795,692 / +748,245 / +597,779 / -435,609 (2026 Q2) / +891,959 / +932,897 won.
* Verdict: not a pure fit - the effect (individuals dumping >= 3x on a market-wide selling day, foreign + institution taking it, quick +4-5 % exit) survives random-stock
  nulls, ablation, the neighbourhood and every quarter but one; the size is uncertain (expect about the neighbourhood median, not the pick).

## 15. GEM November directives v4 (corrected closes) and the owner's break-even rule (`rev1219_news11_v4*.py`)
* v4 closes still differ from the KRX 15:30 close in 5 of 6 (GEM says it used the 15:20 price, before the closing auction): 브리지텍 2,120 vs 2,105, 아이크래프트 5,470 vs 5,430,
  케이씨텍 71,600 vs 71,200, 금양 7,460 vs 7,400, 큐라티스 3,995 vs 4,030; 넥사 4,625 right. Entry-day prices before the buy are no longer used (fix of section 11's high-first case).
* v4 as written: 브리지텍 -1,862, 아이크래프트 -13,304, 케이씨텍 +36,077 (5 x 73,300, 11-18 gap to 80,700), 금양 not filled (opened +17.0 %), 큐라티스 not filled, 넥사 -12,779: +8,132 won.
* Break-even rule (after being above the buy price, a fall back to it sells all): armed at any rise: -27,846 .. -15,981 won; armed at +0.5 / +1 %: same; +2 %: -28,789 .. -15,981;
  +3 %: -29,787 .. -16,979; +5 %: +8,132 (never triggers). It sells 케이씨텍 at 73,300 at 09:25 of the buy day (profit given up 36,920 won) and saves at most 11,864 won on 넥사:
  net down by 24,000-36,000 won -> not applied (R26).

## 16. 수급A slots and 수급B (owner 2026-12-19; `rev1219_gmo_b*.py`, `rev1219_gmo_monthly.py`)
* 수급A = section 12 pick. Slots: 2 +2,449,837 / 3 +4,216,245 / 4 +3,504,784 / 5 +3,090,902 won -> 3 stays. Monthly: 95 trades, 92 % win, mean +2.86 %, 16 / 20 months >= 100,000 won,
  2026-06 -858,168 and 2026-12 -103,489 won, worst trade -40.5 %.
* 수급B search: 25,200 selections (multiple, D-drop band, same-day count, rank, volume ratio, 20-day change) and then entry (open / opening limit +0 / +2 %), target 3-8 %,
  stop 0 / 10 / 15 %, hold 5-20, slots 2-5, same-day priority (multiple / drop / volume ratio / liquidity); ranked by the WEAKER of 2025 and 2026.
* 수급B = 수급A selection, opening-auction market buy, all at +8 % (resting), stop -15 % (checked first), else D+10 open, 2 slots, same-day priority = highest D volume / 20-day mean:
  +7,072,481 won (2025 +3,320,038 / 2026 +3,752,443), 68 trades, 82 % win, mean +3.82 %, 13 / 20 months >= 100,000 won, 2 negative (2026-05 -608,456, 2026-10 -431,572),
  worst trade -17.9 %.
* Checks: exit neighbourhood (target 6-10, stop 0-20, hold 8-16, 2-3 slots) 160 / 160 positive, median +3,906,247; selection neighbourhood 179 / 192 positive, median +1,999,336;
  random stocks on the same dates median +537,626, max +5,413,825 (B beats all 200). Weak spot: the volume-ratio priority (multiple-priority +2,529,340, liquidity +4,036,572);
  3 slots +4,352,296. Honest expectation ~ the neighbourhood medians (+2.0 .. +3.9 million won over 20 months), not +7.07 million. 2 slots = half the equity per stock.

## 17. RETRACTION of sections 12-16: the 수급 search used hindsight (2026-12-20; `rev1220_gmo_*.py`)
* The program's `gmo_flow` table holds only codes that appeared in the rankings since collection began (2026-11-18, about 400 rows backfilled). Candidates AND the value rank
  (<= 400) were computed inside those 853 codes, i.e. with knowledge of which stocks later became active.
* Re-run on every listed common share (2,666; flows for 1,547 more codes from Naver; individual net equals Kiwoom, signal signs agree 97.9 %), rank over the whole market,
  whole shares, open trades marked at the last close: 수급A +4,216,245 -> -1,103,840 won; 수급B +7,072,481 -> -305,017 won.
* Walk-forward (13,680 configurations chosen on 2025 only): best 2025 config -> 2026 -1,542,269 won; top 100 median -260,271 won; all median -890,509 won; 7.7 % positive in both years.
* Verdict: no 수급 rule is supported. Neither 수급A nor 수급B goes into the program. Still missing from the data: delisted stocks.
* Future backtests of this strategy must use the point-in-time universe.
