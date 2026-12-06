#!/usr/bin/env python3
"""0.10.0: BTC overbought rule for coin reference bars + BTC follow / opposite / unrelated record."""
import datetime as dt
import tempfile
import unittest
from pathlib import Path

import coin_btc_context_v0100 as B

T0 = dt.datetime(2026, 12, 1, 0, 0, tzinfo=dt.timezone.utc)


def bars(closes, step=30):
    return [{"start": T0 + dt.timedelta(minutes=step * i), "close": c, "open": c, "high": c, "low": c, "volume": 1} for i, c in enumerate(closes)]


def rising(n=60, start=100.0, pct=0.6):
    out, v = [], start
    for _ in range(n):
        out.append(v)
        v *= 1 + pct / 100
    return out


def quiet(n=60):
    return [100.0 + (i % 2) * 0.2 for i in range(n)]


class Overbought(unittest.TestCase):
    def test_strong_uptrend_is_overbought_around_the_reference_bar(self):
        b = bars(rising())
        verdict, detail = B.overbought_near(b, b[40]["start"])
        self.assertTrue(verdict, detail)

    def test_quiet_btc_is_not_overbought(self):
        b = bars(quiet())
        self.assertEqual(B.overbought_near(b, b[40]["start"])[0], False)

    def test_only_bars_minus_one_to_plus_one_count(self):
        closes = quiet(50) + [100.0 * 1.12, 100.0 * 1.25]
        b = bars(closes)
        self.assertGreaterEqual(B.rsi20(closes[:52]), 70)
        self.assertTrue(B.overbought_near(b, b[50]["start"])[0])        # bar 51 (+1) overbought
        self.assertFalse(B.overbought_near(b, b[40]["start"])[0])       # ten bars before the spike: outside -1..+1

    def test_unknown_data_never_blocks(self):
        b = bars(rising(10))
        self.assertIsNone(B.overbought_near(b, b[5]["start"])[0])                   # fewer than 21 closes: no RSI
        self.assertIsNone(B.overbought_near(b, T0 - dt.timedelta(days=9))[0])      # reference bar not in the BTC window

    def test_bar_plus_one_not_yet_completed_is_judged_later(self):
        closes = quiet(59) + [100.0 * 1.4]
        b = bars(closes)
        self.assertTrue(B.overbought_near(b, b[59]["start"])[0])         # bar 0 itself
        self.assertFalse(B.overbought_near(b[:-1], b[57]["start"])[0])   # quiet neighbours only


class Follow(unittest.TestCase):
    def test_classification(self):
        self.assertIsNone(B.classify(1.9, 8))
        self.assertEqual(B.classify(2.0, 6.0), "FOLLOW")
        self.assertEqual(B.classify(2.0, 5.9), "UNRELATED")
        self.assertEqual(B.classify(-3.0, -9.5), "FOLLOW")
        self.assertEqual(B.classify(-3.0, 10.0), "OPPOSITE")
        self.assertEqual(B.classify(3.0, -0.5), "UNRELATED")
        self.assertIsNone(B.classify(None, 5))

    def test_record_is_idempotent_and_a_label_needs_three_observations(self):
        btc = bars([100, 103, 103.2, 100, 100.1])                 # +3 %, +0.2 %, -3.1 %, +0.1 %
        coin = bars([10, 10.4, 10.4, 10.05, 10.05])               # +4 %, 0, -3.4 %, 0   -> UNRELATED, UNRELATED
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.assertEqual(B.record(root, "KRW-AAA", "30m", B.changes(btc), B.changes(coin)), 2)
            self.assertEqual(B.record(root, "KRW-AAA", "30m", B.changes(btc), B.changes(coin)), 0)
            self.assertIsNone(B.labels(root)["KRW-AAA"][0])        # two observations: no label yet
            btc2 = bars([100, 104, 104, 100, 100, 104.5])
            coin2 = bars([10, 10.5, 10.5, 10.0, 10.0, 10.6])
            B.record(root, "KRW-AAA", "60m", B.changes(btc2), B.changes(coin2))
            label, n, counts = B.labels(root)["KRW-AAA"]
            self.assertEqual(n, sum(counts.values()))
            self.assertGreaterEqual(n, 4)
            self.assertEqual(label, "UNRELATED")
            rows = [{"code": "KRW-AAA"}, {"code": "KRW-ZZZ"}]
            B.attach(rows, root)
            # 1.3.1 (#257): the screen text comes from the correlation record, not from the 0.10.0 surge-bar record (see test_v1310_btc_corr.py)
            self.assertNotIn("btc_follow", rows[0])
            self.assertNotIn("btc_follow", rows[1])

    def test_majority(self):
        self.assertEqual(B.majority({"FOLLOW": 2, "OPPOSITE": 2, "UNRELATED": 0}), (None, 4))
        self.assertEqual(B.majority({"FOLLOW": 3}), ("FOLLOW", 3))
        self.assertEqual(B.majority({"FOLLOW": 1, "UNRELATED": 1}), (None, 2))


class Install(unittest.TestCase):
    def setUp(self):
        import d_upbit
        self.d = d_upbit
        self.saved = (d_upbit.UpbitPaperRunner._scan_current, d_upbit.ref_features, d_upbit.CoinLedger._buy)
        B._INSTALLED = False

    def tearDown(self):
        d = self.d
        d.UpbitPaperRunner._scan_current, d.ref_features, d.CoinLedger._buy = self.saved
        B._INSTALLED = False
        B._STATE.update(runner=None, btc={}, seen=set(), db_root=None)

    def test_install_wraps_the_three_functions(self):
        B.install()
        self.assertTrue(getattr(self.d.ref_features, "_v0100", False))
        self.assertTrue(getattr(self.d.UpbitPaperRunner._scan_current, "_v0100", False))
        self.assertTrue(getattr(self.d.CoinLedger._buy, "_v0100", False))

    def test_reference_record_is_dropped_when_btc_is_overbought_and_kept_otherwise(self):
        coin_bars = bars(quiet())
        record = {"ref_at": coin_bars[40]["start"].isoformat()}
        self.d.ref_features = lambda *a, **k: dict(record)
        B.install()
        now = coin_bars[-1]["start"] + dt.timedelta(minutes=30)
        bucket = int(now.timestamp()) // 1800
        for btc_closes, kept in ((rising(), False), (quiet(), True)):
            B._STATE["btc"] = {"30m": (bucket, bars(btc_closes))}
            B._STATE["runner"] = object()
            out = self.d.ref_features(coin_bars, "30m", "KRW-AAA", object(), now)
            self.assertEqual(out is not None, kept)
        B._STATE["btc"] = {"30m": (bucket, bars(rising()))}
        self.assertIsNotNone(self.d.ref_features(coin_bars, "30m", "KRW-AAA", object(), now, allow_strong_bear=True))   # research records are never filtered

    def test_btc_itself_and_a_missing_btc_window_are_never_blocked(self):
        coin_bars = bars(quiet())
        self.d.ref_features = lambda *a, **k: {"ref_at": coin_bars[40]["start"].isoformat()}
        B.install()
        now = coin_bars[-1]["start"] + dt.timedelta(minutes=30)
        B._STATE["runner"] = None
        B._STATE["btc"] = {}
        self.assertIsNotNone(self.d.ref_features(coin_bars, "30m", "KRW-AAA", object(), now))
        B._STATE["btc"] = {"30m": (int(now.timestamp()) // 1800, bars(rising()))}
        B._STATE["runner"] = object()
        self.assertIsNotNone(self.d.ref_features(coin_bars, "30m", B.BTC, object(), now))


if __name__ == "__main__":
    unittest.main()
