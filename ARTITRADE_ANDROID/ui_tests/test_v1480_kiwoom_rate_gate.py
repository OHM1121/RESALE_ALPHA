import unittest
import kiwoom_rate_gate_v148 as g


class Gate(unittest.TestCase):
    def setUp(self):
        g._STATE.update(next=0.0, waited=0, denied=0, granted=0)

    def test_wait_spaces_calls_under_three_per_second(self):
        t = [100.0]; slept = []
        def clock(): return t[0]
        def sleep(s): slept.append(s); t[0] += s
        stamps = []
        for _ in range(10):
            g.wait(sleep=sleep, clock=clock); stamps.append(t[0])
        gaps = [b - a for a, b in zip(stamps, stamps[1:])]
        self.assertTrue(all(x >= 0.4 - 1e-9 for x in gaps))
        self.assertLess(10 / (stamps[-1] - stamps[0] + g.MIN_GAP), 3.0)

    def test_try_acquire_fail_closed(self):
        self.assertTrue(g.try_acquire(clock=lambda: 50.0))
        self.assertFalse(g.try_acquire(clock=lambda: 50.1))
        self.assertTrue(g.try_acquire(clock=lambda: 50.5))

    def test_wait_never_longer_than_max(self):
        t = [0.0]
        for _ in range(100):
            d = g.wait(sleep=lambda s: None, clock=lambda: t[0])
        self.assertLessEqual(d, g.MAX_WAIT)


if __name__ == "__main__":
    unittest.main()
