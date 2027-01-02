"""0.4.2: 유니파이드 전략 end to end - the real runtime, ledger, account and hub record on a made-up market (no network)."""
import json
import math
import pathlib
import random
import sys
import tempfile
import unittest
from unittest import mock

PY = pathlib.Path(__file__).resolve().parents[1] / "app" / "src" / "main" / "python"
sys.path.insert(0, str(PY))

import strategy_pause_v0730 as SP  # noqa: E402
import unified_book_v042 as B  # noqa: E402
import unified_hub_v042 as H  # noqa: E402
import unified_ledger_v042 as LG  # noqa: E402
import unified_strategy_config_v040 as C  # noqa: E402
import unified_v042 as U  # noqa: E402

D0 = 20000
NAMES = ["KRW-BTC", "KRW-ETH", "KRW-XRP", "KRW-SOL"] + ["KRW-C%02d" % i for i in range(12)]


def make_market(days=560, seed=7):
    """{market: [(day, o, h, l, c, vol, value)]}: a flat year, then a bull run with sharp dips, a transition, a long fall with rallies."""
    rnd = random.Random(seed)
    price = {m: 100.0 * (1 + i) for i, m in enumerate(NAMES)}
    beta = {m: 1.0 if m == "KRW-BTC" else rnd.uniform(0.7, 1.6) for m in NAMES}
    out = {m: [] for m in NAMES}
    for i in range(days):
        drift = 0.0002 if i < 210 else 0.006 if i < 330 else -0.001 if i < 380 else -0.007
        shock = rnd.gauss(0, 0.014)
        if i > 215 and i % 23 == 0:
            shock -= 0.09
        if i > 380 and i % 17 == 0:
            shock += 0.07
        for m in NAMES:
            r = (drift + shock) * beta[m] + rnd.gauss(0, 0.004 if m == "KRW-BTC" else 0.018)
            o = price[m]
            c = o * math.exp(r)
            wick = abs(rnd.gauss(0, 0.02))
            if i > 216 and i % 23 == 1 and m != "KRW-BTC":                       # the day after a crash trades deep below before it recovers
                wick = 0.12
            out[m].append((D0 + i, o, max(o, c) * (1 + wick / 2), min(o, c) * (1 - wick), c, 1000.0, 60e9 if m in NAMES[:4] else 9e9))
            price[m] = c
    return out


class FakeSource:
    """Prices of the made-up market as the exchange would show them at `self.now`."""

    def __init__(self, bars, usd=1400.0):
        self.bars, self.usd, self.now = bars, usd, 0
        self.by = {m: {r[0]: r for r in rows} for m, rows in bars.items()}
        self.warn, self.fail = set(), set()

    def _px(self, m):
        r = self.by[m].get(self.now // 86400)
        return r[1] if r else None

    def universe(self):
        return list(self.bars)

    def spot_days(self, m, today, missing):
        if ("days", m) in self.fail:
            raise U.FetchError("x")
        return [r for r in self.bars[m] if today - missing <= r[0] < today]

    def spot_opens(self, markets):
        return {m: self._px(m) for m in markets if self._px(m)}

    spot_marks = spot_opens

    def warned(self):
        if "warned" in self.fail:
            raise U.FetchError("x")
        return self.warn

    def perp_markets(self):
        return {m: self._px(m) / self.usd for m in self.bars if self._px(m)}

    def perp_days(self, m, today):
        rows = [(r[0],) + tuple(x / self.usd for x in r[1:5]) + r[5:] for r in self.bars[m] if today - 200 <= r[0] <= today]
        return [r for r in rows if r[0] < today], rows[-1][1]

    def funding(self, m, a, b):
        return 0.03 * round((b - a) / 86400)

    def five_min(self, m, perp, day):
        r = self.by[m].get(day)
        if not r:
            return []
        k = self.usd if perp else 1.0
        o, h, l, c = (x / k for x in r[1:5])
        t = day * 86400
        return [(t, o, o, o, o), (t + 300, o, o, o, o), (t + 36000, o, h, o, h), (t + 50400, h, h, l, l), (t + 72000, l, c, l, c)]

    def spot_lows(self, markets):
        """The low of the day so far, as the price list of the exchange shows it."""
        day = self.now // 86400
        rows = {m: [b[3] for b in self.five_min(m, False, day) if b[0] < self.now] for m in markets}
        return {m: min(v) for m, v in rows.items() if v}

    def hours(self, m, count):
        raise U.FetchError("not in this market")


class Base(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.root = pathlib.Path(t.name)
        self.ledgers = []
        self.addCleanup(lambda: [x.close() for x in self.ledgers])

    def ledger(self, name="a"):
        x = LG.Ledger(self.root / name)
        self.ledgers.append(x)
        return x

    def run_from(self, ledger, src, first, last, seconds=200, each=None):
        for day in range(first, last + 1):
            src.now = day * 86400 + seconds
            U.run_daily(ledger, src, src.now)
            if each:
                each(day)


class WholeMarket(Base):
    @classmethod
    def setUpClass(cls):
        cls.market = make_market()

    def check_money(self, led):
        """Every won is somewhere: cash + holdings + transfers + savings = seed + results - transfer fees; the ledger rows say the same as the account."""
        st = led.load_state()
        a = st["accounts"]
        size = sum(p["size"] for p in st["positions"])
        have = a["LONG"]["cash"] + a["SHORT"]["cash"] + a["LONG"]["vault"] + a["SHORT"]["vault"] + size + sum(t["net"] for t in st["in_transit"])
        self.assertAlmostEqual(have, B.SEED + st["realized"] - st["transfer_fees"], delta=0.5)
        row = led.cx.execute("SELECT SUM(net_krw), SUM(CASE WHEN status='OPEN' THEN size ELSE 0 END), SUM(status='OPEN') FROM u_positions").fetchone()
        self.assertAlmostEqual(row[0] or 0, st["realized"], delta=0.5)
        self.assertAlmostEqual(row[1] or 0, size, delta=0.5)
        self.assertEqual(row[2] or 0, len(st["positions"]))
        for x in ("LONG", "SHORT"):
            self.assertGreaterEqual(a[x]["cash"], -0.01)
            self.assertGreaterEqual(a[x]["vault"], 0)
        self.assertLessEqual(len(B.tactical(st)), C.LONG_SLOTS)
        self.assertLessEqual(len(B.held(st, "SHORT", B.CORE_SHORTS)), C.SHORT_SLOTS)
        self.assertLessEqual(len(B.held(st, "SHORT", ("PERP_FLUSH",))), C.PERP_FLUSH_MAX_SLOTS)
        keys = [(p["acct"], p["market"]) for p in st["positions"] if p["sleeve"] not in ("VALUE_DCA", "FILL")]
        self.assertEqual(len(keys), len(set(keys)))

    def test_bull_dip_and_bear_keep_every_won_and_use_both_accounts(self):
        led, src = self.ledger(), FakeSource(self.market)
        weights = []

        def each(day):
            self.check_money(led)
            weights.append(led.load_state()["regime"]["target_long_weight"])

        self.run_from(led, src, D0 + 215, D0 + 550, each=each)
        sleeves = {r[0]: r[1] for r in led.cx.execute("SELECT sleeve, COUNT(*) FROM u_positions GROUP BY sleeve")}
        for s in ("BULL", "FLUSH", "LOW20", "REJ", "PERP_FLUSH"):
            self.assertIn(s, sleeves, sleeves)
        self.assertNotIn("VALUE_DCA", sleeves)                                   # far below 200,000,000 won
        self.assertNotIn("BEAR_CORE_TOP4", sleeves)
        self.assertEqual(set(weights), {0.9, 0.6, 0.4})
        moves = [dict(r) for r in led.cx.execute("SELECT * FROM u_transfers ORDER BY day")]
        self.assertTrue(moves)
        for a, b in zip(moves, moves[1:]):
            self.assertGreaterEqual(b["day"] - a["day"], C.ALLOC_COOLDOWN_DAYS)
        for m in moves:
            self.assertEqual(m["arrive_day"], m["day"] + 2)                       # decided at the open of day+1, there at the next open
            self.assertAlmostEqual(m["fee"], m["gross"] * C.ALLOC_TRANSFER_FEE, places=2)
            self.assertGreaterEqual(m["gross"], C.ALLOC_MIN_TRANSFER_KRW)
        months = [dict(r) for r in led.cx.execute("SELECT * FROM u_months ORDER BY key")]
        self.assertTrue(any(m["pnl"] > 0 and abs(m["moved"]) > 0 for m in months))
        for m in months:
            if m["pnl"] > 0:
                self.assertLessEqual(m["moved"], 0.2 * m["pnl"] + 1.0)            # 20 %, or all the cash there is when the rest is invested
        self.assertTrue(any(m["pnl"] > 0 and abs(m["moved"] - 0.2 * m["pnl"]) < 1.0 for m in months))
        self.assertTrue(any(m["pnl"] < 0 and m["moved"] < 0 for m in months))    # a losing month is refilled from the savings
        self.assertEqual(led.cx.execute("SELECT COUNT(*) FROM u_positions WHERE research NOT LIKE '%reason_ko%'").fetchone()[0], 0)
        self.assertEqual(led.cx.execute("SELECT COUNT(*) FROM u_positions WHERE status='CLOSED' AND (exit_kind='' OR exit_at IS NULL OR exit_at<entry_at)").fetchone()[0], 0)
        # the screen record says the same as the account
        rec = H.ledger_record(self.root / "a")
        self.assertNotIn("load_diagnostic", rec)
        json.dumps(rec)
        un = rec["unified"]
        self.assertAlmostEqual(un["total"], B.SEED + rec["total_pnl"] - rec["transfer_fees"], delta=5)
        self.assertEqual(rec["positions_count"], len(rec["positions"]))
        self.assertEqual([s["on"] for s in un["switches"]], [False, False])
        kinds = {r[0] for r in led.cx.execute("SELECT DISTINCT exit_kind FROM u_positions WHERE status='CLOSED'")}
        for k in kinds:
            self.assertNotEqual(H.exit_text(k), k, k)                             # every reason has Korean words
        pid = led.cx.execute("SELECT id FROM u_positions WHERE status='CLOSED' LIMIT 1").fetchone()[0]
        for side in ("BUY", "SELL"):
            self.assertTrue(H.basis(self.root / "a", pid, side)["verified_trade_basis"])

    def test_the_future_changes_nothing_and_a_restart_continues(self):
        cut = D0 + 400
        led, src = self.ledger("a"), FakeSource(self.market)
        self.run_from(led, src, D0 + 300, cut)
        other = {m: [r if r[0] < cut or (r[0] == cut and False) else (r[0], r[1], r[2] * 9, r[3] / 9, r[4] * 5, 1.0, 1.0) for r in rows] for m, rows in self.market.items()}
        led2, src2 = self.ledger("b"), FakeSource(other)
        for day in range(D0 + 300, cut + 1):                                      # a new ledger object every day = a restart every day
            led2.close()
            self.ledgers.remove(led2)
            led2 = self.ledger("b")
            self.run_from(led2, src2, day, day)
        self.assertEqual(json.dumps(led.load_state(), sort_keys=True), json.dumps(led2.load_state(), sort_keys=True))

    def test_days_missed_while_off_close_positions_but_buy_nothing(self):
        led, src = self.ledger(), FakeSource(self.market)
        self.run_from(led, src, D0 + 250, D0 + 300)
        n = led.cx.execute("SELECT MAX(id) FROM u_positions").fetchone()[0]
        market = led.cx.execute("SELECT COUNT(*) FROM u_positions").fetchone()[0]
        moves = led.cx.execute("SELECT COUNT(*) FROM u_transfers").fetchone()[0]
        src.now = (D0 + 345) * 86400 + 5 * 3600                                   # back after 45 days, 14:00 KST: outside the entry window
        self.assertEqual(U.run_daily(led, src, src.now), 45)
        self.check_money(led)
        resting = led.cx.execute("SELECT COUNT(*) FROM u_positions WHERE limit_price>0 AND sleeve<>'FILL' AND id>?", (n,)).fetchone()[0]
        self.assertEqual(led.cx.execute("SELECT COUNT(*) FROM u_positions").fetchone()[0], market + resting)           # only limits that were resting, never a market entry
        self.assertLessEqual(resting, 20)
        self.assertEqual(led.cx.execute("SELECT COUNT(*) FROM u_transfers").fetchone()[0], moves)
        for o in led.load_state()["orders"]:
            self.assertEqual(o["placed_at"], src.now)                            # a late limit never looks at candles before it was placed

    def test_stop_switch_and_unreadable_warning_list_block_entries_not_exits(self):
        for how in ("paused", "warned"):
            led, src = self.ledger(how), FakeSource(self.market)
            self.run_from(led, src, D0 + 250, D0 + 300)
            n, opened = led.cx.execute("SELECT COUNT(*), SUM(status='OPEN') FROM u_positions").fetchone()
            self.assertGreater(opened, 0)
            if how == "warned":
                src.fail.add("warned")
            waiting = len(led.load_state()["orders"])
            for day in range(D0 + 301, D0 + 420):
                src.now = day * 86400 + 200
                U.run_daily(led, src, src.now, paused=how == "paused")
            n2, opened2 = led.cx.execute("SELECT COUNT(*), SUM(status='OPEN') FROM u_positions").fetchone()
            self.assertLessEqual(n2, n + waiting)
            self.assertEqual(opened2, 0)
            self.check_money(led)


class RealSource(unittest.TestCase):
    """The real network class with a stand-in for the web answer (found on the first live scan: a 429 of the Upbit module was an error class the scan did not know)."""

    def answers(self, *codes):
        import urllib.error
        seen, left = [], list(codes)

        class R:
            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def read(self):
                return json.dumps([{"candle_date_time_utc": "2024-10-03T00:00:00", "opening_price": 1, "high_price": 2, "low_price": 1, "trade_price": 2, "candle_acc_trade_volume": 1, "candle_acc_trade_price": 2}]).encode()

        def opened(req, timeout=0):
            seen.append(req.full_url)
            code = left.pop(0) if left else 200
            if code != 200:
                raise urllib.error.HTTPError(req.full_url, code, "Too Many Requests" if code == 429 else "x", {}, None)
            return R()

        return seen, opened

    def test_busy_answers_are_waited_out_and_every_failure_is_one_class(self):
        src = U.Source()
        for codes, asks, ok in (((429, 429), 3, True), ((429,) * 9, U.BUSY_TRIES, False), ((500,), 1, False)):
            seen, opened = self.answers(*codes)
            with mock.patch("urllib.request.urlopen", opened), mock.patch.object(U.time, "sleep", lambda s: None):
                if ok:
                    self.assertEqual(len(src.spot_days("KRW-BTC", 30000, 1)), 1)
                else:
                    with self.assertRaises(U.FetchError):
                        src.spot_days("KRW-BTC", 30000, 1)
            self.assertEqual(len(seen), asks)


class Pieces(Base):
    def state(self):
        st = B.new_state(0.6)
        st["last_day"] = D0
        return st

    def test_limit_needs_to_trade_through_and_only_after_it_was_placed(self):
        st = self.state()
        t = (D0 + 1) * 86400
        base = {"acct": "LONG", "sleeve": "FLUSH", "market": "KRW-C01", "perp": False, "signal_day": D0, "valid_day": D0 + 1, "limit": 100.0, "through": 99.6, "slot_frac": 0.2, "value_krw": 9e9, "research": {"reason_ko": "x"}}
        st["next_id"] = 3
        orders = [dict(base, id=1, placed_at=t + 1000, checked_to=t + 1000), dict(base, id=2, market="KRW-C02", placed_at=t, checked_to=t)]
        st["orders"] = orders
        led = self.ledger()
        led.apply(st, [dict(o, type="ORDER") for o in orders])

        class S:
            rows = {"KRW-C01": [(t + 900, 101, 101, 90, 101), (t + 1200, 101, 101, 99.8, 101)], "KRW-C02": [(t + 300, 101, 101, 99.7, 101)]}

            def five_min(self, m, perp, day):
                return self.rows[m]

            def spot_marks(self, ms):
                return {}

            perp_markets = None

        U.settle(led, S(), t + 1600)
        self.assertEqual(led.load_state()["positions"], [])                      # before placement / touched but not through
        S.rows = {"KRW-C01": [(t + 1500, 99, 99, 99.5, 99)], "KRW-C02": [(t + 1500, 101, 101, 99.9, 101)]}
        U.settle(led, S(), t + 1900)
        pos = led.load_state()["positions"]
        self.assertEqual([(p["id"], p["entry"]) for p in pos], [(1, 100.0)])     # R35: a limit fills AT the limit
        self.assertEqual(led.cx.execute("SELECT status FROM u_orders WHERE id=1").fetchone()[0], "FILLED")

    def short(self, led, entry_at, sleeve="REJ"):
        st, ev = self.state(), []
        p = B.open_position(st, ev, "SHORT", sleeve, "KRW-C01", 100.0, 400000, D0 + 1, entry_at, D0, {"reason_ko": "x"}, side="SHORT")
        led.apply(st, ev)
        return p["id"]

    def test_short_is_bought_back_within_the_day_at_sixty_percent_up(self):
        t = (D0 + 1) * 86400

        class S:
            rows, asked, broken = [], [], False

            def five_min(self, m, perp, day):
                self.asked.append((m, perp, day))
                if self.broken:
                    raise U.FetchError("x")
                return [b for b in self.rows if b[0] // 86400 == day]

            def funding(self, m, a, b):
                return -0.5

        for sleeve in B.CORE_SHORTS:
            led, src = self.ledger(sleeve), S()
            self.short(led, t + 200, sleeve)
            S.rows = [(t, 100, 300, 100, 100), (t + 300, 100, 159.9, 100, 150)]      # a high before the entry and one just under the line
            U.settle(led, src, t + 900)
            self.assertEqual(len(led.load_state()["positions"]), 1)
            S.rows = [(t + 300, 100, 999, 100, 100), (t + 900, 150, 170, 150, 101)]  # the candle already looked at is not read twice; the spike is gone at the close
            S.broken = True
            U.settle(led, src, t + 1210)
            self.assertEqual(led.load_state()["positions"][0]["seen_to"], t + 900)   # not read = not looked at
            S.broken = False
            U.settle(led, src, t + 1210)
            row = led.cx.execute("SELECT exit_price, exit_kind, exit_at, net_pct FROM u_positions").fetchone()
            self.assertAlmostEqual(row[0], 160.0)
            self.assertEqual((row[1], row[2]), ("SHORT_EMERGENCY_STOP_60", t + 900))
            self.assertAlmostEqual(row[3], -60.0 - 0.5 - C.PERP_RT_COST_PCT, places=6)
            self.assertIn("비상", H.exit_text(row[1]))
        led = self.ledger("gap")
        self.short(led, t + 200)
        S.rows = [(t + 600, 175, 180, 170, 175)]
        U.settle(led, S(), t + 900)
        self.assertAlmostEqual(led.cx.execute("SELECT exit_price FROM u_positions").fetchone()[0], 175.0)   # never better than the market

    def test_sixty_percent_stop_waits_for_the_daily_exits_of_an_earlier_day_and_leaves_other_sleeves_alone(self):
        t = (D0 + 1) * 86400

        class S:
            def five_min(self, m, perp, day):
                return [(day * 86400 + 600, 100, 400 if day > D0 + 1 else 100, 100, 100)]

        led = self.ledger()
        self.short(led, t + 200)
        U.settle(led, S(), t + 3 * 86400)                                        # back after three days: day one was not closed by the daily run yet
        self.assertEqual(led.load_state()["positions"][0]["seen_to"], t + 86400)
        st, ev = self.state(), []
        B.open_position(st, ev, "SHORT", "PERP_FLUSH", "KRW-C01", 100.0, 400000, D0 + 1, t, D0, {})
        B.open_position(st, ev, "SHORT", "BEAR_CORE_TOP4", "KRW-ETH", 100.0, 400000, D0 + 1, t, D0, {}, side="SHORT", lev=1.5)
        led = self.ledger("b")
        led.apply(st, ev)
        S.five_min = lambda self, m, perp, day: [(day * 86400 + 600, 100, 400, 100, 100)]
        U.settle(led, S(), t + 3000)
        self.assertEqual(len(led.load_state()["positions"]), 2)

    def test_daily_candle_is_the_second_net_of_the_sixty_percent_stop(self):
        import unified_short_engine_v040 as US
        pos = {"entry_price": 100.0, "days_held": 1, "hold_days": 7, "sleeve": "REJ"}
        rows = lambda h: [(D0 + i, 100, 100, 100, 100) for i in range(30)] + [(D0 + 30, 100, h, 90, 99)]
        self.assertNotIn("EMERGENCY", US.evaluate_short_exit(pos, rows(159.9), 30)["reason"])
        for h in (160.0, 400.0):
            d = US.evaluate_short_exit(pos, rows(h), 30)
            self.assertEqual((d["action"], d["reason"], d["fill_price"]), ("EXIT_CLOSE", "SHORT_EMERGENCY_STOP_60", 160.0))

    def test_only_limits_that_can_fill_are_asked_for_candles(self):
        t = (D0 + 1) * 86400
        mk = lambda i, m, **k: dict({"id": i, "acct": "LONG", "sleeve": "FLUSH", "market": m, "perp": False, "signal_day": D0, "valid_day": D0 + 1, "limit": 100.0, "through": 99.6, "slot_frac": 0.1, "value_krw": 9e9,
                                     "research": {"reason_ko": "x"}, "placed_at": t, "checked_to": t}, **k)

        class S:
            asked, listed, low = [], [], {}

            def five_min(self, m, perp, day):
                self.asked.append(m)
                return [(day * 86400 + 300, 100, 100, 99.0, 100)]

            def spot_lows(self, ms):
                self.listed.append(list(ms))
                if self.low is None:
                    raise U.FetchError("x")
                return self.low

            def spot_marks(self, ms):
                return {}

        def go(name, low, now, change=None):
            S.asked, S.listed, S.low = [], [], low
            led, st = self.ledger(name), self.state()
            st["next_id"] = 50
            st["orders"] = [mk(1, "KRW-A"), mk(2, "KRW-B"), mk(3, "KRW-P", acct="SHORT", sleeve="PERP_FLUSH", perp=True)]
            ev = [dict(o, type="ORDER") for o in st["orders"]]
            if change:
                change(st, ev)
            led.apply(st, ev)
            U.settle(led, S(), now)
            return led.load_state()

        st = go("one", {"KRW-A": 99.0, "KRW-B": 99.7}, t + 900)
        self.assertEqual((sorted(S.asked), S.listed), (["KRW-A", "KRW-P"], [["KRW-A", "KRW-B"]]))      # one question for the list, candles only of the touched one (and of the perpetual)
        self.assertEqual(sorted(p["market"] for p in st["positions"]), ["KRW-A", "KRW-P"])
        self.assertEqual([(o["market"], o["checked_to"]) for o in st["orders"]], [("KRW-B", t + 900)])
        for name, low in (("none", {}), ("bad", None)):                          # no answer: everything is read as before
            go(name, low, t + 900)
            self.assertEqual(sorted(S.asked), ["KRW-A", "KRW-B", "KRW-P"])
        go("yesterday", {"KRW-A": 500.0, "KRW-B": 500.0}, t + 86400 + 200)       # the low of the new day says nothing about the day before
        self.assertEqual((sorted(set(S.asked)), S.listed), (["KRW-A", "KRW-B", "KRW-P"], []))

        def slots(st, ev):
            for i in range(C.LONG_SLOTS):
                B.open_position(st, ev, "LONG", "REL", "KRW-Z%d" % i, 100.0, 10000, D0, t - 86400, D0 - 1, {})

        def broke(st, ev):
            st["accounts"]["LONG"]["cash"] = C.MIN_ORDER_KRW - 1

        def broke_with_fill(st, ev):
            B.open_position(st, ev, "LONG", "FILL", "KRW-F", 99.0, 1e6, D0 + 1, t, D0 + 1, {})
            st["accounts"]["LONG"]["cash"] = 0.0

        for name, change in (("slots", slots), ("broke", broke)):
            st = go(name, {"KRW-A": 1.0, "KRW-B": 1.0}, t + 900, change)
            self.assertEqual((S.asked, S.listed), (["KRW-P"], []))
            self.assertEqual([(o["id"], o["checked_to"]) for o in st["orders"]], [(1, t + 900), (2, t + 900)])      # looked at: a later free slot never fills at a past touch
        go("fill", {"KRW-A": 99.0, "KRW-B": 99.0}, t + 900, broke_with_fill)     # a FILL holding can give way: the limits are read
        self.assertIn("KRW-A", S.asked)

    def test_dollar_coins_are_not_in_the_list(self):
        import market_panic_v159 as MP
        names = ["KRW-" + x for x in ("USDGO", "USD1", "PYUSD", "USDG", "RLUSD", "USDS", "USDT", "XRP")]
        self.assertEqual(MP.parse_universe([{"market": m} for m in names], [{"market": m, "acc_trade_price_24h": 1e9} for m in names]), ["KRW-XRP"])

    def test_costs(self):
        spot = {"perp": False, "side": "LONG", "entry": 100.0, "size": 1e6, "lev": 1.0}
        self.assertAlmostEqual(B.net_pct(spot, 100.0), -0.5, places=2)
        short = {"perp": True, "side": "SHORT", "entry": 100.0, "size": 1e6, "lev": 1.5, "funding": 0.1}
        self.assertAlmostEqual(B.net_pct(short, 90.0), 1.5 * (10 + 0.1 - 0.21), places=6)
        plong = dict(short, side="LONG", lev=1.0)
        self.assertAlmostEqual(B.net_pct(plong, 90.0), -10 - 0.1 - 0.21, places=6)   # a long pays the funding
        self.assertGreaterEqual(B.net_pct(dict(short), 1000.0), -100.0)

    def test_hourly_crash_buys_three_deepest_and_sells_at_three_percent(self):
        led = self.ledger()
        led.apply(self.state(), [])
        t = (D0 + 1) * 86400 + 7 * 3600
        for m in ("KRW-BTC", "KRW-A", "KRW-B", "KRW-D", "KRW-E", "KRW-SMALL"):
            led.save_bars(m, [(D0, 1, 1, 1, 100, 1, 1e9 if m == "KRW-SMALL" else 60e9)])
        rets = {"KRW-BTC": -0.03, "KRW-A": -0.05, "KRW-B": -0.04, "KRW-D": -0.06, "KRW-E": -0.01, "KRW-SMALL": -0.2}

        class S:
            def hours(self, m, n):
                out = [(t - 3600 * (n - i), 100, 100, 100, 100 + (i % 2)) for i in range(n - 1)]
                return out + [(t - 3600, 100, 100, 90, out[-1][4] * (1 + rets[m]))]

            def spot_marks(self, ms):
                return {m: 100.0 for m in ms}

            high = 104.0

            def five_min(self, m, perp, day):
                return [(t + 300, 100, self.high if m == "KRW-A" else 101.0, 99, 100)]

        src = S()
        self.assertIsNone(U.run_hour(led, src, t + 3))
        r = U.run_hour(led, src, t + 10)
        self.assertEqual(sorted(r["bought"]), ["KRW-A", "KRW-B", "KRW-D"])
        self.assertIsNone(U.run_hour(led, src, t + 30))                          # once an hour
        entry = led.load_state()["positions"][0]["entry"]
        self.assertAlmostEqual(entry, 100.1)
        U.settle(led, src, t + 900)
        sold = led.cx.execute("SELECT market, exit_price, exit_kind FROM u_positions WHERE status='CLOSED'").fetchall()
        self.assertEqual([tuple(x) for x in sold], [("KRW-A", entry * 1.03, "TP")])
        U.settle(led, src, t + 10 + 24 * 3600)
        self.assertEqual(led.load_state()["positions"], [])
        self.assertEqual(led.cx.execute("SELECT COUNT(*) FROM u_positions WHERE exit_kind='TIME_24H'").fetchone()[0], 2)
        led2 = self.ledger("late")
        led2.apply(self.state(), [])
        self.assertEqual(U.run_hour(led2, src, t + 400)["reason"], "STALE")

    def test_second_tranche_and_trim_keep_the_money(self):
        st, ev = self.state(), []
        p = B.open_position(st, ev, "SHORT", "BEAR_CORE_TOP4", "KRW-ETH", 100.0, 300000, D0 + 1, 0, D0, {}, side="SHORT", lev=1.5)
        B.add_to(st, ev, p, 90.0, 300000, 1, tranche=2)
        self.assertAlmostEqual(p["entry"], 600000 / (3000 + 300000 / 90.0))
        b = B.open_position(st, ev, "LONG", "BULL", "KRW-XRP", 100.0, 1e6, D0 + 1, 0, D0, {})
        B.close_position(st, ev, b, 200.0, D0 + 2, 5, "BULL_TRIM", frac=0.4)
        self.assertAlmostEqual(b["size"], 6e5)
        led = self.ledger()
        led.apply(st, ev)
        row = led.cx.execute("SELECT size, part_of, status FROM u_positions WHERE part_of IS NOT NULL").fetchone()
        self.assertEqual((round(row[0]), row[1], row[2]), (400000, b["id"], "CLOSED"))
        self.assertAlmostEqual(led.cx.execute("SELECT size FROM u_positions WHERE id=?", (b["id"],)).fetchone()[0], 6e5)

    def test_forced_sale_and_damaged_state(self):
        root = self.root / "a"
        led = self.ledger()
        st, ev = self.state(), []
        p = B.open_position(st, ev, "LONG", "REL", "KRW-XRP", 100.0, 1e6, D0 + 1, 0, D0, {})
        led.apply(st, ev)
        r = U.manual_sell(root, p["id"], lambda m: 110.0, now=99 * 86400)
        self.assertEqual(r["kind"], "MANUAL")
        self.assertGreater(r["pnl"], 90000)
        with self.assertRaises(ValueError):
            U.manual_sell(root, p["id"], lambda m: 110.0)
        led.cx.execute("UPDATE u_state SET value='{broken'")
        with self.assertRaises(ValueError):
            U.run_daily(led, None, (D0 + 5) * 86400)                             # never a silent new seed
        self.assertIn("load_diagnostic", H.ledger_record(root))


class OldStrategies(unittest.TestCase):
    def test_old_coin_strategies_take_no_entry_and_cannot_be_resumed(self):
        SP.reset_for_test()
        self.addCleanup(SP.reset_for_test)
        for s in ("swap", "panic", "ma", "trend"):
            self.assertTrue(SP.is_paused("coin", s), s)
            SP.set_paused("coin", s, None, False)
            self.assertTrue(SP.is_paused("coin", s), s)
        self.assertFalse(SP.is_paused("coin", "unified"))
        for s in ("ma", "trend", "gmo", "close"):
            self.assertFalse(SP.is_paused("stock", s), s)
        snap = SP.snapshot()
        self.assertEqual([r["id"] for r in snap["markets"]["coin"]], ["unified"])
        self.assertEqual([r["id"] for r in snap["wind_down"]], ["swap", "panic", "ma"])

    def test_steps_fail_alone(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(U.time, "time", return_value=1e9):
            s = U._Steps(d)
            self.assertIsNone(s.run("daily", lambda: 1 / 0))
            self.assertEqual(s.run("five", lambda: 3), 3)
            self.assertIsNone(s.run("daily", lambda: 1))                         # waits before the next try
            U.time.time.return_value = 1e9 + 31
            self.assertEqual(s.run("daily", lambda: 1), 1)
            self.assertEqual(s.bad, {})


if __name__ == "__main__":
    unittest.main()
