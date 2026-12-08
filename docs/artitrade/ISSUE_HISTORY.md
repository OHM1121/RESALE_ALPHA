# ARTITRADE — Versioned issue register

The **GitHub Issues tab** is the version-by-version expandable issue history. [Open ARTITRADE issue tab](https://github.com/OHM1121/RESALE_ALPHA/issues?q=is%3Aissue+ARTITRADE). Each issue records observations, dependency impact, root cause, fix commit and validation level. This markdown is the quick index; the machine source is [version_issues.json](version_issues.json).

| Issue | Found | Function / failure | Status as of 2026-11-19 |
|---|---|---|---|
| [#53](https://github.com/OHM1121/RESALE_ALPHA/issues/53) | 0.0.5 | `for_ui` lost across 6 hub wrappers; repeated snapshot TypeError | 0.0.6 signed APK / CI pass; device unverified |
| [#54](https://github.com/OHM1121/RESALE_ALPHA/issues/54) | 0.0.5 | Chaquopy missing IANA KST in daily backup/AT | 0.0.6 signed APK / CI pass; device unverified |
| [#55](https://github.com/OHM1121/RESALE_ALPHA/issues/55) | 0.0.5 | GMO empty ledger wrongly shown as corruption | 0.0.6 signed APK / CI pass; device unverified |
| [#56](https://github.com/OHM1121/RESALE_ALPHA/issues/56) | 0.0.5 | Coin MA missing `high` caused process-book aborts | 0.0.6 source guard had a cross-strategy false block; #67 addresses regression |
| [#57](https://github.com/OHM1121/RESALE_ALPHA/issues/57) | 0.0.5 | Stock MA per-tick queue pressure | 0.0.6 signed APK / CI pass; device unverified |
| [#58](https://github.com/OHM1121/RESALE_ALPHA/issues/58) | 0.0.5 | Kiwoom DNS unavailable / official bar repair retry cascade | OPEN - environmental proof missing |
| [#59](https://github.com/OHM1121/RESALE_ALPHA/issues/59) | 0.0.5 | Upbit WS queue pressure / stale book | OPEN - unresolved |
| [#60](https://github.com/OHM1121/RESALE_ALPHA/issues/60) | 0.0.5 | End-to-end stock/coin strategy startup / buy / sell | OPEN - on-device evidence missing |
| [#61](https://github.com/OHM1121/RESALE_ALPHA/issues/61) | 0.0.6 | Retire MarketTrend 5m across markets | CI passed; on-device unverified |
| [#62](https://github.com/OHM1121/RESALE_ALPHA/issues/62) | 0.0.3 → 0.0.4 | Historic restart/quote/fill recovery handoff | Historical CI reported; device unverified |
| [#63](https://github.com/OHM1121/RESALE_ALPHA/issues/63) | 0.0.4 → 0.0.5 | UI score-plane and empty-wallet handoff | Historical CI reported; device unverified |
| [#65](https://github.com/OHM1121/RESALE_ALPHA/issues/65) | 0.0.5 → 0.0.6 | Same-signer in-place update and root-cause release candidate | Signed CI 44438752719 passed; device unverified |

| [#67](https://github.com/OHM1121/RESALE_ALPHA/issues/67) | 0.0.6 → unreleased | Coin MA special 5m source provenance confused with reference OHLC | Source fixed; device unverified |
| [#68](https://github.com/OHM1121/RESALE_ALPHA/issues/68) | 0.0.6 → unreleased | GMO 07:58 preopen monopolizes shared Kiwoom subscriptions | Source fixed; device unverified |
| [#69](https://github.com/OHM1121/RESALE_ALPHA/issues/69) | 0.0.6 → unreleased | CLOSE research DONE on a stale or future quote | Source fixed; device unverified |
| [#70](https://github.com/OHM1121/RESALE_ALPHA/issues/70) | 0.0.6 → unreleased | Duplicate Runtime.start creates duplicate Trend/PostExit/Recovery owners | Source fixed; device unverified |
| [#71](https://github.com/OHM1121/RESALE_ALPHA/issues/71) | 0.0.6 | AT official higher-frame DNS exceptions do not schedule retry | OPEN - source/core fix pending |
| [#72](https://github.com/OHM1121/RESALE_ALPHA/issues/72) | 0.0.6 → unreleased | Trend shared position dictionaries lack one locking contract | Source fixed; device unverified |
| [#73](https://github.com/OHM1121/RESALE_ALPHA/issues/73) | historical | Old v067 MA expectations contradict NEW LEGACY(11.18), 8 pre-existing failures | OPEN - baseline/policy review |

| [#75](https://github.com/OHM1121/RESALE_ALPHA/issues/75) | 0.0.6 → 0.0.7 | Same-signer stock/coin cross-strategy test APK | Signed CI passed; device unverified |

| [#140](https://github.com/OHM1121/RESALE_ALPHA/issues/140) | 0.2.5 → 0.2.6 | Stock MA / MarketTrend never reached a BUY decision (rotating 200-slot subscriptions, live-print-only RSI watch start) | 0.2.6 CI verified (run 44982710034); device unverified |
| [#141](https://github.com/OHM1121/RESALE_ALPHA/issues/141) | 0.2.6 → 0.2.8 | Overnight EWY rules: AT/MA/Trend no buys 09:00-09:30 after <= -3 %, pre-emptive stop exits (0.2.7: from 08:00 NXT; 0.2.8 #143: only on <= -3 % nights), GMO D+1 EWY-adjusted ceiling | 0.2.6/0.2.7 CI verified; 0.2.8 source fixed; device unverified |

| [#142](https://github.com/OHM1121/RESALE_ALPHA/issues/142) | 0.2.7 | Stock close-betting realtime queue dropped frames older than 3 s under load; coalesced to the newest row per symbol/type | 0.2.7 CI verified (run 44983487732); device unverified |
| [#143](https://github.com/OHM1121/RESALE_ALPHA/issues/143) | 0.2.8 | Pre-emptive night-EWY stock exit only on nights <= -3 % (owner decision; was every down night) | 0.2.8 CI verified (run 44986172411); device unverified |
| [#144](https://github.com/OHM1121/RESALE_ALPHA/issues/144) | 0.2.9 | Sheet 11.22: market regime UP/DOWN/SIDEWAYS, MA/Trend regime sizing + no-new-buy, AT up-market exception, AT +20 % surge filter | 0.2.9 CI verified (run 44992329644); device unverified |
| [#145](https://github.com/OHM1121/RESALE_ALPHA/issues/145) | 0.3.0 | Regime judged on each bought symbol on its own timeframe (not KOSPI/BTC daily) | 0.3.0 CI verified (run 45017368198); device unverified |
| [#146](https://github.com/OHM1121/RESALE_ALPHA/issues/146) | 0.3.1 | Python engine froze 55 min with the app alive; UI-watchdog restarts could not run behind the synchronized bridge monitor; independent supervisor (dump 90 s, process restart 240 s) added | 0.3.1 CI verified (run 45019130055); device unverified; blocking lock not proven |
| [#147](https://github.com/OHM1121/RESALE_ALPHA/issues/147) | 0.3.2 | Supply-demand D candidates judged on D+1 over the D+1 intraday ranking (appeared a day late); pending card had no buy price and a wrong reason | 0.3.2 CI verified (run 45095721653); device unverified |
| [#148](https://github.com/OHM1121/RESALE_ALPHA/issues/148) | 0.3.3 | Read-only ledger view build (100-500 s) held the bridge monitor: heartbeat blocked, 6 supervisor restarts, Upbit ping timeouts; view moved off the monitor, duration-aware pacing, network-environment record | 0.3.3 CI verified (run 45097454974); device unverified |
| [#149](https://github.com/OHM1121/RESALE_ALPHA/issues/149) | 0.3.4 | Owner strategy change: coin GEN return-to-entry exit armed only after +1.5 %; coin GEN/MA/Trend buy reduced only when gain/loss <= 0.5 | 0.3.4 CI verified (run 45099481587); device unverified |
| [#150](https://github.com/OHM1121/RESALE_ALPHA/issues/150) | 0.3.5 | Owner: reward/risk buy size also for stock AT / MA / Trend; unverifiable lookback keeps the fixed amount | 0.3.5 CI verified (run 45101579398); device unverified |
| [#151](https://github.com/OHM1121/RESALE_ALPHA/issues/151) | 0.3.6 | KRX 0D quantity "0" dropped the book (AT 1 share, GMO 3 of 39); EWY night value lost on restart (GMO ceiling skipped); heartbeat waited on the coin ledger lock; MarketTrend daily RSI watch 4 days | 0.3.6 CI verified (run 45124443820); device unverified |

### State vocabulary
`REPORTED` / `LOG_CONFIRMED` / `ROOT_CAUSE_CONFIRMED` / `SOURCE_FIXED` / `CI_VERIFIED` / `DEVICE_VERIFIED` / `OPEN_UNVERIFIED` / `LATENT_UNOBSERVED` / `NON_ERROR_POLICY_BLOCK`. A defect cannot move to `DEVICE_VERIFIED` merely because a paper simulation or Java compile succeeds.

Raw device SQL and JSON exports are **not** committed to this public repository. No source log is ever reduced to fabricated buy/sell evidence.

### 0.0.6 update build (not phone certified)
- Signed source commit: `478b5d19bc186168b26b232ff5e149c3695d359e`
- Verified workflow: https://github.com/OHM1121/RESALE_ALPHA/actions/runs/44438752719
- Signed APK: `ARTITRADE_0.0.6.apk` (30,475,489 bytes), SHA256 `47e98de3457c544b23960553011afb2913459ca62ecf3142392d75a98f0de2c0`
- Unresolved environment/on-device incidents #58 #59 #60 remain OPEN, even after source CI. Never label these DEVICE_VERIFIED.

### 0.0.7 cross-strategy signed TEST APK (not phone certified)
- Package: `com.artitrade.unified.s21dex`; versionName `0.0.7`; versionCode `129`
- **Exact packaged source:** `901ce172f3c690e3f629915cff63d7f7a8611224`
- **GitHub Actions signed test:** https://github.com/OHM1121/RESALE_ALPHA/actions/runs/44443393545 — SUCCESS
- File: `ARTITRADE_0.0.7.apk` (30,475,505 bytes), SHA256 `f044f2aaef724982ba62827fbe0a0539b8e0ae0549a0524c963594506d532e59`
- Original signer SHA256 `37967ed67598f4137045db4a31b16e156993f6c7c88c9d93d0905b27d5f723c6` unchanged.
- Regression for GMO/CW/AT/Trend/MA cross-coupling and 8 PAPER engines, Java compile, original vendor source SHA, 29-node dependency graph: CI verified.
- **Still OPEN:** #58, #59, #60, #71, #73; testing on the actual Samsung phone is required. Do not reinitialize existing PAPER wallet or enable LIVE.

## #152 — 0.3.7 stock MA hook, reference stop, MarketTrend wording, entry context (2026-11-26)
Root cause: legacy `ma_v061` tick hook retired all v067 stock candidates (132/132 `MA_V061_BAD_OPEN_WINDOW`); stock MarketTrend had an overnight-gap history rejection and silent drops. Owner changes: reference stop = BUY price - bar range, "전환봉" wording, per-position RR + MA slopes. Status SOURCE_FIXED; CI pending; device UNVERIFIED. Open: remaining stock MarketTrend blocker (needs the next export), 1:1 analysis (needs the ledger analysis), NEW LEGACY workbook sheet.

## #153 — 0.3.8 second GMO holding missing from the integrated view (2026-11-27)
Root cause: all GMO positions have id -1, the integrated list key used the id. Fixed with position_uid/code in the key. SOURCE_FIXED; CI pending; device UNVERIFIED.

## #154 — 0.3.9 coin feed outage and saturated book worker (2026-11-27)
Outage 182 min: external network, automatic recovery, no app defect found. Book worker saturated (BOOK_STALE 98k, wait 3.7-22.6 s): cause unknown, measurement added in 0.3.9. SOURCE_FIXED (measurement); CI pending; device UNVERIFIED.

## #155 — 0.4.0 stock WebSocket drops and ledger gate long holds (2026-11-27)
211 disconnects in 8 days; ledger gate held up to 210 s; external DNS failures shared with the coin feed. Cause of the long holds unknown: measurement added (holder stack, scheduling lag, disconnect diagnostics). SOURCE_FIXED (measurement); CI pending; device UNVERIFIED.

## #156 — 0.4.1 GMO fills grouped by position; D+1 no-buy diagnosed (2026-11-27)
GMO fills had no stable identity (placeholder ids) and showed as separate cards: fixed by linking fills to the entry date and ignoring negative placeholder ids. The D+1 candidate was never evaluated at the open because the tick pipeline processed nothing for 20 minutes (ledger gate held by background repair): diagnosed, mitigation awaits the owner's decision. SOURCE_FIXED; CI pending; device UNVERIFIED.

Delivery: signed APK 0.4.1 built by CI run 45925586430 from source 5fe8a03 (SHA-256 42bdbeffe48adc2086595917dd53d35aeada1ca60a4362f9a4aa50a56d7f6414, signer unchanged). CI_VERIFIED only; DEVICE_VERIFIED=false. The first attempt (source e052202) failed in CI because the default flavor versionName in build.gradle duplicated 0.4.1; no app code was involved.

## #157 — 0.4.2 market-wide daily statistics recomputed under the ledger gate (2026-11-27)
Profile on the real stock database: 93 % of the higher-frame repair's gate hold was two research functions recomputed for every symbol and frame. They are now memoised (exact results, bounded lifetime, warmed on a read-only connection). Close betting was rejected with a stale order book in 76 of 77 evaluations; stock ticks expired (31 %). Whether this fixes stock MA / MarketTrend / close betting is unverified; the other long gate holders are still unexplained.

Delivery: signed APK 0.4.2 built by CI run 45927212554 from source 9ae92ba (SHA-256 75e3724c20ff702fc7f5e7ebec9d54c70064a99cde09651283d515fd61cba51d, signer unchanged). CI_VERIFIED only; DEVICE_VERIFIED=false.

## #158 — 0.4.3 owner workbook pink text: coin blocks, trend and score at the BUY (2026-11-27)
Coin reference bar: no buy at score +40 or more or at a negative score even when UP; coin MA: no buy under 3 months of listing or at +40 or more; coin MarketTrend: no buy at +40 or more. "Trend unverified" came from bars the app did not hold (regime fell back to SIDEWAYS); the completed candles before the BUY are now read once per symbol/frame/bar. Every BUY record carries the trend and the market score. MMT entry price checked against exchange candles (consistent). IRYS / CYBER exits explained (no return-to-entry exit in the MA rules; decision pending).

Delivery: signed APK 0.4.3 built by CI run 45933880939 from source 4c1621e (SHA-256 7cafc8e7c626ce7cfff507b80ea7800caeb74c5169c6856e370b22b6f2c141bd, signer unchanged). CI_VERIFIED only; DEVICE_VERIFIED=false.

Findings for the owner's two screenshots (2026-11-27, app 0.3.6 export): stock MA evaluations were skipped with MA_NO_FRESH_OBSERVED_TICK_IN_10_TO_2_SECOND_WINDOW (1000 of 1000 on 11-27 morning, about 99 percent per hour on 11-25/26); 5m bars per slot fell from 127 symbols (09:00) to 16 (09:25); stock bars are KRX regular session only while the owner's chart is the combined KRX+NXT view; stock MarketTrend is 30m/60m/day only (5m retired). Open decisions: combined KRX+NXT bars; coin MA return-to-entry exit.

## #159 — 0.4.4 stock bars on the combined KRX+NXT flow, stage 1 (2026-11-27)
Owner decided to move stock MA / MarketTrend / reference-bar bars to the combined flow and not to add a return-to-entry exit to coin MA. The app cannot assemble the combined flow from stored data and has never requested the broker's combined chart, so stage 1 only measures it (own database file, no behaviour change). 99 % of the stock MA 5m evaluations on 11-25..27 were skipped for lack of a fresh tick: a separate feed cause.

Delivery: signed APK 0.4.4 built by CI run 45934585009 from source 0919158 (SHA-256 4dde6258f87c4445ee58e109ba6a3d603ae68643ff4809a254ba5663bfa277a1, signer unchanged). CI_VERIFIED only; DEVICE_VERIFIED=false.

## #160 — 0.4.5 stock tick feed dead for most of every session; supply-demand BUY 3 of 39 (2026-11-27)
Why earlier fixes did not hold: each shortened one consumer or queue; none separated the real-time reader from the ~10 background analytics threads (shared GIL and ledger gate), none shortened the reconnect pause (60 s after every ping-timeout socket), and the feed counters were never exported. Now: 3 s reconnect after a healthy socket drops, bounded background yield under pressure, one feed-health line per minute. The 11-23 supply-demand case (3 of 39 shares): every 0D book was rejected all day (zero KRX ask quantity), so only the 10 percent print proxy could fill (1 share per print) from 10:44; fixed in 0.3.6 and confirmed valid from 08:50 on 11-26.

## #161 — 0.4.6 UI snapshots off the trading gate; D+1 order from a fresh 0D book (2026-11-27)
First export with the holder stacks: 22 of 60 gate holds >= 5 s were the screen refresh (display-only SELECTs under the trading gate), 36 the higher-frame repair. UI snapshots now read without the gate. The Doosan Bobcat D+1 candidate (11-26) was never ordered because the preplan reacted only to 0B prints (about 10 per hour were delivered) although the ask was below the ceiling from 09:00; the order is now placed from a fresh valid 0D book, fills unchanged.

Delivery: signed APK 0.4.5 (CI run 45950245922, source 139ce45, SHA-256 666b8e8d4bd37b40e15af212c747bc609b4b0d99bbb5f2ef9054dab4095b6f00) and signed APK 0.4.6 (CI run 45951350165, source 0088a38, SHA-256 18ca600ca334e367ea72410b8c1fbcdcd1bb03d88228d9d3c756326c826373df), signer unchanged. CI_VERIFIED only; DEVICE_VERIFIED=false.

## #162 — 0.4.7 supply-demand end-to-end simulation, double matching of one print, consistent UI snapshot (2026-11-27)
The owner asked whether the path candidate -> waiting -> buy candidate -> real buy can be checked without the ledger. A synthetic candidate driven through the real GMO service (ui_tests/sim_gmo_d1_v0470.py) showed that the displayed ask size of one print was matched twice (a book of 3 shares filled 6) and reproduced the Doosan Bobcat case (no order without a 0B print before 0.4.6). Fixed: each print is matched once. The UI read-only snapshot is now one read transaction. Not fixed and stated: one 0D snapshot can be reused by several prints, (the 10 percent print proxy runs only when no size is shown or the book is older than 3 s; corrected in 0.4.8, issue #163). CI_VERIFIED only after the build; DEVICE_VERIFIED=false.

Delivery: signed APK 0.4.7 (CI run 45953023938, source a6186d5, SHA-256 4a8f4f52ea87c23e61341c1d2fdd6a9930c0320310d416a8fb2ee7d3e815f7d6), signer unchanged. CI_VERIFIED only; DEVICE_VERIFIED=false.

## #163 — 0.4.8 GMO PAPER matcher: displayed size of one 0D snapshot taken once (2026-11-27)
Measured with the real service and a virtual candidate: six prints on one 5-share book filled 30 shares; with four prints per 5-second book the per-stock budget was reached in 20 s instead of the 95 s the displayed liquidity supports. Fixed by subtracting the shares already taken from the snapshot (BUY ask and SELL bid) before the original matcher runs. Rejected: a print-volume cap (starves thin names such as the 11-26 Doosan Bobcat case), editing the vendor matcher (engine hash). Unchanged on purpose: fills are sized by the displayed size, not the print volume. The 0.4.7 wording about the 10 percent proxy after exhaustion was inaccurate and is corrected: the proxy runs only when no size is shown or the book is older than 3 s. CI_VERIFIED only after the build; DEVICE_VERIFIED=false.

Delivery: signed APK 0.4.8 (CI run 45954094562, source 1067c58, SHA-256 215096625c9d15476e98c1bd35d1bb8da51f87d5fe4f02915272320713367128), signer unchanged. CI_VERIFIED only; DEVICE_VERIFIED=false.

## #164 — 0.4.9 supply-demand PAPER BUY from two consecutive fresh 0D snapshots (2026-11-27)
Owner decision (policy conflict recorded in USER_ACTIVE_POLICY): allow a fill from displayed liquidity when the quantity is still there at "execution time". Implemented as a confirmation on the next fresh book (1-60 s). Limits stated: it does not solve the 11-26 Doosan Bobcat case (snapshots minutes apart, ask at the ceiling; only a single-snapshot immediate fill reproduces a real 09:00:18 fill but has no phantom protection); the gaps are assumptions; thin symbols cannot separate "unchanged" from a feed gap. CI_VERIFIED only after the build; DEVICE_VERIFIED=false.

Delivery: signed APK 0.4.9 (CI run 45955187149, source 2210f60, SHA-256 9bd44c9e204a71773da04c6d00fba20f6d1657905797036d381c15623f1c9860), signer unchanged. CI_VERIFIED only; DEVICE_VERIFIED=false.

## #165 — 0.5.0 paper fills follow the real-trading process (2026-11-27)
Owner rule R15: paper-only conservatism without a real reason is removed; nothing a real order could not do may be written. Audited the fill models (REAL_PARITY_AUDIT.md). Changed: whole displayed best ask / bid size takeable in the stock paper wallets (was 50 %); GMO paper fills at the displayed price (was one tick + 0.05 % worse). Kept: 3 s freshness, order limit, fees, tax, wallet / budget limits, the cross-wallet sharing of one snapshot, the resting-order and print proxies (listed). Open and listed, not changed: order latency, the sell-floor cancel, `ARTITRADE_REAL_MODE` blocking the D+1 plan (to verify before the real switch), Upbit / MA / MarketTrend wallet fills (not audited yet). Paper results of 0.5.0 are not comparable with earlier versions. CI_VERIFIED only after the build; DEVICE_VERIFIED=false.

Delivery: signed APK 0.5.0 (CI run 45955971640, source 005762f, SHA-256 cb51794586595f7ba002f9de6b46aa6b8e65bd8298ee657e79638b645e14f82c), signer unchanged. CI_VERIFIED only; DEVICE_VERIFIED=false.

## #166 — 0.5.1 supply-demand D+1 entry is a three-rung split BUY decided before the open (2026-11-27)
Owner decision (policy conflict recorded in USER_ACTIVE_POLICY): the single "first ask + 2 ticks" order and its three ceiling scenarios are replaced by rungs at the buy-condition price (30 %), 1 % below (35 %) and 2 % below that (35 %, the owner's 40 % would make 105 %), computed after the EWY change and before the NXT open and recorded; a rung is bought when the price comes to it; a gap down past every rung discards the plan and buys everything at the current price; no chase or top-up; no buy after D+1; one position id; a new order only after the earlier one is confirmed cancelled. Limits stated: a rising stock fills only rung 1; no queue proof for a resting rung; the official-open branch of the former rule is not available before the open; `ARTITRADE_REAL_MODE=1` still stops this plan; spreadsheet columns for the ladder are not added (the ladder is in the audit log, the order purposes and the plan snapshot). CI_VERIFIED only after the build; DEVICE_VERIFIED=false.

## #167 — 0.5.2 split BUY: a start price below rung 1 buys rung 1's share now at the current price (2026-11-27)
Owner example: rung 1 = 4,900, rung 2 = 4,500, start 4,700: 30 % of the limit is bought at 4,700, rungs 2 and 3 stay. Before, the share count was computed at the rung price (about 28 % of the limit was invested). Limit of the order = the current price (a tick up before matching leaves it resting). CI_VERIFIED only after the build; DEVICE_VERIFIED=false.

Delivery: signed APK 0.5.1 (CI run 45961404109, source e42f06f, SHA-256 eccf807933376ae9e4ab8be775624c3a189823aa00cb869297af81d187cd6aac), signer unchanged. CI_VERIFIED only; DEVICE_VERIFIED=false.

Delivery: signed APK 0.5.2 (CI run 45961739454, source c6e1d4e, SHA-256 4b7b325e954a07df8b2c5780242d5f15bd89ed0a9e8b47c60e056fb572806e60), signer unchanged. CI_VERIFIED only; DEVICE_VERIFIED=false.

## #168 — 0.5.3 no top-up after a sell; supply-demand pre-setup; quiet-hours candle completion (2026-11-27)
Owner corrected the split-buy rule (a sell before the rest was bought ends the buying) and set rule R16 (what does not need real time is done between the NXT close and the next open). Done: remaining split orders are cancelled when an exit starts; supply-demand plans and the recorded split-buy prices are created from 06:00 once the EWY value is known; the day's missing finished candles are fetched again after 20:05 and inserted without replacing anything. Not done and listed with reasons in OFFHOURS_PREWORK_PLAN.md: backfilling the entry context (MA above / below, trend) of sold positions, coin candle REST calls at the BUY, post-exit research records and market statistics warm-up (not measured yet), NXT eligibility preload (to verify). CI_VERIFIED only after the build; DEVICE_VERIFIED=false.

Delivery: signed APK 0.5.3 (CI run 45962842903, source 09417cf, SHA-256 1eb73edf0bc62c5db8f7d3797dbd87f404af3814aca5d1e3496d3676f9ce0589), signer unchanged. CI_VERIFIED only; DEVICE_VERIFIED=false.

## #169 — 0.5.4 BUY-time reward / risk in the execution history (2026-11-27)
Owner asked whether the reward / risk at the BUY is recorded in the ledger and wanted it shown in the execution history. It has been recorded since 0.3.4 / 0.3.7 for AT, MA and MarketTrend (coin and stock; the owner's real exports hold 46 coin reference, 45 coin MA, 7 coin trend and 34 stock AT values); supply-demand has no stop and is excluded; the two stock MA / trend databases of the exports hold no positions, so their recording could not be checked. The display was missing: the hub rows did not carry it. Added a read-only join by the native position id and a line on the history trade card. CI_VERIFIED only after the build; DEVICE_VERIFIED=false.


## #170 — 0.5.5 stock MarketTrend history loading from local bars (2026-11-27)
Owner approved ("이거 진행해") the history-loading completion and a virtual-candidate end-to-end test, after asking why 휴림로봇 (11-18) did not buy. Finding: 휴림로봇 was not bought by design (the only eligible bar had a -19 degree Bollinger-middle slope, window -15..+20); separately the stock MarketTrend never bought because the history was empty at the open (every symbol x frame went to the broker; failures left the key empty). Done: `market_trend_history_v0550` (local-first, previous-session carry-over, bounded broker rate, preload) and ui_tests/test_v0550_mt_history_preload.py (virtual candidate buys with the broker down; slope too steep, 휴림로봇 case and first-bar-only cases do not). Not verified on a device.

## #171 — 0.5.5 held supply-demand position first take-profit not evaluated (하림지주) (2026-11-27)
Owner asked why 하림지주 (3 sh @ 9,930, target 10,426.5) was not sold after the first target was reached. Engine and routing are correct in simulation; the prints did not reach the engine in time (single tick consumer behind the heavy engine, 3 s gate, silent drop). Done: `gmo_held_exit_v0550` (watchdog on the newest fresh print, evidence counters and the issue GMO_HELD_TP_TOUCH_UNPROCESSED), ui_tests/test_v0550_gmo_held_exit.py. Open: a print already older than 3 s on arrival still cannot trigger; owner decision on a resting take-profit order (R15) pending. Not verified on a device.

Delivery: signed APK 0.5.5 (CI run 45989141533, source 3ed5a4e, SHA-256 615e15560d71297a5e9ab64021fcec9bc21b22acf57ef065b32d14912f6d38a6), signer unchanged. Issues #170 and #171. CI_VERIFIED only; DEVICE_VERIFIED=false.

## #172 — 0.5.6 supply-demand first take-profit modelled as a resting sell order (2026-11-27)
Owner decision on #171 option C ("그렇게 해"): the first take-profit follows the real process (a limit sell resting at the target), not "see a print, then sell at bid - 3 ticks". Done: `gmo_resting_tp_v0560`, ingress touch record + watchdog application in `gmo_held_exit_v0550`, ui_tests/test_v0560_gmo_resting_tp.py. Not verified on a device.

Delivery: signed APK 0.5.6 (CI run 45990938720, source 19aa2b3, SHA-256 c40b9d639d46d7ba1f55a95f7fae739ee82460d63bc114a099c92979c20a58bc), signer unchanged. Issue #172. CI_VERIFIED only; DEVICE_VERIFIED=false.

## #173 — 0.5.7 resting take-profit recovery from candles (2026-11-27)
Owner screenshot (0.5.6, 20:36): 하림지주 at 10,920 above the 10,427 target but unsold; owner recalled a recovery that sells after the connection returns. That recovery exists only for D+16 overdue holdings; 0.5.6 was installed after the close (20:32) and its resting order uses prints the app saw. Done: `catch_up` from the stored candles (real-data run: 003380 1 sh @ 10,430 at 2026-11-25 15:20, stage PROTECTED). Not verified on a device.

## #174 — 0.5.7 supply-demand dashboard counts (2026-11-27)
The dashboard showed 13 buys for 2 positions (split fills counted as rows). Buys are counted per position and sells per order for the supply-demand strategy only. Java compiled by CI only; not verified on a device.

## #175 — 0.5.7 after-close collection status on the market feed card (2026-11-27)
Owner wanted to see, in one short teal line on the market status card, whether the after-close collect-and-store work is running. Added `status()` and the card line; display only; Java compiled by CI only; not verified on a device.

Delivery: signed APK 0.5.7 (CI run 45992878871, source 5001d37, SHA-256 5d83a9193bb47971d6f1bc3429e01460e0363c725ee309b7539f22e0c5ce2c73), signer unchanged. Issues #173, #174, #175. CI_VERIFIED only; DEVICE_VERIFIED=false.

## #176 — 0.5.8 current-book confirmation for quiet stocks (MA, close-betting, MarketTrend) (2026-11-27)
Owner decision: replace the "stream message within 3 s" requirement by one ka10004 inquiry per stock and window (MA, close-betting and, on the owner's question, MarketTrend). Evidence: 23,329 of 47,943 stock MA decisions blocked by "no fresh tick". Added `rest_book_confirm_v0580` and ui_tests/test_v0580_rest_book_confirm.py. Not verified on a device; the official request limit is unknown.

Delivery: signed APK 0.5.8 (CI run 45994156662, source be8e7cf, SHA-256 bf8470b4724a9445c394bb808638bec6bdbd16da04e45249eaa2dfb06219d32a), signer unchanged. Issue #176. CI_VERIFIED only; DEVICE_VERIFIED=false.

## #177 — 0.5.9 weekend deep audit of the managed stock candles (2026-11-27)
Owner: use Friday close until Monday open to fill missing data and candles, re-check the managed data and clear the delayed backlog. Done: weekend as a continuous quiet window, a 5-trading-day deep candle audit with retries and start/end coverage, a read-only backlog count and a card status line. Not done: clearing the vendor retry queues themselves, combined (NXT) candles. Not verified on a device.

Delivery: signed APK 0.5.9 (CI run 45995791434, source 4ba62c7, SHA-256 3d6dc23c0772888e5de88c485d2737800b1d0419c21f213aad4c0dba88ee0090), signer unchanged. Issue #177. CI_VERIFIED only; DEVICE_VERIFIED=false.

## #178 — 0.6.0 BUY-time MA / trend context of stock positions completed after the close (2026-11-27)
Deferred since 0.4.x without a technical reason (my ordering of work); done now for AT, MA and MarketTrend stock sidecars from the completed bars before the BUY, with a full list of what could not be completed. Real-data run: 34 AT positions filled (2 partial). Not verified on a device.

## #179 — 0.6.0 combined (KRX+NXT) candles completion and gentler weekend pace (2026-11-27)
Stage 1 of the combined flow was only a probe; device data shows the `_AL` request works (160/160, NXT hours included). The quiet hours now complete the combined 5m/30m candles of every managed stock into the separate store at a gentle pace; the weekend audit got the same pacing and more detail. Stage 2 (strategies on the combined series) is an open owner decision. Not verified on a device.

### 0.6.0 delivered (2026-11-27)
CI run 45997360160 on the trusted branch, source 9d6de0a, signer unchanged; `0.6.0.apk` SHA-256 d353b8b86f03576c215dcc3a734deffd8d9656e3924d8234f1bc4afc1c086b8d. #178 and #179: CI_VERIFIED, device UNVERIFIED.

## #180 — 0.6.1 daily-bar verification backlog (2026-11-27)
Counting was not enough. Device data: the vendor never confirms the daily candle because the official candle keeps changing until 20:00 and the repair loop stops at 15:40 (20 cases PENDING since 11-20, 27 blocked daily audits that stop AT daily-reference orders from buying). The quiet-hours worker now calls the vendor repair function itself, as of the trading day, twice per stock. Open question for the owner: all 860 applied cases had a larger official volume (median +3 %); whether the official daily candle includes NXT after-market trading is not proven. Not verified on a device.

### 0.6.1 delivered (2026-11-27)
CI run 46006068868 on the trusted branch, source d72ad93, signer unchanged; `0.6.1.apk` SHA-256 41ad9a24ca25be849125ae10c702c4887547600727b96d500555e207698ad896. #180: CI_VERIFIED, device UNVERIFIED.

## #181 — 0.6.2 BUY-time records of coin positions and the stock market score (2026-11-27)
The morning ledger workbook had many blanks because trend and score were rebuilt afterwards from sparse observation tables, not read from records saved at the BUY. Device data: no coin sidecar carries `entry_ctx`; the stock market score is not recorded after 16:59 while 33 of 34 stock AT buys happened 16:00-19:59. The quiet-hours backfill now completes the coin sidecars from official Upbit candles and adds the market score (stored at the BUY, else the last recorded one with its age). On the real device export with real Upbit candles: 163 of 163 coin positions filled, every trend determined (before 67 unknown), 34 of 34 stock AT with a score (before 1). RR of coin MA / MarketTrend positions without a stored `rr_size` stays empty. Not verified on a device.

### 0.6.2 delivered (2026-11-27)
CI run 46008453728 on the trusted branch, source 1764278, signer unchanged; `0.6.2.apk` SHA-256 e2f4192db3ca32e193a16ea7c57d2c13e67d8dabff8735fd886eec315ea08ef4. #181: CI_VERIFIED, device UNVERIFIED. The ledger workbook was handed over again with the BUY-time columns filled from the device export (private file, not in the repo).

## #182 — 0.6.3 no orders after the close, NXT evidence, requests ledger (2026-11-27)
Owner: after the close nothing can be bought, so no pending order may be created; check whether the official daily candle includes NXT; is the integration done. The 0.6.1 call could queue day orders at night (real vendor function on the device copy: 18 -> 25 pending day orders); with the wrapper 18 -> 12 and none new. The official daily candle includes NXT volume. The integration is not complete (stage 1 only). Not verified on a device.

### 0.6.3 delivered (2026-11-27)
CI run 46009467695 on the trusted branch, source 21f2259, signer unchanged; `0.6.3.apk` SHA-256 2d3b2aaae4845d72a76795d7ba4cc3b0753fc4dd8d7ff9db5d48e6680cbf8dad. #182: CI_VERIFIED, device UNVERIFIED.

## #183 — 0.6.4 stock market score after the close (2026-11-27)
Owner: compute and record the stock market score 16:00-20:00. Cause: the fetch loop stops at the KRX close; 33 of 34 stock AT buys were after 16:00 and had no score. Now computed every 3 minutes until 20:00 and recorded (history only, gate unchanged). The computation works outside the session (score 31.2 at 22:45). Not verified on a device.

### 0.6.4 delivered (2026-11-27)
CI run 46010570990 on the trusted branch, source e7eb6bf, signer unchanged; `0.6.4.apk` SHA-256 4c1e29d61a9a3810643563ed1a55f40b504cd92dbf130b9ea5866d54c2279af7. #183: CI_VERIFIED, device UNVERIFIED.

## #184 — 0.6.5 KRX + NXT integration stage 2 (2026-11-27)
Owner: start stage 2 in the best way without asking; the after-hours market is 16:00-20:00 (correct: the engine's own session table says so; 0.6.4 had started at 15:30). Findings: after-hours 5m / 60m signals were structurally impossible (100 / 48 previous bars required in a session of 48 / 4); fixed with an engine patch (replay on the device data: 0 -> 1-4 five-minute signals a day). Day bars are aligned to the final combined official candle nightly (no orders). The strategies are not yet switched to combined bars: the new report shows the trend label differs for 2 of 11 stocks and 38-42 % of the combined candles lie outside regular hours. Not verified on a device.

### 0.6.5 delivered (2026-11-27)
CI run 46031271980 on the trusted branch (attempt 1 failed only in the JVM step on a temporary 404 from Maven Central; the failed job was re-run and passed, attempt 2), source 180d555, signer unchanged, shipped engine sha 6368a9d7...; `0.6.5.apk` SHA-256 7e441d316b9832c1d6f7a58187217fe3ace9776b1a5a8abcf20e12885fb98bd3. #184: CI_VERIFIED, device UNVERIFIED.

## #185 — 0.6.6 after-hours trading for all stock strategies, unified KRX+NXT series (2026-11-27)
Owner: MA, MarketTrend and supply-demand must also trade after hours; reference-bar after-hours history = one unified KRX+NXT series ("KRX 것도 보면 되잖아"); do the 90 % readiness work yourself. Causes: vendor explicit "no entry after hours" rules (MA entry condition, GMO `in_regular_clock` at 6 sites, MarketTrend `is_regular_open`) and a separate-session look-back. Engine sha 327515cf... Legacy workbook sheet `11.27` (red notes). Not verified on a device.


### 0.6.6 delivered (2026-11-27)
CI run 46035931917 on the trusted branch, source a738935, signer unchanged, shipped engine sha 327515cf...; `0.6.6.apk` SHA-256 54fb72a7d45fb27161ce0270c07406f399bf9a9b8552b1559197760faa2d2090. #185: CI_VERIFIED, device UNVERIFIED.

## #186 — 0.6.7 closing auction is not a missing candle; combined-candle fill (2026-11-28)
Owner: no fill at the 15:30 single price, but 15:20-15:30 must not count as missing candles; why is the combined candle not complete. Causes: candidate observation counted a 390 minute day (+10 unobserved minutes each night), fast minute repair queued 15:20-15:29, combined fill sat behind the shared loop and its readiness report froze at the first turn of the night. Engine sha 6d08ccd0... Not verified on a device.

### 0.6.7 delivered (2026-11-28)
CI run 46052015973 on the trusted branch, source 3898f04, signer unchanged, shipped engine sha 6d08ccd0...; `0.6.7.apk` SHA-256 0f22732397222308776dcae72ca69aed1ab57ff92f0b01695d2d34075c80ad8c. #186: CI_VERIFIED, device UNVERIFIED.

## #187 — 0.6.8 one freshness rule for every strategy, stock and coin (2026-11-28)
Owner: apply to ALL strategies (stock + coin, buy + sell); sell without the 3 second rule when the target price has the quantity. Finding: the 3 second rule was never removed; 0.5.8 only changed quiet-stock buys of three strategies. Now one module (`fresh_rule_v0680`) decides everywhere: unchanged book / late print stay usable while the real-time line is alive (book <= 2 min, print <= 115 s), a dead line keeps the old 3 s. Engine sha 7e2b350e... Not verified on a device.

### 0.6.8 delivered (2026-11-28)
CI run 46117277767 on the trusted branch, source 7841c55, signer unchanged, shipped engine sha 7e2b350e...; `0.6.8.apk` SHA-256 19c8535628b1aac95267d39e1f018d7c649ce59677dac5d6fd851fa221be1dee. #187: CI_VERIFIED, device UNVERIFIED.

## #188 — 0.6.9 coin MarketTrend entries and coin book path (2026-11-28)
Owner: no MarketTrend coin buy since the day before (first read as MA, corrected): market or code? Replay of the 11.20 rule on Upbit candles found at least 4 qualified signals that never bought. Fixed: late just-closed candle (boundary refresh order), print consumed before the candle, 2 missed fixed freshness tests, and the write lock taken per book for unheld coins. 0.6.8 effect confirmed in the export: held-coin exit blocks by stale book fell from about 400 an hour to about 1 after the install. Not verified on a device.

### 0.6.9 delivered (2026-11-28)
CI run 46149732850 on the trusted branch, source e5e29f2, signer unchanged, engine sha unchanged 7e2b350e...; `0.6.9.apk` SHA-256 b95ce9b77784e7002f24e9a3d747536aeef4123dfa3d23d9ac766ba5c20bc471. #188: CI_VERIFIED, device UNVERIFIED.

## 2026-11-28 version behaviour history (rule R17)
`VERSION_BEHAVIOR_HISTORY.md` created: device measurements per version, NORMAL behaviours, per-module memory, recurring defect patterns and the 0.6.8 device baseline. Bisect of the coin MarketTrend buy stop: no version regression (entry code unchanged since the first export; candle lag 42-64 s every day; buys correlate with armed watches and liquid coins).

## #228 — 1.0.4 stock AT exits independent of the feed, whole-limit supply-demand buy, buy / sell market score, price-map card, diagnostics (2026-12-04)
Owner (several times): after the first take-profit the price came back to the buy price and the remainder was not sold. Root causes (error export 12-04 11:03): (1) every regular session the feed pipeline discards 94-98 % of the Kiwoom frames behind the 3 s freshness rule, so the exit of a held stock is evaluated on a few ticks only (090360 로보스타: +1 % line 68,175 breached from 09:15, real prints 68,000 / 68,100 at 09:20-09:22 recorded in the app's own minute bars, remainder still open at 11:03); (2) the plan of 9 of 39 AT positions carried the FIRST lot as qty0 after FIX8 top-ups. Fix: `stock_remainder_guard_v104` (receive-side print ring + replay of the first firing print through the unchanged native sell; completed-bar STOP catch-up for blind periods; plan quantities follow the lot), `fast_strptime_v104` (the evidenced CPU hog), `runtime_diag_v104` (gate-holder stacks, CPU per thread, heap census). Also: supply-demand rungs flat at the condition price (PJ전자 12-03: 117,257 of 400,000 won); buy / sell market score on every trade row and holding card, band table by buy score (old cohort discarded); price-map card (exit prices and 손익비 inside the bar, link row removed from the holdings page); versions in single digits (1.0.4). CI_VERIFIED only after the build; DEVICE_VERIFIED=false. Open: GMO / MA / MarketTrend held exits under the same pipeline, memory ~1 GB, screen-off cause.

## #229 — 1.0.5 feed worker serves held / ordered symbols first; supply-demand rungs 0.5 % / 2 % below the condition (2026-12-04)
Owner after the 1.0.4 report: fix the held exits of stock MA / MarketTrend / supply-demand and the 94-98 % frame discard instead of listing them as open; set the supply-demand rungs to 0.5 % and 2 %. Root cause of the discard (from the numbers of the 12-04 export): ONE FIFO of 4,096 frames behind a worker that serves a few frames per second under ~95 threads, arrivals ~21/s, a 3 s age rule at the head - behind a backlog every frame is stale, so held / ordered symbols are served by luck. Fix: `feed_priority_v105` (two lanes, newest frames only, book coalescing, depth by measured service rate, qsize keeps overload visible, 0.5 ms GIL switch interval) - one change that serves the held symbols of EVERY stock strategy first. Rungs: 0.5 % / 2 % below the condition price (not chained). Open and said so: the worker's capacity, the gate holder, memory, screen-off. CI_VERIFIED only after the build; DEVICE_VERIFIED=false.

## #230 — 1.0.6 PJ전자 12-03 ledger put right by the 0.5 % / 2 % rule (2026-12-04)
Owner: put the supply-demand ledger right by the logic and do not freeze the program again. `gmo_ladder_repair_v105`: through the engine's own fill / cancel inside the engine lock (milliseconds, two orders), ledger evidence only (L1 fill, ask size left, final low), quiet hours, one run per entry (audit marker), state copy first, the service's own atomic write; a sold / exiting position is skipped. Dry run on the real 12-04 state: 24 -> 52 shares @4,885, L3 cancelled. CI_VERIFIED only after the build; DEVICE_VERIFIED=false.

## #231 — 1.0.7 holding period on stock cards in trading sessions; supply-demand sell session 16 (2026-12-04)
Owner asked why the supply-demand holdings were not force-sold "after 15 days". Code: the engine sells at the open of the 16th trading session (buy day = 1), counted in sessions, no owner instruction suppresses it; on 12-04 LS네트웍스 (bought 11-19) was session 12 (sell 12-10) and 하림지주 (bought 11-23) session 10 (sell 12-14). The card showed elapsed calendar time, so the two units could not be compared. 1.0.7: `HoldSessions` (buy day = 1, weekends / closed days skipped), supply-demand shows `N거래일째 · 16일째 (MM-DD) 시초 매도`. Separate finding (not fixed here): the held codes received no evaluated price after 11-26 (held-lane ingress empty on 12-04 11:05) - the 1.0.5 priority lane targets it, device-unverified.

## #232 — 1.0.8 virtual short of the coin reference / MA signals on the Bybit top-50 (2026-12-04)
Owner: the coin MA / reference-bar longs lose, so put the same conditions on a futures exchange's top-50 by turnover and short them; Bybit chosen, public data format samples supplied (the sandbox cannot reach Bybit: HTTP 403, a workaround by other hosts was refused by the safety check and not tried). Study of the Upbit ledger first (FLIP_SHORT_20261204.md, index C22): mirrored exits give MA +0.60 %, reference +0.66 %, MarketTrend -0.41 % in a falling market. 1.0.8 adds `bybit_public_v108` (tickers / klines, no key) and `short_shadow_v108` (own thread, own files): the unchanged `ref_features` / `ma_reference_decision` on Bybit candles, a virtual order at the strategy limit, three legs from the same fill (LONG, SHORT_SAME, SHORT_MIRROR). Paper only; the screen follows in 1.0.9.

## #233 — 1.0.9 virtual-short screen and the 1-minute-candle limit (2026-12-04)
Owner: show the performance of the virtual short on the phone, clean and premium; and asked whether candles alone can miss an exit. Answer from the data model: a 1-minute candle's high / low contain every trade of that minute, so no touch is missed, but the order of a stop and a target touched inside ONE minute is unknown (stop counted first). 1.0.9: `short_shadow_v108` writes `coin/short_shadow_v108_summary.json` (aggregates per leg, strategy and frame, counts, 12 latest trades, link state) and flags such results `ambiguous`; `ShadowShortSummary` + a block at the top of the analysis tab read it (no hub payload change, no UI-thread SQL).

## #234 — 1.1.0 holding period as DD:HH:MM (n/limit), stock and coin (2026-12-04)
Owner screenshot of the 1.0.7 card: the long text "... (12-24) 시초 매도" was cut off on the left; the owner asked for "01:10:23 (일:시:분) (14/16)" and for the coin card to get the same (coins have a holding period too). `HoldSessions.elapsed / stockLabel / coinLabel` (coin limit = the position's `hold_until`); the wordy 1.0.7 label is removed. 1.0.9 (virtual-short screen) was built but is superseded by 1.1.0, which contains it.

## #235 — 1.1.1 virtual short: named rule variants and the exact (full) mirror (2026-12-04)
Owner: the short mirror must be the exact opposite of the long's profit-sell / loss-sell rules; add a full-mirror column and the just-stated rule with good names. 1.0.8 only had two-line simplified legs. `short_full_mirror_v111` feeds the UNCHANGED long exit function a price path reflected around the entry (a short at E earns (E-P)/E = a long at E on 2E-P), so the staged long process (30 % / +1 % protection / 35 % / trailing / return to entry / stops / expiry) is mirrored without a second copy of the rules; property test on random paths. Legs: 롱 단순, 숏 맞반대, 숏 역할교환 (two-line rules) and 롱 실제청산, 숏 완전거울 (real process).

## #236 — 1.1.2 virtual short: six named legs, role-swapped staged leg, day frame (2026-12-04)
Owner fixed the names (전매 / 분할 x 롱 / 기존(숏) / 거울(숏)) and defined 분할 거울(숏) as the long's staged process used for the short's loss side with the long's stop as the short's profit. `short_full_mirror_v111` runs the unchanged long exit function on the actual path and books the sales as a short (swap=True); the direction-reflected staged leg is 분할 기존(숏). Day frame added; stop fills use the level or the gap open instead of the candle extreme. The strategies 기준봉(S) / MA(S) with wallets, holdings and fills follow in later versions.

## #237 — 1.1.3 ledgers of the virtual-short strategies 기준봉(S) / MA(S) (2026-12-04)
Owner: run the virtual short like the other strategies and record everything (dashboard, holdings, fills, ledger history, market score). Step 1: `short_ledger_v120` - one SQLite file per strategy, 24 wallets each (4 frames x 6 rules), positions with distinct ids per rule, executions for the open and every sale, market score at buy / sell; single writer, own connection, no shared lock (the reason of the earlier freezes), tested by locking the file, by a competing lock domain and by a broken path. Screens follow in 1.1.4+.

## #238 — 1.1.4 one-time reset of the trading ledgers (2026-12-04)
Owner "A": all strategy wallets back to the seed, positions / fills / orders removed (GMO excluded, research / candles / market-score journal / settings kept). `ledger_reset_v114` = the 0.1.3 machinery under a new tag plus the two short ledgers, hooked in `LedgerAntiRollbackV002` before the guard check and caught so it can never block trading. Real-data trial on a copy of the 12-04 export: 6 ledgers emptied, wallets = seeds, integrity ok, guard OK, 24 s. The coin candidate / shadow-trial research rows are kept (the old cascade cost 14-17 s per wallet and removed research).

## #239 — 1.1.5 tabs 기준봉(S) / MA(S) with holdings, fills and the six-rule table (2026-12-04)
The short ledgers (1.1.3) are published as hub records in the coin ledger shape (`short_hub_v115`), the two tabs are added right of their originals, the existing holdings / fills / frame-chart code reads them, and the six-rule table (frame x rule) with a trade detail list (buy / sell price, time, market score) is added to the strategy home page. Tests: 11 (ledger -> record mapping, entry = BUY / exit = SELL for the existing counters, empty record on failure, busy writer, Java wiring text guards).

## #240 — 1.1.6 stock ledger gate split (2026-12-04)
Owner: split the stock reference-bar ledger like the coin ones. Root: one Python gate for everything of the stock D store, held for seconds by research / screen / bookkeeping work. `stock_gate_split_v116`: `DStore.lock` becomes a two-gate object (trading / data) with the original gate interface; independent workers and the screen snapshot use the data gate, everything that decides stays on the trading gate. 14 tests incl. a concurrent research writer against 60 paper-tick updates on the real store. Not a second file (no effect on the freezes).

## #241 — 1.1.6 the one-time reset includes the supply-demand ledger (2026-12-04)
Owner: a ledger reset is performance AND holdings of every strategy. `ledger_reset_v114.run_gmo_once` resets the GMO JSON state (seed cash, no holdings / orders / fills; signals, scores, used keys, audit kept) before the engines, own DONE file and backup; tested on a copy of the real phone state (3 holdings removed, the vendor engine loads the result).

## #242 — 1.1.7 compact per-rule board on 기준봉(S) / MA(S) (2026-12-04)
Owner (screenshot): the tab showed the generic frame cards, so the rules could not be compared. `ShortBoardUi` draws one row per rule (result bar, sample, win rate, profit factor), the tapped rule opens with time frames, curve and trades; `short_hub_v115` adds rule_summary / rule_series / cell_series / cell_trades. 12 tests.

## #243 — 1.1.8 integrated dashboard per strategy (2026-12-04)
Owner (screenshot): the short strategy sat as one summed row in the integrated list. `IntegratedBoardUi` draws three groups (stock / Upbit coin / Bybit virtual short) with a tile per strategy and six rule columns for the short ones; the old list and per-strategy card block are removed; three old source-text tests updated to the new design.

## #244 — 1.1.9 open virtual positions show the latest price (2026-12-04)
Owner asked what price the screen shows; the check found `update_mark` had no caller in the shadow loop (mark stayed at the entry, evaluated profit = the entry fee only, e.g. -110 on 200,000; the first wording '0' was wrong, see R22). The poll now writes the ticker price to every open leg; test added (the 1.1.3 test had only called the ledger method directly).

## #245 — 1.2.0 wrong claim corrected, claim-check tests, rule R22 (2026-12-05)
The agent said the evaluated profit of the virtual short "stayed 0"; the owner's screenshot showed -110 (the entry fee). Cause: the statement was inferred from code, not run; the defect behind it came from testing the ledger writer alone. Fix: R22, WriterAndScreenChain tests, corrected texts; the virtual card drops the won price map.

## #246 — 1.2.1 price lane of the open virtual positions (2026-12-05)
Owner: price fixed for minutes although fetched every 15 s; can it be faster. Cause 1: the mark was never written (#244). Cause 2: the poll ran after the whole scan, so the interval stretched. Now a 3 s price lane inside the cycle (one request per held symbol), 2 s cycle sleep while a trade is followed, price age on the card; tests prove several refreshes inside one long scan.

## #247 — 1.2.2 the long rules are reference only (2026-12-05)
Owner: leave 전매 롱 / 분할 롱 out of the profit of the short strategies. The hub record now filters them once (positions, fills, accounts, performance, totals, win rate); the board and the integrated tile show them grey with the tag 참고. 13 + 6 tests.

## #248 — 1.2.3 shorts out of the integrated dashboard sums (2026-12-05)
Owner: the virtual shorts are not to be reflected in the integrated dashboard profit. The hero figures and the combined realised curve skip them; the short group stays visible, labelled (합계 제외). Daily profit / analysis / holdings pages unchanged.

## #249 — 1.2.4 program-wide UI, step 1 (2026-12-05)
Owner gave UI freedom for the whole program (animation, compact, shapes over text). Step 1: `StrategyBoardUi` (strategy home) and `HoldingsOverviewUi` (integrated holdings top). 9 new tests, 5 old source-text tests updated to the new design.

## #250 — 1.2.5 short strategies in operation settings and strategy stop (2026-12-05)
Owner: add 기준봉(S) / MA(S) to the amount settings and to the stop dialog. New control file coin/short_control_v125.json (screens write, short loop reads); Ledger.set_seed; pause cancels pending virtual orders, open positions keep exits. 25 tests.

## #251 — 1.2.5 stop dialog flicker / jump to top (2026-12-05)
Cause: every tap dismissed and rebuilt the dialog after 1.1 s. Now built once and updated in place; button moved under 운용 설정 in the drawer.

## #252 — 1.2.6 Bybit link "응답 없음" after restart / outage (2026-12-05)
Cause: link time written only when a whole scan cycle ended + old status file kept after restart + pause up to 5 min after failures. Now stamped on every answer, written every 10 s inside the scan, cleared at start, pause <= 40 s. 5 new tests.

## #253 — 1.2.7 no coin listed < 3 months in every coin strategy (2026-12-05)
MarketTrend bought KRW-MEME2 three days after listing; the 0.4.3 rule existed for MA only. Shared check on the MA / MarketTrend decision and the reference-bar gate; Bybit shorts skip young perpetuals. New family OWNER_RULE_PARTIAL_SCOPE. 12 tests.

## #254 — 1.2.8 no market-score buy conditions (2026-12-05)
Owner: remove the market-score conditions for every strategy. The three buy gates read one switch (off); scores still recorded; the -10 reference exit kept. 9 tests.

## #255 — 1.2.9 MA(S) uses the real coin MA entry rule (2026-12-05)
The virtual MA short called a function the app replaces (completed bear reversal): 0 signals. Now REVERSAL_UP on closed candles, immediate fill. Replay: real rule 1,206 signals / 28 days (5m, 20 coins) vs 125. 7 tests.

## #256 — 1.3.0 MarketTrend bid + order-book depth at every coin buy (2026-12-05)
Owner: record 1 (MarketTrend bid at the buy) and 3 (depth). The trend callers hand their quote to the fill record (thread-local, no signature change); `fill_depth_v130` stores 15 levels of both sides in its own file by a background REST read after the fill. 14 tests.

## #257 — 1.3.1 BTC follow / unrelated / opposite label = correlation with BTC (2026-12-06)
Owner: "everything says unrelated, are you joking". Root cause measured on 2 years of Upbit hourly candles (58 coins): the 0.10.0 rule (coin >= 3 x BTC inside one BTC bar of >= 2 %) gave 1,606 UNRELATED / 14 FOLLOW / 1 OPPOSITE observations, all coins UNRELATED, while 92 % of the coin-hours moved in BTC's direction when BTC moved >= 1 %. Now: correlation of the coin's bar returns with BTC's over the shared window per coin and frame (FOLLOW >= 0.40, OPPOSITE <= -0.20), the longest frame first; text `BTC추종 0.71 (60분)`. On the last 150 hourly bars of 61 coins: 41 follow, 17 unrelated, 3 opposite. Display only. 22 tests. GitHub tracking issue #231.

## #258 - 1.3.2 기준봉(S) / MA(S) viewable only, in no profit figure (2026-12-06, source only)
Owner (third time): the shorts must not be in the profit, not in the integrated daily profit either. Root cause: the exclusion was patched screen by screen (1.2.2 short board, 1.2.3 integrated home) while the daily profit, analysis, market research and integrated holdings total each looped over the strategy list on their own. Fix: `inScope` is the gate of the daily profit and analysis, explicit skips in the market research panel and the integrated holdings total / counters / donut; `test_v1320_short_not_in_profit.py` counts the strategyList( loops. Family SHORT_IN_PROFIT_TOTALS. Status SOURCE_FIXED, no apk built, no device check.

## #259 - 1.3.2 compact integrated home (2026-12-06, source only)
Owner screenshot (five tiles, four empty, `+16` without unit) and sketch. Root cause: one big tile per strategy whatever the content, amounts without the won unit (family UI_EMPTY_SPACE_CARDS, rule R25). Fix: group header (total + fold button), one row per strategy, idle strategy as one line, won unit everywhere on the home. Tests test_v1320_compact_home.py. SOURCE_FIXED; other screens of OPEN_REQUESTS 34 not done; no apk, no device check.

## #260 - 1.3.2 compact per-strategy dashboard (2026-12-06, source only)
Owner: apply the sketch to the integrated and the per-strategy dashboards only, holdings untouched. Fix: StrategyBoardUi hero as in the home (total, win-rate bar, 확정 / 보유 bars with won), shorter chips / curve, units. Family UI_EMPTY_SPACE_CARDS. SOURCE_FIXED; no apk; no device check.

## #261 - 1.3.3 스와핑 strategy (paper) and the discarded reference-bar strategies (2026-12-06)
Owner: build the first-ranked plan as one complete strategy (30 % withdrawal, seed 2,000,000 won), replace the reference-bar strategies of coins and stocks. Found while building: the plan's lone-signal filter used the next day's fill (ENTRY_EDGE section 51), so the plain pair is built. Engine ported line by line from the research and replayed against it (test_v1330_swap_engine.py); own ledger, daily scan thread, hub record, screens (strategy `swap` first in the coin list, 기준봉(폐기)); `strategy_pause_v0730.RETIRED`. Family STRATEGY_ADOPTION_WITHOUT_LIVE_INFO. SOURCE_FIXED; CI and device pending; GitHub tracking issue #232; real broker orders stay disabled.

## #262 - 1.3.4 스와핑 entry size at the moment of the entry (2026-12-06)
Owner: keep the monthly 30 % withdrawal, size every entry at 1/5 of the account of that moment (rule D, ENTRY_EDGE section 52 addendum). One line in `Book.enter`, golden replay regenerated from `capwdtrade.sim` mode D. 1.3.3 was built (CI_VERIFIED) but never handed over; 1.3.4 is the apk. SOURCE_FIXED; CI and device pending; GitHub tracking issue #233.

## #263 - 1.3.5 the discarded reference-bar strategy is removed from the screens (2026-12-06)
Owner (angry): "discard" means remove, not a label. 1.3.3 / 1.3.4 kept a tab, a tile and a settings block labelled 기준봉(폐기). Now the strategy is not on any screen unless an open position / waiting order of it exists. Family: a removal asked in words was implemented as a state flag. SOURCE_FIXED; GitHub tracking issue #234.

## #264 - 1.3.6 the spread black box keeps best-level sizes (2026-12-06)
Owner: "stock masters say a specific order-book movement appears before a surge in scalping; find it" (the book quantities are being recorded now). From the 12-06 21:32 error-history export (17 parts, verified): `fill_depth_v130` has 22 rows (only at coin BUY fills), `best_book_observations_v058` / `coin_shadow_book_path` hold prices only, the black box trail held prices only - no continuous quantity record exists. Fix: `bid_size` / `ask_size` ride along in every black-box trail sample (a size-only change at most every 5 s), two nullable columns in `bb_samples`. Family FILL_EVIDENCE_MISSING. SOURCE_FIXED, CI pending.

## #265 - 1.3.7 스와핑 gets candidate 6 as a third entry kind (2026-12-06)
Owner: 'run the randomization check; if valid build the apk'. Check: 0 of 60 shuffled worlds reach the real value (ENTRY_EDGE section 65). Built: `FLUSH` in swap_engine_v133 (signal, 8 % limit, 3-day hold, long costs), `E.is_long` / `E.hold_of`, hub titles 롱(후보6), mark update by `is_long`. Golden fixture regenerated with the research trades and account of the rule set; engine parity tests. Family STRATEGY_ADOPTION_WITHOUT_LIVE_INFO. SOURCE_FIXED, CI pending.

## #266 - 1.3.8 스와핑 account: 20 % withdrawal and the month-end refill (2026-12-06)
Owner: 'withdraw 20 %, refill at the month end' after comparing 10 % per trade, 20 % per month and the refill (ENTRY_EDGE section 66). `Book.close_month` (WITHDRAW 0.20, REFILL), ledger column `refilled` with migration of a 1.3.3 .. 1.3.7 file, hub totals, golden fixture regenerated with the rule. Family STRATEGY_ADOPTION_WITHOUT_LIVE_INFO. GitHub #236. SOURCE_FIXED, CI pending.

## #267 - 1.3.9 스와핑 daily entry limit lifted; live-trading preconditions saved (2026-12-06)
Owner: lift the 2-a-day limit (ENTRY_EDGE section 67) and remember the real-trading cautions. PER_DAY 2 -> 5, golden fixture regenerated, new `docs/artitrade/LIVE_TRADING_PRECONDITIONS.md`, USER_STANDING_RULES R28, CLAUDE.md line. GitHub #237. SOURCE_FIXED, CI pending.

## #268 - 1.4.0 스와핑 trading-process audit (2026-12-06)
Owner: 'is there again an order that waits and never becomes a buy, or no order at all? find and fix the process errors'. Found and fixed (test_v1400_swap_process.py): a scan after the 2-hour order window lost the signals of that day silently (now: the orders are placed, marked late, judged on the hourly candles after the placement); the scan thread shared one try block with seven recorders and created its ledger / source outside its guarded loop (own guarded start, creation inside the loop, swap_status.json alive / last scan / last error every pass, a dead thread is restarted, the hub carries the status); a coin that stops trading kept its slot for ever (NO_DATA close at the last close after hold + 2 days) and one market answering with an error stopped the whole scan (one retry, then skipped); a stopped strategy still filled its resting orders (they expire); entries below 5,000 won are not made; live opens also for the coins of resting orders. A daily-run simulation through the program equals the batch replay of the engine (no order waits for ever). GitHub #238. SOURCE_FIXED, CI pending.

## #269 - 1.4.1 no buy of a coin under an Upbit delisting warning (2026-12-06)
Owner: 'a coin with a delisting warning must not be bought'. New `coin_warning_v141` (Upbit `market/all?isDetails=true`: `market_event.warning` / `market_warning` CAUTION = 유의 종목; ordinary caution flags do not block; cache 10 min, stale 6 h, fail closed) called by the ONE shared coin buy gate `buy_record_v0430.coin_listing_block` (MA, MarketTrend, reference bar) and by the swap engine (no new long order, resting long orders expire, the short and every exit untouched). Family OWNER_RULE_PARTIAL_SCOPE (rule put in the shared path). GitHub #239. SOURCE_FIXED, CI pending.

## #270 - 1.4.2 dashboard layout (2026-12-06)
Owner (five screenshots): win-rate bar half as long and 확정 / 보유 bars about twice as long on every dashboard; the line chart directly under the result card (integrated home and every strategy dashboard); coin shorts not on the dashboard; a folded group of the integrated home still shows its 확정 / 보유 bars; the stock 기준봉 tab scrapped (no open-position exception on the dashboard); per-time-frame 확정 / 보유 and the curve compact in each strategy dashboard; the count cards were the same card as the result tiles right below (different content, the result matters more -> slim count strip, large result tiles); premium motion; a time frame stopped in 운영설정 is hidden and shown again when it runs; the holding-period text of the holdings tab was cut (column weights, text shrinks). `dashboardList()` is the one dashboard list. Family UI_EMPTY_SPACE_CARDS (rule R29). GitHub #240. SOURCE_FIXED, CI pending, device UNVERIFIED.

## #271 - 1.4.3 strategy dashboard: bars in the time-frame tiles, three things to know (2026-12-07)
Owner (screenshot of the coin MA dashboard): the 확정 / 보유 under the time-frame tiles must be bars (shapes), not text, and the result must be bigger (profit is the most important figure); the empty bottom of the page must carry the three things the user must know about the strategy, summarised from the history. Tiles: label, result 18 sp, two thick diverging bars on one scale per row; the exact 확정 / 보유 of the chosen time frame sit on the curve card. New `StrategyInsights` (three dated items per dashboard strategy, one shape per item: good / risk / watch / info) from research C6 / C7 / C18 / C20 / C68 / C71 - C77 / C84 - C90. Family UI_EMPTY_SPACE_CARDS (R29). GitHub #241. SOURCE_FIXED, CI pending, device UNVERIFIED.

## #272 - 1.4.4 the three bottom lines are three fixed questions (2026-12-07)
Owner: the 3 summary lines are not free text: 1 the BTC trend (long term down, short term up) and its link to the strategy, 2 the pattern of the strategy's profitable trades from the fill history, 3 a recommended condition to improve the strategy; all in ONE short line each. `StrategyInsights` now has fixed titles and one-line answers (<= 32 characters) per dashboard strategy; the card draws a small title and one shrinking line. Strategies with almost no history say so in one line. Rule R29 (i). GitHub: see the 1.4.4 release notes. SOURCE_FIXED, CI pending, device UNVERIFIED.

## #273 - 1.4.5 패턴 card computed from the fills (2026-12-07, APK not built yet)
Owner: rename the card to '패턴'; the pattern line and the improvement line must follow every update of the fill history, the improvement always the most effective one; no APK now, reflect it in the next one. Before: the three lines were fixed text (1.4.3 / 1.4.4). Now `StrategyPattern` computes line 2 (what the days with >= 3 closed trades and >= 70 % wins have in common; else the best win-rate bucket) and line 3 (best net effect in won among buckets losing in both halves, or the -3 % stop; R26) from the strategy's SELL rows on every drawing; too few trades (< 16 / < 24) says how many there are. Line 1 (BTC trend vs strategy) stays a dated text. SOURCE_FIXED, CI pending (build 1.4.5 when the owner asks for the next APK).

## #274 - 1.4.5 Bybit connection mark in the header (2026-12-07, APK not built yet)
Owner: 'why is the Bybit connection of the swapping strategy not in the header next to internet / stock / coin?'. The header marks were never extended when Bybit became a data source (virtual shorts 1.0.8, swapping short leg 1.3.3). `link_status_v0760` now probes Bybit's public server time every 30 s (green < 2.5 s, amber slower, red failed, grey without internet; not part of the Upbit / Kiwoom `cause`; a change is written once as BYBIT_LINK_CHANGED) and the header draws a fourth mark '바이비트'. SOURCE_FIXED, CI pending (build 1.4.5 when the owner asks for the next APK).

## #275 - 1.4.5 supply-demand buy-wait: reason shown, NXT not shut out, 즉시매수 (2026-12-08, APK not built yet)
Owner: an NXT-eligible supply-demand candidate met the price condition from 08:00 and after 09:00 and still was not bought - why; and a 즉시매수 button that compares the current price with the condition and buys at once if possible (top priority work). Evidence (export 2026-12-04, state up to 12-03): NXT plans on only 3 of the 6 days with a candidate, never an NXT order (all 7 buy orders KRX), 12-03 had no NXT plan and its KRX plan was made at 09:01:46. Code: the NXT plan exists only if the engine runs in 07:50-08:00; a first NXT print after 08:00:03 shut the stock out of the whole NXT session; the tick path left through plain returns without a reason; a quiet stock has no stream book. Fixed: reasons written into the plan and shown in the row; late NXT plan; no 08:00:03 gate for the ladder; 즉시매수 (one ka10004 book, best ask vs the ladder's condition price, recorded ladder bought now against the displayed size, paper only). Families EVENT_ONLY_VISIBILITY, QUIET_SYMBOL_NOT_EVALUATED. GitHub #242. SOURCE_FIXED, CI pending (build 1.4.5 when the owner asks for the next APK). The exact cause on the owner's stock of 12-08 is NOT known (no device data of that day): the row now says it next time.

## #276 - 1.4.5 supply-demand export of 2026-12-08 (267270 HD건설기계)
Owner: 'find the supply-demand errors and give the apk' (STOCK_ERROR_HISTORY 12-08 09:04, 20 of 42 parts). Found: (1) NXT 08:00-08:50: 139 NXT prints, never an NXT 0D book (ask / size 0) while every print from 08:01 was at or below the condition price 82,100: silent, nothing placed; (2) KRX: books at 09:00:12 (ask 81,900), 09:02:16 (80,200), 09:03:55 (80,500) all inside the condition, the plan existed only from the first print at 09:03:57, and no order followed because the paper fill wants a 3-second-old book; (3) no row said why no plan existed at 07:50 / 08:50. Fixed: print-volume proxy for NXT without a book; a book message builds the late plan; a waiting plan reads the official book itself every 5 s (same rules as 즉시매수); GMO_D1_NO_PLAN_V145 reasons and a planner status in the snapshot. NOT determined: why the plan loop built no plan at 07:50 / 08:50 (no error row) - the new reason rows answer it. Open owner decision: the ladder buys whole shares only (3 shares = 245,700 won of 400,000 won for an 82,000 won stock). GitHub #243. SOURCE_FIXED, CI pending.

## #277 - 1.4.6 즉시매수 button on every supply-demand buy-wait row (2026-12-08)
Owner: 'there is no button on the buy-wait row'. The 1.4.5 button needed a plan status, which a D+1 candidate row does not have until its plan exists. Now shown for every supply-demand row (source gmo / gmo flag / plan status). Family OWNER_RULE_PARTIAL_SCOPE. GitHub #244. SOURCE_FIXED, CI pending.

## #278 - 1.4.7 supply-demand split 60 / 25 / 15 % and HD건설기계 set to 4 shares (2026-12-08)
Owner: HD건설기계 (267270), condition 82,100, price fell to 80,000, only 1 share bought at 81,400: split 60 / 25 / 15 %, ledger position 4 shares; the limit (500,000 won) is seed 2,000,000 / 4 holdings from the operation settings, never fixed in code. `gmo_ledger_fix_v146` sets the position once (engine functions, state copy first). GitHub #245. SOURCE_FIXED, CI pending.
