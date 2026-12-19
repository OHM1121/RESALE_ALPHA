"""0.3.32: a ledger-gate holder that keeps the gate is run one level above normal and is put back afterwards. Run: python test_v0332_gate_boost.py"""
import sys
import threading
import types
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app" / "src" / "main" / "python"))
import feed_cpu_diet_v0331 as fd  # noqa: E402


def thread(name, ident, native):
    return types.SimpleNamespace(name=name, ident=ident, native_id=native)


class BoostTest(unittest.TestCase):
    def setUp(self):
        self.calls = []
        self.setter = lambda nid, level: self.calls.append((nid, level)) or True
        self.state = {"ident": None, "marker": 0.0, "native": None}
        self.threads = [thread("artitrade-fix14-higher-frame-rest", 11, 101), thread("ARTITRADE_D_DIAGNOSTICS_ONLY", 12, 102), thread("ARTITRADE_D_REALTIME_READONLY", 13, 103)]
        for key in ("boost_done", "boost_restored", "prio_errors"):
            fd._STATE[key] = 0

    def step(self, owner, held, marker=1.0):
        return fd.boost_step(self.state, owner, held, marker, self.threads, self.setter)

    def test_short_hold_is_left_alone(self):
        self.assertEqual(self.step(11, 0.3), "idle")
        self.assertEqual(self.calls, [])

    def test_long_hold_is_boosted_once_then_kept(self):
        self.assertEqual(self.step(11, 1.0), "boosted")
        self.assertEqual(self.calls, [(101, fd.ABOVE_NORMAL)])
        self.assertEqual(self.step(11, 2.0), "kept")
        self.assertEqual(len(self.calls), 1)

    def test_low_priority_diagnostics_holder_is_boosted_and_restored_to_its_level(self):
        old, fd.LOWER_ENABLED = fd.LOWER_ENABLED, True              # 0.3.35: lowering is off by default; the restore rule itself is unchanged
        self.addCleanup(setattr, fd, "LOWER_ENABLED", old)
        self.assertEqual(self.step(12, 1.5, 5.0), "boosted")
        self.assertEqual(self.step(None, 0.0, 0.0), "restored")
        self.assertEqual(self.calls[-1], (102, fd.BELOW_NORMAL))               # back to the level its name asks for
        self.assertIsNone(self.state["ident"])

    def test_new_holder_restores_the_old_one_and_boosts_the_new_one(self):
        self.step(11, 1.0, 1.0)
        self.assertEqual(self.step(12, 1.0, 2.0), "boosted")
        self.assertEqual(self.calls[1], (101, 0))                               # normal-priority name goes back to normal
        self.assertEqual(self.calls[2], (102, fd.ABOVE_NORMAL))

    def test_feed_threads_that_are_already_high_are_not_touched(self):
        self.assertEqual(self.step(13, 5.0), "idle")
        self.assertEqual(self.calls, [])

    def test_setter_failure_is_counted_not_raised(self):
        failing = lambda nid, level: False
        self.assertEqual(fd.boost_step(self.state, 11, 2.0, 1.0, self.threads, failing), "idle")
        self.assertEqual(fd._STATE["prio_errors"], 1)

    def test_unknown_owner_is_ignored(self):
        self.assertEqual(self.step(999, 5.0), "idle")


if __name__ == "__main__":
    unittest.main(verbosity=1)
