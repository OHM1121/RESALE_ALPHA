# Counterfactual: exit rules that use the "return to the buy price" moment — 2026-12-11 (owner via "1.4.7 이후")

**Sample limit (1 line):** 47 closed coin positions (coin MA 30m 36 + MarketTrend 11), one falling-market week (12-04 .. 12-11), hindsight replay on 1-minute public Upbit candles (not the live engine; playbook pitfall 2); every cell n < 30. Tool: `tools/artitrade/analysis/rulesim.py`.

**All four rules conflict with NEW LEGACY F6 ("return to the buy price is not an automatic exit reason").** Definition: dip = a 1-minute low ≤ buy price × (1 − X) after the buy; return = the first LATER minute with high ≥ buy price; a rule acts only before the position's real first target. Each rule replaces the real exit of the position (the remaining quantity) by the rule's exit; net P&L = qty × (price − buy) − sell fee 0.05 % − the position's share of the entry fee (same formula as the ledger, checked on a real sale); market-like exits pay 0.1 % slippage, limit sells at the buy price fill when the minute high touches it; inside one minute the exit is checked from the next minute. **Real total of the 47 = −12,112원.**

| Rule | X | changed | avoided loss (won) | gave up profit (won) | **net change (won)** | halves 1st / 2nd (won) | bootstrap 95 % (won) | whipsaw n / loss (won) | net + and same sign in both halves |
|---|---|---|---|---|---|---|---|---|---|
| A 본전 스톱(복귀 후 매수가+0.1% 아래로 → 전량 청산) | 1% | 25 | 114,608 | 84,694 | **29,913** | 20,834 / 9,079 | -68,695 ~ 143,294 | 16 / -84,694 | 예 |
| B 복귀 시 50% 청산 | 1% | 26 | 57,305 | 45,813 | **11,492** | 6,951 / 4,541 | -38,665 ~ 68,854 | 17 / -45,813 | 예 |
| C 복귀 즉시 전량 청산 | 1% | 26 | 114,609 | 91,626 | **22,983** | 13,902 / 9,082 | -77,329 ~ 137,708 | 17 / -91,626 | 예 |
| D 복귀 6시간 내 1차목표 미도달 → 청산 | 1% | 18 | 50,209 | 68,222 | **-18,013** | -197 / -17,816 | -90,355 ~ 51,805 | 10 / -59,751 | 아니오 |
| D 12시간 | 1% | 13 | 45,668 | 35,116 | **10,553** | 3,846 / 6,706 | -43,205 ~ 71,387 | 6 / -30,123 | 예 |
| D 24시간 | 1% | 9 | 30,662 | 24,433 | **6,229** | 13,738 / -7,509 | -38,628 ~ 55,120 | 2 / -17,918 | 아니오 |
| A 본전 스톱(복귀 후 매수가+0.1% 아래로 → 전량 청산) | 2% | 19 | 71,487 | 75,667 | **-4,180** | -3,440 / -740 | -84,548 ~ 88,733 | 13 / -75,667 | 아니오 |
| B 복귀 시 50% 청산 | 2% | 19 | 35,744 | 37,832 | **-2,088** | -1,719 / -369 | -42,272 ~ 44,369 | 13 / -37,832 | 아니오 |
| C 복귀 즉시 전량 청산 | 2% | 19 | 71,488 | 75,664 | **-4,176** | -3,438 / -737 | -84,544 ~ 88,737 | 13 / -75,664 | 아니오 |
| D 복귀 6시간 내 1차목표 미도달 → 청산 | 2% | 12 | 26,286 | 39,005 | **-12,720** | -14,578 / 1,858 | -57,917 ~ 32,977 | 7 / -31,571 | 아니오 |
| D 12시간 | 2% | 10 | 18,564 | 32,851 | **-14,286** | -11,049 / -3,237 | -57,535 ~ 33,348 | 5 / -26,714 | 아니오 |
| D 24시간 | 2% | 7 | 10,354 | 27,371 | **-17,017** | -271 / -16,746 | -52,540 ~ 16,885 | 2 / -17,523 | 아니오 |

Whipsaw = the price returned, the rule exited, and the real position later reached its first target anyway (for rules A, B and C every give-up is a whipsaw — rule A at X = 1 %: 16 of the 25 changed positions, the lost profit equals the whole "gave up" column; for the D rules the whipsaw is only part of it).

## Reading
* By the owner's criterion (net change > 0 AND the same sign in both halves) the rules **A, B, C and D12 pass only at X = 1 %** (A +29,913원 with halves +20,834 / +9,079; C +22,983; B +11,492; D12 +10,553), **D6 fails, D24 fails the halves (+13,738 / −7,509), and at X = 2 % every rule is negative** (A −4,180, B −2,088, C −4,176, D6 −12,720, D12 −14,286, D24 −17,017). A rule that flips sign when X moves from 1 % to 2 % is not stable.
* **Rule A at X = 1 % rests on two positions.** The biggest gains are VANA (−30,359 → ≈ −200원, +30,159) and MEME2 (−30,359 → ≈ −200원, +30,159), the two −15 % stops. Without the largest gain the net is **−246원**, without the two largest **−30,405원**. The bootstrap interval of every rule contains 0 (A: −68,695 .. +143,294).
* The cost of the rule is the whipsaw: positions that dipped, returned, and still reached the first target are cut at the buy price — rule A (X = 1 %) gives up 84,694원 of profit to avoid 114,608원 of loss, and 60,318원 of that avoided loss is the two positions named above.
* **Verdict: "채택 불가 (not adoptable on this evidence)"**: the sign test is met by A / B / C / D12 only at X = 1 %, the result is carried by two −15 % stops, the interval contains zero, X = 2 % reverses it, and the whole sample is one week (WEAK, hindsight). It is a hypothesis for a future export with 100+ positions, not a rule. UNVERIFIED: 5-minute vs 1-minute (the ledger's own path gave fewer dips: 19 vs 25 positions at 1 %), fills of limit sells at the exact buy price, slippage of the real engine.
