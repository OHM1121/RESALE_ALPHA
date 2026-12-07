from __future__ import annotations

"""1.4.5 (#274, owner 2026-12-07): the Bybit connection (swapping short leg, virtual shorts) is a fourth mark in the header next to internet / Upbit / Kiwoom."""

import json
import unittest
from pathlib import Path

import link_status_v0760 as ls

APP = Path(__file__).resolve().parents[1] / "app/src/main"


class BybitRules(unittest.TestCase):
    def setUp(self):
        ls.reset_for_test()

    def test_classification_by_the_answer_time(self):
        self.assertEqual(ls.classify_bybit(0.4), "ok")
        self.assertEqual(ls.classify_bybit(2.49), "ok")
        self.assertEqual(ls.classify_bybit(2.5), "slow")
        self.assertEqual(ls.classify_bybit(None), "down")

    def test_probe_measures_one_request_and_never_raises(self):
        t = [0.0]

        def clock():
            return t[0]

        def fast():
            t[0] += 0.3

        def slow():
            t[0] += 4.0

        def broken():
            raise OSError("no route")

        self.assertEqual(ls.probe_bybit(fast, clock), "ok")
        self.assertEqual(ls.probe_bybit(slow, clock), "slow")
        self.assertEqual(ls.probe_bybit(broken, clock), "down")

    def run_steps(self, bybit_states, internet_ok=True):
        published, reports = [], []
        clock = [1000.0]
        it = iter(bybit_states)
        for _ in bybit_states:
            ls.step(lambda: clock[0], lambda: (2, True), lambda: internet_ok, lambda: True,
                    lambda j, e: published.append((json.loads(j), e)), lambda c, m: reports.append((c, m)), lambda: None, lambda: next(it))
            clock[0] += 40.0
        return published, reports

    def test_state_carries_bybit_and_it_is_not_part_of_the_cause(self):
        published, reports = self.run_steps(["ok", "down"])
        self.assertEqual(published[0][0]["bybit"], "ok")
        self.assertEqual(published[1][0]["bybit"], "down")
        self.assertEqual(published[1][0]["cause"], "none")                      # the Upbit / Kiwoom cause rules are unchanged
        self.assertEqual(published[1][1], "")                                   # no LINK_DOWN event from Bybit alone

    def test_a_change_is_written_once_to_the_error_history(self):
        _, reports = self.run_steps(["ok", "ok", "down", "down", "ok"])
        texts = [m for c, m in reports if m.startswith("BYBIT_LINK_CHANGED")]
        self.assertEqual(texts, ["BYBIT_LINK_CHANGED ok->down internet=ok", "BYBIT_LINK_CHANGED down->ok internet=ok"])

    def test_without_internet_bybit_is_unknown_not_down(self):
        # a down feed makes the neutral internet probe run; it fails here
        state = ls.build_state(200, True, True, lambda: False, bybit="down")
        self.assertEqual(state["internet"], "bad")
        self.assertEqual(state["bybit"], "unk")

    def test_the_old_call_without_bybit_still_works(self):
        published = []
        ls.step(lambda: 1000.0, lambda: (2, True), lambda: True, lambda: True, lambda j, e: published.append(json.loads(j)), lambda c, m: None)
        self.assertEqual(published[0]["bybit"], "unk")


class Wiring(unittest.TestCase):
    def test_header_shows_four_marks(self):
        act = (APP / "java/com/artitrade/mobile/UnifiedVisualActivity.java").read_text("utf8")
        self.assertIn('String[] names={"인터넷","업비트","키움","바이비트"};', act)
        self.assertIn("new android.widget.TextView[4]", act)
        self.assertIn("new View[4]", act)
        self.assertIn('states[3]=o.optString("bybit","unk");', act)

    def test_the_monitor_probes_bybit_with_the_public_time_request_only(self):
        src = (APP / "python/link_status_v0760.py").read_text("utf8")
        self.assertIn('B.get_json("/v5/market/time", timeout=5.0)', src)
        self.assertNotIn("api_key", src.lower())
        self.assertIn("BYBIT_EVERY_SECONDS = 30.0", src)


if __name__ == "__main__":
    unittest.main()
