"""0.3.32: the preload audit window verification of a live call is reused for a few seconds; an injected `now` is never cached. Run: python test_v0332_preload_audit_cache.py"""
import datetime as dt
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app" / "src" / "main" / "python"))
import preload_audit_v016 as pa  # noqa: E402


class CacheTest(unittest.TestCase):
    def setUp(self):
        pa._CACHE.update(rt=None, at=0.0, value=None)
        self.calls = 0
        original = pa._history

        def counted(rt, now):
            self.calls += 1
            return {"stock": {"required": 2, "ready": 1, "short": 1, "gap": 0, "newest_bars": 5, "status": "X"},
                    "coin": {"required": 1, "ready": 1, "short": 0, "gap": 0, "newest_bars": 9, "status": "X"}}

        pa._history = counted
        self.addCleanup(setattr, pa, "_history", original)

    def test_live_calls_share_one_verification_and_get_their_own_copy(self):
        rt = object()
        first = pa._history_live(rt, None)
        first["stock"]["ready"] = 99                              # a caller changing its result must not change the next caller's
        second = pa._history_live(rt, None)
        self.assertEqual(self.calls, 1)
        self.assertEqual(second["stock"]["ready"], 1)

    def test_other_runtime_or_expired_cache_is_measured_again(self):
        pa._history_live(object(), None)
        pa._history_live(object(), None)
        self.assertEqual(self.calls, 2)
        rt = object()
        pa._history_live(rt, None)
        pa._CACHE["at"] -= pa.CACHE_SECONDS + 1
        pa._history_live(rt, None)
        self.assertEqual(self.calls, 4)

    def test_injected_now_is_never_cached(self):
        now = dt.datetime(2026, 12, 18, 10, 0, tzinfo=dt.timezone.utc)
        rt = type("Rt", (), {})()
        pa.audit(rt, {}, now)
        pa.audit(rt, {}, now)
        self.assertEqual(self.calls, 2)


if __name__ == "__main__":
    unittest.main(verbosity=1)
