#!/usr/bin/env python3
"""1.2.6 (#252, owner 2026-12-05 "바이비트 응답 없음 뜬다" after the internet and the program stopped and were started again).
The link state of the board = the time of the last answer of Bybit. It was only written when a WHOLE scan cycle ended (and the old status file of before the stop stayed on disk until then), and after a failed cycle the
loop paused up to 5 minutes. A restart / outage therefore showed 'no answer' for minutes although Bybit answered."""
import datetime as dt
import json
import tempfile
import time
import unittest
from pathlib import Path

import bybit_public_v108 as B
import short_shadow_v108 as S
import test_v1080_short_shadow as T


class Stamp(unittest.TestCase):
    def test_an_answer_is_stamped_a_failure_is_not(self):
        class R:
            def __init__(self, body): self.body = body
            def __enter__(self): return self
            def __exit__(self, *a): return False
            def read(self): return self.body

        B._LAST["ok_ms"] = 0
        with self.assertRaises(B.BybitError):
            B.get_json("/x", opener=lambda req, timeout: (_ for _ in ()).throw(OSError("network down")))
        self.assertEqual(B.last_ok_ms(), 0)
        with self.assertRaises(B.BybitError):
            B.get_json("/x", opener=lambda req, timeout: R(b'{"retCode":10006,"retMsg":"rate"}'))
        self.assertEqual(B.last_ok_ms(), 0)
        before = int(time.time() * 1000)
        B.get_json("/x", opener=lambda req, timeout: R(b'{"retCode":0,"result":{}}'))
        self.assertGreaterEqual(B.last_ok_ms(), before - 5)


class Link(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.status = Path(self.tmp.name) / "coin" / S.STATUS_FILE

    def test_a_restart_does_not_keep_the_old_status(self):
        self.status.parent.mkdir(parents=True)
        self.status.write_text(json.dumps({"last_ok_at": "2026-12-04T01:00:00+09:00", "errors": 9}), encoding="utf-8")
        S.Shadow(self.tmp.name, T.Api(dt.datetime.now(dt.timezone.utc)))
        self.assertEqual(json.loads(self.status.read_text(encoding="utf-8"))["last_ok_at"], "")           # 'waiting', not an hours-old time

    def test_the_link_time_follows_the_answers_inside_a_long_scan(self):
        class Api(T.Api):
            ms = 0
            def last_ok_ms(self): return self.ms

        api = Api(dt.datetime.now(dt.timezone.utc))
        sh = S.Shadow(self.tmp.name, api)
        api.ms = int(time.time() * 1000)
        sh._last_beat = 0.0
        sh._price_lane()                                                                                 # called all through a scan
        first = json.loads(self.status.read_text(encoding="utf-8"))["last_ok_at"]
        self.assertTrue(first)
        api.ms += 60_000
        sh._last_beat = 0.0
        sh._price_lane()
        self.assertGreater(json.loads(self.status.read_text(encoding="utf-8"))["last_ok_at"], first)

    def test_it_is_not_written_more_often_than_every_beat(self):
        sh = S.Shadow(self.tmp.name, T.Api(dt.datetime.now(dt.timezone.utc)))
        self.status.write_text("{}", encoding="utf-8")
        sh._price_lane()
        self.assertEqual(self.status.read_text(encoding="utf-8"), "{}")

    def test_the_pause_after_failures_is_short(self):
        self.assertLessEqual(S.CYCLE_SLEEP * 2 ** S.MAX_BACKOFF_STEPS, 60.0)
        src = Path(S.__file__).read_text(encoding="utf-8")
        self.assertIn("min(failures + 1, MAX_BACKOFF_STEPS)", src)
        self.assertNotIn("min(failures + 1, 6)", src)


if __name__ == "__main__":
    unittest.main()
