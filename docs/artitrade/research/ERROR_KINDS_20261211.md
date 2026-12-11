# Common error kinds across all strategies, 65-part error export of 2026-12-11 (owner 2026-12-11)

Source: every error-like row of the export (read-only): `stock/ARTITRADE_D.sqlite3` issues (13,652), coin MA wallet issues (136,075), GMO `gmo_issues` (3,404), `stock/runtime_errors.jsonl` (3,518 rows = 23,061+ occurrences), `AT_CLOSE_PAPER` failed API calls. Tool: `tools/artitrade/analysis/errscan.py` (groups by source + code + normalised message; digits, codes, coins, timestamps removed). Criterion (owner): an error that is still happening in the last 24 h counts as an error even if a version "fixed" it. "Last 24 h" = the 24 h before the last row of that source (stock 12-11 09:05, coin 12-11 08:54). Only the 2026-11-20 .. 12-11 window exists (ledgers were reset 11-20 and 12-04; older history is gone). Hypotheses are inferences, not verified on the device.

## Top kinds (all strategies; "new" = not reported to the owner before this note)
| # | Kind (source · code · message) | Count | First → last | Active days | Per active day | Last 24 h | Where | Hypothesis (evidence) |
|---|---|---|---|---|---|---|---|---|
| 1 | **NEW** coin · `MA_V014_HELD_EXIT_BLOCK` · `BOOK_STALE` (held position's exit refused: order book older than the limit; ERROR) | 109,990 | 11-21 → 12-11 | 21 | 5,238 | 115 | coin MA all frames, every coin | app/data: Upbit WS book not refreshed for the held coin (age median 32.6 s, p90 70.4 s over the last 24 h). 11-21..11-28 up to 29,047/day, since 12-05 ~30–750/day |
| 2 | **NEW** same code · `NATIVE_BOOK_PROCESSING_TIMEOUT` | 11,154 | 11-21 → 12-11 | 21 | 531 | **493 (now the main part)** | coin MA | app: the native book handler times out (CPU / GIL, like the stock lock waits) |
| 3 | **NEW** same code · `BOOK_STALE_AFTER_TICKER` | 7,316 | 11-21 → 12-11 | 21 | 348 | 13 | coin MA | app/data: ticker arrives but the book does not |
| 4 | known · stock runtime_errors `v017_fix14_frame_repair` · `ConnectionError: api.kiwoom.com Max retries` (+ same as `UNHANDLED_EXCEPTION` in issues: 2,936 + 279 `day`) | 23,061 occurrences | 11-23 → 12-10 | 9 | 2,562 | 7,672 | stock frame repair (all stock strategies' bars) | phone network / DNS (see #17) AND app: the repair loop retries every symbol again and again without backing off (the same symbol 31 times) |
| 5 | **NEW** coin · `MA_BOOK_PROCESS_FAIL` · `KeyError: 'high'` (+ `MA_BOOK_KEYERROR_SOURCE_V088` 287) | 4,596 | 11-21 → 11-21 | 1 | 4,596 | 0 | coin MA | app bug, one day only (fixed since; not seen again) |
| 6 | **NEW** coin · `MA_BOOK_PROCESS_FAIL` · `ValueError: NL1118_RESTING_SELL_MISMATCH` | 1,589 | 11-21 → 11-21 | 1 | 1,589 | 0 | coin MA resting sells | app bug, one day only (not seen again) |
| 7 | known · stock `FIX5_FRAME_UNVERIFIED` (day / 5m... / hour: "official completed bar not verified, retry") | 3,124 + 447 + 129 | 11-23 → 12-11 | 15 | 208 (day) | 263 + 30 + 8 | stock bars, all strategies | normal-looking WARN but never ends: the official bar check cannot finish (same network / rate cause as #4) |
| 8 | known · `GMO_0D_RESUBSCRIBE` ("D+1 book missing / > 3 s: re-register") | 3,000 | 11-23 → 12-10 | 14 | 214 | 423 | 수급매매 | data: quiet symbols send no book (the stock codes ARE in `issues.details.codes`, see the correction below) |
| 9 | **NEW** GMO · `FLOW_SCAN_ERROR` · "N or more earlier personal net flows missing" (+46 Read timeout) | 2,436 | 11-20 → 12-01 | 11 | 221 | 0 | 수급 scan | Kiwoom data gap; not seen since 12-01 |
| 10 | known · `TICK_PROCESS_DELAY` "judgement delayed, old tick not used for a fill" | 787 | 11-23 → 12-09 | 13 | 61 | 0 | stock paper fills | app/phone load (GIL); stopped after 12-09 |
| 11 | known · `FIX8_DB_GATE_CONTENTION` "evaluation lock wait > 1 s" | 765 | 11-23 → 12-10 | 14 | 55 | 52 | stock paper orders | app: a long task holds the database lock |
| 12 | known · `MARKET_STREAM_DISCONNECTED` | 609 | 11-23 → 12-11 | 15 | 41 | 154 | stock feed | phone network / Kiwoom (cluster 12-09 09:36–09:52, 12-10 10 h) |
| 13 | **NEW** stock · `ANDROID_KIWOOM_FEED_FATAL` ("Kiwoom real-time engine stopped by an exception; restarted") | 487 | 11-23 → 12-11 | 8 | 61 | 1 | stock feed engine | Kiwoom server: 275 `JSONDecodeError` (non-JSON reply) mostly on 12-05 (292 that day), ConnectionError 82, ReadTimeout 66, 502 Bad Gateway 2 |
| 14 | **NEW** GMO · `GMO_BOOK_INVALID` ("D+1 KRX ask depth zero ...", "no valid ask") | 459 + 172 | 11-19 → 12-08 | 4 | 158 | 0 | 수급 | data: empty book at the open |
| 15 | coin · `COIN_QUEUE_ACCEPT` / `COIN_QUEUE_REJECT ALREADY_HELD / POSITION_LIMIT` | 415 / 202 / 62 | 11-21 → 12-10 | 20 | 21 | 4 / 1 / 0 | coin MA | normal INFO (queue decisions), not errors |
| 16 | known · `V19_VENUE_SWITCH` | 254 | 11-23 → 12-11 | 15 | 17 | 13 | stock | normal INFO |
| 17 | known · `KIWOOM_DNS_LAST_GOOD_V0710` (+`KIWOOM_NET_DIAG_V0740` 45, `stock feed down`) | 163 + 45 | 11-29 → 12-11 | 13 | 13 | 25 | stock network | phone DNS / network (system resolver cannot resolve api.kiwoom.com, the last good address is used) |
| 18 | **NEW** `ENTRY_SKIPPED VN_PREPLANNED_DN_ENTRY_OWNER` | 102 | 11-19 → 12-08 | 5 | 20 | 0 | 수급 | normal (owner-rule skip), not an error |
| 19 | **NEW** `V017_PENDING_AUDIT_NOT_VERIFIED` / `FAST_1M_REPAIR_BACKPRESSURE` / `FIX14_REST_QUEUE_FULL` | 93 / 63 / 40 | 11-23 → 12-10 | 4–11 | 9–16 | 0 / 0 / (yes) | stock repair | same cause as #4 (repair queue full, calls fail) |
| 20 | **NEW** coin · `MA_V061_OFFICIAL_CANDLE_VERIFY_RETRY` `ReadTimeout` | 42 | 12-01 → 12-09 | 3 | 14 | 0 | coin MA | Upbit server / network |

## Findings that matter (highest first)
1. **Coin MA cannot sell a held coin while its book is stale (#1–#3: 128,460 refusals in 21 days; 12-10 = 592; last 24 h = 621, of them 493 `NATIVE_BOOK_PROCESSING_TIMEOUT`).** A refused exit is a delayed stop. Not proven here whether a delayed exit changed a result (the 36 loss exits were not matched to the refusals). Needs the coin MA engine owner to confirm.
2. **The Kiwoom connection errors (#4, #7, #12, #13, #17, #19 — 28,000+ rows) are one family:** the phone cannot reach / resolve api.kiwoom.com in clusters (09:36–09:52 on 12-09, 10–14 h on 12-10) while the frame-repair loop keeps retrying all symbols (a symbol was retried 31–32 times) — retry storm, no back-off. Still ongoing in the last 24 h.
3. **Two coin bugs of 11-21 (#5 `KeyError: 'high'`, #6 `NL1118_RESTING_SELL_MISMATCH`, 6,185 rows) did not return after that day** — confirmed gone in this window.
4. Many rows are normal INFO/WARN (#15, #16, #18) and should not be counted as errors.

## Code-fix candidates (file / function by name, not verified; the code was not touched)
| Kind | Candidate |
|---|---|
| #1–#3 coin held-exit block | `ma_v067_coin_runtime.py` (the `MA_V014_HELD_EXIT_BLOCK` branches: book age check / native book timeout): allow the exit on the ticker or REST book when the WS book is older than the limit (paper first, R15), and log the held position id once per minute instead of every refusal |
| #4, #7, #19 retry storm | `stock_pending_recovery_v017.py` (`v017_fix14_frame_repair`, `FIX5_FRAME_UNVERIFIED`): exponential back-off per symbol and a global stop while the DNS / feed-down state is on; share the 1.4.8 Kiwoom pace limiter |
| #13 feed fatal | `feed_retry_v0710.py`, `android_runtime_v078.py`: treat a non-JSON reply (`JSONDecodeError`) as a throttled retry, not as a fatal stop (292 on 12-05) |
| #17 DNS | `dns_last_good_v0700.py` is working as designed; the cause is the phone network |
| #8 | see the correction: stop re-registering the 0D book for codes that are not held / not waiting |
| #11 lock waits | the long task that holds the DB gate (`FIX8_DB_GATE_CONTENTION` row has no task name: add it) |

## Correction (owner, same day): `GMO_0D_RESUBSCRIBE` DOES carry the stock codes
My earlier note ("no stock code in the row") was wrong: the codes are in `issues.details` as `{"codes":[...],"group":"1|2","broker_order_sent":false}` (I had only read the message column). Unpacked from all 3,000 rows (11-23 → 12-10, 14 trading days; 5,337 code events, **8 distinct codes**; rows list 1–6 codes, 1,866 rows with 1 code):

**(1) Re-registrations per stock** (all 8; top-20 list is shorter than 20)
| Code | Name | Events | Days (of 14) | Candidate status now (`gmo_candidates`) | Of which 09:00–09:30 |
|---|---|---|---|---|---|
| 004590 | 한국가구 | 974 | 10 | 후보 제외 | 208 |
| 001060 | JW중외제약 | 815 | 14 | 후보 제외 | 206 |
| 006140 | 피제이전자 | 793 | 5 | 후보 | 121 |
| 003380 | 하림지주 | 785 | 10 | 보유중 | 131 |
| 000680 | LS네트웍스 | 766 | 14 | 보유중 | 170 |
| 031330 | 에스에이엠티 | 540 | 9 | 후보 | 105 |
| 241560 | 두산밥캣 | 405 | 3 | 후보 | 51 |
| 267270 | HD건설기계 | 259 | 2 | 후보 (account holds 4 shares) | 31 |

**(2) Per day** (events / distinct stocks): 11-23 298 / 4 · 11-24 334 / 5 · 11-25 362 / 5 · 11-26 380 / 6 · 11-27 329 / 3 · 11-30 76 / 5 · 12-01 124 / 4 · 12-02 96 / 3 · 12-03 307 / 5 · 12-04 78 / 3 · 12-07 522 / 5 · 12-08 321 / 6 · **12-09 1,092 / 7 · 12-10 1,018 / 6**.

**(3) Time of day:** 09:00–09:30 = 1,023 of 5,337 events (19.2 %; rows 535 of 3,000 = 17.8 %) — the window is 7.7 % of a 390-minute session, so about 2.3 times its share; the other 4,314 events (80.8 %) are spread over the day.

**(4) Consecutive days seen:** 001060 and 000680 on all 14 trading days (streak 14); 004590 and 003380 up to 4 in a row (10 days in total); 031330 3 in a row (9 days); 006140 3 in a row (5 days); 241560 2 (3 days); 267270 2 (2 days).

Reading (inference, not verified on the device): the book is re-registered for codes that no longer need it. 001060 and 004590 are `후보 제외` since 11-23 yet they account for 1,789 of 5,337 events (33.5 %); 003380 and 000680 show `보유중` in `gmo_candidates` although the account state holds only 267270 (003380 sold at its resting take-profit on 11-25 15:20, 000680's fills end 11-19 13:27) — the status was never updated, so they are re-subscribed every day until 12-10. Fix candidate (name only): `gmo_d1_preplan_v097.py` / the 0D watch list: build it from "waiting plan or held position" instead of from every row ever stored in `gmo_candidates`, and set a closed position's candidate status to a closed value. The `broker_order_sent` flag is false in the rows I checked (no broker order involved).
