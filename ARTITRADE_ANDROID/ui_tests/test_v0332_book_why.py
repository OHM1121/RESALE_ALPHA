"""0.3.32: the reason of an empty book inquiry is recorded (history only). Run: python test_v0332_book_why.py"""
import datetime as dt
import sys
import types
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app" / "src" / "main" / "python"))
import rest_book_confirm_v0580 as rb  # noqa: E402

KST = rb.KST
NOW = dt.datetime(2026, 12, 18, 15, 17, 1, tzinfo=KST)


def book(**kw):
    base = {"stk_cd": "000660", "return_code": 0, "bid_req_base_tm": "151700", "buy_fpr_bid": "1213000", "sel_fpr_bid": "1214000", "buy_fpr_req": "10", "sel_fpr_req": "12"}
    base.update(kw)
    return base


class BookWhyTest(unittest.TestCase):
    def test_book_time_in_the_future_is_named(self):                      # the slow PC clock case of 2026-12-18
        self.assertTrue(rb.diagnose(book(bid_req_base_tm="151708"), "000660", NOW).startswith("BASE_TIME_FUTURE"))

    def test_other_reasons(self):
        self.assertEqual(rb.diagnose(None, "000660", NOW), "NO_RESPONSE")
        self.assertTrue(rb.diagnose(book(return_code=5, return_msg="limit"), "000660", NOW).startswith("RETURN_CODE:5"))
        self.assertTrue(rb.diagnose(book(bid_req_base_tm=""), "000660", NOW).startswith("BASE_TIME_FORMAT"))
        self.assertTrue(rb.diagnose(book(sel_fpr_req="0"), "000660", NOW).startswith("BOOK_INVALID"))
        self.assertTrue(rb.diagnose(book(stk_cd="005930"), "000660", NOW).startswith("OTHER_CODE"))

    def test_confirm_stores_the_reason_and_last_why_reads_it(self):
        api = types.SimpleNamespace(post=lambda *a, **k: book(bid_req_base_tm="151709"))
        runner = types.SimpleNamespace(api=api)
        rb._STATE["why"].clear()
        import kiwoom_rate_gate_v148 as gate
        gate.wait = lambda: None
        self.assertIsNone(rb.confirm(runner, "000660", 1213000, ("T", 1), NOW, sleep=lambda s: None))
        self.assertTrue(rb.last_why("000660").startswith("BASE_TIME_FUTURE"))

    def test_good_book_leaves_no_reason(self):
        self.assertEqual(rb.last_why("999999"), "")


if __name__ == "__main__":
    unittest.main()
