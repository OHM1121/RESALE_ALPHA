"""0.3.32: PC clock check (NTP offset, warning text). Run: python tests/test_v0332_clock_check.py"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from artitrade_pc import clock_check as cc  # noqa: E402


class ClockCheckTest(unittest.TestCase):
    def test_median_of_samples(self):
        seq = iter([6.9, 7.1, 6.8])
        got = cc.measure(servers=("a",), samples=3, query=lambda s: next(seq))
        self.assertEqual(got, {"offset_s": 6.9, "server": "a", "samples": 3})

    def test_next_server_when_first_fails(self):
        def query(server):
            if server == "a":
                raise OSError("timeout")
            return 0.2
        got = cc.measure(servers=("a", "b"), samples=2, query=query)
        self.assertEqual(got["server"], "b")

    def test_no_answer_returns_none(self):
        self.assertIsNone(cc.measure(servers=("a",), samples=2, query=lambda s: None))

    def test_warning_only_beyond_the_limit(self):
        self.assertEqual(cc.warning_text(0.3), "")
        self.assertEqual(cc.warning_text(-0.3), "")
        self.assertIn("느립니다", cc.warning_text(0.93), "0.3.35: 0.93 s slow already drops Upbit's freshest prints (vendor limit -0.5 s)")
        self.assertIn("느립니다", cc.warning_text(6.9))
        self.assertIn("빠릅니다", cc.warning_text(-3.0))
        self.assertIn("w32tm /resync /force", cc.warning_text(6.9))
        self.assertEqual(cc.warning_text(None), "")


if __name__ == "__main__":
    unittest.main()
