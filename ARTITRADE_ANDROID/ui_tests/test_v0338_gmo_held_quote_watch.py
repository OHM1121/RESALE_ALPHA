"""0.3.38: a held supply-demand position without usable quotes is reported with the reason (PC clock ahead/behind, late, nothing received)."""
import datetime as dt
import pathlib
import sys
import tempfile
import types
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "app" / "src" / "main" / "python"))
import gmo_held_quote_watch_v0338 as w

KST = w.KST
NOW = dt.datetime(2026, 12, 21, 10, 30, 0, tzinfo=KST)


def tick(exchange_age, received_age=0.0, code="267270", venue="KRX"):
    e = (NOW - dt.timedelta(seconds=exchange_age)).isoformat()
    r = (NOW - dt.timedelta(seconds=received_age)).isoformat()
    return (code, "KOSPI", "HD", "103000", 80000, 1, r, venue, e)


class Store:
    def __init__(self):
        self.rows = []

    def issue(self, code, message, severity="WARN", *, ts="", details=None, key=None):
        self.rows.append((code, message, details))


def runner(last_at, qty=2):
    pos = types.SimpleNamespace(qty=qty, last_at=last_at, stage="TRAILING_FINAL", name="HD건설기계")
    engine = types.SimpleNamespace(positions={"267270": pos})
    return types.SimpleNamespace(gmo=types.SimpleNamespace(engine=engine, root=tempfile.mkdtemp()), store=Store())


class QuoteWatch(unittest.TestCase):
    def setUp(self):
        w._STATE.update({"day": "", "codes": {}, "gap": {}, "reported": {}})
        self.session = w._regular_session
        w._regular_session = lambda now, root: "0900" <= now.strftime("%H%M") < "1520"

    def tearDown(self):
        w._regular_session = self.session

    def test_a_slow_pc_clock_makes_fresh_prints_future(self):
        self.assertEqual(w.classify(tick(-6.5, -7.0), NOW)[0], "future")
        self.assertEqual(w.classify(tick(0.8, 0.1), NOW)[0], "ok")
        self.assertEqual(w.classify(tick(12.0, 0.1), NOW)[0], "late")

    def test_gap_is_reported_once_per_half_hour_with_the_clock_reason(self):
        r = runner("2026-12-21T10:00:00+09:00")
        for _ in range(4):
            w.observe(r, tick(-6.5, -7.0), NOW)
        self.assertEqual(w.check(r, NOW), ["267270"])
        self.assertEqual(w.check(r, NOW + dt.timedelta(minutes=1)), ["267270"])
        self.assertEqual(len(r.store.rows), 1)
        self.assertIn("PC 시계", r.store.rows[0][1])
        rows = w.annotate([{"code": "267270", "name": "HD건설기계", "gmo": True}])
        self.assertIn("시세 없음", rows[0]["name"])
        w.check(r, NOW + dt.timedelta(minutes=31))
        self.assertEqual(len(r.store.rows), 2)

    def test_nothing_received_points_at_the_subscription(self):
        r = runner("2026-12-18T10:00:00+09:00")
        w.check(r, NOW)
        self.assertIn("구독", r.store.rows[0][1])

    def test_no_report_with_a_recent_print_outside_the_session_or_without_holding(self):
        self.assertEqual(w.check(runner((NOW - dt.timedelta(seconds=20)).isoformat()), NOW), [])
        self.assertEqual(w.check(runner("2026-12-18T10:00:00+09:00"), NOW.replace(hour=17)), [])
        self.assertEqual(w.check(runner("2026-12-18T10:00:00+09:00", qty=0), NOW), [])

    def test_the_first_five_minutes_after_start_are_not_a_gap(self):
        r = runner("2026-12-18T10:00:00+09:00")
        self.assertEqual(w.check(r, NOW, started_at=NOW - dt.timedelta(seconds=60)), [])


if __name__ == "__main__":
    unittest.main()
