# Before ANY real (live) order of the 스와핑 strategy - mandatory checklist (owner 2026-12-06: "remember this for real trading, save it to memory or GitHub")

Status today: 스와핑 is a PAPER strategy (swap_v133.py: "The strategy opens NO real order: real broker orders stay disabled"). Nothing below is implemented for live use. Read this file FIRST whenever the owner asks to trade 스와핑 (or candidate 1 / 4 / 6) with real money, and give every item a written verdict in the version issue.

## What the paper model assumes that a real account cannot do
1. **Resting orders for every signal.** The paper engine queues a resting limit order for EVERY coin that gives a signal (up to 41 on a market-wide panic day, ENTRY_EDGE section 66) and decides at the fill day which orders get one of the 5 slots (research coin order / turnover rank). A real account reserves cash for every resting buy: it cannot hold 41 orders. The live version must place only as many orders as free slots and cash allow, in a stated priority, and the research must be repeated with THAT rule (the result will differ from the tables).
2. **No daily entry limit (1.3.9, owner 2026-12-06).** With the 2-a-day limit lifted, up to 5 entries fill on the same day: 5 orders resting at once = the whole account in one market event (research: 2024-01 .. 2026-12-05, 200만원: 12,695,392 won against 7,690,033 won with the limit, but the month-end fall 10.4 % against 7.3 % and 2026-12 -368,777 won against -68,471 won). The owner accepted this for PAPER; decide again for real money.
3. **Price rounding.** The limit prices (candidate 4: 4 % below, candidate 6: 8 % below, candidate 1: 1 % above) are exact numbers in the engine; Upbit / Bybit accept only valid tick sizes (호가 단위) and minimum order amounts. Round to the tick on the side that keeps the order resting, and re-test the 0.4 % 'through' fill rule against the rounded price.
4. **Fill realism.** The paper fill is judged on the FINISHED daily candle (low / high 0.4 % through the limit). A real resting order may fill earlier in a falling book, partially, or not at all; a panic-day book can be empty. Measure the real fill rate before trusting the tables.
5. **One position per coin** (the program rule) is stricter than the research sim (which allowed several): the live results differ slightly from the research tables.

## Exchange rules to confirm from the OFFICIAL documentation before the first live order (NOT verified in this repository)
6. **API rate limits.** Upbit limits order requests and other requests per second per account / IP (and Bybit its own limits); a panic day with dozens of orders and cancels can reach them. Honour the remaining-request headers, back off, and never retry blindly. The paper scan thread today only READS (public candles, 0.165 s between requests, marks every 60 s).
7. **Market-order-disruption rules (시장 질서 교란 / 허수성 주문).** Repeated placing and cancelling of orders without intent to trade can be sanctioned. The strategy holds a resting order for one day and cancels what is unfilled; many orders on a panic day multiply the cancels. Confirm the exchange's definition and keep the number of orders / cancels small and explainable.
8. **Bybit short leg (candidate 1).** A perpetual account, margin, funding payments and liquidation rules are not modelled (the research uses 1x, funding of the holding period as a cost, Binance funding as the Bybit proxy). A real short needs its own checks (account eligibility, leverage fixed at 1x, margin buffer, borrow / funding changes). The paper short does not prove any of this.
9. **Tax, withdrawal and savings.** The 20 % monthly withdrawal / loss refill (1.3.8) is an internal bookkeeping of the paper account; for a real account it means real transfers: decide what they are before building them.

## How to use this file
* A live-trading request is NOT a code change request first: answer with this checklist, list what is missing, and propose the smallest safe step (paper with the live order-count rule, then tiny size).
* Every item gets a verdict (DONE / NOT DONE / NOT APPLICABLE + evidence) in the version issue; the owner decides each open item.
* Never claim broker or device verification from CI (AGENTS.md).
* Verdicts of 2027-01-02 and the list of missing parts: `LIVE_TRADING_INVENTORY.md`.
