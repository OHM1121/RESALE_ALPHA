# 채움 (idle-seed filler) of 마켓패닉 - implementation plan (owner 2026-12-13, 1.6.7, issue #297)

## Goal
패닉 / 상대 저평가 trade only some times a year; the seed idles in between. 채움 is a FOURTH sleeve of the ONE 마켓패닉 account (coin, PAPER only, R28) that uses the idle seed for short holds and gives the room back when a 패닉 / 상대 저평가 / trend entry needs it.

## Rule (research: `research/SHORT_TERM_SEARCH_20261212.md`, R35 sections; 5-minute bars, 20 liquid coins, 3 years)
| Item | Value |
|---|---|
| Signal | at the close of a 5-minute bar: BTC 1-hour (12 bars) return <= -2 %; the coins whose 1-hour return is <= BTC's; the 3 deepest |
| Buy | market, live price +0.1 % slippage, at most 8 s .. 2 min after the bar close; 10 % of the account equity per buy; one position per coin; 12 open over all sleeves; cash <= equity |
| Sell | +3 % resting LIMIT sale (fills AT the target, no slippage, R35; bars after the entry bar only); 24 hours later a market sale (-0.1 %); NO stop |
| Yield | a 패닉 fill / 상대 저평가 entry / trend entry that finds no room (cap, cash, the same coin held by a FILL position) sells the worst-marked FILL position at the market mark (-0.1 %) first |
| Pause | strategy 'coin/panic' paused or a warned market: no new buy; held positions keep their exits |
Research result over 패닉 + 상대 저평가 alone (R35, 2,000,000원 account, 200,000원 per buy): +939,609원 in 3 years (2024 +588,143 / 2025 +159,108 / 2026 +192,358원). The app sizes by 10 % of the equity (compounding) instead of a fixed 200,000원.

## Build
* `market_panic_engine_v159`: `SIZE['FILL']`, `fill_signals`, `fill_exit`, `preempt` (used by the PANIC fill and the REL entry), the daily scan skips FILL positions.
* `panic_filler_v167`: one daemon thread, Upbit public 5-minute candles + one ticker call per bar; the account state is read-modify-written inside `LOCK`, shared with `market_panic_v159.run_days` (which re-reads the state inside the lock).
* `market_panic_ledger_v159`: columns `entry_at` / `exit_at` (epoch seconds) in `swap_positions`; screen rows (name "채움", hold until entry + 24 h, reasons).
* status: `coin/panic/panic_filler_status.json` (in the export).

## Plan A (chosen) vs plan B (rejected) - R14
* A: a sleeve of the existing account with its own thread, the engine decides room and yielding. Downsides: the account state is written by two threads (lock + re-read); the 20-coin list is fixed (a delisted coin is skipped by the warned / dead-market guards); the entry uses the live price at the poll, not the next bar's open.
* B: a separate wallet for the filler. Rejected: it cannot yield room to 패닉 (the research gain comes from the yielding: 2025 +6,253원 without it vs +159,108원 with it).

## Not verified / limits
Device behaviour; survivorship (the 20 coins are liquid TODAY); 5-minute bar replay (order inside a bar unknown, the entry bar is not counted for the target); the live price replaces the next bar's open; the yielded sale price is the ticker at the daily scan (09:03 KST), not at the fill time of the 패닉 order; limit BUYS for the filler were tested and are NOT better (no change to the market buy).
