"""1.6.8 (#298): candidate 4 buys only RSI(2) <= 10, and the 스와핑 account gets the idle-seed filler (채움): fixed size, shares the 5 slots / cash, yields to every 스와핑 entry."""
import pathlib
import sys
import tempfile
import unittest

PY = pathlib.Path(__file__).resolve().parents[1] / "app" / "src" / "main" / "python"
sys.path.insert(0, str(PY))
import market_panic_engine_v159 as PE  # noqa: E402
import panic_filler_v167 as PF  # noqa: E402
import swap_engine_v133 as E  # noqa: E402
import swap_filler_v168 as SF  # noqa: E402
import swap_hub_v133 as H  # noqa: E402
import swap_ledger_v133 as LG  # noqa: E402

DAY = 20000
T0 = 1_800_000_000 // 300 * 300


class Candidate4(unittest.TestCase):
    def rows(self):
        return [(DAY - 200 + i, 100.0 + i * 0.1, 101.0 + i * 0.1, 99.0 + i * 0.1, 100.0 + i * 0.1) for i in range(200)]

    def test_rsi_threshold_is_ten(self):
        self.assertEqual(E.LONG_RSI, 10.0)
        rows = self.rows()
        orig = E.rsi2
        try:
            E.rsi2 = lambda closes: [None] * (len(closes) - 1) + [15.0]
            self.assertIsNone(E.long_signal(rows, len(rows) - 1, True, 6))            # 10 < RSI < 20: no order any more
            E.rsi2 = lambda closes: [None] * (len(closes) - 1) + [9.9]
            self.assertIsNotNone(E.long_signal(rows, len(rows) - 1, True, 6))
            E.rsi2 = lambda closes: [None] * (len(closes) - 1) + [10.0]
            self.assertIsNone(E.long_signal(rows, len(rows) - 1, True, 6))            # the rule is "< LONG_RSI": 10.0 itself is out, as for candidate 6
        finally:
            E.rsi2 = orig


def fill_pos(i, market, entry=100.0, size=400_000):
    return {"id": i, "market": market, "side": E.FILL, "entry": entry, "entry_day": DAY - 20, "signal_day": DAY - 20, "limit": entry * 1.03, "rsi": -0.05, "spread": 0.0,
            "last_seen_day": DAY - 1, "last_close": entry, "entry_at": T0, "size": size}


def book_state(positions, cash):
    st = E.new_state()
    b = E.Book(state=st["book"])
    b.open = list(positions)
    b.invested = sum(p["size"] for p in positions)
    b.cash = float(cash)
    st["book"] = b.to_dict()
    return st


class EngineYield(unittest.TestCase):
    def long_order(self, market="KRW-AAA"):
        return {"id": 100, "side": "LONG", "market": market, "signal_day": DAY - 1, "valid_day": DAY, "limit": 95.0, "rsi": 5.0, "spread": 0.3}

    def krw(self, market="KRW-AAA"):
        bar = (DAY, 100.0, 101.0, 90.0, 95.0)
        return {market: [bar], "KRW-BTC": [bar]}

    def test_the_daily_scan_never_closes_a_fill_position_by_the_10_day_rule(self):
        st = book_state([fill_pos(1, "KRW-F1")], 1_600_000)
        krw = {"KRW-F1": [(DAY, 100.0, 101.0, 99.0, 100.5)], "KRW-BTC": [(DAY, 1.0, 1.0, 1.0, 1.0)]}
        ev = E.scan(st, DAY, krw, {}, create_orders=False)
        self.assertEqual([e for e in ev if e["type"] in ("EXIT", "ENTRY")], [])
        self.assertEqual(len(E.Book(state=st["book"]).open), 1)

    def test_all_slots_taken_by_fill_the_swap_entry_sells_the_worst_marked_one(self):
        st = book_state([fill_pos(i, "KRW-F%d" % i) for i in range(1, 6)], 0)
        st["pending"].append(self.long_order())
        marks = {"KRW-F%d" % i: 100.0 for i in range(1, 6)}
        marks["KRW-F3"] = 90.0
        ev = E.scan(st, DAY, self.krw(), {}, create_orders=False, marks=marks)
        kinds = [(e["type"], e.get("kind")) for e in ev if e["type"] in ("EXIT", "ENTRY")]
        self.assertEqual(kinds[0], ("EXIT", "YIELD"))
        self.assertEqual(kinds[-1], ("ENTRY", None))
        exits = [e for e in ev if e["type"] == "EXIT"]
        self.assertIn(len(exits), (1, 2))                                              # a second one yields when the cash of the first sale is still below the full 20 % (the loss of the first)
        self.assertEqual(exits[0]["id"], 3)
        self.assertAlmostEqual(exits[0]["price"], 90.0 * (1 - E.FILL_SLIP))
        self.assertLess(exits[0]["pnl"], 0)
        book = E.Book(state=st["book"])
        self.assertLessEqual(len(book.open), 5)
        self.assertEqual(sorted(p["side"] for p in book.open).count("LONG"), 1)

    def test_cash_short_of_the_full_size_yields_one_and_the_entry_gets_its_20_percent(self):
        st = book_state([fill_pos(i, "KRW-F%d" % i, size=480_000) for i in range(1, 4)], 560_000)   # equity 2,000,000: 20 % = 400,000 fits the cash: nothing to yield
        st["pending"].append(self.long_order())
        ev = E.scan(st, DAY, self.krw(), {}, create_orders=False, marks={})
        self.assertEqual([e["type"] for e in ev if e["type"] == "EXIT"], [])
        st = book_state([fill_pos(i, "KRW-F%d" % i, size=500_000) for i in range(1, 4)], 500_000 - 200_000)   # cash 300,000 < 400,000: one FILL yields first
        st["book"]["cash"] = 300_000.0
        st["book"]["invested"] = 1_700_000.0
        st["pending"].append(self.long_order())
        ev = E.scan(st, DAY, self.krw(), {}, create_orders=False, marks={})
        self.assertEqual(len([e for e in ev if e["type"] == "EXIT"]), 1)
        self.assertEqual(len([e for e in ev if e["type"] == "ENTRY"]), 1)

    def test_same_coin_held_by_a_fill_position_yields(self):
        st = book_state([fill_pos(1, "KRW-AAA")], 1_600_000)
        st["pending"].append(self.long_order("KRW-AAA"))
        ev = E.scan(st, DAY, self.krw("KRW-AAA"), {}, create_orders=False, marks={"KRW-AAA": 99.0})
        self.assertEqual([e["kind"] for e in ev if e["type"] == "EXIT"], ["YIELD"])
        self.assertEqual(len([e for e in ev if e["type"] == "ENTRY"]), 1)

    def test_non_fill_holders_are_never_yielded(self):
        st = book_state([{"id": 1, "market": "KRW-AAA", "side": "LONG", "entry": 100.0, "entry_day": DAY - 1, "signal_day": DAY - 2, "limit": 96.0, "rsi": 5.0, "spread": 0.3, "last_seen_day": DAY, "last_close": 100.0, "size": 400_000}], 1_600_000)
        st["pending"].append(self.long_order("KRW-AAA"))
        ev = E.scan(st, DAY, self.krw("KRW-AAA"), {}, create_orders=False, marks={})
        self.assertEqual([e for e in ev if e["type"] == "EXIT"], [])
        self.assertEqual([e["type"] for e in ev if e["type"] == "SKIPPED"], ["SKIPPED"])


class FakeSource:
    def __init__(self, now, btc_then, btc_now, coin_ret, highs=None, price=100.0):
        self.price, self.highs = price, highs or {}
        self.bar = (now - 8) // 300 * 300 - 300
        self.data = {"KRW-BTC": (btc_then, btc_now)}
        for m in PF.COINS:
            self.data[m] = (100.0, 100.0 * (1 + coin_ret.get(m, 0.0)))

    def candles(self, market, count, now_ts):
        a, b = self.data.get(market, (100.0, 100.0))
        out = {self.bar - 12 * 300: (a, a, a, a), self.bar: (b, b, b, b)}
        for ts, h in self.highs.get(market, {}).items():
            out[ts] = (b, h, b, b)
        return out

    def prices(self, markets):
        return {m: self.price for m in markets}


class Cycle(unittest.TestCase):
    NOW = 1_800_000_000 // 300 * 300 + 300 + 10

    def test_signal_buys_fixed_size_positions_inside_the_account_slots_and_cash(self):
        with tempfile.TemporaryDirectory() as td:
            lg = LG.Ledger(td)
            src = FakeSource(self.NOW, 100.0, 97.0, {"KRW-ETH": -0.08, "KRW-SOL": -0.06, "KRW-XRP": -0.05, "KRW-NEAR": -0.04})
            r = SF.step(td, lg, src, self.NOW)
            self.assertEqual(r["entries"], 3)
            book = E.Book(state=lg.load_state()["book"])
            self.assertEqual(sorted(p["market"] for p in book.open), ["KRW-ETH", "KRW-SOL", "KRW-XRP"])
            self.assertTrue(all(p["side"] == "FILL" and p["size"] == 400_000 for p in book.open))
            self.assertAlmostEqual(book.cash, 2_000_000 - 3 * 400_000)
            self.assertEqual(SF.step(td, lg, src, self.NOW + 20)["entries"], 0)           # one bar, one pass
            rec = H.ledger_record(td)
            rows = [p for p in rec["positions"] if p["rule"] == "FILL"]
            self.assertEqual(len(rows), 3)
            self.assertTrue(all(p["rule_title"] == "스와핑(채움)" and p["entry_at"].endswith("+09:00") for p in rows))
            lg.close()

    def test_the_five_slots_are_shared(self):
        with tempfile.TemporaryDirectory() as td:
            lg = LG.Ledger(td)
            st = book_state([{"id": i, "market": "KRW-L%d" % i, "side": "LONG", "entry": 100.0, "entry_day": DAY, "signal_day": DAY - 1, "limit": 96.0, "rsi": 5.0, "spread": 0.3,
                              "last_seen_day": DAY, "last_close": 100.0, "size": 400_000} for i in range(1, 4)], 800_000)
            st["next_id"] = 10
            lg.apply(st, [])
            src = FakeSource(self.NOW, 100.0, 97.0, {"KRW-ETH": -0.08, "KRW-SOL": -0.06, "KRW-XRP": -0.05})
            self.assertEqual(SF.step(td, lg, src, self.NOW)["entries"], 2)                 # 3 slots taken by 스와핑: two left
            lg.close()

    def test_target_and_time_exits_book_into_the_account(self):
        with tempfile.TemporaryDirectory() as td:
            lg = LG.Ledger(td)
            src = FakeSource(self.NOW, 100.0, 97.0, {"KRW-ETH": -0.08})
            SF.step(td, lg, src, self.NOW)
            entry = [p for p in E.Book(state=lg.load_state()["book"]).open][0]["entry"]
            later = self.NOW + 900
            src2 = FakeSource(later, 100.0, 99.5, {}, highs={"KRW-ETH": {src.bar + 600: entry * 1.031}})
            self.assertEqual(SF.step(td, lg, src2, later)["exits"], 1)
            st = lg.load_state()
            book = E.Book(state=st["book"])
            self.assertEqual(book.open, [])
            self.assertGreater(book.month_pnl, 0)
            self.assertGreater(book.cash, 2_000_000)
            sells = [e for e in H.ledger_record(td)["executions"] if e["side"] == "SELL"]
            self.assertEqual(len(sells), 1)
            self.assertIn("지정가", sells[0]["reason"])
            lg.close()

    def test_paused_old_and_warned_buy_nothing(self):
        with tempfile.TemporaryDirectory() as td:
            lg = LG.Ledger(td)
            self.assertEqual(SF.step(td, lg, FakeSource(self.NOW, 100.0, 97.0, {"KRW-ETH": -0.08}), self.NOW + 200)["entries"], 0)
            n2 = self.NOW + 300
            self.assertEqual(SF.step(td, lg, FakeSource(n2, 100.0, 97.0, {"KRW-ETH": -0.08}), n2, paused=True)["entries"], 0)
            n3 = self.NOW + 600
            self.assertEqual(SF.step(td, lg, FakeSource(n3, 100.0, 97.0, {"KRW-ETH": -0.08}), n3, warned={"KRW-ETH"})["entries"], 0)
            lg.close()


class TwoAccounts(unittest.TestCase):
    """The 채움 of 스와핑 and the 채움 of 마켓패닉 buy the SAME coin on the same signal: two ledgers, two position lists, two profits; a sale in one never touches the other."""
    NOW = Cycle.NOW

    def test_same_coin_in_both_accounts_is_independent_and_sold_separately(self):
        import market_panic_ledger_v159 as PL
        import json
        with tempfile.TemporaryDirectory() as root:
            swap = LG.Ledger(root)
            panic = PL.Ledger(root)
            self.assertNotEqual(str(swap.path), str(panic.path))                      # coin/swap/swap_paper.sqlite3 vs coin/panic/panic_paper.sqlite3
            src = FakeSource(self.NOW, 100.0, 97.0, {"KRW-ETH": -0.08})
            SF.step(root, swap, src, self.NOW)
            PF.step(root, panic, src, self.NOW)
            sw = [p for p in E.Book(state=swap.load_state()["book"]).open if p["market"] == "KRW-ETH"]
            pn = [p for p in panic.load_state()["open"] if p["market"] == "KRW-ETH"]
            self.assertEqual((len(sw), len(pn)), (1, 1))
            self.assertEqual((sw[0]["size"], pn[0]["cost"]), (400_000, 200_000))        # each account sizes its own buy
            hub_sw = H.ledger_record(root)
            hub_pn = PL.ledger_record(root)
            uid_sw = {p["position_uid"] for p in hub_sw["positions"]}
            uid_pn = {p["position_uid"] for p in hub_pn["positions"]}
            self.assertTrue(all(u.startswith("SWAP:") for u in uid_sw))
            self.assertTrue(all(u.startswith("PANIC:") for u in uid_pn))
            self.assertFalse(uid_sw & uid_pn)                                           # even when the numeric ids are equal the uids differ
            entry_sw, entry_pn = sw[0]["entry"], pn[0]["entry"]
            later = self.NOW + 900
            hit = FakeSource(later, 100.0, 99.5, {}, highs={"KRW-ETH": {src.bar + 600: max(entry_sw, entry_pn) * 1.031}})
            SF.step(root, swap, hit, later)                                              # only the 스와핑 account is stepped: its ETH sells, the 마켓패닉 ETH stays
            self.assertEqual([p for p in E.Book(state=swap.load_state()["book"]).open if p["market"] == "KRW-ETH"], [])
            self.assertEqual(len([p for p in panic.load_state()["open"] if p["market"] == "KRW-ETH"]), 1)
            sells_pn = [e for e in PL.ledger_record(root)["executions"] if e["side"] == "SELL"]
            self.assertEqual(sells_pn, [])
            PF.step(root, panic, hit, later)                                             # now the 마켓패닉 account reaches its own target and sells ITS position only
            self.assertEqual([p for p in panic.load_state()["open"] if p["market"] == "KRW-ETH"], [])
            sells_sw = [e for e in H.ledger_record(root)["executions"] if e["side"] == "SELL"]
            sells_pn = [e for e in PL.ledger_record(root)["executions"] if e["side"] == "SELL"]
            self.assertEqual((len(sells_sw), len(sells_pn)), (1, 1))
            self.assertNotEqual(sells_sw[0]["position_uid"], sells_pn[0]["position_uid"])
            self.assertGreater(E.Book(state=swap.load_state()["book"]).month_pnl, 0)
            self.assertGreater(panic.load_state()["realized"], 0)
            swap.close()
            panic.close()


class Wiring(unittest.TestCase):
    def test_runtime_starts_it_next_to_the_swap_thread_and_run_days_rereads_inside_the_lock(self):
        text = (PY / "android_runtime_v078.py").read_text()
        self.assertLess(text.index("_swap.start(root)"), text.index("_sfill.start(root)"))
        s = (PY / "swap_v133.py").read_text()
        self.assertIn("with SF.LOCK:", s)
        self.assertIn("E.is_upbit(p[\"side\"])", s)

    def test_fixed_size_is_20_percent_of_the_seed(self):
        self.assertEqual(SF.fixed_size(E.Book()), 400_000)
        self.assertEqual(len(PF.COINS), 20)
        self.assertEqual(PE.FILL_TARGET, 0.03)


if __name__ == "__main__":
    unittest.main()


class LedgerOpenRace(unittest.TestCase):
    """12-13 export: panic_status.json 'OperationalError: duplicate column name: entry_at' - the scan thread and the filler thread open the same ledger at the start."""

    def _race(self, make):
        import threading
        with tempfile.TemporaryDirectory() as root:
            errors, start = [], threading.Barrier(8)

            def run():
                try:
                    start.wait()
                    make(root).close()
                except Exception as exc:                                                # noqa: BLE001
                    errors.append(repr(exc))

            ts = [threading.Thread(target=run) for _ in range(8)]
            [t.start() for t in ts]
            [t.join() for t in ts]
            return errors

    @staticmethod
    def _duplicates(errors):
        # eight threads at once can also meet "database is locked" on a slow machine (the app retries after a pause): only the column race is the defect under test
        return [e for e in errors if "duplicate column" in e]

    def test_eight_threads_open_the_swap_ledger_without_a_duplicate_column_error(self):
        for _ in range(6):
            self.assertEqual(self._duplicates(self._race(LG.Ledger)), [])

    def test_eight_threads_open_the_panic_ledger_without_a_duplicate_column_error(self):
        import market_panic_ledger_v159 as PL
        for _ in range(6):
            self.assertEqual(self._duplicates(self._race(PL.Ledger)), [])
