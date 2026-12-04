#!/usr/bin/env python3
"""1.0.4: the fast numeric strptime path returns exactly what the original parser returns and defers everything else to it."""
import datetime as dt
import random
import unittest

import _strptime

import fast_strptime_v104 as F


class Parity(unittest.TestCase):
    def setUp(self):
        self.was = _strptime._strptime_datetime
        F.install()
        self.addCleanup(F.uninstall)

    def orig(self, text, fmt, cls=dt.datetime):
        return F._original(cls, text, fmt)

    def test_the_patch_is_what_datetime_strptime_calls(self):
        before = F._STATE["fallback"]
        self.assertEqual(dt.datetime.strptime("20261204093000", "%Y%m%d%H%M%S"), dt.datetime(2026, 12, 4, 9, 30))
        self.assertEqual(F._STATE["fallback"], before)             # the fast path answered: no fallback

    def test_five_formats_match_the_original_on_random_valid_values(self):
        rnd = random.Random(7)
        base = dt.datetime(2020, 1, 1)
        for _ in range(3000):
            t = base + dt.timedelta(seconds=rnd.randrange(0, 8 * 365 * 86400))
            for fmt in F._FORMATS:
                text = t.strftime(fmt)
                self.assertEqual(F.parse(dt.datetime, text, fmt), self.orig(text, fmt), (fmt, text))

    def test_the_literal_00_format_and_other_formats_use_the_original(self):
        before = F._STATE["fallback"]
        self.assertEqual(dt.datetime.strptime("20261204093000", "%Y%m%d%H%M00"), self.orig("20261204093000", "%Y%m%d%H%M00"))
        self.assertGreater(F._STATE["fallback"], before)
        self.assertEqual(dt.datetime.strptime("Fri Dec  4 09:30:00 2026", "%a %b %d %H:%M:%S %Y"), dt.datetime(2026, 12, 4, 9, 30))

    def test_invalid_values_raise_the_originals_error(self):
        for text, fmt in (("20261304093000", "%Y%m%d%H%M%S"), ("20261204243000", "%Y%m%d%H%M%S"), ("20261204096100", "%Y%m%d%H%M%S"),
                          ("20260230", "%Y%m%d"), ("00001204", "%Y%m%d"), ("2026120409300x", "%Y%m%d%H%M%S"),
                          ("２０２６１２０４", "%Y%m%d"), ("2026-12-04 09:30:00", "%Y%m%d%H%M%S"), ("2026-12-04X09:30:00", "%Y-%m-%dT%H:%M:%S"), ("", "%Y%m%d"),
                          ("+026120409300", "%Y%m%d%H%M%S")):
            with self.assertRaises(ValueError, msg=(text, fmt)):
                F.parse(dt.datetime, text, fmt)
            with self.assertRaises(ValueError):
                self.orig(text, fmt)

    def test_a_13_digit_string_is_left_to_the_original_which_accepts_it(self):
        self.assertEqual(dt.datetime.strptime("2026120409300", "%Y%m%d%H%M%S"), self.orig("2026120409300", "%Y%m%d%H%M%S"))

    def test_non_string_input_and_subclasses_behave_like_the_original(self):
        class Clock(dt.datetime):
            pass
        value = Clock.strptime("20261204093000", "%Y%m%d%H%M%S")
        self.assertIsInstance(value, Clock)
        self.assertEqual(value, dt.datetime(2026, 12, 4, 9, 30))
        with self.assertRaises(TypeError):
            dt.datetime.strptime(20261204093000, "%Y%m%d%H%M%S")

    def test_faster_than_the_original(self):
        import time
        text = "20261204093000"
        t0 = time.perf_counter()
        for _ in range(20000):
            self.orig(text, "%Y%m%d%H%M%S")
        slow = time.perf_counter() - t0
        t0 = time.perf_counter()
        for _ in range(20000):
            F.parse(dt.datetime, text, "%Y%m%d%H%M%S")
        fast = time.perf_counter() - t0
        self.assertLess(fast * 2, slow)                           # about 3x on a desktop (the phone's per-call cost of the original is several times higher)

    def test_install_is_idempotent_and_reversible(self):
        self.assertFalse(F.install())
        F.uninstall()
        self.assertIs(_strptime._strptime_datetime, F._original)
        self.assertTrue(F.install())


if __name__ == "__main__":
    unittest.main()
