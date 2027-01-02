# ARTITRADE version behavior history: what broke, what is normal

Purpose (owner 2026-11-28): "각 버전별로 어떤 오류가 발생했고 어떤 건 정상작동인지 깃허브에서 이력관리를 하고, 업데이트할 때 참고해서 작업". This file is **for the agent that updates the app**, not a report for the owner.
It is read BEFORE every change (together with `AGENTS.md`, `USER_STANDING_RULES.md`, `DEPENDENCY_MAP.md`, `version_issues.json`) and extended AFTER every device export is analysed and after every delivery (rule R17).
Public repository: only aggregated counts and market symbols, never ledgers, balances, account data or raw device logs.

## 1. How to use it (R17)
1. Before touching a module: find it in section 4 and read what already went wrong there and what looks like an error but is normal.
2. Before calling a reason code a defect: look it up in section 3 (NORMAL). A reason is a defect only when it contradicts the owner's workbook / `USER_ACTIVE_POLICY.md` or blocks a qualified signal.
3. After every export analysis add a row to section 2 (what was measured on the device, with the version that was running) and, when a new normal behaviour or a new defect pattern is found, to section 3 / 5.
4. After every delivery fill the "device" column when the owner's next export confirms or contradicts the fix (never claim a device result from CI).
5. Section 6 holds the device baseline numbers; compare the next export with them and write the result into section 2.

## 2. Device measurements by version (what the exports showed)
| Version running | Export | Measured on the device | Meaning |
|---|---|---|---|
| 0.3.6 - 0.6.7 (before the 0.6.8 install, up to 2026-11-28 ~16:00) | coin export 2026-11-28 22:06 | Held coin exits blocked by a stale book: `MA_V014_HELD_EXIT_BLOCK` 14,797 rows in two days, about 400 an hour (`BOOK_STALE` 13,454). Coin MA final stage blocked by stale / missing tick or book in 77-83 % of its decisions every day (11-24 .. 11-28 15:59). 11-27 07:14 -> 11-28 00:19: no coin MA buy (17 h). | The fixed 3 s / 10 s freshness tests, not the market, hid most coin MA / exit decisions. |
| 0.6.8 (from ~2026-11-28 16:00) | same export | `BOOK_STALE` exit blocks fell to about 1 an hour; coin MA stale share 82 % -> 24 %; coin MA entries 0.3 -> 1.2 an hour (7 entries 16:44-21:29). | Fix of #187 works on the device. |
| 0.6.8 (same period) | same export | Coin book path: `UPBIT_WS_BOOK_BACKLOG` 4,088 rows, a book waits 3-4 s, `proc_avg_ms` 140, `proc_max_ms` 10,994; profile of 25 books: partial-entry top-up 6.7 s, NL1118 coin exits 3.1 s, vendor `process_book` 2.7 s, MA 0.9 s. | Three overlay layers took a SQLite write lock for every book of every market (fixed in 0.6.9, #188). |
| 0.6.9 (from ~2026-11-28 23:00) | coin export 2026-11-29 15:57 | Coin quote feed gaps (> 15 min without a Top35 snapshot) 11-21 .. 11-29: 21; 20 of them start with `UPBIT_WS_BOOK_BACKLOG` (book waits 4 .. 580 s) and a websocket `keepalive ping timeout` (148 of 306 reconnects), then `gaierror: No address associated with hostname` (89) or `_ssl handshake timed out` (45); REST `universe` / `ticker` / `orderbook` fail at the same moments (`ConnectionError` / `ReadTimeout`, 562 rows on 11-29). 11-29: 00:16 -> 03:14 (178 min), 09:33 -> 09:56 (23 min), and a degraded path at the export time (15:43 .. 15:57 handshake / read timeouts). Book worker after 0.6.9: `proc_avg_ms` 61-68 (was 140), about 6.7 books / s dispatched against 142 / s received, wait 3-11 s, `queue_full=940`, single frames up to 111 s on 11-28 22:59. Android reported `net=vpn validated=1` at the last change (11-28 13:35). | 0.6.9 halved the per-book cost (#188) but the outage gaps remain: the dominant trigger is the phone's path to api.upbit.com (DNS / TLS / read timeouts, REST and WS together), not a missing rule. Whether the VPN is the cause is UNVERIFIED. |
| 0.3.x - 0.6.7 (stock days 11-23 .. 11-27) | stock export 2026-11-29 16:18 | Kiwoom feed: 210 `MARKET_STREAM_DISCONNECTED` (130 ConnectionClosedError, 40 ConnectionError, 12 gaierror, 16 RuntimeError), 147 disconnect episodes, 537 min in total, 33 episodes > 5 min (longest 33 min 11-25 11:06), clustered 09:00-12:00 and 14:00-15:00. 903 `UNHANDLED_EXCEPTION`, 897 of them `NameResolutionError / Errno 7` for `api.kiwoom.com` (frame repair REST). 116 `ANDROID_KIWOOM_FEED_FATAL` (feed engine restart): 66 ReadTimeout, 43 DNS on `rkinfo`, 7 DNS on `oauth2/token`. Episodes of 11-24 09:37, 11-26 09:41, 11-27 09:36 coincide with the coin gaps at 09:33-09:56. | Same phone-wide path / VPN-resolver failure as the coin feed (host `api.kiwoom.com` instead of `api.upbit.com`); the app amplifies it by restarting the feed engine on REST errors. Weekend 11-28/29: no market, no data. The 0.7.0 DNS protection covers Upbit only. |
| 0.6.9 -> 0.7.0 (coin export 2026-11-29 16:34) | coin reference-bar funnel 11-21 .. 11-29 | 97 %+ of scans `REJECT / VOLUME`; 11-28: 42 queued, 2 bought, 10 expired, 20 replaced (newer record-volume bar invalidates the waiting order); `QUALIFIED_NOT_QUEUED` 11-27 about 196, 11-28 84 (day-frame repeats and one-open-position-per-coin; the reason split per row is INFERRED, only 15 `COIN_QUEUE_REJECT` rows exist); 11 waiting orders at the export, 4 day-frame orders since 11-27/28; no scan can complete after 14:22 (feed dead, #191). | Few new reference buys are the rule (volume record) plus limit orders that are not touched, and from 14:22 the dead feed; no code defect found. |
| 0.6.9 -> 0.7.5 (coin exports 2026-11-29 16:34 / 16:56 / 17:22) | coin feed outage 14:22 -> | TCP connects to 13+ addresses of api.upbit.com, TLS never answers for the Python and the Java client; a browser test passed; address rotation (0.7.4) no effect. LATER (owner): the cause was his Wi-Fi quality. | A bad Wi-Fi can pass small requests (browser test) and still stall TLS handshakes / big transfers; it is NOT proof of an app-side client fault. 0.7.4 rotation and 0.7.5 WebView transport were built on that wrong inference (unneeded, harmless while the feed is healthy). 0.7.6 shows internet / Upbit / Kiwoom as symbols and writes LINK_DOWN cause=... to the error history so the next export names the stopping link. |
| 0.6.7 -> 0.7.x (coin export 2026-11-29 17:22) | coin MA 30m / 60m: last buy 30m 11-26 20:59, 60m 11-27 06:59 (both BEFORE the 0.6.8 freshness patch) | Replay of the MA entry rule (`prewatch_upward_alignment`) on Upbit 30m / 60m candles of the 145 coins the engine had decisions for, price = bar close: qualified new transitions 30m 11-26 91, 11-27 28, 11-28 12, 11-29 6; 60m 11-26 11, 11-27 28, 11-28 20, 11-29 2 (UPPER BOUND, the real price 10-2 s before the close can differ). The app registered 30m 2 / 0 / 1 / 1 and 60m 0 / 1 / 0 / 0. Loss split: about half the signals have NO decision row (coin not evaluated), 30-40 % `NO_TICK` (no event in the 10-2 s window), the rest history / wallet / book. Both registered orders of 11-28 / 11-29 (30m BIGTIME, BTC) EXPIRED: the next book was processed at / after the 15 s expiry (book worker lag, section 4.2). | Not caused by the 0.6.8 patch (the gap starts before it). Cause: the market (signals fell from 91 on the 11-26 crash day to 6-12 a day) AND a coverage gap: the MA entry is evaluated only for coins with a ticker event in the 10-2 s window and a new order waits for the next processed book (open item in 4.3: clock-driven evaluation). Fix proposal recorded in the Issue. |
| 0.3.6 - 0.6.8 | same export | Coin MarketTrend: no buy since 11-26 09:00. Replay of the 11.20 rule on Upbit candles: at least 4 qualified signals in 2 days (DOS 60m 11-27 11:00, ETH 30m 11-28 10:30, USD1 30m 19:00 / 60m 21:00), none bought. | See section 4.4 and #188 (fixed in 0.6.9). |
| 0.6.0 - 0.6.7 | stock export 2026-11-27 15:09 | Combined (KRX+NXT) candles: only 11 of 511 managed stocks (2 %) - taken BEFORE the first quiet window with the fill code. | Not a regression: the report was a once-per-day snapshot (fixed 0.6.7). |

## 3. NORMAL behaviour (do not "fix")
| Observation | Why it is normal | Since |
|---|---|---|
| `MA_PREWATCH_*` reasons (`NO_VERIFIED_TICK`, `SMA_HISTORY_REQUIRED`, `SHORT4_NOT_BELOW_120`, ...) | Observation-only window 30..10 s before a candle close; never an order. | 0.0.5 |
| `UP_RULE_*` reasons (`SHORT4_NOT_BELOW_120`, `NO_SIMULTANEOUS_SHORT4_UP_120_DOWN`, `UPWARD_ALIGNMENT_ALREADY_EXISTED`) | The MA rule was evaluated and is not met = market condition. | 0.6.7 policy |
| `UP_RULE_SMA_HISTORY_REQUIRED` for thinly traded coins (about 176 coin-frame pairs in 6 hours) | A coin needs 121 closed candles without gaps; Upbit omits candles of minutes without trades; no candle is invented. | 0.6.7 policy |
| `MA_REGIME_NO_NEW_BUY_V0290` / `SYMBOL_REGIME_SCORE_NO_NEW_BUY_V0290` (21 rows in two days) | Owner workbook sheet 11.22: DOWN regime and score >= +5, SIDEWAYS and score >= +10 -> no NEW buy. | 0.2.9 |
| `COIN_LISTED_UNDER_3_MONTHS_V0430` | Owner pink text 2026-11-27: coin listed under 3 months is not bought by MA. | 0.4.3 |
| Coin / stock score >= +40 blocks coin buys | Owner pink text 2026-11-27 (0.4.3). Coin score >= +40 was only 0-10 % of the time in 11-20 .. 11-28, so it is not the reason for missing buys. | 0.4.3 |
| `ALREADY_OWNED_OR_PENDING` for a coin another strategy holds (e.g. MA holds ETH) | One position per coin across strategies (0.0.15 global position id). | 0.0.15 |
| `RSI30_OBSERVED_NOT_AN_ORDER` | A watch was armed (RSI20 <= 30); the order needs the first completed bar above the Bollinger middle later. | 0.1.8 |
| Coin MarketTrend buys 0 for 1-2 days | Happened already in the first week: 11-22 07:01 -> 11-24 01:05 (42 h) without a buy. It depends on the market (crash days arm many watches: 11-21 492 observations -> 13 buys). | 0.2.x |
| `OPERATIONAL_WATCH_HISTORY_MISSING` in the first seconds after a candle boundary (coin, ~2,000 rows a day) | The just-closed candle arrived 42-64 s late (median) every day from 11-21 on. Latent defect fixed in 0.6.9 (held / armed pairs fetched first); expect it to drop sharply after 0.6.9. | 0.2.x |
| `NETWORK_COOLDOWN`, `ConnectionError`, `NameResolutionError`, `UPBIT_WS_RECONNECT` bursts (e.g. 11:09-11:16 on 11-28) | Phone network / DNS; the app retries. | always |
| `mserver_monitor` `ConnectException 127.0.0.1:8765` (1,137 rows since 11-23) | The optional MSERVER app is not installed; probing already backs off (2.5 s .. 30 s). | 0.3.x |
| KRX 15:20-15:30: no price movement, no trade, feed looks silent; 15:30-16:00 nothing | Closing single-price auction and the gap before the after-hours session. Never a missing candle (0.6.7). | 0.6.5 / 0.6.7 |
| NXT / after-hours reference signals rare for 5m / 60m | The volume must beat the unified regular + after-hours series (strict rule, 0.6.6). | 0.6.6 |
| `UPBIT_PUBLIC_API`, `UPBIT_CANDLE_PARTIAL`, `UPBIT_SHADOW_1M_UNAVAILABLE` warnings | Consequences of the network outages above. | always |
| 43 AT pending on negative stock score | Positive-score policy of the reference bar. | 0.0.9 |
| Manual sales keep the 3 s rule | The price on the screen is the price sold (0.6.8 left them out on purpose). | 0.6.8 |

## 4. Per-module memory (read before editing the module)
### 4.1 Freshness rules (stock and coin)
* 0.6.8 replaced ~70 fixed "3 s book / print" and "10 s coin print" tests with `fresh_rule_v0680` (alive line: book <= 2 min, print <= 115 s; dead line: 3 s). The sweep MISSED `market_trend_1118_runtime._entry_window` (form `>(10 if market=="coin" else 3)`), found by the device data and fixed in 0.6.9.
* The overlay scan in `test_v0680_one_freshness_rule.py` must be extended whenever a new spelling of a fixed age test is found (it now also catches `>(10 if market ... else 3)`).
* New freshness tests must use `fresh_rule_v0680`; never add a new numeric 3 / 10 s comparison.
### 4.2 Coin order books (`d_upbit`, `coin_partial_entry_v094`, `reference_1118_runtime`, `ma_v067_coin_runtime`)
* Every layer that wraps `process_book` runs for every book of every market. A layer must first check whether the ledger holds a position / order in that market (`coin_book_gate_v0690.nobody_holds`) before it takes a write transaction. The vendor `CoinLedger.process_book` still takes one `BEGIN IMMEDIATE` per book (open item: measure `UPBIT_WS_BOOK_BACKLOG` after 0.6.9).
### 4.3 Coin MA (`ma_v067_coin_runtime`)
* Decisions exist only for coins that had a ticker event in the 30..2 s before a candle close (`due` in the tick worker); a coin without an event in the 10..2 s window is reported by the watchdog as `MA_10_TO_2_SECOND_DECISION_OUTCOME_NOT_RECORDED` (1,035 rows in 6 hours after 0.6.8, was `MA_NO_FRESH_OBSERVED_TICK...` before). Open item: a clock-driven poke at close - 6 s for the top-ranked coins (not built).
* `NATIVE_BOOK_PROCESSING_TIMEOUT` (259 rows) = a held-exit pass longer than 2.5 s because of slow SQLite; expect it to fall with the 0.6.9 book path change.
### 4.4 Coin MarketTrend (`market_trend_runtime_v043`, `market_trend_1118_runtime`, `new_legacy_1118/1120_policy`)
Entry rule (owner workbook 11.20): RSI20 <= 30 watch -> the FIRST completed bar after the watch that closes above its Bollinger(20, 1.5) middle -> middle slope inside (-15, +20) degrees -> fresh quote / book -> buy. Frames 30m, 60m, day (5m retired).
Version line (code that decides a coin entry; device days from the 11-28 export):
| Day | Version(s) running (approx.) | RSI<=30 watches armed | Buys | `WATCH_HISTORY_MISSING` | Candle arrival lag after a boundary (median) |
|---|---|---|---|---|---|
| 11-21 | 0.2.x | 492 | 13 | 1,951 | 53 s |
| 11-22 | 0.2.7 - 0.3.1 | 35 | 1 | 1,783 | 82 s |
| 11-23 | 0.3.2 - 0.3.6 | 36 | 0 | 2,005 | 42 s |
| 11-24 | 0.3.6 | 39 | 2 | 2,047 | 47 s |
| 11-25 | 0.3.6 | 173 | 1 | 1,964 | 50 s |
| 11-26 | 0.3.6 | 31 | 6 | 2,113 | 64 s |
| 11-27 | 0.3.7 - 0.6.7 | 24 | 0 | 2,068 | 42 s |
| 11-28 | 0.6.8 -> 0.6.9 | 140 | 0 | 2,312 | 43 s |
Findings (2026-11-28, #188): the entry code (`_entry_window`, `_prefetch`, `_confirmed_recent`) is byte-identical in the decisive parts since the first export (3ec9ca2, 11-21): the print consumed before the candle, the two fixed 10 s / 3 s tests and the 45 s refresh lap were latent from the start; 0.3.7 only added `_signal_blocked` logging (so blocked signals became visible, not new); 0.4.3 added the coin score +40 block (rarely active); 0.6.6 touched only stock paths. **No version regression was found.** The stop of buys on 11-27/28 = few qualified signals (5 in two days) of which most were thin coins (USD1, DOS) and one ETH held by MA, hitting the latent defects. Liquid coins bought normally on 11-26 (+44..65 s after the boundary).
* Open items: after 0.6.9 check `WATCH_HISTORY_MISSING` per day (expect far below ~2,000), the candle lag (expect < 10 s for held / armed pairs) and whether qualified signals now buy.
### 4.5 Stock after-hours, closing auction, combined candles
* 15:20-15:30 is never a missing candle (380 minute observation day, no repair of those minutes, 5m expected candles end at 15:15, 30m at 15:00).
* The combined (KRX+NXT) fill runs on its own thread; the readiness report repeats every 30 minutes until the fill of the day is finished. Strategies still decide on regular candles; live combined candles are not built.

## 5. Defect patterns that came back (check them on every change)
1. A fixed numeric age test copied into many modules (the 3 s rule): scan for new spellings, not only the known ones.
2. Consuming an input (print, event key, queue item) before the prerequisite for using it exists: the input is then lost for good (quiet coins, late candles).
3. A silent `continue` without a decision record: the export shows nothing and the owner sees "no buys". Every qualified-but-not-bought case must leave a reason row.
4. A database write transaction (`BEGIN IMMEDIATE`, `CREATE TABLE IF NOT EXISTS`) on a per-message path for markets without a position.
5. A once-per-day measurement taken at the start of a long job (readiness report, audit): report repeatedly until the job is final.
6. A rule applied to "all strategies" by pattern search: verify with the device export that the blocked-reason counts really fell (0.6.8 did for MA / held exits; MarketTrend was missed).
7. Test fixtures that open a position through the code path under test make caches (0.5 s open-market cache) look stale: invalidate on the event that creates the state, not only by time.
8. Offline replay of an owner rule on public candles (Upbit REST) is a valid way to tell "no signal" from "signal lost"; use it before answering "market or code?".

9. Network outages of the phone (DNS / TLS / read timeouts, REST and WS failing at the same time) look like "the app does not receive coin quotes": check the gap list of `coin_top35_snapshots` against `UPBIT_WS_RECONNECT` reasons BEFORE changing a trading rule; the app cannot fix a dead path, it can only recover fast and never trade on stale data.
10. Vendor facts for the coin feed (read from the packaged `d_upbit.py`): WS ping 20 s / timeout 30 s, reconnect backoff 2 -> 30 s, REST `get` timeout (4, 12) s with 3 tries, public-operation retry 8 .. 90 s, ticker frames older than 10 s and books older than 6 s are rejected on arrival, ONE worker thread drains both `mark` and `book` events and `process_book` takes `BEGIN IMMEDIATE` on every ledger for every book (`_observe_prebuy_path`). The vendor file is not modified (hash rule); fixes go into overlays.
- PC screens (0.3.42): a holding result is ALWAYS after costs (stock buy fee 0.015 % + sell fee 0.015 % + tax 0.2 %; coin fees as the engine booked them). Use `model.pos_pnl` / `pos_cost`; never show (mark - entry) x qty. Screen holding totals are lower than 0.3.41 by the costs - that is correct, not a loss.
- News trading v2 (0.3.43): normal states - a waiting buy shows `INDEX_NOT_READ` until both index proxy ETFs were read, `INDEX_SHOCK_BUY_HOLD` while one is at -2.0 % or worse; an open position that already took its first profit is sold when the price returns to the entry (`BREAKEVEN_AFTER_TP1`); no automatic directive read outside the nine windows.
- PC screen speed (0.3.43): all animations share one frame clock; a price tick writes into the existing holding / wallet cards; a strategy board redraws a price-only change at most every 5 s; the error mirror scans unchanged input every 10 s.
- Close-betting window (0.3.44, not built yet): the bar cache file is not written 14:50-15:21; an event `CW_WARM_UP_V0344` at 14:5x says how many stocks were read ahead; outside 14:50-15:20 the diagnostic shows about 20 requested codes and outside 08:55-15:30 `market_data_safe: false` - both are normal. A supply-demand scan leaves a `SCAN_REJECT_SUMMARY_V0344` row; a stock whose D-day flows are 0/0/0 stays INCOMPLETE for up to two more passes.
- 통합전략 (0.4.2): before the first daily scan (about 09:03 KST) the page shows "—" and "첫 일봉 점검 전" - normal. 스와핑 / 마켓패닉 / 코인 MA show "청산 전용" and never get a new buy; the three are missing in the stop-switch window - normal. Days while the program was off are caught up with sales only; a start later than 11:00 KST buys nothing at market that day. Shorts and 선물 급락 반등 are priced in USDT.

## 6. Device baseline (export 2026-11-28 22:06, app 0.6.8) - compare the next export with these
| Metric | Baseline |
|---|---|
| Coin MA final-stage decisions blocked by stale / missing tick or book | 82 % before 16:00, 24 % after the 0.6.8 install |
| `MA_V014_HELD_EXIT_BLOCK` `BOOK_STALE` | about 400 an hour before, about 1 an hour after |
| `UPBIT_WS_BOOK_BACKLOG` | 29-30 rows an hour, book wait 3.5-4.3 s, `proc_avg_ms` 140, `proc_max_ms` 10,994 |
| Coin MarketTrend `OPERATIONAL_WATCH_HISTORY_MISSING` | about 2,000 a day (862 in the 6 h after 16:00) |
| Coin MarketTrend buys | 0 since 2026-11-26 09:00 |
| Coin MA entries | 14 on 11-28 (7 after 16:00) |
| Candle arrival lag after a 30m / 60m boundary | median 42-64 s |

## 7. Register of versioned issues from 0.2.0 on (generated from `version_issues.json`; the file stays the source)
| Version | Id | Issue | Title | Status | CI | Device |
|---|---|---|---|---|---|---|
| 0.2.0 | SZ-0200-01 | #132 | Market score <= -10 halves the per-symbol buy limit for MA and MarketTrend (stock+coin) | SOURCE_FIXED | PENDING | UNVERIFIED |
| 0.2.0 | UI-0200-02 | #133 | Preload shows 0% then opens; generic buy basis; no stop-loss / first profit target on holdings | SOURCE_FIXED | PENDING | UNVERIFIED |
| 0.2.1 | UI-0210-01 | #134 | MA (and every strategy) execution history shows sells without their buy | SOURCE_FIXED | PASSED | UNVERIFIED |
| 0.2.1 | UI-0210-02 | #135 | "매수 근거" drawer closes by itself a few seconds after opening | SOURCE_FIXED | PASSED | UNVERIFIED |
| 0.2.2 | RT-0220-01 | #136 | Engine stopped at 22:49 and stayed stopped (heartbeat 7,000 s old) with the screen open; non-crash OS process exits were not logged | SOURCE_FIXED | PASSED | UNVERIFIED |
| 0.2.3 | FD-0220-02 | #137 | Coin order-book frames queued without coalescing: full queue dropped the newest frames, worker processed minutes-old books (gaps 2.5-9 min, BOOK_STALE) | SOURCE_FIXED | PASSED | UNVERIFIED |
| 0.2.4 | UI-0240-01 | #138 | Line charts coloured by sign; foldable dashboard markets and holdings strategies; confirmed vs holding profit; categorised holding card with price map | SOURCE_FIXED | PASSED | UNVERIFIED |
| 0.2.5 | UI-0250-01 | #139 | Dashboard cleanup, merged foldable time-frame cards, obvious fold state, MarketTrend win rate never computed, next profit target after first sell | SOURCE_FIXED | PASSED | UNVERIFIED |
| 0.2.6 | NF-0260-01 | #141 | Overnight EWY rules: no AT/MA/Trend buys 09:00-09:30 after <= -3 %, pre-emptive stop exits, supply-demand D+1 EWY-adjusted ceiling | CI_VERIFIED | PASSED_RUN_4 | UNVERIFIED |
| 0.2.6 | ST-0260-01 | #140 | Stock MA and stock MarketTrend never reached a BUY decision (rotating subscriptions + live-print-only RSI watch start) | CI_VERIFIED | PASSED_RUN_4 | UNVERIFIED |
| 0.2.7 | CW-0270-01 | #142 | Stock close-betting never bought: its single realtime queue drops frames older than 3 s under load (books go stale) | CI_VERIFIED | PASSED_RUN_4 | UNVERIFIED |
| 0.2.8 | NF-0280-01 | #143 | Pre-emptive night-EWY stock exit only on SEVERE nights (EWY <= -3.0 %), no longer on every down night | CI_VERIFIED | PASSED_RUN_4 | UNVERIFIED |
| 0.2.9 | LG-0290-01 | #144 | Market regime UP/DOWN/SIDEWAYS: MA/Trend regime sizing + no-new-buy, AT up-market exception, AT +20 % surge-window filter | CI_VERIFIED | PASSED_RUN_4 | UNVERIFIED |
| 0.3.0 | RG-0300-01 | #145 | Regime judged on each bought symbol on its own timeframe instead of KOSPI/BTC daily | CI_VERIFIED | PASSED_RUN_4 | UNVERIFIED |
| 0.3.1 | RT-0310-01 | #146 | Python engine froze for 55 min with the app alive; UI-watchdog feed restarts could not run behind the synchronized bridge monitor | CI_VERIFIED | PASSED_RUN_4 | UNVERIFIED |
| 0.3.2 | GM-0320-01 | #147 | Supply-demand D=11-20 candidates appeared on D+1 from the D+1 intraday ranking; pending card had no buy price and a wrong reason | CI_VERIFIED | PASSED_RUN_4 | UNVERIFIED |
| 0.3.3 | UI-0330-01 | #148 | Read-only ledger view build held the bridge monitor for 100-500 s: heartbeat blocked, 6 supervisor restarts, Upbit ping timeouts | CI_VERIFIED | PASSED_RUN_4 | UNVERIFIED |
| 0.3.4 | ST-0340-01 | #149 | Coin GEN return-to-entry armed after +1.5 %; coin GEN/MA/Trend buy reduced only when gain/loss <= 0.5 | CI_VERIFIED | PASSED_RUN_4 | UNVERIFIED |
| 0.3.5 | ST-0350-01 | #150 | Reward/risk buy size extended to stock AT / MA / Trend; unverifiable lookback keeps the fixed amount | CI_VERIFIED | PASSED_RUN_4 | UNVERIFIED |
| 0.3.6 | ST-0360-01 | #151 | KRX 0D quantity "0" dropped the book (AT 1 share, GMO 3 of 39); EWY night value lost on restart; heartbeat on the coin ledger lock; card facts lost; MarketTrend daily wat | CI_VERIFIED | PASSED_RUN_4 | UNVERIFIED |
| 0.3.7 | ST-0370-01 | #152 | Stock MA retired every v067 candidate (MA_V061_BAD_OPEN_WINDOW); reference stop = BUY price - bar range; MarketTrend wording; stock Trend silent drops; per-position RR an | SOURCE_FIXED | PENDING | UNVERIFIED |
| 0.3.8 | ST-0380-01 | #153 | Second supply-demand holding vanished from the integrated dashboard / holdings (all GMO positions have id -1) | SOURCE_FIXED | PENDING | UNVERIFIED |
| 0.3.9 | CF-0390-01 | #154 | Coin price feed down 182 min (external network); held-exit BOOK_STALE 98k from a saturated book worker (measurement added) | SOURCE_FIXED | PENDING | UNVERIFIED |
| 0.4.0 | SF-0400-01 | #155 | Kiwoom stock WebSocket drops every few minutes; ledger gate held up to 210 s (measurement) | SOURCE_FIXED | PENDING | UNVERIFIED |
| 0.4.1 | SG-0410-01 | #156 | GMO fills not grouped by position (placeholder id -1, unlinked fills); GMO D+1 candidate never evaluated at the open (tick pipeline starved) | SOURCE_FIXED | CI_VERIFIED | UNVERIFIED |
| 0.4.2 | MC-0420-01 | #157 | Market-wide daily statistics recomputed per symbol/frame under the SQLite ledger gate (tick expiry, stale close-betting book) | SOURCE_FIXED | CI_VERIFIED | UNVERIFIED |
| 0.4.3 | BR-0430-01 | #158 | Coin score +40 / negative-UP / listing blocks; trend and market score recorded at every BUY; trend unverified fixed | SOURCE_FIXED | CI_VERIFIED | UNVERIFIED |
| 0.4.4 | AV-0440-01 | #159 | Stock bars on the combined KRX+NXT flow: stage 1 read-only measurement | SOURCE_FIXED | CI_VERIFIED | UNVERIFIED |
| 0.4.5 | FR-0450-01 | #160 | Stock tick feed dead for most of every session; reconnect pause, background load and missing feed telemetry; supply-demand BUY filled 3 of 39 | SOURCE_FIXED | CI_VERIFIED | UNVERIFIED |
| 0.4.6 | UI-0460-01 | #161 | Screen refresh held the trading ledger gate (22 of 60 holds >= 5 s); supply-demand D+1 order only placed on a 0B print | SOURCE_FIXED | CI_VERIFIED | UNVERIFIED |
| 0.4.7 | GMO-0470-01 | #162 | One print's displayed ask size was matched twice by the D+1 path; UI read-only snapshot spanned several transactions | SOURCE_FIXED | CI_VERIFIED | UNVERIFIED |
| 0.4.8 | GMO-0480-01 | #163 | The displayed size of one 0D snapshot filled again for every print within the 3 s book validity | SOURCE_FIXED | CI_VERIFIED | UNVERIFIED |
| 0.4.9 | GMO-0490-01 | #164 | Supply-demand PAPER BUY needed a 0B print even when two fresh 0D snapshots showed the ask within the limit | SOURCE_FIXED | CI_VERIFIED | UNVERIFIED |
| 0.5.0 | PARITY-0500-01 | #165 | Paper fills took only half of the displayed size (stock wallets) and paid one tick + 0.05 percent above the displayed ask (GMO) | SOURCE_FIXED | CI_VERIFIED | UNVERIFIED |
| 0.5.1 | GMO-0510-01 | #166 | The D+1 entry was one aggressive order up to the first ask + 2 ticks with three ceiling scenarios | SOURCE_FIXED | CI_VERIFIED | UNVERIFIED |
| 0.5.2 | GMO-0520-01 | #167 | A rung at or above the start price was sized at the rung price, so less than the intended share of the limit was invested | SOURCE_FIXED | CI_VERIFIED | UNVERIFIED |
| 0.5.3 | OFFHOURS-0530-01 | #168 | Remaining split-buy orders could fill after an exit started; D+1 setup and candle repair were done at or after the open | SOURCE_FIXED | CI_VERIFIED | UNVERIFIED |
| 0.5.4 | UI-0540-01 | #169 | The BUY-time reward / risk was recorded in the position sidecars but the hub rows and the history card did not carry it | SOURCE_FIXED | PENDING | UNVERIFIED |
| 0.5.5 | GMO-0550-02 | #171 | Held supply-demand position: prints at or above the first target never reached the exit engine (silent drop in the single tick consumer) | SOURCE_FIXED | CI_VERIFIED | UNVERIFIED |
| 0.5.5 | MT-0550-01 | #170 | Stock MarketTrend asked the broker for every symbol x frame at the open and stayed without history when the calls failed | SOURCE_FIXED | CI_VERIFIED | UNVERIFIED |
| 0.5.6 | GMO-0560-03 | #172 | Paper first take-profit waited for the app to see a print and then sold at the best bid minus 3 ticks; a real take-profit is a resting limit sell at the target | SOURCE_FIXED | CI_VERIFIED | UNVERIFIED |
| 0.5.7 | GMO-0570-04 | #173 | A resting take-profit that the exchange would have filled while the app was off, disconnected or restarting was never recovered | SOURCE_FIXED | CI_VERIFIED | UNVERIFIED |
| 0.5.7 | UI-0570-05 | #174 | Supply-demand dashboard counted every split fill row as a buy (13 for 2 positions) | SOURCE_FIXED | CI_VERIFIED | UNVERIFIED |
| 0.5.7 | UI-0570-06 | #175 | The quiet-hours data collection ran invisibly; the owner could not tell whether the collect-and-store structure works | SOURCE_FIXED | CI_VERIFIED | UNVERIFIED |
| 0.5.8 | FEED-0580-01 | #176 | A quiet stock (no trade, no book change) was treated as stale by the 3 s stream-message rule, so MA, close-betting and MarketTrend never evaluated or never bought it | SOURCE_FIXED | CI_VERIFIED | UNVERIFIED |
| 0.5.9 | OFFHOURS-0590-02 | #177 | The quiet-hours work covered only the last day and stopped on Saturday morning; weekend time was unused and older holes were not checked | SOURCE_FIXED | CI_VERIFIED | UNVERIFIED |
| 0.6.0 | BARS-0600-02 | #179 | The combined 5m/30m candles were only probed for ~10 stocks; the quiet hours did not complete them; the weekend audit was tight | SOURCE_FIXED | CI_VERIFIED | UNVERIFIED |
| 0.6.0 | CTX-0600-01 | #178 | Stock positions bought before 0.3.7 or with short bars had no or partial entry_ctx | SOURCE_FIXED | CI_VERIFIED | UNVERIFIED |
| 0.6.1 | DAYREPAIR-0610-01 | #180 | Daily-bar verification never confirms: the official candle of the day changes until 20:00 and the vendor loop is off after 15:40 | SOURCE_FIXED | CI_VERIFIED | UNVERIFIED |
| 0.6.2 | ENTRYCTX-0620-01 | #181 | Coin positions have no BUY-time MA / trend context, stock after-hours buys no market score, and the workbook rebuilt trend from a sparse candle table | SOURCE_FIXED | CI_VERIFIED | UNVERIFIED |
| 0.6.3 | DAYREPAIR-0630-01 | #182 | The 0.6.1 daily repair could queue pending day orders at night; the official daily candle includes NXT volume and is mixed with KRX-only intraday bars | SOURCE_FIXED | CI_VERIFIED | UNVERIFIED |
| 0.6.4 | SCORE-0640-01 | #183 | The stock market score fetch stops at the KRX close although stock buys happen on the NXT after-market until 20:00 | SOURCE_FIXED | CI_VERIFIED | UNVERIFIED |
| 0.6.5 | STAGE2-0650-01 | #184 | KRX+NXT stage 2: after-hours 5m/60m signals were impossible; after-hours score used by the reference-bar buy permission; closing auction 15:20-15:30 no matching; after-cl | SOURCE_FIXED | CI_VERIFIED | UNVERIFIED |
| 0.6.6 | AFTER-HOURS-TRADING-0660-01 | #185 | After-hours entries were blocked for MA / MarketTrend / supply-demand by explicit regular-session-only rules, and the after-hours volume history ignored the regular-sessi | SOURCE_FIXED | CI_VERIFIED | UNVERIFIED |
| 0.6.7 | CLOSING-AUCTION-NOT-MISSING-0670-01 | #186 | The closing auction counted as 10 unobserved minutes every night and as repairable minutes; the combined-candle fill sat behind the shared night loop and its readiness re | SOURCE_FIXED | CI_VERIFIED | UNVERIFIED |
| 0.6.8 | ONE-FRESHNESS-RULE-0680-01 | #187 | The 3 second fresh-trade / fresh-book rule sat in about 70 places; only quiet-stock buys of three strategies had been relaxed (0.5.8) | SOURCE_FIXED | CI_VERIFIED | UNVERIFIED |
| 0.6.9 | COIN-MT-ENTRY-0690-01 | #188 | Coin MarketTrend never saw the just-closed candle in time, consumed a print before the candle, kept two fixed 10 s / 3 s tests; the coin book path took a write lock per b | SOURCE_FIXED | CI_VERIFIED | UNVERIFIED |

Older versions (0.0.x, 0.1.x) are in `version_issues.json` and `ISSUE_HISTORY.md`.

## 0.7.9 (#198) coin MA entry by the clock
| Version | Id | Issue | Defect / pattern | Status |
|---|---|---|---|---|
| 0.7.9 | COIN-MA-0790-01 | #198 | MA entry ran only when the exchange sent a tick/book of that coin inside 10..2 s; last trade > 115 s rejected; a waiting order could expire in the book queue. Quiet top-ranked coins (33 of 40 sampled long-age watchdog rows) were never evaluated. | SOURCE_FIXED, device UNVERIFIED |
- **Recurring pattern:** "no message for N seconds" was read as "stale". Normal: a quiet coin keeps its last price and book; the stream sends only changes and the vendor drops snapshots older than 10 s (ticker) / 6 s (book) at receipt.
- **Open:** 6 of 40 sampled rows had real trades that never reached the app's quote cache (feed side); needs a fresh export after 0.7.9.

## 0.8.0 (#199) Trend tracking time, stock MA connection gate
| Version | Id | Issue | Defect / pattern | Status |
|---|---|---|---|---|
| 0.8.0 | TREND-TRACK-0800-01 | #199 | Owner policy: RSI watch time 30m 24 h / 60m 48 h / day 2 weeks. Stock MA quiet-stock inquiry ran without a connection check and for stopped frames. | SOURCE_FIXED, device UNVERIFIED |
- **Normal:** `MA_CLOCK_SKIPPED_STOCK_STREAM_NOT_ALIVE` / `MA_CLOCK_REST_BOOK_NOT_USABLE` rows are expected when the broker line is down or the price moved outside bid..ask.
- **Recurring pattern (stock, same family as coin 0.7.9):** the 0.6.8 "alive" freshness made the clock-driven quiet-stock inquiry skip stocks whose last print was 3..115 s old, because "fresh" no longer meant "a message is arriving now". Expected before 0.8.0: stock MA decisions of quiet stocks missing between 11-28 (0.6.8) and 0.8.0. Not verified on a trading day.

## 0.8.1 (#200) coin scan universe 50
| Version | Id | Issue | Defect / pattern | Status |
|---|---|---|---|---|
| 0.8.1 | COIN-UNIVERSE-0810-01 | #200 | Vendor `MARKET_LIMIT = 35`: a coin ranked 36+ by 24h value is never scanned, listed in the MA waiting tab or bought, even when the rule fires (KERNEL, rank 51, 11-29 22:00). | SOURCE_FIXED, device UNVERIFIED |
- **Normal before 0.8.1:** a coin outside the top 35 never appears in MA decisions or the waiting tab. After 0.8.1 the limit is 50 (reference entries stay at 35). Check a missing coin's 24h-value rank first.

## 0.8.2 (#201) reference entries top 50
- **Normal after 0.8.2:** reference, MA and Trend all see the top 50 coins by 24h value; a coin ranked 51+ is outside all of them. (0.8.1 had reference at 35.)

## 0.8.3 (#202) blind-time take-profit recovery, coin MA
| Version | Id | Issue | Defect / pattern | Status |
|---|---|---|---|---|
| 0.8.3 | COIN-TARGET-RECOVERY-0830-01 | #202 | KRW-O MA 5m (position 160): +12.3 % rally 15:31-16:25 during a 3 h feed outage (last mark 14:22, no snapshot after 14:21), no take-profit sold, closed-bar stop sold 19:45 at -10.41 %. | SOURCE_FIXED, device UNVERIFIED |
- **Recurring pattern (the same family as 0.5.5 / 0.5.6 / 0.5.7):** a take-profit target touched while the app has no prices is lost. 0.5.7 fixed it for stock GMO only. **Rule for the future: when this family appears, check the table below BEFORE answering and fix every strategy that is not covered; never report it as new.**
| Strategy | Blind-time target recovery |
|---|---|
| stock GMO | 0.5.7 (candles, `gmo_resting_tp_v0560.catch_up`) |
| stock AT | `stock_at_catchup_v086` (first fresh print after a gap already above both targets) |
| coin MA (UP) | 0.8.3 (public trade records) |
| coin MarketTrend, coin reference, stock MA, stock MarketTrend | NOT covered |
- **Normal:** a closed-bar stop (11.20(2)) sells BELOW the stop price (KRW-O: stop -9.5 %, sold -10.41 %), because it is judged on the closed bar and sold at the next bid.
- **Normal:** the entry of a position with reward/risk 1:0.21 is allowed with a reduced size (`rr_size_v0340`).

## 0.8.4 (#203) closed-position repair, coin MA
- Export 2026-11-29 17:22 (0.7.x): 111 coin MA UP positions, 83 within the 7-day evidence window, 3 with a missed stage (KRW-O 5m stages 1 + 2, KRW-SAHARA 5m stage 2, KRW-DKA 5m stage 1); 28 older positions cannot be checked.
- Table in the BLIND_TIME_TARGET family card (`recurrence_families.json`) is the coverage reference; this version adds the repair of closed coin MA positions.
- **Normal after the repair:** `repair_log_v0840` rows and `COIN_LEDGER_REPAIRED_V0840` issue rows; sale times of a repaired position are earlier than its original exit; a backup file `pre_v0840_repair_*.sqlite3` next to the ledger.

## 0.8.5 (#204) other four engines + visible repair
- Real export ledgers (copies, public-API evidence): coin MA O + DKA (+ SAHARA open) repaired; coin reference KERNEL 30m id 17 +1,401 KRW; coin MarketTrend 27 positions, none affected; stock ledgers empty at export time.
- 0.8.4 phone result: KRW-O unchanged at 23:16 although the same repair works on the exported ledger copy (position closed at 19:45 at 1,061): +3,679 KRW realized, stage 1 15:31:43, stage 2 15:54:24. The reason on the phone is unknown (no trace was written) - look for `COIN_LEDGER_REPAIR_PASS_V0840` / `LEDGER_REPAIR_PASS_V0850` rows in the next export.
- **Why the older positions have no trade records:** the app's own executions exist for every trade; Upbit's public trade list reaches back 7 days only, candles reach further (candle high strictly above the target is used for them).
- **Incident 0.8.4 (23:26):** screen "원장 무결성 오류 · 매매 중단" - likely caused by `pre_v0840_repair_*.sqlite3` inside the guarded tree. **Normal after 0.8.5:** backups are `.bak` files in `files/ARTITRADE_REPAIR_BACKUPS`; a stuck block is released at start-up when the guard re-proves the ledgers (`released_v0850_from`); if it stays, the screen shows `재검증 결과: <reason>` (a real rollback must stay blocked).

## 0.8.6 (#206) remainder replay of repaired positions
- KRW-DKA 5m after 0.8.5: stage 1 08:59:01 @3.70 +1,046, remainder 09:20 @3.55 -2,961 (total -1,915). The public trade list shows 09:00:46 @3.66 (<= entry 3.63 +1 %): the remainder belongs there. **Normal after 0.8.6:** exit reason `MA_V065_UP_AFTER_FIRST_ENTRY_PLUS_1` / `NL1118_AFTER_FIRST_PLUS_1_STOP` at an earlier time than the old exit; only for stages inserted by the repair; positions whose stage the app recorded itself, user manual exits (KRW-PIEVERSE) and fragmented stage records are unchanged; an exit within 120 s (candles 10 min) of the breach is unchanged.

## 0.8.7 (#207) stock MA screening set
- Export 2026-11-30 09:40 (app 0.8.6): stock MA regular session 34 real rule evaluations in 8 days (after-hours ~30,000); 09:30 30m close audit rows for all top-50 stocks (`NO_FRESH...` 29 / `OUTCOME_NOT_RECORDED` 21). **Normal after 0.8.7:** `MA_PREWATCH_*` / `UP_RULE_*` / `UP_CANDIDATE_REGISTERED...` rows in the regular session; the audit rows stay (they only mean "no decision recorded for that stock in the last 2 s", also true for every stock whose rule simply does not fire).
- 2026-11-30 stock MarketTrend: no stock with RSI20 <= 30 by recomputation (lowest 30.6) = no candidate; separately 153 stocks per 30m boundary lack closed history (`OPERATIONAL_WATCH_HISTORY_MISSING`, open).

## 0.8.8 (#208) export tolerates a non-SQLite file
- 2026-11-30 phone: research ZIP "DatabaseError: file is not a database" (error ZIP fine). **Normal after 0.8.8:** the export completes; `analysis/bundle_index.json` `sources[<file>].warning = NOT_A_SQLITE_FILE_COPIED_RAW` names the odd file (send that name, not the file); `pre_v0840_repair*` / `pre_v0850_repair*` files are not part of the export.

## 0.8.9 (#209 #210) stale screens + stock MarketTrend history
- 10:16 (app 0.8.7): stock card "LIVE 실시간 연결됨" with the link chip 📈 ✕; market score "전달 지연 · 자료 미수신". **Normal after 0.8.9:** the card shows "상태 갱신 지연 N초" or "연결 끊김 확인" instead of LIVE when its data is old or the link monitor is newer; a late score shows "N초 전 값" (up to 10 minutes).
- Stock MarketTrend: `OPERATIONAL_WATCH_HISTORY_MISSING` after a 30m boundary should fall from ~144 to the stocks without live 5m bars (the app derives the 30m / 60m bars of the others itself, `mt_history_v0550.json` stat `derived_refreshed`). RSI <= 30 days are the test: a watch can start without waiting for the broker.

## 0.9.0 (#211) impact discipline + in-memory derived bars
- Stock MarketTrend history rows derived from live 5m bars now exist only in memory (`derived_from` key, source LOCAL_KRX_VERIFIED); 0.8.9 had written them into `bars` (official bar could be displaced). **Normal:** `mt_history_v0550.json` `derived_refreshed` grows during the session; `bars` rows with source `WARMUP_DERIVED_COMPLETE_5M` come from the engine's start-up derivation only.

## 0.9.1 (#212) dashboard holding
- 13:16 (0.9.0): stock MA 30분 card 보유 1 but "보유 0원". **Normal after 0.9.1:** the frame card, the strategy total and the integrated total show the same holding profit as the 보유종목 cards (live quote); "—" while a held stock has no price yet.

## 0.9.2 (#213 #214 #215) POST_EXIT_HIGH store, fill quote, score age at the BUY
- 11-30 export (app 0.8.x): `POST_EXIT_HIGH_V053.sqlite3` 2.38 GB, "file is not a database" (header bytes 5..28 = a TLS 1.3 record), 2,099 cases of which 1,578 from one fragmented position. **Normal after 0.9.2:** the store stays below ~320 MB; on the first start with an old oversized store the post-exit tracker is silent for a few minutes (it rebuilds the file once; `errors` row scope COMPACT says `cases 2099->519 ...`); a repaired header shows `store_actions HEADER_REPAIRED` in the post-exit report, an unreadable file is moved to `files/ARTITRADE_REPAIR_BACKUPS/POST_EXIT_HIGH_DAMAGED_*.bak` (one copy kept, may be deleted) and a new store starts. A fragmented position now has ONE case per burst of fills (at most 8 per position); cases of one symbol beyond the first 3 per (strategy, frame, cohort) group have peak / trough / sample statistics but no `minute_path` rows.
- New table `fill_quote_v092` in every wallet database that has a BUY after 0.9.2 (stock `ARTITRADE_D.sqlite3`, coin base / MA, MarketTrend): bid, ask, quantities, spread, spread_pct, mid, fill_vs_mid_pct, book_age_ms and the market score with its age, stale flag and session. **Normal:** MarketTrend rows have `bid` NULL and note `BID_NOT_PASSED_TO_THE_BUY_PATH`; stock MA and legacy 5m stock buys have no row (not covered); positions bought before 0.9.2 have no row.
- Stock market score at 16:00-20:00 and 08:00-08:30 is recorded every 3 minutes since 0.6.4 / 0.6.5 (`score_events` meta.session AFTER_HOURS). If it is missing the market-score screen now says so (`after_hours_gap`, status = the fetch status) instead of the closed-market text. The evening NXT entries of 11-23..11-27 in the strategy study carried a 15:28 score because the app then was older than 0.6.4.

## 0.9.3 (#216) Buy-limit reduction by reward/risk and market score removed
- Owner decision 2026-11-30. **Normal after 0.9.3:** every MA / MarketTrend / AT buy uses the full per-symbol limit; positions show `rr_size.reason RR_SIZING_REMOVED_OWNER_20261130`, `applied false`, `would_be_factor` (the old factor) and the planned ratio as before. Hub / history reward/risk numbers are unchanged. Buys can still be blocked by the high-score no-new-buy rule of the regime table, the coin +40 block and the AT score gate (not part of the removal).
- **Not a defect:** larger buy amounts in a falling market; positions bought before 0.9.3 keep their old factor in the sidecar but their top-ups ignore it.

## 0.9.4 (#217) Stock AT buy refused at ATR10 >= 10 %
- Owner decision 2026-11-30. **Normal after 0.9.4:** a stock reference-bar order of a symbol whose ATR10 (10 completed daily bars before today) is 10 % or more stays PENDING and no position opens; the D19 buy returns reason `AT_ATR10_10PCT_OR_MORE_NO_BUY_V0940:<code>:ATR10=<x>%`. Fewer AT entries than before on volatile symbols is expected. Orders of symbols with fewer than 10 daily bars are not blocked.
- **Not a defect:** coin reference bars, MA and MarketTrend are not filtered; positions held before 0.9.4 are untouched.

## 0.9.5 (#218) SQLite header guard: a TLS record in a file header froze the screen
- 11-30 22:33 export (app 0.9.4, owner "프로그램 먹통됨"): `market_trend_v043.sqlite3` bytes 5..28 = `17 03 03 00 13` + 19 bytes (one TLS 1.3 close_notify written to a reused file descriptor, INFERRED; the second file hit the same day after POST_EXIT_HIGH). Every hub refresh raised `DatabaseError: file is not a database` from 22:09; the engine kept deciding. 20:25:27 a BUSY database stopped the engine start (`EXECUTION_DB_UNREADABLE_STOP_NO_RESTORE:OperationalError`, no decisions 20:20:17-20:26:58).
- **Normal after 0.9.5:** `files/ARTITRADE_REPAIR_BACKUPS/header_guard_v095.jsonl` has one line per repaired file (`outcome REPAIRED`, `tls_record_signature true`) and `<name>.header_<time>.bak` (100 bytes); the screen resumes within about two minutes without a restart; an engine start may wait a few seconds when a database is busy (up to 4 retries per file). A file that is not an SQLite file at all is reported (`UNREPAIRABLE`) and still stops the engine start, as before.
- **Not a defect / still open:** the writer of the TLS bytes is not identified (two files hit on one day); repeated lines in the journal mean the writer is active, send the export.

## 0.9.6 (#219) Coin MA entry without the MA120 slope condition
- Owner decision 2026-11-30 after KRW-EUL (decision row 11-30 09:29:54 `UP_RULE_NO_SIMULTANEOUS_SHORT4_UP_120_DOWN`, ma_120_delta +0.725). **Normal after 0.9.6:** coin MA rows with reason `NO_SIMULTANEOUS_SHORT4_UP` / `SHORT4_NOT_BELOW_120` / `UPWARD_ALIGNMENT_ALREADY_EXISTED` / `NOT_CLOSE_MINUS_TEN_TO_TWO_SECONDS` / `MA_NO_FRESH_...` are refusals by the other conditions; a coin whose four short lines jump ABOVE MA120 on a spike bar is still refused (`SHORT4_NOT_BELOW_120`); the MA waiting tab lists coins with a rising MA120 too (stock list unchanged); `evidence.ma120_down_required` is `false` for coin entries.
- **Not a defect:** stock MA still needs the MA120 slope down; a coin first evaluated mid-bar is judged only from the next bar close.


## 0.9.7 (#220) Stale coin mark, evidence for skipped MarketTrend watches and process exits
- Owner 12-01 (BERA shown at 138 while live 117): `positions.mark` of an OPEN coin position was written only when a ticker / book message of that coin reached the runner. **Normal after 0.9.7:** every >=4 s the mark of every OPEN reference / MA coin position follows the WebSocket trade (<=30 s old) or one REST ticker call (>=15 s apart); a mark that fails the scale guard (100x / 0.0001x, 5x / 0.2x) is still rejected and logged as `UPBIT_MARK_IDENTITY_REJECTED`. The first cause of the 138 value is INFERRED (no export after 11-30).
- **Normal after 0.9.7 (evidence only):** `execution_decisions_v074` gets `MT_ARMED_*` rows for armed stock MarketTrend watches (NO_FRESH_PRINT, NO_COMPLETED_BAR, NO_CLOSE_ABOVE_MIDDLE, FIRST_CROSS_PASSED, SLOPE_FAIL, WATCH_EXPIRED, QUALIFIED): they are NOT orders; MT_ARMED_QUALIFIED without a BUY means a later rule (quote verification, slot, cash) refused it. `runtime_breadcrumb_v097.json` (ledger root, errors export `analysis/runtime_breadcrumb_v097.json`) holds RSS / threads / fds every 15 s and `previous_run.clean_exit`.
- **Not a defect / still open:** supply-demand `gmo_scan` evaluates ~200 codes right after the close and the rest hours later (a candidate found next morning 07:xx cannot be in the wait list on D); closing-bet `NO_FRESH_ORDERBOOK`; the app-exit cause. No rule was changed for these.

## 0.9.8 (#221) Dashboard numbers from the same source as the ledger
- **Normal after 0.9.8:** the win rate of a strategy or frame counts POSITIONS (the SELL rows of one position add up), so a position with many partial SELL rows counts once (coin MA 5m of the 11-30 ledger: 43 of 99 positions = 43 %, before 6 % by row). The realized line of every strategy / frame / the integrated page ends at the card's confirmed P&L at the moment of the query; its earlier points are shifted by one offset when the loaded rows are fewer than the wallet history. MarketTrend frames show bought / open / sold counts of the whole ledger (before: 0 buys for coin frames).
- **Normal:** the stock MarketTrend wait list is short: only armed watches (RSI20 <= 30 touched, not expired) appear, with the buy line = mean of the previous 19 closes; an empty list means no stock is armed. The coin MarketTrend window is unchanged (RSI pre-observation).
- **Not a defect / open:** the integrated page no longer shows "손익 구성 · 확정 vs 보유" (it repeated the card above); other possible duplicates are listed to the owner and kept until approved; compaction and motion are a first pass, not seen on a device.

## 0.9.9 (#222) Integrated tabs: daily profit calendar and analysis; per-market AI tab removed
- **Normal after 0.9.9:** the integrated bottom bar is 대시보드 · 보유종목 · 일별수익 · 분석; each market shows 대시보드 · 보유종목 · 매수대기 · 체결이력 (no AI분석). The calendar sums the SELL results per KST day (00:00-23:59) from the rows the app holds; a day with no sell is empty, not 0; a SELL appears after the next hub refresh (seconds). Month / year switch, scope 통합 / 주식 / 코인 and one strategy.
- **Normal:** the analysis tab shows "판단 보류" for a strategy with fewer than 12 finished trades and writes a remark only for a bucket with >= 12 trades and a win-rate gap of >= 12 points to all other trades; the figures are per position (several SELL rows = one trade); -3 % losses are counted per position.
- **Not a defect / open:** no market-score band and no BTC trend split yet (the fill rows do not carry them); figures older than the loaded rows (coin / stock 10,000, MarketTrend 1,500) are missing; the removed AI tab's data is still in the ledgers and in the export.

## 0.10.0 (#223) Coin reference bar and BTC: overbought rule, follow / opposite / unrelated record
- **Normal after 0.10.0:** a coin reference-bar candidate or still-pending order can disappear without any price reason when BTC (same time frame) had Wilder RSI(20) >= 70 in the bar before, at or after the reference bar: the candidate decision reads `BTC_OVERBOUGHT` (`BTC_OVERBOUGHT_NEAR_REFERENCE_NO_BUY_V0100`). The "overbought" definition (RSI(20) >= 70) is an ASSUMPTION. Bar +1 is judged only when it has completed before the fill. Unknown BTC data never blocks.
- **Normal:** `coin/base/coin_btc_follow_v0100.sqlite3` grows by one row per (coin, frame, BTC bar with |change| >= 2 %); a coin name shows "BTC추종 / BTC반대 / BTC무관 x/n" only after 3 observations and no tie; the label is the current cumulative majority and can change.
- **Not a defect / open:** the 11-30 ledger holds a single trade with BTC overbought, so the rule has no historical proof; the label is not frozen at the buy; nothing was seen on a device.

## 0.10.1 (#224) Duplicate card removed
- **Normal after 0.10.1:** the per-strategy dashboard has no 확정 / 보유 bar card between the buy / sell counts and the realized trend (owner decision 12-04); the figures stay in the 누적손익 card and in the per-frame cards. The integrated page keeps "전략별 누적손익 비교" (owner: keep).

## 0.10.2 (#225) Analysis tab shows what to change
- **Normal after 0.10.2:** each strategy card in 통합 > 분석 lists changes with "과거 손익 +N원" (what the same past trades would have earned): stop a time frame, limit a buy hour / weekday (the app has no such limit yet), or a -3 % stop (upper bound). Green = the loss repeats in both halves of the history; plain = one half is not a loss (reference only). A frame already stopped shows "이미 정지됨 · 유지". Under 24 trades or without consistent evidence it says so and proposes nothing. The amounts are hindsight (same data) and can be smaller going forward.

## 0.10.3 (#226) Layout: no clipped tiles, compact strategy dashboard, header link marks, monthly chart
- **Normal after 0.10.3:** three small dots with names (인터넷 / 업비트 / 키움) sit in the header between the version and the clock (green ok, amber slow, red down, grey closed / unknown); the large emoji row of the integrated page is gone. The strategy dashboard shows the win-rate donut at the left and the four count tiles (보유 / 대기 / 매수 / 매도) 2 x 2 at the right in one row. The 누적손익 card grows with the font size instead of cutting the 확정 / 보유 tiles. The daily-profit tab has a cumulative trend line under the calendar (month by day; year view by month).

## 0.10.4 (#227) Spread black box
- **Normal after 0.10.4:** `spread_blackbox_v0104.sqlite3` (ledger root, in the exports) has `bb_events` (kind SURGE or CONTROL) with the bar's high / low / range and `bb_samples` (the change-only bid / ask trail, up to 30 minutes before the moment the bar reached the owner threshold). Stock 5m 2 %, 30m 3.5 %, 60m 5 %, day 10 %; coin 3 / 5 / 7 / 15 % ((high - low) / low of ONE bar). Few or no events on a quiet day are normal; at most 400 surges a day; 30 days kept; stock only 09:00-15:31 KST (no NXT). A SURGE without trail means the symbol had no book messages (outside the 200 live slots).
- **Not a defect / open:** a surge that began earlier than the 30-minute ring in a 60m / day bar shows only the last 30 minutes; the first move is judged from the app's own prints; phone CPU / battery cost is estimated, not measured.

## 1.0.4 (#228) Stock AT exits independent of the feed, whole-limit supply-demand buy, buy / sell market score, price-map card, diagnostics
- **Measured before (error export 12-04 11:03):** 94-98 % of the Kiwoom frames are discarded in every regular session since 11-30 (12-03 10:00-11:00: 2,011 processed / 69,309 discarded); 1011 ping time-outs 09:01-09:13 every ~2 minutes; ledger gate held up to 24 s by `asyncio_N`; 09:53-10:09 "Network is unreachable"; 8 of ~25 busy threads inside `_strptime._strptime` in one hang dump; process ~1 GB (peak 1.35 GB), earlier runs killed with SIGNAL_OR_UNVERIFIED_LOW_MEMORY; `ENGINE_HANG_STALE_SECONDS` 104-113 s (dump) and 261 s (process restart).
- **Normal after 1.0.4:** a stock AT remainder after the first sale is sold at the FIRST observed print at or below entry +1 % (stage 1) even when that print reached the app late; the execution row says `LIVE_KRX_0B_TRADE_TOUCH_REPLAY_V104` (or `KIWOOM_1M_LOW_STOP_REPLAY_V104` for a blind period, price = min(line, bar open) rounded down to the tick) and the audit has `STOCK_AT_REMAINDER_REPLAY_V104`; a lot bought in several FIX8 fills has its TP quantities from the whole lot; `stock/runtime_diag_v104.jsonl` (in the exports) has `gate_hold` stacks, `cpu` (five busiest threads per minute) and one `heap` census; supply-demand buys the whole limit when the price is at or below the condition; every SELL row and holding card has `buy_score` / `sell_score` when the journal has a value younger than 1 h; the holding card has no +-20 % gauge and no "청산 기준" panel (prices, percents, stage and 손익비 are inside the price map).
- **Not a defect / open:** the feed discard share is only reduced by the `strptime` change, not proven gone: read `runtime_diag_v104.jsonl` and `feed_health_v0450.jsonl` of the next export first; stock MA / MarketTrend / GMO held exits still depend on the live pipeline; the memory footprint (~1 GB) and the screen-off disconnects are not explained (no screen-state record exists); the bar catch-up books a STOP from a completed 1-minute bar only (never a target); GMO top-up starvation after the first rung is not separately fixed.

## 1.0.5 (#229) The feed worker serves held / ordered symbols first; supply-demand rungs 0.5 % / 2 % below the condition
- **Measured before:** see 1.0.4. New reading of the numbers: one FIFO of 4,096 frames, ~21 frames/s arriving, a worker that serves ~3-8 frames/s under ~95 threads, and a 3 s age rule at the head: behind a backlog every frame is stale and the worker serves whichever frames it reaches.
- **Normal after 1.0.5:** `runtime_diag_v104.jsonl` `cpu` rows carry `feed_priority` counters: `served_high` / `dropped_high` (frames of held / ordered symbols: the share dropped should be small), `served_low` / `dropped_low` (the other symbols: dropping most of them is by design), `coalesced_books`, `skipped_stale`, `interest` (size of the HIGH set; -1 = not known yet, everything HIGH). `feed_health_v0450.jsonl` `discarded` counts only what the worker itself drops for age; the unheld symbols' frames are now shed earlier inside the queue, so that column falls without the held-symbol coverage falling - read `dropped_high` for coverage. The "queue back-pressure -> reconnect" message cannot occur any more (the queue never raises Full). The ledger-gate holder and the memory growth are still unexplained: read `gate_hold` / `heap` rows.
- **Not a defect / open:** the worker's capacity itself is not raised except by the strptime fix and the 0.5 ms switch interval (measured effect unknown until the next export); a symbol that becomes held is HIGH only after the next 2 s refresh; stock MA / MarketTrend / supply-demand exits have no replay of their own (their ticks are served first instead).

## 1.0.6 (#230) PJ전자 12-03 ledger put right by the 0.5 % / 2 % rule
- **Normal after 1.0.6:** after 15:35 on a weekday (or any time outside 09:00-15:35) the supply-demand state shows 006140 with 52 shares at an average of 4,885 (was 24), cash 136,801 won lower, order `D+1_V097_KRX_L2` FILLED (limit 4,905), `..._L3` CANCELED; the audit has two `GMO_LADDER_REPAIR_V105` rows (the evidence: L1 fill 24 @4,885, 59 shares left of the 83 displayed, final low 4,840 above rung 3 = 4,830) and `PAPER_LADDER_FILL_V0510 ... basis=GMO_LADDER_REPAIR_V105; NOT BROKER FILL`; the stock folder has `PROJECTGMO_V1.0_account_state.PRE_LADDER_REPAIR_V105.json` (copy made before) and `gmo_ladder_repair_v105.json` (result). The repair runs once; if the position was already sold or an exit started it does nothing.
- **Not a defect / open:** the L2 fill is a paper estimate booked at the L1 fill moment; other past entries with open L2 / L3 rungs are repaired by the same rule when they exist (none other in the 12-04 export).

## 1.0.7 (#231) holding period in trading sessions
- **Normal after 1.0.7:** every stock holding card row "보유 기간" reads `N거래일째`; supply-demand: `N거래일째 · 16일째 (MM-DD) 시초 매도` (12-04: LS네트웍스 12 / 12-10, 하림지주 10 / 12-14). Coin cards unchanged.
- **Not a defect / open:** a run-time closure is not known to the card; the card is a plan, a sale needs a fresh KRX print (see #229 priority lane, device-unverified).

## 1.0.8 (#232) virtual short on the Bybit top-50
- **Normal after 1.0.8:** `coin/short_shadow_v108_status.json` shows `last_ok_at` within a minute, `universe` 50, `bars_keys` up to 150 and, when Bybit is not reachable, `errors` rising with `last_error` (e.g. `HTTP 403`); `coin/short_shadow_v108.jsonl` has `signal` rows (a few per hour at most), `fill` rows and three `exit` rows (LONG / SHORT_SAME / SHORT_MIRROR) per filled signal. A signal that never reaches its limit ends as `expired` (no exit rows). The phone makes about 2 requests per active virtual trade every 15 s plus 5 candle top-ups per new candle per symbol.
- **Not a defect / open:** an empty jsonl in the first hours (no qualified candle yet); no screen (1.0.9); the long leg here is not the Upbit ledger; a 403 on the phone means Bybit is blocked from that network / location (nothing else is affected).

## 1.0.9 (#233) virtual-short screen
- **Normal after 1.0.9:** analysis tab (all / coin scope) starts with the card "가상 숏 · Bybit 상위 50": "● 연결 정상" within 3 minutes of the last Bybit answer, otherwise "● 응답 없음" (with the last error in the empty state) or "● 대기 중" before the first answer; the numbers stay "—" / "거래 없음" until the first trade is closed; under 30 closed trades a yellow line says the sample is small. The card is up to 60 s old.
- **Not a defect / open:** the same-candle count in the footnote is not an error, it is the number of results where stop and target were both touched in one minute (stop counted first); the screen is not shown in the stock-only scope.

## 1.1.0 (#234) holding period format
- **Normal after 1.1.0:** the card row "보유 기간" reads e.g. `15:10:23 (12/16)` (supply-demand, 12th of 16 sessions), `15:10:23 (12)` (a stock rule without a limit), `01:10:23 (1.4/2.5)` (coin, 1.4 of 2.5 days); a coin row without `hold_until` shows the time only.
- **Not a defect / open:** the time part includes weekends; (n/limit) counts sessions for stock and days for coin.

## 1.1.1 (#235) virtual short: five legs
- **Normal after 1.1.1:** every filled virtual trade has five `exit` rows (LONG, SHORT_SAME, SHORT_MIRROR, LONG_FULL, SHORT_FULL) and `partial` rows for the sales of the full legs (e.g. NL1118_TP1 30 %, then AFTER_FIRST_PLUS_1_STOP 70 %); the screen shows two tile groups; trades opened by 1.0.8 show "—" for the two full legs.
- **Not a defect / open:** the full legs end later than the two-line legs (they stay open after a first sale); `reason` of a full leg reads like `TP1>AFTER_FIRST_PLUS_1_STOP`.

## 1.1.2 (#236) virtual short: six named legs
- **Normal after 1.1.2:** the analysis-tab block shows two groups of three tiles (전매: 롱 / 기존(숏) / 거울(숏); 분할: 롱 / 기존(숏) / 거울(숏)); filled trades have six `exit` rows; 일봉 signals appear after the first daily bars load. Results recorded by 1.1.1 use a more pessimistic stop fill and are not comparable.
- **Not a defect / open:** 분할 거울(숏) loses in rising markets in small stages and wins once in one step when the price falls to the long's stop distance; a long wait with no 일봉 signal is normal.

## 1.1.3 (#237) ledgers of 기준봉(S) / MA(S)
- **Normal after 1.1.3:** two new files appear after the first start under `coin/short_ref/` and `coin/short_ma/` (about 100 KB: 24 wallets each); after the first filled virtual trade each rule has its own position row and an `OPEN` execution (side SELL for the shorts, BUY for the longs); a closed trade leaves cash = seed + realized in every wallet; `buy_score` / `sell_score` are empty when the score journal has no value within an hour. Nothing is visible on a screen yet.
- **Not a defect / open:** the staged rules have several execution rows per position; the stock ledger split has not been started.

## 1.1.4 (#238) one-time reset of the trading ledgers
- **Normal after 1.1.4:** the first start takes longer (the reset runs before the engines); afterwards every strategy shows seed money, no holdings, no fills; SharedPreferences `ledger_reset_v114_status` = DONE and the file `ARTITRADE_LEDGER_RESET_V114_DONE.json` exists; candles, market-score journal and research history are unchanged; the GMO supply-demand ledger is unchanged; new trades after the reset are accepted by the guard.
- **Not a defect / open:** `PARTIAL` means a REAL / unreconcilable row was kept on purpose (listed in the status); a second run says `ALREADY_RESET`; the trade history of before is only in a ZIP exported earlier.

## 1.1.5 (#239) tabs 기준봉(S) / MA(S)
- **Normal after 1.1.5:** two new tabs (기준봉(S) right of 기준봉, MA(S) right of MA); without a trade yet the table shows "—" / "0건"; a holding card shows the rule in the name (e.g. "BTC · 분할 거울(숏)"), prices with "USDT", no force-sell button; a short counts as a "BUY" at its entry and a "SELL" at its exit in the lists (the real side is kept in the row); the link chip says 대기 중 until the first Bybit answer.
- **Not a defect / open:** the totals of a short strategy are the sum of its six wallets; the stock gate split follows in 1.1.6; the pause button stops BOTH short strategies (one loop) and takes up to a minute to resume.

## 1.1.6 (#240) stock ledger gate split
- **Normal after 1.1.6:** `stock/db_gate_long_hold_v0400.jsonl` shows fewer holds by ARTITRADE_D_CANDIDATE_RESEARCH_ONLY / REALTIME_READONLY / screen threads; the diagnostics line `db_gate` has a nested `data_gate` block; holds by `artitrade-fix14-higher-frame-rest` and `ARTITRADE_D_HISTORY_INDICATORS` can remain (they stay on the trading gate on purpose).
- **Not a defect / open:** a screen refresh may show a transient mix of two instants; the enqueue loops are not chunked yet; turn the split off with an empty file `stock/gate_split_v116_off` if a regression is suspected.

## 1.1.6 (#241) the reset includes 수급매매
- **Normal after 1.1.6:** after the first start 수급매매 shows 2,000,000 cash, no holding, no fill; `ARTITRADE_GMO_LEDGER_RESET_V116_DONE.json` exists beside the 1.1.4 DONE file; the old state is in `ARTITRADE_GMO_STATE_BEFORE_RESET_V116.json`; the GMO audit has one `PAPER_LEDGER_RESET_V116` row.
- **Not a defect / open:** a state with a broker trace is left untouched (status LIVE_OR_BROKER_EVIDENCE_FAIL_CLOSED).

## 1.1.7 (#242) per-rule board
- **Normal after 1.1.7:** the two short tabs show the board (no generic frame cards, no feed card); without a closed trade the rows say "거래 없음" / "진행 n건" and the bars are empty; the first rule in the list is open; "표본 부족" under 30 closed trades; the board is redrawn every refresh without replaying the entrance.
- **Not a defect / open:** the integrated dashboards still count the strategy as one row.

## 1.1.8 (#243) integrated dashboard per strategy
- **Normal after 1.1.8:** the integrated home shows hero (total, 확정, 보유), three groups with their totals, tiles per strategy; the two short tiles show six columns (empty grey stubs and "—" without trades); the best rule is outlined only from 30 closed trades; a tile tap opens that strategy.
- **Not a defect / open:** integrated holdings, daily profit and analysis pages are unchanged and still include the short strategies by the strategy list.

## 1.1.9 (#244) price of open virtual positions
- **Normal after 1.1.9:** an open short / long card shows the Bybit price of the last poll (about every 15 s) and a moving evaluated profit; before the first poll after a fill the price is the entry.
- **Not a defect / open:** closes still happen on closed 1-minute candles, so a target touched inside the current minute is booked about a minute later.

## 1.2.0 (#245) virtual short card
- **Normal after 1.2.0:** the virtual short holding card shows the evaluated profit, the current price (USDT) and the entry data only; no stop / target price map; 진입 시각 / 진입금액 / 진입 시장점수.

## 1.2.1 (#246) price lane
- **Normal after 1.2.1:** the card of an open virtual position says "현재가 · N초 전" with N usually 0-8 (3 s lane + the screen refresh); a new position says "대기" until its first refresh; `positions.mark_at` exists in both short ledgers.
- **Not a defect / open:** exits are booked on the closed 1-minute candle; N grows when Bybit does not answer.

## 1.2.2 (#247) long rules as reference
- **Normal after 1.2.2:** the short strategies' total / closed / win figures and holdings count only the four short rules; the board lists the long rules last, grey, tagged 참고; the integrated tile shows them grey (롱·참고) and never outlines them as best.

## 1.2.3 (#248) shorts out of the integrated sums
- **Normal after 1.2.3:** the integrated total / 확정 / 보유 equal the sum of the stock and Upbit strategies only; the short group header reads "코인 숏 · Bybit 가상 (합계 제외)" with its own total.

## 1.2.4 (#249) strategy home board and holdings overview
- **Normal after 1.2.4:** a strategy home shows the board (no foldable frame cards); the four chips open positions / pending / executions; tapping a time-frame chip changes the curve below without redrawing the page; the integrated holdings page starts with a donut and three counters.
- **Not a defect / open:** the other pages are still in the old style (next steps).

## 1.2.5 (#250 / #251) short strategies in operation settings and stop dialog
- **Normal after 1.2.5:** the stop dialog has a "코인 숏 · Bybit 가상" section (전체 + four frames per strategy); ticking changes the marks after about 1 s without closing or scrolling the window; a stopped short strategy gets no new virtual entries and its pending virtual orders show CANCELLED (STRATEGY_STOPPED) while held positions still close by their rules; the operation page has seed cards for 기준봉(S) / MA(S) per frame (10,000 - 2,000,000,000).
- **Not a defect / open:** change is applied at the next short cycle; not device-verified.

## 1.2.6 (#252) Bybit link state
- **Normal after 1.2.6:** right after a start the board says "연결 대기" until the first Bybit answer, then "Bybit 연결 정상"; after the network returns it is OK again within about 40 s; "응답 없음" only when Bybit has not answered for 3 minutes (a real outage or a block - see `last_error` in coin/short_shadow_v108_status.json).
- **Not a defect:** HTTP 403 / timeouts in `last_error` when the phone's network blocks Bybit.

## 1.2.7 (#253) listing age for every coin strategy
- **Normal after 1.2.7:** MarketTrend / reference-bar / MA refuse a NEW buy of a coin listed less than 3 months ago (issue rows / decision block `COIN_LISTED_UNDER_3_MONTHS_V0430:<coin>:<days>d`, or `COIN_LISTING_AGE_UNVERIFIED_V0430` while the age cannot be read); short status shows `listing_filter` OK and `young_skipped`.
- **Not a defect:** fewer coin entries; new coin entries pause briefly when the network is down.

## 1.2.8 (#254) no market-score buy conditions
- **Normal after 1.2.8:** reference bar, MA and MarketTrend buy at any market score (negative, above +40, stale); no `MARKET_SCORE_NOT_POSITIVE`, `COIN_SCORE_AT_OR_ABOVE_40` or `SYMBOL_REGIME_SCORE_NO_NEW_BUY` blocks; the score still appears on the holding card.
- **Not a defect:** a reference position bought at a negative score has no -10 exit (that exit only arms for positions bought at a positive score).

## 1.2.9 (#255) MA(S) signals
- **Normal after 1.2.9:** MA(S) tab fills with positions (about 2 signals per coin-day on 5m at first); the entry price is the open of the minute after the closed bar; `short_shadow_v108.jsonl` has `signal` / `fill` rows with kind `ma`.
- **Not a defect:** MA(S) rows differ slightly from the Upbit MA entries (final close instead of the 10..2 s live price).

## 1.3.0 (#256) bid and depth at the buy
- **Normal after 1.3.0:** `fill_quote_v092` rows of MarketTrend buys have `bid`, `bid_qty`, `spread_pct` and source `TREND_QUOTE_AT_FILL`; `coin/fill_depth_v130.sqlite3` has one row per coin buy (`strategy`, `position_id`) with `bid_levels` / `ask_levels` (15 levels) and `snap_age_ms` of a few hundred ms to ~1.5 s; a row with `note REST_FAILED:...` means the exchange could not be read at that moment.
- **Not a defect:** the depth is not the exact book of the fill (snapshot after it); older buys have no depth.

## 1.3.1 (#257) BTC relation by correlation
- **Normal after 1.3.1:** holding / fill rows of coins show `BTC추종 0.71 (60분)`, `BTC무관 0.12 (30분)` or `BTC반대 -0.31 (일)`; the number is the correlation of bar returns with BTC, the bracket the frame it was measured on; `coin/base/coin_btc_follow_v0100.sqlite3` has a new table `btc_corr` (one row per coin and frame, replaced every new bar). A mix of labels is expected (61 coins on 150 hourly bars: 41 follow, 17 unrelated, 3 opposite).
- **Not a defect:** a coin can change label from one day to the next (short windows); coins without 30 shared bars (new listings) have no label; the old table `btc_follow` stops growing.

## 1.3.2 (#258, source only, ships with the next apk) shorts are viewable only
- **Normal after 1.3.2:** 통합 > 일별수익 and 통합 > 분석 never contain 기준봉(S) / MA(S); under 코인 the chips 기준봉(S) / MA(S) show their own values and the 전체 chip does not; the integrated holdings heading reads `통합 보유종목 · N건 (숏 M건 합계 제외)`, the donut and the summed result exclude them, the short group header says `보유 손익 (합계 제외)`.
- **Not an error:** the same coin held by a long strategy and a short strategy appears twice in the integrated holdings list; the short row is not counted.

## 1.3.2 (#259, source only) compact integrated home
- **Normal after 1.3.2:** the home shows per group a header with the total in won and a 접기 / 펼치기 button (the state survives restarts), then one row per strategy; a strategy without trades or holdings is one line `거래 없음`; all amounts end with `원`.
- **Not an error:** the bars of small amounts (under 10,000원) are not visible; the amount text is always written.

## 1.3.2 (#260, source only) compact per-strategy dashboard
- **Normal after 1.3.2:** the strategy dashboard starts with the total in won, a thin win-rate bar with `승률 N% · 청산 N건`, and two bar lines `확정` / `보유` with won amounts; the four count chips read `3건` / `보유`; the frame chips show `+12,300원`.

## 1.3.3 (#261, source) 스와핑 strategy
- **Normal after 1.3.3:** the coin strategy list starts with 스와핑; it shows `대기` (orders for the next day), `보유` (open legs), and a strategy result in won; no signal for days is normal (the regime line decides which side may trade, and RSI(2) < 20 / > 95 with >= 6 coins moving 5 % the same day is rare: 19-23 signal days in 23 months of research); first orders can appear the first day after the install at 09:03 KST or later.
- **Normal:** coin 기준봉 and stock 기준봉 are labelled `기준봉(폐기)`, show no new entry, and held positions are sold by their old rules; the pause dialog shows them stopped and cannot resume them.
- **Not an error:** a short leg of 스와핑 is a paper position on the Bybit perpetual of the coin (no real order); a position can stay up to 10 days; the withdrawn 30 % of a positive month leaves the strategy account (the month closes on the 1st at 09:03 KST).
- **Watch for:** `coin/swap/swap_status.json` `ok: false` for more than a day (fetch failures), a position that stays past 10 days, a month that did not close.

## 1.3.4 (#262, source) 스와핑 entry size
- **Normal after 1.3.4:** each entry is 1/5 of the strategy account at that moment (400,000 won at the seed of 2,000,000 won, larger after a winning stretch, smaller after a loss, never more than the free cash); the 30 % of a positive month still leaves at the month end.

## 1.3.5 (#263, source) no discarded strategy on the screens
- **Normal after 1.3.5:** the coin strategy bar is 스와핑 / 기준봉(S) / MA / MA(S) / 마켓트렌드, the stock bar is MA / 종가베팅 / 수급매매 / 마켓트렌드; there is no 기준봉 tab, tile or settings block; the start screen of the coin market is 스와핑, of the stock market MA.
- **Not an error:** if an old reference-bar position is still open, a plain 기준봉 tab shows it until it is sold, then it disappears by itself.

## 1.3.6 / error-history export 2026-12-06 21:32 (17 parts, all verified; coin; app 1.3.5 + earlier faults)
* Runtime faults (30 groups): `LINK_DOWN` / `LINK_RECOVERED` (Upbit, internet, Kiwoom) are state-change records of the link monitor, not crashes; `NETWORK_ENVIRONMENT` x83 / x10 are status lines; `SYSTEM_PROCESS_EXIT_OS_OTHER` (reason_code 13, status 0, prior_health `service_heartbeat`, rss 28-54 MB) on 12-05 01:58 / 15:07 / 16:27 and 12-06 15:25 coincides with the APK updates 1.2.5 / 1.2.8 / 1.2.9 / 1.3.2 (the OS ends the old process when a package is replaced); `daily_backup_coin` / `daily_backup_stock` `MSERVER_DAILY_ENDPOINT_UNAVAILABLE:unknown_endpoint` x18 each since 12-02 (open #130: no PC server answers /daily; logged every 6 h by design, the phone ledger is not affected).
* Coin issues table (21,943 rows 11-20 .. 12-06): `UPBIT_WS_BOOK_BACKLOG` 360-675 a day (a book waits 3-9 s, vendor `process_book` self time = most of the profile; open since 0.6.9, vendor code is not in this repository), `UPBIT_PUBLIC_API` / `UPBIT_SHADOW_1M_UNAVAILABLE` / `UPBIT_CANDLE_PARTIAL` read timeouts (4 s) and connection errors with peaks on 11-26, 11-29, 12-05 (Wi-Fi / DNS outages, see FEED_OUTAGE; 12-06 10:01 `Network is unreachable` x52 reconnects); `UPBIT_WS_EVENT_QUEUE_PRESSURE` 150-350 a day until 12-04, 4 on 12-05 and 0 on 12-06 (after 1.3.x).
* Normal after 1.3.5: `coin/swap/swap_paper.sqlite3` has 0 orders / 0 positions / 0 months and `swap_state.last_day` 20792 (2026-12-05 UTC close) after the first daily scan: no signal yet (BTC below its 50-day line and no coin with RSI(2) > 95 and 6 coins up >= 5 %) is the expected result, `swap_status.json` errors 0.
* Depth data in this export: `fill_depth_v130` 22 rows (BUY fills 12-05 .. 12-06), `best_book_observations_v058` 134,598 best bid / ask rows over 1.5 h (no sizes); a quantity pattern study needs the spread black box with sizes (1.3.6) in a ledger export.

## 1.3.7 (스와핑 + candidate 6)
* Normal after 1.3.7: the 스와핑 screen may show orders / positions titled `롱(후보6)` (side text FLUSH in the swap ledger) while BTC is below its 50-day line and at least 6 coins closed down >= 5 % on a day (market-wide panic days: a few per quarter); their reason text says `지정가 8% 아래 매수 대기(급락장)` and the exit `3일째 종가` or `종가가 5일선 반대편 (다음 시가)`. A 롱(후보6) position older than 3 days after its entry day is an error. No order for weeks is normal.

## 1.3.8 (스와핑 20 % withdrawal and refill)
* Normal after 1.3.8: `swap_months` has the column `refilled`; at a month end with a profit `withdrawn` is 20 % of it, with a net loss `refilled` = min(savings, loss) and `pool` falls by that amount; the hub shows `swap.withdrawn` = the savings (pool), `withdrawn_total`, `refilled_total`. The months closed by 1.3.3 .. 1.3.7 stay as they are (30 %). The first month end under the new rule is 2026-12-31.

## 1.3.9 (스와핑 without the daily entry limit)
* Normal after 1.3.9: up to 5 entries (candidates 1 / 4 / 6 together) can fill on the same day while slots are free (on a market-wide panic day the swap screen can show 3 - 5 new 롱(후보6) positions at once); the number of open positions never exceeds 5. Real orders stay disabled.

## 1.4.0 (스와핑 process audit)
* Normal after 1.4.0: `coin/swap/swap_status.json` has `alive`, `version`, `last_attempt_at`, `last_scan_at`, `last_day`, `pending`, `error` and is rewritten about once a minute (the hub shows it under `swap.status`); a scan that starts more than 2 hours after the 09:00 KST close still places the orders: the waiting-order text says `늦게 접수: 접수 이후 시간봉으로 판정` and the order is judged the next day on the hourly candles after its placement; an order of a stopped strategy expires with `strategy stopped`; a position of a coin without daily bars for hold + 2 days is closed with the exit text `시세 중단(상장폐지·거래정지): 마지막 종가로 정리` (exit kind NO_DATA). An order that waits is judged ONLY on the next day's scan (about 24 h, the finished daily candle of its valid day): that is the research rule, not a stuck order. `swap_status.json` without `alive` for more than 10 minutes while the app runs, or `error` starting with `START_FAILED`, is an error.

## 1.4.1 (delisting-warning rule)
* Normal after 1.4.1: a coin strategy decision with the block reason `COIN_DELISTING_WARNING_V141:<market>` (the coin is on Upbit's 유의 종목 list) or `COIN_WARNING_LIST_UNVERIFIED_V141:<market>` (the list could not be read, only right after a start or an Upbit outage); a swap order that ends `EXPIRED` with the reason `delisting warning (or warning list unknown)`; no swap long order for such coins.

## 1.4.2 (dashboard layout)
* Normal after 1.4.2: the integrated home has two groups (주식, 코인 · 업비트), no Bybit group, the line chart right under the result card, a folded group shows one 확정 / 보유 bar pair; a strategy dashboard shows result card, curve, a slim count strip (follows the chosen time frame) and large time-frame tiles with 확정 / 보유 in short; a time frame stopped in 전략 운영 has no tile (back about 1 second after the switch is turned on again); the coin shorts and the scrapped 기준봉 have no dashboard tab (their open positions still appear in the holdings tab).
* Not an error: the count strip numbers change when another time frame is tapped; with every time frame stopped only the 전체 tile is left.

## 1.4.3 (strategy dashboard)
* Normal after 1.4.3: each time-frame tile shows the result in won (large) and two bars (확 / 보), the exact 확정 / 보유 of the chosen time frame are on the curve card above; the page ends with the card '꼭 알아야 할 3가지' (three lines, one shape each; '이력 기준 2026-12-06'); the text of a strategy with almost no history says that no judgement is possible.
* Not an error: the three lines do not change with the live numbers (they are dated research findings); a strategy that is stopped or scrapped has no such card because it has no dashboard.

## 1.4.4 (three bottom lines)
* Normal after 1.4.4: the card '꼭 알아야 할 3가지' has three lines: BTC trend vs strategy, pattern of profitable days, recommended improvement; each is one short line under a small grey title; a stock strategy or a strategy with a handful of trades answers 'cannot be derived (n trades)' / 're-analyse at 30 trades'.

## 1.4.5 (패턴 card, not built yet)
* Normal after 1.4.5: the card is '패턴'; with fewer than 16 closed trades line 2 says '체결 n건 · 16건부터 표시', with fewer than 24 line 3 says '체결 n건 · 24건부터 추천'; later lines change when the fill history changes (e.g. '수익 몰린 날 공통: 08~12시 매수 (100% vs 0%)', '5분봉 제외 시 +980원 (14건)'); '뚜렷한 공통점 없음' / '추천할 조건 없음' are valid answers.

## 1.4.5 addendum (Bybit mark, not built yet)
* Normal after 1.4.5: the header shows four marks (인터넷 / 업비트 / 키움 / 바이비트); the Bybit mark is green when Bybit answers a tiny public request within 2.5 s, amber when slower, red when it fails, grey while the phone has no internet; a red mark alone writes `BYBIT_LINK_CHANGED ok->down internet=ok` to the error history, not `LINK_DOWN`; the strategies are not stopped by it.

## 1.4.5 addendum (supply-demand buy-wait, not built yet)
* Normal after 1.4.5: a supply-demand buy-wait row can read `... · 사유: NXT 시세 구독 안 됨 / NXT 거래 가능 종목으로 확인 안 됨 / NXT 호가 없음·오래됨 / KRX 시세·호가 없음 / 개장 뒤에 만든 계획` (the plan did nothing on that tick for that reason); an NXT plan with `late_recovery` and `opening_source=FIRST_RECEIVED_NXT_0B_AFTER_OPEN_LADDER_ONLY` (engine started late / first print after 08:00:03); an audit row `GMO_IMMEDIATE_BUY_V145` and fills labelled `IMMEDIATE_BUY_DISPLAYED_ASK` after the 즉시매수 press; the button answers `지금은 살 수 없습니다: 매도1호가 X원이 조건가 Y원보다 높습니다` / `키움 NXT 거래 가능 목록에서 확인되지 않아...` / `지금은 거래 시간이 아닙니다` - these are answers, not errors.

## 1.4.5 addendum 2 (supply-demand 12-08 export)
* Normal after 1.4.5: audit rows `GMO_AUTO_REST_BUY_V145` (the plan bought from the official order book it read itself), fills labelled `NXT_PRINT_VOLUME_PROXY_NO_BOOK` (an NXT stock without any 0D book: bought only up to the real print volume at the rung's limit), plan field `book_mode=NXT_PRINT_PROXY_V145`, `order_trigger=AUTO_REST_BOOK_V145`, `GMO_D1_NO_PLAN_V145 venue=.. reason=D1_NOT_VERIFIED / POSITION_EXISTS / SOLD_TODAY_NO_REBUY` (a candidate of today got no plan, once per reason), `d1_planner_v145` {loop_at, last_error, auto_rest_calls, auto_rest_bought_orders} in the supply-demand snapshot; `GMO_BOOK_INVALID 0D_KRX_ASK_DEPTH_ZERO` rows between 08:00 and 08:50 are the KRX pre-open book with zero sizes (not tradable yet), not an error.

## 1.4.6 (button on every supply-demand buy-wait row)
* Normal after 1.4.6: every supply-demand row of the buy-wait list has the 즉시매수 button; outside NXT 08:00-08:50 / KRX 09:00-15:30 it answers `지금은 거래 시간이 아닙니다`.

## 1.4.7 (supply-demand split and ledger fix)
* Normal after 1.4.7: the ladder rungs are 60 / 25 / 15 % of the per-stock limit; one audit row `GMO_LEDGER_FIX_V146` and the file `PROJECTGMO_V1.0_account_state.PRE_LEDGER_FIX_V146.json` after the first start (position 267270 of 2026-12-08 = 4 shares at the real fill price, waiting rungs cancelled); `gmo_ledger_fix_v146.json` next to the state file.

## 1.6.9 (the ledger opens without a race; export 12-13 12:20 analysed)
* Measured in the export (12-13 12:20, app 1.6.7): (1) coin MA could not evaluate ANY rule from 12-10 19:00 to 12-13 ~10:00 (`UP_BOOK_DEPTH_OR_TICKSIZE_INVALID` 457 / 822 / 734 / 591 a day = the tick-size gap of the delisted market, fixed in 1.6.2); since the 12-13 10:30 bar it evaluates ~58 of ~70 coins per bar and every one is a real rule rejection (SHORT4_NOT_BELOW_120 28-31, NO_SIMULTANEOUS_SHORT4_UP 13-14, SMA_HISTORY_REQUIRED 10-14 young coins, TICK_STALE 3-10 quiet coins) - no coin passed in 4 bars. (2) 마켓패닉: one resting order (KITE, 5-day -20.9 %), no REL signal; 채움 (both accounts): BTC fell no 2 % in an hour since 12-10 10:45 (last 1 h move -2.08 %), nothing to buy. (3) 스와핑: working (12-13: CAP short filled, ONG short skipped because 5 slots were full, 2 FLUSH orders pending). (4) coin MarketTrend `OPERATIONAL_WATCH_HISTORY_MISSING`: median 4-6 s after the boundary (the boundary gap), the rest after restarts; not a permanent blindness; the sleeve gate (BTC 24 h <= -2.76 %) is closed (BTC +1.0 %). (5) panic_status.json `OperationalError: duplicate column name: entry_at`: the scan thread and the filler thread open the same ledger at the start, both saw the column missing and both ran the ALTER; the loser failed once and retried (reproduced by a test with 8 threads).
* Normal after 1.6.9: `panic_status.json` / `swap_status.json` carry no `duplicate column name` error; the ledger migration is idempotent.

## 1.6.8 (후보4 RSI(2) < 10 and 채움 in the 스와핑 account)
* Normal after 1.6.8: 후보4 (long, BTC above its 50-day mean) places about 40 % fewer resting orders (only RSI(2) < 10); the 스와핑 screen lists positions named "채움" (fixed 400,000원, they take one of the 5 slots); `coin/swap/swap_filler_status.json` shows `alive`, `last_signal`, `entries`, `exits` (`START_FAILED` = the thread did not start); a 스와핑 entry may be preceded by a FILL SELL with the reason "스와핑 진입에 자리를 내주려고 시장가 정리"; a SKIPPED order with "slots / entries of the day / cash" no longer means a FILL position blocked it (FILL positions yield first). 마켓패닉 keeps its own 채움 (1.6.7) in its own account. PAPER only. DEVICE_VERIFIED=false.

## 1.6.7 (채움: the idle-seed filler of 마켓패닉)
* Normal after 1.6.7: the 마켓패닉 screen lists positions named "채움" (market buy when BTC fell 2 % in an hour, +3 % limit sale, sold after 24 h or earlier to give room to 패닉 / 상대 저평가 / 트렌드); most hours there is nothing to do; `coin/panic/panic_filler_status.json` shows `alive`, `last_signal`, `entries`, `exits`; `START_FAILED` there means the thread did not start. A 패닉 / 상대 저평가 entry may show a FILL SELL with reason "자리를 내주려고 시장가 정리". PAPER only. DEVICE_VERIFIED=false.

## 1.6.6 (the app no longer ends itself on a slow engine)
* Measured before (export 12-11): `engine_hang_dump_v0310` at 11:20 / 11:23 / 15:03 / 18:15 (104-108 s stale), `engine_hang_restart_v0310` at 15:05:57 and 18:17:32 (258-259 s, process ended; device memory 1,975 / 2,035 MB free, so NOT an Android kill; the `SIGNAL_OR_UNVERIFIED_LOW_MEMORY` exit rows are the app's own kill); 4 of 5 dumps show ARTITRADE_STOCK_MA_SHARED_FEED_SCAN in `stock_ma_engine.scan_completed` line 182.
* Normal after 1.6.6: `engine_hang_dump_v0310` may still appear (dump at 90 s) but `engine_hang_restart_v0310` only after 900 s of silence; the stock MA scan takes its lock for one short write transaction; a paper panic entry is booked at its limit price (no slippage). If dumps still show other lock holders, send the next export.

## 1.6.5 (the trend sleeve inside the 마켓패닉 account)
* Normal after 1.6.5: the 마켓패닉 screen lists the trend sleeve's positions (rule "트렌드") and fills next to 패닉 / 상대 저평가 and sums them in one number; a sleeve candidate can be refused with the observation reasons `MT_V164_CAP` (12 positions open over all sleeves), `MT_V164_HELD` (the coin is held by another sleeve), `MT_V164_CASH`, `MT_V164_TOO_SMALL`; the buy amount is 10 % of the account equity (not seed / max positions). The coin MarketTrend list entry is gone from the dashboard; its older positions stay in the holdings list. DEVICE_VERIFIED=false.

## 1.6.4 (the coin MarketTrend watch loop stops counting the seconds after a candle boundary)
* The ~3,000 `OPERATIONAL_WATCH_HISTORY_MISSING` rows a day since 11-21 were the few seconds (median 4-9 s, 94-100 % within 60 s) between a candle boundary and the closed candle reaching the history; they were not a month-long block of buys (the MarketTrend bought 13 times 12-04 .. 12-10; the stop since 12-10 19:26 was the missing tick size, 1.6.2).
* Normal after 1.6.4: that reason is rare (a hole more than 90 s into a bar is still recorded). DEVICE_VERIFIED=false.

## 1.6.3 (the delisted-market guard reaches the swap / 마켓패닉 readers)
* Normal after 1.6.3: unchanged behaviour; a held or tracked coin that Upbit delists no longer makes the swap / 마켓패닉 price batches fail (the swap loop used to back off 60 s .. 900 s on such a failure). A market that Upbit still lists is never put on the dead list by a 404; one failing batch costs at most 24 requests. DEVICE_VERIFIED=false.

## 1.6.2 (a delisted market no longer blinds the coin feed)
* The error behind "no new coin buy since 12-10": Upbit delisted KRW-CPOOL on 12-09; the vendor feed still tracked it (7 days after a sale) and every batched `orderbook/instruments` / `orderbook` request answered 404, so NO tick size was known (MA scan "inspected 0 of 69 · 호가단위 미수신", ~350 scans a day) and `UPBIT_PUBLIC_API ... 404` filled the issue table (4,407 since 12-10).
* Normal after 1.6.2: the 404 issues stop; the first scan after the start still shows a few `UPBIT_PUBLIC_API` 404 rows until the dead market is found (once), `coin/upbit_dead_markets.json` lists it, the MA scan inspects the coins again and `UP_RULE_*` reasons return. NOT claimed fixed: the coin MarketTrend `OPERATIONAL_WATCH_HISTORY_MISSING` (~3,000 a day since 11-21) - check the next export. A late first scan (the app started > 2 h after the daily close) still creates no 마켓패닉 order (design): MANTRA (12-11) was such a case. DEVICE_VERIFIED=false.

## 1.6.1 (마켓패닉 third sleeve: the gated coin MarketTrend)
* Normal after 1.6.1: coin MarketTrend candidates are refused with the observation reasons `MT_V161_BTC_24H`, `MT_V161_STOP_DISTANCE`, `MT_V161_DROP_72H`, `MT_V161_DATA_*` (BTC feed, lookback history or the hourly record missing) almost all the time - it buys only in a falling market (BTC 24 h <= -2.76 %) on a deeply pulled-back coin; the 5m / day frames never buy. A bought position sells ALL at the first target or after 48 hours (reason MT_TP1 with 100 %, or MT1118_HOLD_DEADLINE). The coin MarketTrend shows on the dashboard again. DEVICE_VERIFIED=false.

## 1.6.0 (integrated line follows the headline + weekday section of the daily tab)
* Normal after 1.6.0: the integrated realized-profit line on the dashboard ends at the same number as the headline (a strategy hidden from the dashboard - coin MarketTrend since 1.5.9, the retired reference-bar strategies - is in neither). The "일별수익" tab shows, under the calendar, trades and return per weekday of the BUY for stock and coin apart (a Monday buy sold on Wednesday counts on Monday; rate = profit / cost of the sold quantity; positions whose BUY row is not loaded are skipped). DEVICE_VERIFIED=false.

## 1.5.9 (마켓패닉 replaces the coin MarketTrend entries + market-low record)
* Normal after 1.5.9: the coin MarketTrend shows no new waiting orders or entries (coin positions it already holds are sold by their old rules); a new strategy `마켓패닉` appears in the coin list (one daily scan after 09:03 KST, resting limit orders of the 패닉 sleeve for the next day, about 50 entries a year in the replay, many days with nothing to do). The first scan after the update reads up to 800 daily candles for 100 coins (about one minute, then only the missing days).
* `coin/bottom/bottom_record.sqlite3` grows by about 25 small rows a day (hourly snapshot, every 10 minutes while BTC falls fast, one daily row) and is read by no decision. Missing fields (None) mean a public request failed. DEVICE_VERIFIED=false.
* Watch for: `panic_status.json` / `bottom_status.json` in coin/panic and coin/bottom (alive, last scan, last error); `START_FAILED` there means the thread did not start.

## 1.5.8 (coin MA bear gate)
* Normal after 1.5.8: coin MA 30m / 60m candidates are often refused with the observation reasons `MA_V158_GATE_BTC_REGIME`, `MA_V158_GATE_BTC_24H`, `MA_V158_GATE_COIN_RANGE`, `MA_V158_GATE_STOP_DISTANCE` (only a deeply bearish BTC lets them through); `MA_V158_GATE_DATA_*` means BTC or the coin history was missing / stale (the entry is blocked, not delayed); a gated position can end with `MA_V158_NO_FIRST_TARGET_24H` or `MA_V158_UP_AFTER_FIRST_ENTRY_PLUS_3`.
* 5m and day coin MA, stock MA and every other strategy are unchanged. DEVICE_VERIFIED=false.

## 1.7.0 (screens, names, late scan, recovery)
* Fixed: the 스와핑 / 마켓패닉 screens read the reference-bar (기준봉) ledger because `ledger(coin, swap|panic)` only special-cased the virtual shorts; they now read `coin.swap` / `coin.panic` (own hub ledgers). The 마켓패닉 buy-wait (KITE) and the 스와핑 buy-waits appear.
* Names: a main-strategy buy is named by the MAIN strategy (`스와핑`, `마켓패닉`), a filler buy `채움(스와핑)` / `채움(마켓패닉)`. Coin rows show the Korean name (Upbit `korean_name`, cached in `coin/upbit_korean_names.json`); stock rows with only the ticker code get the stock name learned from other rows (`stock/stock_names.json`).
* 마켓패닉 late scan: a scan up to 20 h after the daily close still places the PANIC limit order, valid the whole NEXT day (no fill from hours before it existed), 5 % under the real open.
* Recovery: the service notification opens the app on tap; after an engine-hang restart a loud notice "엔진이 멈춰 다시 시작했습니다 · 눌러서 화면 열기" is posted once per restart.
* Link: `LINK_DOWN` carries `upbit_rest=ok:<ms>|err:<kind>` (one public Upbit call) - `ok` while the app feed is down means the app's own live feed stood still, not Upbit.
* Watch for: names stay English only until the first Upbit name fetch succeeds; DEVICE_VERIFIED=false.

## 1.7.1
* Fixed: the price age of 스와핑 / 마켓패닉 positions showed "498706시간 전" (the hub passed seconds, the screen takes milliseconds). Normal now: "N초 전" / "N분 전".

## 1.7.2
* Names beside the coin: 스와핑(롱) / 스와핑(숏) / 스와핑(채움), 마켓패닉(롱) / 마켓패닉(채움) in holdings, history and buy-wait, also for trades closed before (the name is derived from the stored side). Candidate numbers and the sleeve names stay only in the entry reason.

## 1.7.3
* Trade detail: the reference-bar/D-day/buy-day cell, the judgement-score cell and the realized-return cell are gone; the buy/sell basis is written out in full (reason + prices) under the strip.
* 스와핑 / 마켓패닉 sales (Upbit longs and fillers) start a post-sale observation in the existing post-exit store (strategy swap / panic, frame day); the Bybit short is not observed. Normal: the observation shows after the first quotes arrive.

## 1.7.4
* 금고: the 20 % of a positive month profit that 스와핑 sets aside (a loss month is made good from it) is shown as 금고 on the strategy dashboard and as a third part (확정 / 보유 / 금고) on the integrated dashboard; 확정 no longer contains it, the total (확정 + 보유 + 금고) is unchanged.

## 1.7.5
* The trade detail answers for 스와핑 / 마켓패닉 rows: the buy / sell basis carries the numbers kept in the ledger (RSI(2), limit and fill price, MA5 exit, result %, hold days) and the post-sale observation of 1.7.3 can be read now. Indicator values of the buy bar for the vendor strategies (stock AT/close/GMO, coin MA/trend) are NOT recorded yet.

## 1.7.6
* Times: a 3-day / 10-day / 14-day / 30-day TIME exit of 스와핑 / 마켓패닉 is labelled with the close of the exit-day candle (+24 h), so candidate 6 reads 72 h instead of 48 h; the MA5 exits are unchanged. Every time of the daily-bar strategies is a 09:00 KST candle boundary - a limit fill inside a day has no intraday time.
* Integrated card: 확정 / 보유 / 금고 labels on one line, no round icon.

## 1.7.7
* Real times: the buy and sell instants of every 스와핑 / 마켓패닉 leg are recorded (swap_positions.entry_at / exit_at). A limit buy = the first 5-minute candle of the fill day that traded 0.4 % through the limit; a market buy (REL) = the moment of the scan; exits decided on a close = the next open, close exits = the close, a trailing exit = the first 5-minute candle that reached the trail level. The hold on the screen and in the basis text is from the real buy to the real sell, in hours. Older trades are filled in 3 per pass; until then the row says "실제 시각 확인 중".

## 1.7.8
* Indicator numbers: a thread of its own (`buy_indicators_v178`) reads the new executions of the coin MA and coin MarketTrend ledgers and stores RSI(14), RSI(2), MA5/10/20/60/120 (+ slope), Bollinger(20,1.5) and the signal bar OHLC from the public Upbit candles ending at the signal bar (coin/indicators/buy_indicators.sqlite3). The trade detail appends the line "지표 수치 · ..." to the basis. Normal: rows of trades made before the update are filled in 4 per pass (2 min); stocks (AT, close, GMO, stock MA) have NO such numbers yet.

## 1.7.9
* The indicator recorder (1.7.8) reads the coin MA ledger only; the coin MarketTrend is replaced by 마켓패닉 and is not recorded (R36).

## 1.8.0
* 강제매도 of a 스와핑 / 마켓패닉 holding: the button is back on the holding card (whole position only); the sale uses the real book (Upbit best bid, Bybit last) with market slippage, is recorded as 강제매도(사용자 확인) with the real instant. No real order exists.
* Stock numbers (AT, close, stock MA): a night job writes RSI / MA / Bollinger of the buy and sell bar into stock/indicators/buy_indicators.sqlite3, only outside weekdays 07:55-20:05 KST, 40 trades a night, through the shared Kiwoom rate gate. The ledger columns are detected; what cannot be found is listed in stock/indicators/buy_indicators_status.json (report). Normal: a stock trade shows its numbers the morning after its buy.
* Coin MA empty lists (buy-wait / holdings) show one line: BTC against its 50-day average, BTC 24 h and the rejection reasons of the last hour.
* R37 answer contract (docs/artitrade/ANSWER_CHECKLIST.md).

## 1.8.1
* Coin MA signal audit: every 30 min the engine's own base rule is replayed on the last 3 hours of the 50 most traded coins; the empty coin MA lists show "규칙상 MA 신호 봉 N건 · 앱이 판정한 건 M건 · 판정 못 한 건 K건" (the rejection reasons stay). The missed bars are in coin/ma/ma_signal_audit.json. Normal: K = 0 once the tick-size (1.6.2) and lock (1.6.6) fixes hold; K > 0 on liquid coins means the engine did not judge a signal bar and is the next defect to trace.

## 1.8.2
* The BTC feed of the coin MA gate starts with the app (it started at the first signal and that signal was blocked by GATE_DATA_BTC_MISSING); an empty feed is refreshed once inside the first evaluation. Normal: the coin MA line shows the BTC numbers within a minute of the start. A "0 signal bars in 3 hours" count is a real market state (no MA turn in the 50 top coins).

## 1.8.3
* Moving the ledger to another device: 설정(우측 위 아이콘) > 관리 > "전체 원장 백업" writes the split ZIP set to a folder you choose; on the NEW install 설정 > 관리 > "원장 가져오기" reads that folder, verifies every fragment (SHA-256), refuses an install that already has trades, keeps its own folder as ARTITRADE_PHONE_MAIN_V070.before_import_<time> and restarts. API keys are not in the backup. Normal after the import: the ledger guards write a new baseline witness at the first start.

## 1.8.4 (2026-12-13) 원장 가져오기: 기록이 있는 앱은 확인 후 보관하고 교체
- 증상: MuMu 에뮬레이터에 1.8.3을 설치하고 엔진이 돈 뒤 원장 가져오기를 누르면 `LIVE_LEDGER_HAS_TRADES_NOT_OVERWRITTEN`으로 멈춤. 백업 읽기는 통과했고 마지막 안전장치가 막은 것.
- 원인: 1.8.3은 체결 기록이 하나라도 있으면 무조건 거절. 에뮬레이터는 설치 직후 엔진이 돌아 기록이 생겨 가져오기가 불가능.
- 수정: 거절 사유가 나오면 확인창을 띄우고, "보관 후 가져오기"를 누르면 기존 폴더를 삭제하지 않고 `.before_import_<시각>`으로 옮긴 뒤 백업 원장을 복원. 기본은 여전히 거절.
- 정상: 폰에서는 기록이 있으면 확인창이 먼저 뜬다. 에뮬레이터에서 새로 생긴 기록은 보관 폴더에 남는다.

## 1.8.5 (2026-12-13) 수급매매 기록이 키움 엔진 없이도 복원된 원장에서 보임
- 증상: 에뮬레이터(MuMu)에 원장을 가져온 뒤 수급매매 보유종목·체결이력이 비어 있음.
- 원인: 수급매매 화면은 키움 주식 엔진(GMOService)이 켜져 있을 때만 값을 받는다. 키 없이 켠 기기에는 엔진이 없어 "엔진 준비 안 됨" 자리표시만 나오고, 옛 파일은 일부러 읽지 않았다. 백업과 가져오기는 파일을 다 복원했다.
- 수정: 엔진이 없고 에폭 마커가 COMMITTED이면 복원된 `PROJECTGMO_V1.0_account_state.json`의 보유·체결·매수대기를 읽기 전용으로 보여 준다. 엔진이 켜지면 엔진이 유일한 출처.
- 같은 원인(미수정): 종가베팅·주식 MA·주식 마켓트렌드 지갑은 같은 주식 엔진 저장소로 읽어서 키움 키 없이는 비어 보인다.

## 1.8.6 (2026-12-13) 주식 AT·주식 MA 기록이 키움 엔진 없이도 복원된 원장에서 보임
- 증상: 에뮬레이터에 원장을 가져온 뒤 주식 전략의 보유·체결이 비어 보임(1.8.5는 수급매매만 고침).
- 원인: 주식 AT·MA 화면도 키움 주식 엔진이 있어야 값을 만들었다. 종가베팅은 자기 DB(`stock/close/AT_CLOSE_PAPER.sqlite3`)를 직접 읽어서 원래 영향이 없었다.
- 수정: 엔진이 없고 에폭 마커가 COMMITTED이면 실제 화면 빌더(`_stock_at_v19_full`, `_stock_ma_full`)를 복원된 DB 위에서 읽기 전용으로 돌린다. MA는 읽기 전용 스위치로 증거 행 기록을 하지 않는다.
- 현재가: 주식 시세는 키움 연결(키)이 있어야 갱신된다. 복원 화면의 현재가는 저장된 마지막 값이거나 비어 있다.
- 미수정: 주식 마켓트렌드 지갑(별도 저장소).

## 1.8.7 (2026-12-14) 수급매매 복원 읽기를 가볍게 + 결과 기록
- 증상: 1.8.6로 가져온 뒤에도 수급매매가 안 보인다는 오너 보고. 같이 받은 코인 오류이력 1214(1.8.6, 18개 파트)에는 주식 파일이 없어 수급매매 원인은 그 자료로 볼 수 없었다.
- 수정: 복원 읽기는 계좌 JSON(`PROJECTGMO_V1.0_account_state.json`)만 읽는다(연구 DB·3000행 조인 생략). 복원 화면(수급매매, 주식 AT, 주식 MA)마다 `stock/restored_view_status_v187.json`에 `SHOWN`(건수)/`NOT_SHOWN`/`ERROR`(예외)를 남긴다. 다음 주식 오류이력에서 원인을 바로 읽는다.
- 1214 코인 오류이력에서 확인한 것: (1) 12-13 23:18~23:21 `OperationalError: unable to open database file` 95건 = 원장 교체(가져오기) 순간 서비스 감시 루프가 돌던 일시 오류, 이후 없음. (2) `mserver_monitor` 127.0.0.1:8765 26건 = 알려진 정상(MSERVER 미설치). (3) `LINK_DOWN cause=upbit` 업비트 REST는 정상이고 시세 수신이 끊김 12회(모두 복구). (4) 12-14 00:00 엔진 하트비트 150초 정지 후 복구. (5) 앱 종료 2회 `USER_REQUESTED_OR_BATTERY_MANAGER`(배터리=OPTIMIZED 상태).

## 1.8.8 (2026-12-14) 원장 가져오기 직후 프로세스 즉시 종료
- 증상: 에뮬레이터에 원장을 가져와도 수급매매가 비어 있음(1.8.5~1.8.7의 복원 읽기가 있어도).
- 원인(12-14 주식 오류이력): 복원된 폴더에 폰의 `PRE_LEDGER_FIX_V146`(보유 1건) 등이 있는데 본 상태 `PROJECTGMO_V1.0_account_state.json`은 보유 0건·현금 2,000,000원이고 audit에 `PAPER_LEDGER_RESET_V116`(12-13 21:52, 가져오기 전 첫 시작)이 있었다. 가져오기 뒤에도 앱이 살아 있어(확인 버튼을 누를 때까지) 그 프로세스의 수급매매 엔진이 메모리의 빈 계좌를 복원 파일 위에 다시 저장했다. 코인 원장은 거래마다 열고 닫아서 살아남았다.
- 수정: 폴더를 바꾼 직후 프로세스를 종료하고, 결과 알림은 다음 시작 때 보여 준다. 오너는 1.8.8로 가져오기를 한 번 더 해야 한다(폰 백업에는 진짜 수급매매 상태가 그대로 있다).
- 1.8.5~1.8.7(복원 읽기)은 엔진이 꺼진 기기에서만 의미가 있고, 이번 증상의 원인은 아니었다.

### 12-14 내보내기 분석: 코인 MA 미매수 원인 (오류이력 1214 코인, 앱 1.8.6)
- 마지막 매수 12-10 15:29, 마지막 후보 12-10 17:29(그 뒤 `MA_REGIME_NO_NEW_BUY_V0290` 1회, 큐 거절 1회).
- **12-10 19:00 ~ 12-13 09:32(약 62시간)**: 모든 시간봉·모든 코인 판정이 `TICK_UNAVAILABLE`(INSUFFICIENT, 하루 약 27,000건) = 검증된 체결을 하나도 못 받음. 같은 시기 `MA_V014_HELD_EXIT_BLOCK ... NATIVE_BOOK_PROCESSING_TIMEOUT` 654건(12-10 00:18 ~ 12-11 08:27). 호가·체결 처리 스레드가 멈춘 상태로 보이며 앱을 다시 켠 12-13 오전에 풀렸다. 규칙을 충족해도 매수 불가였던 구간.
- 12-13 10:00 이후: 전부 `NL1118_OLD_COMPLETED_MA_SCAN_RETIRED`(이미 지난 봉이라 대상 아님, 정상 거절). 신호 자체가 없었다. 23:45 신호 재생(3시간)에는 규칙상 신호 1건(KRW-SANC 60분봉 23:00 마감)이 있었으나 판정되지 않았다(20:30~23:23 이 원장을 스캔하는 엔진이 없던 이전 공백과 겹침).
- 한계: 12-10 폰의 멈춤 원인은 이 내보내기(에뮬레이터 구간 오류만 보존)에 없다. 12-10 19:00 부근 폰의 오류이력이 필요하다.

## 1.8.9 (2026-12-14) 원장 가져오기: 수급매매만 복원 + 한 번만 도는 초기화의 완료 표시
- 이유: 에뮬레이터에 가져온 뒤 쌓인 기록이 있으면 전체 교체가 그 기록을 보관 폴더로 숨긴다. 12-14 내보내기(00:02 코인, 00:37 주식)에는 첫 가져오기(23:21) 이후 체결·보유가 없었다(기록 최대 시각이 전부 폰 시절). 잃은 것은 메모리의 빈 계좌가 덮어쓴 수급매매 계좌뿐이다.
- 수정 1: "이 앱에 이미 기록이 있습니다" 창에 **수급매매만 복원(권장)** 추가. 백업의 `PROJECTGMO_V1.0_account_state.json`·`gmo_held_lane_v0550.json`만 넣고 나머지는 그대로. 바뀌는 파일은 `files/ARTITRADE_GMO_BEFORE_IMPORT_<시각>/`에 먼저 복사. 끝나면 앱이 꺼진다(1.8.8).
- 수정 2: 한 번만 도는 초기화 6종(`ledger_reset_v114`, GMO v116, `v0130`, `v0140`, `v0150`, `legacy_purge_v012`)의 완료 파일은 `files/`(원장 폴더 밖)에 있어 백업에 안 들어간다. 새로 깐 앱에서 가져오면 첫 시작이 이 초기화를 다시 돌려 가져온 지갑·수급매매 계좌를 시드로 되돌릴 수 있었다. 가져올 때 없는 완료 파일을 만든다(cfg 정리 v015는 기준 증인이 필요해 제외).

### 1.8.9 주말 통합봉 보완(all_venue_complete) 정지 수정
- 증상(12-14 주식 내보내기): `stock/offhours_al_v0600.json`의 2026-12-11이 `done 495/662, requests 6000, finished false`로 12-12 07:53 이후 로그가 없다. 다른 보완 작업(`offhours_v0590`, `blocked_day_repair`, `after_hours_bars`)은 12-12에 정상 완료.
- 원인: 하루 요청 상한이 6000 고정인데 주말 창은 쪽수가 6이라 종목당 5분·30분 2프레임 x 6쪽 = 12건, 662종목이면 7,944건. 6000에서 루프가 첫 종목 전에 끊겨 남은 종목(167개)이 영원히 남고 그날은 끝나지 못한다. 평일(종목당 4건, 2,648건)은 상한에 닿지 않는다.
- 수정: 상한을 종목 목록 두 번 훑는 양(`종목수 x 프레임 x 쪽수 x 2`, 최소 6000)으로. 12-11의 남은 167종목은 최신 거래일만 처리하므로 다시 돌지 않는다.
- 수급매매 계좌와는 무관하다(수급매매 비는 원인은 1.8.8의 덮어쓰기).

### 12-14 내보내기 분석 (주식 오류이력 102817, 앱 1.8.x 에뮬레이터): 수급매매 1차 매도
- 수급매매 계좌: 보유 1(HD건설기계 267270, 매수 12-08 81,400원 4주, 1차 목표 4% = TP4, 점수 60), 현금 1,758,869원, 실현 3,106원. 12-08 09:20 매수 이후 12-13까지 최고가 84,400원(<84,700원)이라 이전에는 닿은 적 없음.
- **1차 매도는 체결됨**: 12-14 09:01:48 `RESTING_TP_FILL_V0560` 1주 @84,700원(매수가 +4.05%, 순 3,106원), 당시 시세 84,900원. 첫 고가봉은 오늘 09:00 5분봉(고가 86,800원 = +6.6%). 1차 매도량 = 총 4주의 20%(0.8) → 최소 1주.
- 1차 목표는 점수 구간에 따라 4/5/7%이고 이 종목은 4%라 5%에 닿기 전에 이미 체결됐다.
- 시세 입력은 정상(feed_health 지연 p95 7~13ms, 최대 0.8초). `STALE_QUOTE_IGNORED`(3~35초 묵은 호가)는 거래가 드문 시각의 정상 폐기.
- 잠재 결함(오늘 결과는 안 바뀜): 남은 3주의 `protected_peak`가 84,900원인데 실제 고가는 86,800원(09:02), 86,400원 체결(09:11)이 엔진에 전달되지 않았다(홀드 레인 19건 중 6건만 엔진 호출). 고점 -3% 기준이 낮게 잡힌다(참: 86,800원 기준 84,196원, 기록 기준 82,353원 → 실제는 진입가+2% 바닥 83,028원이 먼저).
- 통합전략 (0.4.3): a 통합전략 limit order whose account has no free slot or money stays "대기" until 09:00 KST and then expires - normal (before: refused at the touch). "장중 +60% 급등으로 비상 정리" is a new exit reason of the three shorts.
- 0.4.4 (2027-01-02): held stocks are always quoted; candles of stocks waiting for a buy are asked for first; stock names instead of codes; 통합전략 is called 유니파이드 전략 (UNIF); one position = one trade in the counts; research, AI and score-compare screens removed (recording goes on). 실전 0.0.1: same source, own data folder, coins only - "키움 · 꺼 둠" is normal there.
