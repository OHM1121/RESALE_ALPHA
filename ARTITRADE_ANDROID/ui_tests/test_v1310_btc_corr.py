#!/usr/bin/env python3
"""1.3.1 (#257): the BTC follow / unrelated / opposite label is the correlation of the coin's bar returns with BTC's.

Owner 2026-12-05: 'the BTC follow / unrelated label is a mess, everything says unrelated'. Root cause (measured on 2 years of Upbit hourly candles, 58 coins): the 0.10.0 rule needed the coin to move
>= 3 x BTC inside one BTC bar of >= 2 %, which is almost never true (1,606 UNRELATED, 14 FOLLOW, 1 OPPOSITE observations; all 58 coins UNRELATED) while 92 % of the coin-hours moved in BTC's direction.
"""
import datetime as dt
import random
import tempfile
import unittest
from pathlib import Path

import coin_btc_context_v0100 as B

T0 = dt.datetime(2026, 12, 1, 0, 0, tzinfo=dt.timezone.utc)


def bars(closes, step=60):
    return [{"start": T0 + dt.timedelta(minutes=step * i), "close": c, "open": c, "high": c, "low": c, "volume": 1} for i, c in enumerate(closes)]


def walk(returns_pct, start=100.0):
    out, v = [start], start
    for r in returns_pct:
        v *= 1 + r / 100.0
        out.append(v)
    return out


def btc_returns(n=120, seed=1):
    rnd = random.Random(seed)
    return [rnd.uniform(-1.5, 1.5) for _ in range(n)]


class CorrelationMath(unittest.TestCase):
    def test_a_coin_that_moves_with_btc_has_correlation_near_one_and_the_right_beta(self):
        r = btc_returns()
        btc = bars(walk(r)); coin = bars(walk([1.5 * x for x in r], 10.0))
        n, corr, beta = B.corr_stats(B.changes(btc), B.changes(coin))
        self.assertEqual(n, 120)
        self.assertGreater(corr, 0.999)
        self.assertAlmostEqual(beta, 1.5, places=1)

    def test_an_inverse_coin_has_negative_correlation(self):
        r = btc_returns()
        n, corr, beta = B.corr_stats(B.changes(bars(walk(r))), B.changes(bars(walk([-x for x in r], 10.0))))
        self.assertLess(corr, -0.999)

    def test_too_few_shared_bars_or_a_flat_series_give_no_value(self):
        r = btc_returns(20)
        self.assertIsNone(B.corr_stats(B.changes(bars(walk(r))), B.changes(bars(walk(r, 10.0)))))     # 20 < MIN_SHARED
        r = btc_returns()
        self.assertIsNone(B.corr_stats(B.changes(bars(walk(r))), B.changes(bars([10.0] * 121))))      # flat coin
        self.assertIsNone(B.corr_stats({}, {}))

    def test_only_shared_bars_count(self):
        r = btc_returns(80)
        btc = bars(walk(r)); coin = bars(walk(r, 10.0))[20:]
        n, corr, beta = B.corr_stats(B.changes(btc), B.changes(coin))
        self.assertEqual(n, 60)
        self.assertGreater(corr, 0.999)

    def test_thresholds(self):
        self.assertEqual(B.corr_label(0.40), "FOLLOW")
        self.assertEqual(B.corr_label(0.39), "UNRELATED")
        self.assertEqual(B.corr_label(0.0), "UNRELATED")
        self.assertEqual(B.corr_label(-0.19), "UNRELATED")
        self.assertEqual(B.corr_label(-0.20), "OPPOSITE")
        self.assertIsNone(B.corr_label(None))


class TheOldRuleWasBlind(unittest.TestCase):
    def test_a_coin_moving_one_and_a_half_times_btc_in_the_same_direction_was_called_unrelated(self):
        # the 0.10.0 rule: BTC +2 %, coin +3 % (1.5 x) -> UNRELATED although it is a clear follower
        self.assertEqual(B.classify(2.0, 3.0), "UNRELATED")
        r = btc_returns()
        rnd = random.Random(5)
        coin_r = [1.5 * x + rnd.uniform(-0.4, 0.4) for x in r]
        n, corr, beta = B.corr_stats(B.changes(bars(walk(r))), B.changes(bars(walk(coin_r, 10.0))))
        self.assertGreater(corr, 0.9)
        self.assertEqual(B.corr_label(corr), "FOLLOW")


class StoreAndScreen(unittest.TestCase):
    def test_label_uses_the_longest_frame_and_the_text_keeps_the_word_the_java_screens_read(self):
        r = btc_returns()
        rnd = random.Random(2)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.assertEqual(B.record_corr(root, "KRW-AAA", "5m", B.changes(bars(walk(r))), B.changes(bars(walk([-x for x in r], 10.0)))), 1)     # 5m: opposite
            self.assertEqual(B.corr_labels(root)["KRW-AAA"][0], "OPPOSITE")
            B.record_corr(root, "KRW-AAA", "60m", B.changes(bars(walk(r))), B.changes(bars(walk([1.2 * x for x in r], 10.0))))                        # 60m: follow
            label, n, corr, beta, frame = B.corr_labels(root)["KRW-AAA"]
            self.assertEqual((label, frame, n), ("FOLLOW", "60m", 120))
            B.record_corr(root, "KRW-AAA", "day", B.changes(bars(walk(r))), B.changes(bars(walk([rnd.uniform(-1, 1) for _ in r], 10.0))))             # day: unrelated
            self.assertEqual(B.corr_labels(root)["KRW-AAA"][0], "UNRELATED")
            self.assertEqual(B.corr_labels(root)["KRW-AAA"][4], "day")
            rows = [{"code": "KRW-AAA"}, {"market": "KRW-ZZZ"}]
            B.attach(rows, root)
            self.assertIn(rows[0]["btc_follow"].split()[0], ("BTC추종", "BTC무관", "BTC반대"))
            self.assertIn("(일)", rows[0]["btc_follow"])
            self.assertNotIn("btc_follow", rows[1])

    def test_the_record_replaces_the_row_of_the_same_coin_and_frame(self):
        r = btc_returns()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            B.record_corr(root, "KRW-AAA", "60m", B.changes(bars(walk(r))), B.changes(bars(walk(r, 10.0))))
            B.record_corr(root, "KRW-AAA", "60m", B.changes(bars(walk(r))), B.changes(bars(walk([-x for x in r], 10.0))))
            self.assertEqual(B.corr_labels(root)["KRW-AAA"][0], "OPPOSITE")
            self.assertEqual(len(B.corr_labels(root)), 1)

    def test_tag_text(self):
        self.assertEqual(B.tag(("FOLLOW", 120, 0.713, 1.1, "60m")), "BTC추종 0.71 (60분)")
        self.assertEqual(B.tag(("UNRELATED", 80, 0.12, 0.3, "30m")), "BTC무관 0.12 (30분)")
        self.assertEqual(B.tag(("OPPOSITE", 80, -0.31, -0.4, "day")), "BTC반대 -0.31 (일)")
        self.assertEqual(B.tag(None), "")
        self.assertEqual(B.tag((None, 5, 0.1, 0.1, "5m")), "")

    def test_attach_without_a_record_changes_nothing(self):
        with tempfile.TemporaryDirectory() as tmp:
            rows = [{"code": "KRW-AAA"}]
            B.attach(rows, Path(tmp))
            self.assertNotIn("btc_follow", rows[0])


class ObservePath(unittest.TestCase):
    def setUp(self):
        self._saved = (B._STATE.get("db_root"), dict(B._STATE), B.btc_bars)

    def tearDown(self):
        B.btc_bars = self._saved[2]
        B._STATE.update(db_root=self._saved[0], seen=set(), observed=0)

    def test_observe_writes_the_correlation_once_per_coin_frame_and_bar(self):
        r = btc_returns()
        btc = bars(walk(r)); coin = bars(walk([1.3 * x for x in r], 10.0))
        with tempfile.TemporaryDirectory() as tmp:
            B._STATE["db_root"] = Path(tmp); B._STATE["seen"] = set(); B._STATE["observed"] = 0
            B.btc_bars = lambda frame, now: btc
            now = coin[-1]["start"] + dt.timedelta(hours=1)
            self.assertEqual(B.observe(coin, "60m", "KRW-AAA", now), 1)
            self.assertEqual(B.observe(coin, "60m", "KRW-AAA", now), 0)         # same coin / frame / newest bar
            self.assertEqual(B.corr_labels(Path(tmp))["KRW-AAA"][0], "FOLLOW")
            self.assertEqual(B.observe(coin[:-1], "60m", "KRW-AAA", now), 1)    # the next bar recomputes


if __name__ == "__main__":
    unittest.main()
