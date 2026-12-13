"""1.3.3 (owner 2026-12-06): the swapping strategy engine replays the research.
The fixture swap_golden_v133.json holds synthetic daily candles of 8 coins and, computed by the RESEARCH code (tools/artitrade/analysis/capswapgolden.py: capproof.World.run(C4),
capproof1.eng, capwdtrade.sim mode D), the trades of both sleeves and the account (2,000,000 won, 1/5 per entry, <= 5 positions, <= 2 entries a day, 30 % of a positive month withdrawn).
The program engine must give the same trades (coin, entry day, exit day, net percent) and the same account."""
import json
import pathlib
import unittest

import swap_engine_v133 as E

GOLD = json.loads((pathlib.Path(__file__).parent / "swap_golden_v133.json").read_text("utf8"))
ROWS = {k: [tuple(r) for r in v] for k, v in GOLD["rows"].items()}
DAY0 = GOLD["day0"]
LAST = max(r[0] for r in ROWS["BTC"])


def replay(caps, seed=E.SEED):
    st = E.new_state(seed)
    events = []
    krw = {"KRW-" + k: v for k, v in ROWS.items()}
    perp = {"KRW-" + k: v for k, v in ROWS.items()}
    order = {"KRW-" + k: i for i, k in enumerate(ROWS)}                    # the research offers the slots in the order of its coin list
    for day in range(DAY0, LAST + 1):
        k = {m: [r for r in rows if r[0] <= day] for m, rows in krw.items()}
        p = {m: [r for r in rows if r[0] <= day] for m, rows in perp.items()}
        opens = {}
        for m, rows in krw.items():
            nxt = [r for r in rows if r[0] == day + 1]
            if nxt:
                opens[("LONG", m)] = opens[("SHORT", m)] = nxt[0][1]            # the open of the next day: what the live scan reads from the exchange at 09:03 KST
        events += E.scan(st, day, k, p, create_orders=True, caps=caps, order=order, opens=opens)
    return st, events


def trades_of(events):
    entries = {e["id"]: e for e in events if e["type"] == "ENTRY"}
    out = []
    for e in events:
        if e["type"] == "EXIT":
            en = entries[e["id"]]
            out.append({"side": e["side"], "m": e["market"][4:], "t0": en["day"] * 86400, "t1": e["day"] * 86400, "r": e["net_pct"]})
    return sorted(out, key=lambda x: (x["t0"], x["side"], x["m"]))


class EngineParity(unittest.TestCase):
    def setUp(self):
        self._flush = E.ENABLE_FLUSH
        self._long_rsi = E.LONG_RSI
        E.LONG_RSI = 20.0                                                   # 1.6.8 moved candidate 4 to <= 10; the golden replays of the 1.3.x research use the old rule
        E.ENABLE_FLUSH = False                                              # the 1.3.3 research has no candidate 6; test_v1370_swap_flush.py replays it

    def tearDown(self):
        E.ENABLE_FLUSH = self._flush
        E.LONG_RSI = self._long_rsi

    def test_the_uncapped_trades_equal_the_research_trades(self):
        st, ev = replay(caps=False)
        cut = (LAST - E.HOLD) * 86400                                        # a position still open when the data ends is cut at the last close by the research: compare the finished ones
        mine = [t for t in trades_of(ev) if t["t0"] <= cut]
        want = sorted([{"side": "LONG", "m": x["m"][4:] if x["m"].startswith("KRW-") else x["m"], "t0": x["t0"], "t1": x["t1"], "r": x["r"]} for x in GOLD["long"]]
                      + [{"side": "SHORT", "m": x["m"], "t0": x["t0"], "t1": x["t1"], "r": x["r"]} for x in GOLD["short"]], key=lambda x: (x["t0"], x["side"], x["m"]))
        want = [t for t in want if t["t0"] <= cut]
        self.assertGreaterEqual(len(want), 20)
        self.assertEqual(len(mine), len(want), (len(mine), len(want)))
        for a, b in zip(mine, want):
            self.assertEqual((a["side"], a["m"], a["t0"], a["t1"]), (b["side"], b["m"], b["t0"], b["t1"]))
            self.assertAlmostEqual(a["r"], b["r"], places=3)

    def test_the_account_equals_the_research_account(self):
        st, ev = replay(caps=True)
        book = E.Book(state=st["book"])
        acc = GOLD["account"]
        # positions still open when the data ends are closed by the research at the last close; compare the closed months only
        mine = {tuple(m["key"]): m for m in book.months}
        want = {(m[0], m[1]): m for m in acc["months"]}
        self.assertEqual(sum(1 for e in ev if e["type"] == "ENTRY"), acc["taken"])
        compared = 0
        for key, m in want.items():
            if key not in mine or key >= (2025, 3):
                continue
            self.assertAlmostEqual(mine[key]["pnl"], m[2], delta=1.0, msg=str(key))
            self.assertAlmostEqual(mine[key]["base"], m[3], delta=1.0, msg=str(key))
            self.assertAlmostEqual(mine[key]["pool"], m[4], delta=1.0, msg=str(key))
            compared += 1
        self.assertGreaterEqual(compared, 12)

    def test_the_size_of_an_entry_is_one_fifth_of_the_account_of_that_moment(self):
        b = E.Book()
        self.assertAlmostEqual(b.enter("1", {"id": 1, "market": "KRW-A", "side": "LONG"}), 400000.0)       # 1/5 of 2,000,000 won
        self.assertAlmostEqual(b.enter("1", {"id": 2, "market": "KRW-B", "side": "LONG"}), 400000.0)       # the account is still 2,000,000 won (cash 1,600,000 + invested 400,000)
        pnl = b.close(1, 25.0)                                                                            # +100,000 won, nothing leaves the account before the month end
        self.assertAlmostEqual(pnl, 100000.0)
        self.assertEqual(b.pool, 0.0)
        self.assertAlmostEqual(b.enter("2", {"id": 3, "market": "KRW-C", "side": "LONG"}), 0.2 * 2100000.0)  # the profit counts at once
        b.close_month((2025, 1))
        self.assertAlmostEqual(b.pool, 20000.0)                                                           # 20 % of the positive month go to the savings at the month end (1.3.8)
        self.assertEqual(b.months[-1]["withdrawn"], 20000)
        self.assertEqual(b.months[-1]["refilled"], 0)

    def test_a_loss_month_is_made_good_from_the_savings_as_far_as_they_reach(self):
        b = E.Book()
        b.enter("1", {"id": 1, "market": "KRW-A", "side": "LONG"})
        b.close(1, 25.0)                                                                                  # +100,000 won
        b.close_month((2025, 1))                                                                          # 20,000 to the savings
        self.assertAlmostEqual(b.cash, 2080000.0)
        b.enter("2", {"id": 2, "market": "KRW-B", "side": "LONG"})
        size = b.invested
        b.close(2, -5.0)                                                                                  # a loss of 5 % of 416,000 = -20,800 won
        self.assertAlmostEqual(b.month_pnl, -20800.0)
        b.close_month((2025, 2))
        self.assertAlmostEqual(b.months[-1]["refilled"], 20000.0)                                         # the whole savings (20,000 < the loss 20,800)
        self.assertAlmostEqual(b.pool, 0.0)
        self.assertAlmostEqual(b.cash, 2080000.0 - 20800.0 + 20000.0)                                     # the account is made good by the savings only
        # a small loss with enough savings: only the loss comes back
        b.enter("3", {"id": 3, "market": "KRW-C", "side": "LONG"})
        b.close(3, 50.0)
        b.close_month((2025, 3))
        saved = b.pool
        self.assertGreater(saved, 0)
        b.enter("4", {"id": 4, "market": "KRW-D", "side": "LONG"})
        b.close(4, -1.0)
        loss = -b.month_pnl
        self.assertLess(loss, saved)
        b.close_month((2025, 4))
        self.assertAlmostEqual(b.months[-1]["refilled"], round(loss))
        self.assertAlmostEqual(b.pool, saved - loss, delta=1.0)
        # a profit month never refills, a loss month with empty savings refills nothing
        c = E.Book()
        c.enter("1", {"id": 1, "market": "KRW-A", "side": "LONG"})
        c.close(1, -10.0)
        c.close_month((2025, 1))
        self.assertEqual(c.months[-1]["refilled"], 0)
        self.assertAlmostEqual(c.cash, 2000000.0 - 40000.0)


if __name__ == "__main__":
    unittest.main()
