"""0.3.38: the research evidence capture re-read every changed ledger in full every 90 s and was the busiest engine thread
(about 0.66 core, 5 of every 6.5 minutes). It is history only, so it runs every 30 minutes while the stock market can trade
(weekdays 08:00-20:00 KST) and every 10 minutes otherwise; the busy flag still prevents two captures at once."""
from __future__ import annotations

import datetime as dt
import pathlib
import unittest

import android_runtime_v078 as rt

KST = dt.timezone(dt.timedelta(hours=9))


class Gap(unittest.TestCase):
    def test_weekday_market_hours_every_30_minutes(self):
        for h, m in ((8, 0), (9, 0), (15, 25), (19, 59)):
            self.assertEqual(rt._evidence_capture_gap_s(dt.datetime(2026, 12, 21, h, m, tzinfo=KST)), 1800.0)

    def test_night_and_weekend_every_10_minutes(self):
        self.assertEqual(rt._evidence_capture_gap_s(dt.datetime(2026, 12, 21, 20, 0, tzinfo=KST)), 600.0)
        self.assertEqual(rt._evidence_capture_gap_s(dt.datetime(2026, 12, 22, 7, 59, tzinfo=KST)), 600.0)
        self.assertEqual(rt._evidence_capture_gap_s(dt.datetime(2026, 12, 19, 12, 0, tzinfo=KST)), 600.0)   # Saturday

    def test_capture_uses_the_gap_not_90_seconds(self):
        src = pathlib.Path(rt.__file__).read_text(encoding="utf-8")
        body = src.split("def _capture_pc_research_evidence_async(self):", 1)[1].split("def work():", 1)[0]
        self.assertIn("_evidence_capture_gap_s()", body)
        self.assertNotIn("<90.0", body)

    def test_second_call_inside_the_gap_starts_nothing(self):
        class Host: pass
        h = Host(); h._phone_evidence_capture_busy = False
        import time
        h._phone_evidence_last_started = time.monotonic()
        started = []
        orig = rt.threading.Thread
        rt.threading.Thread = lambda *a, **k: started.append(1) or orig(target=lambda: None)
        try:
            rt._capture_pc_research_evidence_async(h)
        finally:
            rt.threading.Thread = orig
        self.assertEqual(started, [])


if __name__ == "__main__":
    unittest.main()
