#!/usr/bin/env python3
"""1.0.7 (#231): the holding period of a stock card is counted in trading sessions; the Java helper must agree with the engine."""
import re
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
JAVA = ROOT / "ARTITRADE_ANDROID/app/src/main/java/com/artitrade/mobile/HoldSessions.java"


class HoldSessions(unittest.TestCase):
    def test_closed_days_equal_the_engine_calendar(self):
        text = JAVA.read_text(encoding="utf-8")
        java = set(re.findall(r'"(\d{4}-\d{2}-\d{2})"', re.search(r"CLOSED = \{(.*?)\};", text, re.S).group(1)))
        from d_calendar import STATIC_CLOSED
        engine = {"%s-%s-%s" % (d[:4], d[4:6], d[6:]) for d in STATIC_CLOSED}
        self.assertEqual(java, engine)

    def test_sell_session_equals_the_engine_final_open_day(self):
        from projectgmo.engine import Settings
        n = int(re.search(r"GMO_SELL_SESSION = (\d+);", JAVA.read_text(encoding="utf-8")).group(1))
        self.assertEqual(n, Settings().final_open_day)

    def test_java_count_equals_the_engine_index_function(self):
        from datetime import date, timedelta
        import tempfile
        import d_gmo_runtime as g
        tmp = Path(tempfile.mkdtemp())
        text = JAVA.read_text(encoding="utf-8")
        closed = set(re.findall(r'"(\d{4}-\d{2}-\d{2})"', re.search(r"CLOSED = \{(.*?)\};", text, re.S).group(1)))
        def java_index(entry, today):
            n, d = 0, entry
            while d <= today:
                if d.weekday() < 5 and d.isoformat() not in closed:
                    n += 1
                d += timedelta(days=1)
            return n
        for entry in (date(2026, 11, 19), date(2026, 11, 23), date(2026, 12, 22), date(2026, 12, 24)):
            for k in range(0, 25):
                today = entry + timedelta(days=k)
                self.assertEqual(java_index(entry, today), g._index(entry.isoformat(), today, tmp), (entry, today))


if __name__ == "__main__":
    unittest.main()
