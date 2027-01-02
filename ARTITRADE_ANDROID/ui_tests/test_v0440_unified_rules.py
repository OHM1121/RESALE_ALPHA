"""The coin strategy's small rules one by one: who gives way to whom, what is refused, and what happens when a price is missing."""
import sys, unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent)); sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app" / "src" / "main" / "python"))
import unified_book_v042 as B
import unified_strategy_config_v040 as C
from test_v0420_unified_runtime import D0, make_market

DAY = D0 + 300; AT = DAY * 86400


class Rules(unittest.TestCase):
    def setUp(self): self.st, self.ev = B.new_state(.5, 10_000_000), []
    def put(self, sleeve, market, size=300_000, price=100.0, acct=B.LONG, day=DAY - 1): B.open_position(self.st, self.ev, acct, sleeve, market, price, size, day, day * 86400, day, {}); return self.st["positions"][-1]
    def order(self, market, sleeve="LONG", frac=.1, value=None, **k): o = {"id": 900, "market": market, "sleeve": sleeve, "limit": 90.0, "slot_frac": frac, "value_krw": value, "signal_day": DAY - 1, "valid_day": DAY + 1, "research": {}, "perp": False, **k}; self.st["orders"].append(o); return o
    def kinds(self): return [(e["type"], e.get("kind") or e.get("reason")) for e in self.ev if e["type"] != "ENTRY"]

    def test_a_coin_already_held_is_not_bought_again_but_a_fill_gives_way(self):
        self.put("BULL", "KRW-ETH"); self.assertEqual(B.fill_order(self.st, self.ev, self.order("KRW-ETH"), 90.0, DAY, AT), "ALREADY_HELD")
        self.put("FILL", "KRW-XRP"); self.assertIsNone(B.fill_order(self.st, self.ev, self.order("KRW-XRP"), 90.0, DAY, AT, marks={"KRW-XRP": 101.0}))
        self.assertEqual([p["sleeve"] for p in self.st["positions"] if p["market"] == "KRW-XRP"], ["LONG"]); self.assertIn("YIELD", [e.get("kind") for e in self.ev])
    def test_no_ninth_place(self):
        for i in range(C.LONG_SLOTS): self.put("LONG", "KRW-C%d" % i, 200_000)
        self.assertEqual(B.fill_order(self.st, self.ev, self.order("KRW-NEW"), 90.0, DAY, AT), "SLOTS_FULL"); self.assertEqual((len(self.st["positions"]), self.st["orders"]), (C.LONG_SLOTS, []))
    def test_a_fill_is_asked_for_no_more_than_the_order_may_cost(self):
        seen = []
        with mock.patch.object(B.UL, "plan_fill_yield_victims", side_effect=lambda rows, market, need, cash: seen.append((need, [(r["mark_value_krw"], r["mark_pnl_pct"]) for r in rows])) or []):
            p = self.put("FILL", "KRW-XRP"); p["mark"] = 110.0
            B.fill_order(self.st, self.ev, self.order("KRW-AAA", value=1e8), 90.0, DAY, AT); B.fill_order(self.st, self.ev, self.order("KRW-BTC", value=9e12), 90.0, DAY, AT)
        cap, eq = C.compute_alt_liquidity_cap_krw("KRW-AAA", 1e8), seen[1][0] / .1
        self.assertLess(cap, 500_000); self.assertEqual(seen[0][0], cap); self.assertAlmostEqual(eq, 5_000_000, delta=60_000)
        self.assertEqual(seen[0][1], [(B.value(p, 110.0), B.net_pct(p, 110.0))])      # no fresh price: its last known one, not its cost
    def test_an_exit_that_had_no_price_is_done_at_the_first_price(self):
        p = self.put("LONG", "KRW-XRP"); p.update(exit_next_open=True, exit_reason="MA5"); q = self.put("LONG", "KRW-ETH"); s = self.put("REJ", "KRW-SOL", acct=B.SHORT); s.update(exit_next_open=True, exit_reason="HOLD")
        B.retry_open_exits(self.st, self.ev, {"KRW-ETH": 1.0}, {}, AT); self.assertEqual(len(self.st["positions"]), 3)
        B.retry_open_exits(self.st, self.ev, {"KRW-XRP": 95.0, "KRW-ETH": 1.0, "KRW-SOL": 7.0}, {"KRW-SOL": 99.0}, AT)
        self.assertEqual([x["id"] for x in self.st["positions"]], [q["id"]]); self.assertEqual([(e["market"], e["price"], e["day"]) for e in self.ev if e["type"] == "EXIT"], [("KRW-XRP", 95.0, DAY), ("KRW-SOL", 99.0, DAY)])
    def test_a_fill_leaves_on_the_right_day(self):
        self.put("FILL", "KRW-XRP"); B.fill_exits(self.st, self.ev, {}, {"KRW-XRP": 101.0}, AT + 86399); self.assertEqual([(e["kind"], e["day"]) for e in self.ev if e["type"] == "EXIT"], [("TIME_24H", DAY)])
    def test_a_blocked_or_core_coin_is_no_candidate(self):
        self.put("BULL", "KRW-ETH"); asked = []
        with mock.patch.object(B.UL, "evaluate_fill_event", side_effect=lambda btc, alts, *a: asked.append(set(alts)) or {"orders": [], "reason": ""}): B.fill_event(self.st, self.ev, [1], {m: -.05 for m in ("KRW-ETH", "KRW-XRP", "KRW-SOL", "KRW-ADA")}, {}, {"KRW-ETH": 1, "KRW-XRP": 1, "KRW-SOL": 1}, AT, blocked=("KRW-XRP",))
        self.assertEqual(asked, [{"KRW-SOL"}])
    def test_the_seed_moves_by_the_weight_of_the_day(self):
        self.st["regime"] = {"target_long_weight": .4}; before = {k: a["cash"] for k, a in self.st["accounts"].items()}; B.change_seed(self.st, 11_000_000); self.assertEqual({k: round(a["cash"] - before[k]) for k, a in self.st["accounts"].items()}, {B.LONG: 400_000, B.SHORT: 600_000})
        self.st["accounts"][B.SHORT]["cash"] = 100_000; cash = self.st["accounts"][B.LONG]["cash"]; B.change_seed(self.st, 10_000_000); self.assertEqual((round(self.st["accounts"][B.SHORT]["cash"]), round(cash - self.st["accounts"][B.LONG]["cash"])), (0, 900_000))
        with self.assertRaises(ValueError): B.change_seed(self.st, 1_000)
    def test_the_daily_run_leaves_fill_and_todays_buys_alone_and_needs_no_futures(self):
        bars = {m: v[:301] for m, v in make_market(320, 7).items()}; dk = bars["KRW-BTC"][-1][0]; opens = {m: v[-1][4] for m, v in bars.items()}; asked = []
        for sl, m, d in (("FILL", "KRW-XRP", dk - 3), ("LONG", "KRW-ETH", dk + 1), ("LONG", "KRW-SOL", dk - 1)): self.put(sl, m, day=d)
        with mock.patch.object(B, "_decide", side_effect=lambda pos, *a: asked.append(pos["market"]) or ("HOLD", "", None)): B.run_day(self.st, dk, bars, {}, opens, None, market_entries=False, limit_entries=False)
        self.assertEqual(asked, ["KRW-SOL"])

    def test_a_monthly_buy_never_costs_more_than_the_cash(self):
        cash = self.st["accounts"][B.LONG]["cash"]; skipped = []; o = lambda m, w: {"market": m, "size_krw": w, "research_snapshot": {}}
        B._dca(self.st, self.ev, {"orders": [o("KRW-BTC", 300_000), o("KRW-ETH", 1e9), o("KRW-XRP", 300_000)]}, {"KRW-BTC": 10.0, "KRW-ETH": 10.0, "KRW-XRP": 10.0}, DAY - 1, AT, skipped)
        self.assertEqual([(p["market"], round(p["size"])) for p in self.st["positions"]], [("KRW-BTC", 300_000), ("KRW-ETH", round(cash) - 300_000)]); self.assertEqual(skipped, [["VALUE_DCA", "KRW-XRP", "현금 부족"]])
    def test_a_strong_coin_at_the_open(self):
        o = lambda m: {"market": m, "slot_frac": .1, "value_krw": 1e8, "research_snapshot": {}}; self.put("BULL", "KRW-ETH"); skipped, seen = [], []
        with mock.patch.object(B, "yield_fill", side_effect=lambda st, ev, m, need, marks, day, at: seen.append((m, need, day))): B._rel(self.st, self.ev, [o("KRW-AAA"), o("KRW-ETH"), o("KRW-BAD"), o("KRW-NOPX")], {"KRW-AAA": 10.0, "KRW-ETH": 10.0, "KRW-BAD": 10.0}, {}, DAY - 1, AT, ("KRW-BAD",), skipped)
        self.assertEqual(seen, [("KRW-AAA", C.compute_alt_liquidity_cap_krw("KRW-AAA", 1e8), DAY)]); self.assertEqual([p["sleeve"] for p in self.st["positions"]], ["BULL", "REL"]); self.assertEqual(skipped, [["REL", "KRW-ETH", "이미 보유"], ["REL", "KRW-BAD", "거래지원 종료 경고"], ["REL", "KRW-NOPX", "시가 없음"]])
    def test_shorts_stop_at_their_places_and_without_money(self):
        s = lambda m: {"market": m, "sleeve": "REJ", "size_scale": 1.0, "value_krw": 5e10, "research_snapshot": {}}; skipped = []; names = ["KRW-S%d" % i for i in range(C.SHORT_SLOTS + 1)]
        B._shorts(self.st, self.ev, [s(m) for m in names[:1]] * 2, {m: 1.0 for m in names}, DAY - 1, AT, (), skipped); self.assertEqual(skipped, [["REJ", names[0], "이미 보유"]])
        for m in names[1:-1]: self.put("REJ", m, 50_000, acct=B.SHORT)
        B._shorts(self.st, self.ev, [s(names[-1])], {m: 1.0 for m in names}, DAY - 1, AT, (), skipped); self.assertEqual(skipped[-1], ["REJ", names[-1], "자리 없음"])
        st = B.new_state(.5, 10_000_000); st["accounts"][B.SHORT]["cash"] = 10.0; out = []; B._shorts(st, [], [s("KRW-S0")], {"KRW-S0": 1.0}, DAY - 1, AT, (), out); self.assertEqual((st["positions"], out), ([], [["REJ", "KRW-S0", "현금 부족"]]))
    def test_a_fill_that_reached_its_target_is_sold_at_the_target(self):
        p = self.put("FILL", "KRW-XRP"); B.fill_exits(self.st, self.ev, {p["id"]: 102.9}, {}, p["entry_at"] + 60); self.assertEqual(len(self.st["positions"]), 1)
        B.fill_exits(self.st, self.ev, {p["id"]: 103.5}, {}, AT + 86399); self.assertEqual([(e["kind"], round(e["price"], 6), e["day"]) for e in self.ev if e["type"] == "EXIT"], [("TP", 103.0, DAY)])


if __name__ == "__main__": unittest.main()
