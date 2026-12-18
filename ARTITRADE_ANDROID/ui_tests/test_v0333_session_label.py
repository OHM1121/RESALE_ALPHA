"""0.3.33 CC-7: feed_health rows carry the market session and whether ticks are expected."""
import datetime as dt
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app", "src", "main", "python"))
import stock_feed_resilience_v0450 as fr

KST = dt.timezone(dt.timedelta(hours=9))


def at(hh, mm, day=18):          # 2026-12-18 is a Friday
    return dt.datetime(2026, 12, day, hh, mm, 0, tzinfo=KST)


class SessionLabelTest(unittest.TestCase):
    def test_boundaries(self):
        cases = [((7, 59), ("CLOSED", False)), ((8, 0), ("NXT_PRE", True)), ((8, 49), ("NXT_PRE", True)), ((8, 50), ("OPEN_CALL", False)),
                 ((9, 0), ("REGULAR", True)), ((15, 19), ("REGULAR", True)), ((15, 20), ("CLOSE_CALL", False)), ((15, 29), ("CLOSE_CALL", False)),
                 ((15, 30), ("PAUSE", False)), ((15, 59), ("PAUSE", False)), ((16, 0), ("NXT_AFTER", True)), ((19, 59), ("NXT_AFTER", True)),
                 ((20, 0), ("CLOSED", False)), ((23, 30), ("CLOSED", False))]
        for (h, m), want in cases:
            self.assertEqual(fr.session_label(at(h, m)), want, (h, m))

    def test_weekend_is_closed(self):
        self.assertEqual(fr.session_label(at(10, 0, day=19)), ("CLOSED", False))     # Saturday
        self.assertEqual(fr.session_label(at(10, 0, day=20)), ("CLOSED", False))     # Sunday

    def test_sample_row_has_label(self):
        row = fr.sample(None, now=at(15, 35))
        self.assertEqual(row["session"], "PAUSE")
        self.assertFalse(row["ticks_expected"])
        row = fr.sample(None, now=at(17, 5))
        self.assertEqual((row["session"], row["ticks_expected"]), ("NXT_AFTER", True))


if __name__ == "__main__":
    unittest.main()
