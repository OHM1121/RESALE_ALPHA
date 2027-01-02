"""The coin strategy's book on made-up markets: money is never created, every rule's size stays inside its limits, and the trades stay the ones the 0.4.3 program makes (digest)."""
import hashlib, json, sys, unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent)); sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app" / "src" / "main" / "python"))
import unified_book_v042 as B
import unified_strategy_config_v040 as C
from test_v0420_unified_runtime import D0, NAMES, make_market

USD = 1400.0
DIGEST = {7: "69b2268759142a9c", 11: "29ba046666c8d03c"}


def play(seed, days=520, first=211):
    """Every day 09:03, every hour FILL, limits by the day's low. Returns (events, daily states)."""
    bars = make_market(days, seed); by = {m: {r[0]: r for r in v} for m, v in bars.items()}; st, out, daily = B.new_state(), [], []
    for i in range(first, days - 1):
        dk = D0 + i; spot = {m: v[max(0, i - 260):i + 1] for m, v in bars.items()}; perp = {m: [(d, *(x / USD for x in (o, h, l, c)), v, w) for d, o, h, l, c, v, w in rows] for m, rows in spot.items()}
        opens = {m: by[m][dk + 1][1] for m in NAMES}; ev, log = B.run_day(st, dk, spot, perp, opens, {m: p / USD for m, p in opens.items()}, funding=lambda m, a, b: 0.01)
        day = {m: by[m][dk + 1] for m in NAMES}; at = (dk + 1) * 86400 + 7200
        for o in list(st["orders"]):
            low = day[o["market"]][3] / (USD if o["perp"] else 1)
            if low <= o["limit"]: B.fill_order(st, ev, o, o["limit"], dk + 1, at, marks=opens)
        mid = {m: (day[m][1] + day[m][3]) / 2 for m in NAMES}; ret = {m: mid[m] / day[m][1] - 1 for m in NAMES}
        B.fill_event(st, ev, [opens["KRW-BTC"] * (1 + .002 * (k % 2)) for k in range(30)] + [opens["KRW-BTC"], mid["KRW-BTC"]], {m: r for m, r in ret.items() if m != "KRW-BTC"}, {m: day[m][6] for m in NAMES}, mid, at + 3600)
        B.fill_exits(st, ev, {m: day[m][2] for m in NAMES}, {m: day[m][4] for m in NAMES}, at + 3600 * 25)
        out += ev; daily.append((dk, json.loads(json.dumps(st)), sum(e.get("pnl") or 0 for e in out if e["type"] == "EXIT")))
    return out, daily


class Book(unittest.TestCase):
    @classmethod
    def setUpClass(cls): cls.runs = {s: play(s) for s in DIGEST}
    def test_enough_happens(self):
        kinds = {(e["type"], e.get("sleeve")) for ev, _ in self.runs.values() for e in ev}; print(sorted(k for k in kinds if k[0] == "ENTRY" or k[0] == "EXIT")); self.assertGreater(sum(len(ev) for ev, _ in self.runs.values()), 300)
    def test_the_same_trades(self):
        for s, (ev, _) in self.runs.items():
            keep = [[e["type"], e.get("sleeve"), e.get("market"), e.get("day"), e.get("at"), e.get("kind"), "%.6g" % (e.get("price") or 0), "%.6g" % (e.get("size") or 0), "%.5g" % (e.get("pnl") or 0)] for e in ev]
            self.assertEqual(hashlib.sha256(json.dumps(keep).encode()).hexdigest()[:16], DIGEST[s], s)

    def test_no_won_appears_or_vanishes(self):
        """Every day: cash + put away + on its way + what the open holdings cost + transfer fees = the seed + every closed profit."""
        for s, (ev, daily) in self.runs.items():
            for dk, st, earned in daily:
                there = sum(a["cash"] + a.get("vault", 0) for a in st["accounts"].values()) + sum(p["size"] for p in st["positions"]) + sum(t["net"] for t in st["in_transit"]) + st["transfer_fees"]
                self.assertAlmostEqual(there, B.SEED + earned, delta=2, msg="%d %d" % (s, dk))
    def test_places_and_sizes(self):
        for ev, daily in self.runs.values():
            for _, st, _ in daily:
                for acct, most in (("LONG", C.LONG_SLOTS), ("SHORT", C.SHORT_SLOTS)): self.assertLessEqual(len([p for p in st["positions"] if p["acct"] == acct and p["sleeve"] != "BULL"]), most)
                for a in st["accounts"].values(): self.assertGreaterEqual(a["cash"], -1)
            for e in ev:
                if e["type"] == "ENTRY": self.assertGreaterEqual(e["size"], C.MIN_ORDER_KRW); self.assertGreater(e["entry"], 0)


if __name__ == "__main__": unittest.main()
