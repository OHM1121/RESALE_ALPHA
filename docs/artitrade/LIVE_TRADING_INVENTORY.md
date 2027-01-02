# 실전 매매본: what the PAPER program has and lacks (2027-01-02, source of 0.4.3)

Owner 2027-01-01: "현재 가상매매본에 뭐가 없고 뭐가 있는지 파악해서 실전 매매본 만들어보자". Read with `LIVE_TRADING_PRECONDITIONS.md`. CONFIRMED = read in the source or the official page; UNVERIFIED = nobody has checked.
No real order can be placed today: `set_live(True)` is refused in the engine and in the PC bridge (`SIMULATED_ACCOUNT_ONLY_NO_BROKER_ORDERS`).

## What exists
| Part | State |
|---|---|
| Keys at rest | Windows DPAPI, Kiwoom and Upbit only. CONFIRMED |
| Order journal | prepared -> sent -> filled / no fill / partial / ambiguous, an order is not sent twice under one key. CONFIRMED in source |
| Upbit order | limit FOK only, `fok()` of the vendor core. CONFIRMED in source, never used from the PC |
| Kiwoom order | FOK only, KRX. CONFIRMED in source, never used from the PC |
| Auto halt | the market is switched off after an ambiguous or partial order. CONFIRMED in source |
| Wired to the order path | stock MA, 종가베팅, 수급매매, stock MarketTrend, coin MA. CONFIRMED in source |
| Private feeds | Kiwoom 00 and Upbit myOrder / myAsset readers. CONFIRMED in source |

## What is missing
| # | Part | Why it matters |
|---|---|---|
| 1 | 유니파이드 전략, 스와핑, 마켓패닉, 뉴스매매 have no order path | they write their own paper ledgers |
| 2 | USDT perpetual account (orders, margin, funding, liquidation) | the SHORT account of 유니파이드 전략, 60 % of the seed in a bear market, cannot trade at all |
| 3 | Resting limit orders and their cancel | the vendor core only knows FOK; LONG / FLUSH / FILL targets rest for hours |
| 4 | Real balance against the ledger, at start and after every fill | nothing stops the two from drifting apart |
| 5 | Loss limits: per order, per day, per account; one stop button for everything | none exists for real orders |
| 6 | The real fill price in the ledger | the Upbit path books the strategy's trigger price, the real one is only in the journal |
| 7 | Valid price ticks and plain digits | the vendor core sends the strategy's price unrounded |
| 8 | Partial fills | a partial fill halts the market; the strategies do not know how to hold a part |
| 9 | Restart while an order is open | not tested with a broker |
| 10 | Separate real and paper ledgers and screens | one shared switch per market today |

## Decision (owner, 2027-01-02)
"모의투자는 지금 프로그램이고 실전 매매는 지금거 기반으로 새로 v0.0.1로 만들어"; then: no arming step, the paper program will NOT run beside it, and the screens stay those of the current program.
So 실전 0.0.1 is the SAME source built as another edition (`ARTITRADE_PC/artitrade_pc/edition.py`): own exe name, own data folder `%APPDATA%/ARTITRADE_LIVE`, own keys, own ledgers. The paper edition is unchanged and still refuses real orders.

## How 실전 works (2027-01-02, second pass)
The strategies run as before and write their own ledgers; the vendor core stays disarmed. `live/trader.py` sees each new fill within about two seconds and makes it on the real account; `live/overlay.py` puts the real quantity, price and profit into the records, so every existing screen shows the account. Strategies: 마켓트렌드, 주식 MA, 종가베팅, 수급매매, 뉴스매매, 유니파이드 전략 with both halves (Upbit spot, Bybit USDT perpetual). Resting limit orders of 유니파이드 전략 rest at the exchange.
It trades whenever it runs and has keys. Every record the paper program keeps about its own trades (post-exit high, buy indicators, audits) is kept. Off in both editions: the record-only mirror shorts and the record around market lows. Not started in 실전: 스와핑, 마켓패닉 (nothing to sell there).

### Rules for real money
- **Seed = the most a strategy has at work**, however much is in the account: cost held + buys on their way + the new buy <= seed in 계좌 설정. 복리 strategies (종가베팅, 수급매매, 유니파이드 전략) add what they really earned; every strategy subtracts what it really lost.
- **계좌 내 모든 시드 활용** (a box beside the seed, one per strategy, 실전 only, owner 2027-01-02): the limit is the CASH of the account instead of the seed. The typed seed stays saved and counts again from the next order when the box is cleared. The engine's wallet follows the cash about once a minute (`android_operation_bridge.follow_cash`, `LIVE_CASH_SEEDS.json`), so order sizes and slots grow and shrink with it; time frames share it by their typed seeds, stopped frames get none. Several boxes on one account: whoever has a signal first uses the cash first. 유니파이드 전략 keeps its own split between spot and futures and uses each exchange's own cash.
- **No time frames in 실전** (owner 2027-01-02). A strategy is its buy signals, those that were on in the paper program: 주식 MA = 30m, 마켓트렌드 = 30m + 60m + day (`strategy_pause_v0730.SIGNALS`; every other signal is retired, no switch brings it back). The signals of 마켓트렌드 are one wallet: one seed, one cash, one number of positions, a stock is bought once. The three rows of the engine's `accounts` table are kept equal by a trigger inside the same transaction (`market_trend_wallet_v054`), realized results add up. Exits stay those of the signal that bought. Settings have one line per strategy (first values 2,000,000 won / 10 and 6,000,000 won / 19, the sums of the paper program). `live/overlay.py` takes the frame out of every row before a screen sees it. The paper program is unchanged.
- **Sale prices fixed by the purchase wait at the exchange from the purchase on** (owner 2026-11-27 R15, 2027-01-02; `live/resting.py`): targets as limit orders, the remaining shares under a KRX stop-limit order (trde_tp 28, limit 3 % under the trigger). Stock MA, 마켓트렌드, 종가베팅, 수급매매, 뉴스매매; at Upbit the +3 % sale of FILL (Upbit has no stop order). One share stands in one order only: where one target takes everything, the stop rests and gives way within 0.5 % of the target. KRX stop orders end with the day, so they are placed again every morning; before 09:00 / after 15:30 and at NXT a stop is a sale by signal. A sale by signal takes the waiting orders back first. Cancelled by the owner at the broker: left alone for ten minutes.
- **Kiwoom's own notices** (00 fills, 04 balance, 0s session, 1h VI; `live/notices.py`) ride on the engine's one connection; a refused registration never reaches the engine. They only make things faster: without them every check still runs by inquiry.
- **Before a purchase** (ka10100, once a day per stock, and 1h): investment warning / risk, short-term overheating, liquidation trading, suspension, administrative issue, VI halt, or a state that cannot be read = no purchase.
- **SOR** (KRX and NXT, the better one) for purchases, sales and targets of stocks NXT takes; a refusal sends the same order to KRX at once and keeps that kind of order at KRX for the day. Whether Kiwoom takes market / IOC orders as SOR and what it saves is UNVERIFIED.
- **Daily comparison** (ka10170, after 20:10; `live/audit.py`): quantity, amount, fees and taxes per stock against the book; a difference goes to the error list. Stocks the owner traded himself that day are not compared.
- **A lost order** is matched by side, size and price, and called "never placed" only when the account holds no unexplained shares.
- **Trading days**: orders follow the engine's calendar (`krx_session_v041`): closed days, and days with other hours. 2027-01-04 opens at 10:00 without an NXT pre-market. The vendor core still takes 09:00 for granted: on such a day it finds its morning candles missing and gives fewer signals, never more.
- Cash at Kiwoom = the smaller of 100%종목주문가능금액 and d+2추정예수금, never below 0: no credit on shares already held, nothing that is owed at settlement (an unpaid balance would make the broker sell the owner's shares).
- It sells only what it bought. A symbol the account already holds from elsewhere is never bought. A futures coin is never ordered against a position held the other way.
- An order is written down before it is sent and never sent again without a clear refusal by the gateway. An order without an answer is looked up; the market buys nothing meanwhile.
- Less in the account than in the book for three minutes of an open market: the owner sold it, the book follows the account. A futures position closed by the exchange is booked with the exchange's own closed P&L.
- A short carries a stop at the exchange at 1.62 x entry (mark price, whole position), behind the engine's own exit at +60 %, for the time the program is off.
- The margin mode of the futures account is not changed while it holds any position.
- One Kiwoom token for quotes, real-time feed and orders. Account lists are read to the last page.
- The order book file is copied after every change and restored from the copy when it is damaged or missing; the copy goes into the daily and the manual backup.

### What paper needed and real money does not (`real_fill_v0440.py`, 실전 only; the paper program keeps its rules)
Paper has to prove every share it books from a displayed quantity. In 실전 the exchange decides, so the engine asks for the whole amount and the price limit stays:
- 주식 MA / 마켓트렌드 bought no more than the first ask showed, 종가베팅 a fifth of it, 수급매매 the displayed size: now the budget.
- A held stock without a fresh book was not sold (종가베팅 put a stop off 141 times in the paper ledger): the trade just printed takes the place of a missing or old book. A 종가베팅 holding due today is judged once more at the end of its day.
- 강제매도 sold no more than the first bid and failed without one: the whole holding. What the strategy's own book refuses is sold from the real account (`Trader.force`).
- A new signal is seen within 0.2 s by asking every ledger for its newest row (`signals.Marks`); before: up to 2 s.
- The two repairs that write purchases of past days into the ledger (`gmo_ladder_repair_v105`, `gmo_ledger_fix_v146`) do not run.

### What paper could ignore and real money cannot
- A purchase that was refused, came too late or found no cash stayed in the strategy and kept its place and money: after a minute it is ended in the strategy's book (`Trader.tidy`), never while an order is open, an answer is missing or the account cannot be read.
- A split or reverse split, a key of another account, a PC clock set back, a sale that cannot be made for five minutes, a stock far under its stop without a signal: followed or said in the error list.
- Limits are kept inside the day's price range; refused resting purchases are offered again once a minute, 20 times at most.
- Texts that said no real order is sent (즉시매수, 강제매도, tray, sell inquiry) say what really happens.

| Precondition | Verdict for 0.0.1 |
|---|---|
| 1 resting orders | fixed targets and stops wait at the exchange from the purchase on; purchases in the regular session: immediate-or-cancel; NXT: up to 15 s, then cancelled; 유니파이드 전략: real resting orders, withdrawn with the strategy's own |
| 2 entries a day | OPEN, owner decides |
| 3 price rounding | KRX table (hanwhawm.com), Upbit KRW table, Bybit tick size from its instrument list |
| 4 fill realism | every order keeps the engine price beside the real one; no data yet |
| 5 one position per coin | see the rules above |
| 6 rate limits | Kiwoom 5 a second for orders, 1 a second for balances, kept by the client; a refusal for too many requests is repeated |
| 7 market-order-disruption rules | UNVERIFIED |
| 8 perpetual leg | BUILT for Bybit, one-way, isolated, UNVERIFIED with a real account |
| 9 savings / moving money between spot and futures | NOT BUILT: needs a withdrawal right the keys must not have; the owner moves it |

No limit on the loss of a day exists.

### Checked, and not checked
Checked without network: `test_live_edition.py`; `test_live_storm.py` and `test_live_storm_coin.py` run the real clients against pretended servers that cut lines, answer late or twice, refuse, drop tokens and restart the program (set STORM_FROM / STORM_N for more). Nine bugs planted on purpose were all caught. All 114 stock fills of the paper ledger replayed: realized profit within 3 won per strategy.
The pretended servers follow the official field lists (github.com/Kiwoom-Securities/Kiwoom-REST-API, docs.upbit.com, bybit-exchange.github.io/docs/v5), not recorded answers. **No order has ever gone to a real account: the first one is the first real proof.**

## 시세·호가가 끊겼을 때의 매도 (오너 2027-01-02, 실전 0.0.1)
- 거래소에 걸어 둔 목표 지정가와 손절 스톱지정가는 시세와 상관없이 작동한다. 1차 목표 뒤의 최고가 추적 매도(뉴스매매 추적 폭, 수급매매 최고가 -3% / 마지막 -5%)도 스톱지정가로 걸고 0.5% 이상 오를 때마다 올린다.
- 보유 종목의 체결이 5초 넘게 안 들어오면 5초마다 ka10095(관심종목정보, 30종목씩)로 현재가를 물어 각 전략의 매도 규칙에 직접 넣는다(`live/prices.py`, `real_fill_v0440.give`). 봉·순위·새 매수 탐색에는 넣지 않는다. 16시 이후에는 넥스트레이드 가격(`_NX`)으로 묻는다.
- 손절가 아래에 30초 넘게 있는데 매도 신호가 없으면 직접 판다(`STOP_NO_SIGNAL`). 손절가를 정한 뒤 새로 읽은 가격일 때만. 손절가가 오늘 가격 범위(전일 종가의 1.3배) 밖이면 팔지 않고 알린다.
- 목표 지정가가 거래소에서 체결되면 그 가격을 전략에도 알려 손절가가 올라가게 한다.
- 남는 한계: 수급매매는 첫 목표 전 손절가가 설계상 없다. 스톱지정가는 한국거래소 08:30~15:30, 당일만. PC나 키움이 멈추면 추적·기한 매도는 판단할 수 없고 걸어 둔 주문만 남는다. 업비트 앱에는 예약주문(감시가·주문가, 수수료 0.139%)이 있으나 공식 API 주문 생성에는 감시가 항목이 없다(2026-12-21판 https://docs.upbit.com/kr/reference/new-order , 조회에만 state=watch 예약 주문 대기). API에 생기면 다시 볼 것. ka10095의 실제 응답은 실계좌로 미확인.

## 주식 실매매 꺼 둠 (오너 2027-01-02)
- 실전 0.0.1은 코인만 실제로 매매한다. 주식 연결과 매수·매도 기능은 들어 있으나 `edition.LIVE_STOCK`이 꺼져 있어 키움 키를 엔진과 주문 처리에 넘기지 않는다(접속 0번 확인).
- 이유: 주식은 모의 프로그램에서 더 시험한다. 같은 키로 두 프로그램이 접속하면 키움이 먼저 것의 접속권을 끊을 수 있다.
- 켤 때: 오너 지시 뒤 `LIVE_STOCK`을 켜고 다시 빌드. 그때 모의 프로그램은 끈다.
