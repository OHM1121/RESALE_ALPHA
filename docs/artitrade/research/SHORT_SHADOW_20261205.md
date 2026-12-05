# Virtual short on Bybit - first ledger (export 2026-12-05 09:57, app 1.2.x) - rule R21

**Question (owner):** why does the long leg win 80 %+ and make money while the four short rules all lose? (Upbit coin reference 5m long had been bad.)
**Data:** `coin/short_ref/short_paper.sqlite3` (reset 12-04 23:35; entries 12-04 23:35 .. 12-05 08:09), `coin/short_shadow_v108.jsonl` (also holds the rows before the reset, 12-04 16:51 on), status file. `short_ma` has 0 positions (no MA signal yet). The export holds no Upbit coin positions (reset), so Upbit numbers below are from earlier sections only. No script needed beyond sqlite / json counting (aggregates only, no raw ledger committed).

## Facts
* 34 closed trades (distinct signals), 14 symbols, ~9 hours, one night in which BTC 24 h at the signals was -16.6 % .. +1 % (a crash / bounce). Every trade has six legs, so the 169 closed positions are the SAME 34 trades seen six times.
* Targets are 2 / 3 / 3.5 / 4 % (5m / 30m / 60m / day). The reference-bar stop (= bar range) is median 7 % (5m), 13 % (30m), 12 % (60m), 18 % (day), max 51.8 %.
* All closed positions: n / wins / avg net % / KRW

| rule | n | wins | avg % | KRW | without EVAAUSDT (n / KRW / wins) |
|---|---|---|---|---|---|
| LONG (simple) | 32 | 30 | +1.81 | +49,666 | 25 / +25,416 / 23 |
| LONG_FULL (real exits) | 28 | 18 | +2.63 | +99,155 | 21 / +73,540 / 11 |
| SHORT_SAME | 23 | 17 | -3.25 | -86,505 | 16 / **+32,905** / 14 |
| SHORT_FULL | 26 | 12 | -3.09 | -78,295 | 19 / **+15,328** / 9 |
| SHORT_MIRROR | 32 | 2 | -2.70 | -87,250 | 25 / -56,849 / 2 |
| SHORT_FULL_MIRROR | 28 | 5 | -2.77 | -105,014 | 21 / -77,152 / 5 |

* EVAAUSDT (a pump / collapse coin: 4.40 -> 1.83 -> 0.40 -> 0.57 in 16 h) is 9 of 39 fills; two SHORT_SAME stops on it cost -43 % and -52 % (stop width 52 %) = -95k of the rule's -86k.
* Exits of the simple legs (jsonl, 196 exits): LONG 34 TARGET + 3 STOP (median hold 4 min); SHORT_SAME 20 TARGET + 8 STOP; SHORT_MIRROR 34 STOP + 3 TARGET (by construction: the long's wide stop is its target, the long's small target its stop).

## Reading
1. A small target with a wide stop wins often and loses big: LONG and SHORT_SAME both have a high hit rate (94 % / 71 %) - a hit rate says nothing about profit here. The mirror rules lose almost always by construction.
2. "All four shorts negative" is mostly one coin and the two mirror rules: without EVAAUSDT SHORT_SAME / SHORT_FULL are positive; SHORT_MIRROR / SHORT_FULL_MIRROR stay negative.
3. The long wins because after the fill at the reference low the price bounced in 34 of 37 trades within minutes (night after a crash). One regime, 34 trades, optimistic fill (touch of the limit = fill) - not a result.
4. Link state: status file shows last_error "No address associated with hostname" (304 errors, last 09:40) = the phone's internet was out; fixed in 1.2.6 (status was judged by cycle end).

## Earlier findings
* C22 (short idea, falling market): CANNOT TEST yet (34 trades, one night); the two same-exit shorts are positive without one pump coin, the mirror shorts negative - direction not contradicted, not confirmed.
* C5 / C4 (Upbit reference 5m win 54 %, 30m 12 %): not comparable (different exits, universe, regime); the owner's "7 %" is not in the index.

## Open
Funding not seen yet (jsonl funding_pct 0.0 at these hold times); stop width cap for shorts (52 % stop is not executable in real, R15) - owner decides; need >= 3 days incl. a rising spell.

## BTC state at the entries (owner question 2026-12-05, `btcstate.py`)
BTC = KRW-BTC 1-hour closes from the public Upbit API (proxy for BTCUSDT). Upbit set = 201 coin positions entered 11-21..11-29 (the only Upbit ledger on disk; the 12-04 ledger is not); Bybit set = 37 virtual-short fills 12-04 16:51 .. 12-05 09:54. Hindsight, small n, no multiple-comparison correction.
* Daily: BTC below its daily MA20 / MA60 / MA120 at **100 %** of the Upbit entries and of the Bybit fills -> constant, cannot explain who lost.
* Upbit, reference bar (n 73): BTC 1h below MA120 -> win 16 %, mean -0.77 % (n 36) vs above 40 % / -0.11 % (n 37); reference 5m: 28 % / +0.25 % (n 14) vs 78 % / +1.67 % (n 14); BTC 1h RSI14 < 40: 26 % / -1.07 % (n 19) vs 29 % / -0.21 % (n 54). MA (n 103): below MA120 47 % / -0.93 % vs above 60 % / -0.62 % (n 10): no clear difference. Reference BIG losses (<= -2 %, n 20): BTC above 1h MA20 / MA120 in 75 % / 70 %, RSI14 > 60 in 60 % (small losses 34 % / 25 % / 6 %) = entries after a BTC rally, whereas many SMALL losses sit below MA120.
* Bybit (37 fills): BTC below 1h MA20 / MA60 / MA120 in 95 / 100 / 100 %, RSI14 < 40 in 92 %, 24 h change negative in 95 % (below -2 % in 86 %): one oversold-crash state. LONG won (34) and lost (3), SHORT_SAME won (18) and lost (8) in the SAME state -> BTC state does not separate them.
* Same BTC state, opposite result: Upbit reference with BTC under 1h MA120 wins 16 %, Bybit LONG_FULL (the real exit process) in the same state wins 64 % (18 of 28) -> BTC moving average / RSI is not what decides these results.
